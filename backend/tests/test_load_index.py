"""Loading one source's index into Postgres, checked offline.

Nothing here connects to a database: load_index.py runs against a fake connection
that holds the two tables in memory, so the order of the statements, the one commit,
the chunk_index of every row and a second run over the same source are all checked
without a server. The fact that only a live database can prove — that ref-01's 75
rows and its meta row are really there — is shown by running the script itself.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

import load_index

SOURCE_ID = "ref-01"
MODEL = "text-embedding-3-small"
DIMENSIONS = 8
TITLE = "KSU Regulations of Study and Examinations"
URL = "https://dar.ksu.edu.sa/regulations.pdf"
SHA256 = hashlib.sha256(b"source document").hexdigest()
TEXTS = ["one two three", "four five six", "seven eight", "nine ten"]

DSN = "postgresql://postgres:SENT-PW-8q@aws-0-eu.pooler.supabase.com:5432/postgres"

# The columns of the INSERT, in the order load_index.py sends them. The fake keeps
# a row as this mapping so a test can assert on a column by name.
CHUNK_COLUMNS = (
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


def chunk_record(index: int, text: str, **overrides) -> dict:
    """One line of <id>.jsonl, with every field the chunks table needs."""
    record = {
        "source_id": SOURCE_ID,
        "title": TITLE,
        "url": URL,
        "sha256": SHA256,
        "kind": "article",
        "article_number": index + 1,
        "heading": f"المادة {index + 1}",
        "part": 1,
        "parts": 1,
        "text": text,
        "char_count": len(text),
    }
    record.update(overrides)
    return record


def make_vectors(texts, dimensions=DIMENSIONS) -> np.ndarray:
    """One deterministic float32 vector per text, so a row is traceable to its text."""
    rows = []
    for text in texts:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        rows.append(
            [(value / 255.0) - 0.5 for value in digest[:dimensions]]
        )
    return np.array(rows, dtype=np.float32)


def write_config(path, **overrides) -> Path:
    values = {
        "provider": "openai",
        "model": MODEL,
        "dimensions": DIMENSIONS,
        "max_input_tokens": 8191,
        "price_per_1m_tokens": 0.02,
        "tokenizer": "cl100k_base",
        "batch_size": 64,
        "batch_max_tokens": 200000,
    }
    values.update(overrides)
    lines = ["[embedding]"]
    lines += [f"{key} = {json.dumps(value)}" for key, value in values.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_source(
    tmp_path,
    texts=None,
    *,
    records=None,
    vectors=None,
    dimensions=DIMENSIONS,
    model=MODEL,
    chunk_file_sha256=None,
    vector_count=None,
    sidecar_overrides=None,
):
    """Write the chunk file, the npz and the sidecar an embedded source has."""
    texts = TEXTS if texts is None else texts
    chunks_path = tmp_path / "chunks" / f"{SOURCE_ID}.jsonl"
    chunks_path.parent.mkdir(parents=True, exist_ok=True)

    if records is None:
        records = [chunk_record(index, text) for index, text in enumerate(texts)]
    chunks_path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records)
        + "\n",
        encoding="utf-8",
    )

    if vectors is None:
        vectors = make_vectors(texts, dimensions)
    index_dir = tmp_path / "index"
    index_dir.mkdir(parents=True, exist_ok=True)
    np.savez(index_dir / f"{SOURCE_ID}.npz", vectors=vectors)

    sidecar = {
        "source_id": SOURCE_ID,
        "provider": "openai",
        "model": model,
        "dimensions": dimensions,
        "vector_count": (
            len(vectors) if vector_count is None else vector_count
        ),
        "chunk_file": f"{SOURCE_ID}.jsonl",
        "chunk_file_sha256": (
            chunk_file_sha256
            if chunk_file_sha256 is not None
            else hashlib.sha256(chunks_path.read_bytes()).hexdigest()
        ),
        "total_tokens": 42,
        "max_chunk_tokens": 9,
        "price_per_1m_tokens": 0.02,
        "estimated_cost_usd": 0.00000084,
        "created_at": "2026-12-09T11:44:30Z",
    }
    if sidecar_overrides:
        for key, value in sidecar_overrides.items():
            if value is None:
                sidecar.pop(key, None)
            else:
                sidecar[key] = value
    (index_dir / f"{SOURCE_ID}.index.json").write_text(
        json.dumps(sidecar, ensure_ascii=False), encoding="utf-8"
    )
    # The config the loader is given for this fixture; a test that needs another
    # one writes it over this file.
    write_config(tmp_path / "embeddings.toml")
    return vectors


class FakeTable:
    """The two tables, held in memory the way the columns would hold them."""

    def __init__(self) -> None:
        self.chunks: list[dict] = []
        self.index_meta: dict[str, tuple] = {}


class FakeCursor:
    """A cursor that answers the loader's statements from the fake tables."""

    def __init__(self, table: FakeTable) -> None:
        self.table = table
        self.statements: list[str] = []
        self._result: list[tuple] = []

    def execute(self, sql: str, params=None) -> None:
        statement = " ".join(sql.split())
        self.statements.append(statement)
        self._result = []

        if statement.startswith("SET "):
            pass
        elif statement.startswith("DELETE FROM public.chunks"):
            self.table.chunks = [
                row for row in self.table.chunks if row["source_id"] != params[0]
            ]
        elif "count(*)" in statement:
            self._result = [
                (
                    sum(
                        1
                        for row in self.table.chunks
                        if row["source_id"] == params[0]
                    ),
                )
            ]
        elif "FROM public.index_meta" in statement:
            row = self.table.index_meta.get(params[0])
            self._result = [] if row is None else [row]
        elif "embedding::text" in statement:
            wanted = set(params[1])
            self._result = [
                (row["chunk_index"], row["embedding"])
                for row in self.table.chunks
                if row["source_id"] == params[0]
                and row["chunk_index"] in wanted
            ]
        elif statement.startswith("INSERT INTO public.index_meta"):
            self.table.index_meta[params[0]] = tuple(params)
        else:
            raise AssertionError(f"unexpected statement: {statement}")

    def executemany(self, sql: str, params_seq) -> None:
        statement = " ".join(sql.split())
        self.statements.append(statement)
        if not statement.startswith("INSERT INTO public.chunks"):
            raise AssertionError(f"unexpected statement: {statement}")
        for params in params_seq:
            row = dict(zip(CHUNK_COLUMNS, params))
            # pgvector stores float4 and hands back its shortest text form, so the
            # literal goes through the same float32 round trip here.
            row["embedding"] = load_index.vector_literal(
                load_index.parse_vector(row["embedding"])
            )
            self.table.chunks.append(row)

    def fetchone(self) -> tuple | None:
        return self._result[0] if self._result else None

    def fetchall(self) -> list[tuple]:
        return self._result

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False


