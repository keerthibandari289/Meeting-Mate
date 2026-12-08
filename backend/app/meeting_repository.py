from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from app.database import (
    DatabaseError,
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.language_config import SUPPORTED_LANGUAGES

_BACKEND_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DEFAULT_UPLOAD_DIR = _BACKEND_DATA_DIR / "uploads"
_DEFAULT_TTS_DIR = _BACKEND_DATA_DIR / "tts_audio"

ALLOWED_MEETING_STATUSES = {
    "processing",
    "completed",
    "failed",
}

ALLOWED_ACTION_ITEM_STATUSES = {
    "pending",
    "in progress",
    "completed",
}

MEETING_SORT_CLAUSES = {
    "newest_first": "created_at DESC, id DESC",
    "oldest_first": "created_at ASC, id ASC",
    "title_asc": "title COLLATE NOCASE ASC, id ASC",
    "title_desc": "title COLLATE NOCASE DESC, id DESC",
    "meeting_date": "meeting_date DESC, id DESC",
}


def _validate_positive_id(value, field_name="id"):
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValidationError(f"{field_name} must be a positive integer.")
    return value


def _validate_meeting_status(status):
    if not isinstance(status, str) or status not in ALLOWED_MEETING_STATUSES:
        raise ValidationError("Invalid meeting status.")
    return status


def _validate_action_item_status(status):
    if not isinstance(status, str) or status not in ALLOWED_ACTION_ITEM_STATUSES:
        raise ValidationError("Invalid action item status.")
    return status


def _validate_language_code(language_code):
    if not isinstance(language_code, str) or not language_code.strip():
        raise ValidationError("Language code cannot be empty.")
    cleaned = language_code.strip().lower()
    if cleaned not in SUPPORTED_LANGUAGES:
        raise ValidationError(f"Unsupported language code: {cleaned}")
    return cleaned


def _escape_like_pattern(text):
    return (
        text.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _ensure_meeting_exists(cursor, meeting_id):
    cursor.execute("SELECT id FROM meetings WHERE id = ?", (meeting_id,))
    if cursor.fetchone() is None:
        raise NotFoundError("Meeting not found.")


def _ensure_user_exists(cursor, user_id):
    cursor.execute("SELECT id FROM users WHERE id = ?", (user_id,))
    if cursor.fetchone() is None:
        raise NotFoundError("User not found.")


def _parse_date_filter(value, field_name):
    """Parse a date or datetime string into (datetime, is_date_only)."""

    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty date string.")

    cleaned = value.strip()

    try:
        parsed_date = datetime.strptime(cleaned, "%Y-%m-%d")
        return parsed_date, True
    except ValueError:
        pass

    normalized = cleaned.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(normalized, fmt), False
        except ValueError:
            continue

    raise ValidationError(
        f"Invalid {field_name} format. Use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS."
    )


def _build_date_conditions(start_date=None, end_date=None):
    start_dt, start_date_only = (
        _parse_date_filter(start_date, "start_date")
        if start_date is not None
        else (None, False)
    )
    end_dt, end_date_only = (
        _parse_date_filter(end_date, "end_date")
        if end_date is not None
        else (None, False)
    )

    if start_dt is not None and end_dt is not None:
        effective_end = (
            end_dt + timedelta(days=1) - timedelta(microseconds=1)
            if end_date_only
            else end_dt
        )
        if start_dt > effective_end:
            raise ValidationError("start_date cannot be after end_date.")

    conditions = []
    params = []

    if start_dt is not None:
        conditions.append("meeting_date >= ?")
        params.append(
            start_dt.strftime("%Y-%m-%d" if start_date_only else "%Y-%m-%d %H:%M:%S")
        )

    if end_dt is not None:
        if end_date_only:
            next_day = (end_dt + timedelta(days=1)).strftime("%Y-%m-%d")
            conditions.append("meeting_date < ?")
            params.append(next_day)
        else:
            conditions.append("meeting_date <= ?")
            params.append(end_dt.strftime("%Y-%m-%d %H:%M:%S"))

    return conditions, params


def _resolve_sort_clause(sort_by="newest_first", order=None):
    if not isinstance(sort_by, str) or sort_by not in MEETING_SORT_CLAUSES:
        raise ValidationError(
            "Invalid sort option. Choose from: "
            f"{', '.join(MEETING_SORT_CLAUSES)}."
        )

    order_clause = MEETING_SORT_CLAUSES[sort_by]

    if order is not None:
        if sort_by != "meeting_date":
            raise ValidationError(
                "Custom sort order is only supported for 'meeting_date'."
            )
        if not isinstance(order, str) or order.lower() not in ("asc", "desc"):
            raise ValidationError("Order must be 'asc' or 'desc'.")
        order_clause = (
            "meeting_date ASC, id ASC"
            if order.lower() == "asc"
            else "meeting_date DESC, id DESC"
        )

    return order_clause


def create_meeting(
    title,
    user_id=None,
    meeting_date=None,
    status="processing",
    file_hash=None,
    uploaded_file_name=None,
):
    """Create a meeting record with validation and per-user duplicate file-hash prevention."""

    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Meeting title cannot be empty.")

    cleaned_title = title.strip()
    validated_status = _validate_meeting_status(status)

    validated_user_id = (
        _validate_positive_id(user_id, "user_id")
        if user_id is not None
        else None
    )

    formatted_meeting_date = None
    if meeting_date is not None:
        parsed_dt, is_date_only = _parse_date_filter(meeting_date, "meeting_date")
        formatted_meeting_date = parsed_dt.strftime(
            "%Y-%m-%d 00:00:00" if is_date_only else "%Y-%m-%d %H:%M:%S"
        )

    cleaned_hash = None
    if file_hash is not None:
        if not isinstance(file_hash, str) or not file_hash.strip():
            raise ValidationError("file_hash must be a non-empty string.")
        cleaned_hash = file_hash.strip().lower()

    cleaned_upload_name = None
    if uploaded_file_name is not None:
        if not isinstance(uploaded_file_name, str) or not uploaded_file_name.strip():
            raise ValidationError("uploaded_file_name must be a non-empty string.")
        cleaned_upload_name = Path(uploaded_file_name.strip()).name

    connection = get_connection()

    try:
        cursor = connection.cursor()

        if validated_user_id is not None:
            _ensure_user_exists(cursor, validated_user_id)

        if cleaned_hash is not None:
            cursor.execute(
                """
                SELECT id FROM meetings
                WHERE COALESCE(user_id, 0) = COALESCE(?, 0)
                  AND file_hash = ?
                """,
                (validated_user_id, cleaned_hash),
            )
            if cursor.fetchone() is not None:
                raise DuplicateRecordError(
                    "A meeting for this audio file already exists."
                )

        if formatted_meeting_date is not None:
            cursor.execute(
                """
                INSERT INTO meetings (
                    user_id, title, meeting_date, status, file_hash, uploaded_file_name
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    validated_user_id,
                    cleaned_title,
                    formatted_meeting_date,
                    validated_status,
                    cleaned_hash,
                    cleaned_upload_name,
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO meetings (
                    user_id, title, status, file_hash, uploaded_file_name
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    validated_user_id,
                    cleaned_title,
                    validated_status,
                    cleaned_hash,
                    cleaned_upload_name,
                ),
            )

        meeting_id = cursor.lastrowid
        connection.commit()

        cursor.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,))
        return dict(cursor.fetchone())

    except (NotFoundError, DuplicateRecordError):
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError(
            "Duplicate or invalid meeting constraint."
        ) from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create meeting: {error}") from error

    finally:
        connection.close()


def get_meeting_by_file_hash(file_hash, user_id=None):
    """Retrieve a meeting matching a SHA-256 audio file hash (optionally scoped by user_id)."""

    if not isinstance(file_hash, str) or not file_hash.strip():
        raise ValidationError("file_hash must be a non-empty string.")

    connection = get_connection()

    try:
        cursor = connection.cursor()
        if user_id is not None:
            validated_user_id = _validate_positive_id(user_id, "user_id")
            cursor.execute(
                """
                SELECT * FROM meetings
                WHERE COALESCE(user_id, 0) = ? AND file_hash = ?
                """,
                (validated_user_id, file_hash.strip().lower()),
            )
        else:
            cursor.execute(
                "SELECT * FROM meetings WHERE file_hash = ?",
                (file_hash.strip().lower(),),
            )
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to look up meeting by hash: {error}") from error

    finally:
        connection.close()


def list_orphan_meetings():
    """Return meetings without an assigned owner (user_id IS NULL)."""

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT * FROM meetings WHERE user_id IS NULL ORDER BY id ASC"
        )
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list orphan meetings: {error}") from error
    finally:
        connection.close()


def assign_orphan_meetings(target_user_id, meeting_ids=None):
    """Explicitly assign ownerless meetings (user_id IS NULL) to a valid user."""

    validated_uid = _validate_positive_id(target_user_id, "target_user_id")
    connection = get_connection()
    try:
        cursor = connection.cursor()
        _ensure_user_exists(cursor, validated_uid)

        if meeting_ids is None:
            cursor.execute(
                "UPDATE meetings SET user_id = ? WHERE user_id IS NULL",
                (validated_uid,),
            )
        else:
            if not isinstance(meeting_ids, (list, tuple)) or not meeting_ids:
                raise ValidationError("meeting_ids must be a non-empty list of IDs.")
            valid_ids = [_validate_positive_id(mid, "meeting_id") for mid in meeting_ids]
            placeholders = ", ".join("?" for _ in valid_ids)
            cursor.execute(
                f"UPDATE meetings SET user_id = ? WHERE user_id IS NULL AND id IN ({placeholders})",
                [validated_uid, *valid_ids],
            )

        updated_count = cursor.rowcount
        connection.commit()
        return updated_count
    except (NotFoundError, ValidationError):
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to assign orphan meetings: {error}") from error
    finally:
        connection.close()


def _insert_transcript(
    cursor,
    meeting_id,
    original_transcript,
    translated_transcript,
    language_code,
):
    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    validated_lang = _validate_language_code(language_code)

    if original_transcript is not None and not isinstance(original_transcript, str):
        raise ValidationError("original_transcript must be a string or None.")
    if translated_transcript is not None and not isinstance(translated_transcript, str):
        raise ValidationError("translated_transcript must be a string or None.")

    _ensure_meeting_exists(cursor, validated_meeting_id)

    cursor.execute(
        """
        SELECT id FROM transcripts
        WHERE meeting_id = ? AND language_code = ?
        """,
        (validated_meeting_id, validated_lang),
    )
    if cursor.fetchone() is not None:
        raise DuplicateRecordError(
            f"Transcript already exists for meeting {validated_meeting_id} "
            f"in language '{validated_lang}'."
        )

    cursor.execute(
        """
        INSERT INTO transcripts (
            meeting_id,
            original_transcript,
            translated_transcript,
            language_code
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            validated_meeting_id,
            original_transcript,
            translated_transcript,
            validated_lang,
        ),
    )


def save_transcript(
    meeting_id,
    original_transcript,
    translated_transcript,
    language_code,
):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        _insert_transcript(
            cursor,
            meeting_id,
            original_transcript,
            translated_transcript,
            language_code,
        )
        connection.commit()
        print("Transcript saved successfully!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError(
            "Duplicate or invalid transcript record."
        ) from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save transcript: {error}") from error

    finally:
        connection.close()


def _insert_summary(
    cursor,
    meeting_id,
    original_summary,
    translated_summary,
    language_code,
):
    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    validated_lang = _validate_language_code(language_code)

    if original_summary is not None and not isinstance(original_summary, str):
        raise ValidationError("original_summary must be a string or None.")
    if translated_summary is not None and not isinstance(translated_summary, str):
        raise ValidationError("translated_summary must be a string or None.")

    _ensure_meeting_exists(cursor, validated_meeting_id)

    cursor.execute(
        """
        SELECT id FROM summaries
        WHERE meeting_id = ? AND language_code = ?
        """,
        (validated_meeting_id, validated_lang),
    )
    if cursor.fetchone() is not None:
        raise DuplicateRecordError(
            f"Summary already exists for meeting {validated_meeting_id} "
            f"in language '{validated_lang}'."
        )

    cursor.execute(
        """
        INSERT INTO summaries (
            meeting_id,
            original_summary,
            translated_summary,
            language_code
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            validated_meeting_id,
            original_summary,
            translated_summary,
            validated_lang,
        ),
    )


def save_summary(
    meeting_id,
    original_summary,
    translated_summary,
    language_code,
):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        _insert_summary(
            cursor,
            meeting_id,
            original_summary,
            translated_summary,
            language_code,
        )
        connection.commit()
        print("Summary saved successfully!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError(
            "Duplicate or invalid summary record."
        ) from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save summary: {error}") from error

    finally:
        connection.close()


def _insert_action_items(cursor, meeting_id, action_items):
    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")

    if not isinstance(action_items, list):
        raise ValidationError("action_items must be a list.")

    _ensure_meeting_exists(cursor, validated_meeting_id)

    cursor.execute(
        """
        SELECT LOWER(TRIM(task)) AS task_key,
               COALESCE(LOWER(TRIM(assigned_to)), '') AS assignee_key
        FROM action_items
        WHERE meeting_id = ?
        """,
        (validated_meeting_id,),
    )
    seen = {(row["task_key"], row["assignee_key"]) for row in cursor.fetchall()}

    for item in action_items:
        if not isinstance(item, dict):
            raise ValidationError("Each action item must be a dictionary.")

        task = item.get("task")
        if not isinstance(task, str) or not task.strip():
            raise ValidationError("Action item task cannot be empty.")

        cleaned_task = task.strip()
        assigned_to = item.get("assigned_to")
        if assigned_to is not None:
            if not isinstance(assigned_to, str):
                raise ValidationError("assigned_to must be a string or None.")
            assigned_to = assigned_to.strip() or None

        deadline = item.get("deadline")
        if deadline is not None:
            if not isinstance(deadline, str):
                raise ValidationError("deadline must be a string or None.")
            deadline = deadline.strip() or None

        status = _validate_action_item_status(item.get("status", "pending"))

        dedup_key = (cleaned_task.lower(), (assigned_to or "").lower())
        if dedup_key in seen:
            raise DuplicateRecordError(
                f"Duplicate action item for meeting {validated_meeting_id}: "
                f"'{cleaned_task}'."
            )
        seen.add(dedup_key)

        cursor.execute(
            """
            INSERT INTO action_items (
                meeting_id,
                task,
                assigned_to,
                deadline,
                status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                validated_meeting_id,
                cleaned_task,
                assigned_to,
                deadline,
                status,
            ),
        )


def save_action_items(meeting_id, action_items):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        _insert_action_items(cursor, meeting_id, action_items)
        connection.commit()
        print("Action items saved successfully!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save action items: {error}") from error

    finally:
        connection.close()


def _insert_decisions(cursor, meeting_id, decisions):
    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")

    if not isinstance(decisions, list):
        raise ValidationError("decisions must be a list.")

    _ensure_meeting_exists(cursor, validated_meeting_id)

    cursor.execute(
        "SELECT LOWER(TRIM(decision)) AS decision_key FROM decisions WHERE meeting_id = ?",
        (validated_meeting_id,),
    )
    seen = {row["decision_key"] for row in cursor.fetchall()}

    for item in decisions:
        decision_text = item.get("decision") if isinstance(item, dict) else item
        if not isinstance(decision_text, str) or not decision_text.strip():
            raise ValidationError("Decision text cannot be empty.")

        cleaned_decision = decision_text.strip()
        dedup_key = cleaned_decision.lower()
        if dedup_key in seen:
            raise DuplicateRecordError(
                f"Duplicate decision for meeting {validated_meeting_id}: "
                f"'{cleaned_decision}'."
            )
        seen.add(dedup_key)

        cursor.execute(
            """
            INSERT INTO decisions (meeting_id, decision)
            VALUES (?, ?)
            """,
            (validated_meeting_id, cleaned_decision),
        )


def save_decisions(meeting_id, decisions):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        _insert_decisions(cursor, meeting_id, decisions)
        connection.commit()
        print("Decisions saved successfully!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save decisions: {error}") from error

    finally:
        connection.close()


def _insert_follow_ups(cursor, meeting_id, follow_up_items):
    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")

    if not isinstance(follow_up_items, list):
        raise ValidationError("follow_up_items must be a list.")

    _ensure_meeting_exists(cursor, validated_meeting_id)

    cursor.execute(
        """
        SELECT LOWER(TRIM(description)) AS description_key
        FROM follow_ups
        WHERE meeting_id = ?
        """,
        (validated_meeting_id,),
    )
    seen = {row["description_key"] for row in cursor.fetchall()}

    for item in follow_up_items:
        if not isinstance(item, dict):
            raise ValidationError("Each follow-up item must be a dictionary.")

        description = item.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValidationError("Follow-up description cannot be empty.")

        cleaned_description = description.strip()
        follow_up_date = item.get("follow_up_date")
        if follow_up_date is not None:
            if not isinstance(follow_up_date, str):
                raise ValidationError("follow_up_date must be a string or None.")
            follow_up_date = follow_up_date.strip() or None

        dedup_key = cleaned_description.lower()
        if dedup_key in seen:
            raise DuplicateRecordError(
                f"Duplicate follow-up for meeting {validated_meeting_id}: "
                f"'{cleaned_description}'."
            )
        seen.add(dedup_key)

        cursor.execute(
            """
            INSERT INTO follow_ups (
                meeting_id,
                description,
                follow_up_date
            )
            VALUES (?, ?, ?)
            """,
            (validated_meeting_id, cleaned_description, follow_up_date),
        )


def save_follow_ups(meeting_id, follow_up_items):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        _insert_follow_ups(cursor, meeting_id, follow_up_items)
        connection.commit()
        print("Follow-up items saved successfully!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to save follow-up items: {error}") from error

    finally:
        connection.close()


def save_complete_meeting(meeting_id, result, language_code):
    """Save the complete AI processing result into SQLite atomically."""

    if not isinstance(result, dict):
        raise ValidationError("Meeting processing result must be a dictionary.")

    original_actions = result.get("original_actions")
    if not isinstance(original_actions, dict):
        raise ValidationError("result['original_actions'] must be a dictionary.")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        _insert_transcript(
            cursor,
            meeting_id,
            result["original_transcript"],
            result["translated_transcript"],
            language_code,
        )

        _insert_summary(
            cursor,
            meeting_id,
            result["original_summary"],
            result["translated_summary"],
            language_code,
        )

        _insert_action_items(
            cursor,
            meeting_id,
            original_actions.get("action_items") or [],
        )

        _insert_decisions(
            cursor,
            meeting_id,
            original_actions.get("decisions") or [],
        )

        _insert_follow_ups(
            cursor,
            meeting_id,
            original_actions.get("follow_up_items") or [],
        )

        connection.commit()
        print("\nCOMPLETE MEETING DATA SAVED SUCCESSFULLY!")

    except (NotFoundError, DuplicateRecordError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError(
            "Duplicate or invalid meeting detail record."
        ) from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(
            f"Failed to save complete meeting data: {error}"
        ) from error

    finally:
        connection.close()


def get_meeting_details(meeting_id):
    """Retrieve complete meeting information from SQLite."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM meetings WHERE id = ?",
            (validated_meeting_id,),
        )
        meeting = cursor.fetchone()

        if meeting is None:
            return None

        cursor.execute(
            """
            SELECT * FROM transcripts
            WHERE meeting_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (validated_meeting_id,),
        )
        transcript = cursor.fetchone()

        cursor.execute(
            """
            SELECT * FROM summaries
            WHERE meeting_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (validated_meeting_id,),
        )
        summary = cursor.fetchone()

        cursor.execute(
            "SELECT * FROM action_items WHERE meeting_id = ? ORDER BY id ASC",
            (validated_meeting_id,),
        )
        action_items = cursor.fetchall()

        cursor.execute(
            "SELECT * FROM decisions WHERE meeting_id = ? ORDER BY id ASC",
            (validated_meeting_id,),
        )
        decisions = cursor.fetchall()

        cursor.execute(
            "SELECT * FROM follow_ups WHERE meeting_id = ? ORDER BY id ASC",
            (validated_meeting_id,),
        )
        follow_ups = cursor.fetchall()

        return {
            "meeting": dict(meeting),
            "transcript": dict(transcript) if transcript else None,
            "summary": dict(summary) if summary else None,
            "action_items": [dict(item) for item in action_items],
            "decisions": [dict(item) for item in decisions],
            "follow_ups": [dict(item) for item in follow_ups],
        }

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve meeting details: {error}") from error

    finally:
        connection.close()


def update_meeting(meeting_id, title=None, status=None):
    """Update meeting title and/or status."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")

    if title is None and status is None:
        raise ValidationError("Provide a title or status to update.")

    if title is not None and (not isinstance(title, str) or not title.strip()):
        raise ValidationError("Meeting title cannot be empty.")

    if status is not None:
        _validate_meeting_status(status)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        updates = []
        values = []

        if title is not None:
            updates.append("title = ?")
            values.append(title.strip())

        if status is not None:
            updates.append("status = ?")
            values.append(status)

        values.append(validated_meeting_id)

        cursor.execute(
            f"""
            UPDATE meetings
            SET {", ".join(updates)}
            WHERE id = ?
            """,
            values,
        )

        connection.commit()

        if cursor.rowcount == 0:
            raise NotFoundError("Meeting not found.")

        print("Meeting updated successfully!")

    except (NotFoundError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update meeting: {error}") from error

    finally:
        connection.close()


def update_action_item(action_item_id, status=None, deadline=None):
    """Update action item status and/or deadline."""

    validated_id = _validate_positive_id(action_item_id, "action_item_id")

    if status is None and deadline is None:
        raise ValidationError("Provide a status or deadline to update.")

    if status is not None:
        _validate_action_item_status(status)

    if deadline is not None and not isinstance(deadline, str):
        raise ValidationError("Deadline must be a string.")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        updates = []
        values = []

        if status is not None:
            updates.append("status = ?")
            values.append(status)

        if deadline is not None:
            updates.append("deadline = ?")
            values.append(deadline.strip() or None)

        values.append(validated_id)

        cursor.execute(
            f"""
            UPDATE action_items
            SET {", ".join(updates)}
            WHERE id = ?
            """,
            values,
        )

        connection.commit()

        if cursor.rowcount == 0:
            raise NotFoundError("Action item not found.")

        print("Action item updated successfully!")

    except (NotFoundError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update action item: {error}") from error

    finally:
        connection.close()


def get_action_item_by_id(action_item_id):
    """Retrieve a single action item by ID, or None if not found."""

    validated_id = _validate_positive_id(action_item_id, "action_item_id")
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT action_items.*, meetings.title AS meeting_title, meetings.user_id AS meeting_user_id
            FROM action_items
            LEFT JOIN meetings ON meetings.id = action_items.meeting_id
            WHERE action_items.id = ?
            """,
            (validated_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve action item: {error}") from error

    finally:
        connection.close()


def list_action_items(meeting_id=None, user_id=None):
    """List all action items, optionally scoped to a meeting_id and/or user_id."""

    validated_meeting_id = (
        _validate_positive_id(meeting_id, "meeting_id")
        if meeting_id is not None
        else None
    )
    validated_user_id = (
        _validate_positive_id(user_id, "user_id")
        if user_id is not None
        else None
    )
    conditions = []
    params = []
    if validated_meeting_id is not None:
        conditions.append("action_items.meeting_id = ?")
        params.append(validated_meeting_id)
    if validated_user_id is not None:
        conditions.append("meetings.user_id = ?")
        params.append(validated_user_id)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    order_clause = "ORDER BY action_items.id ASC" if validated_meeting_id is not None else "ORDER BY action_items.id DESC"
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT action_items.*, meetings.title AS meeting_title
            FROM action_items
            LEFT JOIN meetings ON meetings.id = action_items.meeting_id
            {where_clause}
            {order_clause}
            """,
            params,
        )
        return [dict(row) for row in cursor.fetchall()]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list action items: {error}") from error

    finally:
        connection.close()


def list_follow_ups(meeting_id=None, user_id=None):
    """List follow-up records, optionally scoped to a meeting_id and/or user_id."""

    validated_meeting_id = (
        _validate_positive_id(meeting_id, "meeting_id")
        if meeting_id is not None
        else None
    )
    validated_user_id = (
        _validate_positive_id(user_id, "user_id")
        if user_id is not None
        else None
    )
    conditions = []
    params = []
    if validated_meeting_id is not None:
        conditions.append("follow_ups.meeting_id = ?")
        params.append(validated_meeting_id)
    if validated_user_id is not None:
        conditions.append("meetings.user_id = ?")
        params.append(validated_user_id)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT follow_ups.*, meetings.title AS meeting_title
            FROM follow_ups
            INNER JOIN meetings ON meetings.id = follow_ups.meeting_id
            {where_clause}
            ORDER BY
                CASE WHEN follow_ups.follow_up_date IS NOT NULL AND TRIM(follow_ups.follow_up_date) != '' THEN 0 ELSE 1 END ASC,
                follow_ups.follow_up_date ASC,
                follow_ups.id DESC
            """,
            params,
        )
        return [dict(row) for row in cursor.fetchall()]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list follow-ups: {error}") from error

    finally:
        connection.close()


def delete_meeting(
    meeting_id,
    upload_dir=_DEFAULT_UPLOAD_DIR,
    tts_dir=_DEFAULT_TTS_DIR,
):
    """Delete a meeting, all related DB records, and unreferenced linked audio/TTS files."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    connection = get_connection()
    upload_to_delete = None
    tts_files_to_delete = []

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT id, uploaded_file_name FROM meetings WHERE id = ?",
            (validated_meeting_id,),
        )
        meeting_row = cursor.fetchone()
        if meeting_row is None:
            raise NotFoundError("Meeting not found.")

        candidate_upload = meeting_row["uploaded_file_name"]

        cursor.execute(
            "SELECT file_name FROM tts_audio_files WHERE meeting_id = ?",
            (validated_meeting_id,),
        )
        candidate_tts = [row["file_name"] for row in cursor.fetchall() if row["file_name"]]

        related_tables = [
            "transcripts",
            "summaries",
            "action_items",
            "decisions",
            "follow_ups",
        ]

        for table in related_tables:
            cursor.execute(
                f"DELETE FROM {table} WHERE meeting_id = ?",
                (validated_meeting_id,),
            )

        cursor.execute(
            "DELETE FROM meetings WHERE id = ?",
            (validated_meeting_id,),
        )

        # Remove uploaded_files tracking if no other meeting references the same file.
        if candidate_upload:
            cursor.execute(
                "SELECT COUNT(*) FROM meetings WHERE uploaded_file_name = ?",
                (candidate_upload,),
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "DELETE FROM uploaded_files WHERE file_name = ?",
                    (candidate_upload,),
                )
                upload_to_delete = candidate_upload

        for fname in candidate_tts:
            cursor.execute(
                "SELECT COUNT(*) FROM tts_audio_files WHERE file_name = ?",
                (fname,),
            )
            if cursor.fetchone()[0] == 0:
                tts_files_to_delete.append(fname)

        connection.commit()
        print("Meeting and related records deleted successfully!")

    except NotFoundError:
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to delete meeting: {error}") from error

    finally:
        connection.close()

    # Delete physical files ONLY after DB commit succeeded.
    if upload_to_delete and upload_dir is not None:
        upload_path = Path(upload_dir) / Path(upload_to_delete).name
        if upload_path.is_file():
            upload_path.unlink(missing_ok=True)

    if tts_files_to_delete and tts_dir is not None:
        tts_base = Path(tts_dir)
        for fname in tts_files_to_delete:
            tts_path = tts_base / Path(fname).name
            if tts_path.is_file():
                tts_path.unlink(missing_ok=True)


_MEETING_LIST_SELECT = """
    SELECT
        meetings.*,
        COALESCE(
            (SELECT NULLIF(TRIM(s.original_summary), '') FROM summaries s WHERE s.meeting_id = meetings.id ORDER BY s.id ASC LIMIT 1),
            (SELECT NULLIF(TRIM(s.translated_summary), '') FROM summaries s WHERE s.meeting_id = meetings.id ORDER BY s.id ASC LIMIT 1)
        ) AS summary_preview,
        COALESCE(
            (SELECT t.language_code FROM transcripts t WHERE t.meeting_id = meetings.id ORDER BY t.id ASC LIMIT 1),
            (SELECT s.language_code FROM summaries s WHERE s.meeting_id = meetings.id ORDER BY s.id ASC LIMIT 1)
        ) AS language_code
    FROM meetings
"""


def _serialize_meeting_list_row(row):
    item = dict(row)
    preview = item.get("summary_preview")
    if isinstance(preview, str):
        collapsed = " ".join(preview.split())
        if not collapsed:
            item["summary_preview"] = None
        elif len(collapsed) > 240:
            item["summary_preview"] = f"{collapsed[:237].rstrip()}..."
        else:
            item["summary_preview"] = collapsed
    return item


def search_meetings(search_text, user_id=None):
    """Search meetings by title, optionally scoped to a user_id."""

    if not isinstance(search_text, str):
        raise ValidationError("Search text must be a string.")

    search_text = search_text.strip()

    if not search_text:
        raise ValidationError("Search text cannot be empty.")

    escaped = _escape_like_pattern(search_text)
    conditions = ["title LIKE ? ESCAPE '\\'"]
    params = [f"%{escaped}%"]

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            f"""
            {_MEETING_LIST_SELECT}
            WHERE {" AND ".join(conditions)}
            ORDER BY meeting_date DESC, id DESC
            """,
            params,
        )

        meetings = cursor.fetchall()
        return [_serialize_meeting_list_row(meeting) for meeting in meetings]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to search meetings: {error}") from error

    finally:
        connection.close()


def filter_meetings_by_status(status):
    """Retrieve meetings based on their status."""

    validated_status = _validate_meeting_status(status)
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM meetings
            WHERE status = ?
            ORDER BY meeting_date DESC, id DESC
            """,
            (validated_status,),
        )

        meetings = cursor.fetchall()
        return [dict(meeting) for meeting in meetings]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to filter meetings by status: {error}") from error

    finally:
        connection.close()


def filter_meetings_by_date(start_date=None, end_date=None):
    """Retrieve meetings within an optional start_date and/or end_date range."""

    if start_date is None and end_date is None:
        raise ValidationError("Provide at least start_date or end_date.")

    conditions, params = _build_date_conditions(start_date, end_date)
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            f"""
            SELECT *
            FROM meetings
            WHERE {" AND ".join(conditions)}
            ORDER BY meeting_date DESC, id DESC
            """,
            params,
        )

        meetings = cursor.fetchall()
        return [dict(meeting) for meeting in meetings]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to filter meetings by date: {error}") from error

    finally:
        connection.close()


def sort_meetings(sort_by="newest_first", order=None):
    """Retrieve meetings sorted by a validated sorting option."""

    order_clause = _resolve_sort_clause(sort_by, order)
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            f"""
            SELECT *
            FROM meetings
            ORDER BY {order_clause}
            """
        )

        meetings = cursor.fetchall()
        return [dict(meeting) for meeting in meetings]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to sort meetings: {error}") from error

    finally:
        connection.close()


def search_action_items(
    task=None,
    assigned_to=None,
    status=None,
    meeting_id=None,
    user_id=None,
):
    """Search action items by task description, assigned person, status, meeting, and/or user."""

    if (
        task is None
        and assigned_to is None
        and status is None
        and meeting_id is None
        and user_id is None
    ):
        raise ValidationError(
            "Provide at least one search criterion: task, assigned_to, status, or meeting_id."
        )

    conditions = []
    params = []

    if task is not None:
        if not isinstance(task, str) or not task.strip():
            raise ValidationError("task search text must be a non-empty string.")
        conditions.append("action_items.task LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like_pattern(task.strip())}%")

    if assigned_to is not None:
        if not isinstance(assigned_to, str) or not assigned_to.strip():
            raise ValidationError("assigned_to search text must be a non-empty string.")
        conditions.append("action_items.assigned_to LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like_pattern(assigned_to.strip())}%")

    if status is not None:
        validated_status = _validate_action_item_status(status)
        conditions.append("action_items.status = ?")
        params.append(validated_status)

    if meeting_id is not None:
        validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
        conditions.append("action_items.meeting_id = ?")
        params.append(validated_meeting_id)

    if user_id is not None:
        validated_user_id = _validate_positive_id(user_id, "user_id")
        conditions.append("meetings.user_id = ?")
        params.append(validated_user_id)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            f"""
            SELECT action_items.*, meetings.title AS meeting_title
            FROM action_items
            LEFT JOIN meetings ON meetings.id = action_items.meeting_id
            WHERE {" AND ".join(conditions)}
            ORDER BY action_items.id DESC
            """,
            params,
        )

        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to search action items: {error}") from error

    finally:
        connection.close()


def filter_meetings(
    title=None,
    start_date=None,
    end_date=None,
    status=None,
    user_id=None,
    sort_by="newest_first",
    order=None,
):
    """Filter meetings by any combination of title, date range, status, user, and sort."""

    conditions = []
    params = []

    if title is not None:
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("Title filter cannot be empty.")
        conditions.append("title LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like_pattern(title.strip())}%")

    if start_date is not None or end_date is not None:
        date_conditions, date_params = _build_date_conditions(start_date, end_date)
        conditions.extend(date_conditions)
        params.extend(date_params)

    if status is not None:
        conditions.append("status = ?")
        params.append(_validate_meeting_status(status))

    if user_id is not None:
        conditions.append("user_id = ?")
        params.append(_validate_positive_id(user_id, "user_id"))

    order_clause = _resolve_sort_clause(sort_by, order)
    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            f"""
            {_MEETING_LIST_SELECT}
            {where_clause}
            ORDER BY {order_clause}
            """,
            params,
        )

        rows = cursor.fetchall()
        return [_serialize_meeting_list_row(row) for row in rows]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to filter meetings: {error}") from error

    finally:
        connection.close()


ALLOWED_JOB_STATUSES = {
    "pending",
    "processing",
    "completed",
    "failed",
}


def upsert_processing_job(
    meeting_id,
    stage,
    status,
    total_chunks=0,
    completed_chunks=0,
    failed_chunks=0,
    progress_percentage=0.0,
    audio_format=None,
    duration_seconds=None,
    error_message=None,
):
    """Create or update persistent pipeline processing status for a meeting."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    if not isinstance(stage, str) or not stage.strip():
        raise ValidationError("stage cannot be empty.")
    if status not in ALLOWED_JOB_STATUSES:
        raise ValidationError(f"Invalid processing job status: {status}")

    connection = get_connection()

    try:
        cursor = connection.cursor()
        _ensure_meeting_exists(cursor, validated_meeting_id)

        cursor.execute(
            """
            INSERT INTO processing_jobs (
                meeting_id,
                stage,
                status,
                total_chunks,
                completed_chunks,
                failed_chunks,
                progress_percentage,
                audio_format,
                duration_seconds,
                error_message,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(meeting_id) DO UPDATE SET
                stage = excluded.stage,
                status = excluded.status,
                total_chunks = excluded.total_chunks,
                completed_chunks = excluded.completed_chunks,
                failed_chunks = excluded.failed_chunks,
                progress_percentage = excluded.progress_percentage,
                audio_format = COALESCE(excluded.audio_format, processing_jobs.audio_format),
                duration_seconds = COALESCE(excluded.duration_seconds, processing_jobs.duration_seconds),
                error_message = excluded.error_message,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                validated_meeting_id,
                stage.strip(),
                status,
                int(total_chunks),
                int(completed_chunks),
                int(failed_chunks),
                round(float(progress_percentage), 2),
                audio_format,
                duration_seconds,
                error_message,
            ),
        )
        connection.commit()

        cursor.execute(
            "SELECT * FROM processing_jobs WHERE meeting_id = ?",
            (validated_meeting_id,),
        )
        return dict(cursor.fetchone())

    except (NotFoundError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update processing job: {error}") from error

    finally:
        connection.close()


def get_processing_status(meeting_id):
    """Retrieve combined meeting and processing job status, or None if missing."""

    validated_meeting_id = _validate_positive_id(meeting_id, "meeting_id")
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT * FROM meetings WHERE id = ?",
            (validated_meeting_id,),
        )
        meeting = cursor.fetchone()
        if meeting is None:
            return None

        cursor.execute(
            "SELECT * FROM processing_jobs WHERE meeting_id = ?",
            (validated_meeting_id,),
        )
        job = cursor.fetchone()

        if job is None:
            return {
                "meeting_id": meeting["id"],
                "meeting_status": meeting["status"],
                "stage": meeting["status"],
                "status": "completed" if meeting["status"] == "completed" else (
                    "failed" if meeting["status"] == "failed" else "pending"
                ),
                "total_chunks": 0,
                "completed_chunks": 0,
                "failed_chunks": 0,
                "progress_percentage": 100.0 if meeting["status"] == "completed" else 0.0,
                "audio_format": None,
                "duration_seconds": None,
                "error_message": None,
                "updated_at": meeting["created_at"],
            }

        job_dict = dict(job)
        return {
            "meeting_id": meeting["id"],
            "meeting_status": meeting["status"],
            "stage": job_dict["stage"],
            "status": job_dict["status"],
            "total_chunks": job_dict["total_chunks"],
            "completed_chunks": job_dict["completed_chunks"],
            "failed_chunks": job_dict["failed_chunks"],
            "progress_percentage": job_dict["progress_percentage"],
            "audio_format": job_dict["audio_format"],
            "duration_seconds": job_dict["duration_seconds"],
            "error_message": job_dict["error_message"],
            "updated_at": job_dict["updated_at"],
        }

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve processing status: {error}") from error

    finally:
        connection.close()
