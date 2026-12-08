
from app.transcription import transcribe_audio_file
from app.meeting_summary import generate_meeting_summary

from pathlib import Path


AUDIO_FILE = Path("sample_meeting.wav")


def main():

    print("Starting meeting summarization test...")

    if not AUDIO_FILE.is_file():
        print("Audio file not found:", AUDIO_FILE)
        return

    try:
        # Step 1: Convert audio into text
        print("\nStep 1: Transcribing audio...")

        transcription = transcribe_audio_file(
            audio_path=AUDIO_FILE
        )

        transcript = transcription["text"]

        print("\nTRANSCRIPTION:")
        print(transcript)

        # Step 2: Generate meeting summary
        print("\nStep 2: Generating AI meeting summary...")

        result = generate_meeting_summary(transcript)

        print("\nAI MEETING SUMMARY SUCCESSFUL")

        print("\nModel:", result["model"])

        print("\nMEETING INSIGHTS:\n")
        print(result["summary"])

    except Exception as error:
        print("\nTEST FAILED")
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
