from concurrent.futures import ThreadPoolExecutor, as_completed
import contextvars
import hashlib
import json
import math
import os
import re
import sqlite3

from app.database import DatabaseError, ValidationError, get_connection
from app.groq_client import (
    call_groq_with_retry,
    get_groq_client,
    get_tpm_pacer,
    is_rate_limit_error,
    redact_secrets,
)
from app.language_config import SUPPORTED_LANGUAGES, get_language_name

# Keep model strictly unchanged per requirements
TRANSLATION_MODEL = "openai/gpt-oss-120b"

# Script-aware chunk budgets keep individual requests well within 8,000 TPM while
# dramatically reducing request counts compared to small fixed-character splitting.
DEFAULT_MAX_CHUNK_CHARS = 3200
DEFAULT_MAX_CHUNK_TOKENS = 950
DEFAULT_LATIN_MAX_CHUNK_CHARS = 4600
DEFAULT_LATIN_MAX_CHUNK_TOKENS = 1350
DEFAULT_TRANSLATION_MAX_CONCURRENCY = 2
_PROMPT_OVERHEAD_TOKENS = 95
_BATCH_PROMPT_OVERHEAD_TOKENS = 140
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।॥])\s+")
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_HIGH_EXPANSION_LANGS = {
    "ml",
    "ta",
    "te",
    "hi",
    "kn",
    "bn",
    "mr",
    "gu",
    "pa",
    "or",
    "as",
    "th",
    "zh",
    "ja",
    "ko",
    "ar",
    "he",
    "fa",
    "ur",
}

_PROGRESS_HOOK: contextvars.ContextVar = contextvars.ContextVar(
    "translation_progress_hook",
    default=None,
)


def get_translation_max_concurrency():
    raw = os.getenv(
        "TRANSLATION_MAX_CONCURRENCY",
        str(DEFAULT_TRANSLATION_MAX_CONCURRENCY),
    )
    try:
        val = int(raw)
        return max(1, min(val, 4))
    except ValueError:
        return DEFAULT_TRANSLATION_MAX_CONCURRENCY


def get_chunk_budget(target_language=None):
    """Return (max_chars, max_tokens, total_tpm_multiplier) tuned for target language script."""
    cleaned = str(target_language).strip().lower() if target_language else ""
    is_latin_like = bool(cleaned and cleaned not in _HIGH_EXPANSION_LANGS)

    default_chars = DEFAULT_LATIN_MAX_CHUNK_CHARS if is_latin_like else DEFAULT_MAX_CHUNK_CHARS
    default_tokens = DEFAULT_LATIN_MAX_CHUNK_TOKENS if is_latin_like else DEFAULT_MAX_CHUNK_TOKENS
    multiplier = 2.3 if is_latin_like else 3.2

    raw_chars = os.getenv("TRANSLATION_MAX_CHUNK_CHARS")
    if raw_chars is not None:
        try:
            default_chars = max(400, min(int(raw_chars), 6000))
        except ValueError:
            pass

    raw_tokens = os.getenv("TRANSLATION_MAX_CHUNK_TOKENS")
    if raw_tokens is not None:
        try:
            default_tokens = max(150, min(int(raw_tokens), 2000))
        except ValueError:
            pass

    return default_chars, default_tokens, multiplier


def _get_max_chunk_chars(target_language=None):
    return get_chunk_budget(target_language)[0]


def _get_max_chunk_tokens(target_language=None):
    return get_chunk_budget(target_language)[1]


MAX_CHUNK_CHARS = DEFAULT_MAX_CHUNK_CHARS


class TranslationError(Exception):
    """Raised when translation fails due to an upstream API or response error."""

    def __init__(
        self,
        message,
        *,
        completed_chunks=0,
        total_chunks=0,
        failed_chunk=None,
        rate_limited=False,
    ):
        super().__init__(message)
        self.completed_chunks = int(completed_chunks or 0)
        self.total_chunks = int(total_chunks or 0)
        self.failed_chunk = failed_chunk
        self.rate_limited = bool(rate_limited)


