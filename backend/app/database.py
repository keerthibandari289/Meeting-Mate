
import sqlite3
from pathlib import Path

# Get the backend directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Create the database folder
DATABASE_DIR = BASE_DIR / "data"
DATABASE_DIR.mkdir(exist_ok=True)

# Define the database file path
DATABASE_PATH = DATABASE_DIR / "meeting_mate.db"


class DatabaseError(Exception):
    """Raised when an unexpected SQLite database error occurs."""


class ValidationError(ValueError):
    """Raised when repository input data fails validation."""


class NotFoundError(ValueError):
    """Raised when a requested database record does not exist."""


class DuplicateRecordError(ValueError):
    """Raised when inserting or updating creates a duplicate record."""


def get_connection():
    """Create and return a SQLite database connection."""

    connection = sqlite3.connect(DATABASE_PATH, timeout=10.0)

    # Return rows as dictionary-like objects
    connection.row_factory = sqlite3.Row

    # Enable foreign key constraints
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


if __name__ == "__main__":
    connection = get_connection()

    print("SQLite database connected successfully!")
    print(f"Database location: {DATABASE_PATH}")

    connection.close()
