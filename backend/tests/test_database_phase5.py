import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import database, init_db, meeting_repository, user_repository
from app.database import (
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
)


class DatabasePhase5Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_meeting_mate.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.db_patch.start()
        init_db.create_tables()

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_indexes_and_foreign_keys_enabled(self):
        conn = database.get_connection()
        try:
            fk_enabled = conn.execute("PRAGMA foreign_keys").fetchone()[0]
            self.assertEqual(fk_enabled, 1)
            indexes = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'index'"
                ).fetchall()
            }
            self.assertIn("idx_meetings_status", indexes)
            self.assertIn("idx_meetings_meeting_date", indexes)
            self.assertIn("idx_action_items_status", indexes)
            self.assertIn("idx_users_email_lower", indexes)
        finally:
            conn.close()

    def test_user_crud_and_duplicate_email(self):
        user = user_repository.create_user("Alice", "Alice@Example.com", "te")
        self.assertEqual(user["email"], "alice@example.com")
        self.assertEqual(user["preferred_language"], "te")

        with self.assertRaises(DuplicateRecordError):
            user_repository.create_user("Alice 2", "alice@example.com", "en")

        updated = user_repository.update_user_profile(
            user["id"], name="Alice Smith", email="alice.smith@example.com"
        )
        self.assertEqual(updated["name"], "Alice Smith")
        self.assertEqual(updated["email"], "alice.smith@example.com")

        lang_updated = user_repository.update_user_preferred_language(user["id"], "ta")
        self.assertEqual(lang_updated["preferred_language"], "ta")

        with self.assertRaises(ValidationError):
            user_repository.update_user_preferred_language(user["id"], "invalid")

    def test_search_action_items_and_combined_meeting_filters(self):
        user = user_repository.create_user("Owner", "owner@example.com", "en")
        m1 = meeting_repository.create_meeting(
            "Sprint Kickoff",
            user_id=user["id"],
            meeting_date="2026-12-01 09:00:00",
            status="completed",
            file_hash="hash1",
        )
        m2 = meeting_repository.create_meeting(
            "Sprint Review",
            user_id=user["id"],
            meeting_date="2026-12-10 09:00:00",
            status="processing",
            file_hash="hash2",
        )

        meeting_repository.save_action_items(
            m1["id"],
            [
                {
                    "task": "Deploy API server",
                    "assigned_to": "Keerthi",
                    "deadline": "2026-12-05",
                    "status": "pending",
                },
                {
                    "task": "Prepare slide deck",
                    "assigned_to": "Rahul",
                    "deadline": "2026-12-06",
                    "status": "completed",
                },
            ],
        )
        meeting_repository.save_action_items(
            m2["id"],
            [
                {
                    "task": "Audit API logs",
                    "assigned_to": "Keerthi",
                    "deadline": "2026-12-12",
                    "status": "in progress",
                }
            ],
        )

        api_tasks = meeting_repository.search_action_items(task="API")
        self.assertEqual(len(api_tasks), 2)

        keerthi_in_progress = meeting_repository.search_action_items(
            assigned_to="Keerthi", status="in progress"
        )
        self.assertEqual(len(keerthi_in_progress), 1)
        self.assertEqual(keerthi_in_progress[0]["task"], "Audit API logs")

        filtered = meeting_repository.filter_meetings(
            title="Sprint",
            start_date="2026-12-01",
            end_date="2026-12-10",
            status="completed",
            user_id=user["id"],
            sort_by="title_asc",
        )
        self.assertEqual([m["id"] for m in filtered], [m1["id"]])

    def test_atomic_save_rollback_on_invalid_action_item(self):
        m = meeting_repository.create_meeting("Rollback Test", status="processing")
        bad_result = {
            "original_transcript": "Hello",
            "translated_transcript": "Hello",
            "original_summary": "Summary",
            "translated_summary": "Summary",
            "original_actions": {
                "action_items": [{"task": ""}],  # invalid empty task
                "decisions": [],
                "follow_up_items": [],
            },
        }
        with self.assertRaises(ValidationError):
            meeting_repository.save_complete_meeting(m["id"], bad_result, "en")

        details = meeting_repository.get_meeting_details(m["id"])
        self.assertIsNone(details["transcript"])
        self.assertIsNone(details["summary"])

    def test_db_check_constraints_and_delete_cascade(self):
        m = meeting_repository.create_meeting("Cascade Test", status="completed")
        meeting_repository.save_transcript(m["id"], "orig", "trans", "en")
        meeting_repository.save_summary(m["id"], "sum", "tsum", "en")
        meeting_repository.save_decisions(m["id"], ["Approved"])
        meeting_repository.save_follow_ups(m["id"], [{"description": "Check next week"}])

        conn = database.get_connection()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO meetings (title, status) VALUES ('Bad', 'unknown')"
                )
        finally:
            conn.close()

        meeting_repository.delete_meeting(m["id"])
        self.assertIsNone(meeting_repository.get_meeting_details(m["id"]))

        with self.assertRaises(NotFoundError):
            meeting_repository.delete_meeting(m["id"])


if __name__ == "__main__":
    unittest.main()
