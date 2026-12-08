
from app.database import get_connection

def check_tables():
    connection = get_connection()

    cursor = connection.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
    """)

    tables = cursor.fetchall()

    print("DATABASE TABLES:")
    for table in tables:
        print("-", table["name"])

    print("\nTotal tables:", len(tables))

    connection.close()


if __name__ == "__main__":
    check_tables()
