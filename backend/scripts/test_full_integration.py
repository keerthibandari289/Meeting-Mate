
from pathlib import Path

from app.database import get_connection
from app.meeting_processor import process_meeting
from app.meeting_repository import save_complete_meeting


# Audio file used for testing
BASE_DIR = Path(__file__).resolve().parent.parent
AUDIO_FILE = BASE_DIR / "sample_meeting.wav"

# Selected language
TARGET_LANGUAGE = "te"


def test_full_integration():

    print("Starting complete Meeting Mate integration test...")

    if not AUDIO_FILE.exists():
        raise FileNotFoundError(
            f"Audio file not found: {AUDIO_FILE}"
        )

    try:
        # Step 1: Process the audio using AI
        result = process_meeting(
            str(AUDIO_FILE),
            TARGET_LANGUAGE
        )

        print("\nAI PROCESSING COMPLETED!")

        # Step 2: Create a meeting record
        connection = get_connection()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO meetings (title, status)
                VALUES (?, ?)
            """, (
                "Meeting Mate Integration Test",
                "completed"
            ))

            meeting_id = cursor.lastrowid
            connection.commit()

        finally:
            connection.close()

        print("Meeting ID:", meeting_id)

        # Step 3: Save all AI results into SQLite
        save_complete_meeting(
            meeting_id,
            result,
            TARGET_LANGUAGE
        )

        print("\nFULL INTEGRATION TEST SUCCESSFUL!")

    except Exception as error:
        print("\nFULL INTEGRATION TEST FAILED!")
        print(type(error).__name__, error)
        raise


if __name__ == "__main__":
    test_full_integration()
