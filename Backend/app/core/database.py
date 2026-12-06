
import hashlib
import sqlite3
import os
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
from app.core.constants import (
    CATEGORIES,
    DEPARTMENTS,
    LEGACY_CATEGORY_MAPPING,
    LEGACY_DEPARTMENT_MAPPING,
)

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
    try:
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
                created_at TEXT,
                admin_type TEXT,
                is_active INTEGER NOT NULL DEFAULT 1
            )
        """)
        user_columns = {
            row[1] for row in cursor.execute("PRAGMA table_info(User)").fetchall()
        }
        if "department" not in user_columns:
            cursor.execute("ALTER TABLE User ADD COLUMN department TEXT")
        if "created_at" not in user_columns:
            cursor.execute("ALTER TABLE User ADD COLUMN created_at TEXT")
        if "admin_type" not in user_columns:
            cursor.execute("ALTER TABLE User ADD COLUMN admin_type TEXT")
        if "is_active" not in user_columns:
            cursor.execute(
                "ALTER TABLE User ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1"
            )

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
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS Category (
                name TEXT PRIMARY KEY
            )
        """)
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

        cursor.executemany(
            "INSERT OR IGNORE INTO Department (name) VALUES (?)",
            [(name,) for name in DEPARTMENTS],
        )
        cursor.executemany(
            "INSERT OR IGNORE INTO Category (name) VALUES (?)",
            [(name,) for name in CATEGORIES],
        )

        department_ids = dict(
            cursor.execute("SELECT name, id FROM Department").fetchall()
        )
        for old_name, old_id in cursor.execute(
            "SELECT name, id FROM Department"
        ).fetchall():
            if old_name in DEPARTMENTS:
                continue
            new_name = LEGACY_DEPARTMENT_MAPPING.get(old_name, "Administration")
            cursor.execute(
                "UPDATE Complaint SET department = ? WHERE department = ?",
                (department_ids[new_name], old_id),
            )
            cursor.execute("DELETE FROM Department WHERE id = ?", (old_id,))

        category_names = [
            row[0] for row in cursor.execute("SELECT name FROM Category").fetchall()
        ]
        for old_name in category_names:
            if old_name in CATEGORIES:
                continue
            new_name = LEGACY_CATEGORY_MAPPING.get(old_name, "Other")
            cursor.execute(
                "UPDATE Complaint SET category = ? WHERE category = ?",
                (new_name, old_name),
            )
            cursor.execute("DELETE FROM Category WHERE name = ?", (old_name,))

        for old_name, new_name in LEGACY_DEPARTMENT_MAPPING.items():
            cursor.execute(
                "UPDATE User SET department = ? WHERE role = 'admin' AND department = ?",
                (new_name, old_name),
            )
        valid_departments = ", ".join("?" for _ in DEPARTMENTS)
        cursor.execute(
            "UPDATE User SET department = 'Administration' "
            "WHERE role = 'admin' AND admin_type IS NULL "
            "AND (department IS NULL OR department NOT IN (" + valid_departments + "))",
            DEPARTMENTS,
        )
        cursor.execute(
            "UPDATE User SET department = 'Administration' "
            "WHERE role = 'admin' AND admin_type = 'department' "
            "AND (department IS NULL OR department NOT IN (" + valid_departments + "))",
            DEPARTMENTS,
        )
        cursor.execute(
            "UPDATE User SET admin_type = 'department' "
            "WHERE role = 'admin' AND admin_type IS NULL"
        )
        cursor.execute(
            "UPDATE User SET department = NULL WHERE role = 'admin' AND admin_type = 'overall'"
        )
        cursor.execute("UPDATE User SET admin_type = NULL WHERE role != 'admin'")

        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_one_overall_admin
            ON User (admin_type)
            WHERE role = 'admin' AND admin_type = 'overall'
        """)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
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


def create_user(name, student_id, email, hashed_password, department=None):
    name = name.strip()
    student_id = student_id.strip()
    email = email.strip().lower()
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT id, role, is_active, name, student_id, department
            FROM User
            WHERE LOWER(email) = ?
            """,
            (email,),
        )
        existing_user = cursor.fetchone()
        if existing_user is not None:
            if existing_user[1] != "student" or existing_user[2]:
                raise sqlite3.IntegrityError("An account with this email already exists")
            if (
                existing_user[3] != name
                or existing_user[4] != student_id
                or existing_user[5] != department
            ):
                raise ValueError(
                    "Use the same name, student ID, and department to restore this account"
                )
            cursor.execute(
                """
                UPDATE User
                SET hashed_password = ?, is_active = 1
                WHERE id = ?
                """,
                (hashed_password, existing_user[0]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO User
                    (name, student_id, email, hashed_password, role, department)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, student_id, email, hashed_password, "student", department)
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def create_admin(
    name,
    email,
    hashed_password,
    department="Administration",
    admin_type="department",
):
    name = name.strip()
    email = email.strip().lower()
    if admin_type == "overall":
        department = None
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role, department, admin_type)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, email, hashed_password, "admin", department, admin_type)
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
    admin_type = "overall" if department == "All" else "department"
    if admin_type == "overall":
        department = None
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT id, role, department, admin_type, is_active
            FROM User
            WHERE LOWER(email) = ?
            """,
            (email,),
        )
        existing_user = cursor.fetchone()
        admin_id = None
        if existing_user is not None:
            if existing_user[4]:
                connection.rollback()
                return "account_exists"
            if (
                existing_user[1] != "admin"
                or existing_user[3] != admin_type
                or existing_user[2] != department
            ):
                connection.rollback()
                return "account_conflict"
            admin_id = existing_user[0]

        if admin_type == "overall":
            cursor.execute(
                """
                SELECT 1
                FROM User
                WHERE role = 'admin' AND admin_type = 'overall'
                    AND id != COALESCE(?, -1)
                LIMIT 1
                """,
                (admin_id,),
            )
            if cursor.fetchone() is not None:
                connection.rollback()
                return "overall_exists"

        cursor.execute(
            "SELECT used_at FROM OrganizationCode WHERE code_hash = ?",
            (code_hash,),
        )
        code_row = cursor.fetchone()
        if code_row is None or code_row[0] is not None:
            connection.rollback()
            return False

        if existing_user is not None:
            cursor.execute(
                """
                UPDATE User
                SET name = ?, hashed_password = ?, is_active = 1
                WHERE id = ?
                """,
                (name, hashed_password, admin_id),
            )
        else:
            cursor.execute(
                """
                INSERT INTO User (name, email, hashed_password, role, department, admin_type)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, email, hashed_password, "admin", department, admin_type),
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
            """
            SELECT id, name, student_id, email, hashed_password, role,
                   department, created_at, admin_type, is_active
            FROM User
            WHERE LOWER(email) = ?
            """,
            (email,),
        )

        return cursor.fetchone()

    finally:
        connection.close()


