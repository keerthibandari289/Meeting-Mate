
from pathlib import Path

from app.transcription import transcribe_audio_file


# Replace this with the path of your own audio recording.
AUDIO_FILE = Path("sample_meeting.wav")

# Use None for automatic language detection.
# Examples: "en" for English, "te" for Telugu, "ta" for Tamil.
LANGUAGE = None


def main():

    print("Starting audio transcription...")

    if not AUDIO_FILE.is_file():
        print("Audio file not found:", AUDIO_FILE)
        print("Place your audio file inside backend or update AUDIO_FILE.")
        return

    try:
        result = transcribe_audio_file(
            audio_path=AUDIO_FILE,
            language=LANGUAGE
        )

        print("\nTRANSCRIPTION SUCCESSFUL")

        print("\nFilename:", result["filename"])
        print("Format:", result["format"])
        print("Model:", result["model"])
        print("Detected language:", result["language"])
        print("Duration:", result["duration_seconds"], "seconds")

        print("\nFULL TRANSCRIPTION:\n")
        print(result["text"])

        print("\nTIMESTAMPED SEGMENTS:\n")

        for segment in result["segments"]:
            print(
                f"[{segment['start']:.2f}s - "
                f"{segment['end']:.2f}s] "
                f"{segment['text']}"
            )

    except Exception as error:
        print("\nTRANSCRIPTION FAILED")
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
