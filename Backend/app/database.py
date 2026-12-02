
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DATABASE_PATH = Path(__file__).resolve().parent.parent / "ccirs.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS User (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE,
            email TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Department (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    cursor.executemany(
        "INSERT OR IGNORE INTO Department (name) VALUES (?)",
        [
            ("Maintenance",),
            ("Administration",),
            ("Transport",),
            ("IT Services",),
            ("Student Affairs",),
        ],
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Category (
            name TEXT PRIMARY KEY
        )
    """)

    # Initialize the allowed complaint categories
    cursor.executemany(
        "INSERT OR IGNORE INTO Category (name) VALUES (?)",
        [
            ("IT_Network",),
            ("Electrical",),
            ("Plumbing_Water",),
            ("Classroom_Equipment",),
            ("Facilities_Infrastructure",),
            ("Cleanliness_Sanitation",),
            ("Safety_Security",),
            ("Transport",)
        ]
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Complaint (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            department INTEGER,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (student_id) REFERENCES User(id),
            FOREIGN KEY (category) REFERENCES Category(name),
            FOREIGN KEY (department) REFERENCES Department(id)
        )
    """)

    connection.commit()
    connection.close()


def add_complaint(student_id, category, description):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO Complaint (student_id, category, description, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                student_id,
                category,
                description,
                datetime.now(timezone.utc).isoformat(),
                datetime.now(timezone.utc).isoformat(),
            )
        )

        connection.commit()
        return cursor.lastrowid

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def create_user(name, student_id, email, hashed_password):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (name, student_id, email, hashed_password, role)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, student_id, email, hashed_password, "student")
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def create_admin(name, email, hashed_password):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role)
            VALUES (?, ?, ?, ?)
            """,
            (name, email, hashed_password, "admin")
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def update_complaint_details(complaint_id, student_id, category, description):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE Complaint
            SET category = ?, description = ?, updated_at = ?
            WHERE id = ? AND student_id = ? AND status = 'Pending'
            """,
            (
                category,
                description,
                datetime.now(timezone.utc).isoformat(),
                complaint_id,
                student_id,
            ),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def delete_pending_complaint(complaint_id, student_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            DELETE FROM Complaint
            WHERE id = ? AND student_id = ? AND status = 'Pending'
            """,
            (complaint_id, student_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def get_user_by_email(email):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM User WHERE email = ?",
            (email,)
        )

        return cursor.fetchone()

    finally:
        connection.close()


def get_complaint_by_id(complaint_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT id, student_id, category, description,
                   department, status, created_at, updated_at
            FROM Complaint
            WHERE id = ?
            """,
            (complaint_id,)
        )

        return cursor.fetchone()

    finally:
        connection.close()


def list_complaints(student_id=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        query = """
            SELECT
                Complaint.id,
                Complaint.student_id,
                User.student_id,
                Complaint.category,
                Complaint.description,
                Complaint.created_at,
                Department.name,
                Complaint.status,
                Complaint.updated_at
            FROM Complaint
            JOIN User ON User.id = Complaint.student_id
            LEFT JOIN Department ON Department.id = Complaint.department
        """
        params = ()

        if student_id is not None:
            query += " WHERE Complaint.student_id = ?"
            params = (student_id,)

        query += " ORDER BY Complaint.id DESC"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        connection.close()


def update_complaint(complaint_id, status=None, department=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        updates = []
        params = []

        if status is not None:
            updates.append("status = ?")
            params.append(status)

        if department is not None:
            cursor.execute("SELECT id FROM Department WHERE name = ?", (department,))
            department_row = cursor.fetchone()
            if department_row is None:
                return None
            updates.append("department = ?")
            params.append(department_row[0])

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now(timezone.utc).isoformat())
        params.append(complaint_id)

        cursor.execute(
            f"UPDATE Complaint SET {', '.join(updates)} WHERE id = ?",
            tuple(params),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()
