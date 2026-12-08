import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone as dt_timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import threading
import uuid

import edge_tts

from app.audio_preprocessing import AudioProcessingError, probe_audio
from app.database import DatabaseError, NotFoundError, ValidationError, get_connection
from app.language_config import SUPPORTED_LANGUAGES
from app.meeting_repository import get_meeting_details
from app.multilingual_service import (
    _build_original_payload,
    get_or_create_meeting_translation,
    resolve_target_language,
)

TTS_AUDIO_DIR = Path(__file__).resolve().parent.parent / "data" / "tts_audio"
TTS_PROVIDER = "edge-tts"
MAX_TTS_CHUNK_CHARS = 2500
_ACTIVE_TTS_JOBS = set()
_ACTIVE_TTS_JOBS_LOCK = threading.Lock()

ALLOWED_CONTENT_TYPES = {
    "transcript",
    "summary",
    "key_points",
    "decisions",
    "action_items",
    "follow_ups",
}
ALLOWED_TTS_FORMATS = {"mp3", "wav"}

_RATE_RE = re.compile(r"^[+-]\d{1,3}%$")
_PITCH_RE = re.compile(r"^[+-]\d{1,3}Hz$")

# Verified edge-tts neural voices (32 dedicated TTS languages).
# Translation & UI localization remain managed separately via SUPPORTED_LANGUAGES.
TTS_VOICE_MAP = {
    "en": {
        "default": "en-US-AriaNeural",
        "voices": ["en-US-AriaNeural", "en-US-GuyNeural", "en-US-JennyNeural", "en-IN-NeerjaNeural", "en-IN-PrabhatNeural"],
    },
    "te": {"default": "te-IN-ShrutiNeural", "voices": ["te-IN-ShrutiNeural", "te-IN-MohanNeural"]},
    "hi": {"default": "hi-IN-SwaraNeural", "voices": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"]},
    "ta": {"default": "ta-IN-PallaviNeural", "voices": ["ta-IN-PallaviNeural", "ta-IN-ValluvarNeural"]},
    "kn": {"default": "kn-IN-SapnaNeural", "voices": ["kn-IN-SapnaNeural", "kn-IN-GaganNeural"]},
    "ml": {"default": "ml-IN-SobhanaNeural", "voices": ["ml-IN-SobhanaNeural", "ml-IN-MidhunNeural"]},
    "bn": {"default": "bn-IN-TanishaaNeural", "voices": ["bn-IN-TanishaaNeural", "bn-IN-BashkarNeural"]},
    "mr": {"default": "mr-IN-AarohiNeural", "voices": ["mr-IN-AarohiNeural", "mr-IN-ManoharNeural"]},
    "gu": {"default": "gu-IN-DhwaniNeural", "voices": ["gu-IN-DhwaniNeural", "gu-IN-NiranjanNeural"]},
    "ur": {"default": "ur-IN-GulNeural", "voices": ["ur-IN-GulNeural", "ur-IN-SalmanNeural"]},
    "es": {"default": "es-ES-ElviraNeural", "voices": ["es-ES-ElviraNeural", "es-ES-AlvaroNeural"]},
    "fr": {"default": "fr-FR-YvetteNeural", "voices": ["fr-FR-YvetteNeural", "fr-FR-YvesNeural"]},
    "de": {"default": "de-DE-TanjaNeural", "voices": ["de-DE-TanjaNeural", "de-DE-ChristophNeural"]},
    "pt": {"default": "pt-BR-FranciscaNeural", "voices": ["pt-BR-FranciscaNeural", "pt-BR-AntonioNeural"]},
    "it": {"default": "it-IT-ElsaNeural", "voices": ["it-IT-ElsaNeural", "it-IT-DiegoNeural"]},
    "ru": {"default": "ru-RU-SvetlanaNeural", "voices": ["ru-RU-SvetlanaNeural", "ru-RU-DmitryNeural"]},
    "ar": {"default": "ar-SA-ZariyahNeural", "voices": ["ar-SA-ZariyahNeural", "ar-SA-HamedNeural"]},
    "zh": {"default": "zh-CN-XiaoxiaoNeural", "voices": ["zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural"]},
    "ja": {"default": "ja-JP-NanamiNeural", "voices": ["ja-JP-NanamiNeural", "ja-JP-KeitaNeural"]},
    "ko": {"default": "ko-KR-SunHiNeural", "voices": ["ko-KR-SunHiNeural", "ko-KR-InJoonNeural"]},
    "id": {"default": "id-ID-GadisNeural", "voices": ["id-ID-GadisNeural", "id-ID-ArdiNeural"]},
    "tr": {"default": "tr-TR-EmelNeural", "voices": ["tr-TR-EmelNeural", "tr-TR-AhmetNeural"]},
    "th": {"default": "th-TH-PremwadeeNeural", "voices": ["th-TH-PremwadeeNeural", "th-TH-NiwatNeural"]},
    "vi": {"default": "vi-VN-HoaiMyNeural", "voices": ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"]},
    "nl": {"default": "nl-NL-ColetteNeural", "voices": ["nl-NL-ColetteNeural", "nl-NL-MaartenNeural"]},
    "pl": {"default": "pl-PL-ZofiaNeural", "voices": ["pl-PL-ZofiaNeural", "pl-PL-MarekNeural"]},
    "el": {"default": "el-GR-AthinaNeural", "voices": ["el-GR-AthinaNeural", "el-GR-NestorasNeural"]},
    "he": {"default": "he-IL-HilaNeural", "voices": ["he-IL-HilaNeural", "he-IL-AvriNeural"]},
    "fa": {"default": "fa-IR-DilaraNeural", "voices": ["fa-IR-DilaraNeural", "fa-IR-FaridNeural"]},
    "sw": {"default": "sw-KE-ZuriNeural", "voices": ["sw-KE-ZuriNeural", "sw-KE-RafikiNeural"]},
    "uk": {"default": "uk-UA-PolinaNeural", "voices": ["uk-UA-PolinaNeural", "uk-UA-OstapNeural"]},
    "ro": {"default": "ro-RO-AlinaNeural", "voices": ["ro-RO-AlinaNeural", "ro-RO-EmilNeural"]},
}

TTS_SUPPORTED_LANGUAGES = {
    code: name
    for code, name in SUPPORTED_LANGUAGES.items()
    if code in TTS_VOICE_MAP
}


class UnsupportedTTSLanguageError(ValidationError):
    """Raised when the requested language is not supported by TTS."""


class TTSGenerationError(RuntimeError):
    """Raised when the TTS provider or audio encoding fails."""


def get_tts_language_support():
    """Return the dedicated list of TTS-supported languages and their available voices."""

    supported = [
        {
            "code": code,
            "name": name,
            "default_voice": TTS_VOICE_MAP[code]["default"],
            "voices": list(TTS_VOICE_MAP[code]["voices"]),
        }
        for code, name in TTS_SUPPORTED_LANGUAGES.items()
    ]
    return {
        "provider": TTS_PROVIDER,
        "supported": supported,
        "supported_count": len(supported),
    }


def resolve_tts_voice_and_settings(
    language_code,
    voice_name=None,
    rate="+0%",
    pitch="+0Hz",
    audio_format="mp3",
):
    """Validate TTS language, voice, rate, pitch, and output audio format."""

    if not isinstance(language_code, str) or not language_code.strip():
        raise ValidationError("language_code cannot be empty.")
    cleaned_lang = language_code.strip().lower()

    if cleaned_lang not in TTS_SUPPORTED_LANGUAGES or cleaned_lang not in TTS_VOICE_MAP:
        raise UnsupportedTTSLanguageError(
            f"Text-to-speech is not supported for language code '{cleaned_lang}'."
        )

    voice_info = TTS_VOICE_MAP[cleaned_lang]
    if voice_name is None or not str(voice_name).strip():
        resolved_voice = voice_info["default"]
    else:
        resolved_voice = str(voice_name).strip()
        if resolved_voice not in voice_info["voices"]:
            raise ValidationError(
                f"Invalid voice '{resolved_voice}' for language '{cleaned_lang}'. "
                f"Allowed voices: {', '.join(voice_info['voices'])}."
            )

    if not isinstance(rate, str) or not _RATE_RE.match(rate.strip()):
        raise ValidationError("rate must match '+0%', '+20%', or '-10%'.")
    resolved_rate = rate.strip()

    if not isinstance(pitch, str) or not _PITCH_RE.match(pitch.strip()):
        raise ValidationError("pitch must match '+0Hz', '+5Hz', or '-5Hz'.")
    resolved_pitch = pitch.strip()

    if not isinstance(audio_format, str) or audio_format.strip().lower() not in ALLOWED_TTS_FORMATS:
        raise ValidationError("audio_format must be 'mp3' or 'wav'.")
    resolved_format = audio_format.strip().lower()

    return {
        "language_code": cleaned_lang,
        "voice_name": resolved_voice,
        "rate": resolved_rate,
        "pitch": resolved_pitch,
        "audio_format": resolved_format,
    }


def _format_spoken_content(content_type, section_data):
    """Convert structured meeting sections into clean spoken text."""

    if content_type == "transcript":
        return (section_data.get("transcript") or "").strip()
    if content_type == "summary":
        return (section_data.get("summary") or "").strip()
    if content_type == "key_points":
        points = section_data.get("key_points") or []
        if not points:
            return ""
        return " ".join(f"Point {idx}. {pt}" for idx, pt in enumerate(points, 1))
    if content_type == "decisions":
        decisions = section_data.get("decisions") or []
        if not decisions:
            return ""
        return " ".join(
            f"Decision {idx}. {d['decision']}" for idx, d in enumerate(decisions, 1)
        )
    if content_type == "action_items":
        items = section_data.get("action_items") or []
        if not items:
            return ""
        parts = []
        for idx, item in enumerate(items, 1):
            sentence = f"Action item {idx}. {item['task']}."
            if item.get("assigned_to"):
                sentence += f" Assigned to {item['assigned_to']}."
            if item.get("deadline"):
                sentence += f" Deadline: {item['deadline']}."
            sentence += f" Status: {item.get('status', 'pending')}."
            parts.append(sentence)
        return " ".join(parts)
    if content_type == "follow_ups":
        follow_ups = section_data.get("follow_ups") or []
        if not follow_ups:
            return ""
        parts = []
        for idx, item in enumerate(follow_ups, 1):
            sentence = f"Follow-up {idx}. {item['description']}."
            if item.get("follow_up_date"):
                sentence += f" Scheduled date: {item['follow_up_date']}."
            parts.append(sentence)
        return " ".join(parts)
    raise ValidationError(f"Unsupported TTS content_type: {content_type}")


def build_meeting_tts_text(
    meeting_id,
    content_type,
    target_language=None,
    user_id=None,
):
    """Resolve target language (using Phase 8 translation if needed) and extract spoken text."""

    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValidationError(
            f"Invalid content_type '{content_type}'. "
            f"Choose from: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}."
        )

    details = get_meeting_details(meeting_id)
    if details is None:
        raise NotFoundError("Meeting not found.")

    resolved_lang = resolve_target_language(
        target_language=target_language,
        user_id=user_id if user_id is not None else details["meeting"].get("user_id"),
    )

    if resolved_lang not in TTS_SUPPORTED_LANGUAGES or resolved_lang not in TTS_VOICE_MAP:
        raise UnsupportedTTSLanguageError(
            f"Text-to-speech is not supported for language code '{resolved_lang}'."
        )

    original_payload = _build_original_payload(details)
    transcript_row = details.get("transcript") or {}

    if resolved_lang == "en" and transcript_row.get("language_code") in (None, "en"):
        section_data = original_payload
    else:
        translated_bundle = get_or_create_meeting_translation(
            meeting_id=meeting_id,
            target_language=resolved_lang,
            user_id=user_id,
        )
        section_data = translated_bundle["translated"]

    spoken_text = _format_spoken_content(content_type, section_data)
    if not spoken_text:
        raise ValidationError(
            f"Meeting {meeting_id} has no non-empty '{content_type}' content to speak."
        )

    return resolved_lang, spoken_text


def _split_tts_text(text, max_chars=MAX_TTS_CHUNK_CHARS):
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?।])\s+", cleaned)
    chunks = []
    current = []
    current_len = 0

    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                chunks.append(" ".join(current))
                current = []
                current_len = 0
            words = sentence.split(" ")
            buf = []
            buf_len = 0
            for word in words:
                add_len = len(word) + (1 if buf else 0)
                if buf_len + add_len > max_chars and buf:
                    chunks.append(" ".join(buf))
                    buf = [word]
                    buf_len = len(word)
                else:
                    buf.append(word)
                    buf_len += add_len
            if buf:
                chunks.append(" ".join(buf))
            continue

        add_len = len(sentence) + (1 if current else 0)
        if current_len + add_len > max_chars and current:
            chunks.append(" ".join(current))
            current = [sentence]
            current_len = len(sentence)
        else:
            current.append(sentence)
            current_len += add_len

    if current:
        chunks.append(" ".join(current))

    return chunks or [cleaned]


