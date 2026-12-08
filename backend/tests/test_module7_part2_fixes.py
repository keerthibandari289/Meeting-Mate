import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, meeting_repository, reminder_repository, user_repository
from app.rate_limiter import SlidingWindowRateLimiter


class Module7Part2FixesTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_module7_part2.db"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.db_patch.start()
        init_db.create_tables()

        self.client = TestClient(
            api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _register_user(self, name, email):
        user = user_repository.create_user(
            name=name,
            email=email,
            preferred_language="en",
            timezone="Asia/Kolkata",
            password_hash=auth.hash_password("StrongPassword123!"),
            email_verified=1,
        )
        token, _ = auth.create_access_token(user["id"], user["email"])
        return user, {"Authorization": f"Bearer {token}"}

    def test_follow_ups_endpoint_user_scoping_and_ownership(self):
        self.assertEqual(self.client.get("/follow-ups").status_code, 401)

        alice, h_alice = self._register_user("Alice", "alice_fu@example.com")
        bob, h_bob = self._register_user("Bob", "bob_fu@example.com")

        m_alice = meeting_repository.create_meeting(
            "Alice Sync", user_id=alice["id"], status="completed"
        )
        m_bob = meeting_repository.create_meeting(
            "Bob Sync", user_id=bob["id"], status="completed"
        )

        meeting_repository.save_follow_ups(
            m_alice["id"],
            [
                {"description": "Send architecture doc", "follow_up_date": "2027-06-15"},
                {"description": "Undated follow-up", "follow_up_date": None},
            ],
        )
        meeting_repository.save_follow_ups(
            m_bob["id"],
            [{"description": "Bob secret follow-up", "follow_up_date": "2027-06-10"}],
        )

        res_alice = self.client.get("/follow-ups", headers=h_alice)
        self.assertEqual(res_alice.status_code, 200)
        body = res_alice.json()
        self.assertEqual(body["count"], 2)
        self.assertEqual(body["follow_ups"][0]["description"], "Send architecture doc")
        self.assertEqual(body["follow_ups"][0]["meeting_title"], "Alice Sync")
        self.assertEqual(body["follow_ups"][1]["description"], "Undated follow-up")

        # Filter by owned meeting vs foreign meeting vs nonexistent meeting
        scoped = self.client.get(
            "/follow-ups", params={"meeting_id": m_alice["id"]}, headers=h_alice
        )
        self.assertEqual(scoped.status_code, 200)
        self.assertEqual(scoped.json()["count"], 2)

        self.assertEqual(
            self.client.get(
                "/follow-ups", params={"meeting_id": m_bob["id"]}, headers=h_alice
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/follow-ups", params={"meeting_id": 99999}, headers=h_alice
            ).status_code,
            404,
        )

        res_bob = self.client.get("/follow-ups", headers=h_bob)
        self.assertEqual(res_bob.status_code, 200)
        self.assertEqual(res_bob.json()["count"], 1)
        self.assertEqual(res_bob.json()["follow_ups"][0]["description"], "Bob secret follow-up")

    def test_notifications_mark_all_read_zero_one_multiple_and_isolation(self):
        self.assertEqual(self.client.patch("/notifications/read-all").status_code, 401)

        alice, h_alice = self._register_user("Alice", "alice_bulk@example.com")
        bob, h_bob = self._register_user("Bob", "bob_bulk@example.com")

        # Zero unread
        r_zero = self.client.patch("/notifications/read-all", headers=h_alice)
        self.assertEqual(r_zero.status_code, 200)
        self.assertEqual(r_zero.json(), {"updated_count": 0, "unread_count": 0})

        # Bob has 1 unread notification that must remain unread
        reminder_repository.create_notification(
            "system",
            "Bob Alert",
            "Bob unread message",
            user_id=bob["id"],
            translate=False,
        )

        # One unread for Alice
        n1 = reminder_repository.create_notification(
            "system",
            "Alice Alert 1",
            "First message",
            user_id=alice["id"],
            translate=False,
        )
        r_one = self.client.patch("/notifications/read-all", headers=h_alice)
        self.assertEqual(r_one.status_code, 200)
        self.assertEqual(r_one.json(), {"updated_count": 1, "unread_count": 0})
        self.assertTrue(reminder_repository.get_notification_by_id(n1["id"])["is_read"])
        self.assertIsNotNone(reminder_repository.get_notification_by_id(n1["id"])["read_at"])

        # Multiple unread for Alice
        n2 = reminder_repository.create_notification(
            "reminder", "Alice Alert 2", "Second", user_id=alice["id"], translate=False
        )
        n3 = reminder_repository.create_notification(
            "follow_up", "Alice Alert 3", "Third", user_id=alice["id"], translate=False
        )
        r_multi = self.client.patch("/notifications/read-all", headers=h_alice)
        self.assertEqual(r_multi.status_code, 200)
        self.assertEqual(r_multi.json(), {"updated_count": 2, "unread_count": 0})
        self.assertTrue(reminder_repository.get_notification_by_id(n2["id"])["is_read"])
        self.assertTrue(reminder_repository.get_notification_by_id(n3["id"])["is_read"])

        # Bob's unread count untouched; single unread/read endpoints preserved
        self.assertEqual(
            self.client.get("/notifications/unread-count", headers=h_bob).json()["unread_count"],
            1,
        )
        un = self.client.patch(f"/notifications/{n2['id']}/unread", headers=h_alice)
        self.assertEqual(un.status_code, 200)
        self.assertFalse(un.json()["is_read"])

    def test_jwt_secret_validation_production_vs_dev(self):
        # Production requires non-empty, non-placeholder, >= 32-byte JWT_SECRET_KEY
        with patch.dict(os.environ, {"APP_ENV": "production", "JWT_SECRET_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                auth.validate_jwt_configuration()
            with self.assertRaises(RuntimeError):
                with TestClient(api_module.create_app(enable_scheduler=False)):
                    pass

        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "JWT_SECRET_KEY": "too-short-secret"},
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                auth.validate_jwt_configuration()

        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "JWT_SECRET_KEY": "replace_with_a_long_random_secret_key",
            },
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                auth.validate_jwt_configuration()

        strong_secret = "a" * 32
        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "JWT_SECRET_KEY": strong_secret},
            clear=False,
        ):
            self.assertEqual(auth.validate_jwt_configuration(), strong_secret)
            token, _ttl = auth.create_access_token(1, "prod@example.com")
            decoded = auth.decode_access_token(token)
            self.assertEqual(decoded["user_id"], 1)

        # Development allows ephemeral fallback when unset
        with patch.dict(os.environ, {"APP_ENV": "development", "JWT_SECRET_KEY": ""}, clear=False):
            secret = auth.validate_jwt_configuration()
            self.assertGreaterEqual(len(secret.encode("utf-8")), 32)

    def test_meeting_list_includes_summary_preview_and_language_code(self):
        alice, h_alice = self._register_user("Alice", "alice_list@example.com")

        long_summary = "Architecture alignment " * 20
        m_row = meeting_repository.create_meeting(
            "Q3 Planning", user_id=alice["id"], status="completed"
        )
        m_id = m_row["id"]
        meeting_repository.save_transcript(
            m_id, "Hello team, let us plan Q3.", "Hello team, let us plan Q3.", "fr"
        )
        meeting_repository.save_summary(
            m_id, long_summary, long_summary, "fr"
        )
        empty_m = meeting_repository.create_meeting(
            "Pending Audio", user_id=alice["id"], status="processing"
        )

        for path, params in (
            ("/meetings", {}),
            ("/meetings/filter", {"sort_by": "newest_first"}),
            ("/meetings/search", {"q": "Planning"}),
        ):
            res = self.client.get(path, params=params, headers=h_alice)
            self.assertEqual(res.status_code, 200, res.text)
            rows = {row["id"]: row for row in res.json()["meetings"]}
            self.assertIn(m_id, rows)
            self.assertEqual(rows[m_id]["language_code"], "fr")
            self.assertIsNotNone(rows[m_id]["summary_preview"])
            self.assertLessEqual(len(rows[m_id]["summary_preview"]), 240)
            self.assertTrue(rows[m_id]["summary_preview"].endswith("..."))

        all_res = self.client.get("/meetings", headers=h_alice).json()["meetings"]
        by_id = {row["id"]: row for row in all_res}
        self.assertIsNone(by_id[empty_m["id"]]["summary_preview"])
        self.assertIsNone(by_id[empty_m["id"]]["language_code"])

    def test_rate_limiter_pruning_and_socket_ip_enforcement(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        allowed1, _, rem1 = limiter.check("ip-1")
        allowed2, _, rem2 = limiter.check("ip-1")
        allowed3, retry, rem3 = limiter.check("ip-1")
        self.assertTrue(allowed1 and allowed2)
        self.assertEqual((rem1, rem2), (1, 0))
        self.assertFalse(allowed3)
        self.assertGreaterEqual(retry, 1)
        self.assertEqual(rem3, 0)

        # Rate limiter middleware ignores spoofed X-Forwarded-For and enforces limit per socket client
        rl_app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=True)
        with patch.dict(os.environ, {"RATE_LIMIT_REQUESTS": "2", "RATE_LIMIT_WINDOW_SECONDS": "60"}):
            rl_app = api_module.create_app(enable_scheduler=False, rate_limit_enabled=True)
            rl_client = TestClient(rl_app, raise_server_exceptions=False)
            r1 = rl_client.get("/languages", headers={"X-Forwarded-For": "1.1.1.1"})
            r2 = rl_client.get("/languages", headers={"X-Forwarded-For": "2.2.2.2"})
            r3 = rl_client.get("/languages", headers={"X-Forwarded-For": "3.3.3.3"})
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r3.status_code, 429)


if __name__ == "__main__":
    unittest.main()
