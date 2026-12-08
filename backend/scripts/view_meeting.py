from app.database import get_connection

MEETING_ID = 2

def view_meeting():
    connection = get_connection()
    cursor = connection.cursor()

    tables = [
        "meetings",
        "transcripts",
        "summaries",
        "action_items",
        "decisions",
        "follow_ups"
    ]

    for table in tables:
        cursor.execute(
            f"SELECT * FROM {table} WHERE "
            + ("id = ?" if table == "meetings" else "meeting_id = ?"),
            (MEETING_ID,)
        )

        records = cursor.fetchall()

        print(f"\n{table.upper()}:")
        for record in records:
            print(dict(record))

    connection.close()


if __name__ == "__main__":
    view_meeting()