class FakeConnection:
    """A connection that records what was run and how often it was committed."""

    def __init__(self) -> None:
        self.table = FakeTable()
        self.commits = 0
        self.cursors: list[FakeCursor] = []

    def cursor(self) -> FakeCursor:
        cursor = FakeCursor(self.table)
        self.cursors.append(cursor)
        return cursor

    def commit(self) -> None:
        self.commits += 1

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *exc_info) -> bool:
        return False

    @property
    def statements(self) -> list[str]:
        return [sql for cursor in self.cursors for sql in cursor.statements]


def make_connect():
    """A connect seam returning one fake connection, and the connection itself."""
    conn = FakeConnection()

    def connect(dsn: str) -> FakeConnection:
        connect.dsn = dsn  # type: ignore[attr-defined]
        return conn

    connect.connection = conn  # type: ignore[attr-defined]
    return connect


def load(tmp_path, *, connect=None, sample=load_index.DEFAULT_SAMPLE, **config):
    """Load the source written under ``tmp_path`` through the fake connection."""
    connect = connect or make_connect()
    verification = load_index.load_source(
        DSN,
        SOURCE_ID,
        config_path=write_config(tmp_path / "embeddings.toml", **config),
        chunks_dir=tmp_path / "chunks",
        index_dir=tmp_path / "index",
        sample=sample,
        connect_fn=connect,
    )
    return verification, connect.connection


# --- the order of the write ----------------------------------------------


def test_the_load_deletes_then_inserts_then_upserts_in_one_transaction(
    tmp_path,
) -> None:
    write_source(tmp_path)

    verification, conn = load(tmp_path)

    statements = conn.statements
    assert statements[0] == load_index.STATEMENT_TIMEOUT_SQL
    assert statements[1].startswith("DELETE FROM public.chunks")
    assert statements[2].startswith("INSERT INTO public.chunks")
    assert "ON CONFLICT (source_id) DO UPDATE" in statements[3]
    assert conn.commits == 1
    assert verification.inserted == len(TEXTS)
    assert verification.chunks == len(TEXTS)


