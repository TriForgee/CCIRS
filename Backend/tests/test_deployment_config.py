import pytest

from app.core import config, database


class RecordingCursor:
    def __init__(self):
        self.query = None
        self.parameters = None

    def execute(self, query, parameters):
        self.query = query
        self.parameters = parameters


def test_postgres_adapter_converts_qmarks_and_quotes_reserved_user_table():
    raw_cursor = RecordingCursor()
    cursor = database._CursorAdapter(raw_cursor, is_postgres=True)

    cursor.execute("SELECT * FROM User WHERE email = ?", ("student@example.com",))

    assert raw_cursor.query == 'SELECT * FROM "User" WHERE email = %s'
    assert raw_cursor.parameters == ("student@example.com",)

    cursor.execute('INSERT INTO "User" (email) VALUES (?)', ("student@example.com",))
    assert raw_cursor.query == 'INSERT INTO "User" (email) VALUES (%s)'


def test_postgres_schema_uses_portable_ids_and_quoted_user_table(monkeypatch):
    class RecordingConnection:
        def __init__(self):
            self.statements = []

        def cursor(self):
            return self

        def execute(self, query, parameters=()):
            self.statements.append(query)
            return self

        def executemany(self, query, parameter_rows):
            self.statements.append(query)
            return self

        def fetchall(self):
            return []

        def commit(self):
            pass

        def close(self):
            pass

    raw = RecordingConnection()
    monkeypatch.setattr(
        database,
        "get_connection",
        lambda: database._ConnectionAdapter(raw, is_postgres=True),
    )

    database.create_tables()

    schema = "\n".join(raw.statements)
    assert 'CREATE TABLE IF NOT EXISTS "User"' in schema
    assert "BIGSERIAL PRIMARY KEY" in schema
    assert "AUTOINCREMENT" not in schema
    assert "INSERT OR IGNORE" not in schema


def test_postgres_url_variants_are_normalized(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@host/db")
    assert database._normalized_database_url() == "postgresql://user:pass@host/db"

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@host/db")
    assert database._normalized_database_url() == "postgresql://user:pass@host/db"


def test_production_requires_secret_and_postgres(monkeypatch):
    monkeypatch.setenv("CCIRS_ENV", "production")
    monkeypatch.delenv("CCIRS_SECRET_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "")

    with pytest.raises(RuntimeError, match="CCIRS_SECRET_KEY"):
        config.validate_runtime_configuration()

    placeholder = "replace-with-a-long-random-secret"
    monkeypatch.setenv("CCIRS_SECRET_KEY", placeholder)
    monkeypatch.setattr(config, "SECRET_KEY", placeholder)
    with pytest.raises(RuntimeError, match="CCIRS_SECRET_KEY"):
        config.validate_runtime_configuration()

    secret = "a" * 48
    monkeypatch.setenv("CCIRS_SECRET_KEY", secret)
    monkeypatch.setattr(config, "SECRET_KEY", secret)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        config.validate_runtime_configuration()

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host/db")
    config.validate_runtime_configuration()


def test_sqlite_remains_the_default_when_database_url_is_blank(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("CCIRS_DATABASE_URL", "")
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")

    connection = database.get_connection()
    try:
        assert connection.is_postgres is False
        assert connection.execute("SELECT 1").fetchone() == (1,)
    finally:
        connection.close()


def test_legacy_sqlite_url_selects_its_configured_path(monkeypatch, tmp_path):
    database_path = tmp_path / "legacy.db"
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("CCIRS_DATABASE_URL", f"sqlite:///{database_path}")

    connection = database.get_connection()
    try:
        assert connection.is_postgres is False
        assert connection.execute("SELECT 1").fetchone() == (1,)
    finally:
        connection.close()

    assert database_path.exists()
