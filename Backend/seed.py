import os
import sqlite3

from dotenv import load_dotenv
from app.core.database import create_admin, create_tables, get_user_by_email
from app.core.security import hash_password

load_dotenv()


def main():
    create_tables()
    name = os.getenv("CCIRS_ADMIN_NAME", "CCIRS Administrator")
    email = os.getenv("CCIRS_ADMIN_EMAIL")
    password = os.getenv("CCIRS_ADMIN_PASSWORD")
    department = os.getenv("CCIRS_ADMIN_DEPARTMENT", "Administration")

    if not email or not password:
        print("Set CCIRS_ADMIN_EMAIL and CCIRS_ADMIN_PASSWORD before running seed.py.")
        return
    if get_user_by_email(email):
        print("Seed admin account already exists.")
        return

    try:
        create_admin(name, email, hash_password(password), department)
        print("Seed admin account created.")
    except sqlite3.IntegrityError:
        print("Seed admin account could not be created.")


if __name__ == "__main__":
    main()