def test_the_chunk_index_is_the_npz_row_order(tmp_path) -> None:
    vectors = write_source(tmp_path)

    verification, conn = load(tmp_path)

    rows = conn.table.chunks
    assert [row["chunk_index"] for row in rows] == list(range(len(TEXTS)))
    assert [row["text"] for row in rows] == TEXTS
    for row in rows:
        stored = load_index.parse_vector(row["embedding"])
        assert load_index.max_abs_difference(
            stored, vectors[row["chunk_index"]]
        ) == 0.0
    assert verification.chunks == len(TEXTS)


def test_the_meta_row_is_the_sidecar(tmp_path) -> None:
    write_source(tmp_path)

    verification, _conn = load(tmp_path)

    values = dict(zip(load_index.META_COLUMNS, verification.meta))
    assert values["source_id"] == SOURCE_ID
    assert values["model"] == MODEL
    assert values["dimensions"] == DIMENSIONS
    assert values["vector_count"] == len(TEXTS)
    assert values["chunk_file"] == f"{SOURCE_ID}.jsonl"
    assert values["total_tokens"] == 42
    assert values["created_at"] == "2026-12-09T11:44:30Z"


def test_a_second_load_keeps_one_row_per_chunk(tmp_path) -> None:
    write_source(tmp_path)

    first, conn = load(tmp_path)
    second = load_index.load_source(
        DSN,
        SOURCE_ID,
        config_path=tmp_path / "embeddings.toml",
        chunks_dir=tmp_path / "chunks",
        index_dir=tmp_path / "index",
        connect_fn=lambda dsn: conn,
    )

    assert first.chunks == len(TEXTS)
    assert second.chunks == len(TEXTS)
    assert second.inserted == len(TEXTS)
    assert [row["chunk_index"] for row in conn.table.chunks] == list(
        range(len(TEXTS))
    )
    assert list(conn.table.index_meta) == [SOURCE_ID]


def test_the_compared_chunks_are_the_first_and_the_last(tmp_path) -> None:
    write_source(tmp_path)

    verification, _conn = load(tmp_path)

    assert sorted(verification.differences) == [0, len(TEXTS) - 1]
    assert set(verification.differences.values()) == {0.0}


def test_a_sample_position_the_index_lacks_is_dropped(tmp_path) -> None:
    write_source(tmp_path)

    verification, _conn = load(tmp_path, sample=(0, 99))

    assert sorted(verification.differences) == [0]


# --- the checks on the three files ---------------------------------------


def test_a_vector_count_mismatch_is_refused(tmp_path) -> None:
    vectors = make_vectors(TEXTS + ["eleven twelve"])
    write_source(tmp_path, vectors=vectors)

    with pytest.raises(ValueError, match="vectors"):
        load(tmp_path)


def test_a_dimension_mismatch_is_refused(tmp_path) -> None:
    write_source(tmp_path, vectors=make_vectors(TEXTS, DIMENSIONS + 1))

    with pytest.raises(ValueError, match="dimensions"):
        load(tmp_path)


def test_a_model_mismatch_is_refused(tmp_path) -> None:
    write_source(tmp_path, model="text-embedding-3-large")

    with pytest.raises(ValueError, match="model"):
        load(tmp_path)


def test_a_stale_chunk_file_is_refused(tmp_path) -> None:
    write_source(tmp_path, chunk_file_sha256="0" * 64)

    with pytest.raises(ValueError, match="embed_chunks.py"):
        load(tmp_path)


def test_a_sidecar_count_that_disagrees_with_the_npz_is_refused(
    tmp_path,
) -> None:
    write_source(tmp_path, vector_count=len(TEXTS) + 1)

    with pytest.raises(ValueError, match="claims"):
        load(tmp_path)


def test_a_sidecar_missing_a_meta_field_is_named(tmp_path) -> None:
    write_source(tmp_path, sidecar_overrides={"total_tokens": None})

    with pytest.raises(ValueError, match="total_tokens"):
        load(tmp_path)


def test_a_record_missing_a_field_is_named_by_its_line(tmp_path) -> None:
    records = [
        chunk_record(index, text) for index, text in enumerate(TEXTS)
    ]
    records[1]["char_count"] = None
    write_source(tmp_path, records=records)

    with pytest.raises(ValueError, match="char_count"):
        load(tmp_path)


def test_a_record_of_another_source_is_refused(tmp_path) -> None:
    records = [
        chunk_record(index, text) for index, text in enumerate(TEXTS)
    ]
    records[2]["source_id"] = "ref-02"
    write_source(tmp_path, records=records)

    with pytest.raises(ValueError, match="ref-02"):
        load(tmp_path)


