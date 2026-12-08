from concurrent.futures import ThreadPoolExecutor, as_completed
import contextvars
import hashlib
import json
import re
import sqlite3
import threading
import time

from app.database import DatabaseError, NotFoundError, ValidationError, get_connection
from app.language_config import SUPPORTED_LANGUAGES, get_language_name
from app.meeting_repository import get_meeting_details
from app.translation import (
    TranslationError,
    count_batch_translation_chunks,
    count_translation_chunks,
    get_translation_max_concurrency,
    reset_translation_progress_hook,
    set_translation_progress_hook,
    translate_text,
    translate_text_batch,
)
from app.user_repository import get_user_preferred_language

_REAL_TRANSLATE_TEXT = translate_text

_SECTION_HEADER_RE = re.compile(
    r"^\s*(?:#+\s*)?(?:\*\*)?\d*\.?\s*([A-Z][A-Z\s\-/&]+?)(?:\*\*)?\s*:?\s*$"
)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:[-*•]+|\d+[.)])\s*")


def resolve_target_language(target_language=None, user_id=None):
    """Resolve and validate a single target language code (user preference or 'en' default)."""

    if target_language is not None:
        if not isinstance(target_language, str) or not target_language.strip():
            raise ValidationError("target_language cannot be empty.")
        cleaned = target_language.strip().lower()
        if cleaned not in SUPPORTED_LANGUAGES:
            raise ValidationError(f"Unsupported target language: {cleaned}")
        return cleaned

    if user_id is not None:
        return get_user_preferred_language(user_id)

    return "en"


def extract_key_discussion_points(summary_text):
    """Extract key discussion points from an AI-generated meeting summary."""

    if not isinstance(summary_text, str) or not summary_text.strip():
        return []

    lines = summary_text.splitlines()
    in_key_points = False
    points = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        header_match = _SECTION_HEADER_RE.match(stripped)
        if header_match:
            header_name = header_match.group(1).strip().upper()
            if "KEY DISCUSSION POINT" in header_name or "DISCUSSION POINT" in header_name:
                in_key_points = True
                continue
            if in_key_points:
                break

        if in_key_points:
            cleaned_point = _BULLET_PREFIX_RE.sub("", stripped).strip()
            if cleaned_point and cleaned_point.lower().rstrip(".") not in {
                "none",
                "none identified",
                "no key discussion points",
                "no discussion points",
                "n/a",
            }:
                points.append(cleaned_point)

    return points


def _build_original_payload(details):
    transcript_row = details.get("transcript") or {}
    summary_row = details.get("summary") or {}

    original_transcript = transcript_row.get("original_transcript") or ""
    original_summary = summary_row.get("original_summary") or ""
    key_points = extract_key_discussion_points(original_summary)

    action_items = [
        {
            "id": item["id"],
            "meeting_id": item["meeting_id"],
            "task": item["task"],
            "assigned_to": item.get("assigned_to"),
            "deadline": item.get("deadline"),
            "status": item["status"],
        }
        for item in details.get("action_items", [])
    ]
    decisions = [
        {
            "id": item["id"],
            "meeting_id": item["meeting_id"],
            "decision": item["decision"],
        }
        for item in details.get("decisions", [])
    ]
    follow_ups = [
        {
            "id": item["id"],
            "meeting_id": item["meeting_id"],
            "description": item["description"],
            "follow_up_date": item.get("follow_up_date"),
        }
        for item in details.get("follow_ups", [])
    ]

    return {
        "transcript": original_transcript,
        "summary": original_summary,
        "key_points": key_points,
        "action_items": action_items,
        "decisions": decisions,
        "follow_ups": follow_ups,
    }


