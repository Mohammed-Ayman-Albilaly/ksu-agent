"""The vector-index schema and the script that applies it, checked offline.

Nothing here connects to a database: the migration is checked as text, and
apply_schema.py runs against a fake connection. The two facts that only a live
database can prove — the tables exist and they are empty — are shown by running
the script itself, not by this suite.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import apply_schema
from embed_chunks import DEFAULT_CONFIG, load_config
from fetch_sources import REPO_ROOT

SQL_PATH = REPO_ROOT / "backend" / "db" / "001_chunks.sql"
INDEX_JSON = REPO_ROOT / "data" / "processed" / "index" / "ref-01.index.json"
CHUNKS_JSONL = REPO_ROOT / "data" / "processed" / "chunks" / "ref-01.jsonl"

# Every field of one line of data/processed/chunks/ref-01.jsonl, plus the two the
# table adds: the chunk's position, and its vector. ``id`` is the table's own
# surrogate key, so one chunk can be referred to by a single value.
CHUNK_COLUMNS = (
    "id",
    "source_id",
    "chunk_index",
    "title",
    "url",
    "sha256",
    "kind",
    "article_number",
    "heading",
    "part",
    "parts",
    "text",
    "char_count",
    "embedding",
)
# Every key of data/processed/index/ref-01.index.json.
INDEX_META_COLUMNS = (
    "source_id",
    "provider",
    "model",
    "dimensions",
    "vector_count",
    "chunk_file",
    "chunk_file_sha256",
    "total_tokens",
    "max_chunk_tokens",
    "price_per_1m_tokens",
    "estimated_cost_usd",
    "created_at",
)

DSN = "postgresql://postgres:SENT-PW-8q@aws-0-eu.pooler.supabase.com:5432/postgres"


def sql_text() -> str:
    return SQL_PATH.read_text(encoding="utf-8")


def table_block(sql: str, name: str) -> str:
    """The text of one ``CREATE TABLE IF NOT EXISTS public.<name> (`` statement."""
    start = sql.index(f"CREATE TABLE IF NOT EXISTS public.{name} (")
    return sql[start : sql.index("\n);", start)]


def columns(sql: str, name: str) -> tuple[str, ...]:
    """The column names declared in a table's block, in order."""
    block = table_block(sql, name)
    return tuple(
        re.findall(r"^\s{4}([a-z_][a-z0-9_]*)\s", block, flags=re.MULTILINE)
    )


def test_the_schema_file_is_there() -> None:
    assert SQL_PATH.exists(), f"{SQL_PATH} is missing"


def test_chunks_has_every_field_of_the_chunk_file() -> None:
    assert columns(sql_text(), "chunks") == CHUNK_COLUMNS


def test_index_meta_has_every_field_of_the_index_sidecar() -> None:
    assert columns(sql_text(), "index_meta") == INDEX_META_COLUMNS


@pytest.mark.skipif(
    not INDEX_JSON.exists(), reason="the ref-01 index sidecar is not built here"
)
def test_index_meta_covers_the_real_sidecar() -> None:
    """The table carries every key of the sidecar this repository actually built."""
    sidecar = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    assert set(sidecar) == set(INDEX_META_COLUMNS)


@pytest.mark.skipif(
    not CHUNKS_JSONL.exists(), reason="the ref-01 chunk file is not built here"
)
def test_chunks_covers_the_real_chunk_file() -> None:
    """The table carries every field of the chunk file, and adds only the vector."""
    with CHUNKS_JSONL.open(encoding="utf-8") as fh:
        first = json.loads(fh.readline())
    added = {"id", "chunk_index", "embedding"}
    assert set(CHUNK_COLUMNS) - added == set(first)


def test_the_vector_length_is_the_configured_one() -> None:
    """vector(768) must equal [embedding].dimensions in embeddings.toml."""
    dimensions = load_config(DEFAULT_CONFIG).dimensions
    found = re.findall(r"embedding\s+vector\((\d+)\)", sql_text())
    assert found == [str(dimensions)]


def test_index_meta_claims_the_same_length() -> None:
    """The sidecar's own length is pinned to the vector column's."""
    assert "CHECK (dimensions = 768)" in sql_text()


def test_one_chunk_position_per_source() -> None:
    assert "UNIQUE (source_id, chunk_index)" in sql_text()


def test_index_meta_is_keyed_by_source() -> None:
    assert re.search(
        r"CREATE TABLE IF NOT EXISTS public\.index_meta \(\s*source_id\s+text\s+PRIMARY KEY",
        sql_text(),
    )


@pytest.mark.parametrize("name", ["chunks", "index_meta"])
def test_rls_is_enabled_on_each_table(name: str) -> None:
    assert f"ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY;" in sql_text()


def test_no_policy_is_granted_yet() -> None:
    """RLS with no policy denies the client roles; a policy is a later decision."""
    assert "CREATE POLICY" not in sql_text().upper()


def test_every_create_table_is_idempotent() -> None:
    """Re-running the file on a database that has it must not fail."""
    statements = re.findall(
        r"^CREATE TABLE[^;]*;", sql_text(), flags=re.MULTILINE | re.IGNORECASE
    )
    assert len(statements) == 2
    for statement in statements:
        assert "IF NOT EXISTS" in statement.upper(), statement


class FakeCursor:
    """A cursor that answers the two verification queries from the test's rows."""

    def __init__(self, states: dict[str, tuple[bool, int]], counts: dict[str, int]):
        self._states = states
        self._counts = counts
        self.statements: list[str] = []
        self._result: list[tuple] = []

    def execute(self, sql: str, params=None) -> None:
        self.statements.append(sql)
        if "FROM pg_class" in sql:
            self._result = [
                (name, rls, dimensions)
                for name, (rls, dimensions) in self._states.items()
            ]
        elif "FROM public.chunks" in sql:
            self._result = [(self._counts["chunks"],)]
        else:
            self._result = [(self._counts["index_meta"],)]

    def fetchall(self) -> list[tuple]:
        return self._result

    def fetchone(self) -> tuple:
        return self._result[0]

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False


class FakeConnection:
    """A connection that records what was run and whether it was committed."""

    def __init__(self, states, counts):
        self.cursor_obj = FakeCursor(states, counts)
        self.committed = False

    def cursor(self) -> FakeCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.committed = True

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False


def make_connect(states=None, counts=None):
    """A connect seam returning one fake connection, and the connection itself."""
    conn = FakeConnection(
        states if states is not None else {"chunks": (True, 768), "index_meta": (True, 0)},
        counts if counts is not None else {"chunks": 0, "index_meta": 0},
    )

    def connect(dsn: str) -> FakeConnection:
        connect.dsn = dsn  # type: ignore[attr-defined]
        return conn

    connect.connection = conn  # type: ignore[attr-defined]
    return connect


def test_the_file_runs_in_one_transaction(monkeypatch, tmp_path) -> None:
    connect = make_connect()
    monkeypatch.setattr(apply_schema, "connect", connect)

    states = apply_schema.apply_schema(DSN)

    statements = connect.connection.cursor_obj.statements
    assert statements[0] == apply_schema.STATEMENT_TIMEOUT_SQL
    assert "CREATE TABLE IF NOT EXISTS public.chunks" in statements[1]
    assert connect.connection.committed
    assert [(state.name, state.rows, state.rls) for state in states] == [
        ("chunks", 0, True),
        ("index_meta", 0, True),
    ]
    assert states[0].vector == "vector(768)"
    assert states[1].vector == "-"


def test_a_missing_table_is_reported_by_name(monkeypatch) -> None:
    connect = make_connect(states={"chunks": (True, 768)})
    monkeypatch.setattr(apply_schema, "connect", connect)

    with pytest.raises(RuntimeError, match="index_meta does not exist"):
        apply_schema.apply_schema(DSN)


def test_the_connection_string_comes_from_the_env_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"{apply_schema.ENV_NAME}={DSN}\n", encoding="utf-8")
    assert apply_schema.database_url(env_file) == DSN


