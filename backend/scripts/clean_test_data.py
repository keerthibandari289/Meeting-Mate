
from app.database import get_connection


def clean_test_data():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "DELETE FROM action_items WHERE meeting_id = ?",
            (1,)
        )

        cursor.execute(
            "DELETE FROM decisions WHERE meeting_id = ?",
            (1,)
        )

        cursor.execute(
            "DELETE FROM follow_ups WHERE meeting_id = ?",
            (1,)
        )

        connection.commit()

        print("Duplicate test records removed successfully!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    clean_test_data()
