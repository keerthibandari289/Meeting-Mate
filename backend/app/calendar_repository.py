from datetime import datetime, timezone as dt_timezone
import re
import sqlite3

from app.database import (
    DatabaseError,
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.timezone_utils import (
    date_and_time_to_utc,
    parse_date_string,
    parse_time_string,
    utc_now_str,
    validate_timezone,
)
from app.user_repository import get_user_timezone

ALLOWED_EVENT_STATUSES = {"confirmed", "tentative", "cancelled"}
ALLOWED_SUGGESTION_STATUSES = {"pending", "confirmed", "rejected"}
ALLOWED_CALENDAR_VIEWS = {"all", "upcoming", "past"}

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_TIME_RE = re.compile(r"^\d{2}:\d{2}(?::\d{2})?$")


def _validate_positive_id(value, field_name):
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValidationError(f"{field_name} must be a positive integer.")
    return value


def _ensure_user_exists(cursor, user_id):
    cursor.execute("SELECT id FROM users WHERE id = ?", (user_id,))
    if cursor.fetchone() is None:
        raise NotFoundError("User not found.")


def _ensure_meeting_exists(cursor, meeting_id):
    cursor.execute("SELECT id FROM meetings WHERE id = ?", (meeting_id,))
    if cursor.fetchone() is None:
        raise NotFoundError("Meeting not found.")


def _resolve_event_timezone(tz_name, user_id):
    if tz_name is not None:
        return validate_timezone(tz_name)
    if user_id is not None:
        return get_user_timezone(user_id)
    return "UTC"


def create_calendar_event(
    title,
    event_date,
    start_time,
    end_time,
    description=None,
    user_id=None,
    meeting_id=None,
    timezone=None,
    status="confirmed",
):
    """Create a calendar event with timezone normalization and duplicate prevention."""

    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Calendar event title cannot be empty.")
    cleaned_title = title.strip()

    if status not in ALLOWED_EVENT_STATUSES:
        raise ValidationError(f"Invalid calendar event status: {status}")

    validated_user_id = (
        _validate_positive_id(user_id, "user_id") if user_id is not None else None
    )
    validated_meeting_id = (
        _validate_positive_id(meeting_id, "meeting_id")
        if meeting_id is not None
        else None
    )

    valid_date = parse_date_string(event_date, "event_date").strftime("%Y-%m-%d")
    parsed_start = parse_time_string(start_time, "start_time")
    parsed_end = parse_time_string(end_time, "end_time")
    if parsed_end <= parsed_start:
        raise ValidationError("end_time must be after start_time.")

    start_str = parsed_start.strftime("%H:%M:%S")
    end_str = parsed_end.strftime("%H:%M:%S")

    cleaned_desc = description.strip() if isinstance(description, str) else None
    if description is not None and not isinstance(description, str):
        raise ValidationError("description must be a string or None.")

    resolved_tz = _resolve_event_timezone(timezone, validated_user_id)
    start_at_utc = date_and_time_to_utc(valid_date, start_str, resolved_tz)
    end_at_utc = date_and_time_to_utc(valid_date, end_str, resolved_tz)

    connection = get_connection()
    try:
        cursor = connection.cursor()

        if validated_user_id is not None:
            _ensure_user_exists(cursor, validated_user_id)
        if validated_meeting_id is not None:
            _ensure_meeting_exists(cursor, validated_meeting_id)

        cursor.execute(
            """
            SELECT id FROM calendar_events
            WHERE COALESCE(user_id, 0) = COALESCE(?, 0)
              AND LOWER(TRIM(title)) = LOWER(?)
              AND start_at_utc = ?
              AND status != 'cancelled'
            """,
            (validated_user_id, cleaned_title, start_at_utc),
        )
        if cursor.fetchone() is not None:
            raise DuplicateRecordError(
                "An active calendar event with the same title and start time already exists."
            )

        cursor.execute(
            """
            INSERT INTO calendar_events (
                user_id,
                meeting_id,
                title,
                description,
                event_date,
                start_time,
                end_time,
                timezone,
                start_at_utc,
                end_at_utc,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                validated_user_id,
                validated_meeting_id,
                cleaned_title,
                cleaned_desc,
                valid_date,
                start_str,
                end_str,
                resolved_tz,
                start_at_utc,
                end_at_utc,
                status,
            ),
        )
        event_id = cursor.lastrowid
        connection.commit()

        cursor.execute("SELECT * FROM calendar_events WHERE id = ?", (event_id,))
        return dict(cursor.fetchone())

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create calendar event: {error}") from error
    finally:
        connection.close()


def get_calendar_event(event_id):
    """Retrieve a single calendar event by ID, or None if not found."""

    validated_id = _validate_positive_id(event_id, "event_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM calendar_events WHERE id = ?", (validated_id,))
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve calendar event: {error}") from error
    finally:
        connection.close()


def list_calendar_events(
    user_id=None,
    meeting_id=None,
    date=None,
    start_date=None,
    end_date=None,
    view="all",
    status=None,
    reference_utc=None,
):
    """List calendar events filtered by user, meeting, date/range, upcoming/past view, and status."""

    if view not in ALLOWED_CALENDAR_VIEWS:
        raise ValidationError(
            f"Invalid calendar view '{view}'. Use 'all', 'upcoming', or 'past'."
        )

    conditions = []
    params = []

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))

    if meeting_id is not None:
        conditions.append("meeting_id = ?")
        params.append(_validate_positive_id(meeting_id, "meeting_id"))

    if date is not None:
        valid_date = parse_date_string(date, "date").strftime("%Y-%m-%d")
        conditions.append("event_date = ?")
        params.append(valid_date)

    if start_date is not None:
        valid_start = parse_date_string(start_date, "start_date").strftime("%Y-%m-%d")
        conditions.append("event_date >= ?")
        params.append(valid_start)

    if end_date is not None:
        valid_end = parse_date_string(end_date, "end_date").strftime("%Y-%m-%d")
        conditions.append("event_date <= ?")
        params.append(valid_end)

    if start_date is not None and end_date is not None:
        if parse_date_string(start_date, "start_date") > parse_date_string(end_date, "end_date"):
            raise ValidationError("start_date cannot be after end_date.")

    if status is not None:
        if status not in ALLOWED_EVENT_STATUSES:
            raise ValidationError(f"Invalid calendar event status: {status}")
        conditions.append("status = ?")
        params.append(status)

    now_utc = reference_utc or utc_now_str()
    if view == "upcoming":
        conditions.append("end_at_utc >= ?")
        params.append(now_utc)
        if status is None:
            conditions.append("status != 'cancelled'")
        order_clause = "start_at_utc ASC, id ASC"
    elif view == "past":
        conditions.append("end_at_utc < ?")
        params.append(now_utc)
        order_clause = "start_at_utc DESC, id DESC"
    else:
        order_clause = "start_at_utc ASC, id ASC"

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT *
            FROM calendar_events
            {where_clause}
            ORDER BY {order_clause}
            """,
            params,
        )
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list calendar events: {error}") from error
    finally:
        connection.close()


def update_calendar_event(
    event_id,
    title=None,
    description=None,
    event_date=None,
    start_time=None,
    end_time=None,
    timezone=None,
    status=None,
):
    """Update fields of an existing calendar event and recompute UTC bounds."""

    validated_id = _validate_positive_id(event_id, "event_id")
    if all(
        val is None
        for val in (title, description, event_date, start_time, end_time, timezone, status)
    ):
        raise ValidationError("Provide at least one field to update.")

    existing = get_calendar_event(validated_id)
    if existing is None:
        raise NotFoundError("Calendar event not found.")

    new_title = existing["title"]
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("Calendar event title cannot be empty.")
        new_title = title.strip()

    new_desc = existing["description"]
    if description is not None:
        if not isinstance(description, str):
            raise ValidationError("description must be a string.")
        new_desc = description.strip()

    new_date = existing["event_date"]
    if event_date is not None:
        new_date = parse_date_string(event_date, "event_date").strftime("%Y-%m-%d")

    new_start = existing["start_time"]
    if start_time is not None:
        new_start = parse_time_string(start_time, "start_time").strftime("%H:%M:%S")

    new_end = existing["end_time"]
    if end_time is not None:
        new_end = parse_time_string(end_time, "end_time").strftime("%H:%M:%S")

    if parse_time_string(new_end, "end_time") <= parse_time_string(new_start, "start_time"):
        raise ValidationError("end_time must be after start_time.")

    new_tz = existing["timezone"]
    if timezone is not None:
        new_tz = validate_timezone(timezone)

    new_status = existing["status"]
    if status is not None:
        if status not in ALLOWED_EVENT_STATUSES:
            raise ValidationError(f"Invalid calendar event status: {status}")
        new_status = status

    new_start_utc = date_and_time_to_utc(new_date, new_start, new_tz)
    new_end_utc = date_and_time_to_utc(new_date, new_end, new_tz)

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE calendar_events
            SET title = ?,
                description = ?,
                event_date = ?,
                start_time = ?,
                end_time = ?,
                timezone = ?,
                start_at_utc = ?,
                end_at_utc = ?,
                status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                new_title,
                new_desc,
                new_date,
                new_start,
                new_end,
                new_tz,
                new_start_utc,
                new_end_utc,
                new_status,
                validated_id,
            ),
        )
        connection.commit()

        cursor.execute("SELECT * FROM calendar_events WHERE id = ?", (validated_id,))
        return dict(cursor.fetchone())
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update calendar event: {error}") from error
    finally:
        connection.close()


