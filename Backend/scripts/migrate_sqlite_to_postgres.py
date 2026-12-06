"""Copy an SQLite CCIRS database to an empty PostgreSQL database safely."""

import argparse
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core import database


TABLES = {
    "User": (
        "id", "name", "student_id", "email", "hashed_password", "role",
        "created_at", "profile_department",
    ),
    "OrganizationCode": ("code_hash", "created_at", "used_at", "used_by"),
    "Category": ("name",),
    "Complaint": (
        "id", "student_id", "category", "description", "department", "status",
        "created_at", "updated_at",
    ),
}


def read_source(source_path: Path):
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite source database does not exist: {source_path}")
    source = sqlite3.connect(source_path)
    try:
        integrity_result = source.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity_result != "ok":
            raise RuntimeError("SQLite database failed PRAGMA integrity_check")
        integrity_problem = source.execute("PRAGMA foreign_key_check").fetchone()
        if integrity_problem:
            raise RuntimeError("SQLite source has a foreign-key violation; repair it before migration")
        rows = {}
        for table, columns in TABLES.items():
            selected_columns = columns
            if table == "User":
                existing_columns = {
                    row[1] for row in source.execute('PRAGMA table_info("User")')
                }
                if "profile_department" not in existing_columns:
                    selected_columns = columns[:-1]
                    column_list = ", ".join(
                        f'"{column}"' for column in selected_columns
                    ) + ", NULL"
                else:
                    column_list = ", ".join(
                        f'"{column}"' for column in selected_columns
                    )
            else:
                column_list = ", ".join(f'"{column}"' for column in selected_columns)
            rows[table] = source.execute(
                f'SELECT {column_list} FROM "{table}"'
            ).fetchall()
        rows["Department"] = source.execute(
            'SELECT "id", "name" FROM "Department"'
        ).fetchall()
        return rows
    finally:
        source.close()


def require_empty_target(connection):
    cursor = connection.cursor()
    for table in ('"User"', "OrganizationCode", "Complaint"):
        row = cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        if row[0]:
            raise RuntimeError(
                "Target PostgreSQL must be empty of users, organization codes, and complaints"
            )


def copy_rows(connection, rows):
    cursor = connection.cursor()
    connection.execute("BEGIN IMMEDIATE")
    try:
        department_ids = {}
        for old_id, name in rows["Department"]:
            cursor.execute(
                "INSERT INTO Department (id, name) VALUES (?, ?) ON CONFLICT(name) DO NOTHING",
                (old_id, name),
            )
            cursor.execute("SELECT id FROM Department WHERE name = ?", (name,))
            department_ids[old_id] = cursor.fetchone()[0]

        for category_row in rows["Category"]:
            cursor.execute(
                "INSERT INTO Category (name) VALUES (?) ON CONFLICT(name) DO NOTHING",
                category_row,
            )

        cursor.executemany(
            'INSERT INTO "User" '
            '(id, name, student_id, email, hashed_password, role, created_at, profile_department) '
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows["User"],
        )
        cursor.executemany(
            "INSERT INTO OrganizationCode (code_hash, created_at, used_at, used_by) "
            "VALUES (?, ?, ?, ?)",
            rows["OrganizationCode"],
        )

        complaints = [
            (
                complaint_id,
                student_id,
                category,
                description,
                department_ids.get(department_id) if department_id is not None else None,
                status,
                created_at,
                updated_at,
            )
            for (
                complaint_id,
                student_id,
                category,
                description,
                department_id,
                status,
                created_at,
                updated_at,
            ) in rows["Complaint"]
        ]
        cursor.executemany(
            "INSERT INTO Complaint "
            "(id, student_id, category, description, department, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            complaints,
        )

        # Explicitly copied IDs can be ahead of PostgreSQL's generated sequences.
        if connection.is_postgres:
            for table in ('"User"', "Department", "Complaint"):
                connection.execute_raw(
                    "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                    f"GREATEST(COALESCE((SELECT MAX(id) FROM {table}), 1), 1), "
                    f"EXISTS (SELECT 1 FROM {table}))",
                    (table,),
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=database.DATABASE_PATH,
        help="SQLite database file to copy (default: Backend/ccirs.db)",
    )
    parser.add_argument(
        "--backup-file",
        type=Path,
        required=True,
        help="Non-empty, verified backup of the SQLite source database",
    )
    args = parser.parse_args()

    backup_file = args.backup_file.expanduser().resolve()
    if not backup_file.is_file() or backup_file.stat().st_size == 0:
        parser.error("--backup-file must point to a non-empty verified backup")
    database_url = database._normalized_database_url()
    if not database_url.startswith("postgresql://"):
        parser.error("Set DATABASE_URL to the target PostgreSQL connection string first")

    rows = read_source(args.source.expanduser().resolve())
    backup_rows = read_source(backup_file)
    if backup_rows != rows:
        parser.error("backup contents do not match the SQLite source database")
    database.initialize_connection_pool()
    try:
        database.create_tables()
        connection = database.get_connection()
        try:
            require_empty_target(connection)
            copy_rows(connection, rows)
        finally:
            connection.close()
    finally:
        database.close_connection_pool()

    copied = {table: len(table_rows) for table, table_rows in rows.items()}
    print("SQLite data copied to PostgreSQL:", copied)
    print("Keep the verified backup until the team confirms production data.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Migration stopped: {error}", file=sys.stderr)
        raise SystemExit(1)
