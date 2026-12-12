#!/usr/bin/env python3
"""Apply a SQL migration to the database named by DATABASE_URL.

The database is the Supabase Postgres instance that will hold the vector index
(step 2 of the move; nothing is loaded yet). The connection string is read from
DATABASE_URL in the repo-root .env, falling back to the environment, and is never
printed: the summary names the file that was applied and the state of the tables,
and an error message has the URL and its password replaced before it is shown.

The whole file runs in one transaction, so a file that fails half-way leaves the
database as it was. The files are written to be idempotent as well
(CREATE TABLE IF NOT EXISTS), so re-running one on a database that already has it
is safe.

Verification after applying is part of the run rather than a second command: the
row count, the RLS flag and the vector length of the tables the file declares are
printed, which is how "the tables exist, they are empty and RLS is on" is shown.

Usage:
    python backend/scripts/apply_schema.py
    python backend/scripts/apply_schema.py --sql backend/db/001_chunks.sql
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from fetch_sources import REPO_ROOT

# Reused rather than re-implemented: one reader for the git-ignored .env file.
from gateway import load_env_file

DEFAULT_SQL = REPO_ROOT / "backend" / "db" / "001_chunks.sql"
DEFAULT_ENV_FILE = REPO_ROOT / ".env"
ENV_NAME = "DATABASE_URL"
REDACTED = "<redacted>"
CONNECT_TIMEOUT_SECONDS = 15
# A literal, not a parameter: SET is a utility statement and takes no parameter.
STATEMENT_TIMEOUT_SQL = "SET statement_timeout = 60000"

# The tables a migration is verified against are the ones its file declares with
# "CREATE TABLE IF NOT EXISTS public.<name>" (001_chunks.sql: chunks and index_meta;
# 002_auth.sql: the app_* account tables). A name only reaches a count query after it
# matched TABLE_NAME, so no query here is assembled from an unchecked value.
DEFAULT_TABLES = ("chunks", "index_meta")
TABLE_DECLARATION = re.compile(
    r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+public\.([a-z_][a-z0-9_]*)", re.IGNORECASE
)
TABLE_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
VERIFY_SQL = """
SELECT c.relname,
       c.relrowsecurity,
       COALESCE(a.atttypmod, 0)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_attribute a
       ON a.attrelid = c.oid AND a.attname = 'embedding' AND a.attnum > 0