def delete_calendar_event(event_id):
    """Delete a calendar event by ID."""

    validated_id = _validate_positive_id(event_id, "event_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id FROM calendar_events WHERE id = ?", (validated_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("Calendar event not found.")
        cursor.execute("DELETE FROM calendar_events WHERE id = ?", (validated_id,))
        connection.commit()
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to delete calendar event: {error}") from error
    finally:
        connection.close()


# ------------------------------------------------------------------
# AI-Based Next Meeting Suggestions (Confirmed only on User Approval)
# ------------------------------------------------------------------


def save_meeting_suggestion(
    meeting_id,
    title,
    suggested_date=None,
    suggested_time=None,
    reason=None,
    is_confirmed_in_transcript=False,
    user_id=None,
):
    """Store an AI-extracted next-meeting suggestion without auto-creating a calendar event."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Suggestion title cannot be empty.")

    cleaned_date = suggested_date.strip() if isinstance(suggested_date, str) and suggested_date.strip() else None
    cleaned_time = suggested_time.strip() if isinstance(suggested_time, str) and suggested_time.strip() else None
    cleaned_reason = reason.strip() if isinstance(reason, str) and reason.strip() else None

    connection = get_connection()
    try:
        cursor = connection.cursor()
        _ensure_meeting_exists(cursor, validated_meeting_id)

        if user_id is None:
            cursor.execute("SELECT user_id FROM meetings WHERE id = ?", (validated_meeting_id,))
            row = cursor.fetchone()
            user_id = row["user_id"] if row else None
        else:
            user_id = _validate_positive_id(user_id, "user_id")
            _ensure_user_exists(cursor, user_id)

        cursor.execute(
            """
            SELECT * FROM meeting_suggestions
            WHERE meeting_id = ?
              AND COALESCE(suggested_date, '') = COALESCE(?, '')
              AND COALESCE(reason, '') = COALESCE(?, '')
            """,
            (validated_meeting_id, cleaned_date, cleaned_reason),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return dict(existing)

        cursor.execute(
            """
            INSERT INTO meeting_suggestions (
                meeting_id,
                user_id,
                title,
                suggested_date,
                suggested_time,
                reason,
                is_confirmed_in_transcript,
                approval_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                validated_meeting_id,
                user_id,
                title.strip(),
                cleaned_date,
                cleaned_time,
                cleaned_reason,
                1 if is_confirmed_in_transcript else 0,
            ),
        )
        suggestion_id = cursor.lastrowid
        connection.commit()
        cursor.execute("SELECT * FROM meeting_suggestions WHERE id = ?", (suggestion_id,))
        return dict(cursor.fetchone())
    except (NotFoundError, ValidationError):
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save meeting suggestion: {error}") from error
    finally:
        connection.close()


def extract_and_save_meeting_suggestion(meeting_id, next_meeting_data, user_id=None):
    """Persist AI next_meeting insight if suggested=True; never invents dates or auto-confirms."""

    if not isinstance(next_meeting_data, dict):
        return None

    if not next_meeting_data.get("suggested"):
        return None

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT title, user_id FROM meetings WHERE id = ?", (meeting_id,))
        meeting_row = cursor.fetchone()
        if meeting_row is None:
            raise NotFoundError("Meeting not found.")
        base_title = meeting_row["title"]
        resolved_user_id = user_id if user_id is not None else meeting_row["user_id"]
    finally:
        connection.close()

    reason = next_meeting_data.get("reason")
    title = f"Follow-up: {base_title}"
    return save_meeting_suggestion(
        meeting_id=meeting_id,
        title=title,
        suggested_date=next_meeting_data.get("date"),
        suggested_time=next_meeting_data.get("time"),
        reason=reason,
        is_confirmed_in_transcript=bool(next_meeting_data.get("is_confirmed", False)),
        user_id=resolved_user_id,
    )


def get_meeting_suggestion(suggestion_id):
    validated_id = _validate_positive_id(suggestion_id, "suggestion_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM meeting_suggestions WHERE id = ?", (validated_id,))
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve suggestion: {error}") from error
    finally:
        connection.close()


def list_meeting_suggestions(meeting_id=None, user_id=None, approval_status=None):
    conditions = []
    params = []

    if meeting_id is not None:
        conditions.append("meeting_id = ?")
        params.append(_validate_positive_id(meeting_id, "meeting_id"))
    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))
    if approval_status is not None:
        if approval_status not in ALLOWED_SUGGESTION_STATUSES:
            raise ValidationError(f"Invalid approval_status: {approval_status}")
        conditions.append("approval_status = ?")
        params.append(approval_status)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT * FROM meeting_suggestions
            {where_clause}
            ORDER BY id DESC
            """,
            params,
        )
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list suggestions: {error}") from error
    finally:
        connection.close()


def confirm_meeting_suggestion(
    suggestion_id,
    event_date=None,
    start_time=None,
    end_time=None,
    timezone=None,
    title=None,
    description=None,
    user_id=None,
):
    """Confirm an AI-suggested meeting and create its calendar event only after approval."""

    suggestion = get_meeting_suggestion(suggestion_id)
    if suggestion is None:
        raise NotFoundError("Meeting suggestion not found.")

    if suggestion["approval_status"] == "confirmed":
        raise DuplicateRecordError("This meeting suggestion has already been confirmed.")
    if suggestion["approval_status"] == "rejected":
        raise ValidationError("Rejected suggestions cannot be confirmed.")

    resolved_date = event_date or suggestion.get("suggested_date")
    if not resolved_date or not _ISO_DATE_RE.match(str(resolved_date).strip()):
        raise ValidationError(
            "Provide an explicit confirmation event_date in YYYY-MM-DD format."
        )

    resolved_start = start_time or suggestion.get("suggested_time")
    if not resolved_start or not _ISO_TIME_RE.match(str(resolved_start).strip()):
        raise ValidationError(
            "Provide an explicit confirmation start_time in HH:MM format."
        )

    if not end_time:
        raise ValidationError(
            "Provide an explicit confirmation end_time in HH:MM format."
        )

    resolved_user_id = user_id if user_id is not None else suggestion.get("user_id")
    event = create_calendar_event(
        title=title or suggestion["title"],
        event_date=resolved_date,
        start_time=resolved_start,
        end_time=end_time,
        description=description if description is not None else suggestion.get("reason"),
        user_id=resolved_user_id,
        meeting_id=suggestion["meeting_id"],
        timezone=timezone,
        status="confirmed",
    )

    connection = get_connection()
    try:
        connection.execute(
            """
            UPDATE meeting_suggestions
            SET approval_status = 'confirmed',
                calendar_event_id = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (event["id"], suggestion["id"]),
        )
        connection.commit()
        updated = get_meeting_suggestion(suggestion["id"])
        return {"suggestion": updated, "calendar_event": event}
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to confirm suggestion: {error}") from error
    finally:
        connection.close()


def reject_meeting_suggestion(suggestion_id):
    """Reject an AI-suggested meeting without creating a calendar event."""

    suggestion = get_meeting_suggestion(suggestion_id)
    if suggestion is None:
        raise NotFoundError("Meeting suggestion not found.")
    if suggestion["approval_status"] == "confirmed":
        raise ValidationError("Confirmed suggestions cannot be rejected.")

    connection = get_connection()
    try:
        connection.execute(
            """
            UPDATE meeting_suggestions
            SET approval_status = 'rejected',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (suggestion["id"],),
        )
        connection.commit()
        return get_meeting_suggestion(suggestion["id"])
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to reject suggestion: {error}") from error
    finally:
        connection.close()
