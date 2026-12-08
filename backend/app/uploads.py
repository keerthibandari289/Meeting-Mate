from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone as dt_timezone
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import uuid

from app.audio_formats import get_audio_format, validate_audio_signature
from app.database import DatabaseError, get_connection

MAX_UPLOAD_BYTES = 1_000_000_000
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"


class UploadTooLarge(ValueError):
    """Raised when a recording exceeds the upload limit."""


def validate_upload_size(byte_count):
    if type(byte_count) is not int or byte_count <= 0:
        raise ValueError("File size must be a positive whole number of bytes.")
    if byte_count > MAX_UPLOAD_BYTES:
        raise UploadTooLarge("Maximum recording size is 1 GB.")


@contextmanager
def receive_upload(chunks, expected_bytes):
    validate_upload_size(expected_bytes)

    with TemporaryDirectory() as folder:
        path = Path(folder) / "recording"
        received = 0

        with path.open("wb") as output:
            for chunk in chunks:
                received += len(chunk)
                if received > MAX_UPLOAD_BYTES:
                    raise UploadTooLarge("Maximum recording size is 1 GB.")
                if received > expected_bytes:
                    raise ValueError("Received more bytes than expected.")
                output.write(chunk)

        if received != expected_bytes:
            raise ValueError("Upload ended early.")

        yield path


@asynccontextmanager
async def receive_upload_async(async_chunks, expected_bytes):
    """Incrementally stream an async request body to a temp file without full-RAM buffering."""
    validate_upload_size(expected_bytes)

    with TemporaryDirectory() as folder:
        path = Path(folder) / "recording"
        received = 0

        with path.open("wb") as output:
            async for chunk in async_chunks:
                if not chunk:
                    continue
                received += len(chunk)
                if received > MAX_UPLOAD_BYTES:
                    raise UploadTooLarge("Maximum recording size is 1 GB.")
                if received > expected_bytes:
                    raise ValueError("Received more bytes than expected.")
                output.write(chunk)

        if received != expected_bytes:
            raise ValueError("Upload ended early.")

        yield path


def save_uploaded_stream(chunks, filename, upload_dir=UPLOAD_DIR):
    """Stream an uploaded audio file to disk, validating size, extension, and signature."""

    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Uploaded filename is required.")

    safe_name = Path(filename.strip()).name
    audio_format = get_audio_format(safe_name)
    extension = Path(safe_name).suffix.lower()

    target_dir = Path(upload_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    upload_id = uuid.uuid4().hex
    stored_file_name = f"{upload_id}{extension}"
    target_path = target_dir / stored_file_name

    hasher = hashlib.sha256()
    header = bytearray()
    total_bytes = 0

    try:
        with target_path.open("wb") as output:
            for chunk in chunks:
                if not chunk:
                    continue
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise UploadTooLarge("Maximum recording size is 1 GB.")
                if len(header) < 64:
                    needed = 64 - len(header)
                    header.extend(chunk[:needed])
                hasher.update(chunk)
                output.write(chunk)

        if total_bytes == 0:
            raise ValueError("Uploaded audio file is empty.")

        validate_audio_signature(safe_name, bytes(header))

        return {
            "upload_id": upload_id,
            "filename": safe_name,
            "stored_file_name": stored_file_name,
            "format": audio_format,
            "size_bytes": total_bytes,
            "file_hash": hasher.hexdigest(),
            "file_path": target_path,
        }
    except Exception:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise


def register_uploaded_file(
    upload_id,
    user_id,
    file_name,
    original_filename=None,
    file_hash=None,
):
    """Persist ownership metadata for an uploaded file in SQLite."""

    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO uploaded_files (
                upload_id,
                user_id,
                file_name,
                original_filename,
                file_hash
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (upload_id, user_id, file_name, original_filename, file_hash),
        )
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to register uploaded file: {error}") from error
    finally:
        connection.close()


def get_uploaded_file_record(upload_id):
    """Retrieve ownership metadata for an upload_id, or None."""

    if (
        not isinstance(upload_id, str)
        or len(upload_id) != 32
        or not all(ch in "0123456789abcdef" for ch in upload_id.lower())
    ):
        raise ValueError("Invalid upload_id.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT * FROM uploaded_files WHERE upload_id = ?",
            (upload_id.lower(),),
        )
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve uploaded file record: {error}") from error
    finally:
        connection.close()


def resolve_uploaded_file(upload_id, upload_dir=UPLOAD_DIR):
    """Safely resolve a previously uploaded file by its hex upload_id."""

    if (
        not isinstance(upload_id, str)
        or len(upload_id) != 32
        or not all(ch in "0123456789abcdef" for ch in upload_id.lower())
    ):
        raise ValueError("Invalid upload_id.")

    target_dir = Path(upload_dir)
    if not target_dir.is_dir():
        return None

    matches = list(target_dir.glob(f"{upload_id.lower()}.*"))
    return matches[0] if matches else None


def cleanup_stale_uploads(max_age_hours=24, upload_dir=UPLOAD_DIR):
    """Safely delete stale unprocessed upload files without touching active or linked meeting files."""

    target_dir = Path(upload_dir)
    if not target_dir.is_dir():
        return {"deleted_files": 0, "deleted_records": 0}

    cutoff_dt = datetime.now(dt_timezone.utc) - timedelta(hours=max(0, float(max_age_hours)))
    cutoff_str = cutoff_dt.strftime("%Y-%m-%d %H:%M:%S")
    cutoff_epoch = cutoff_dt.timestamp()

    connection = get_connection()
    deleted_files = 0
    deleted_records = 0

    try:
        cursor = connection.cursor()
        # Any file referenced by an existing meeting must be preserved.
        cursor.execute(
            "SELECT uploaded_file_name FROM meetings WHERE uploaded_file_name IS NOT NULL"
        )
        linked_files = {row["uploaded_file_name"] for row in cursor.fetchall()}

        cursor.execute(
            "SELECT upload_id, file_name FROM uploaded_files WHERE created_at <= ?",
            (cutoff_str,),
        )
        stale_rows = [dict(row) for row in cursor.fetchall()]

        stale_ids_to_remove = []
        for row in stale_rows:
            if row["file_name"] in linked_files:
                continue
            stale_ids_to_remove.append((row["upload_id"], row["file_name"]))

        if stale_ids_to_remove:
            for uid, _fname in stale_ids_to_remove:
                cursor.execute("DELETE FROM uploaded_files WHERE upload_id = ?", (uid,))
                deleted_records += cursor.rowcount
            connection.commit()

            for _uid, fname in stale_ids_to_remove:
                path = target_dir / fname
                if path.is_file():
                    path.unlink(missing_ok=True)
                    deleted_files += 1

        # Also clean orphan untracked files in upload_dir older than cutoff
        cursor.execute("SELECT file_name FROM uploaded_files")
        tracked_files = {row["file_name"] for row in cursor.fetchall()}

        for item in target_dir.iterdir():
            if not item.is_file():
                continue
            if item.name in linked_files or item.name in tracked_files:
                continue
            if item.stat().st_mtime <= cutoff_epoch:
                item.unlink(missing_ok=True)
                deleted_files += 1

        return {"deleted_files": deleted_files, "deleted_records": deleted_records}
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to clean stale uploads: {error}") from error
    finally:
        connection.close()