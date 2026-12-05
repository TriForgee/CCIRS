import sqlite3
from getpass import getpass
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import create_admin, create_tables
from app.core.security import hash_password


def main() -> None:
    create_tables()

    name = input("Admin name: ")
    email = input("Admin email: ")
    password = getpass("Admin password: ")

    try:
        create_admin(name, email, hash_password(password))
        print("Admin account created successfully!")
    except sqlite3.IntegrityError:
        print("An account with this email already exists.")


if __name__ == "__main__":
    main()
