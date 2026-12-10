from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db


class UpdatePasswordAndAuthCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_update_password.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.db_patch.start()
        init_db.create_tables()

        self.app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_otp_and_recovery_mobile_routes_removed_and_registration_mobile_preserved(self):
        paths = self.client.get("/openapi.json").json().get("paths", {})
        self.assertFalse(any("/auth/forgot-password/otp" in p for p in paths))
        self.assertNotIn("/auth/mobile-status", paths)

        for method, path, body in (
            ("POST", "/auth/forgot-password/otp/send", {"mobile_number": "+919876543210"}),
            ("POST", "/auth/forgot-password/otp/verify", {"mobile_number": "+919876543210", "otp": "123456"}),
            ("POST", "/auth/forgot-password/otp/reset", {"reset_token": "tok", "new_password": "Password123!", "confirm_password": "Password123!"}),
        ):
            self.assertEqual(self.client.request(method, path, json=body).status_code, 404)

        self.assertEqual(
            self.client.get("/auth/forgot-password/otp/validate", params={"reset_token": "tok"}).status_code,
            404,
        )
        self.assertEqual(self.client.get("/auth/mobile-status").status_code, 404)

        # Registration with optional mobile_number still persists to SQLite users.mobile_number
        reg = self.client.post(
            "/auth/register",
            json={
                "name": "Keerthi",
                "email": "keerthi@example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "mobile_number": "+91 98765 43210",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        user_id = reg.json()["user"]["id"]

        conn = sqlite3.connect(self.db_path)
        try:
            stored_mobile = conn.execute(
                "SELECT mobile_number FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(stored_mobile, "+919876543210")

    def test_update_password_by_credentials_verifies_email_current_password_hashes_and_revokes_jwts(self):
        reg = self.client.post(
            "/auth/register",
            json={
                "name": "Login Update User",
                "email": "user@example.com",
                "password": "OldPassword123!",
                "confirm_password": "OldPassword123!",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        user_id = reg.json()["user"]["id"]
        old_token = reg.json()["access_token"]

        # Unknown email rejected (401)
        unknown_res = self.client.post(
            "/auth/password/update",
            json={
                "email": "nobody@example.com",
                "current_password": "OldPassword123!",
                "new_password": "NewPassword456!",
                "confirm_password": "NewPassword456!",
            },
        )
        self.assertEqual(unknown_res.status_code, 401)

        # Wrong current password rejected (401)
        wrong_pw_res = self.client.post(
            "/auth/password/update",
            json={
                "email": "user@example.com",
                "current_password": "WrongPassword123!",
                "new_password": "NewPassword456!",
                "confirm_password": "NewPassword456!",
            },
        )
        self.assertEqual(wrong_pw_res.status_code, 401)

        # Mismatched passwords rejected (400)
        mismatch_res = self.client.post(
            "/auth/password/update",
            json={
                "email": "user@example.com",
                "current_password": "OldPassword123!",
                "new_password": "NewPassword456!",
                "confirm_password": "DifferentPassword789!",
            },
        )
        self.assertEqual(mismatch_res.status_code, 400)

        # Valid email + current password updates hash cleanly, revokes old JWT, issues NO new JWT
        ok_res = self.client.post(
            "/auth/password/update",
            json={
                "email": "USER@EXAMPLE.COM",
                "current_password": "OldPassword123!",
                "new_password": "NewPassword456!",
                "confirm_password": "NewPassword456!",
            },
        )
        self.assertEqual(ok_res.status_code, 200, ok_res.text)
        body = ok_res.json()
        self.assertNotIn("access_token", body)
        self.assertIn("Password updated", body["message"])

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT password_hash, token_version FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        finally:
            conn.close()

        self.assertEqual(row["token_version"], 1)
        self.assertTrue(row["password_hash"].startswith("$2"))
        self.assertTrue(auth.verify_password("NewPassword456!", row["password_hash"]))
        self.assertFalse(auth.verify_password("OldPassword123!", row["password_hash"]))

        # Old JWT revoked immediately (must sign in again)
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code,
            401,
        )

        # Old password rejected, new password succeeds on /auth/login
        self.assertEqual(
            self.client.post(
                "/auth/login",
                json={"email": "user@example.com", "password": "OldPassword123!"},
            ).status_code,
            401,
        )
        login_res = self.client.post(
            "/auth/login",
            json={"email": "user@example.com", "password": "NewPassword456!"},
        )
        self.assertEqual(login_res.status_code, 200, login_res.text)

    def test_settings_update_password_verifies_current_hashes_bcrypt_and_revokes_old_jwt(self):
        reg = self.client.post(
            "/auth/register",
            json={
                "name": "Security User",
                "email": "security@example.com",
                "password": "CurrentPassword123!",
                "confirm_password": "CurrentPassword123!",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        user_id = reg.json()["user"]["id"]
        session_1_token = reg.json()["access_token"]

        login_2 = self.client.post(
            "/auth/login",
            json={"email": "security@example.com", "password": "CurrentPassword123!"},
        )
        self.assertEqual(login_2.status_code, 200)
        session_2_token = login_2.json()["access_token"]

        # Wrong current password rejected
        wrong_current = self.client.post(
            "/auth/password/set",
            headers={"Authorization": f"Bearer {session_1_token}"},
            json={
                "current_password": "WrongPassword123!",
                "new_password": "NewPassword456!",
                "confirm_password": "NewPassword456!",
            },
        )
        self.assertEqual(wrong_current.status_code, 401)

        # Valid update succeeds, hashes with bcrypt, increments token_version, returns fresh token
        updated = self.client.post(
            "/auth/password/set",
            headers={"Authorization": f"Bearer {session_1_token}"},
            json={
                "current_password": "CurrentPassword123!",
                "new_password": "UpdatedPassword456!",
                "confirm_password": "UpdatedPassword456!",
            },
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        fresh_token = updated.json()["access_token"]
        decoded_fresh = auth.decode_access_token(fresh_token)
        self.assertEqual(decoded_fresh["token_version"], 1)

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT password_hash, token_version FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        finally:
            conn.close()

        self.assertEqual(row["token_version"], 1)
        self.assertTrue(row["password_hash"].startswith("$2"))
        self.assertTrue(auth.verify_password("UpdatedPassword456!", row["password_hash"]))

        # Previously issued JWT sessions are revoked immediately
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {session_1_token}"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {session_2_token}"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/auth/me", headers={"Authorization": f"Bearer {fresh_token}"}).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main()
