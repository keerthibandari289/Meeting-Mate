"""HTTP endpoint for measuring the duration of a raw PCM WAV upload."""

import json
import struct
import wave

from app.audio_duration import wav_duration_minutes
from app.uploads import MAX_UPLOAD_BYTES, UploadTooLarge, receive_upload


BLOCK_BYTES = 1024 * 1024
WAV_TYPES = {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"}


def _json_response(start_response, status, payload, extra_headers=()):
    body = json.dumps(payload).encode("utf-8")
    headers = [
        ("Content-Type", "application/json"),
        ("Content-Length", str(len(body))),
        *extra_headers,
    ]
    start_response(status, headers)
    return [body]


def _request_chunks(stream, expected_bytes):
    # A WSGI stream can stay open after this particular request body ends.
    remaining = expected_bytes
    while remaining:
        block = stream.read(min(remaining, BLOCK_BYTES))
        if not block:
            break
        remaining -= len(block)
        yield block


def _check_wav_payload(path, file_size):
    """Verify the container size and the last PCM frame before trusting the duration."""
    with path.open("rb") as source:
        header = source.read(12)
        if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
            raise ValueError("Invalid WAV header.")
        if int.from_bytes(header[4:8], "little") + 8 > file_size:
            raise ValueError("Incomplete WAV container.")

        source.seek(0)
        with wave.open(source, "rb") as recording:
            frames = recording.getnframes()
            bytes_per_frame = recording.getnchannels() * recording.getsampwidth()
            # PCM block alignment is stored in an unsigned 16-bit field.
            if frames == 0 or bytes_per_frame > 65535:
                raise ValueError("Invalid PCM frame information.")
            recording.setpos(frames - 1)
            # An intact data chunk has exactly one frame left at this position.
            if len(recording.readframes(2)) != bytes_per_frame:
                raise ValueError("Incomplete PCM data.")


def wav_duration_endpoint(environ, start_response):
    if environ["REQUEST_METHOD"] != "POST":
        return _json_response(start_response, "405 Method Not Allowed",
                              {"error": "Send a WAV file using POST."}, [("Allow", "POST")])

    media_type = environ.get("CONTENT_TYPE", "").partition(";")[0].strip().lower()
    if media_type not in WAV_TYPES:
        return _json_response(start_response, "415 Unsupported Media Type",
                              {"error": "Send the WAV file as the body with Content-Type audio/wav."})

    length_text = environ.get("CONTENT_LENGTH", "").strip()
    if not length_text:
        return _json_response(start_response, "411 Length Required",
                              {"error": "Include the file size in Content-Length."})
    if not length_text.isascii() or not length_text.isdecimal():
        return _json_response(start_response, "400 Bad Request",
                              {"error": "Content-Length must be a whole number of bytes."})

    digits = length_text.lstrip("0") or "0"
    if len(digits) > len(str(MAX_UPLOAD_BYTES)):
        return _json_response(start_response, "413 Content Too Large",
                              {"error": "Maximum recording size is 1 GB."})
    expected_bytes = int(digits)

    try:
        chunks = _request_chunks(environ["wsgi.input"], expected_bytes)
        with receive_upload(chunks, expected_bytes) as path:
            try:
                _check_wav_payload(path, expected_bytes)
                minutes = wav_duration_minutes(path)
            except (wave.Error, EOFError, ValueError, RuntimeError, struct.error):
                return _json_response(start_response, "422 Unprocessable Content",
                                      {"error": "Send a complete, uncompressed PCM WAV recording."})
    except UploadTooLarge as error:
        return _json_response(start_response, "413 Content Too Large", {"error": str(error)})
    except ValueError as error:
        return _json_response(start_response, "400 Bad Request", {"error": str(error)})

    return _json_response(start_response, "200 OK",
                          {"duration_minutes": minutes, "size_bytes": expected_bytes})
