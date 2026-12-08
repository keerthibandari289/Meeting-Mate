from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.database import ValidationError


def validate_timezone(tz_name):
    """Validate an IANA timezone name (e.g., 'UTC', 'Asia/Kolkata', 'America/New_York')."""

    if not isinstance(tz_name, str) or not tz_name.strip():
        raise ValidationError("timezone must be a non-empty IANA timezone name.")

    cleaned = tz_name.strip()
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as error:
        raise ValidationError(f"Unsupported timezone: {cleaned}") from error

    return cleaned


def parse_date_string(date_str, field_name="date"):
    if not isinstance(date_str, str) or not date_str.strip():
        raise ValidationError(f"{field_name} must be a non-empty YYYY-MM-DD string.")
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError as error:
        raise ValidationError(
            f"Invalid {field_name} format. Expected YYYY-MM-DD."
        ) from error


def parse_time_string(time_str, field_name="time"):
    if not isinstance(time_str, str) or not time_str.strip():
        raise ValidationError(f"{field_name} must be a non-empty HH:MM or HH:MM:SS string.")
    cleaned = time_str.strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(cleaned, fmt).time()
        except ValueError:
            continue
    raise ValidationError(
        f"Invalid {field_name} format. Expected HH:MM or HH:MM:SS."
    )


def parse_local_datetime(dt_str, tz_name="UTC", field_name="remind_at"):
    """Parse a local datetime (or date) string in tz_name and return (local_str, utc_str)."""

    valid_tz = validate_timezone(tz_name)
    if not isinstance(dt_str, str) or not dt_str.strip():
        raise ValidationError(f"{field_name} must be a non-empty datetime string.")

    cleaned = dt_str.strip().replace("T", " ")
    parsed = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            if fmt == "%Y-%m-%d":
                parsed = parsed.replace(hour=9, minute=0, second=0)
            break
        except ValueError:
            continue

    if parsed is None:
        raise ValidationError(
            f"Invalid {field_name} format. Use YYYY-MM-DD HH:MM:SS or YYYY-MM-DD HH:MM."
        )

    zone = ZoneInfo(valid_tz)
    aware_local = parsed.replace(tzinfo=zone)
    aware_utc = aware_local.astimezone(timezone.utc)

    return (
        aware_local.strftime("%Y-%m-%d %H:%M:%S"),
        aware_utc.strftime("%Y-%m-%d %H:%M:%S"),
    )


def date_and_time_to_utc(event_date, event_time, tz_name="UTC"):
    """Convert YYYY-MM-DD and HH:MM[:SS] in tz_name into canonical UTC YYYY-MM-DD HH:MM:SS."""

    valid_tz = validate_timezone(tz_name)
    d = parse_date_string(event_date, "event_date")
    t = parse_time_string(event_time, "time")
    naive = datetime.combine(d, t)
    aware_local = naive.replace(tzinfo=ZoneInfo(valid_tz))
    aware_utc = aware_local.astimezone(timezone.utc)
    return aware_utc.strftime("%Y-%m-%d %H:%M:%S")


def utc_now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def utc_to_local_str(utc_str, tz_name="UTC"):
    valid_tz = validate_timezone(tz_name)
    dt = datetime.strptime(utc_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(valid_tz)).strftime("%Y-%m-%d %H:%M:%S")
