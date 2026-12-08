from datetime import datetime, timedelta, timezone as dt_timezone
import sqlite3

from app.database import (
    DatabaseError,
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.language_config import SUPPORTED_LANGUAGES
from app.timezone_utils import parse_date_string, parse_local_datetime, utc_now_str, validate_timezone
from app.translation import translate_notification_text
from app.user_repository import get_user_preferred_language, get_user_timezone

ALLOWED_REMINDER_TYPES = {
    "upcoming_meeting",
    "action_item",
    "task_deadline",
    "overdue_task",
    "follow_up",
    "next_meeting",
    "custom",
}

ALLOWED_REMINDER_STATUSES = {"pending", "sent", "completed", "failed"}

ALLOWED_NOTIFICATION_TYPES = {
    "upcoming_meeting",
    "task_deadline",
    "overdue_task",
    "follow_up",
    "meeting_update",
    "reminder",
    "system",
}


def _validate_positive_id(value, field_name):
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValidationError(f"{field_name} must be a positive integer.")
    return value


def _ensure_fk_targets(
    cursor,
    user_id=None,
    meeting_id=None,
    action_item_id=None,
    follow_up_id=None,
    calendar_event_id=None,
):
    if user_id is not None:
        cursor.execute("SELECT id FROM users WHERE id = ?", (user_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("User not found.")
    if meeting_id is not None:
        cursor.execute("SELECT id FROM meetings WHERE id = ?", (meeting_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Meeting not found.")
    if action_item_id is not None:
        cursor.execute("SELECT id FROM action_items WHERE id = ?", (action_item_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Action item not found.")
    if follow_up_id is not None:
        cursor.execute("SELECT id FROM follow_ups WHERE id = ?", (follow_up_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Follow-up item not found.")
    if calendar_event_id is not None:
        cursor.execute("SELECT id FROM calendar_events WHERE id = ?", (calendar_event_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Calendar event not found.")


def _resolve_reminder_timezone(tz_name, user_id):
    if tz_name is not None:
        return validate_timezone(tz_name)
    if user_id is not None:
        return get_user_timezone(user_id)
    return "UTC"


def _compute_dedup_key(
    reminder_type,
    user_id,
    meeting_id,
    action_item_id,
    follow_up_id,
    calendar_event_id,
    title,
    remind_at_utc,
    custom_key=None,
):
    if custom_key is not None:
        cleaned = str(custom_key).strip()
        return cleaned or None
    return (
        f"{reminder_type}:u{user_id or 0}:m{meeting_id or 0}:"
        f"a{action_item_id or 0}:f{follow_up_id or 0}:c{calendar_event_id or 0}:"
        f"{title.strip().lower()}:{remind_at_utc}"
    )


def create_reminder(
    reminder_type,
    title,
    message,
    remind_at,
    timezone=None,
    user_id=None,
    meeting_id=None,
    action_item_id=None,
    follow_up_id=None,
    calendar_event_id=None,
    dedup_key=None,
):
    """Create a persistent SQLite reminder with timezone conversion and duplicate prevention."""

    if reminder_type not in ALLOWED_REMINDER_TYPES:
        raise ValidationError(f"Invalid reminder_type: {reminder_type}")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Reminder title cannot be empty.")
    if not isinstance(message, str) or not message.strip():
        raise ValidationError("Reminder message cannot be empty.")

    v_user = _validate_positive_id(user_id, "user_id") if user_id is not None else None
    v_meeting = _validate_positive_id(meeting_id, "meeting_id") if meeting_id is not None else None
    v_action = _validate_positive_id(action_item_id, "action_item_id") if action_item_id is not None else None
    v_follow = _validate_positive_id(follow_up_id, "follow_up_id") if follow_up_id is not None else None
    v_event = _validate_positive_id(calendar_event_id, "calendar_event_id") if calendar_event_id is not None else None

    resolved_tz = _resolve_reminder_timezone(timezone, v_user)
    local_str, utc_str = parse_local_datetime(remind_at, resolved_tz, "remind_at")

    computed_dedup = _compute_dedup_key(
        reminder_type,
        v_user,
        v_meeting,
        v_action,
        v_follow,
        v_event,
        title,
        utc_str,
        custom_key=dedup_key,
    )

    connection = get_connection()
    try:
        cursor = connection.cursor()
        _ensure_fk_targets(
            cursor,
            user_id=v_user,
            meeting_id=v_meeting,
            action_item_id=v_action,
            follow_up_id=v_follow,
            calendar_event_id=v_event,
        )

        if computed_dedup is not None:
            cursor.execute(
                "SELECT id FROM reminders WHERE dedup_key = ?",
                (computed_dedup,),
            )
            if cursor.fetchone() is not None:
                raise DuplicateRecordError("A matching reminder already exists.")

        cursor.execute(
            """
            INSERT INTO reminders (
                user_id,
                meeting_id,
                action_item_id,
                follow_up_id,
                calendar_event_id,
                reminder_type,
                title,
                message,
                remind_at_local,
                timezone,
                remind_at_utc,
                status,
                dedup_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                v_user,
                v_meeting,
                v_action,
                v_follow,
                v_event,
                reminder_type,
                title.strip(),
                message.strip(),
                local_str,
                resolved_tz,
                utc_str,
                computed_dedup,
            ),
        )
        reminder_id = cursor.lastrowid
        connection.commit()

        cursor.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,))
        return dict(cursor.fetchone())

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise
    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError("Duplicate reminder record.") from error
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create reminder: {error}") from error
    finally:
        connection.close()


def get_reminder_by_id(reminder_id):
    validated_id = _validate_positive_id(reminder_id, "reminder_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM reminders WHERE id = ?", (validated_id,))
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve reminder: {error}") from error
    finally:
        connection.close()


def list_reminders(user_id=None, meeting_id=None, status=None, reminder_type=None):
    conditions = []
    params = []

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))
    if meeting_id is not None:
        conditions.append("meeting_id = ?")
        params.append(_validate_positive_id(meeting_id, "meeting_id"))
    if status is not None:
        if status not in ALLOWED_REMINDER_STATUSES:
            raise ValidationError(f"Invalid reminder status: {status}")
        conditions.append("status = ?")
        params.append(status)
    if reminder_type is not None:
        if reminder_type not in ALLOWED_REMINDER_TYPES:
            raise ValidationError(f"Invalid reminder_type: {reminder_type}")
        conditions.append("reminder_type = ?")
        params.append(reminder_type)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT * FROM reminders
            {where_clause}
            ORDER BY remind_at_utc ASC, id ASC
            """,
            params,
        )
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list reminders: {error}") from error
    finally:
        connection.close()


def update_reminder(
    reminder_id,
    title=None,
    message=None,
    remind_at=None,
    timezone=None,
    status=None,
):
    """Update a reminder's title, message, schedule, timezone, or status."""

    validated_id = _validate_positive_id(reminder_id, "reminder_id")
    if all(val is None for val in (title, message, remind_at, timezone, status)):
        raise ValidationError("Provide at least one field to update.")

    existing = get_reminder_by_id(validated_id)
    if existing is None:
        raise NotFoundError("Reminder not found.")

    new_title = existing["title"]
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("Reminder title cannot be empty.")
        new_title = title.strip()

    new_message = existing["message"]
    if message is not None:
        if not isinstance(message, str) or not message.strip():
            raise ValidationError("Reminder message cannot be empty.")
        new_message = message.strip()

    new_tz = validate_timezone(timezone) if timezone is not None else existing["timezone"]
    new_local = existing["remind_at_local"]
    new_utc = existing["remind_at_utc"]
    if remind_at is not None:
        new_local, new_utc = parse_local_datetime(remind_at, new_tz, "remind_at")
    elif timezone is not None:
        new_local, new_utc = parse_local_datetime(existing["remind_at_local"], new_tz, "remind_at")

    new_status = existing["status"]
    if status is not None:
        if status not in ALLOWED_REMINDER_STATUSES:
            raise ValidationError(f"Invalid reminder status: {status}")
        new_status = status

    completed_at = existing["completed_at"]
    if new_status == "completed" and not completed_at:
        completed_at = utc_now_str()
    elif new_status != "completed":
        completed_at = None

    connection = get_connection()
    try:
        connection.execute(
            """
            UPDATE reminders
            SET title = ?,
                message = ?,
                remind_at_local = ?,
                timezone = ?,
                remind_at_utc = ?,
                status = ?,
                completed_at = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                new_title,
                new_message,
                new_local,
                new_tz,
                new_utc,
                new_status,
                completed_at,
                validated_id,
            ),
        )
        connection.commit()
        return get_reminder_by_id(validated_id)
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update reminder: {error}") from error
    finally:
        connection.close()


def complete_reminder(reminder_id):
    return update_reminder(reminder_id, status="completed")


def delete_reminder(reminder_id):
    validated_id = _validate_positive_id(reminder_id, "reminder_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id FROM reminders WHERE id = ?", (validated_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Reminder not found.")
        cursor.execute("DELETE FROM reminders WHERE id = ?", (validated_id,))
        connection.commit()
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to delete reminder: {error}") from error
    finally:
        connection.close()


def sync_meeting_reminders(meeting_id, user_id=None, timezone=None, now_utc=None):
    """Create non-duplicate reminders for a meeting's pending/overdue action items, follow-ups, and calendar events."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    current_utc = now_utc or utc_now_str()
    current_date = current_utc[:10]

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM meetings WHERE id = ?", (validated_meeting_id,))
        meeting = cursor.fetchone()
        if meeting is None:
            raise NotFoundError("Meeting not found.")

        resolved_user_id = user_id if user_id is not None else meeting["user_id"]
        resolved_tz = _resolve_reminder_timezone(timezone, resolved_user_id)

        cursor.execute(
            "SELECT * FROM action_items WHERE meeting_id = ? AND status != 'completed'",
            (validated_meeting_id,),
        )
        action_items = [dict(row) for row in cursor.fetchall()]

        cursor.execute(
            "SELECT * FROM follow_ups WHERE meeting_id = ?",
            (validated_meeting_id,),
        )
        follow_ups = [dict(row) for row in cursor.fetchall()]

        cursor.execute(
            """
            SELECT * FROM calendar_events
            WHERE meeting_id = ? AND status = 'confirmed' AND start_at_utc >= ?
            """,
            (validated_meeting_id, current_utc),
        )
        events = [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()

    created = []
    skipped = 0

    for item in action_items:
        deadline = (item.get("deadline") or "").strip()
        is_iso_date = False
        try:
            if deadline:
                parse_date_string(deadline, "deadline")
                is_iso_date = True
        except ValidationError:
            is_iso_date = False

        if is_iso_date:
            if deadline < current_date:
                r_type = "overdue_task"
                remind_at = current_utc
                title = f"Overdue task: {item['task']}"
                msg = f"Action item '{item['task']}' had deadline {deadline} and is still {item['status']}."
                dedup = f"overdue_task:action_{item['id']}"
            else:
                r_type = "task_deadline"
                remind_at = f"{deadline} 09:00:00"
                title = f"Task deadline: {item['task']}"
                msg = f"Action item '{item['task']}' is due on {deadline}."
                dedup = f"task_deadline:action_{item['id']}:{deadline}"
        else:
            r_type = "action_item"
            remind_at = current_utc
            title = f"Pending action item: {item['task']}"
            msg = f"Pending action item from '{meeting['title']}': {item['task']}."
            dedup = f"action_item:action_{item['id']}"

        try:
            rem = create_reminder(
                reminder_type=r_type,
                title=title,
                message=msg,
                remind_at=remind_at,
                timezone=resolved_tz,
                user_id=resolved_user_id,
                meeting_id=validated_meeting_id,
                action_item_id=item["id"],
                dedup_key=dedup,
            )
            created.append(rem)
        except DuplicateRecordError:
            skipped += 1

    for fu in follow_ups:
        f_date = (fu.get("follow_up_date") or "").strip()
        try:
            if not f_date:
                continue
            parse_date_string(f_date, "follow_up_date")
        except ValidationError:
            continue

        try:
            rem = create_reminder(
                reminder_type="follow_up",
                title=f"Follow-up: {fu['description']}",
                message=f"Follow-up for '{meeting['title']}' scheduled for {f_date}: {fu['description']}",
                remind_at=f"{f_date} 09:00:00",
                timezone=resolved_tz,
                user_id=resolved_user_id,
                meeting_id=validated_meeting_id,
                follow_up_id=fu["id"],
                dedup_key=f"follow_up:fu_{fu['id']}:{f_date}",
            )
            created.append(rem)
        except DuplicateRecordError:
            skipped += 1

    for ev in events:
        ev_start = datetime.strptime(ev["start_at_utc"], "%Y-%m-%d %H:%M:%S")
        remind_dt = ev_start - timedelta(minutes=15)
        try:
            rem = create_reminder(
                reminder_type="upcoming_meeting",
                title=f"Upcoming meeting: {ev['title']}",
                message=f"Meeting '{ev['title']}' starts at {ev['event_date']} {ev['start_time']} ({ev['timezone']}).",
                remind_at=remind_dt.strftime("%Y-%m-%d %H:%M:%S"),
                timezone="UTC",
                user_id=resolved_user_id,
                meeting_id=validated_meeting_id,
                calendar_event_id=ev["id"],
                dedup_key=f"upcoming_meeting:ev_{ev['id']}:{ev['start_at_utc']}",
            )
            created.append(rem)
        except DuplicateRecordError:
            skipped += 1

    return {"created": created, "skipped_duplicates": skipped}


# ------------------------------------------------------------------
# In-App Notifications (Respecting User Preferred Language)
# ------------------------------------------------------------------


def create_notification(
    notification_type,
    title,
    message,
    user_id=None,
    meeting_id=None,
    reminder_id=None,
    language_code=None,
    translate=True,
):
    """Create an in-app notification localized into the user's preferred language."""

    if notification_type not in ALLOWED_NOTIFICATION_TYPES:
        raise ValidationError(f"Invalid notification_type: {notification_type}")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Notification title cannot be empty.")
    if not isinstance(message, str) or not message.strip():
        raise ValidationError("Notification message cannot be empty.")

    v_user = _validate_positive_id(user_id, "user_id") if user_id is not None else None
    v_meeting = _validate_positive_id(meeting_id, "meeting_id") if meeting_id is not None else None
    v_reminder = _validate_positive_id(reminder_id, "reminder_id") if reminder_id is not None else None

    if language_code is not None:
        cleaned_lang = language_code.strip().lower()
        if cleaned_lang not in SUPPORTED_LANGUAGES:
            raise ValidationError(f"Unsupported notification language: {cleaned_lang}")
    elif v_user is not None:
        cleaned_lang = get_user_preferred_language(v_user)
    else:
        cleaned_lang = "en"

    original_title = title.strip()
    original_message = message.strip()
    localized_title = original_title
    localized_message = original_message
    stored_lang = cleaned_lang

    if translate and cleaned_lang != "en":
        try:
            localized_title = translate_notification_text(original_title, cleaned_lang)
            localized_message = translate_notification_text(original_message, cleaned_lang)
        except Exception:
            # Graceful fallback to original English message if translation fails.
            localized_title = original_title
            localized_message = original_message
            stored_lang = "en"

    connection = get_connection()
    try:
        cursor = connection.cursor()
        _ensure_fk_targets(cursor, user_id=v_user, meeting_id=v_meeting)

        if v_reminder is not None:
            cursor.execute("SELECT id FROM reminders WHERE id = ?", (v_reminder,))
            if cursor.fetchone() is None:
                raise NotFoundError("Reminder not found.")
            cursor.execute("SELECT id FROM notifications WHERE reminder_id = ?", (v_reminder,))
            if cursor.fetchone() is not None:
                raise DuplicateRecordError(
                    f"Notification already exists for reminder {v_reminder}."
                )

        cursor.execute(
            """
            INSERT INTO notifications (
                user_id,
                meeting_id,
                reminder_id,
                notification_type,
                title,
                message,
                original_message,
                language_code,
                is_read
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                v_user,
                v_meeting,
                v_reminder,
                notification_type,
                localized_title,
                localized_message,
                original_message,
                stored_lang,
            ),
        )
        notif_id = cursor.lastrowid
        connection.commit()

        cursor.execute("SELECT * FROM notifications WHERE id = ?", (notif_id,))
        row = dict(cursor.fetchone())
        row["is_read"] = bool(row["is_read"])
        return row

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise
    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError("Duplicate notification record.") from error
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create notification: {error}") from error
    finally:
        connection.close()


def list_notifications(user_id=None, is_read=None):
    conditions = []
    params = []

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))
    if is_read is not None:
        conditions.append("is_read = ?")
        params.append(1 if is_read else 0)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT * FROM notifications
            {where_clause}
            ORDER BY created_at DESC, id DESC
            """,
            params,
        )
        rows = []
        for row in cursor.fetchall():
            item = dict(row)
            item["is_read"] = bool(item["is_read"])
            rows.append(item)
        return rows
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list notifications: {error}") from error
    finally:
        connection.close()


def get_unread_notification_count(user_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        if user_id is not None:
            v_user = _validate_positive_id(user_id, "user_id")
            cursor.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (v_user,),
            )
        else:
            cursor.execute("SELECT COUNT(*) FROM notifications WHERE is_read = 0")
        return int(cursor.fetchone()[0])
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to count unread notifications: {error}") from error
    finally:
        connection.close()


def set_notification_read_status(notification_id, is_read):
    validated_id = _validate_positive_id(notification_id, "notification_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id FROM notifications WHERE id = ?", (validated_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Notification not found.")

        read_at = utc_now_str() if is_read else None
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = ?,
                read_at = ?
            WHERE id = ?
            """,
            (1 if is_read else 0, read_at, validated_id),
        )
        connection.commit()

        cursor.execute("SELECT * FROM notifications WHERE id = ?", (validated_id,))
        row = dict(cursor.fetchone())
        row["is_read"] = bool(row["is_read"])
        return row
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update notification status: {error}") from error
    finally:
        connection.close()


def get_notification_by_id(notification_id):
    validated_id = _validate_positive_id(notification_id, "notification_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM notifications WHERE id = ?", (validated_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        item = dict(row)
        item["is_read"] = bool(item["is_read"])
        return item
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve notification: {error}") from error
    finally:
        connection.close()


def mark_all_notifications_read(user_id):
    """Mark all unread notifications for user_id as read inside a single transaction."""

    validated_user_id = _validate_positive_id(user_id, "user_id")
    read_at = utc_now_str()
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = 1,
                read_at = ?
            WHERE user_id = ? AND is_read = 0
            """,
            (read_at, validated_user_id),
        )
        updated_count = cursor.rowcount if cursor.rowcount is not None and cursor.rowcount >= 0 else 0
        connection.commit()
        unread_count = get_unread_notification_count(user_id=validated_user_id)
        return {
            "updated_count": int(updated_count),
            "unread_count": int(unread_count),
        }
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to mark notifications as read: {error}") from error
    finally:
        connection.close()