async def _synthesize_edge_tts_mp3(text, voice_name, rate, pitch, output_path):
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice_name,
        rate=rate,
        pitch=pitch,
    )
    await communicate.save(str(output_path))


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(lambda: asyncio.run(coro)).result()


def synthesize_text_to_file(
    text,
    language_code,
    output_path,
    voice_name=None,
    rate="+0%",
    pitch="+0Hz",
    audio_format="mp3",
    synthesizer=None,
):
    """Synthesize text into a validated playable MP3 or WAV audio file."""

    if not isinstance(text, str) or not text.strip():
        raise ValidationError("Text for speech synthesis cannot be empty.")

    settings = resolve_tts_voice_and_settings(
        language_code=language_code,
        voice_name=voice_name,
        rate=rate,
        pitch=pitch,
        audio_format=audio_format,
    )
    synth_fn = synthesizer or (
        lambda chunk_txt, v, r, p, out_p: _run_coro(
            _synthesize_edge_tts_mp3(chunk_txt, v, r, p, out_p)
        )
    )

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    chunks = _split_tts_text(text)

    try:
        with TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            part_files = []

            for idx, chunk_txt in enumerate(chunks, 1):
                part_mp3 = tmp_path / f"part_{idx:04d}.mp3"
                synth_fn(
                    chunk_txt,
                    settings["voice_name"],
                    settings["rate"],
                    settings["pitch"],
                    part_mp3,
                )
                if not part_mp3.is_file() or part_mp3.stat().st_size == 0:
                    raise TTSGenerationError(
                        f"TTS provider produced empty audio for chunk {idx}."
                    )
                part_files.append(part_mp3)

            if len(part_files) == 1:
                combined_mp3 = part_files[0]
            else:
                ffmpeg_bin = shutil.which("ffmpeg")
                if not ffmpeg_bin:
                    raise TTSGenerationError(
                        "FFmpeg is required to concatenate multi-chunk TTS audio."
                    )
                concat_list = tmp_path / "concat.txt"
                concat_list.write_text(
                    "\n".join(f"file '{p.as_posix()}'" for p in part_files),
                    encoding="utf-8",
                )
                combined_mp3 = tmp_path / "combined.mp3"
                proc = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-v",
                        "error",
                        "-f",
                        "concat",
                        "-safe",
                        "0",
                        "-i",
                        str(concat_list),
                        "-c",
                        "copy",
                        str(combined_mp3),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0 or not combined_mp3.is_file():
                    raise TTSGenerationError(
                        f"Failed to merge TTS audio chunks: {proc.stderr.strip()}"
                    )

            if settings["audio_format"] == "mp3":
                shutil.copyfile(combined_mp3, dest)
            else:
                ffmpeg_bin = shutil.which("ffmpeg")
                if not ffmpeg_bin:
                    raise TTSGenerationError(
                        "FFmpeg is required to encode WAV TTS output."
                    )
                proc = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-v",
                        "error",
                        "-i",
                        str(combined_mp3),
                        "-acodec",
                        "pcm_s16le",
                        "-ar",
                        "24000",
                        "-ac",
                        "1",
                        str(dest),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if proc.returncode != 0 or not dest.is_file():
                    raise TTSGenerationError(
                        f"Failed to transcode TTS output to WAV: {proc.stderr.strip()}"
                    )

        probed = probe_audio(dest)
        return {
            **settings,
            "size_bytes": probed["size_bytes"],
            "duration_seconds": probed["duration_seconds"],
        }

    except (ValidationError, UnsupportedTTSLanguageError, TTSGenerationError):
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise
    except AudioProcessingError as error:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise TTSGenerationError(f"Generated TTS audio failed validation: {error}") from error
    except Exception as error:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise TTSGenerationError(
            f"TTS synthesis failed ({type(error).__name__}): {error}"
        ) from error


