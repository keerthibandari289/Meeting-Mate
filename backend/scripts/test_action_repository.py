
from app.meeting_repository import (
    save_action_items,
    save_decisions,
    save_follow_ups
)

from app.database import get_connection

MEETING_ID = 1

SAMPLE_ACTIONS = [
    {
        "task": "Complete dashboard design",
        "assigned_to": "Bhumika",
        "deadline": "Wednesday",
        "status": "pending"
    },
    {
        "task": "Complete backend APIs",
        "assigned_to": "Rahul",
        "deadline": "Thursday",
        "status": "pending"
    },
    {
        "task": "Complete AI integration",
        "assigned_to": "Keerthi",
        "deadline": "Friday",
        "status": "pending"
    }
]

SAMPLE_DECISIONS = [
    {
        "decision": "Use React for frontend, Python for backend, and SQLite for database"
    }
]

SAMPLE_FOLLOW_UPS = [
    {
        "description": "Review everyone's project progress",
        "follow_up_date": "Next Monday"
    }
]


def test_action_repository():

    save_action_items(MEETING_ID, SAMPLE_ACTIONS)

    save_decisions(MEETING_ID, SAMPLE_DECISIONS)

    save_follow_ups(MEETING_ID, SAMPLE_FOLLOW_UPS)

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM action_items WHERE meeting_id = ?",
            (MEETING_ID,)
        )
        actions = cursor.fetchall()

        cursor.execute(
            "SELECT * FROM decisions WHERE meeting_id = ?",
            (MEETING_ID,)
        )
        decisions = cursor.fetchall()

        cursor.execute(
            "SELECT * FROM follow_ups WHERE meeting_id = ?",
            (MEETING_ID,)
        )
        follow_ups = cursor.fetchall()

        print("\nSAVED ACTION ITEMS:")

        for item in actions:
            print(
                item["task"],
                "| Assigned to:", item["assigned_to"],
                "| Deadline:", item["deadline"],
                "| Status:", item["status"]
            )

        print("\nSAVED DECISIONS:")

        for item in decisions:
            print("-", item["decision"])

        print("\nSAVED FOLLOW-UPS:")

        for item in follow_ups:
            print(
                item["description"],
                "| Date:", item["follow_up_date"]
            )

        print("\nACTION REPOSITORY TEST SUCCESSFUL!")

    finally:
        connection.close()


if __name__ == "__main__":
    test_action_repository()