def set_translation_progress_hook(hook):
    """Bind a per-context chunk progress callback without altering public function signatures."""
    return _PROGRESS_HOOK.set(hook)


def reset_translation_progress_hook(token):
    _PROGRESS_HOOK.reset(token)


def _emit_progress(payload, hook=None):
    cb = hook if callable(hook) else _PROGRESS_HOOK.get()
    if callable(cb):
        try:
            cb(payload)
        except Exception:
            pass


def estimate_tokens(text):
    """Estimate LLM token count conservatively across Latin and non-Latin (Indic/CJK/RTL) scripts."""
    if not isinstance(text, str) or not text:
        return 0
    ascii_chars = sum(1 for ch in text if ord(ch) <= 127)
    non_ascii_chars = len(text) - ascii_chars
    words = len(text.split())
    char_estimate = (ascii_chars / 3.8) + (non_ascii_chars * 0.9)
    word_estimate = words * 1.35
    return max(1, int(math.ceil(max(char_estimate, word_estimate))))


def estimate_request_tpm_tokens(chunk_text, target_language=None, prompt_overhead=_PROMPT_OVERHEAD_TOKENS):
    _, _, multiplier = get_chunk_budget(target_language)
    return int(math.ceil(estimate_tokens(chunk_text) * multiplier)) + int(prompt_overhead)


def _validate_translation_inputs(text, target_language):
    if not isinstance(text, str) or not text.strip():
        raise ValidationError("Text cannot be empty.")

    if not isinstance(target_language, str) or not target_language.strip():
        raise ValidationError("Unsupported target language.")

    cleaned_lang = target_language.strip().lower()
    if cleaned_lang not in SUPPORTED_LANGUAGES:
        raise ValidationError(f"Unsupported target language: {cleaned_lang}")

    return text.strip(), cleaned_lang


def _validate_language_code(target_language):
    if not isinstance(target_language, str) or not target_language.strip():
        raise ValidationError("Unsupported target language.")
    cleaned_lang = target_language.strip().lower()
    if cleaned_lang not in SUPPORTED_LANGUAGES:
        raise ValidationError(f"Unsupported target language: {cleaned_lang}")
    return cleaned_lang


def _compute_text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_cached_translation(text, target_language):
    """Return cached translated text for (text, target_language), or None on miss."""

    cleaned_text, cleaned_lang = _validate_translation_inputs(text, target_language)
    content_hash = _compute_text_hash(cleaned_text)

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT translated_text
            FROM translation_cache
            WHERE content_hash = ? AND target_language = ?
            """,
            (content_hash, cleaned_lang),
        )
        row = cursor.fetchone()
        return row["translated_text"] if row is not None else None
    except sqlite3.Error:
        return None
    finally:
        connection.close()


def save_cached_translation(text, target_language, translated_text, model_name=TRANSLATION_MODEL):
    """Store a translated text entry in the persistent SQLite cache."""

    cleaned_text, cleaned_lang = _validate_translation_inputs(text, target_language)
    if not isinstance(translated_text, str) or not translated_text.strip():
        return

    content_hash = _compute_text_hash(cleaned_text)
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO translation_cache (
                content_hash,
                target_language,
                source_text,
                translated_text,
                model_name
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(content_hash, target_language) DO UPDATE SET
                translated_text = excluded.translated_text,
                model_name = excluded.model_name
            """,
            (
                content_hash,
                cleaned_lang,
                cleaned_text,
                translated_text.strip(),
                model_name,
            ),
        )
        connection.commit()
    except sqlite3.Error:
        connection.rollback()
    finally:
        connection.close()


def _fits_budget(candidate, max_chars, max_tokens):
    return len(candidate) <= max_chars and estimate_tokens(candidate) <= max_tokens


def _pack_units(units, separator, max_chars, max_tokens):
    chunks = []
    current = []
    for unit in units:
        part = unit.strip()
        if not part:
            continue
        joined = separator.join(current + [part]) if current else part
        if current and not _fits_budget(joined, max_chars, max_tokens):
            chunks.append(separator.join(current))
            current = [part]
        else:
            current.append(part)
    if current:
        chunks.append(separator.join(current))
    return chunks


