from datetime import datetime, timedelta, timezone as dt_timezone
import hashlib
import logging
import math
import os
import secrets
import sqlite3

from app.auth import hash_password, validate_password_strength
from app.database import DatabaseError, NotFoundError, ValidationError, get_connection
from app.email_service import (
    EmailDeliveryError,
    build_password_reset_url,
    send_password_reset_email,
)
from app.groq_client import redact_secrets
from app.user_repository import (
    _validate_email,
    get_user_auth_record_by_email,
    update_user_password_and_revoke_sessions,
)

logger = logging.getLogger(__name__)

RESET_TOKEN_BYTES = 32
RESET_TOKEN_TTL_SECONDS = 15 * 60
RESET_RESEND_COOLDOWN_SECONDS = 60
_DATETIME_FMT = "%Y-%m-%d %H:%M:%S"
GENERIC_RESET_REQUEST_MESSAGE = (
    "If an account with that email address exists, a password reset link has been sent."
)


class PasswordResetCooldownError(Exception):
    """Raised when a password reset request repeats before its cooldown expires."""

    def __init__(self, remaining_seconds: int, cooldown_until: str):
        self.remaining_seconds = max(1, int(remaining_seconds))
        self.cooldown_until = cooldown_until
        super().__init__(
            f"Please wait {self.remaining_seconds} seconds before requesting another password reset link."
        )


def get_reset_cooldown_seconds() -> int:
    raw = os.getenv("PASSWORD_RESET_COOLDOWN_SECONDS", str(RESET_RESEND_COOLDOWN_SECONDS))
    try:
        parsed = int(str(raw).strip())
        return parsed if parsed >= 1 else RESET_RESEND_COOLDOWN_SECONDS
    except ValueError:
        return RESET_RESEND_COOLDOWN_SECONDS


def _utc_now() -> datetime:
    return datetime.now(dt_timezone.utc).replace(tzinfo=None)


def _format_utc(dt_value: datetime) -> str:
    return dt_value.strftime(_DATETIME_FMT)


def _parse_utc(raw_value: str | None) -> datetime | None:
    if not raw_value:
        return None
    text = str(raw_value).strip()
    for fmt in (_DATETIME_FMT, "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def hash_reset_token(raw_token: str) -> str:
    """Return deterministic SHA-256 hex digest of a cryptographically random reset token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _invalidate_token_by_id(token_id: int | None) -> None:
    if not token_id:
        return
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE password_reset_tokens SET invalidated_at = ? WHERE id = ? AND used_at IS NULL",
            (_format_utc(_utc_now()), token_id),
        )
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
    finally:
        connection.close()


def _ensure_cooldown_table(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_cooldowns (
            email_hash TEXT PRIMARY KEY,
            last_requested_at DATETIME NOT NULL,
            cooldown_until DATETIME NOT NULL
        )
        """
    )


def _acquire_reset_cooldown(cleaned_email: str, cooldown_seconds: int) -> None:
    """
    Atomically enforce and record per-normalized-email cooldown in SQLite.
    Applies identically to registered and unregistered emails to prevent enumeration.
    """

    email_hash = hash_reset_token(cleaned_email)
    now = _utc_now()
    cooldown_until = now + timedelta(seconds=cooldown_seconds)
    now_str = _format_utc(now)
    until_str = _format_utc(cooldown_until)

    connection = get_connection()
    try:
        cursor = connection.cursor()
        _ensure_cooldown_table(cursor)
        connection.commit()

        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute(
            """
            SELECT cooldown_until
            FROM password_reset_cooldowns
            WHERE email_hash = ?
            LIMIT 1
            """,
            (email_hash,),
        )
        row = cursor.fetchone()
        if row is not None:
            existing_until = _parse_utc(row["cooldown_until"])
            if existing_until is not None and existing_until > now:
                remaining = max(1, math.ceil((existing_until - now).total_seconds()))
                connection.rollback()
                raise PasswordResetCooldownError(
                    remaining_seconds=remaining,
                    cooldown_until=_format_utc(existing_until),
                )

        cursor.execute(
            """
            INSERT INTO password_reset_cooldowns (email_hash, last_requested_at, cooldown_until)
            VALUES (?, ?, ?)
            ON CONFLICT(email_hash) DO UPDATE SET
                last_requested_at = excluded.last_requested_at,
                cooldown_until = excluded.cooldown_until
            """,
            (email_hash, now_str, until_str),
        )
        connection.commit()
    except PasswordResetCooldownError:
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to enforce password reset cooldown: {error}") from error
    finally:
        connection.close()


