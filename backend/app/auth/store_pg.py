"""Postgres storage for users, sessions and verification codes.

The same interface as app/auth/store.py's SQLite AuthStore, on the tables of
backend/db/002_auth.sql. It is chosen with AUTH_BACKEND=postgres (see
``auth_backend``) and connects with DATABASE_URL, read and redacted exactly as the
index does (scripts/apply_schema.py): the Supabase database that already holds the
regulation index, which outlives a Render deploy, restart or wake from idle.

Every statement is parameterised. Nothing here logs an email, a token or a hash, and a
driver error is redacted of the connection string before it is raised.
"""

from __future__ import annotations

import os
import re
import threading
import uuid
from pathlib import Path

from apply_schema import DEFAULT_ENV_FILE, connect, database_url, redact
from gateway import load_env_file

from app.auth.store import EmailCode, User

BACKEND_ENV = "AUTH_BACKEND"
BACKENDS = ("sqlite", "postgres")
DEFAULT_BACKEND = "sqlite"

# A schema name goes into the SQL text, so it is checked, never quoted from input.
_SCHEMA = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

_USER_COLUMNS = "id, full_name, email, password_hash, lang, email_verified"


def auth_backend(env_file: Path | None = None) -> str:
    """The configured auth store: AUTH_BACKEND from .env, then the environment.

    Unset means DEFAULT_BACKEND, so a machine that never chose one keeps its SQLite
    file. Anything but the two names is an error rather than a silent fallback, so a
    typo cannot put accounts back on a disk that is wiped.
    """
    env_file = Path(DEFAULT_ENV_FILE if env_file is None else env_file)
    value = (
        load_env_file(env_file).get(BACKEND_ENV) or os.environ.get(BACKEND_ENV, "")
    ).strip().lower()
    if not value:
        return DEFAULT_BACKEND
    if value not in BACKENDS:
        raise ValueError(f"{BACKEND_ENV} must be one of {', '.join(BACKENDS)}")
    return value


def _user(row: tuple | None) -> User | None:
    if row is None:
        return None
    return User(
        id=row[0],
        full_name=row[1],
        email=row[2],
        password_hash=row[3],
        lang=row[4],
        email_verified=bool(row[5]),
    )


