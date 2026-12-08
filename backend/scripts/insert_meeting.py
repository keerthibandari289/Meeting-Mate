
from app.database import get_connection


def insert_meeting():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Insert a sample meeting
        cursor.execute("""
            INSERT INTO meetings (title, status)
            VALUES (?, ?)
        """, (
            "Meeting Mate Project Discussion",
            "completed"
        ))

        # Get the automatically generated meeting ID
        meeting_id = cursor.lastrowid

        connection.commit()

        print("MEETING INSERTED SUCCESSFULLY!")
        print("Meeting ID:", meeting_id)

        # Retrieve the inserted meeting
        cursor.execute("""
            SELECT * FROM meetings
            WHERE id = ?
        """, (meeting_id,))

        meeting = cursor.fetchone()

        print("\nSAVED MEETING DETAILS:")
        print("ID:", meeting["id"])
        print("Title:", meeting["title"])
        print("Status:", meeting["status"])
        print("Meeting Date:", meeting["meeting_date"])

    except Exception as error:
        connection.rollback()
        print("Failed to insert meeting:", error)
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    insert_meeting()
