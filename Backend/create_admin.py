import sqlite3
from getpass import getpass

from app.database import create_admin
from app.core.security import hash_password

name = input("Admin name: ")
email = input("Admin email: ")
password = getpass("Admin password: ")

hashed_password = hash_password(password)

try:
    create_admin(name, email, hashed_password)
    print("Admin account created successfully!")

except sqlite3.IntegrityError:
    print("An account with this email already exists.")