def request_password_reset(email: str) -> dict:
    """
    Enforce persistent per-email resend cooldown, create a single-use password reset token hash
    (15-min expiry) for a registered email, and dispatch an HTML reset link via Gmail SMTP.
    Always returns a generic non-enumerating message without exposing registered status.
    """

    cleaned_email = _validate_email(email)
    cooldown_seconds = get_reset_cooldown_seconds()
    _acquire_reset_cooldown(cleaned_email, cooldown_seconds)

    user = get_user_auth_record_by_email(cleaned_email)
    if user is None:
        return {
            "message": GENERIC_RESET_REQUEST_MESSAGE,
            "cooldown_seconds": cooldown_seconds,
            "retry_after_seconds": cooldown_seconds,
        }

    raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
    token_hash = hash_reset_token(raw_token)
    now = _utc_now()
    expires_at = now + timedelta(seconds=RESET_TOKEN_TTL_SECONDS)

    connection = get_connection()
    token_row_id = None
    try:
        cursor = connection.cursor()
        # Invalidate prior unused reset links for this account when issuing a fresh one.
        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET invalidated_at = ?
            WHERE user_id = ? AND used_at IS NULL AND invalidated_at IS NULL
            """,
            (_format_utc(now), user["id"]),
        )
        cursor.execute(
            """
            INSERT INTO password_reset_tokens (
                user_id, token_hash, expires_at, created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                user["id"],
                token_hash,
                _format_utc(expires_at),
                _format_utc(now),
            ),
        )
        token_row_id = cursor.lastrowid
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to create password reset token: {error}") from error
    finally:
        connection.close()

    reset_url = build_password_reset_url(raw_token)
    try:
        send_password_reset_email(
            recipient_email=user["email"].strip(),
            reset_url=reset_url,
            recipient_name=user.get("name"),
            expiry_minutes=RESET_TOKEN_TTL_SECONDS // 60,
        )
    except EmailDeliveryError as error:
        _invalidate_token_by_id(token_row_id)
        safe_detail = redact_secrets(str(error)).replace(raw_token, "[REDACTED]")
        logger.warning(
            "Password reset email delivery failed for user_id=%s: %s",
            user["id"],
            safe_detail,
        )

    return {
        "message": GENERIC_RESET_REQUEST_MESSAGE,
        "cooldown_seconds": cooldown_seconds,
        "retry_after_seconds": cooldown_seconds,
    }


def _fetch_active_reset_token(raw_token: str) -> dict:
    if not isinstance(raw_token, str) or not raw_token.strip():
        raise ValidationError("This password reset link is invalid or has expired.")

    token_hash = hash_reset_token(raw_token.strip())
    now = _utc_now()

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT prt.*, u.email AS user_email
            FROM password_reset_tokens prt
            JOIN users u ON u.id = prt.user_id
            WHERE prt.token_hash = ?
            LIMIT 1
            """,
            (token_hash,),
        )
        row = cursor.fetchone()
        if row is None:
            raise ValidationError("This password reset link is invalid or has expired.")

        record = dict(row)
        if record.get("used_at") is not None or record.get("invalidated_at") is not None:
            raise ValidationError("This password reset link is invalid or has expired.")

        expires_at = _parse_utc(record.get("expires_at"))
        if expires_at is None or now > expires_at:
            raise ValidationError("This password reset link is invalid or has expired.")

        return record
    except ValidationError:
        raise
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to validate password reset token: {error}") from error
    finally:
        connection.close()


def validate_reset_token(raw_token: str) -> dict:
    """Validate whether a plaintext password reset token is active and unexpired."""
    _fetch_active_reset_token(raw_token)
    return {"valid": True, "message": "Password reset link is valid."}


def complete_password_reset(
    raw_token: str,
    new_password: str,
    confirm_password: str | None = None,
) -> dict:
    """
    Verify a single-use reset token, update bcrypt password hash, revoke existing JWTs,
    and invalidate the used token plus all other outstanding reset tokens for the user.
    """

    if confirm_password is not None and new_password != confirm_password:
        raise ValidationError("Passwords do not match.")

    validate_password_strength(new_password)
    record = _fetch_active_reset_token(raw_token)
    pw_hash = hash_password(new_password)
    now_str = _format_utc(_utc_now())

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?, invalidated_at = ?
            WHERE id = ? AND used_at IS NULL AND invalidated_at IS NULL
            """,
            (now_str, now_str, record["id"]),
        )
        if cursor.rowcount == 0:
            connection.rollback()
            raise ValidationError("This password reset link is invalid or has expired.")

        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET invalidated_at = ?
            WHERE user_id = ? AND id != ? AND used_at IS NULL AND invalidated_at IS NULL
            """,
            (now_str, record["user_id"], record["id"]),
        )
        connection.commit()
    except ValidationError:
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to consume password reset token: {error}") from error
    finally:
        connection.close()

    updated_user = update_user_password_and_revoke_sessions(record["user_id"], pw_hash)
    if updated_user is None:
        raise NotFoundError("User not found.")

    return {
        "message": "Password updated successfully. You can now sign in with your new password.",
    }
