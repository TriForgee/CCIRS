
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DATABASE_PATH = Path(__file__).resolve().parent.parent.parent / "ccirs.db"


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
    name = name.strip()
    student_id = student_id.strip()
    email = email.strip().lower()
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
    name = name.strip()
    email = email.strip().lower()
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


def get_user_by_email(email):
    email = email.strip().lower()
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM User WHERE LOWER(email) = ?",
            (email,)
        )

        return cursor.fetchone()

    finally:
        connection.close()


def get_user_by_id(user_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("SELECT * FROM User WHERE id = ?", (user_id,))
        return cursor.fetchone()
    finally:
        connection.close()


def get_complaint_by_id(complaint_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT Complaint.id, Complaint.student_id, Complaint.category,
                   Complaint.description, Department.name,
                   Complaint.status, Complaint.created_at,
                   Complaint.updated_at, User.student_id
            FROM Complaint
            JOIN User ON User.id = Complaint.student_id
            LEFT JOIN Department ON Department.id = Complaint.department
            WHERE Complaint.id = ?
            """,
            (complaint_id,)
        )

        return cursor.fetchone()

    finally:
        connection.close()


def list_complaints(
    student_id=None,
    category=None,
    status=None,
    department=None,
    search=None,
    sort="newest",
):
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
        conditions = []
        params = []

        if student_id is not None:
            conditions.append("Complaint.student_id = ?")
            params.append(student_id)

        if category is not None:
            conditions.append("Complaint.category = ?")
            params.append(category)

        if status is not None:
            conditions.append("Complaint.status = ?")
            params.append(status)

        if department is not None:
            conditions.append("Department.name = ?")
            params.append(department)

        if search is not None and search.strip():
            escaped_search = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            conditions.append("Complaint.description LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped_search}%")

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        sort_orders = {
            "newest": "Complaint.created_at DESC, Complaint.id DESC",
            "oldest": "Complaint.created_at ASC, Complaint.id ASC",
        }
        query += f" ORDER BY {sort_orders.get(sort, sort_orders['newest'])}"
        cursor.execute(query, tuple(params))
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
            if status not in ("Pending", "In Progress", "Resolved"):
                return False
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


def get_complaint_stats():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT category, COUNT(*) FROM Complaint GROUP BY category ORDER BY category"
        )
        category_counts = cursor.fetchall()

        cursor.execute(
            "SELECT status, COUNT(*) FROM Complaint GROUP BY status ORDER BY status"
        )
        status_counts = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) FROM Complaint")
        total = cursor.fetchone()[0]

        return {
            "total_complaints": total,
            "by_category": [
                {"category": category, "count": count}
                for category, count in category_counts
            ],
            "by_status": [
                {"status": status, "count": count}
                for status, count in status_counts
            ],
        }
    finally:
        connection.close()
