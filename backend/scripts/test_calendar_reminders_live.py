from app.calendar_repository import (
    confirm_meeting_suggestion,
    delete_calendar_event,
    extract_and_save_meeting_suggestion,
    list_calendar_events,
)
from app.database import get_connection
from app.init_db import create_tables
from app.meeting_repository import create_meeting, delete_meeting, save_complete_meeting
from app.reminder_repository import (
    list_notifications,
    set_notification_read_status,
    sync_meeting_reminders,
)
from app.reminder_scheduler import process_due_reminders
from app.user_repository import create_user, delete_user


def run_live_phase9_test():
    create_tables()
    temp_user_ids = []
    temp_meeting_ids = []
    temp_event_ids = []

    try:
        # 1. Create a user in Asia/Kolkata preferring Telugu ('te')
        user = create_user(
            name="Phase 9 Live User",
            email="phase9.live@example.com",
            preferred_language="te",
            timezone="Asia/Kolkata",
        )
        temp_user_ids.append(user["id"])

        # 2. Create a temporary meeting with overdue action item + next meeting suggestion
        meeting = create_meeting(
            title="Live Phase 9 Sprint Review",
            user_id=user["id"],
            status="completed",
        )
        temp_meeting_ids.append(meeting["id"])

        save_complete_meeting(
            meeting["id"],
            {
                "original_transcript": "Keerthi: Submit the architecture report and let's meet on 2030-08-15 at 11:00.",
                "translated_transcript": "కీర్తి: ఆర్కిటెక్చర్ నివేదికను సమర్పించండి.",
                "original_summary": "Summary",
                "translated_summary": "సారాంశం",
                "original_actions": {
                    "action_items": [
                        {
                            "task": "Submit architecture report",
                            "assigned_to": "Keerthi",
                            "deadline": "2024-02-01",
                            "status": "pending",
                        }
                    ],
                    "decisions": [],
                    "follow_up_items": [],
                },
            },
            "te",
        )

        # 3. Save AI suggestion (not yet confirmed) -> confirm into calendar event
        suggestion = extract_and_save_meeting_suggestion(
            meeting["id"],
            {
                "suggested": True,
                "is_confirmed": False,
                "date": "2030-08-15",
                "time": "11:00",
                "reason": "Architecture follow-up",
            },
            user_id=user["id"],
        )
        assert suggestion["approval_status"] == "pending"
        assert len(list_calendar_events(user_id=user["id"])) == 0

        confirmed = confirm_meeting_suggestion(suggestion["id"], end_time="12:00")
        event = confirmed["calendar_event"]
        temp_event_ids.append(event["id"])
        assert event["timezone"] == "Asia/Kolkata"
        assert event["start_at_utc"] == "2030-08-15 05:30:00"

        # 4. Sync reminders (overdue task + upcoming meeting) & run scheduler with real Groq translation
        synced = sync_meeting_reminders(meeting["id"], user_id=user["id"])
        assert len(synced["created"]) == 2

        sched_res = process_due_reminders(translate_notifications=True)
        assert sched_res["sent"] >= 1

        notifs = list_notifications(user_id=user["id"])
        assert len(notifs) >= 1
        notif = notifs[0]
        assert notif["language_code"] == "te"
        assert notif["is_read"] is False
        print("Localized Telugu notification:", notif["title"], "|", notif["message"])

        read_notif = set_notification_read_status(notif["id"], True)
        assert read_notif["is_read"] is True

        print("SUCCESS: Live Phase 9 calendar, reminder, and multilingual notification test passed!")

    finally:
        for eid in temp_event_ids:
            try:
                delete_calendar_event(eid)
            except Exception:
                pass
        for mid in temp_meeting_ids:
            try:
                delete_meeting(mid)
            except Exception:
                pass
        for uid in temp_user_ids:
            try:
                delete_user(uid)
            except Exception:
                pass
        conn = get_connection()
        try:
            conn.execute("DELETE FROM translation_cache")
            conn.commit()
        finally:
            conn.close()
        print("Temporary Phase 9 live test records cleaned up.")


if __name__ == "__main__":
    run_live_phase9_test()
