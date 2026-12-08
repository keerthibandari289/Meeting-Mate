
import wave
from pathlib import Path


# Standard canonical PCM WAV header size written by Python's wave module.
WAV_HEADER_BYTES = 44

# Target maximum total chunk file size: 18 MB (safely below Groq's 20 MB limit).
DEFAULT_MAX_CHUNK_BYTES = 18_000_000

# Five seconds of overlap between consecutive chunks
DEFAULT_OVERLAP_SECONDS = 5


def split_wav(
    input_path,
    output_dir,
    max_chunk_bytes=DEFAULT_MAX_CHUNK_BYTES,
    overlap_seconds=DEFAULT_OVERLAP_SECONDS
):
    input_path = Path(input_path)
    output_dir = Path(output_dir)

    if not input_path.is_file():
        raise FileNotFoundError("Input WAV file does not exist.")

    if max_chunk_bytes <= 0:
        raise ValueError("Maximum chunk size must be positive.")

    if overlap_seconds < 0:
        raise ValueError("Overlap cannot be negative.")

    output_dir.mkdir(parents=True, exist_ok=True)

    chunks = []

    with wave.open(str(input_path), "rb") as source:

        if source.getcomptype() != "NONE":
            raise ValueError("Only uncompressed PCM WAV is supported.")

        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        total_frames = source.getnframes()

        frame_width = channels * sample_width

        if frame_width <= 0 or sample_rate <= 0:
            raise ValueError("Invalid WAV audio parameters.")

        payload_budget = max_chunk_bytes - WAV_HEADER_BYTES
        if payload_budget <= 0:
            raise ValueError("Maximum chunk size is too small.")

        max_frames = payload_budget // frame_width
        overlap_frames = round(overlap_seconds * sample_rate)

        if max_frames <= 0:
            raise ValueError("Maximum chunk size is too small.")

        if overlap_frames >= max_frames:
            raise ValueError("Overlap must be smaller than chunk size.")

        start_frame = 0
        chunk_number = 1

        while start_frame < total_frames:

            end_frame = min(
                start_frame + max_frames,
                total_frames
            )

            source.setpos(start_frame)
            audio_data = source.readframes(
                end_frame - start_frame
            )

            output_path = (
                output_dir / f"chunk_{chunk_number:04d}.wav"
            )

            with wave.open(str(output_path), "wb") as output:
                output.setnchannels(channels)
                output.setsampwidth(sample_width)
                output.setframerate(sample_rate)
                output.writeframes(audio_data)

            chunk_size_bytes = output_path.stat().st_size
            if chunk_size_bytes > max_chunk_bytes:
                raise ValueError(
                    f"Generated chunk {chunk_number} size ({chunk_size_bytes} bytes) "
                    f"exceeds maximum limit ({max_chunk_bytes} bytes)."
                )

            chunks.append({
                "chunk_number": chunk_number,
                "file_path": str(output_path),
                "start_seconds": start_frame / sample_rate,
                "end_seconds": end_frame / sample_rate,
                "size_bytes": chunk_size_bytes
            })

            if end_frame == total_frames:
                break

            start_frame = end_frame - overlap_frames
            chunk_number += 1

    return chunks
