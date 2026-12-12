"""Tests for the Postgres account store's settings and failure handling (no database)."""

import pytest

from app.auth import routes
from app.auth.store import AuthStore
from app.auth.store_pg import PostgresAuthStore, auth_backend

DSN = "postgresql://postgres.ref:s3cr3t-pass@pooler.example.com:5432/postgres"


def test_auth_backend_defaults_to_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTH_BACKEND", raising=False)
    assert auth_backend(tmp_path / "missing.env") == "sqlite"


def test_auth_backend_reads_env_file_then_environment(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("AUTH_BACKEND=Postgres\n", encoding="utf-8")
    monkeypatch.setenv("AUTH_BACKEND", "sqlite")
    assert auth_backend(env) == "postgres"

    monkeypatch.setenv("AUTH_BACKEND", "postgres")
    assert auth_backend(tmp_path / "missing.env") == "postgres"


def test_a_misspelt_auth_backend_is_an_error_not_a_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTH_BACKEND", "postgress")
    with pytest.raises(ValueError):
        auth_backend(tmp_path / "missing.env")


def test_get_store_picks_postgres_only_when_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "auth_backend", lambda: "postgres")
    monkeypatch.setattr(
        routes, "PostgresAuthStore", lambda: PostgresAuthStore(DSN, connect_fn=None)
    )
    routes.get_store.cache_clear()
    try:
        assert isinstance(routes.get_store(), PostgresAuthStore)
        routes.get_store.cache_clear()
        monkeypatch.setattr(routes, "auth_backend", lambda: "sqlite")
        assert isinstance(routes.get_store(), AuthStore)
    finally:
        routes.get_store.cache_clear()


def test_a_connection_error_never_carries_the_connection_string():
    def refuse(dsn):
        raise OSError(f"could not connect to {dsn} (password s3cr3t-pass rejected)")

    store = PostgresAuthStore(DSN, connect_fn=refuse)

    with pytest.raises(RuntimeError) as caught:
        store.get_user_by_email("444100001@student.ksu.edu.sa")

    assert "s3cr3t-pass" not in str(caught.value)
    assert DSN not in str(caught.value)
    assert caught.value.__cause__ is None


def test_a_schema_name_is_checked_before_it_reaches_sql():
    with pytest.raises(ValueError):
        PostgresAuthStore(DSN, schema="public; drop table x")


def test_every_statement_is_parameterised():
    seen = []

    class Cursor:
        rowcount = 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=()):
            seen.append((sql, params))

        def fetchone(self):
            return None

        def fetchall(self):
            return []

    class Connection:
        closed = False
        broken = False
        autocommit = False

        def cursor(self):
            return Cursor()

    store = PostgresAuthStore(DSN, connect_fn=lambda dsn: Connection())
    email = "444100001@student.ksu.edu.sa"
    store.get_user_by_email(email)
    store.save_code(email, "digest", 10, 5)
    store.session_user("token-hash", 1)

    assert seen
    for sql, params in seen:
        assert email not in sql and "digest" not in sql and "token-hash" not in sql