def _split_oversized_paragraph(paragraph, max_chars, max_tokens):
    """Split a long paragraph by lines, then sentences, falling back to words only when necessary."""
    if _fits_budget(paragraph, max_chars, max_tokens):
        return [paragraph]

    lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
    units = []
    for line in lines:
        if _fits_budget(line, max_chars, max_tokens):
            units.append(line)
            continue

        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(line) if s.strip()]
        for sentence in sentences:
            if _fits_budget(sentence, max_chars, max_tokens):
                units.append(sentence)
            else:
                words = sentence.split()
                word_buf = []
                for word in words:
                    candidate = " ".join(word_buf + [word]) if word_buf else word
                    if word_buf and not _fits_budget(candidate, max_chars, max_tokens):
                        units.append(" ".join(word_buf))
                        word_buf = [word]
                    else:
                        word_buf.append(word)
                if word_buf:
                    units.append(" ".join(word_buf))

    return _pack_units(units, " ", max_chars, max_tokens) or [paragraph]


def _split_text_for_translation(text, max_chars=None, max_tokens=None, target_language=None):
    """Split text along paragraph boundaries while staying inside script-aware token limits."""

    limit_chars = _get_max_chunk_chars(target_language) if max_chars is None else max_chars
    limit_tokens = _get_max_chunk_tokens(target_language) if max_tokens is None else max_tokens

    if _fits_budget(text, limit_chars, limit_tokens):
        return [text]

    paragraphs = text.split("\n\n")
    chunks = []
    current = []

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if not _fits_budget(para, limit_chars, limit_tokens):
            if current:
                chunks.append("\n\n".join(current))
                current = []
            chunks.extend(_split_oversized_paragraph(para, limit_chars, limit_tokens))
            continue

        candidate = "\n\n".join(current + [para]) if current else para
        if current and not _fits_budget(candidate, limit_chars, limit_tokens):
            chunks.append("\n\n".join(current))
            current = [para]
        else:
            current.append(para)

    if current:
        chunks.append("\n\n".join(current))

    return chunks or [text]


def _translate_single_chunk(client, chunk_text, language_name, target_language=None):
    prompt = (
        f"Translate cleanly into {language_name}. Keep all names, dates, numbers, deadlines, tasks, Markdown, and line breaks. Return only the translation.\n\n"
        f"CONTENT:\n{chunk_text}"
    )

    pacer = get_tpm_pacer()
    est_request_tokens = estimate_request_tpm_tokens(chunk_text, target_language=target_language)
    res_id = pacer.wait_and_reserve(TRANSLATION_MODEL, est_request_tokens)
    committed = False
    try:
        response = call_groq_with_retry(
            lambda: client.chat.completions.create(
                model=TRANSLATION_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a precise multilingual meeting translator. Preserve formatting, names, and deadlines.",
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ],
                temperature=0.0,
            ),
            tpm_model=TRANSLATION_MODEL,
        )
        usage = getattr(response, "usage", None)
        actual_tokens = getattr(usage, "total_tokens", None)
        pacer.commit_reservation(
            res_id,
            TRANSLATION_MODEL,
            actual_tokens if isinstance(actual_tokens, int) and actual_tokens > 0 else est_request_tokens,
        )
        committed = True
    finally:
        if not committed:
            pacer.release_reservation(res_id, TRANSLATION_MODEL)

    translated_text = response.choices[0].message.content
    if not translated_text or not translated_text.strip():
        raise TranslationError("Translation returned an empty response.")

    return translated_text.strip()


def count_translation_chunks(text, target_language=None):
    """Count token-aware chunks needed for a piece of text."""
    if not isinstance(text, str) or not text.strip():
        return 0
    return len(_split_text_for_translation(text.strip(), target_language=target_language))


