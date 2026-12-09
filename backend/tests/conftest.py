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