def compute_meeting_source_hash(original_payload):
    """Compute a deterministic hash over original meeting content for cache invalidation."""

    canonical = json.dumps(original_payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_saved_meeting_translation(meeting_id, language_code):
    """Fetch a stored meeting translation row for (meeting_id, language_code), or None."""

    cleaned_lang = resolve_target_language(language_code)
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT * FROM meeting_translations
            WHERE meeting_id = ? AND language_code = ?
            """,
            (meeting_id, cleaned_lang),
        )
        row = cursor.fetchone()
        return dict(row) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(
            f"Failed to retrieve saved meeting translation: {error}"
        ) from error
    finally:
        connection.close()


def save_meeting_translation_record(
    meeting_id,
    language_code,
    translated_transcript,
    translated_summary,
    translated_key_points,
    translated_action_items,
    translated_decisions,
    translated_follow_ups,
    source_hash,
):
    """Persist translated meeting content separately without altering original tables."""

    cleaned_lang = resolve_target_language(language_code)
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO meeting_translations (
                meeting_id,
                language_code,
                translated_transcript,
                translated_summary,
                translated_key_points_json,
                translated_action_items_json,
                translated_decisions_json,
                translated_follow_ups_json,
                source_hash,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(meeting_id, language_code) DO UPDATE SET
                translated_transcript = excluded.translated_transcript,
                translated_summary = excluded.translated_summary,
                translated_key_points_json = excluded.translated_key_points_json,
                translated_action_items_json = excluded.translated_action_items_json,
                translated_decisions_json = excluded.translated_decisions_json,
                translated_follow_ups_json = excluded.translated_follow_ups_json,
                source_hash = excluded.source_hash,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                meeting_id,
                cleaned_lang,
                translated_transcript,
                translated_summary,
                json.dumps(translated_key_points, ensure_ascii=False),
                json.dumps(translated_action_items, ensure_ascii=False),
                json.dumps(translated_decisions, ensure_ascii=False),
                json.dumps(translated_follow_ups, ensure_ascii=False),
                source_hash,
            ),
        )
        connection.commit()
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(
            f"Failed to save meeting translation: {error}"
        ) from error
    finally:
        connection.close()


def _format_translation_response(meeting_id, language_code, original_payload, row, cached):
    return {
        "meeting_id": meeting_id,
        "language_code": language_code,
        "language_name": get_language_name(language_code),
        "cached": cached,
        "original": original_payload,
        "translated": {
            "transcript": row["translated_transcript"] or "",
            "summary": row["translated_summary"] or "",
            "key_points": json.loads(row["translated_key_points_json"] or "[]"),
            "action_items": json.loads(row["translated_action_items_json"] or "[]"),
            "decisions": json.loads(row["translated_decisions_json"] or "[]"),
            "follow_ups": json.loads(row["translated_follow_ups_json"] or "[]"),
        },
    }


def save_pipeline_translation_snapshot(meeting_id, result, language_code):
    """Save complete translated meeting data generated during initial audio processing."""

    cleaned_lang = resolve_target_language(language_code)
    details = get_meeting_details(meeting_id)
    if details is None:
        raise NotFoundError("Meeting not found.")

    original_payload = _build_original_payload(details)
    source_hash = compute_meeting_source_hash(original_payload)

    translated_summary = result.get("translated_summary") or ""
    translated_transcript = result.get("translated_transcript") or ""
    translated_key_points = extract_key_discussion_points(translated_summary)
    if not translated_key_points and original_payload["key_points"]:
        translated_key_points = [
            translate_text(pt, cleaned_lang)["translated_text"]
            if cleaned_lang != "en"
            else pt
            for pt in original_payload["key_points"]
        ]

    translated_actions_data = result.get("translated_actions") or {}
    raw_translated_items = translated_actions_data.get("action_items") or []
    raw_translated_decisions = translated_actions_data.get("decisions") or []
    raw_translated_follow_ups = translated_actions_data.get("follow_up_items") or []

    translated_action_items = []
    for idx, orig_item in enumerate(original_payload["action_items"]):
        tr_task = (
            raw_translated_items[idx].get("task")
            if idx < len(raw_translated_items)
            else orig_item["task"]
        )
        translated_action_items.append(
            {
                "id": orig_item["id"],
                "meeting_id": orig_item["meeting_id"],
                "task": tr_task or orig_item["task"],
                "assigned_to": orig_item["assigned_to"],
                "deadline": orig_item["deadline"],
                "status": orig_item["status"],
            }
        )

    translated_decisions = []
    for idx, orig_dec in enumerate(original_payload["decisions"]):
        tr_dec = (
            raw_translated_decisions[idx].get("decision")
            if idx < len(raw_translated_decisions)
            else orig_dec["decision"]
        )
        translated_decisions.append(
            {
                "id": orig_dec["id"],
                "meeting_id": orig_dec["meeting_id"],
                "decision": tr_dec or orig_dec["decision"],
            }
        )

    translated_follow_ups = []
    for idx, orig_fu in enumerate(original_payload["follow_ups"]):
        tr_desc = (
            raw_translated_follow_ups[idx].get("description")
            if idx < len(raw_translated_follow_ups)
            else orig_fu["description"]
        )
        translated_follow_ups.append(
            {
                "id": orig_fu["id"],
                "meeting_id": orig_fu["meeting_id"],
                "description": tr_desc or orig_fu["description"],
                "follow_up_date": orig_fu["follow_up_date"],
            }
        )

    save_meeting_translation_record(
        meeting_id=meeting_id,
        language_code=cleaned_lang,
        translated_transcript=translated_transcript,
        translated_summary=translated_summary,
        translated_key_points=translated_key_points,
        translated_action_items=translated_action_items,
        translated_decisions=translated_decisions,
        translated_follow_ups=translated_follow_ups,
        source_hash=source_hash,
    )


_PROGRESS_LOCK = threading.Lock()
_TRANSLATION_PROGRESS = {}


def _set_translation_progress(meeting_id, language_code, **updates):
    key = (int(meeting_id), str(language_code).lower())
    with _PROGRESS_LOCK:
        existing = dict(
            _TRANSLATION_PROGRESS.get(
                key,
                {
                    "meeting_id": int(meeting_id),
                    "language_code": str(language_code).lower(),
                    "language_name": get_language_name(language_code),
                    "status": "idle",
                    "current_chunk": 0,
                    "completed_chunks": 0,
                    "total_chunks": 0,
                    "percent": 0.0,
                    "elapsed_seconds": 0.0,
                    "estimated_remaining_seconds": None,
                    "error": None,
                    "cached": False,
                    "can_retry": False,
                    "result": None,
                    "_started_monotonic": None,
                },
            )
        )
        existing.update(updates)
        started_at = existing.get("_started_monotonic")
        status_val = existing.get("status")
        done = int(existing.get("completed_chunks") or 0)
        total_n = int(existing.get("total_chunks") or 0)
        if started_at is not None and status_val in {"started", "in_progress", "completed"}:
            elapsed = max(0.0, round(time.monotonic() - started_at, 1))
            existing["elapsed_seconds"] = elapsed
            if status_val == "completed":
                existing["estimated_remaining_seconds"] = 0.0
            elif done > 0 and total_n > done and elapsed >= 0.05:
                avg_per_chunk = elapsed / done
                existing["estimated_remaining_seconds"] = round(
                    max(0.5, avg_per_chunk * (total_n - done)),
                    1,
                )
            elif "estimated_remaining_seconds" not in updates:
                existing["estimated_remaining_seconds"] = None
        _TRANSLATION_PROGRESS[key] = existing
        snap = dict(existing)
        snap.pop("_started_monotonic", None)
        return snap


def get_translation_progress(meeting_id, target_language=None, user_id=None):
    """Return latest translation progress snapshot for (meeting_id, target_language)."""
    cleaned_lang = resolve_target_language(target_language=target_language, user_id=user_id)
    key = (int(meeting_id), cleaned_lang)
    with _PROGRESS_LOCK:
        entry = _TRANSLATION_PROGRESS.get(key)
        if entry is not None:
            snap = dict(entry)
            if snap.get("_started_monotonic") is not None and snap.get("status") in {
                "started",
                "in_progress",
            }:
                snap["elapsed_seconds"] = max(
                    0.0, round(time.monotonic() - snap["_started_monotonic"], 1)
                )
            snap.pop("_started_monotonic", None)
            return snap
    return {
        "meeting_id": int(meeting_id),
        "language_code": cleaned_lang,
        "language_name": get_language_name(cleaned_lang),
        "status": "idle",
        "current_chunk": 0,
        "completed_chunks": 0,
        "total_chunks": 0,
        "percent": 0.0,
        "elapsed_seconds": 0.0,
        "estimated_remaining_seconds": None,
        "error": None,
        "cached": False,
        "can_retry": False,
        "result": None,
    }


def _collect_structured_item_texts(original_payload):
    texts = []
    texts.extend(original_payload["key_points"])
    texts.extend(item["task"] for item in original_payload["action_items"])
    texts.extend(item["decision"] for item in original_payload["decisions"])
    texts.extend(item["description"] for item in original_payload["follow_ups"])
    return texts


def _estimate_meeting_translation_chunks(details, cleaned_lang, original_payload, force_refresh):
    transcript_row = details.get("transcript") or {}
    summary_row = details.get("summary") or {}
    already_english = (
        not force_refresh
        and cleaned_lang == "en"
        and transcript_row.get("language_code") == "en"
    )

    total = 0
    if (
        (force_refresh or transcript_row.get("language_code") != cleaned_lang or not transcript_row.get("translated_transcript"))
        and not already_english
        and original_payload["transcript"].strip()
    ):
        total += count_translation_chunks(
            original_payload["transcript"],
            target_language=cleaned_lang,
        )

    if (
        (force_refresh or summary_row.get("language_code") != cleaned_lang or not summary_row.get("translated_summary"))
        and not already_english
        and original_payload["summary"].strip()
    ):
        total += count_translation_chunks(
            original_payload["summary"],
            target_language=cleaned_lang,
        )

    if not already_english:
        item_texts = _collect_structured_item_texts(original_payload)
        if translate_text is _REAL_TRANSLATE_TEXT:
            total += count_batch_translation_chunks(item_texts, target_language=cleaned_lang)
        else:
            for item_text in item_texts:
                total += count_translation_chunks(item_text, target_language=cleaned_lang)

    return max(1, total)


def get_or_create_meeting_translation(
    meeting_id,
    target_language=None,
    user_id=None,
    force_refresh=False,
    use_cache=True,
    retry_failed=False,
):
    """Translate a meeting into one selected language (or reuse cached translation)."""

    details = get_meeting_details(meeting_id)
    if details is None:
        raise NotFoundError("Meeting not found.")

    cleaned_lang = resolve_target_language(
        target_language=target_language,
        user_id=user_id if user_id is not None else details["meeting"].get("user_id"),
    )

    original_payload = _build_original_payload(details)
    source_hash = compute_meeting_source_hash(original_payload)

    if not force_refresh and not retry_failed:
        saved = get_saved_meeting_translation(meeting_id, cleaned_lang)
        if saved is not None and saved["source_hash"] == source_hash:
            formatted = _format_translation_response(
                meeting_id,
                cleaned_lang,
                original_payload,
                saved,
                cached=True,
            )
            est_chunks = _estimate_meeting_translation_chunks(
                details, cleaned_lang, original_payload, False
            )
            _set_translation_progress(
                meeting_id,
                cleaned_lang,
                status="completed",
                current_chunk=est_chunks,
                completed_chunks=est_chunks,
                total_chunks=est_chunks,
                percent=100.0,
                elapsed_seconds=0.0,
                estimated_remaining_seconds=0.0,
                error=None,
                cached=True,
                can_retry=False,
                result=formatted,
                _started_monotonic=None,
            )
            return formatted

    total_chunks = _estimate_meeting_translation_chunks(
        details, cleaned_lang, original_payload, force_refresh
    )
    started_monotonic = time.monotonic()
    progress_state = {"completed": 0, "total": total_chunks}
    progress_event_lock = threading.Lock()
    _set_translation_progress(
        meeting_id,
        cleaned_lang,
        status="started",
        current_chunk=1,
        completed_chunks=0,
        total_chunks=total_chunks,
        percent=0.0,
        elapsed_seconds=0.0,
        estimated_remaining_seconds=None,
        error=None,
        cached=False,
        can_retry=False,
        result=None,
        _started_monotonic=started_monotonic,
    )

    def _on_chunk_event(evt):
        event_name = evt.get("event")
        with progress_event_lock:
            if event_name == "chunk_started":
                done = progress_state["completed"]
                total_n = progress_state["total"]
                current_num = min(total_n, done + 1)
                pct = round((done / total_n) * 100.0, 1)
                _set_translation_progress(
                    meeting_id,
                    cleaned_lang,
                    status="in_progress",
                    current_chunk=current_num,
                    completed_chunks=done,
                    total_chunks=total_n,
                    percent=pct,
                )
            elif event_name in ("chunk_completed", "chunk_cached"):
                progress_state["completed"] = min(
                    progress_state["total"], progress_state["completed"] + 1
                )
                done = progress_state["completed"]
                total_n = progress_state["total"]
                pct = round((done / total_n) * 100.0, 1)
                _set_translation_progress(
                    meeting_id,
                    cleaned_lang,
                    status="in_progress",
                    current_chunk=min(total_n, done),
                    completed_chunks=done,
                    total_chunks=total_n,
                    percent=pct,
                )

    transcript_row = details.get("transcript") or {}
    summary_row = details.get("summary") or {}
    effective_use_cache = use_cache and (not force_refresh or retry_failed)

    def _translate_str(value):
        if not isinstance(value, str) or not value.strip():
            return value or ""
        return translate_text(
            value,
            cleaned_lang,
            use_cache=effective_use_cache,
        )["translated_text"]

    already_english = (
        not force_refresh
        and cleaned_lang == "en"
        and transcript_row.get("language_code") == "en"
    )

    use_batched_insights = translate_text is _REAL_TRANSLATE_TEXT
    hook_token = set_translation_progress_hook(_on_chunk_event)
    try:
        need_transcript = not (
            not force_refresh
            and transcript_row.get("language_code") == cleaned_lang
            and transcript_row.get("translated_transcript")
        ) and not already_english
        need_summary = not (
            not force_refresh
            and summary_row.get("language_code") == cleaned_lang
            and summary_row.get("translated_summary")
        ) and not already_english

        if already_english:
            translated_transcript = original_payload["transcript"]
            translated_summary = original_payload["summary"]
            translated_key_points = list(original_payload["key_points"])
            translated_action_items = [dict(item) for item in original_payload["action_items"]]
            translated_decisions = [dict(item) for item in original_payload["decisions"]]
            translated_follow_ups = [dict(item) for item in original_payload["follow_ups"]]
        elif use_batched_insights:
            item_texts = _collect_structured_item_texts(original_payload)
            tasks = {}
            if need_transcript:
                tasks["transcript"] = lambda: _translate_str(original_payload["transcript"])
            else:
                translated_transcript = transcript_row["translated_transcript"]

            if need_summary:
                tasks["summary"] = lambda: _translate_str(original_payload["summary"])
            else:
                translated_summary = summary_row["translated_summary"]

            if item_texts:
                tasks["items"] = lambda: translate_text_batch(
                    item_texts,
                    cleaned_lang,
                    use_cache=effective_use_cache,
                )

            task_results = {}
            max_task_workers = min(get_translation_max_concurrency(), max(1, len(tasks)))
            if len(tasks) <= 1 or max_task_workers <= 1:
                for key_name, fn in tasks.items():
                    task_results[key_name] = fn()
            else:
                with ThreadPoolExecutor(max_workers=max_task_workers) as executor:
                    futures = {
                        executor.submit(contextvars.copy_context().run, fn): key_name
                        for key_name, fn in tasks.items()
                    }
                    first_err = None
                    for future in as_completed(futures):
                        key_name = futures[future]
                        try:
                            task_results[key_name] = future.result()
                        except Exception as err:
                            if first_err is None:
                                first_err = err
                    if first_err is not None:
                        raise first_err

            if need_transcript:
                translated_transcript = task_results["transcript"]
            if need_summary:
                translated_summary = task_results["summary"]

            translated_items = task_results.get("items", [])
            offset = 0
            kp_len = len(original_payload["key_points"])
            translated_key_points = translated_items[offset : offset + kp_len]
            offset += kp_len

            act_len = len(original_payload["action_items"])
            act_texts = translated_items[offset : offset + act_len]
            offset += act_len
            translated_action_items = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "task": act_texts[idx],
                    "assigned_to": item["assigned_to"],
                    "deadline": item["deadline"],
                    "status": item["status"],
                }
                for idx, item in enumerate(original_payload["action_items"])
            ]

            dec_len = len(original_payload["decisions"])
            dec_texts = translated_items[offset : offset + dec_len]
            offset += dec_len
            translated_decisions = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "decision": dec_texts[idx],
                }
                for idx, item in enumerate(original_payload["decisions"])
            ]

            fu_texts = translated_items[offset:]
            translated_follow_ups = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "description": fu_texts[idx],
                    "follow_up_date": item["follow_up_date"],
                }
                for idx, item in enumerate(original_payload["follow_ups"])
            ]
        else:
            translated_transcript = (
                _translate_str(original_payload["transcript"])
                if need_transcript
                else transcript_row["translated_transcript"]
            )
            translated_summary = (
                _translate_str(original_payload["summary"])
                if need_summary
                else summary_row["translated_summary"]
            )
            translated_key_points = [
                _translate_str(point) for point in original_payload["key_points"]
            ]
            translated_action_items = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "task": _translate_str(item["task"]),
                    "assigned_to": item["assigned_to"],
                    "deadline": item["deadline"],
                    "status": item["status"],
                }
                for item in original_payload["action_items"]
            ]
            translated_decisions = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "decision": _translate_str(item["decision"]),
                }
                for item in original_payload["decisions"]
            ]
            translated_follow_ups = [
                {
                    "id": item["id"],
                    "meeting_id": item["meeting_id"],
                    "description": _translate_str(item["description"]),
                    "follow_up_date": item["follow_up_date"],
                }
                for item in original_payload["follow_ups"]
            ]
    except Exception as error:
        done = progress_state["completed"]
        total_n = progress_state["total"]
        pct = round((done / total_n) * 100.0, 1) if total_n else 0.0
        _set_translation_progress(
            meeting_id,
            cleaned_lang,
            status="failed",
            current_chunk=min(total_n, done + 1) if total_n else 0,
            completed_chunks=done,
            total_chunks=total_n,
            percent=pct,
            estimated_remaining_seconds=None,
            error=str(error),
            can_retry=True,
            result=None,
        )
        raise
    finally:
        reset_translation_progress_hook(hook_token)

    save_meeting_translation_record(
        meeting_id=meeting_id,
        language_code=cleaned_lang,
        translated_transcript=translated_transcript,
        translated_summary=translated_summary,
        translated_key_points=translated_key_points,
        translated_action_items=translated_action_items,
        translated_decisions=translated_decisions,
        translated_follow_ups=translated_follow_ups,
        source_hash=source_hash,
    )

    stored = get_saved_meeting_translation(meeting_id, cleaned_lang)
    formatted = _format_translation_response(
        meeting_id,
        cleaned_lang,
        original_payload,
        stored,
        cached=False,
    )
    _set_translation_progress(
        meeting_id,
        cleaned_lang,
        status="completed",
        current_chunk=total_chunks,
        completed_chunks=total_chunks,
        total_chunks=total_chunks,
        percent=100.0,
        estimated_remaining_seconds=0.0,
        error=None,
        cached=False,
        can_retry=False,
        result=formatted,
    )
    return formatted


def start_background_meeting_translation(
    meeting_id,
    target_language=None,
    user_id=None,
    force_refresh=False,
    retry_failed=False,
):
    """Start async chunked translation and immediately return current progress snapshot."""
    details = get_meeting_details(meeting_id)
    if details is None:
        raise NotFoundError("Meeting not found.")

    resolved_user_id = user_id if user_id is not None else details["meeting"].get("user_id")
    cleaned_lang = resolve_target_language(
        target_language=target_language,
        user_id=resolved_user_id,
    )

    current = get_translation_progress(meeting_id, cleaned_lang, user_id=resolved_user_id)
    if current.get("status") in {"started", "in_progress"}:
        return current

    original_payload = _build_original_payload(details)
    source_hash = compute_meeting_source_hash(original_payload)
    if not force_refresh and not retry_failed:
        saved = get_saved_meeting_translation(meeting_id, cleaned_lang)
        if saved is not None and saved["source_hash"] == source_hash:
            get_or_create_meeting_translation(
                meeting_id=meeting_id,
                target_language=cleaned_lang,
                user_id=resolved_user_id,
                force_refresh=False,
            )
            return get_translation_progress(
                meeting_id, cleaned_lang, user_id=resolved_user_id
            )

    total_chunks = _estimate_meeting_translation_chunks(
        details, cleaned_lang, original_payload, force_refresh
    )
    initial_progress = _set_translation_progress(
        meeting_id,
        cleaned_lang,
        status="started",
        current_chunk=1,
        completed_chunks=0,
        total_chunks=total_chunks,
        percent=0.0,
        elapsed_seconds=0.0,
        estimated_remaining_seconds=None,
        error=None,
        cached=False,
        can_retry=False,
        result=None,
        _started_monotonic=time.monotonic(),
    )

    def _worker():
        try:
            get_or_create_meeting_translation(
                meeting_id=meeting_id,
                target_language=cleaned_lang,
                user_id=resolved_user_id,
                force_refresh=force_refresh,
                retry_failed=retry_failed,
            )
        except Exception:
            pass

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return initial_progress