def test_the_connection_string_falls_back_to_the_environment(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv(apply_schema.ENV_NAME, DSN)
    assert apply_schema.database_url(tmp_path / "absent.env") == DSN


def test_a_missing_connection_string_names_only_the_variable(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.delenv(apply_schema.ENV_NAME, raising=False)
    with pytest.raises(RuntimeError) as caught:
        apply_schema.database_url(tmp_path / "absent.env")
    assert apply_schema.ENV_NAME in str(caught.value)
    assert "SENT-PW-8q" not in str(caught.value)


def test_an_error_message_loses_the_connection_string() -> None:
    message = f"connection to {DSN} failed: password authentication failed"
    redacted = apply_schema.redact(message, DSN)
    assert DSN not in redacted
    assert "SENT-PW-8q" not in redacted
    assert "password authentication failed" in redacted


def test_a_failed_apply_prints_no_connection_string(monkeypatch, capsys) -> None:
    def connect(dsn: str):
        raise RuntimeError(f"could not connect to {dsn}")

    monkeypatch.setattr(apply_schema, "database_url", lambda env_file=None: DSN)
    monkeypatch.setattr(apply_schema, "connect", connect)

    assert apply_schema.main([]) == 1

    out, err = capsys.readouterr()
    assert DSN not in out + err
    assert "SENT-PW-8q" not in out + err
    assert "could not connect to" in err


def test_a_successful_apply_prints_no_connection_string(monkeypatch, capsys) -> None:
    connect = make_connect()
    monkeypatch.setattr(apply_schema, "database_url", lambda env_file=None: DSN)
    monkeypatch.setattr(apply_schema, "connect", connect)

    assert apply_schema.main([]) == 0

    out, err = capsys.readouterr()
    assert DSN not in out + err
    assert "SENT-PW-8q" not in out + err
    assert "chunks" in out and "index_meta" in out
    assert "vector(768)" in out


def test_a_migration_is_verified_against_the_tables_it_declares() -> None:
    sql = (REPO_ROOT / "backend" / "db" / "002_auth.sql").read_text(encoding="utf-8")

    assert apply_schema.declared_tables(sql) == (
        "app_users",
        "app_sessions",
        "app_email_codes",
    )


def test_the_chunk_migration_still_checks_chunks_and_index_meta() -> None:
    sql = apply_schema.DEFAULT_SQL.read_text(encoding="utf-8")

    assert apply_schema.declared_tables(sql) == ("chunks", "index_meta")


def test_a_count_query_takes_only_a_checked_table_name() -> None:
    assert apply_schema.count_sql("app_users") == "SELECT count(*) FROM public.app_users"
    with pytest.raises(ValueError):
        apply_schema.count_sql("users; drop table chunks")


@pytest.mark.parametrize("name", ["app_users", "app_sessions", "app_email_codes"])
def test_rls_is_enabled_on_each_auth_table(name: str) -> None:
    sql = (REPO_ROOT / "backend" / "db" / "002_auth.sql").read_text(encoding="utf-8")

    assert f"ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY" in sql
