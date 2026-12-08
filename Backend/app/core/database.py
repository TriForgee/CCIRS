
import hashlib
from multiprocessing.dummy import connection
import sqlite3
import os
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("CCIRS_DATABASE_URL", "")
if DATABASE_URL.startswith("sqlite:///"):
    configured_path = DATABASE_URL.removeprefix("sqlite:///")
    DATABASE_PATH = Path(configured_path).expanduser()
else:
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
            department TEXT,
            created_at TEXT
        )
    """)
    user_columns = {row[1] for row in cursor.execute("PRAGMA table_info(User)").fetchall()}
    if "department" not in user_columns:
        cursor.execute("ALTER TABLE User ADD COLUMN department TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS OrganizationCode (
            code_hash TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            used_at TEXT,
            used_by INTEGER,
            FOREIGN KEY (used_by) REFERENCES User(id)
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
    # Revoked tokens table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS RevokedToken (
            jti TEXT PRIMARY KEY,
            expires_at TEXT NOT NULL,
            revoked_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_revoked_token_expiry
        ON RevokedToken(expires_at)
    """)
    connection.commit()
    connection.close()

def add_complaint(student_id, category, description):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO Complaint (
                student_id,
                category,
                description,
                created_at,
                updated_at
            )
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
   

def create_user(name, student_id, email, hashed_password, department=None):
    name = name.strip()
    student_id = str(student_id).strip()
    email = email.strip().lower()

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (
                name,
                student_id,
                email,
                hashed_password,
                role,
                department,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                student_id,
                email,
                hashed_password,
                "student",
                department,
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

def create_admin(name, email, hashed_password, department=None):
    name = name.strip()
    email = email.strip().lower()
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role, department)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, email, hashed_password, "admin", department)
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def create_organization_code(code):
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    connection = get_connection()

    try:
        connection.execute(
            "INSERT INTO OrganizationCode (code_hash, created_at) VALUES (?, ?)",
            (code_hash, datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def register_admin_with_organization_code(name, email, hashed_password, code, department=None):
    name = name.strip()
    email = email.strip().lower()
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()
        cursor.execute(
            "SELECT used_at FROM OrganizationCode WHERE code_hash = ?",
            (code_hash,),
        )
        code_row = cursor.fetchone()
        if code_row is None or code_row[0] is not None:
            connection.rollback()
            return False

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role, department)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, email, hashed_password, "admin", department),
        )
        admin_id = cursor.lastrowid
        cursor.execute(
            """
            UPDATE OrganizationCode
            SET used_at = ?, used_by = ?
            WHERE code_hash = ? AND used_at IS NULL
            """,
            (datetime.now(timezone.utc).isoformat(), admin_id, code_hash),
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return False

        connection.commit()
        return True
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


def update_student_complaint(complaint_id, student_id, category=None, description=None):
    """Update editable fields only when this complaint belongs to the student."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        updates = []
        params = []
        if category is not None:
            updates.append("category = ?")
            params.append(category)
        if description is not None:
            updates.append("description = ?")
            params.append(description)
        if not updates:
            return False
        updates.append("updated_at = ?")
        params.append(datetime.now(timezone.utc).isoformat())
        params.extend([complaint_id, student_id])
        cursor.execute(
            f"UPDATE Complaint SET {', '.join(updates)} WHERE id = ? AND student_id = ?",
            tuple(params),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_student_complaint(complaint_id, student_id):
    """Delete a complaint only when it belongs to the requesting student."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM Complaint WHERE id = ? AND student_id = ?",
            (complaint_id, student_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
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

def revoke_token(jti: str, expires_at: int):
    if not jti:
        raise ValueError("Token ID is required")

    expiry_datetime = datetime.fromtimestamp(
        expires_at, tz=timezone.utc
    ).isoformat()

    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT OR REPLACE INTO RevokedToken
            (jti, expires_at, revoked_at)
            VALUES (?, ?, ?)
            """,
            (
                jti,
                expiry_datetime,
                datetime.now(timezone.utc).isoformat()
            )
        )
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def is_token_revoked(jti: str) -> bool:
    if not jti:
        return False

    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT 1 FROM RevokedToken WHERE jti = ?",
            (jti,)
        )
        return cursor.fetchone() is not None

    finally:
        connection.close()


def cleanup_expired_revoked_tokens():
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute("""
            DELETE FROM RevokedToken
            WHERE julianday(expires_at) <= julianday('now')
        """)
        deleted_count = cursor.rowcount
        connection.commit()
        return deleted_count

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()