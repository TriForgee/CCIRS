"""Startup checks for settings that matter in production deployments."""

import os

from core.config import CORS_ORIGINS, SECRET_KEY


DEVELOPMENT_SECRET = "development-only-secret-key-change-before-production-ccirs-2026"


def validate_runtime_configuration() -> None:
    """Fail early when a production deployment is missing essential settings."""
    environment = os.getenv("CCIRS_ENV", "development").strip().lower()
    if environment not in {"development", "test", "production"}:
        raise RuntimeError("CCIRS_ENV must be development, test, or production")
    if environment != "production":
        return

    configured_secret = os.getenv("CCIRS_SECRET_KEY", "")
    if (
        len(configured_secret) < 32
        or configured_secret in {
            DEVELOPMENT_SECRET,
            "replace-with-a-long-random-secret",
        }
        or configured_secret != SECRET_KEY
    ):
        raise RuntimeError(
            "Production requires CCIRS_SECRET_KEY to be a unique secret of at least 32 characters"
        )

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        raise RuntimeError("Production requires DATABASE_URL to point to PostgreSQL")
