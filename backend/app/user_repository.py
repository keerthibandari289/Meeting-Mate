import re
import sqlite3

from app.database import (
    DatabaseError,
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.language_config import SUPPORTED_LANGUAGES
from app.timezone_utils import validate_timezone

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _sanitize_user_row(row):
    if row is None:
        return None
    data = dict(row)
    data["has_password"] = bool(data.get("password_hash"))
    data.pop("password_hash", None)
    data["email_verified"] = bool(data.get("email_verified", 1))
    data.pop("mobile_number", None)
    data.pop("mobile_verified", None)
    data["token_version"] = int(data.get("token_version", 0) or 0)
    return data


def _validate_user_id(user_id):
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise ValidationError("user_id must be a positive integer.")
    return user_id


def _validate_name(name):
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("User name cannot be empty.")
    return name.strip()


def _validate_email(email):
    if not isinstance(email, str) or not email.strip():
        raise ValidationError("Email cannot be empty.")
    cleaned = email.strip().lower()
    if not _EMAIL_PATTERN.match(cleaned):
        raise ValidationError("Invalid email address format.")
    return cleaned


def _validate_preferred_language(language_code):
    if not isinstance(language_code, str) or not language_code.strip():
        raise ValidationError("Preferred language cannot be empty.")
    cleaned = language_code.strip().lower()
    if cleaned not in SUPPORTED_LANGUAGES:
        raise ValidationError(f"Unsupported preferred language: {cleaned}")
    return cleaned


def create_user(
    name,
    email,
    preferred_language="en",
    timezone="UTC",
    password_hash=None,
    email_verified=1,
):
    """Create a new user after validating profile fields and preventing duplicates."""

    cleaned_name = _validate_name(name)
    cleaned_email = _validate_email(email)
    cleaned_language = _validate_preferred_language(preferred_language)
    cleaned_timezone = validate_timezone(timezone)
    verified_flag = 1 if email_verified else 0

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT id FROM users WHERE LOWER(email) = ?",
            (cleaned_email,),
        )
        if cursor.fetchone() is not None:
            raise DuplicateRecordError("A user with this email already exists.")

        cursor.execute(
            """
            INSERT INTO users (
                name, email, preferred_language, timezone,
                password_hash, email_verified, token_version
            )
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (
                cleaned_name,
                cleaned_email,
                cleaned_language,
                cleaned_timezone,
                password_hash,
                verified_flag,
            ),
        )
        user_id = cursor.lastrowid
        connection.commit()

        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        return _sanitize_user_row(cursor.fetchone())

    except DuplicateRecordError:
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError(
            "A user with this email already exists."
        ) from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create user: {error}") from error

    finally:
        connection.close()


def get_user_auth_record_by_email(email):
    """Internal helper returning full user row including password_hash for login verification."""

    cleaned_email = _validate_email(email)
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT * FROM users WHERE LOWER(TRIM(email)) = ?",
            (cleaned_email,),
        )
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve user auth record: {error}") from error
    finally:
        connection.close()


def mark_user_email_verified(user_id):
    """Mark a user's email address as verified."""

    validated_id = _validate_user_id(user_id)
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE users SET email_verified = 1 WHERE id = ?",
            (validated_id,),
        )
        if cursor.rowcount == 0:
            raise NotFoundError("User not found.")
        connection.commit()
        cursor.execute("SELECT * FROM users WHERE id = ?", (validated_id,))
        return _sanitize_user_row(cursor.fetchone())
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to verify user email: {error}") from error
    finally:
        connection.close()


