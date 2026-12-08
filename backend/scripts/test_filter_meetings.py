
from app.database import get_connection
from app.meeting_repository import filter_meetings_by_status

temporary_meeting_ids = []

try:
    # 1. Create temporary meetings with different statuses.
    connection = get_connection()
    cursor = connection.cursor()

    test_meetings = [
        ("Python Backend Testing", "completed"),
        ("Frontend Development", "processing"),
        ("Database Design", "completed"),
        ("API Integration", "failed")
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

    # 2. Retrieve completed meetings.
    print("\nFiltering meetings by status: completed")

    results = filter_meetings_by_status("completed")

    # 3. Display only temporary matching meetings.
    temporary_results = [
        meeting for meeting in results
        if meeting["id"] in temporary_meeting_ids
    ]

    print("\nFILTERED RESULTS:")

    for meeting in temporary_results:
        print(
            f"ID: {meeting['id']} | "
            f"Title: {meeting['title']} | "
            f"Status: {meeting['status']}"
        )

    # 4. Verify the result.
    if len(temporary_results) == 2 and all(
        meeting["status"] == "completed"
        for meeting in temporary_results
    ):
        print("\nSUCCESS: Status filter test passed!")
    else:
        print("\nERROR: Unexpected filter results.")

finally:
    # 5. Remove only temporary records.
    cleanup_connection = get_connection()
    cleanup_cursor = cleanup_connection.cursor()

    for meeting_id in temporary_meeting_ids:
        cleanup_cursor.execute(
            "DELETE FROM meetings WHERE id = ?",
            (meeting_id,)
        )

    cleanup_connection.commit()
    cleanup_connection.close()

    print("\nTemporary test records cleaned up.")