def _compute_tts_cache_hash(text, settings):
    payload = {
        "text": text,
        "language_code": settings["language_code"],
        "voice_name": settings["voice_name"],
        "rate": settings["rate"],
        "pitch": settings["pitch"],
        "audio_format": settings["audio_format"],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _format_tts_record(row, cached=False):
    item = dict(row)
    item.pop("file_name", None)
    item["cached"] = cached
    item["audio_url"] = (
        f"/tts/audio/{item['id']}/file" if item["status"] == "completed" else None
    )
    return item


def get_tts_audio_metadata(audio_id):
    if not isinstance(audio_id, int) or isinstance(audio_id, bool) or audio_id <= 0:
        raise ValidationError("audio_id must be a positive integer.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM tts_audio_files WHERE id = ?", (audio_id,))
        row = cursor.fetchone()
        return _format_tts_record(row, cached=False) if row is not None else None
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve TTS metadata: {error}") from error
    finally:
        connection.close()


def get_tts_audio_file_info(audio_id, audio_dir=TTS_AUDIO_DIR):
    """Return safe file path and media type for streaming playback without exposing path to clients."""

    if not isinstance(audio_id, int) or isinstance(audio_id, bool) or audio_id <= 0:
        raise ValidationError("audio_id must be a positive integer.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT tts_audio_files.*, meetings.user_id AS meeting_user_id
            FROM tts_audio_files
            LEFT JOIN meetings ON meetings.id = tts_audio_files.meeting_id
            WHERE tts_audio_files.id = ?
            """,
            (audio_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        record = dict(row)
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to retrieve TTS file info: {error}") from error
    finally:
        connection.close()

    if record["status"] != "completed":
        raise ValidationError(
            f"TTS audio {audio_id} is not ready (status: {record['status']})."
        )

    file_path = Path(audio_dir) / record["file_name"]
    if not file_path.is_file():
        raise NotFoundError("Generated TTS audio file is missing on disk.")

    media_type = "audio/mpeg" if record["audio_format"] == "mp3" else "audio/wav"
    return {
        "id": record["id"],
        "user_id": record["user_id"],
        "meeting_user_id": record["meeting_user_id"],
        "file_path": file_path,
        "audio_format": record["audio_format"],
        "media_type": media_type,
        "size_bytes": file_path.stat().st_size,
        "download_name": f"meeting_{record['meeting_id']}_{record['content_type']}_{record['language_code']}.{record['audio_format']}",
    }


def list_meeting_tts_audio(meeting_id, content_type=None, language_code=None):
    if not isinstance(meeting_id, int) or isinstance(meeting_id, bool) or meeting_id <= 0:
        raise ValidationError("meeting_id must be a positive integer.")
    if get_meeting_details(meeting_id) is None:
        raise NotFoundError("Meeting not found.")

    conditions = ["meeting_id = ?"]
    params = [meeting_id]
    if content_type is not None:
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise ValidationError(f"Invalid content_type: {content_type}")
        conditions.append("content_type = ?")
        params.append(content_type)
    if language_code is not None:
        conditions.append("language_code = ?")
        params.append(language_code.strip().lower())

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"""
            SELECT * FROM tts_audio_files
            WHERE {' AND '.join(conditions)}
            ORDER BY id DESC
            """,
            params,
        )
        return [_format_tts_record(row, cached=False) for row in cursor.fetchall()]
    except sqlite3.Error as error:
        raise DatabaseError(f"Failed to list TTS audio: {error}") from error
    finally:
        connection.close()


def prepare_meeting_tts_job(
    meeting_id,
    content_type,
    target_language=None,
    user_id=None,
    voice_name=None,
    rate="+0%",
    pitch="+0Hz",
    audio_format="mp3",
    force_refresh=False,
    audio_dir=TTS_AUDIO_DIR,
):
    """Validate TTS inputs, check SQLite cache, or reserve a pending TTS generation job."""

    resolved_lang, spoken_text = build_meeting_tts_text(
        meeting_id=meeting_id,
        content_type=content_type,
        target_language=target_language,
        user_id=user_id,
    )
    settings = resolve_tts_voice_and_settings(
        language_code=resolved_lang,
        voice_name=voice_name,
        rate=rate,
        pitch=pitch,
        audio_format=audio_format,
    )
    content_hash = _compute_tts_cache_hash(spoken_text, settings)
    storage_dir = Path(audio_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT * FROM tts_audio_files
            WHERE meeting_id = ? AND content_type = ? AND language_code = ? AND content_hash = ?
            """,
            (meeting_id, content_type, resolved_lang, content_hash),
        )
        existing = cursor.fetchone()

        if existing is not None:
            existing_dict = dict(existing)
            existing_file = storage_dir / existing_dict["file_name"]
            if (
                not force_refresh
                and existing_dict["status"] == "completed"
                and existing_file.is_file()
                and existing_file.stat().st_size > 0
            ):
                return {
                    "cache_hit": True,
                    "record": _format_tts_record(existing_dict, cached=True),
                    "spoken_text": spoken_text,
                    "settings": settings,
                    "file_path": existing_file,
                }

            # Reuse/reset row if previously failed or force_refresh=True
            if existing_file.exists():
                existing_file.unlink(missing_ok=True)
            new_file_name = f"{uuid.uuid4().hex}.{settings['audio_format']}"
            cursor.execute(
                """
                UPDATE tts_audio_files
                SET file_name = ?,
                    size_bytes = 0,
                    duration_seconds = NULL,
                    status = 'pending',
                    error_message = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (new_file_name, existing_dict["id"]),
            )
            connection.commit()
            cursor.execute("SELECT * FROM tts_audio_files WHERE id = ?", (existing_dict["id"],))
            row = cursor.fetchone()
            return {
                "cache_hit": False,
                "record": _format_tts_record(row, cached=False),
                "spoken_text": spoken_text,
                "settings": settings,
                "file_path": storage_dir / new_file_name,
            }

        new_file_name = f"{uuid.uuid4().hex}.{settings['audio_format']}"
        cursor.execute(
            """
            INSERT INTO tts_audio_files (
                meeting_id,
                user_id,
                content_type,
                language_code,
                voice_name,
                rate,
                pitch,
                audio_format,
                provider,
                content_hash,
                file_name,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                meeting_id,
                user_id,
                content_type,
                resolved_lang,
                settings["voice_name"],
                settings["rate"],
                settings["pitch"],
                settings["audio_format"],
                TTS_PROVIDER,
                content_hash,
                new_file_name,
            ),
        )
        audio_id = cursor.lastrowid
        connection.commit()
        cursor.execute("SELECT * FROM tts_audio_files WHERE id = ?", (audio_id,))
        row = cursor.fetchone()
        return {
            "cache_hit": False,
            "record": _format_tts_record(row, cached=False),
            "spoken_text": spoken_text,
            "settings": settings,
            "file_path": storage_dir / new_file_name,
        }
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to prepare TTS job: {error}") from error
    finally:
        connection.close()


def execute_tts_job(audio_id, spoken_text, settings, output_path, synthesizer=None):
    """Run TTS synthesis for a reserved tts_audio_files row and update status in SQLite."""

    with _ACTIVE_TTS_JOBS_LOCK:
        _ACTIVE_TTS_JOBS.add(audio_id)

    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE tts_audio_files
            SET status = 'processing', updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (audio_id,),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        synth_info = synthesize_text_to_file(
            text=spoken_text,
            language_code=settings["language_code"],
            output_path=output_path,
            voice_name=settings["voice_name"],
            rate=settings["rate"],
            pitch=settings["pitch"],
            audio_format=settings["audio_format"],
            synthesizer=synthesizer,
        )
        conn = get_connection()
        try:
            conn.execute(
                """
                UPDATE tts_audio_files
                SET status = 'completed',
                    size_bytes = ?,
                    duration_seconds = ?,
                    error_message = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (synth_info["size_bytes"], synth_info["duration_seconds"], audio_id),
            )
            conn.commit()
        finally:
            conn.close()
        return get_tts_audio_metadata(audio_id)

    except Exception as error:
        conn = get_connection()
        try:
            conn.execute(
                """
                UPDATE tts_audio_files
                SET status = 'failed',
                    error_message = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (str(error), audio_id),
            )
            conn.commit()
        finally:
            conn.close()
        raise

    finally:
        with _ACTIVE_TTS_JOBS_LOCK:
            _ACTIVE_TTS_JOBS.discard(audio_id)


def recover_stale_tts_jobs(stale_after_seconds=300):
    """Mark interrupted TTS synthesis jobs as failed without touching active in-flight jobs."""

    cutoff_dt = datetime.now(dt_timezone.utc) - timedelta(seconds=max(0, int(stale_after_seconds)))
    cutoff_str = cutoff_dt.strftime("%Y-%m-%d %H:%M:%S")

    with _ACTIVE_TTS_JOBS_LOCK:
        active_ids = set(_ACTIVE_TTS_JOBS)

    connection = get_connection()
    recovered = []
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT id
            FROM tts_audio_files
            WHERE status IN ('pending', 'processing')
              AND updated_at <= ?
            """,
            (cutoff_str,),
        )
        candidates = [
            row["id"]
            for row in cursor.fetchall()
            if row["id"] not in active_ids
        ]
        for aid in candidates:
            cursor.execute(
                """
                UPDATE tts_audio_files
                SET status = 'failed',
                    error_message = COALESCE(
                        error_message,
                        'TTS job interrupted by unexpected server shutdown.'
                    ),
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status IN ('pending', 'processing')
                """,
                (aid,),
            )
            recovered.append(aid)
        connection.commit()
        return {"recovered_tts_ids": recovered, "count": len(recovered)}
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to recover stale TTS jobs: {error}") from error
    finally:
        connection.close()


def generate_meeting_tts(
    meeting_id,
    content_type,
    target_language=None,
    user_id=None,
    voice_name=None,
    rate="+0%",
    pitch="+0Hz",
    audio_format="mp3",
    force_refresh=False,
    audio_dir=TTS_AUDIO_DIR,
    synthesizer=None,
):
    """Generate (or reuse cached) spoken audio for a meeting section."""

    prepared = prepare_meeting_tts_job(
        meeting_id=meeting_id,
        content_type=content_type,
        target_language=target_language,
        user_id=user_id,
        voice_name=voice_name,
        rate=rate,
        pitch=pitch,
        audio_format=audio_format,
        force_refresh=force_refresh,
        audio_dir=audio_dir,
    )
    if prepared["cache_hit"]:
        return prepared["record"]

    return execute_tts_job(
        audio_id=prepared["record"]["id"],
        spoken_text=prepared["spoken_text"],
        settings=prepared["settings"],
        output_path=prepared["file_path"],
        synthesizer=synthesizer,
    )


def delete_tts_audio(audio_id, audio_dir=TTS_AUDIO_DIR):
    """Safely delete generated TTS audio file and its SQLite metadata row."""

    if not isinstance(audio_id, int) or isinstance(audio_id, bool) or audio_id <= 0:
        raise ValidationError("audio_id must be a positive integer.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT id, file_name FROM tts_audio_files WHERE id = ?", (audio_id,))
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError("TTS audio record not found.")

        file_path = Path(audio_dir) / row["file_name"]
        cursor.execute("DELETE FROM tts_audio_files WHERE id = ?", (audio_id,))
        connection.commit()
    except NotFoundError:
        connection.rollback()
        raise
    except sqlite3.Error as error:
        connection.rollback()
        raise DatabaseError(f"Failed to delete TTS audio: {error}") from error
    finally:
        connection.close()

    if file_path.is_file():
        file_path.unlink(missing_ok=True)
