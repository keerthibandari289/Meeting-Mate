from copy import deepcopy
from datetime import datetime, timedelta, timezone as dt_timezone
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time

from app.action_extractor import extract_meeting_actions
from app.audio_preprocessing import decode_and_normalize_audio, probe_audio
from app.audio_segmentation import (
    DEFAULT_MAX_CHUNK_BYTES,
    DEFAULT_OVERLAP_SECONDS,
    split_wav,
)
from app.calendar_repository import extract_and_save_meeting_suggestion
from app.chunk_manager import ChunkManager
from app.database import (
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.language_config import SUPPORTED_LANGUAGES
from app.meeting_repository import (
    create_meeting,
    get_meeting_by_file_hash,
    get_meeting_details,
    save_complete_meeting,
    update_meeting,
    upsert_processing_job,
)
from app.meeting_summary import generate_meeting_summary
from app.multilingual_service import (
    resolve_target_language,
    save_pipeline_translation_snapshot,
)
from app.transcription import (
    GROQ_TRANSCRIPTION_MODEL,
    MAX_TRANSCRIPTION_BYTES,
    TranscriptionError,
    transcribe_audio_file,
)
from app.transcript_merger import merge_chunk_segments, merge_chunk_transcripts
from app.translation import translate_text
from app.user_repository import get_user_by_id

_HASH_BLOCK_BYTES = 1024 * 1024
_ACTIVE_MEETING_JOBS = set()
_ACTIVE_MEETING_JOBS_LOCK = threading.Lock()


def compute_file_sha256(file_path):
    """Stream a file in 1 MB blocks to compute its SHA-256 digest without loading it into RAM."""

    hasher = hashlib.sha256()
    with Path(file_path).open("rb") as source:
        while True:
            block = source.read(_HASH_BLOCK_BYTES)
            if not block:
                break
            hasher.update(block)
    return hasher.hexdigest()


def translate_text_value(value, target_language):
    """Translate a non-empty text value."""

    if not isinstance(value, str) or not value.strip():
        return value

    result = translate_text(value, target_language)
    return result["translated_text"]


def translate_actions(actions, target_language):
    """Translate descriptions while preserving structured values."""

    translated = deepcopy(actions) if isinstance(actions, dict) else {}
    translated.setdefault("action_items", [])
    translated.setdefault("decisions", [])
    translated.setdefault("follow_up_items", [])
    if not isinstance(translated.get("next_meeting"), dict):
        translated["next_meeting"] = {}

    for item in translated["action_items"]:
        if isinstance(item, dict):
            item["task"] = translate_text_value(
                item.get("task"), target_language
            )

    for item in translated["decisions"]:
        if isinstance(item, dict):
            item["decision"] = translate_text_value(
                item.get("decision"), target_language
            )

    for item in translated["follow_up_items"]:
        if isinstance(item, dict):
            item["description"] = translate_text_value(
                item.get("description"), target_language
            )

    next_meeting = translated["next_meeting"]

    next_meeting["reason"] = translate_text_value(
        next_meeting.get("reason"), target_language
    )

    return translated


def _should_skip_translation(detected_language, target_language):
    if target_language != "en":
        return False
    if not isinstance(detected_language, str):
        return False
    return detected_language.strip().lower() in {"en", "english"}


def _emit_progress(callback, stage, status, **kwargs):
    if callback is not None:
        callback(stage=stage, status=status, **kwargs)


def process_meeting(
    audio_file_path,
    target_language="en",
    *,
    max_chunk_bytes=DEFAULT_MAX_CHUNK_BYTES,
    overlap_seconds=DEFAULT_OVERLAP_SECONDS,
    max_attempts=3,
    retry_delay_seconds=0.5,
    progress_callback=None,
    transcriber=None,
):
    """Execute the full Phase 7 audio processing workflow for an audio recording."""

    if not isinstance(target_language, str) or not target_language.strip():
        raise ValidationError("target_language cannot be empty.")
    cleaned_lang = target_language.strip().lower()
    if cleaned_lang not in SUPPORTED_LANGUAGES:
        raise ValidationError(f"Unsupported target language: {cleaned_lang}")

    # Avoid nested retries inside ChunkManager: ChunkManager handles chunk retries itself.
    transcribe_fn = transcriber or (
        lambda path: transcribe_audio_file(path, use_retry=False)
    )

    # Step 1 & 2: Validate file, detect format, and inspect streams.
    _emit_progress(progress_callback, "validating", "processing", progress_percentage=5.0)
    probed = probe_audio(audio_file_path)

    audio_format = probed["format"]
    duration_seconds = probed["duration_seconds"]

    with TemporaryDirectory() as work_dir:
        work_path = Path(work_dir)
        normalized_wav = work_path / "normalized.wav"
        chunks_dir = work_path / "chunks"

        # Step 3 & 4: Decode and normalize to 16 kHz mono 16-bit PCM WAV.
        _emit_progress(
            progress_callback,
            "decoding",
            "processing",
            progress_percentage=15.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        normalized = decode_and_normalize_audio(audio_file_path, normalized_wav)
        duration_seconds = normalized["duration_seconds"] or duration_seconds

        # Step 5: Segment normalized WAV into manageable overlapping chunks.
        _emit_progress(
            progress_callback,
            "segmenting",
            "processing",
            progress_percentage=25.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        audio_chunks = split_wav(
            normalized["normalized_path"],
            chunks_dir,
            max_chunk_bytes=max_chunk_bytes,
            overlap_seconds=overlap_seconds,
        )
        if not audio_chunks:
            raise TranscriptionError("Audio segmentation produced zero chunks.")

        chunk_size_limit = min(max_chunk_bytes, MAX_TRANSCRIPTION_BYTES)
        oversized_chunks = [
            chunk
            for chunk in audio_chunks
            if Path(chunk["file_path"]).stat().st_size > chunk_size_limit
        ]
        if oversized_chunks:
            first_bad = oversized_chunks[0]
            bad_size = Path(first_bad["file_path"]).stat().st_size
            raise TranscriptionError(
                f"Chunk {first_bad['chunk_number']} size ({bad_size} bytes) "
                f"exceeds limit ({chunk_size_limit} bytes)."
            )

        # Step 6 & 7: Chunk management, Whisper transcription, and retries.
        manager = ChunkManager(max_attempts=max_attempts)
        manager.add_chunks(audio_chunks)
        chunk_outputs = {}

        total_chunks = len(manager.chunks)
        _emit_progress(
            progress_callback,
            "transcribing",
            "processing",
            total_chunks=total_chunks,
            completed_chunks=0,
            failed_chunks=0,
            progress_percentage=30.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )

        while True:
            chunk = manager.get_next_pending()
            if chunk is None:
                retried = manager.retry_failed()
                if not retried:
                    break
                if retry_delay_seconds > 0:
                    time.sleep(retry_delay_seconds)
                continue

            chunk_id = chunk["chunk_id"]
            manager.mark_processing(chunk_id)

            try:
                chunk_result = transcribe_fn(chunk["file_path"])
                text = (chunk_result.get("text") or "").strip()
                if not text:
                    raise TranscriptionError(
                        f"Empty transcription returned for chunk {chunk['chunk_number']}."
                    )

                manager.mark_completed(chunk_id, text)
                chunk_outputs[chunk["chunk_number"]] = {
                    "chunk_number": chunk["chunk_number"],
                    "start_seconds": chunk["start_seconds"],
                    "end_seconds": chunk["end_seconds"],
                    "model": chunk_result.get("model", GROQ_TRANSCRIPTION_MODEL),
                    "language": chunk_result.get("language"),
                    "duration_seconds": chunk_result.get("duration_seconds"),
                    "segments": chunk_result.get("segments") or [],
                }
            except Exception as error:
                manager.mark_failed(chunk_id, error)

            prog = manager.get_progress()
            overall_pct = 30.0 + (prog["percentage"] / 100.0) * 35.0
            _emit_progress(
                progress_callback,
                "transcribing",
                "processing",
                total_chunks=prog["total"],
                completed_chunks=prog["completed"],
                failed_chunks=prog["failed"],
                progress_percentage=round(overall_pct, 2),
                audio_format=audio_format,
                duration_seconds=duration_seconds,
            )

        failed_chunks = [c for c in manager.chunks if c["status"] == "failed"]
        if failed_chunks:
            first_err = failed_chunks[0]
            raise TranscriptionError(
                f"Chunk {first_err['chunk_number']} failed after "
                f"{first_err['attempts']} attempts: {first_err['error']}"
            )

        # Step 8: Merge transcripts and timestamps in strict chunk order.
        _emit_progress(
            progress_callback,
            "merging",
            "processing",
            total_chunks=total_chunks,
            completed_chunks=total_chunks,
            failed_chunks=0,
            progress_percentage=68.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        ordered_transcripts = manager.get_ordered_transcripts()
        original_transcript = merge_chunk_transcripts(ordered_transcripts)

        ordered_outputs = [
            chunk_outputs[num]
            for num in sorted(chunk_outputs.keys())
        ]
        merged_segments = merge_chunk_segments(ordered_outputs)
        detected_language = next(
            (out["language"] for out in ordered_outputs if out.get("language")),
            None,
        )
        used_model = next(
            (out["model"] for out in ordered_outputs if out.get("model")),
            GROQ_TRANSCRIPTION_MODEL,
        )

        # Step 9: Generate meeting summary.
        _emit_progress(
            progress_callback,
            "summarizing",
            "processing",
            total_chunks=total_chunks,
            completed_chunks=total_chunks,
            failed_chunks=0,
            progress_percentage=76.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        summary_result = generate_meeting_summary(original_transcript)
        original_summary = summary_result["summary"]

        # Step 10: Extract action items, decisions, and follow-up items.
        _emit_progress(
            progress_callback,
            "extracting_actions",
            "processing",
            total_chunks=total_chunks,
            completed_chunks=total_chunks,
            failed_chunks=0,
            progress_percentage=84.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        original_actions = extract_meeting_actions(original_transcript)
        if not isinstance(original_actions, dict):
            original_actions = {}
        original_actions.setdefault("action_items", [])
        original_actions.setdefault("decisions", [])
        original_actions.setdefault("follow_up_items", [])
        if not isinstance(original_actions.get("next_meeting"), dict):
            original_actions["next_meeting"] = {
                "suggested": False,
                "is_confirmed": False,
                "date": None,
                "time": None,
                "reason": None,
            }

        # Step 11: Translate transcript, summary, and action descriptions.
        _emit_progress(
            progress_callback,
            "translating",
            "processing",
            total_chunks=total_chunks,
            completed_chunks=total_chunks,
            failed_chunks=0,
            progress_percentage=92.0,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )
        if _should_skip_translation(detected_language, cleaned_lang):
            translated_transcript = original_transcript
            translated_summary = original_summary
            translated_actions = deepcopy(original_actions)
        else:
            translated_transcript = translate_text_value(
                original_transcript,
                cleaned_lang,
            )
            translated_summary = translate_text_value(
                original_summary,
                cleaned_lang,
            )
            translated_actions = translate_actions(
                original_actions,
                cleaned_lang,
            )

        chunk_summary = [
            {
                "chunk_number": chunk["chunk_number"],
                "start_seconds": chunk["start_seconds"],
                "end_seconds": chunk["end_seconds"],
                "attempts": chunk["attempts"],
                "status": chunk["status"],
            }
            for chunk in sorted(manager.chunks, key=lambda c: c["chunk_number"])
        ]

        return {
            "original_transcript": original_transcript,
            "translated_transcript": translated_transcript,
            "original_summary": original_summary,
            "translated_summary": translated_summary,
            "original_actions": original_actions,
            "translated_actions": translated_actions,
            "transcription_details": {
                "filename": probed["filename"],
                "format": audio_format,
                "model": used_model,
                "language": detected_language,
                "duration_seconds": duration_seconds,
                "total_chunks": total_chunks,
                "chunks": chunk_summary,
                "segments": merged_segments,
                "text": original_transcript,
            },
        }


def _mark_meeting_failed(meeting_id, error_message, last_progress):
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE meetings SET status = ?, file_hash = NULL WHERE id = ?",
            ("failed", meeting_id),
        )
        connection.commit()
    finally:
        connection.close()

    upsert_processing_job(
        meeting_id=meeting_id,
        stage="failed",
        status="failed",
        total_chunks=last_progress.get("total_chunks", 0),
        completed_chunks=last_progress.get("completed_chunks", 0),
        failed_chunks=last_progress.get("failed_chunks", 0),
        progress_percentage=last_progress.get("progress_percentage", 0.0),
        audio_format=last_progress.get("audio_format"),
        duration_seconds=last_progress.get("duration_seconds"),
        error_message=error_message,
    )


def prepare_meeting_job(
    audio_file_path,
    title,
    target_language=None,
    user_id=None,
    meeting_date=None,
    file_hash=None,
    uploaded_file_name=None,
):
    """Validate inputs, prevent duplicate file processing, and initialize a processing job."""

    if user_id is not None and get_user_by_id(user_id) is None:
        raise NotFoundError("User not found.")

    cleaned_lang = resolve_target_language(
        target_language=target_language,
        user_id=user_id,
    )

    computed_hash = file_hash or compute_file_sha256(audio_file_path)
    existing = get_meeting_by_file_hash(computed_hash, user_id=user_id)
    if existing is not None:
        raise DuplicateRecordError(
            f"Audio file has already been processed in meeting {existing['id']}."
        )

    meeting = create_meeting(
        title=title,
        user_id=user_id,
        meeting_date=meeting_date,
        status="processing",
        file_hash=computed_hash,
        uploaded_file_name=uploaded_file_name,
    )
    job = upsert_processing_job(
        meeting_id=meeting["id"],
        stage="queued",
        status="pending",
        progress_percentage=0.0,
    )
    return meeting, job, cleaned_lang


def execute_meeting_job(
    meeting_id,
    audio_file_path,
    target_language=None,
    *,
    max_chunk_bytes=DEFAULT_MAX_CHUNK_BYTES,
    overlap_seconds=DEFAULT_OVERLAP_SECONDS,
    max_attempts=3,
    retry_delay_seconds=0.5,
    transcriber=None,
    error_sanitizer=None,
):
    """Run the Phase 7 pipeline for an initialized meeting_id and persist results to SQLite."""

    cleaned_lang = resolve_target_language(target_language=target_language)
    last_progress = {
        "total_chunks": 0,
        "completed_chunks": 0,
        "failed_chunks": 0,
        "progress_percentage": 0.0,
        "audio_format": None,
        "duration_seconds": None,
    }

    def on_progress(stage, status, **kwargs):
        last_progress.update({k: v for k, v in kwargs.items() if v is not None})
        upsert_processing_job(
            meeting_id=meeting_id,
            stage=stage,
            status=status,
            total_chunks=last_progress["total_chunks"],
            completed_chunks=last_progress["completed_chunks"],
            failed_chunks=last_progress["failed_chunks"],
            progress_percentage=last_progress["progress_percentage"],
            audio_format=last_progress["audio_format"],
            duration_seconds=last_progress["duration_seconds"],
        )

    with _ACTIVE_MEETING_JOBS_LOCK:
        _ACTIVE_MEETING_JOBS.add(meeting_id)

    try:
        result = process_meeting(
            audio_file_path,
            target_language=cleaned_lang,
            max_chunk_bytes=max_chunk_bytes,
            overlap_seconds=overlap_seconds,
            max_attempts=max_attempts,
            retry_delay_seconds=retry_delay_seconds,
            progress_callback=on_progress,
            transcriber=transcriber,
        )

        on_progress("saving", "processing", progress_percentage=96.0)
        save_complete_meeting(meeting_id, result, cleaned_lang)
        save_pipeline_translation_snapshot(meeting_id, result, cleaned_lang)
        extract_and_save_meeting_suggestion(
            meeting_id,
            result["original_actions"].get("next_meeting"),
        )
        update_meeting(meeting_id, status="completed")

        upsert_processing_job(
            meeting_id=meeting_id,
            stage="completed",
            status="completed",
            total_chunks=last_progress["total_chunks"],
            completed_chunks=last_progress["total_chunks"],
            failed_chunks=0,
            progress_percentage=100.0,
            audio_format=last_progress["audio_format"],
            duration_seconds=last_progress["duration_seconds"],
            error_message=None,
        )

        details = get_meeting_details(meeting_id)
        details["processing_details"] = result["transcription_details"]
        return details

    except Exception as error:
        safe_msg = (
            error_sanitizer(error) if error_sanitizer is not None else str(error)
        )
        _mark_meeting_failed(meeting_id, safe_msg, last_progress)
        raise

    finally:
        with _ACTIVE_MEETING_JOBS_LOCK:
            _ACTIVE_MEETING_JOBS.discard(meeting_id)


def run_meeting_pipeline(
    audio_file_path,
    title,
    target_language=None,
    user_id=None,
    meeting_date=None,
    file_hash=None,
    uploaded_file_name=None,
    *,
    max_chunk_bytes=DEFAULT_MAX_CHUNK_BYTES,
    overlap_seconds=DEFAULT_OVERLAP_SECONDS,
    max_attempts=3,
    retry_delay_seconds=0.5,
    transcriber=None,
    error_sanitizer=None,
):
    """Prepare a meeting job, execute the complete Phase 7 pipeline, and store results in SQLite."""

    meeting, _, resolved_lang = prepare_meeting_job(
        audio_file_path=audio_file_path,
        title=title,
        target_language=target_language,
        user_id=user_id,
        meeting_date=meeting_date,
        file_hash=file_hash,
        uploaded_file_name=uploaded_file_name,
    )
    return execute_meeting_job(
        meeting_id=meeting["id"],
        audio_file_path=audio_file_path,
        target_language=resolved_lang,
        max_chunk_bytes=max_chunk_bytes,
        overlap_seconds=overlap_seconds,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        transcriber=transcriber,
        error_sanitizer=error_sanitizer,
    )


def recover_stale_meeting_jobs(stale_after_seconds=300):
    """Mark interrupted meeting processing jobs as failed without touching active in-flight jobs."""

    cutoff_dt = datetime.now(dt_timezone.utc) - timedelta(seconds=max(0, int(stale_after_seconds)))
    cutoff_str = cutoff_dt.strftime("%Y-%m-%d %H:%M:%S")

    with _ACTIVE_MEETING_JOBS_LOCK:
        active_ids = set(_ACTIVE_MEETING_JOBS)

    connection = get_connection()
    recovered = []
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT meeting_id
            FROM processing_jobs
            WHERE status IN ('pending', 'processing')
              AND updated_at <= ?
            """,
            (cutoff_str,),
        )
        candidates = [
            row["meeting_id"]
            for row in cursor.fetchall()
            if row["meeting_id"] not in active_ids
        ]

        for mid in candidates:
            cursor.execute(
                """
                UPDATE processing_jobs
                SET status = 'failed',
                    stage = 'failed',
                    error_message = COALESCE(
                        error_message,
                        'Processing job interrupted by unexpected server shutdown.'
                    ),
                    updated_at = CURRENT_TIMESTAMP
                WHERE meeting_id = ? AND status IN ('pending', 'processing')
                """,
                (mid,),
            )
            cursor.execute(
                """
                UPDATE meetings
                SET status = 'failed',
                    file_hash = NULL
                WHERE id = ? AND status = 'processing'
                """,
                (mid,),
            )
            recovered.append(mid)

        connection.commit()
        return {"recovered_meeting_ids": recovered, "count": len(recovered)}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
