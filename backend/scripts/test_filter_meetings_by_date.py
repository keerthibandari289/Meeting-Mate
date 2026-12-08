from app.database import get_connection
from app.meeting_repository import filter_meetings_by_date


def run_test():
    temporary_meeting_ids = []

    try:
        # 1. Create temporary meetings on different dates.
        connection = get_connection()
        cursor = connection.cursor()

        test_meetings = [
            ("November Planning", "2026-11-15 09:30:00", "completed"),
            ("Early December Sync", "2026-12-01 10:00:00", "completed"),
            ("Mid December Review", "2026-12-10 14:45:00", "processing"),
            ("Late December Retro", "2026-12-20 18:15:00", "completed"),
        ]

        for title, meeting_date, status in test_meetings:
            cursor.execute(
                """
                INSERT INTO meetings (title, meeting_date, status)
                VALUES (?, ?, ?)
                """,
                (title, meeting_date, status),
            )
            temporary_meeting_ids.append(cursor.lastrowid)

        connection.commit()
        connection.close()

        print("Temporary dated meetings created successfully.")

        # 2. Test date range filter (start_date and end_date).
        range_results = [
            m
            for m in filter_meetings_by_date("2026-12-01", "2026-12-15")
            if m["id"] in temporary_meeting_ids
        ]
        assert [m["title"] for m in range_results] == [
            "Mid December Review",
            "Early December Sync",
        ], f"Unexpected range results: {range_results}"

        # 3. Test start_date only.
        from_results = [
            m
            for m in filter_meetings_by_date(start_date="2026-12-10")
            if m["id"] in temporary_meeting_ids
        ]
        assert [m["title"] for m in from_results] == [
            "Late December Retro",
            "Mid December Review",
        ], f"Unexpected start_date results: {from_results}"

        # 4. Test end_date only.
        until_results = [
            m
            for m in filter_meetings_by_date(end_date="2026-12-01")
            if m["id"] in temporary_meeting_ids
        ]
        assert [m["title"] for m in until_results] == [
            "Early December Sync",
            "November Planning",
        ], f"Unexpected end_date results: {until_results}"

        # 5. Test invalid inputs.
        for bad_call in (
            lambda: filter_meetings_by_date(),
            lambda: filter_meetings_by_date("not-a-date"),
            lambda: filter_meetings_by_date("2026-12-15", "2026-12-01"),
        ):
            try:
                bad_call()
                raise AssertionError("Expected ValueError for invalid date filter.")
            except ValueError:
                pass

        print("\nFILTERED RANGE RESULTS (2026-12-01 to 2026-12-15):")
        for meeting in range_results:
            print(
                f"ID: {meeting['id']} | "
                f"Title: {meeting['title']} | "
                f"Date: {meeting['meeting_date']}"
            )

        print("\nSUCCESS: Date filter test passed!")

    finally:
        # 6. Remove only temporary test records.
        cleanup_connection = get_connection()
        cleanup_cursor = cleanup_connection.cursor()

        for meeting_id in temporary_meeting_ids:
            cleanup_cursor.execute(
                "DELETE FROM meetings WHERE id = ?",
                (meeting_id,),
            )

        cleanup_connection.commit()
        cleanup_connection.close()

        print("\nTemporary test records cleaned up.")


if __name__ == "__main__":
    run_test()
