
from app.database import get_connection
from app.meeting_repository import delete_meeting

meeting_id = None

try:
    connection = get_connection()
    cursor = connection.cursor()

    # 1. Create a temporary meeting.
    cursor.execute(
        """
        INSERT INTO meetings (title, status)
        VALUES (?, ?)
        """,
        ("Temporary Deletion Test", "completed")
    )

    meeting_id = cursor.lastrowid

    # 2. Insert a temporary transcript.
    cursor.execute(
        """
        INSERT INTO transcripts
        (meeting_id, original_transcript, translated_transcript, language_code)
        VALUES (?, ?, ?, ?)
        """,
        (meeting_id, "Test transcript", "Test translation", "en")
    )

    # 3. Insert a temporary summary.
    cursor.execute(
        """
        INSERT INTO summaries
        (meeting_id, original_summary, translated_summary, language_code)
        VALUES (?, ?, ?, ?)
        """,
        (meeting_id, "Test summary", "Test translated summary", "en")
    )

    # 4. Insert a temporary action item.
    cursor.execute(
        """
        INSERT INTO action_items
        (meeting_id, task, assigned_to, deadline, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        (meeting_id, "Test task", "Bhumika", "2026-12-10", "pending")
    )

    # 5. Insert a temporary decision.
    cursor.execute(
        """
        INSERT INTO decisions (meeting_id, decision)
        VALUES (?, ?)
        """,
        (meeting_id, "Use Python for the backend")
    )

    # 6. Insert a temporary follow-up.
    cursor.execute(
        """
        INSERT INTO follow_ups
        (meeting_id, description, follow_up_date)
        VALUES (?, ?, ?)
        """,
        (meeting_id, "Review project progress", "2026-12-15")
    )

    connection.commit()
    connection.close()

    print("Temporary meeting and related records created.")

    # 7. Delete the temporary meeting.
    print("\nTesting meeting deletion...")
    delete_meeting(meeting_id)

    # 8. Verify deletion.
    connection = get_connection()
    cursor = connection.cursor()

    tables = {
        "meetings": "id",
        "transcripts": "meeting_id",
        "summaries": "meeting_id",
        "action_items": "meeting_id",
        "decisions": "meeting_id",
        "follow_ups": "meeting_id"
    }

    all_deleted = True

    for table, column in tables.items():
        cursor.execute(
            f"SELECT COUNT(*) FROM {table} WHERE {column} = ?",
            (meeting_id,)
        )

        count = cursor.fetchone()[0]
        print(f"{table}: {count} remaining records")

        if count != 0:
            all_deleted = False

    if all_deleted:
        print("\nSUCCESS: All meeting records were deleted!")
    else:
        print("\nERROR: Some related records still exist.")

    connection.close()

except Exception as error:
    print(f"\nTEST FAILED: {error}")

    raise

finally:
    try:
        connection.close()
    except (NameError, Exception):
        pass
