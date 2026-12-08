
from app.database import get_connection
from app.meeting_repository import search_meetings

temporary_meeting_ids = []

try:
    # 1. Create temporary meetings.
    connection = get_connection()
    cursor = connection.cursor()

    test_meetings = [
        ("Python Backend Development", "completed"),
        ("Frontend Development Discussion", "completed"),
        ("Database Design Review", "completed")
    ]

    for title, status in test_meetings:
        cursor.execute(
            """
            INSERT INTO meetings (title, status)
            VALUES (?, ?)
            """,
            (title, status)
        )

        temporary_meeting_ids.append(cursor.lastrowid)

    connection.commit()
    connection.close()

    print("Temporary meetings created successfully.")

    # 2. Search for meetings containing Development.
    print("\nSearching for: Development")

    results = search_meetings("Development")

    # 3. Display matching results.
    print("\nSEARCH RESULTS:")

    for meeting in results:
        if meeting["id"] in temporary_meeting_ids:
            print(
                f"ID: {meeting['id']} | "
                f"Title: {meeting['title']} | "
                f"Status: {meeting['status']}"
            )

    # 4. Verify the search results.
    matching_ids = {
        meeting["id"]
        for meeting in results
        if meeting["id"] in temporary_meeting_ids
    }

    if len(matching_ids) == 2:
        print("\nSUCCESS: Meeting search test passed!")
    else:
        print("\nERROR: Unexpected search results.")

finally:
    # 5. Delete only temporary test meetings.
    cleanup_connection = get_connection()
    cleanup_cursor = cleanup_connection.cursor()

    for meeting_id in temporary_meeting_ids:
        cleanup_cursor.execute(
            "DELETE FROM transcripts WHERE meeting_id = ?",
            (meeting_id,)
        )
        cleanup_cursor.execute(
            "DELETE FROM summaries WHERE meeting_id = ?",
            (meeting_id,)
        )
        cleanup_cursor.execute(
            "DELETE FROM action_items WHERE meeting_id = ?",
            (meeting_id,)
        )
        cleanup_cursor.execute(
            "DELETE FROM decisions WHERE meeting_id = ?",
            (meeting_id,)
        )
        cleanup_cursor.execute(
            "DELETE FROM follow_ups WHERE meeting_id = ?",
            (meeting_id,)
        )
        cleanup_cursor.execute(
            "DELETE FROM meetings WHERE id = ?",
            (meeting_id,)
        )

    cleanup_connection.commit()
    cleanup_connection.close()

    print("\nTemporary test records cleaned up.")
