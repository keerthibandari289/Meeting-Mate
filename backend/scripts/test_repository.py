
from app.meeting_repository import save_transcript, save_summary
from app.database import get_connection

MEETING_ID = 1

ORIGINAL_TRANSCRIPT = """
Manager: We need to complete the Meeting Mate dashboard.
Bhumika: I will complete it by Wednesday.
"""

TRANSLATED_TRANSCRIPT = """
మేనేజర్: మనం Meeting Mate డాష్‌బోర్డ్‌ను పూర్తి చేయాలి.
భూమిక: నేను బుధవారం నాటికి పూర్తి చేస్తాను.
"""

ORIGINAL_SUMMARY = """
The team discussed the Meeting Mate dashboard.
Bhumika will complete the dashboard by Wednesday.
"""

TRANSLATED_SUMMARY = """
బృందం Meeting Mate డాష్‌బోర్డ్ గురించి చర్చించింది.
భూమిక బుధవారం నాటికి డాష్‌బోర్డ్‌ను పూర్తి చేస్తుంది.
"""

TARGET_LANGUAGE = "te"


def test_repository():
    save_transcript(
        MEETING_ID,
        ORIGINAL_TRANSCRIPT,
        TRANSLATED_TRANSCRIPT,
        TARGET_LANGUAGE
    )

    save_summary(
        MEETING_ID,
        ORIGINAL_SUMMARY,
        TRANSLATED_SUMMARY,
        TARGET_LANGUAGE
    )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM transcripts WHERE meeting_id = ?",
            (MEETING_ID,)
        )
        transcript = cursor.fetchone()

        cursor.execute(
            "SELECT * FROM summaries WHERE meeting_id = ?",
            (MEETING_ID,)
        )
        summary = cursor.fetchone()

        print("\nSAVED TRANSCRIPT:")
        print(transcript["original_transcript"])
        print(transcript["translated_transcript"])

        print("\nSAVED SUMMARY:")
        print(summary["original_summary"])
        print(summary["translated_summary"])

        print("\nDATABASE TEST SUCCESSFUL!")

    finally:
        connection.close()


if __name__ == "__main__":
    test_repository()
