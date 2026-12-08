import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, meeting_repository, user_repository


class AnalyticsEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_analytics.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.env_patch = patch.dict(
            os.environ,
            {"JWT_SECRET_KEY": "analytics-test-secret-key-at-least-32-bytes"},
            clear=False,
        )
        self.db_patch.start()
        self.env_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False, rate_limit_enabled=False),
            raise_server_exceptions=False,
        )

        # User A (multiple meetings)
        self.user_a = user_repository.create_user(
            name="Alice Analytics",
            email="alice@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("StrongPass123!"),
        )
        token_a, _ = auth.create_access_token(self.user_a["id"], self.user_a["email"])
        self.headers_a = {"Authorization": f"Bearer {token_a}"}

        # User B (isolated second user)
        self.user_b = user_repository.create_user(
            name="Bob Isolated",
            email="bob@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("StrongPass123!"),
        )
        token_b, _ = auth.create_access_token(self.user_b["id"], self.user_b["email"])
        self.headers_b = {"Authorization": f"Bearer {token_b}"}

        # User C (empty user with zero meetings)
        self.user_c = user_repository.create_user(
            name="Cara Empty",
            email="cara@example.com",
            preferred_language="en",
            password_hash=auth.hash_password("StrongPass123!"),
        )
        token_c, _ = auth.create_access_token(self.user_c["id"], self.user_c["email"])
        self.headers_c = {"Authorization": f"Bearer {token_c}"}

        self._seed_sample_records()

    def tearDown(self):
        self.env_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _attach_duration(self, meeting_id, duration_seconds):
        conn = database.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO processing_jobs (meeting_id, stage, status, progress_percentage, duration_seconds)
                VALUES (?, 'completed', 'completed', 100.0, ?)
                """,
                (meeting_id, duration_seconds),
            )
            conn.commit()
        finally:
            conn.close()

    def _seed_sample_records(self):
        # User A Meeting 1 (completed, 2026-11-05, 600s)
        m1 = meeting_repository.create_meeting(
            title="Q4 Planning Kickoff",
            user_id=self.user_a["id"],
            meeting_date="2026-11-05 10:00:00",
            status="completed",
        )["id"]
        self._attach_duration(m1, 600.0)
        meeting_repository.save_action_items(
            m1,
            [
                {"task": "Finalize budget", "assigned_to": "Alice", "deadline": "2026-11-10", "status": "completed"},
                {"task": "Overdue overdue review", "assigned_to": "Alice", "deadline": "2020-01-15", "status": "pending"},
            ],
        )
        meeting_repository.save_decisions(m1, ["Approve Q4 budget"])
        meeting_repository.save_follow_ups(m1, [{"description": "Budget check", "follow_up_date": "2026-11-12"}])

        # User A Meeting 2 (completed, same day 2026-11-05, 1200s) -> makes 2026-11-05 busiest day (count=2)
        m2 = meeting_repository.create_meeting(
            title="Engineering Sync",
            user_id=self.user_a["id"],
            meeting_date="2026-11-05 15:00:00",
            status="completed",
        )["id"]
        self._attach_duration(m2, 1200.0)
        meeting_repository.save_action_items(
            m2,
            [
                {"task": "Upgrade pipeline", "assigned_to": "Dev", "deadline": "2099-12-31", "status": "in progress"},
                {"task": "Deploy monitor", "assigned_to": "Ops", "deadline": "Friday", "status": "completed"},
                {"task": "Audit permissions", "assigned_to": "Sec", "deadline": None, "status": "pending"},
            ],
        )
        meeting_repository.save_decisions(m2, ["Keep SQLite schema", "Enforce 18 MB chunks"])

        # User A Meeting 3 (failed, 2026-12-01, 300s)
        m3 = meeting_repository.create_meeting(
            title="Failed Upload 100%_test",
            user_id=self.user_a["id"],
            meeting_date="2026-12-01 09:00:00",
            status="failed",
        )["id"]
        self._attach_duration(m3, 300.0)

        # User A Meeting 4 (processing, 2026-12-08, no duration yet)
        meeting_repository.create_meeting(
            title="Weekly Architecture Review",
            user_id=self.user_a["id"],
            meeting_date="2026-12-08 11:00:00",
            status="processing",
        )

        # Orphan meeting with user_id=None (must NEVER leak to User A)
        orphan = meeting_repository.create_meeting(
            title="Orphan System Meeting",
            user_id=None,
            meeting_date="2026-12-08 12:00:00",
            status="completed",
        )["id"]
        self._attach_duration(orphan, 9999.0)

        # User B meeting (must NEVER leak to User A)
        mb = meeting_repository.create_meeting(
            title="Bob Secret Meeting",
            user_id=self.user_b["id"],
            meeting_date="2026-12-07 14:00:00",
            status="completed",
        )["id"]
        self._attach_duration(mb, 5000.0)
        meeting_repository.save_action_items(
            mb,
            [{"task": "Secret Bob task", "assigned_to": "Bob", "status": "completed"}],
        )
        meeting_repository.save_decisions(mb, ["Secret Bob decision"])
        meeting_repository.save_follow_ups(mb, [{"description": "Bob follow-up", "follow_up_date": "2026-12-15"}])

    def test_unauthenticated_request_rejected(self):
        res = self.client.get("/analytics/overview")
        self.assertEqual(res.status_code, 401)

    def test_empty_user_analytics_returns_zeros(self):
        res = self.client.get("/analytics/overview", headers=self.headers_c)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["meetings"]["total"], 0)
        self.assertEqual(data["meetings"]["total_duration_seconds"], 0.0)
        self.assertEqual(data["meetings"]["average_duration_seconds"], 0.0)
        self.assertIsNone(data["meetings"]["longest_meeting"])
        self.assertEqual(data["action_items"]["total"], 0)
        self.assertEqual(data["action_items"]["completion_percentage"], 0.0)
        self.assertEqual(data["decisions"]["total"], 0)
        self.assertEqual(data["follow_ups"]["total"], 0)
        self.assertEqual(data["meeting_trends"], [])
        self.assertEqual(data["duration_trends"], [])
        self.assertIsNone(data["insights"]["busiest_day"])
        self.assertEqual(data["insights"]["top_action_item_meetings"], [])

    def test_user_a_analytics_calculations_and_isolation(self):
        res = self.client.get("/analytics/overview", headers=self.headers_a)
        self.assertEqual(res.status_code, 200)
        data = res.json()

        # Meetings counts (4 total: 2 completed, 1 processing, 1 failed; ignores User B and orphan)
        self.assertEqual(data["meetings"]["total"], 4)
        self.assertEqual(data["meetings"]["completed"], 2)
        self.assertEqual(data["meetings"]["processing"], 1)
        self.assertEqual(data["meetings"]["failed"], 1)

        # Duration stats: 600 + 1200 + 300 = 2100s; avg across 3 recorded = 700s
        self.assertEqual(data["meetings"]["total_duration_seconds"], 2100.0)
        self.assertEqual(data["meetings"]["average_duration_seconds"], 700.0)
        self.assertEqual(data["meetings"]["longest_duration_seconds"], 1200.0)
        self.assertEqual(data["meetings"]["shortest_duration_seconds"], 300.0)
        self.assertEqual(data["meetings"]["longest_meeting"]["title"], "Engineering Sync")
        self.assertEqual(data["meetings"]["shortest_meeting"]["title"], "Failed Upload 100%_test")

        # Action items: 5 total (2 completed, 2 pending, 1 in_progress, 1 overdue ISO 2020-01-15)
        ai = data["action_items"]
        self.assertEqual(ai["total"], 5)
        self.assertEqual(ai["completed"], 2)
        self.assertEqual(ai["pending"], 2)
        self.assertEqual(ai["in_progress"], 1)
        self.assertEqual(ai["overdue"], 1)
        self.assertEqual(ai["completion_percentage"], 40.0)

        # Decisions & Follow-ups (strictly User A: 3 decisions, 1 follow-up)
        self.assertEqual(data["decisions"]["total"], 3)
        self.assertEqual(data["follow_ups"]["total"], 1)

        # Insights
        self.assertEqual(data["insights"]["busiest_day"], {"date": "2026-11-05", "count": 2})
        self.assertEqual(data["insights"]["most_active_period"]["period"], "2026-12")
        self.assertEqual(data["insights"]["most_active_period"]["count"], 2)
        self.assertEqual(data["insights"]["top_action_item_meetings"][0]["title"], "Engineering Sync")
        self.assertEqual(data["insights"]["top_action_item_meetings"][0]["action_item_count"], 3)

        # Cross-user check for User B
        res_b = self.client.get("/analytics/overview", headers=self.headers_b)
        self.assertEqual(res_b.status_code, 200)
        data_b = res_b.json()
        self.assertEqual(data_b["meetings"]["total"], 1)
        self.assertEqual(data_b["meetings"]["total_duration_seconds"], 5000.0)
        self.assertEqual(data_b["action_items"]["total"], 1)
        self.assertEqual(data_b["action_items"]["completion_percentage"], 100.0)
        self.assertEqual(data_b["decisions"]["total"], 1)

    def test_date_range_status_search_and_granularity_filters(self):
        # Date range: only Dec 2026 meetings (Failed Upload + Weekly Architecture Review)
        res_dec = self.client.get(
            "/analytics/overview?start_date=2026-12-01&end_date=2026-12-31",
            headers=self.headers_a,
        )
        self.assertEqual(res_dec.status_code, 200)
        dec = res_dec.json()
        self.assertEqual(dec["meetings"]["total"], 2)
        self.assertEqual(dec["meetings"]["failed"], 1)
        self.assertEqual(dec["meetings"]["processing"], 1)
        self.assertEqual(dec["meetings"]["total_duration_seconds"], 300.0)
        self.assertEqual(dec["action_items"]["total"], 0)

        # Status filter: completed only
        res_comp = self.client.get(
            "/analytics/overview?status=completed",
            headers=self.headers_a,
        )
        self.assertEqual(res_comp.status_code, 200)
        comp = res_comp.json()
        self.assertEqual(comp["meetings"]["total"], 2)
        self.assertEqual(comp["meetings"]["total_duration_seconds"], 1800.0)

        # Title search with literal '%' wildcard character (must escape LIKE safely)
        res_search = self.client.get(
            "/analytics/overview?search=100%25_test",
            headers=self.headers_a,
        )
        self.assertEqual(res_search.status_code, 200)
        self.assertEqual(res_search.json()["meetings"]["total"], 1)
        self.assertEqual(res_search.json()["meetings"]["failed"], 1)

        # Granularity monthly
        res_monthly = self.client.get(
            "/analytics/overview?granularity=monthly",
            headers=self.headers_a,
        )
        self.assertEqual(res_monthly.status_code, 200)
        periods = [pt["period"] for pt in res_monthly.json()["meeting_trends"]]
        self.assertEqual(periods, ["2026-11", "2026-12"])

        # Invalid status or inverted date range returns 400
        self.assertEqual(
            self.client.get("/analytics/overview?status=bogus", headers=self.headers_a).status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                "/analytics/overview?start_date=2026-12-10&end_date=2026-12-01",
                headers=self.headers_a,
            ).status_code,
            400,
        )
