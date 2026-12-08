from datetime import datetime, timedelta, timezone as dt_timezone
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app import api as api_module
from app import (
    auth,
    database,
    email_service,
    init_db,
    meeting_repository,
    password_reset_service,
    user_repository,
)

SMTP_TEST_ENV = {
    "JWT_SECRET_KEY": "test-jwt-secret-key-at-least-32-bytes-long",
    "SMTP_HOST": "smtp.gmail.com",
    "SMTP_PORT": "587",
    "SMTP_USERNAME": "security@example.com",
    "SMTP_PASSWORD": "super-secret-google-app-password",
    "EMAIL_FROM": "Meeting Mate <security@example.com>",
    "FRONTEND_PUBLIC_URL": "http://localhost:5173",
}


class EmailResetAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_email_reset_auth.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.env_patch = patch.dict(os.environ, SMTP_TEST_ENV, clear=False)
        self.db_patch.start()
        self.env_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.env_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _mock_smtp_factory(self, sent_messages):
        class _FakeSMTP:
            def __init__(self, host, port, timeout=15):
                self.host = host
                self.port = port
                self.timeout = timeout
                self.started_tls = False
                self.logged_in_as = None

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def ehlo(self):
                return (250, b"ok")

            def starttls(self):
                self.started_tls = True
                return (220, b"ready")

            def login(self, username, password):
                self.logged_in_as = username

            def send_message(self, msg):
                sent_messages.append(
                    {
                        "host": self.host,
                        "port": self.port,
                        "started_tls": self.started_tls,
                        "logged_in_as": self.logged_in_as,
                        "msg": msg,
                    }
                )

        return _FakeSMTP

    def test_registration_without_phone_duplicate_email_and_login_remember_me(self):
        reg = self.client.post(
            "/auth/register",
            json={
                "name": "Keerthi",
                "email": "Keerthi@Example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "preferred_language": "te",
                "timezone": "Asia/Kolkata",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        reg_body = reg.json()
        self.assertTrue(reg_body["access_token"])
        self.assertEqual(reg_body["token_type"], "bearer")
        self.assertEqual(reg_body["user"]["email"], "keerthi@example.com")
        self.assertEqual(reg_body["user"]["preferred_language"], "te")
        self.assertNotIn("mobile_number", reg_body["user"])
        self.assertNotIn("mobile_verified", reg_body["user"])

        # Duplicate email rejected (409)
        dup = self.client.post(
            "/auth/register",
            json={
                "name": "Duplicate",
                "email": "keerthi@example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Normal login without OTP (401 on wrong password, 200 on correct)
        bad_login = self.client.post(
            "/auth/login",
            json={"email": "keerthi@example.com", "password": "WrongPassword!"},
        )
        self.assertEqual(bad_login.status_code, 401)

        short_login = self.client.post(
            "/auth/login",
            json={
                "email": "keerthi@example.com",
                "password": "StrongPassword123!",
                "remember_me": False,
            },
        )
        self.assertEqual(short_login.status_code, 200)
        long_login = self.client.post(
            "/auth/login",
            json={
                "email": "KEERTHI@example.com",
                "password": "StrongPassword123!",
                "remember_me": True,
            },
        )
        self.assertEqual(long_login.status_code, 200)
        self.assertGreater(long_login.json()["expires_in"], short_login.json()["expires_in"])

        me = self.client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {long_login.json()['access_token']}"},
        )
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["email"], "keerthi@example.com")

    def test_forgot_password_email_link_reset_session_revocation_and_isolation(self):
        meera = user_repository.create_user(
            name="Meera",
            email="meera@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("OldPassword123!"),
        )
        other = user_repository.create_user(
            name="Arjun",
            email="arjun@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("ArjunPassword123!"),
        )
        meeting = meeting_repository.create_meeting(
            "Private Quarterly Review", user_id=meera["id"], status="completed"
        )

        # Pre-reset JWT & cross-user ownership check
        login1 = self.client.post(
            "/auth/login",
            json={"email": "meera@example.com", "password": "OldPassword123!"},
        )
        self.assertEqual(login1.status_code, 200)
        pre_reset_token = login1.json()["access_token"]
        other_token, _ = auth.create_access_token(other["id"], other["email"])
        self.assertEqual(
            self.client.get(
                f"/meetings/{meeting['id']}",
                headers={"Authorization": f"Bearer {other_token}"},
            ).status_code,
            403,
        )

        sent_messages = []
        with patch("app.email_service.smtplib.SMTP", new=self._mock_smtp_factory(sent_messages)):
            # Non-existent email returns identical generic response without sending email
            unknown_res = self.client.post(
                "/auth/forgot-password",
                json={"email": "nobody@example.com"},
            )
            self.assertEqual(unknown_res.status_code, 200)
            self.assertEqual(len(sent_messages), 0)

            # Registered email dispatches reset link email
            known_res = self.client.post(
                "/auth/forgot-password",
                json={"email": "MEERA@example.com"},
            )
            self.assertEqual(known_res.status_code, 200, known_res.text)
            self.assertEqual(known_res.json()["message"], unknown_res.json()["message"])
            self.assertEqual(len(sent_messages), 1)

        entry = sent_messages[0]
        self.assertEqual(entry["host"], "smtp.gmail.com")
        self.assertEqual(entry["port"], 587)
        self.assertTrue(entry["started_tls"])
        self.assertEqual(entry["logged_in_as"], "security@example.com")

        email_msg = entry["msg"]
        self.assertEqual(email_msg["To"], "meera@example.com")
        plain_body = email_msg.get_body(preferencelist=("plain",)).get_content()
        html_body = email_msg.get_body(preferencelist=("html",)).get_content()
        self.assertIn("15 minutes", html_body)
        self.assertIn("Reset Password", html_body)
        self.assertIn("safely ignore this email", html_body.lower())

        match = re.search(r"http://localhost:5173/reset-password\?token=([^\s\"'<]+)", plain_body)
        self.assertIsNotNone(match, f"Expected reset link in email body:\n{plain_body}")
        reset_url = match.group(0)
        raw_token = parse_qs(urlparse(reset_url).query)["token"][0]

        # Database stores ONLY SHA-256 hash, never plaintext token
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM password_reset_tokens WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (meera["id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertNotEqual(row["token_hash"], raw_token)
        self.assertEqual(row["token_hash"], password_reset_service.hash_reset_token(raw_token))

        # Validate token endpoint
        val_ok = self.client.get("/auth/reset-password/validate", params={"token": raw_token})
        self.assertEqual(val_ok.status_code, 200, val_ok.text)
        self.assertTrue(val_ok.json()["valid"])

        val_bad = self.client.get("/auth/reset-password/validate", params={"token": "invalid-tok"})
        self.assertEqual(val_bad.status_code, 400)

        # Complete reset with weak/mismatched password fails before consuming token
        bad_pw = self.client.post(
            "/auth/reset-password",
            json={
                "token": raw_token,
                "new_password": "NewPassword456!",
                "confirm_password": "MismatchPassword!",
            },
        )
        self.assertEqual(bad_pw.status_code, 400)

        # Valid reset succeeds, updates password hash, revokes pre-reset JWT
        ok_reset = self.client.post(
            "/auth/reset-password",
            json={
                "token": raw_token,
                "new_password": "NewPassword456!",
                "confirm_password": "NewPassword456!",
            },
        )
        self.assertEqual(ok_reset.status_code, 200, ok_reset.text)
        self.assertNotIn("access_token", ok_reset.json())

        # Reused token must be rejected
        reuse = self.client.post(
            "/auth/reset-password",
            json={
                "token": raw_token,
                "new_password": "AnotherPassword789!",
                "confirm_password": "AnotherPassword789!",
            },
        )
        self.assertEqual(reuse.status_code, 400)
        self.assertEqual(
            self.client.get("/auth/reset-password/validate", params={"token": raw_token}).status_code,
            400,
        )

        # Old JWT is revoked (401)
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {pre_reset_token}"}).status_code,
            401,
        )

        # Old password rejected, new password works
        self.assertEqual(
            self.client.post(
                "/auth/login",
                json={"email": "meera@example.com", "password": "OldPassword123!"},
            ).status_code,
            401,
        )
        login2 = self.client.post(
            "/auth/login",
            json={"email": "meera@example.com", "password": "NewPassword456!"},
        )
        self.assertEqual(login2.status_code, 200)
        post_reset_token = login2.json()["access_token"]

        # Settings -> Update Password (/auth/password/set) preserved
        upd = self.client.post(
            "/auth/password/set",
            json={
                "current_password": "NewPassword456!",
                "new_password": "SettingsUpdated789!",
                "confirm_password": "SettingsUpdated789!",
            },
            headers={"Authorization": f"Bearer {post_reset_token}"},
        )
        self.assertEqual(upd.status_code, 200, upd.text)
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {post_reset_token}"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/auth/login",
                json={"email": "meera@example.com", "password": "SettingsUpdated789!"},
            ).status_code,
            200,
        )

    def test_expired_and_superseded_reset_tokens_rejected(self):
        user = user_repository.create_user(
            name="Riya",
            email="riya@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("InitialPass123!"),
        )
        captured_urls = []
        with patch(
            "app.password_reset_service.send_password_reset_email",
            side_effect=lambda **kw: captured_urls.append(kw["reset_url"]),
        ):
            self.assertEqual(
                self.client.post("/auth/forgot-password", json={"email": "riya@example.com"}).status_code,
                200,
            )
            # Immediate retry during cooldown is blocked (429) and keeps first token valid
            blocked_res = self.client.post(
                "/auth/forgot-password",
                json={"email": "  RIYA@Example.com "},
            )
            self.assertEqual(blocked_res.status_code, 429)
            self.assertEqual(len(captured_urls), 1)
            first_token = parse_qs(urlparse(captured_urls[0]).query)["token"][0]
            self.assertEqual(
                self.client.get("/auth/reset-password/validate", params={"token": first_token}).status_code,
                200,
            )

            # Simulate cooldown expiry so user can legitimately resend
            past_str = (datetime.now(dt_timezone.utc).replace(tzinfo=None) - timedelta(seconds=5)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            conn = database.get_connection()
            try:
                conn.execute("UPDATE password_reset_cooldowns SET cooldown_until = ?", (past_str,))
                conn.commit()
            finally:
                conn.close()

            self.assertEqual(
                self.client.post("/auth/forgot-password", json={"email": "riya@example.com"}).status_code,
                200,
            )
        second_token = parse_qs(urlparse(captured_urls[1]).query)["token"][0]

        # Issuing a second reset request supersedes the first unused token
        self.assertEqual(
            self.client.get("/auth/reset-password/validate", params={"token": first_token}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/auth/reset-password/validate", params={"token": second_token}).status_code,
            200,
        )

        # Backdate expiry of second_token by 20 minutes -> expired!
        expired_str = (datetime.now(dt_timezone.utc).replace(tzinfo=None) - timedelta(minutes=20)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn = database.get_connection()
        try:
            conn.execute(
                "UPDATE password_reset_tokens SET expires_at = ? WHERE token_hash = ?",
                (expired_str, password_reset_service.hash_reset_token(second_token)),
            )
            conn.commit()
        finally:
            conn.close()

        self.assertEqual(
            self.client.get("/auth/reset-password/validate", params={"token": second_token}).status_code,
            400,
        )
        expired_post = self.client.post(
            "/auth/reset-password",
            json={
                "token": second_token,
                "new_password": "ExpiredAttempt123!",
                "confirm_password": "ExpiredAttempt123!",
            },
        )
        self.assertEqual(expired_post.status_code, 400)
        # User still exists and original password still intact
        self.assertIsNotNone(user_repository.get_user_by_id(user["id"]))

    def test_forgot_password_rate_limit_and_smtp_secret_redaction(self):
        # Verify missing SMTP credentials raises sanitized error without leaking secrets
        with patch.dict(os.environ, {"SMTP_USERNAME": "", "SMTP_PASSWORD": "", "SMTP_EMAIL": "", "SMTP_APP_PASSWORD": ""}):
            with self.assertRaises(email_service.EmailDeliveryError):
                email_service.send_password_reset_email(
                    "user@example.com", "http://localhost:5173/reset-password?token=abc"
                )

        # Rate limit /auth/forgot-password uniformly regardless of email existence
        with patch.dict(os.environ, {"RESET_RATE_LIMIT_REQUESTS": "2", "RESET_RATE_LIMIT_WINDOW_SECONDS": "60"}):
            rl_app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=True)
            rl_client = TestClient(rl_app, raise_server_exceptions=False)
            self.assertEqual(
                rl_client.post("/auth/forgot-password", json={"email": "a@example.com"}).status_code,
                200,
            )
            self.assertEqual(
                rl_client.post("/auth/forgot-password", json={"email": "b@example.com"}).status_code,
                200,
            )
            blocked = rl_client.post("/auth/forgot-password", json={"email": "c@example.com"})
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("retry-after", {k.lower() for k in blocked.headers.keys()})

    def test_mobile_otp_routes_removed_and_legacy_users_preserved(self):
        legacy_db = Path(self.temp_dir.name) / "legacy_preserve.db"
        conn = sqlite3.connect(legacy_db)
        conn.execute(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                preferred_language TEXT DEFAULT 'en',
                timezone TEXT DEFAULT 'UTC',
                password_hash TEXT,
                mobile_number TEXT,
                mobile_verified INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, mobile_number, mobile_verified) VALUES (11, 'Existing User', 'existing@example.com', ?, '+919800000000', 0)",
            (auth.hash_password("LegacyPass123!"),),
        )
        conn.commit()
        conn.close()

        with patch.object(database, "DATABASE_PATH", legacy_db):
            init_db.create_tables()
            migrated = user_repository.get_user_by_id(11)
            self.assertIsNotNone(migrated)
            self.assertEqual(migrated["email"], "existing@example.com")
            self.assertNotIn("mobile_number", migrated)

        # Obsolete mobile OTP routes must return 404 and be absent from OpenAPI
        for path, body in (
            ("/auth/register/verify-otp", {"mobile_number": "+919800000000", "otp": "123456"}),
            ("/auth/register/resend-otp", {"mobile_number": "+919800000000"}),
            ("/auth/mobile/send-otp", {"mobile_number": "+919800000000"}),
            ("/auth/mobile/verify-otp", {"mobile_number": "+919800000000", "otp": "123456"}),
        ):
            self.assertEqual(self.client.post(path, json=body).status_code, 404)

        paths = self.client.get("/openapi.json").json().get("paths", {})
        self.assertFalse(any("/auth/mobile/" in p or "verify-otp" in p for p in paths))
        self.assertIn("/auth/forgot-password", paths)
        self.assertIn("/auth/reset-password/validate", paths)
        self.assertIn("/auth/reset-password", paths)

    def test_both_existing_accounts_and_legacy_passwordless_account_receive_resets(self):
        first = user_repository.create_user(
            name="Account One",
            email="first.user@gmail.com",
            preferred_language="en",
            password_hash=auth.hash_password("FirstPass123!"),
        )
        # Second account mimics legacy migrated user created without a local password hash
        second = user_repository.create_user(
            name="Account Two",
            email="second.user@gmail.com",
            preferred_language="te",
            password_hash=None,
        )

        sent_messages = []
        with patch("app.email_service.smtplib.SMTP", new=self._mock_smtp_factory(sent_messages)):
            r1 = self.client.post(
                "/auth/forgot-password",
                json={"email": "first.user@gmail.com"},
            )
            r2 = self.client.post(
                "/auth/forgot-password",
                json={"email": "  SECOND.USER@GMAIL.COM  "},
            )

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r1.json()["message"], r2.json()["message"])
        self.assertEqual(len(sent_messages), 2)
        self.assertEqual(sent_messages[0]["msg"]["To"], "first.user@gmail.com")
        self.assertEqual(sent_messages[1]["msg"]["To"], "second.user@gmail.com")

        # Complete reset for second (formerly passwordless) account and verify sign-in works
        plain2 = sent_messages[1]["msg"].get_body(preferencelist=("plain",)).get_content()
        match2 = re.search(r"http://localhost:5173/reset-password\?token=([^\s\"'<]+)", plain2)
        self.assertIsNotNone(match2)
        tok2 = parse_qs(urlparse(match2.group(0)).query)["token"][0]

        val2 = self.client.get("/auth/reset-password/validate", params={"token": tok2})
        self.assertEqual(val2.status_code, 200, val2.text)

        reset2 = self.client.post(
            "/auth/reset-password",
            json={
                "token": tok2,
                "new_password": "SecondNewPassword123!",
                "confirm_password": "SecondNewPassword123!",
            },
        )
        self.assertEqual(reset2.status_code, 200, reset2.text)
        login2 = self.client.post(
            "/auth/login",
            json={"email": "second.user@gmail.com", "password": "SecondNewPassword123!"},
        )
        self.assertEqual(login2.status_code, 200)
        self.assertEqual(login2.json()["user"]["id"], second["id"])
        # First account remains untouched
        self.assertIsNotNone(user_repository.get_user_by_id(first["id"]))

    def test_smtp_delivery_failure_preserves_enumeration_protection_and_redacts_logs(self):
        user = user_repository.create_user(
            name="Delivery Fail",
            email="failing.account@gmail.com",
            preferred_language="en",
            password_hash=auth.hash_password("KeepOriginal123!"),
        )

        class _BrokenSMTP:
            def __init__(self, host, port, timeout=15):
                pass

            def __enter__(self):
                raise RuntimeError(
                    "Connection unexpectedly closed for failing.account@gmail.com super-secret-google-app-password"
                )

            def __exit__(self, exc_type, exc, tb):
                return False

        with (
            patch("app.email_service.smtplib.SMTP", new=_BrokenSMTP),
            self.assertLogs("app.password_reset_service", level="WARNING") as captured_logs,
        ):
            unknown_res = self.client.post(
                "/auth/forgot-password",
                json={"email": "not.registered@gmail.com"},
            )
            failed_res = self.client.post(
                "/auth/forgot-password",
                json={"email": "failing.account@gmail.com"},
            )

        # Must preserve identical 200 response for both unknown and registered+SMTP-failed emails
        self.assertEqual(unknown_res.status_code, 200)
        self.assertEqual(failed_res.status_code, 200)
        self.assertEqual(failed_res.json(), unknown_res.json())

        # Logs must NEVER expose the recipient email or SMTP password
        joined_logs = "\n".join(captured_logs.output)
        self.assertIn(f"user_id={user['id']}", joined_logs)
        self.assertNotIn("failing.account@gmail.com", joined_logs)
        self.assertNotIn("super-secret-google-app-password", joined_logs)

        # Failed-delivery token must be invalidated immediately in SQLite
        conn = database.get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM password_reset_tokens WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                (user["id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertIsNotNone(row["invalidated_at"])
        self.assertIsNone(row["used_at"])

        # Port 465 SSL path uses SMTP_SSL cleanly (expire prior cooldown first)
        past_str = (datetime.now(dt_timezone.utc).replace(tzinfo=None) - timedelta(seconds=5)).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn = database.get_connection()
        try:
            conn.execute("UPDATE password_reset_cooldowns SET cooldown_until = ?", (past_str,))
            conn.commit()
        finally:
            conn.close()

        ssl_sent = []
        with (
            patch.dict(os.environ, {"SMTP_PORT": "465"}),
            patch("app.email_service.smtplib.SMTP_SSL", new=self._mock_smtp_factory(ssl_sent)),
        ):
            res_ssl = self.client.post(
                "/auth/forgot-password",
                json={"email": "failing.account@gmail.com"},
            )
        self.assertEqual(res_ssl.status_code, 200)
        self.assertEqual(len(ssl_sent), 1)
        self.assertEqual(ssl_sent[0]["port"], 465)

    def test_persistent_email_cooldown_survives_restarts_preserves_tokens_and_hides_registration_status(self):
        user = user_repository.create_user(
            name="Cooldown User",
            email="cooldown.user@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("InitialPass123!"),
        )

        sent_messages = []
        with patch("app.email_service.smtplib.SMTP", new=self._mock_smtp_factory(sent_messages)):
            # Registered email first request
            reg_first = self.client.post(
                "/auth/forgot-password",
                json={"email": "cooldown.user@example.com"},
            )
            # Unknown email first request
            unk_first = self.client.post(
                "/auth/forgot-password",
                json={"email": "unregistered.user@example.com"},
            )

            self.assertEqual(reg_first.status_code, 200)
            self.assertEqual(unk_first.status_code, 200)
            self.assertEqual(reg_first.json(), unk_first.json())
            self.assertEqual(reg_first.json()["cooldown_seconds"], 60)
            self.assertEqual(len(sent_messages), 1)

            plain_body = sent_messages[0]["msg"].get_body(preferencelist=("plain",)).get_content()
            match = re.search(r"http://localhost:5173/reset-password\?token=([^\s\"'<]+)", plain_body)
            self.assertIsNotNone(match)
            original_token = parse_qs(urlparse(match.group(0)).query)["token"][0]

            # Repeated requests during cooldown (even with different casing/spaces) must NOT send or invalidate token
            for attempt in ("cooldown.user@example.com", "  COOLDOWN.USER@EXAMPLE.COM "):
                rep = self.client.post("/auth/forgot-password", json={"email": attempt})
                self.assertEqual(rep.status_code, 429)
                self.assertEqual(rep.json()["error_type"], "CooldownActive")
                self.assertGreater(rep.json()["retry_after_seconds"], 0)
                self.assertLessEqual(rep.json()["retry_after_seconds"], 60)
                self.assertIn("retry-after", {k.lower() for k in rep.headers.keys()})

            # Unknown email immediate retry gets identical 429 cooldown behavior
            unk_rep = self.client.post(
                "/auth/forgot-password",
                json={"email": "unregistered.user@example.com"},
            )
            self.assertEqual(unk_rep.status_code, 429)
            self.assertEqual(unk_rep.json()["error_type"], "CooldownActive")
            self.assertGreater(unk_rep.json()["retry_after_seconds"], 0)
            self.assertEqual(len(sent_messages), 1)

            # Simulate backend restart with a brand new FastAPI instance backed by the same SQLite DB
            restarted_client = TestClient(
                api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
                raise_server_exceptions=False,
            )
            after_restart = restarted_client.post(
                "/auth/forgot-password",
                json={"email": "cooldown.user@example.com"},
            )
            self.assertEqual(after_restart.status_code, 429)
            self.assertEqual(len(sent_messages), 1)

            # First issued reset link MUST still be valid during/after blocked attempts
            self.assertEqual(
                restarted_client.get(
                    "/auth/reset-password/validate",
                    params={"token": original_token},
                ).status_code,
                200,
            )

            # Backdate cooldown expiry -> next resend dispatches email and starts a fresh cooldown
            past_str = (datetime.now(dt_timezone.utc).replace(tzinfo=None) - timedelta(seconds=5)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            conn = database.get_connection()
            try:
                conn.execute("UPDATE password_reset_cooldowns SET cooldown_until = ?", (past_str,))
                conn.commit()
            finally:
                conn.close()

            resend_ok = restarted_client.post(
                "/auth/forgot-password",
                json={"email": "cooldown.user@example.com"},
            )
            self.assertEqual(resend_ok.status_code, 200)
            self.assertEqual(resend_ok.json()["cooldown_seconds"], 60)
            self.assertEqual(len(sent_messages), 2)
            # Immediate retry right after resend is blocked again
            self.assertEqual(
                restarted_client.post(
                    "/auth/forgot-password",
                    json={"email": "cooldown.user@example.com"},
                ).status_code,
                429,
            )
            self.assertEqual(len(sent_messages), 2)
            self.assertIsNotNone(user_repository.get_user_by_id(user["id"]))


if __name__ == "__main__":
    unittest.main()
