"""Pytest configuration for backend tests."""

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = BACKEND_DIR / "scripts"

# backend/scripts holds the pipeline modules (retrieve, answer); backend/ holds the
# FastAPI package (app), so both go on the path for the tests.
for directory in (SCRIPTS_DIR, BACKEND_DIR):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))


@pytest.fixture(autouse=True)
def npz_index_backend(monkeypatch, tmp_path_factory):
    """Read the npz index in every test unless the test names another backend.

    retrieve.index_backend reads INDEX_BACKEND from the repo-root .env, which is the
    developer's own machine state and not part of a test. Pointing that file at a
    path that does not exist and clearing the variable keeps the suite on npz; the
    postgres tests pass backend="postgres" with a fake connection, so nothing here
    reaches a database.
    """
    import retrieve

    monkeypatch.setattr(
        retrieve,
        "DEFAULT_ENV_FILE",
        tmp_path_factory.getbasetemp() / "no-such-env-file",
    )
    monkeypatch.delenv(retrieve.BACKEND_ENV, raising=False)


@pytest.fixture(autouse=True)
def sqlite_auth_backend(monkeypatch, tmp_path_factory):
    """Keep accounts on SQLite in every test unless a test names another store.

    app.auth.store_pg.auth_backend reads AUTH_BACKEND from the repo-root .env, which
    is the developer's own machine state: a developer with AUTH_BACKEND=postgres must
    not have the suite write accounts to their real database. The Postgres auth
    tests build their own store on TEST_DATABASE_URL instead.
    """
    from app.auth import store_pg

    monkeypatch.setattr(
        store_pg,
        "DEFAULT_ENV_FILE",
        tmp_path_factory.getbasetemp() / "no-such-env-file",
    )
    monkeypatch.delenv(store_pg.BACKEND_ENV, raising=False)