def _translate_chunk_worker(idx, part, total_chunks, cleaned_lang, language_name, client, progress_hook):
    _emit_progress(
        {
            "event": "chunk_started",
            "chunk_index": idx + 1,
            "chunk_total": total_chunks,
            "cached": False,
        },
        hook=progress_hook,
    )
    translated_chunk = _translate_single_chunk(
        client,
        part,
        language_name,
        target_language=cleaned_lang,
    )
    # Persist each completed chunk immediately so interrupted/retried runs skip finished chunks
    save_cached_translation(part, cleaned_lang, translated_chunk)
    _emit_progress(
        {
            "event": "chunk_completed",
            "chunk_index": idx + 1,
            "chunk_total": total_chunks,
            "cached": False,
        },
        hook=progress_hook,
    )
    return idx, translated_chunk


def translate_text(text, target_language, use_cache=True):
    """Translate text into one selected supported language with per-chunk caching and TPM-aware concurrency."""

    cleaned_text, cleaned_lang = _validate_translation_inputs(text, target_language)
    language_name = get_language_name(cleaned_lang)
    progress_hook = _PROGRESS_HOOK.get()

    if use_cache:
        cached = get_cached_translation(cleaned_text, cleaned_lang)
        if cached is not None:
            chunk_count = count_translation_chunks(cleaned_text, target_language=cleaned_lang)
            for idx in range(chunk_count):
                _emit_progress(
                    {
                        "event": "chunk_cached",
                        "chunk_index": idx + 1,
                        "chunk_total": chunk_count,
                        "cached": True,
                    },
                    hook=progress_hook,
                )
            return {
                "language_code": cleaned_lang,
                "target_language": language_name,
                "translated_text": cached,
                "cached": True,
            }

    chunks = _split_text_for_translation(cleaned_text, target_language=cleaned_lang)
    total_chunks = len(chunks)
    translated_parts = [None] * total_chunks
    all_from_cache = True
    pending_indices = []

    for idx, part in enumerate(chunks):
        cached_part = get_cached_translation(part, cleaned_lang) if use_cache else None
        if cached_part is not None:
            translated_parts[idx] = cached_part
            _emit_progress(
                {
                    "event": "chunk_cached",
                    "chunk_index": idx + 1,
                    "chunk_total": total_chunks,
                    "cached": True,
                },
                hook=progress_hook,
            )
        else:
            all_from_cache = False
            pending_indices.append(idx)

    if pending_indices:
        client = get_groq_client()
        max_workers = min(get_translation_max_concurrency(), len(pending_indices))

        def _wrap_chunk_error(failed_idx, err):
            completed = sum(1 for item in translated_parts if item is not None)
            if isinstance(err, ValidationError):
                return err
            if isinstance(err, TranslationError):
                return TranslationError(
                    f"{err} (Completed {completed}/{total_chunks} chunks; previously translated chunks are cached for retry.)",
                    completed_chunks=completed,
                    total_chunks=total_chunks,
                    failed_chunk=failed_idx + 1,
                    rate_limited=getattr(err, "rate_limited", False),
                )
            rate_limited = is_rate_limit_error(err)
            detail_msg = redact_secrets(str(err))
            prefix = (
                "Groq rate limit exceeded after retries"
                if rate_limited
                else f"Translation failed for {language_name} ({cleaned_lang})"
            )
            return TranslationError(
                f"{prefix} at chunk {failed_idx + 1}/{total_chunks} "
                f"({completed} completed chunk(s) cached — click retry to resume): "
                f"{type(err).__name__}: {detail_msg}",
                completed_chunks=completed,
                total_chunks=total_chunks,
                failed_chunk=failed_idx + 1,
                rate_limited=rate_limited,
            )

        if max_workers <= 1:
            for idx in pending_indices:
                try:
                    _, translated_chunk = _translate_chunk_worker(
                        idx,
                        chunks[idx],
                        total_chunks,
                        cleaned_lang,
                        language_name,
                        client,
                        progress_hook,
                    )
                    translated_parts[idx] = translated_chunk
                except Exception as err:
                    raise _wrap_chunk_error(idx, err) from err
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_to_idx = {
                    executor.submit(
                        _translate_chunk_worker,
                        idx,
                        chunks[idx],
                        total_chunks,
                        cleaned_lang,
                        language_name,
                        client,
                        progress_hook,
                    ): idx
                    for idx in pending_indices
                }
                first_failure = None
                for future in as_completed(future_to_idx):
                    idx = future_to_idx[future]
                    try:
                        _, translated_chunk = future.result()
                        translated_parts[idx] = translated_chunk
                    except Exception as err:
                        if first_failure is None:
                            first_failure = (idx, err)
                if first_failure is not None:
                    failed_idx, err = first_failure
                    raise _wrap_chunk_error(failed_idx, err) from err

    combined = "\n\n".join(translated_parts).strip()
    save_cached_translation(cleaned_text, cleaned_lang, combined)

    return {
        "language_code": cleaned_lang,
        "target_language": language_name,
        "translated_text": combined,
        "cached": all_from_cache and use_cache,
    }


