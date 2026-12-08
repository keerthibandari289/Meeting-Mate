from datetime import datetime, timedelta
import threading

from app.database import DuplicateRecordError, get_connection
from app.reminder_repository import create_notification
from app.timezone_utils import utc_now_str

_REMINDER_TO_NOTIFICATION_TYPE = {
    "upcoming_meeting": "upcoming_meeting",
    "action_item": "task_deadline",
    "task_deadline": "task_deadline",
    "overdue_task": "overdue_task",
    "follow_up": "follow_up",
    "next_meeting": "upcoming_meeting",
    "custom": "reminder",
}

_PROCESS_LOCK = threading.Lock()
_SCHEDULER_REGISTRY_LOCK = threading.Lock()
_ACTIVE_SCHEDULER = None


def process_due_reminders(now_utc=None, translate_notifications=True, user_id=None):
    """Process due and missed pending reminders from SQLite without duplicate delivery."""

    with _PROCESS_LOCK:
        return _process_due_reminders_locked(
            now_utc=now_utc,
            translate_notifications=translate_notifications,
            user_id=user_id,
        )


def _process_due_reminders_locked(
    now_utc=None,
    translate_notifications=True,
    user_id=None,
):
    current_utc_str = now_utc or utc_now_str()
    current_dt = datetime.strptime(current_utc_str, "%Y-%m-%d %H:%M:%S")
    missed_cutoff = (current_dt - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        if user_id is not None:
            cursor.execute(
                """
                SELECT *
                FROM reminders
                WHERE status = 'pending' AND remind_at_utc <= ? AND user_id = ?
                ORDER BY remind_at_utc ASC, id ASC
                """,
                (current_utc_str, user_id),
            )
        else:
            cursor.execute(
                """
                SELECT *
                FROM reminders
                WHERE status = 'pending' AND remind_at_utc <= ?
                ORDER BY remind_at_utc ASC, id ASC
                """,
                (current_utc_str,),
            )
        due_reminders = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    sent_count = 0
    failed_count = 0
    missed_count = 0
    notifications_created = []

    for reminder in due_reminders:
        is_missed = reminder["remind_at_utc"] < missed_cutoff

        # Atomically claim the reminder so concurrent ticks or restarts cannot double-send.
        claim_conn = get_connection()
        try:
            claim_cursor = claim_conn.cursor()
            claim_cursor.execute(
                """
                UPDATE reminders
                SET status = 'sent',
                    sent_at = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'pending'
                """,
                (current_utc_str, reminder["id"]),
            )
            claim_conn.commit()
            if claim_cursor.rowcount != 1:
                continue
        finally:
            claim_conn.close()

        notif_type = _REMINDER_TO_NOTIFICATION_TYPE.get(
            reminder["reminder_type"], "reminder"
        )
        message = reminder["message"]
        if is_missed:
            missed_count += 1
            message = f"[Missed reminder] {message}"

        try:
            notif = create_notification(
                notification_type=notif_type,
                title=reminder["title"],
                message=message,
                user_id=reminder.get("user_id"),
                meeting_id=reminder.get("meeting_id"),
                reminder_id=reminder["id"],
                translate=translate_notifications,
            )
            notifications_created.append(notif)
            sent_count += 1
        except DuplicateRecordError:
            sent_count += 1
        except Exception as error:
            fail_conn = get_connection()
            try:
                fail_conn.execute(
                    """
                    UPDATE reminders
                    SET status = 'failed',
                        error_message = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (str(error), reminder["id"]),
                )
                fail_conn.commit()
            finally:
                fail_conn.close()
            failed_count += 1

    return {
        "checked_at_utc": current_utc_str,
        "due_found": len(due_reminders),
        "sent": sent_count,
        "failed": failed_count,
        "missed_count": missed_count,
        "notifications_created": len(notifications_created),
    }


class ReminderScheduler:
    """Singleton-guarded SQLite-backed background reminder scheduler surviving restarts."""

    def __init__(self, poll_interval_seconds=30.0):
        self.poll_interval_seconds = poll_interval_seconds
        self._stop_event = threading.Event()
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        global _ACTIVE_SCHEDULER
        with _SCHEDULER_REGISTRY_LOCK:
            if _ACTIVE_SCHEDULER is not None and _ACTIVE_SCHEDULER.is_running():
                if _ACTIVE_SCHEDULER is not self:
                    raise RuntimeError(
                        "Another ReminderScheduler instance is already running in this process."
                    )
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="meeting-mate-reminder-scheduler",
                daemon=True,
            )
            _ACTIVE_SCHEDULER = self
            self._thread.start()

    def stop(self, timeout=2.0):
        global _ACTIVE_SCHEDULER
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None
        with _SCHEDULER_REGISTRY_LOCK:
            if _ACTIVE_SCHEDULER is self:
                _ACTIVE_SCHEDULER = None

    def _run_loop(self):
        # Run an immediate catch-up tick on startup to handle reminders missed while offline.
        while not self._stop_event.is_set():
            try:
                process_due_reminders()
            except Exception:
                pass
            self._stop_event.wait(self.poll_interval_seconds)
