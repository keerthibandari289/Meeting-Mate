import json
from pathlib import Path
import shutil
import subprocess

from app.audio_formats import (
    SUPPORTED_AUDIO_FORMATS,
    UnsupportedAudioFormat,
    validate_audio_signature,
)

NORMALIZED_SAMPLE_RATE = 16000
NORMALIZED_CHANNELS = 1


class AudioProcessingError(RuntimeError):
    """Raised when audio probing, decoding, or normalization fails."""


def _find_binary(binary_name):
    resolved = shutil.which(binary_name)
    if not resolved:
        raise AudioProcessingError(
            f"Required media tool '{binary_name}' was not found on PATH."
        )
    return resolved


def validate_audio_file(file_path):
    """Verify the audio file exists, is non-empty, and matches a supported signature."""

    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Audio file does not exist: {path}")

    size_bytes = path.stat().st_size
    if size_bytes == 0:
        raise ValueError("Audio file is empty.")

    with path.open("rb") as source:
        header = source.read(64)

    audio_format = validate_audio_signature(path.name, header)
    return {
        "file_path": path,
        "filename": path.name,
        "format": audio_format,
        "size_bytes": size_bytes,
    }


def probe_audio(file_path):
    """Inspect audio container and stream metadata via ffprobe."""

    validated = validate_audio_file(file_path)
    ffprobe_bin = _find_binary("ffprobe")

    command = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "format=format_name,duration,size:stream=codec_name,codec_type,sample_rate,channels",
        "-of",
        "json",
        str(validated["file_path"]),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Unknown ffprobe failure").strip()
        raise AudioProcessingError(
            f"Unable to inspect {validated['format']} audio: {detail}"
        )

    try:
        metadata = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as error:
        raise AudioProcessingError("Invalid metadata returned by ffprobe.") from error

    streams = metadata.get("streams") or []
    if not streams:
        raise UnsupportedAudioFormat(
            f"File '{validated['filename']}' does not contain a decodable audio stream."
        )

    stream = streams[0]
    fmt = metadata.get("format") or {}

    duration_raw = fmt.get("duration")
    duration_seconds = float(duration_raw) if duration_raw not in (None, "N/A") else None

    sample_rate_raw = stream.get("sample_rate")
    sample_rate = int(sample_rate_raw) if sample_rate_raw not in (None, "N/A") else None

    channels_raw = stream.get("channels")
    channels = int(channels_raw) if channels_raw not in (None, "N/A") else None

    return {
        **validated,
        "container": fmt.get("format_name"),
        "codec": stream.get("codec_name"),
        "duration_seconds": duration_seconds,
        "sample_rate": sample_rate,
        "channels": channels,
    }


def decode_and_normalize_audio(
    input_path,
    output_wav_path,
    sample_rate=NORMALIZED_SAMPLE_RATE,
    channels=NORMALIZED_CHANNELS,
):
    """Decode any supported audio format and normalize it to 16-bit PCM WAV."""

    probe_info = probe_audio(input_path)
    ffmpeg_bin = _find_binary("ffmpeg")

    output_path = Path(output_wav_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-i",
        str(probe_info["file_path"]),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
        "-f",
        "wav",
        str(output_path),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0 or not output_path.is_file() or output_path.stat().st_size == 0:
        if output_path.exists():
            output_path.unlink(missing_ok=True)
        detail = (result.stderr or result.stdout or "Unknown ffmpeg decoding failure").strip()
        raise AudioProcessingError(
            f"Failed to decode and normalize {probe_info['format']} audio: {detail}"
        )

    normalized_info = probe_audio(output_path)
    return {
        "source": probe_info,
        "normalized_path": output_path,
        "duration_seconds": normalized_info["duration_seconds"],
        "sample_rate": normalized_info["sample_rate"],
        "channels": normalized_info["channels"],
        "size_bytes": normalized_info["size_bytes"],
    }


def get_declared_audio_formats():
    """Return the configured audio extensions and format labels."""
    return SUPPORTED_AUDIO_FORMATS.copy()
