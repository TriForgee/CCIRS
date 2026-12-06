import os

from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("CCIRS_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("CCIRS_SECRET_KEY is not configured")

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("CCIRS_ACCESS_TOKEN_MINUTES", "30")
)

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CCIRS_CORS_ORIGINS",
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:5500,http://127.0.0.1:5500,"
        "http://localhost:5501,http://127.0.0.1:5501",
    ).split(",")
    if origin.strip()
]
