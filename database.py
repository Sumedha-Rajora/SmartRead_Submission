import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

# Store the database beside this file, not in an unpredictable current directory.
BASE_DIR = Path(__file__).resolve().parent
DATABASE_NAME = str(BASE_DIR / "smartread.db")


def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_session():
    connection = get_connection()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with database_session() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                book_title TEXT NOT NULL,
                book_author TEXT,
                book_image TEXT,
                status TEXT NOT NULL DEFAULT 'Want to Read'
                    CHECK(status IN (
                        'Want to Read',
                        'Currently Reading',
                        'Completed'
                    )),
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                UNIQUE(user_id, book_title)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS saved_learning_paths (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                goal TEXT NOT NULL,
                level TEXT,
                study_hours INTEGER,
                path_data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)


def create_user(name, email, password):
    try:
        with database_session() as connection:
            connection.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, password),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def add_book(user_id, title, author="", image=""):
    try:
        with database_session() as connection:
            connection.execute("""
                INSERT INTO user_books
                    (user_id, book_title, book_author, book_image)
                VALUES (?, ?, ?, ?)
            """, (user_id, title, author, image))
        return True
    except sqlite3.IntegrityError:
        return False


def get_user_books(user_id):
    with database_session() as connection:
        return connection.execute("""
            SELECT * FROM user_books
            WHERE user_id = ?
            ORDER BY added_at DESC
        """, (user_id,)).fetchall()


def update_book_status(user_id, book_id, status):
    allowed_statuses = {
        "Want to Read", "Currently Reading", "Completed"
    }
    if status not in allowed_statuses:
        return False

    with database_session() as connection:
        cursor = connection.execute("""
            UPDATE user_books
            SET status = ?
            WHERE id = ? AND user_id = ?
        """, (status, book_id, user_id))
        return cursor.rowcount > 0


def delete_book(user_id, book_id):
    with database_session() as connection:
        cursor = connection.execute("""
            DELETE FROM user_books
            WHERE id = ? AND user_id = ?
        """, (book_id, user_id))
        return cursor.rowcount > 0


def save_learning_path(user_id, goal, level, study_hours, path_data):
    try:
        serialized_path = json.dumps(path_data, ensure_ascii=False)
        with database_session() as connection:
            connection.execute("""
                INSERT INTO saved_learning_paths
                    (user_id, goal, level, study_hours, path_data)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, goal, level, study_hours, serialized_path))
        return True
    except (sqlite3.Error, TypeError, ValueError):
        return False


def get_saved_learning_paths(user_id):
    with database_session() as connection:
        return connection.execute("""
            SELECT * FROM saved_learning_paths
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
        """, (user_id,)).fetchall()


def delete_learning_path(user_id, path_id):
    with database_session() as connection:
        cursor = connection.execute("""
            DELETE FROM saved_learning_paths
            WHERE id = ? AND user_id = ?
        """, (path_id, user_id))
        return cursor.rowcount > 0


if __name__ == "__main__":
    initialize_database()
    print("Database initialized successfully!")