class PostgresAuthStore:
    """All reads and writes of the auth tables, on one kept connection."""

    def __init__(self, dsn: str | None = None, *, schema: str = "public", connect_fn=None):
        if not _SCHEMA.match(schema):
            raise ValueError("invalid schema name")
        self._dsn = dsn or database_url()
        self._schema = schema
        self._connect_fn = connect_fn or connect
        self._connection = None
        self._lock = threading.Lock()

    def _table(self, name: str) -> str:
        return f"{self._schema}.app_{name}"

    def _connect(self):
        conn = self._connection
        if conn is None or getattr(conn, "closed", False) or getattr(conn, "broken", False):
            try:
                conn = self._connect_fn(self._dsn)
            except Exception as exc:  # noqa: BLE001 - redacted before it is raised
                raise RuntimeError(redact(str(exc), self._dsn)) from None
            # Every call is one statement and commits on its own, so no transaction is
            # left open on a pooled connection between two requests.
            conn.autocommit = True
            self._connection = conn
        return conn

    def _run(self, sql: str, params: tuple = (), *, fetch: str | None = None):
        with self._lock:
            conn = self._connect()
            try:
                with conn.cursor() as cursor:
                    cursor.execute(sql, params)
                    if fetch == "one":
                        return cursor.fetchone()
                    if fetch == "all":
                        return cursor.fetchall()
                    return cursor.rowcount
            except Exception as exc:  # noqa: BLE001 - re-raised below
                if type(exc).__name__ == "UniqueViolation":
                    raise
                raise RuntimeError(redact(str(exc), self._dsn)) from None

    # --- users -----------------------------------------------------------

    def create_user(
        self,
        *,
        full_name: str,
        email: str,
        password_hash: str,
        lang: str,
        email_verified: bool,
    ) -> User | None:
        """The new user, or None when the email is already registered."""
        user = User(
            id=uuid.uuid4().hex,
            full_name=full_name,
            email=email,
            password_hash=password_hash,
            lang=lang,
            email_verified=email_verified,
        )
        try:
            self._run(
                f"INSERT INTO {self._table('users')} ({_USER_COLUMNS})"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    user.id,
                    user.full_name,
                    user.email,
                    user.password_hash,
                    user.lang,
                    user.email_verified,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - only the duplicate is expected
            if type(exc).__name__ == "UniqueViolation":
                return None
            raise
        return user

    def get_user_by_email(self, email: str) -> User | None:
        row = self._run(
            f"SELECT {_USER_COLUMNS} FROM {self._table('users')} WHERE email = %s",
            (email,),
            fetch="one",
        )
        return _user(row)

    def delete_user(self, user_id: str) -> None:
        self._run(f"DELETE FROM {self._table('users')} WHERE id = %s", (user_id,))

    def mark_verified(self, user_id: str) -> None:
        self._run(
            f"UPDATE {self._table('users')} SET email_verified = true WHERE id = %s",
            (user_id,),
        )

    # --- sessions --------------------------------------------------------

    def create_session(self, token_hash: str, user_id: str, expires_at: int) -> None:
        self._run(
            f"INSERT INTO {self._table('sessions')} (token_hash, user_id, expires_at)"
            " VALUES (%s, %s, %s)",
            (token_hash, user_id, expires_at),
        )

    def session_user(self, token_hash: str, now: int) -> User | None:
        """The signed-in user for a session, or None; expired sessions are removed."""
        self._run(
            f"DELETE FROM {self._table('sessions')} WHERE expires_at <= %s", (now,)
        )
        columns = ", ".join(f"u.{name.strip()}" for name in _USER_COLUMNS.split(","))
        row = self._run(
            f"SELECT {columns} FROM {self._table('sessions')} s"
            f" JOIN {self._table('users')} u ON u.id = s.user_id"
            " WHERE s.token_hash = %s",
            (token_hash,),
            fetch="one",
        )
        return _user(row)

    def delete_session(self, token_hash: str) -> None:
        self._run(
            f"DELETE FROM {self._table('sessions')} WHERE token_hash = %s", (token_hash,)
        )

    def session_hashes(self) -> list[str]:
        """Every stored session's token hash: for tests and audits, never the token."""
        rows = self._run(
            f"SELECT token_hash FROM {self._table('sessions')}", fetch="all"
        )
        return [row[0] for row in rows]

    # --- verification codes ---------------------------------------------

    def save_code(self, email: str, code_hash: str, expires_at: int, sent_at: int) -> None:
        """Store the code for `email`, replacing any earlier one and its attempts."""
        self._run(
            f"INSERT INTO {self._table('email_codes')}"
            " (email, code_hash, expires_at, sent_at, attempts)"
            " VALUES (%s, %s, %s, %s, 0) ON CONFLICT (email) DO UPDATE SET"
            " code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at,"
            " sent_at = EXCLUDED.sent_at, attempts = 0",
            (email, code_hash, expires_at, sent_at),
        )

    def get_code(self, email: str) -> EmailCode | None:
        row = self._run(
            f"SELECT email, code_hash, expires_at, sent_at, attempts"
            f" FROM {self._table('email_codes')} WHERE email = %s",
            (email,),
            fetch="one",
        )
        if row is None:
            return None
        return EmailCode(
            email=row[0],
            code_hash=row[1],
            expires_at=row[2],
            sent_at=row[3],
            attempts=row[4],
        )

    def add_attempt(self, email: str) -> None:
        self._run(
            f"UPDATE {self._table('email_codes')} SET attempts = attempts + 1"
            " WHERE email = %s",
            (email,),
        )

    def delete_code(self, email: str) -> None:
        self._run(
            f"DELETE FROM {self._table('email_codes')} WHERE email = %s", (email,)
        )
