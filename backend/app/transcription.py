from pathlib import Path

from app.audio_formats import get_audio_format
from app.groq_client import call_groq_with_retry, get_groq_client, redact_secrets

GROQ_TRANSCRIPTION_MODEL = "whisper-large-v3-turbo"

# Keep below Groq's documented 25 MB free-tier limit.
MAX_TRANSCRIPTION_BYTES = 20_000_000


class TranscriptionError(Exception):
    """Raised when audio transcription fails."""


def transcribe_audio_file(
    audio_path,
    language=None,
    prompt=None,
    use_retry=True,
):
    audio_path = Path(audio_path)

    if not audio_path.is_file():
        raise FileNotFoundError("Audio file does not exist.")

    file_size = audio_path.stat().st_size

    if file_size == 0:
        raise ValueError("Audio file is empty.")

    if file_size > MAX_TRANSCRIPTION_BYTES:
        raise ValueError(
            "Audio file exceeds the 20 MB transcription limit. "
            "Split it into smaller chunks first."
        )

    audio_format = get_audio_format(audio_path.name)

    if language is not None:
        if (
            not isinstance(language, str)
            or len(language) != 2
            or not language.isalpha()
        ):
            raise ValueError(
                "Language must be a two-letter ISO language code."
            )

        language = language.lower()

    if prompt is not None and not isinstance(prompt, str):
        raise ValueError("Prompt must be a string.")

    try:
        client = get_groq_client()

        def _invoke():
            with audio_path.open("rb") as audio_file:
                return client.audio.transcriptions.create(
                    file=(audio_path.name, audio_file),
                    model=GROQ_TRANSCRIPTION_MODEL,
                    response_format="verbose_json",
                    timestamp_granularities=["segment"],
                    language=language,
                    prompt=prompt,
                    temperature=0.0,
                )

        response = call_groq_with_retry(_invoke) if use_retry else _invoke()

        segments = []

        for segment in response.segments or []:

            if isinstance(segment, dict):
                start = segment.get("start")
                end = segment.get("end")
                text = segment.get("text", "")
            else:
                start = segment.start
                end = segment.end
                text = segment.text

            segments.append({
                "start": start,
                "end": end,
                "text": text.strip()
            })

        return {
            "filename": audio_path.name,
            "format": audio_format,
            "model": GROQ_TRANSCRIPTION_MODEL,
            "language": response.language,
            "duration_seconds": response.duration,
            "text": response.text.strip(),
            "segments": segments
        }

    except (FileNotFoundError, ValueError):
        raise

    except Exception as error:
        raise TranscriptionError(
            f"Groq transcription failed: "
            f"{type(error).__name__}: {redact_secrets(str(error))}"
        ) from error
