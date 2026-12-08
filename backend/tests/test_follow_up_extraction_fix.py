import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from app import action_extractor, database, init_db, meeting_processor, meeting_repository

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "sample_meeting.wav"


class FollowUpExtractionFixTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_follow_up_fix.db"
        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.db_patch.start()
        init_db.create_tables()

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _run_pipeline_with_ai_json(self, title, ai_payload_dict):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content=json.dumps(ai_payload_dict)))]
        )

        with (
            patch("app.action_extractor.get_groq_client", return_value=mock_client),
            patch(
                "app.meeting_processor.generate_meeting_summary",
                return_value={
                    "model": "openai/gpt-oss-120b",
                    "summary": "1. MEETING SUMMARY\nDiscussed roadmap and follow-ups.",
                },
            ),
        ):
            return meeting_processor.run_meeting_pipeline(
                SAMPLE_WAV,
                title=title,
                target_language="en",
                transcriber=lambda _p: {
                    "text": "Alice will deploy API by Dec 15. Bob will send docs by Dec 16.",
                    "language": "english",
                    "duration_seconds": 5.0,
                    "segments": [
                        {
                            "start": 0.0,
                            "end": 5.0,
                            "text": "Alice will deploy API by Dec 15. Bob will send docs by Dec 16.",
                        }
                    ],
                },
            )

    def test_meeting_with_multiple_followups_assignees_and_deadlines(self):
        ai_payload = {
            "action_items": [
                {
                    "task": "Deploy API to staging",
                    "assigned_to": "Alice",
                    "deadline": "2026-12-15",
                    "status": "pending",
                },
                {
                    "task": "Send release docs",
                    "assigned_to": "Bob",
                    "deadline": "2026-12-16",
                    "status": "in progress",
                },
            ],
            "decisions": [
                {"decision": "Release v2.1 after staging verification"},
            ],
            "follow_up_items": [
                {
                    "description": "Review staging telemetry metrics",
                    "follow_up_date": "2026-12-18",
                },
                {
                    "description": "Confirm customer sign-off",
                    "follow_up_date": "2026-12-20",
                },
            ],
            "next_meeting": {
                "suggested": True,
                "is_confirmed": True,
                "date": "2026-12-21",
                "time": "10:00",
                "reason": "Post-release review",
            },
        }

        details = self._run_pipeline_with_ai_json("Multi Follow-up Sync", ai_payload)
        mid = details["meeting"]["id"]
        status_info = meeting_repository.get_processing_status(mid)

        self.assertEqual(details["meeting"]["status"], "completed")
        self.assertEqual(status_info["status"], "completed")
        self.assertEqual(status_info["progress_percentage"], 100.0)
        self.assertIsNotNone(details["transcript"])
        self.assertIsNotNone(details["summary"])
        self.assertEqual(len(details["action_items"]), 2)
        self.assertEqual(
            {(a["assigned_to"], a["deadline"]) for a in details["action_items"]},
            {("Alice", "2026-12-15"), ("Bob", "2026-12-16")},
        )
        self.assertEqual(len(details["decisions"]), 1)
        self.assertEqual(len(details["follow_ups"]), 2)
        self.assertEqual(
            [(f["description"], f["follow_up_date"]) for f in details["follow_ups"]],
            [
                ("Review staging telemetry metrics", "2026-12-18"),
                ("Confirm customer sign-off", "2026-12-20"),
            ],
        )

    def test_meeting_with_no_followups_empty_array(self):
        ai_payload = {
            "action_items": [
                {
                    "task": "Archive Q4 notes",
                    "assigned_to": "Keerthi",
                    "deadline": "2026-12-14",
                    "status": "pending",
                }
            ],
            "decisions": [{"decision": "Close Q4 sprint"}],
            "follow_up_items": [],
            "next_meeting": {"suggested": False, "date": None, "reason": None},
        }

        details = self._run_pipeline_with_ai_json("No Follow-ups Sync", ai_payload)
        mid = details["meeting"]["id"]
        status_info = meeting_repository.get_processing_status(mid)

        self.assertEqual(details["meeting"]["status"], "completed")
        self.assertEqual(status_info["progress_percentage"], 100.0)
        self.assertEqual(len(details["action_items"]), 1)
        self.assertEqual(len(details["decisions"]), 1)
        self.assertEqual(details["follow_ups"], [])

    def test_ai_response_missing_follow_up_items_completes_without_fabricating(self):
        # Reproduces Meeting 90 AI response where follow_up_items key is omitted
        ai_payload_missing = {
            "action_items": [
                {
                    "task": "Finalize onboarding checklist",
                    "assigned_to": "Alice",
                    "deadline": "2026-12-19",
                    "status": "pending",
                }
            ],
            "decisions": [{"decision": "Adopt weekly status digest"}],
            "next_meeting": {"suggested": False, "date": None, "reason": None},
        }

        details = self._run_pipeline_with_ai_json("Missing Follow-up Key", ai_payload_missing)
        mid = details["meeting"]["id"]
        status_info = meeting_repository.get_processing_status(mid)

        self.assertEqual(details["meeting"]["status"], "completed")
        self.assertEqual(status_info["status"], "completed")
        self.assertEqual(status_info["progress_percentage"], 100.0)
        self.assertIn("Alice will deploy API", details["transcript"]["original_transcript"])
        self.assertIn("Discussed roadmap", details["summary"]["original_summary"])
        self.assertEqual(len(details["action_items"]), 1)
        self.assertEqual(len(details["decisions"]), 1)
        self.assertEqual(details["follow_ups"], [])

    def test_malformed_follow_up_items_isolated_without_losing_other_sections(self):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = MagicMock(
            choices=[
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "action_items": [
                                    {
                                        "task": "Verify backups",
                                        "assigned_to": "Bob",
                                        "deadline": "2026-12-20",
                                        "status": "unknown_status",
                                    }
                                ],
                                "decisions": [{"decision": "Keep daily backups"}],
                                "follow_up_items": "not-a-list-malformed",
                            }
                        )
                    )
                )
            ]
        )

        with patch("app.action_extractor.get_groq_client", return_value=mock_client):
            extracted = action_extractor.extract_meeting_actions("Bob will verify backups.")

        self.assertEqual(extracted["follow_up_items"], [])
        self.assertEqual(len(extracted["action_items"]), 1)
        self.assertEqual(extracted["action_items"][0]["status"], "pending")
        self.assertEqual(len(extracted["decisions"]), 1)
        self.assertFalse(extracted["next_meeting"]["suggested"])


if __name__ == "__main__":
    unittest.main()