def test_an_unknown_kind_is_refused(tmp_path) -> None:
    records = [
        chunk_record(index, text) for index, text in enumerate(TEXTS)
    ]
    records[0]["kind"] = "chapter"
    write_source(tmp_path, records=records)

    with pytest.raises(ValueError, match="chapter"):
        load(tmp_path)


def test_a_blank_line_does_not_shift_the_chunk_index(tmp_path) -> None:
    write_source(tmp_path)
    chunks_path = tmp_path / "chunks" / f"{SOURCE_ID}.jsonl"
    chunks_path.write_text(
        chunks_path.read_text(encoding="utf-8") + "\n\n", encoding="utf-8"
    )
    # The sidecar is re-stamped with the file as it is now, so the trailing blank
    # line is the only difference the loader has to tolerate.
    sidecar_path = tmp_path / "index" / f"{SOURCE_ID}.index.json"
    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    sidecar["chunk_file_sha256"] = hashlib.sha256(
        chunks_path.read_bytes()
    ).hexdigest()
    sidecar_path.write_text(
        json.dumps(sidecar, ensure_ascii=False), encoding="utf-8"
    )

    verification, conn = load(tmp_path)

    assert verification.inserted == len(TEXTS)
    assert [row["chunk_index"] for row in conn.table.chunks] == list(
        range(len(TEXTS))
    )


def test_nothing_is_written_when_a_check_fails(tmp_path) -> None:
    write_source(tmp_path, model="text-embedding-3-large")

    def connect(dsn: str):
        raise AssertionError("a rejected index must not reach the database")

    with pytest.raises(ValueError, match="model"):
        load(tmp_path, connect=connect)


# --- the vectors ---------------------------------------------------------


def test_a_vector_literal_reads_back_as_the_same_float32_row() -> None:
    row = make_vectors(["one two three"])[0]

    stored = load_index.parse_vector(load_index.vector_literal(row))

    assert stored.shape == row.shape
    assert load_index.max_abs_difference(stored, row) == 0.0


def test_a_vector_literal_keeps_a_float32_exactly() -> None:
    """The shortest decimal of a float32 must not lose its last bit."""
    row = np.array([1 / 3, 2 / 7, 1e-8, -12345.678], dtype=np.float32)

    stored = load_index.parse_vector(load_index.vector_literal(row))

    assert stored.tobytes() == row.tobytes()


def test_a_vector_of_another_length_is_refused() -> None:
    with pytest.raises(ValueError, match="npz row"):
        load_index.max_abs_difference(
            np.zeros(3, dtype=np.float32), np.zeros(4, dtype=np.float32)
        )


def test_an_empty_vector_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one value"):
        load_index.vector_literal(np.array([], dtype=np.float32))


# --- the connection string ------------------------------------------------


def test_a_successful_load_prints_no_connection_string(
    monkeypatch, capsys, tmp_path
) -> None:
    write_source(tmp_path)
    connect = make_connect()
    monkeypatch.setattr(load_index, "database_url", lambda env_file=None: DSN)
    monkeypatch.setattr(load_index, "connect", connect)

    assert (
        load_index.main(
            [
                "--source-id",
                SOURCE_ID,
                "--config",
                str(tmp_path / "embeddings.toml"),
                "--chunks-dir",
                str(tmp_path / "chunks"),
                "--index-dir",
                str(tmp_path / "index"),
            ]
        )
        == 0
    )

    out, err = capsys.readouterr()
    assert DSN not in out + err
    assert "SENT-PW-8q" not in out + err
    assert f"public.chunks rows for {SOURCE_ID}: {len(TEXTS)}" in out
    assert "public.index_meta:" in out
    assert "max |db - npz|:" in out


def test_a_failed_load_prints_no_connection_string(
    monkeypatch, capsys, tmp_path
) -> None:
    write_source(tmp_path, model="text-embedding-3-large")

    def connect(dsn: str):
        raise RuntimeError(f"could not connect to {dsn}")

    monkeypatch.setattr(load_index, "database_url", lambda env_file=None: DSN)
    monkeypatch.setattr(load_index, "connect", connect)

    assert (
        load_index.main(
            [
                "--source-id",
                SOURCE_ID,
                "--config",
                str(tmp_path / "embeddings.toml"),
                "--chunks-dir",
                str(tmp_path / "chunks"),
                "--index-dir",
                str(tmp_path / "index"),
            ]
        )
        == 1
    )

    out, err = capsys.readouterr()
    assert DSN not in out + err
    assert "SENT-PW-8q" not in out + err
    assert "error:" in err
