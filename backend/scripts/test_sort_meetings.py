from app.database import get_connection
from app.meeting_repository import sort_meetings


def run_test():
    temporary_meeting_ids = []

    try:
        # 1. Create temporary meetings with distinct titles, meeting dates, and created_at timestamps.
        connection = get_connection()
        cursor = connection.cursor()

        test_meetings = [
            # (title, meeting_date, created_at, status)
            ("Charlie Sync", "2026-12-10 10:00:00", "2026-12-01 09:00:00", "completed"),
            ("alpha Planning", "2026-12-05 15:00:00", "2026-12-03 09:00:00", "completed"),
            ("Delta Retro", "2026-12-20 11:00:00", "2026-12-02 09:00:00", "processing"),
            ("Bravo Review", "2026-12-15 12:00:00", "2026-12-04 09:00:00", "failed"),
        ]

        for title, meeting_date, created_at, status in test_meetings:
            cursor.execute(
                """
                INSERT INTO meetings (title, meeting_date, created_at, status)
                VALUES (?, ?, ?, ?)
                """,
                (title, meeting_date, created_at, status),
            )
            temporary_meeting_ids.append(cursor.lastrowid)

        connection.commit()
        connection.close()

        print("Temporary meetings for sorting test created successfully.")

        def temp_titles(sort_by, order=None):
            rows = (
                sort_meetings(sort_by)
                if order is None
                else sort_meetings(sort_by, order=order)
            )
            return [
                row["title"]
                for row in rows
                if row["id"] in temporary_meeting_ids
            ]

        # 2. Test all 5 required sorting options.
        newest = temp_titles("newest_first")
        assert newest == [
            "Bravo Review",
            "alpha Planning",
            "Delta Retro",
            "Charlie Sync",
        ], f"Unexpected newest_first order: {newest}"

        oldest = temp_titles("oldest_first")
        assert oldest == [
            "Charlie Sync",
            "Delta Retro",
            "alpha Planning",
            "Bravo Review",
        ], f"Unexpected oldest_first order: {oldest}"

        title_asc = temp_titles("title_asc")
        assert title_asc == [
            "alpha Planning",
            "Bravo Review",
            "Charlie Sync",
            "Delta Retro",
        ], f"Unexpected title_asc order: {title_asc}"

        title_desc = temp_titles("title_desc")
        assert title_desc == [
            "Delta Retro",
            "Charlie Sync",
            "Bravo Review",
            "alpha Planning",
        ], f"Unexpected title_desc order: {title_desc}"

        by_meeting_date_desc = temp_titles("meeting_date")
        assert by_meeting_date_desc == [
            "Delta Retro",
            "Bravo Review",
            "Charlie Sync",
            "alpha Planning",
        ], f"Unexpected meeting_date order: {by_meeting_date_desc}"

        by_meeting_date_asc = temp_titles("meeting_date", order="asc")
        assert by_meeting_date_asc == [
            "alpha Planning",
            "Charlie Sync",
            "Bravo Review",
            "Delta Retro",
        ], f"Unexpected meeting_date asc order: {by_meeting_date_asc}"

        # 3. Verify invalid options raise ValueError.
        for bad_call in (
            lambda: sort_meetings("invalid_option"),
            lambda: sort_meetings(""),
            lambda: sort_meetings(None),
            lambda: sort_meetings("title_asc; DROP TABLE meetings"),
            lambda: sort_meetings("newest_first", order="asc"),
            lambda: sort_meetings("meeting_date", order="sideways"),
        ):
            try:
                bad_call()
                raise AssertionError("Expected ValueError for invalid sort option.")
            except ValueError:
                pass

        print("\nSORTED RESULTS:")
        print("newest_first :", newest)
        print("oldest_first :", oldest)
        print("title_asc    :", title_asc)
        print("title_desc   :", title_desc)
        print("meeting_date :", by_meeting_date_desc)

        print("\nSUCCESS: All 5 meeting sorting options passed!")

    finally:
        # 4. Clean up only temporary records.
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
