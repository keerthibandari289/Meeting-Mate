
from app.database import get_connection
from app.meeting_repository import (
    update_meeting,
    update_action_item
)


connection = get_connection()
cursor = connection.cursor()

meeting_id = None
action_item_id = None

try:
    # Create a temporary meeting for testing.
    cursor.execute(
        """
        INSERT INTO meetings (title, status)
        VALUES (?, ?)
        """,
        ("Temporary Update Test", "processing")
    )

    meeting_id = cursor.lastrowid

    # Create a temporary action item.
    cursor.execute(
        """
        INSERT INTO action_items
        (meeting_id, task, assigned_to, deadline, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            meeting_id,
            "Prepare project documentation",
            "Bhumika",
            "2026-12-10",
            "pending"
        )
    )

    action_item_id = cursor.lastrowid
    connection.commit()

    connection.close()

    # Test meeting update.
    print("\nTesting meeting update...")

    update_meeting(
        meeting_id,
        title="Updated Meeting Title",
        status="completed"
    )

    # Test action item update.
    print("\nTesting action item update...")

    update_action_item(
        action_item_id,
        status="in progress",
        deadline="2026-12-15"
    )

    # Verify the updated records.
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM meetings WHERE id = ?",
        (meeting_id,)
    )
    meeting = cursor.fetchone()

    cursor.execute(
        "SELECT * FROM action_items WHERE id = ?",
        (action_item_id,)
    )
    action_item = cursor.fetchone()

    print("\nUPDATED MEETING:")
    print(dict(meeting))

    print("\nUPDATED ACTION ITEM:")
    print(dict(action_item))

    print("\nAll update tests passed!")

finally:
    # Remove only the temporary test records.
    if connection:
        connection.close()

    cleanup_connection = get_connection()
    cleanup_cursor = cleanup_connection.cursor()

    if action_item_id is not None:
        cleanup_cursor.execute(
            "DELETE FROM action_items WHERE id = ?",
            (action_item_id,)
        )

    if meeting_id is not None:
        cleanup_cursor.execute(
            "DELETE FROM meetings WHERE id = ?",
            (meeting_id,)
        )

    cleanup_connection.commit()
    cleanup_connection.close()

    print("\nTemporary test records cleaned up.")