def _pack_batch_groups(unique_texts, target_language=None, max_items_per_batch=25):
    """Pack short structured strings into token-safe batch groups for a single API request."""
    if not unique_texts:
        return []
    limit_chars, limit_tokens, _ = get_chunk_budget(target_language)
    batch_char_limit = max(600, int(limit_chars * 0.8))
    batch_token_limit = max(200, int(limit_tokens * 0.75))

    groups = []
    current = []
    current_chars = 0
    current_tokens = 0

    for text in unique_texts:
        item_tokens = estimate_tokens(text) + 12
        item_chars = len(text) + 16
        if current and (
            len(current) >= max_items_per_batch
            or current_chars + item_chars > batch_char_limit
            or current_tokens + item_tokens > batch_token_limit
        ):
            groups.append(current)
            current = [text]
            current_chars = item_chars
            current_tokens = item_tokens
        else:
            current.append(text)
            current_chars += item_chars
            current_tokens += item_tokens

    if current:
        groups.append(current)
    return groups


def count_batch_translation_chunks(items, target_language=None):
    """Estimate how many Groq batch requests non-empty unique items will require."""
    unique = []
    seen = set()
    for item in items or []:
        if isinstance(item, str):
            s = item.strip()
            if s and s not in seen:
                seen.add(s)
                unique.append(s)
    return len(_pack_batch_groups(unique, target_language=target_language))


def _parse_batch_json_response(raw_text):
    cleaned = _CODE_FENCE_RE.sub("", (raw_text or "").strip()).strip()
    data = json.loads(cleaned)
    if isinstance(data, dict):
        if "items" in data and isinstance(data["items"], list):
            data = data["items"]
        else:
            # Handle {"0": "...", "1": "..."} dict shape defensively
            result = {}
            for k, v in data.items():
                if str(k).isdigit() and isinstance(v, str) and v.strip():
                    result[int(k)] = v.strip()
            return result
    if not isinstance(data, list):
        raise ValueError("Batch translation response is not a JSON list.")
    mapped = {}
    for entry in data:
        if isinstance(entry, dict) and "i" in entry and "t" in entry:
            val = entry.get("t")
            if isinstance(val, str) and val.strip():
                mapped[int(entry["i"])] = val.strip()
    return mapped


