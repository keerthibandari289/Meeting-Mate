
from pathlib import Path


SUPPORTED_AUDIO_FORMATS = {
    ".wav": "WAV",
    ".mp3": "MP3",
    ".m4a": "M4A",
    ".mp4": "MP4",
    ".flac": "FLAC",
    ".ogg": "OGG",
    ".webm": "WEBM",
    ".mpeg": "MPEG",
    ".mpga": "MPGA",
}


class UnsupportedAudioFormat(ValueError):
    """Raised when an audio format is not supported."""


def get_audio_format(filename):
    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_AUDIO_FORMATS:
        raise UnsupportedAudioFormat(
            f"Unsupported audio format: {extension or 'unknown'}"
        )

    return SUPPORTED_AUDIO_FORMATS[extension]


def validate_audio_signature(filename, header):
    audio_format = get_audio_format(filename)

    if audio_format == "WAV":
        valid = (
            len(header) >= 12
            and header[:4] == b"RIFF"
            and header[8:12] == b"WAVE"
        )

    elif audio_format == "FLAC":
        valid = header.startswith(b"fLaC")

    elif audio_format == "OGG":
        valid = header.startswith(b"OggS")

    elif audio_format == "WEBM":
        valid = header.startswith(b"\x1a\x45\xdf\xa3")

    elif audio_format in ("M4A", "MP4"):
        valid = len(header) >= 8 and header[4:8] == b"ftyp"

    elif audio_format in ("MP3", "MPEG", "MPGA"):
        valid = (
            header.startswith(b"ID3")
            or (
                len(header) >= 2
                and header[0] == 0xFF
                and (header[1] & 0xE0) == 0xE0
            )
        )

    else:
        valid = False

    if not valid:
        raise UnsupportedAudioFormat(
            "The file extension does not match its audio signature."
        )

    return audio_format