WHERE n.nspname = 'public' AND c.relname = ANY(%s)
"""


def declared_tables(sql: str) -> tuple[str, ...]:
    """The public tables a migration file creates, in file order, each once."""
    names: list[str] = []
    for match in TABLE_DECLARATION.finditer(sql):
        name = match.group(1).lower()
        if name not in names:
            names.append(name)
    return tuple(names) or DEFAULT_TABLES


def count_sql(name: str) -> str:
    """The row count of one checked table name."""
    if not TABLE_NAME.match(name):
        raise ValueError(f"not a table name: {name!r}")
    return f"SELECT count(*) FROM public.{name}"


@dataclass(frozen=True)
class TableState:
    """A table after the migration: how many rows, RLS, vector length."""

    name: str
    rows: int
    rls: bool
    vector_dimensions: int | None

    @property
    def vector(self) -> str:
        """The vector length as a column type, or "-" when there is none."""
        if not self.vector_dimensions:
            return "-"
        return f"vector({self.vector_dimensions})"


def database_url(env_file: Path = DEFAULT_ENV_FILE) -> str:
    """The connection string, from .env then the environment.

    The value is returned to the caller and never logged: a missing value is
    reported by the variable's name, because the value is the secret.
    """
    value = (
        load_env_file(Path(env_file)).get(ENV_NAME)
        or os.environ.get(ENV_NAME, "")
    ).strip()
    if not value:
        raise RuntimeError(
            f"{ENV_NAME} is not set; add it to {Path(env_file).name} "
            f"(git-ignored, see .env.example) or export it"
        )
    return value


def secrets_in(dsn: str) -> list[str]:
    """The strings in ``dsn`` that must not reach a log: itself and its password."""
    found = [dsn]
    try:
        password = urlsplit(dsn).password
    except ValueError:
        password = None
    if password:
        found.append(password)
        found.append(_quoted(password))
    return [value for value in found if value]


def _quoted(password: str) -> str:
    """``password`` percent-encoded, as it appears inside a URL."""
    from urllib.parse import quote

    return quote(password, safe="")


def redact(text: str, dsn: str) -> str:
    """``text`` with the connection string and its password replaced.

    A driver error can quote the string it was given, so every message that leaves
    this module passes through here before it is printed.
    """
    for secret in secrets_in(dsn):
        text = text.replace(secret, REDACTED)
    return text


def connect(dsn: str):
    """A psycopg connection to ``dsn``.

    Prepared statements are off: the Session pooler keeps the connection for the
    session, but the same URL may point at the transaction pooler later, where a
    prepared statement does not survive between transactions.
    """
    try:
        import psycopg
    except ImportError as exc:  # pragma: no cover - psycopg is a requirement
        raise RuntimeError(
            "psycopg is not installed; install it with "
            "python -m pip install -r backend/requirements.txt"
        ) from exc

    return psycopg.connect(
        dsn,
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
        prepare_threshold=None,
    )


def table_states(cursor, names: tuple[str, ...] = DEFAULT_TABLES) -> list[TableState]:
    """Row count, RLS flag and vector length of each named table, in that order."""
    cursor.execute(VERIFY_SQL, (list(names),))
    found = {
        name: (bool(rls), int(dimensions) or None)
        for name, rls, dimensions in cursor.fetchall()
    }

    states: list[TableState] = []
    for name in names:
        if name not in found:
            raise RuntimeError(f"table {name} does not exist after the migration")
        rls, dimensions = found[name]
        cursor.execute(count_sql(name))
        row = cursor.fetchone()
        states.append(
            TableState(
                name=name,
                rows=int(row[0]),
                rls=rls,
                vector_dimensions=dimensions,
            )
        )
    return states


def apply_schema(
    dsn: str,
    *,
    sql_path: Path = DEFAULT_SQL,
    connect_fn=None,
) -> list[TableState]:
    """Run the SQL file in one transaction and return the state of its tables.

    ``connect_fn`` is the seam the tests replace with a fake connection, so the
    suite stays offline. The file is sent as one statement batch: psycopg allows
    that only without parameters, which is why nothing is parameterised here.
    """
    sql = Path(sql_path).read_text(encoding="utf-8")
    connect_fn = connect_fn or connect

    with connect_fn(dsn) as conn:
        with conn.cursor() as cursor:
            cursor.execute(STATEMENT_TIMEOUT_SQL)
            cursor.execute(sql)
            states = table_states(cursor, declared_tables(sql))
        conn.commit()
    return states


def format_states(states: list[TableState]) -> str:
    """The tables after the run, one row each: rows, RLS and vector length."""
    lines = [f"{'table':<18}{'rows':>6}  {'rls':<5}{'vector'}"]
    for state in states:
        rls = "on" if state.rls else "off"
        lines.append(
            f"{state.name:<18}{state.rows:>6}  {rls:<5}{state.vector}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Apply a SQL migration to the database named by DATABASE_URL."
    )
    parser.add_argument(
        "--sql",
        type=Path,
        default=DEFAULT_SQL,
        help=f"SQL file to apply (default: {DEFAULT_SQL})",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV_FILE,
        help=f"file holding DATABASE_URL (default: {DEFAULT_ENV_FILE})",
    )
    args = parser.parse_args(argv)

    dsn = ""
    try:
        dsn = database_url(args.env_file)
        states = apply_schema(dsn, sql_path=args.sql)
    except Exception as exc:  # noqa: BLE001 - redacted before it is printed
        # Every failure is reported the same way, because a driver error can quote
        # the connection string it was given.
        print(f"error: {redact(str(exc), dsn)}", file=sys.stderr)
        return 1

    print(f"applied {args.sql}")
    print(format_states(states))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
