from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import api as api_module
from app import auth, database, init_db, meeting_repository, reminder_scheduler, uploads, user_repository
from app.calendar_repository import extract_and_save_meeting_suggestion
from app.reminder_repository import create_reminder, list_notifications

SAMPLE_WAV = Path(__file__).resolve().parents[1] / "samples" / "meeting-90s.wav"


class CalendarRemindersPhase9Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.db_path = self.temp_path / "test_phase9.db"
        self.upload_dir = self.temp_path / "uploads"

        self.db_patch = patch.object(database, "DATABASE_PATH", self.db_path)
        self.upload_dir_patch = patch.object(uploads, "UPLOAD_DIR", self.upload_dir)
        self.api_upload_dir_patch = patch.object(api_module, "UPLOAD_DIR", self.upload_dir)

        self.db_patch.start()
        self.upload_dir_patch.start()
        self.api_upload_dir_patch.start()

        init_db.create_tables()
        self.client = TestClient(
            api_module.create_app(enable_scheduler=False),
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.api_upload_dir_patch.stop()
        self.upload_dir_patch.stop()
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _register_and_auth(
        self,
        name,
        email,
        preferred_language="en",
        timezone="UTC",
    ):
        user = user_repository.create_user(
            name=name,
            email=email,
            preferred_language=preferred_language,
            timezone=timezone,
            password_hash=auth.hash_password("StrongPassword123!"),
            email_verified=1,
        )
        token, _ = auth.create_access_token(user["id"], user["email"])
        return user, {"Authorization": f"Bearer {token}"}

    def test_calendar_crud_views_date_range_and_timezones(self):
        user, headers = self._register_and_auth(
            name="Keerthi",
            email="k@example.com",
            preferred_language="en",
            timezone="Asia/Kolkata",
        )
        self.assertEqual(user["timezone"], "Asia/Kolkata")

        tz_patch = self.client.patch(
            f"/users/{user['id']}/timezone",
            json={"timezone": "Asia/Kolkata"},
            headers=headers,
        )
        self.assertEqual(tz_patch.status_code, 200)

        bad_tz = self.client.patch(
            f"/users/{user['id']}/timezone",
            json={"timezone": "Invalid/Zone"},
            headers=headers,
        )
        self.assertEqual(bad_tz.status_code, 400)

        meeting = meeting_repository.create_meeting("Calendar Sync", user_id=user["id"], status="completed")

        # Past event (2025-01-10 14:30 IST -> 09:00 UTC)
        past_res = self.client.post(
            "/calendar/events",
            json={
                "title": "Past Kickoff",
                "event_date": "2025-01-10",
                "start_time": "14:30",
                "end_time": "15:30",
                "description": "Initial meeting",
                "user_id": user["id"],
                "meeting_id": meeting["id"],
            },
            headers=headers,
        )
        self.assertEqual(past_res.status_code, 201, past_res.text)
        past_event = past_res.json()
        self.assertEqual(past_event["timezone"], "Asia/Kolkata")
        self.assertEqual(past_event["start_at_utc"], "2025-01-10 09:00:00")

        # Upcoming event (2030-05-20 10:00 IST)
        up_res = self.client.post(
            "/calendar/events",
            json={
                "title": "Future Roadmap",
                "event_date": "2030-05-20",
                "start_time": "10:00",
                "end_time": "11:00",
                "user_id": user["id"],
            },
            headers=headers,
        )
        self.assertEqual(up_res.status_code, 201)
        up_event = up_res.json()

        # Duplicate event blocked (409)
        dup_res = self.client.post(
            "/calendar/events",
            json={
                "title": "Future Roadmap",
                "event_date": "2030-05-20",
                "start_time": "10:00",
                "end_time": "11:00",
                "user_id": user["id"],
            },
            headers=headers,
        )
        self.assertEqual(dup_res.status_code, 409)

        # Invalid time range rejected (400)
        bad_time = self.client.post(
            "/calendar/events",
            json={
                "title": "Bad Time",
                "event_date": "2030-05-21",
                "start_time": "12:00",
                "end_time": "11:00",
            },
            headers=headers,
        )
        self.assertEqual(bad_time.status_code, 400)

        # Views: upcoming, past, date, date range
        upcoming = self.client.get(
            "/calendar/events",
            params={"view": "upcoming"},
            headers=headers,
        ).json()
        self.assertEqual([e["id"] for e in upcoming["events"]], [up_event["id"]])

        past = self.client.get(
            "/calendar/events",
            params={"view": "past"},
            headers=headers,
        ).json()
        self.assertEqual([e["id"] for e in past["events"]], [past_event["id"]])

        by_date = self.client.get(
            "/calendar/events",
            params={"date": "2030-05-20"},
            headers=headers,
        ).json()
        self.assertEqual(by_date["count"], 1)

        by_range = self.client.get(
            "/calendar/events",
            params={"start_date": "2025-01-01", "end_date": "2025-12-31"},
            headers=headers,
        ).json()
        self.assertEqual(by_range["count"], 1)

        # Update & delete
        updated = self.client.patch(
            f"/calendar/events/{up_event['id']}",
            json={"title": "Future Roadmap Updated", "status": "tentative"},
            headers=headers,
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "Future Roadmap Updated")

        deleted = self.client.delete(f"/calendar/events/{past_event['id']}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(
            self.client.get(f"/calendar/events/{past_event['id']}", headers=headers).status_code,
            404,
        )

    def test_ai_next_meeting_suggestion_requires_user_confirmation(self):
        user, headers = self._register_and_auth(
            name="Host",
            email="host@example.com",
            timezone="UTC",
        )
        meeting = meeting_repository.create_meeting(
            "Quarterly Review",
            user_id=user["id"],
            status="completed",
        )
        meeting_repository.save_transcript(
            meeting["id"],
            "Let's meet again on 2030-06-15 at 14:00 to review deployment metrics.",
            "Let's meet again on 2030-06-15 at 14:00 to review deployment metrics.",
            "en",
        )

        # 1. Extract suggestion via API (mocking LLM extraction)
        with patch(
            "app.api.extract_meeting_actions",
            return_value={
                "action_items": [],
                "decisions": [],
                "follow_up_items": [],
                "next_meeting": {
                    "suggested": True,
                    "is_confirmed": False,
                    "date": "2030-06-15",
                    "time": "14:00",
                    "reason": "Review deployment metrics",
                },
            },
        ):
            ext = self.client.post(
                f"/meetings/{meeting['id']}/suggestions/extract",
                headers=headers,
            )
            self.assertEqual(ext.status_code, 200, ext.text)
            suggestions = ext.json()["suggestions"]
            self.assertEqual(len(suggestions), 1)
            suggestion = suggestions[0]
            self.assertEqual(suggestion["approval_status"], "pending")
            self.assertEqual(suggestion["is_confirmed_in_transcript"], 0)

        # Ensure NO calendar event was auto-created before user approval
        events_before = self.client.get("/calendar/events", headers=headers).json()
        self.assertEqual(events_before["count"], 0)

        # 2. User explicitly confirms suggestion -> creates calendar event
        confirm = self.client.post(
            f"/suggestions/{suggestion['id']}/confirm",
            json={"end_time": "15:00"},
            headers=headers,
        )
        self.assertEqual(confirm.status_code, 200, confirm.text)
        body = confirm.json()
        self.assertEqual(body["suggestion"]["approval_status"], "confirmed")
        self.assertEqual(body["calendar_event"]["event_date"], "2030-06-15")
        self.assertEqual(body["calendar_event"]["start_time"], "14:00:00")
        self.assertEqual(body["calendar_event"]["end_time"], "15:00:00")

        # Duplicate confirmation blocked (409)
        dup_confirm = self.client.post(
            f"/suggestions/{suggestion['id']}/confirm",
            json={"end_time": "15:00"},
            headers=headers,
        )
        self.assertEqual(dup_confirm.status_code, 409)

        # 3. Tentative suggestion without date can be rejected cleanly
        tentative = extract_and_save_meeting_suggestion(
            meeting["id"],
            {
                "suggested": True,
                "is_confirmed": False,
                "date": None,
                "time": None,
                "reason": "Optional design sync",
            },
            user_id=user["id"],
        )
        rej = self.client.post(f"/suggestions/{tentative['id']}/reject", headers=headers)
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.json()["approval_status"], "rejected")

    def test_reminders_crud_sync_duplicate_prevention_and_restart_scheduler(self):
        user, headers = self._register_and_auth(
            name="Bhumika",
            email="bhumika@example.com",
            preferred_language="hi",
            timezone="Asia/Kolkata",
        )
        meeting = meeting_repository.create_meeting(
            "Launch Prep",
            user_id=user["id"],
            status="completed",
        )
        meeting_repository.save_action_items(
            meeting["id"],
            [
                {
                    "task": "Submit security checklist",
                    "assigned_to": "Bhumika",
                    "deadline": "2024-01-15",  # Overdue
                    "status": "pending",
                },
                {
                    "task": "Prepare release notes",
                    "assigned_to": "Bhumika",
                    "deadline": "2030-09-01",  # Future deadline
                    "status": "pending",
                },
            ],
        )
        meeting_repository.save_follow_ups(
            meeting["id"],
            [{"description": "Post-launch retrospective", "follow_up_date": "2030-09-10"}],
        )

        # Sync reminders for meeting
        sync1 = self.client.post(f"/reminders/sync-meeting/{meeting['id']}", headers=headers)
        self.assertEqual(sync1.status_code, 200, sync1.text)
        self.assertEqual(len(sync1.json()["created"]), 3)
        self.assertEqual(sync1.json()["skipped_duplicates"], 0)

        # Re-sync skips all duplicates
        sync2 = self.client.post(f"/reminders/sync-meeting/{meeting['id']}", headers=headers)
        self.assertEqual(sync2.status_code, 200)
        self.assertEqual(len(sync2.json()["created"]), 0)
        self.assertEqual(sync2.json()["skipped_duplicates"], 3)

        # Manual reminder CRUD + duplicate block
        manual_res = self.client.post(
            "/reminders",
            json={
                "reminder_type": "custom",
                "title": "Check server metrics",
                "message": "Inspect CPU and memory before demo.",
                "remind_at": "2024-05-01 09:00:00",  # Past -> simulates missed reminder across restart
                "user_id": user["id"],
                "meeting_id": meeting["id"],
            },
            headers=headers,
        )
        self.assertEqual(manual_res.status_code, 201)
        manual = manual_res.json()

        dup_manual = self.client.post(
            "/reminders",
            json={
                "reminder_type": "custom",
                "title": "Check server metrics",
                "message": "Inspect CPU and memory before demo.",
                "remind_at": "2024-05-01 09:00:00",
                "user_id": user["id"],
                "meeting_id": meeting["id"],
            },
            headers=headers,
        )
        self.assertEqual(dup_manual.status_code, 409)

        # Simulate application restart: new FastAPI app instance with scheduler enabled runs catch-up
        with patch(
            "app.reminder_repository.translate_notification_text",
            side_effect=lambda txt, lang: f"[{lang}] {txt}",
        ):
            restarted_app = api_module.create_app(enable_scheduler=True)
            with TestClient(restarted_app, raise_server_exceptions=False) as restarted_client:
                # Explicitly trigger due processing too (idempotent, no duplicate delivery)
                run_res = restarted_client.post("/reminders/process-due", headers=headers)
                self.assertEqual(run_res.status_code, 200)

                # Verify overdue + missed reminders were sent and localized in user's preferred language ('hi')
                sent_list = restarted_client.get(
                    "/reminders",
                    params={"user_id": user["id"], "status": "sent"},
                    headers=headers,
                ).json()
                self.assertGreaterEqual(sent_list["count"], 2)

                notifs = restarted_client.get(
                    "/notifications",
                    params={"user_id": user["id"]},
                    headers=headers,
                ).json()
                self.assertEqual(notifs["count"], sent_list["count"])
                self.assertEqual(notifs["unread_count"], sent_list["count"])
                first_notif = notifs["notifications"][0]
                self.assertEqual(first_notif["language_code"], "hi")
                self.assertTrue(first_notif["message"].startswith("[hi] "))

                # Mark read & unread
                read_res = restarted_client.patch(
                    f"/notifications/{first_notif['id']}/read",
                    headers=headers,
                )
                self.assertEqual(read_res.status_code, 200)
                self.assertTrue(read_res.json()["is_read"])

                unread_count = restarted_client.get(
                    "/notifications/unread-count",
                    params={"user_id": user["id"]},
                    headers=headers,
                ).json()["unread_count"]
                self.assertEqual(unread_count, notifs["count"] - 1)

                unread_res = restarted_client.patch(
                    f"/notifications/{first_notif['id']}/unread",
                    headers=headers,
                )
                self.assertEqual(unread_res.status_code, 200)
                self.assertFalse(unread_res.json()["is_read"])

                # Complete and delete a pending reminder
                pending_list = restarted_client.get(
                    "/reminders",
                    params={"user_id": user["id"], "status": "pending"},
                    headers=headers,
                ).json()
                self.assertGreaterEqual(pending_list["count"], 1)
                pending_id = pending_list["reminders"][0]["id"]

                comp = restarted_client.post(f"/reminders/{pending_id}/complete", headers=headers)
                self.assertEqual(comp.status_code, 200)
                self.assertEqual(comp.json()["status"], "completed")

                rem_del = restarted_client.delete(f"/reminders/{manual['id']}", headers=headers)
                self.assertEqual(rem_del.status_code, 200)

    def test_notification_graceful_translation_fallback(self):
        user, headers = self._register_and_auth(
            name="Fallback User",
            email="fb@example.com",
            preferred_language="ta",
        )

        with patch(
            "app.reminder_repository.translate_notification_text",
            side_effect=RuntimeError("Groq unavailable"),
        ):
            res = self.client.post(
                "/notifications",
                json={
                    "notification_type": "meeting_update",
                    "title": "Meeting updated",
                    "message": "Schedule moved to 16:00.",
                    "user_id": user["id"],
                },
                headers=headers,
            )
            self.assertEqual(res.status_code, 201)
            body = res.json()
            self.assertEqual(body["language_code"], "en")
            self.assertEqual(body["message"], "Schedule moved to 16:00.")


if __name__ == "__main__":
    unittest.main()
