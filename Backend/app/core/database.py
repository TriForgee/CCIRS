
import hashlib
import os
import re
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

try:
    import psycopg
except ImportError:  # SQLite development mode does not require the PostgreSQL driver.
    psycopg = None

try:
    from psycopg_pool import ConnectionPool
except ImportError:  # Direct PostgreSQL connections still work without the pool extra.
    ConnectionPool = None

DATABASE_INTEGRITY_ERRORS = (sqlite3.IntegrityError,)
if psycopg is not None:
    DATABASE_INTEGRITY_ERRORS += (psycopg.IntegrityError,)

DATABASE_PATH = Path(__file__).resolve().parent.parent.parent / "ccirs.db"
_POSTGRES_POOL = None


class _CursorAdapter:
    """Keep qmark placeholders consistent across SQLite and psycopg."""

    def __init__(self, cursor, is_postgres):
        self._cursor = cursor
        self._is_postgres = is_postgres

    def execute(self, query, parameters=()):
        if self._is_postgres:
            query = _prepare_postgres_query(query)
        self._cursor.execute(query, parameters)
        return self

    def executemany(self, query, parameter_rows):
        if self._is_postgres:
            query = _prepare_postgres_query(query)
        self._cursor.executemany(query, parameter_rows)
        return self

    def __getattr__(self, name):
        return getattr(self._cursor, name)


class _ConnectionAdapter:
    def __init__(self, connection, is_postgres, pool=None):
        self._connection = connection
        self.is_postgres = is_postgres
        self._pool = pool

    def cursor(self):
        return _CursorAdapter(self._connection.cursor(), self.is_postgres)

    def execute(self, query, parameters=()):
        if self.is_postgres:
            query = _prepare_postgres_query(query)
            if query.strip().upper() == "BEGIN IMMEDIATE":
                query = "BEGIN"
        cursor = self._connection.execute(query, parameters)
        return _CursorAdapter(cursor, self.is_postgres)

    def execute_raw(self, query, parameters=()):
        """Run dialect-specific SQL when a migration needs PostgreSQL features."""
        return _CursorAdapter(
            self._connection.execute(query, parameters),
            self.is_postgres,
        )

    def close(self):
        if self._pool is not None:
            self._pool.putconn(self._connection)
        else:
            self._connection.close()

    def __getattr__(self, name):
        return getattr(self._connection, name)


def _prepare_postgres_query(query):
    # The application uses the SQLite table name `User`; quote it for PostgreSQL,
    # where USER is a reserved keyword. All query parameters use qmark notation.
    query = re.sub(
        r"(?<![\"'])\bUser\b(?![\"'])",
        '"User"',
        query,
        flags=re.IGNORECASE,
    )
    return query.replace("?", "%s")


def get_connection():
    database_url = _normalized_database_url()
    if database_url:
        if psycopg is None:
            raise RuntimeError("Install the psycopg[binary] dependency to use PostgreSQL")
        if _POSTGRES_POOL is not None:
            return _ConnectionAdapter(_POSTGRES_POOL.getconn(), True, _POSTGRES_POOL)
        return _ConnectionAdapter(psycopg.connect(database_url), is_postgres=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return _ConnectionAdapter(connection, is_postgres=False)


def _normalized_database_url():
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith("postgres://"):
        return "postgresql://" + database_url[len("postgres://"):]
    if database_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + database_url[len("postgresql+psycopg://"):]
    if database_url and not database_url.startswith("postgresql://"):
        raise ValueError("DATABASE_URL must use PostgreSQL or be unset for SQLite")
    return database_url


def initialize_connection_pool():
    """Open a bounded PostgreSQL pool for the API process; no-op for SQLite."""
    global _POSTGRES_POOL
    database_url = _normalized_database_url()
    if not database_url or _POSTGRES_POOL is not None:
        return
    if ConnectionPool is None:
        raise RuntimeError("Install psycopg[binary,pool] to use PostgreSQL connection pooling")
    max_size = int(os.getenv("CCIRS_DB_POOL_SIZE", "50"))
    if not 1 <= max_size <= 100:
        raise RuntimeError("CCIRS_DB_POOL_SIZE must be between 1 and 100")
    _POSTGRES_POOL = ConnectionPool(
        conninfo=database_url,
        min_size=1,
        max_size=max_size,
        timeout=10,
        open=False,
    )
    _POSTGRES_POOL.open(wait=True)


def close_connection_pool():
    """Close the application pool after the server stops accepting requests."""
    global _POSTGRES_POOL
    if _POSTGRES_POOL is not None:
        _POSTGRES_POOL.close()
        _POSTGRES_POOL = None


def create_tables():
    connection = get_connection()
    cursor = connection.cursor()
    primary_key = (
        "BIGSERIAL PRIMARY KEY"
        if connection.is_postgres
        else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )
    reference_id = "BIGINT" if connection.is_postgres else "INTEGER"

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS User (
            id {primary_key},
            name TEXT NOT NULL,
            student_id TEXT UNIQUE,
            email TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT
        )
    """)

    if connection.is_postgres:
        cursor.execute(
            "ALTER TABLE User ADD COLUMN IF NOT EXISTS profile_department TEXT"
        )
    else:
        user_columns = {
            row[1] for row in cursor.execute("PRAGMA table_info(User)").fetchall()
        }
        if "profile_department" not in user_columns:
            cursor.execute("ALTER TABLE User ADD COLUMN profile_department TEXT")

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS OrganizationCode (
            code_hash TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            used_at TEXT,
            used_by {reference_id},
            FOREIGN KEY (used_by) REFERENCES User(id)
        )
    """)

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS Department (
            id {primary_key},
            name TEXT UNIQUE NOT NULL
        )
    """)

    cursor.executemany(
        "INSERT INTO Department (name) VALUES (?) ON CONFLICT(name) DO NOTHING",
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
        "INSERT INTO Category (name) VALUES (?) ON CONFLICT(name) DO NOTHING",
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

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS Complaint (
            id {primary_key},
            student_id {reference_id} NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            department {reference_id},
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
            RETURNING id
            """,
            (
                student_id,
                category,
                description,
                datetime.now(timezone.utc).isoformat(),
                datetime.now(timezone.utc).isoformat(),
            )
        )

        complaint_id = cursor.fetchone()[0]
        connection.commit()
        return complaint_id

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
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (
                name, student_id, email, hashed_password, role, profile_department
            )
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


def create_admin(name, email, hashed_password, department=None):
    name = name.strip()
    email = email.strip().lower()
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role, profile_department)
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


def register_admin_with_organization_code(
    name, email, hashed_password, code, department=None
):
    name = name.strip()
    email = email.strip().lower()
    code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.cursor()
        lock_clause = " FOR UPDATE" if connection.is_postgres else ""
        cursor.execute(
            "SELECT used_at FROM OrganizationCode WHERE code_hash = ?" + lock_clause,
            (code_hash,),
        )
        code_row = cursor.fetchone()
        if code_row is None or code_row[0] is not None:
            connection.rollback()
            return False

        cursor.execute(
            """
            INSERT INTO User (name, email, hashed_password, role, profile_department)
            VALUES (?, ?, ?, ?, ?)
            RETURNING id
            """,
            (name, email, hashed_password, "admin", department),
        )
        admin_id = cursor.fetchone()[0]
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