def update_user_password_and_revoke_sessions(user_id, password_hash):
    """Update user password hash, ensure email_verified=1, and increment token_version to revoke old JWTs."""

    validated_id = _validate_user_id(user_id)
    if not isinstance(password_hash, str) or not password_hash.strip():
        raise ValidationError("Password hash cannot be empty.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE users
            SET password_hash = ?,
                email_verified = 1,
                token_version = COALESCE(token_version, 0) + 1
            WHERE id = ?
            """,
            (password_hash, validated_id),
        )
        if cursor.rowcount == 0:
            raise NotFoundError("User not found.")
        connection.commit()
        cursor.execute("SELECT * FROM users WHERE id = ?", (validated_id,))
        return _sanitize_user_row(cursor.fetchone())
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update user password: {error}") from error
    finally:
        connection.close()


def get_user_by_id(user_id):
    """Retrieve a user record by primary key ID, or None if not found."""

    validated_id = _validate_user_id(user_id)
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (validated_id,))
        row = cursor.fetchone()
        return _sanitize_user_row(row)

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve user: {error}") from error

    finally:
        connection.close()


def get_user_by_email(email):
    """Retrieve a user record by email (case-insensitive), or None if not found."""

    cleaned_email = _validate_email(email)
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT * FROM users WHERE LOWER(TRIM(email)) = ?",
            (cleaned_email,),
        )
        row = cursor.fetchone()
        return _sanitize_user_row(row)

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve user by email: {error}") from error

    finally:
        connection.close()


def list_users():
    """Retrieve all users ordered by creation time and ID."""

    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM users ORDER BY created_at DESC, id DESC")
        return [_sanitize_user_row(row) for row in cursor.fetchall()]

    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list users: {error}") from error

    finally:
        connection.close()


def update_user_profile(
    user_id,
    name=None,
    email=None,
    preferred_language=None,
    timezone=None,
):
    """Update a user's name, email, preferred language, and/or timezone."""

    validated_id = _validate_user_id(user_id)

    if (
        name is None
        and email is None
        and preferred_language is None
        and timezone is None
    ):
        raise ValidationError(
            "Provide at least one field (name, email, preferred_language, or timezone) to update."
        )

    updates = []
    values = []

    if name is not None:
        updates.append("name = ?")
        values.append(_validate_name(name))

    cleaned_email = None
    if email is not None:
        cleaned_email = _validate_email(email)
        updates.append("email = ?")
        values.append(cleaned_email)

    if preferred_language is not None:
        updates.append("preferred_language = ?")
        values.append(_validate_preferred_language(preferred_language))

    if timezone is not None:
        updates.append("timezone = ?")
        values.append(validate_timezone(timezone))

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("SELECT id FROM users WHERE id = ?", (validated_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("User not found.")

        if cleaned_email is not None:
            cursor.execute(
                "SELECT id FROM users WHERE LOWER(email) = ? AND id != ?",
                (cleaned_email, validated_id),
            )
            if cursor.fetchone() is not None:
                raise DuplicateRecordError("Another user already uses this email.")

        values.append(validated_id)
        cursor.execute(
            f"""
            UPDATE users
            SET {", ".join(updates)}
            WHERE id = ?
            """,
            values,
        )
        connection.commit()

        cursor.execute("SELECT * FROM users WHERE id = ?", (validated_id,))
        return _sanitize_user_row(cursor.fetchone())

    except (NotFoundError, DuplicateRecordError):
        connection.rollback()
        raise

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise DuplicateRecordError("Duplicate or invalid user profile data.") from error

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to update user profile: {error}") from error

    finally:
        connection.close()


def update_user_preferred_language(user_id, preferred_language):
    """Update only a user's preferred output language."""

    return update_user_profile(
        user_id,
        preferred_language=_validate_preferred_language(preferred_language),
    )


def get_user_preferred_language(user_id):
    """Retrieve a user's preferred language, defaulting to 'en' if unset."""

    user = get_user_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found.")

    preferred = (user.get("preferred_language") or "en").strip().lower()
    if preferred not in SUPPORTED_LANGUAGES:
        return "en"
    return preferred


def update_user_timezone(user_id, timezone):
    """Update only a user's preferred IANA timezone."""

    return update_user_profile(user_id, timezone=validate_timezone(timezone))


def get_user_timezone(user_id):
    """Retrieve a user's preferred IANA timezone, defaulting to 'UTC'."""

    user = get_user_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found.")
    tz = (user.get("timezone") or "UTC").strip()
    try:
        return validate_timezone(tz)
    except ValidationError:
        return "UTC"


def delete_user(user_id):
    """Delete a user if no meetings reference the user."""

    validated_id = _validate_user_id(user_id)
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("SELECT id FROM users WHERE id = ?", (validated_id,))
        if cursor.fetchone() is None:
            raise NotFoundError("User not found.")

        cursor.execute(
            "SELECT COUNT(*) FROM meetings WHERE user_id = ?",
            (validated_id,),
        )
        if cursor.fetchone()[0] > 0:
            raise ValidationError(
                "Cannot delete user while meetings are assigned to them."
            )

        cursor.execute("DELETE FROM users WHERE id = ?", (validated_id,))
        connection.commit()

    except (NotFoundError, ValidationError):
        connection.rollback()
        raise

    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to delete user: {error}") from error

    finally:
        connection.close()