def _translate_batch_group(client, group_texts, language_name, target_language):
    payload_json = json.dumps(
        [{"i": idx, "t": text} for idx, text in enumerate(group_texts)],
        ensure_ascii=False,
    )
    prompt = (
        f"Translate every item in the JSON array into {language_name}. "
        f"Preserve all names, dates, deadlines, numbers, and responsibilities. "
        f'Return strictly a JSON array of objects with exact indices: [{{"i": 0, "t": "..."}}].\n\n'
        f"ITEMS:\n{payload_json}"
    )

    pacer = get_tpm_pacer()
    est_request_tokens = estimate_request_tpm_tokens(
        payload_json,
        target_language=target_language,
        prompt_overhead=_BATCH_PROMPT_OVERHEAD_TOKENS,
    )
    res_id = pacer.wait_and_reserve(TRANSLATION_MODEL, est_request_tokens)
    committed = False
    try:
        response = call_groq_with_retry(
            lambda: client.chat.completions.create(
                model=TRANSLATION_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a precise multilingual translator. Return valid JSON only.",
                    },
                    {
                        "role": "user",
                        "content": prompt,
                    },
                ],
                temperature=0.0,
            ),
            tpm_model=TRANSLATION_MODEL,
        )
        usage = getattr(response, "usage", None)
        actual_tokens = getattr(usage, "total_tokens", None)
        pacer.commit_reservation(
            res_id,
            TRANSLATION_MODEL,
            actual_tokens if isinstance(actual_tokens, int) and actual_tokens > 0 else est_request_tokens,
        )
        committed = True
    finally:
        if not committed:
            pacer.release_reservation(res_id, TRANSLATION_MODEL)

    content = response.choices[0].message.content
    try:
        mapped = _parse_batch_json_response(content)
    except (ValueError, TypeError, json.JSONDecodeError):
        mapped = {}

    results = {}
    for idx, src in enumerate(group_texts):
        translated = mapped.get(idx)
        if translated:
            results[src] = translated
            save_cached_translation(src, target_language, translated)
        else:
            # Fallback individually only for any missing/malformed item index
            fallback = _translate_single_chunk(
                client,
                src,
                language_name,
                target_language=target_language,
            )
            results[src] = fallback
            save_cached_translation(src, target_language, fallback)

    return results


def translate_text_batch(items, target_language, use_cache=True):
    """Translate structured short texts in minimal token-budgeted batches while caching every item."""
    cleaned_lang = _validate_language_code(target_language)
    language_name = get_language_name(cleaned_lang)
    progress_hook = _PROGRESS_HOOK.get()

    if not items:
        return []

    unique_texts = []
    seen = set()
    for item in items:
        if isinstance(item, str) and item.strip():
            s = item.strip()
            if s not in seen:
                seen.add(s)
                unique_texts.append(s)

    if not unique_texts:
        return [item or "" if isinstance(item, str) else "" for item in items]

    translated_map = {}
    uncached = []
    for src in unique_texts:
        cached = get_cached_translation(src, cleaned_lang) if use_cache else None
        if cached is not None:
            translated_map[src] = cached
        else:
            uncached.append(src)

    if not uncached:
        cached_groups = _pack_batch_groups(unique_texts, target_language=cleaned_lang)
        for idx in range(len(cached_groups)):
            _emit_progress(
                {
                    "event": "chunk_cached",
                    "chunk_index": idx + 1,
                    "chunk_total": len(cached_groups),
                    "cached": True,
                },
                hook=progress_hook,
            )
    else:
        groups = _pack_batch_groups(uncached, target_language=cleaned_lang)
        client = get_groq_client()
        for g_idx, group_texts in enumerate(groups):
            _emit_progress(
                {
                    "event": "chunk_started",
                    "chunk_index": g_idx + 1,
                    "chunk_total": len(groups),
                    "cached": False,
                },
                hook=progress_hook,
            )
            try:
                batch_res = _translate_batch_group(
                    client,
                    group_texts,
                    language_name,
                    cleaned_lang,
                )
                translated_map.update(batch_res)
            except Exception as err:
                rate_limited = is_rate_limit_error(err)
                raise TranslationError(
                    f"Batch translation failed for {language_name} ({cleaned_lang}) "
                    f"at batch {g_idx + 1}/{len(groups)}: {type(err).__name__}: {redact_secrets(str(err))}",
                    completed_chunks=g_idx,
                    total_chunks=len(groups),
                    failed_chunk=g_idx + 1,
                    rate_limited=rate_limited,
                ) from err

            _emit_progress(
                {
                    "event": "chunk_completed",
                    "chunk_index": g_idx + 1,
                    "chunk_total": len(groups),
                    "cached": False,
                },
                hook=progress_hook,
            )

    output = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            output.append(item or "")
        else:
            output.append(translated_map[item.strip()])
    return output


def translate_notification_text(text, target_language, use_cache=True):
    """Translate a meeting notification or reminder message into target_language."""

    cleaned_text, cleaned_lang = _validate_translation_inputs(text, target_language)
    if cleaned_lang == "en":
        return cleaned_text
    return translate_text(cleaned_text, cleaned_lang, use_cache=use_cache)["translated_text"]
