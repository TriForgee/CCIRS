import secrets
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import create_organization_code, create_tables


def main():
    create_tables()
    code = secrets.token_urlsafe(32)
    create_organization_code(code)
    print(f"Organization registration code: {code}")


if __name__ == "__main__":
    main()