def get_user_by_id(user_id):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT id, name, student_id, email, hashed_password, role,
                   department, created_at, admin_type, is_active
            FROM User
            WHERE id = ?
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        connection.close()


def overall_admin_exists():
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT 1 FROM User "
            "WHERE role = 'admin' AND admin_type = 'overall' AND is_active = 1 "
            "LIMIT 1"
        )
        return cursor.fetchone() is not None
    finally:
        connection.close()


def deactivate_user(user_id):
    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE User SET is_active = 0 WHERE id = ? AND is_active = 1",
            (user_id,),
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


def update_complaint(
    complaint_id,
    status=None,
    department=None,
    department_is_set=False,
):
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

        if department_is_set and department is None:
            updates.append("department = NULL")
        elif department_is_set:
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


def get_complaint_stats(department=None):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        where_clause = ""
        params = ()
        if department is not None:
            where_clause = " WHERE Department.name = ?"
            params = (department,)
        from_clause = """
            FROM Complaint
            LEFT JOIN Department ON Department.id = Complaint.department
        """

        cursor.execute(
            "SELECT Complaint.category, COUNT(*) "
            + from_clause
            + where_clause
            + " GROUP BY Complaint.category ORDER BY Complaint.category",
            params,
        )
        category_counts = cursor.fetchall()

        cursor.execute(
            "SELECT Complaint.status, COUNT(*) "
            + from_clause
            + where_clause
            + " GROUP BY Complaint.status ORDER BY Complaint.status",
            params,
        )
        status_counts = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) " + from_clause + where_clause, params)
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
