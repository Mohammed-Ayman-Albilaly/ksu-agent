"""Tests for the postgres index backend of retrieve.py — no database, no network.

The database is a fake connection that answers the three statements
postgres_index.py sends: the index_meta row, the chunk rows, and the dense ranking.
The ranking is computed in numpy from the same vectors the npz file holds, which is
what pgvector's ``<=>`` returns, so these tests can also prove that the two backends
rank a query identically without a database to compare against.

Nothing here reads the repo-root .env, opens a socket or calls the embedding
provider: the client is a fake and the DSN is a constant.
"""

import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import postgres_index
import retrieve

DIMENSIONS = 4
MODEL = "text-embedding-3-small"
TITLE = "KSU Regulations of Study and Examinations"
URL = "https://dar.ksu.edu.sa/regulations.pdf"
DSN = "postgresql://reader:not-a-real-password@localhost:5432/ksu"

# Chunk 0 is the dense best and shares no word with the question, chunk 1 is the
# article the question is about, chunk 2 shares three words and chunk 3 shares two, so
# the dense ranking alone puts the wrong article first and the fusion does not.
ARTICLES = [
    "الحد الأدنى للمعدل المطلوب للتخرج هو 2,75",
    "نسبة الغياب التي تمنع الطالب من دخول الاختبار النهائي هي 25%",
    "لا يجوز للطالب دخول الاختبار النهائي قبل سداد الرسوم",
    "يجوز تأجيل الاختبار النهائي لمدة فصلين دراسيين على الأكثر",
]
QUESTION = "كم نسبة الغياب اللي تمنعني من دخول الاختبار النهائي؟"


def unit_vector(cosine):
    """A vector whose cosine similarity with (1, 0, 0, 0) is ``cosine``."""
    return [cosine, math.sqrt(1 - cosine**2), 0.0, 0.0]


# The query vector, and the chunks' vectors: cosine 0.9, 0.5, 0.7 and 0.2, so the
# dense order is chunk 0, chunk 2, chunk 1, chunk 3 — the article the question is
# about (chunk 1) is third, which is what makes the fused ranking observable.
QUERY_VECTOR = [1.0, 0.0, 0.0, 0.0]
COSINES = (0.9, 0.5, 0.7, 0.2)
VECTORS = np.array([unit_vector(cosine) for cosine in COSINES], dtype=np.float32)


class TableClient:
    """Stands in for the embedding model: the query text maps to one vector."""

    def __init__(self, table):
        self.table = table
        self.inputs = []

    def embed_query(self, text, **kwargs):
        """The LangChain call shape: one query, one vector."""
        self.inputs.append([text])
        return self.table[text]


def write_config(path, **overrides):
    """The embedding config the tests pin, as backend/config/embeddings.toml."""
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


def chunk_rows(texts=ARTICLES):
    """The rows public.chunks holds, in the column order postgres_index reads."""
    return [
        (position, position + 1, f"المادة {position + 1}", text, TITLE, URL, 1, 1)
        for position, text in enumerate(texts)
    ]


def meta_row(*, model=MODEL, dimensions=DIMENSIONS, vector_count=len(ARTICLES)):
    """The public.index_meta row, in the column order postgres_index reads."""
    return (model, dimensions, vector_count)


def normalize(sql):
    """A statement with its whitespace flattened, so a comparison is readable."""
    return " ".join(sql.split())


CHUNKS_STATEMENT = normalize(postgres_index.CHUNKS_SQL)
META_STATEMENT = normalize(postgres_index.META_SQL)
DENSE_STATEMENT = normalize(postgres_index.DENSE_SQL)


class FakeDatabase:
    """The rows of one source, and every statement the pipeline sent for them."""

    def __init__(self, *, chunks=None, vectors=VECTORS, meta=meta_row()):
        self.chunks = chunk_rows() if chunks is None else list(chunks)
        self.vectors = np.asarray(vectors, dtype=np.float32)
        # A tuple is a row; None is a source the loader never loaded.
        self.meta = meta
        self.statements = []

    def rows_for(self, sql, params):
        """The rows ``sql`` returns, as Postgres would return them."""
        if sql == CHUNKS_STATEMENT:
            return list(self.chunks)
        if sql == META_STATEMENT:
            return [] if self.meta is None else [self.meta]
        if sql == DENSE_STATEMENT:
            return self.dense_rows(params[0])
        raise AssertionError(f"unexpected statement: {sql}")

    def dense_rows(self, literal):
        """The rows pgvector's ``<=>`` ranking returns: best first, ties by index."""
        query_vector = postgres_index.parse_vector(literal)
        norms = np.linalg.norm(self.vectors, axis=1)
        scores = (self.vectors @ query_vector) / (
            norms * float(np.linalg.norm(query_vector))
        )
        order = np.argsort(-scores, kind="stable")
        return [(int(position), float(scores[position])) for position in order]


class FakeCursor:
    """One statement at a time, over the fake database."""

    def __init__(self, database):
        self.database = database
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=()):
        statement = normalize(sql)
        self.database.statements.append((statement, params))
        self.rows = self.database.rows_for(statement, params)
        return self

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class FakeConnection:
    """A connection over the fake database, with the attributes psycopg has."""

    def __init__(self, database):
        self.database = database
        self.closed = False
        self.broken = False
        self.autocommit = False

    def cursor(self):
        return FakeCursor(self.database)

    def close(self):
        self.closed = True


class FakeServer:
    """A connection factory that records every connection it opened."""

    def __init__(self, database):
        self.database = database
        self.opened = []

    def __call__(self, dsn):
        self.opened.append(dsn)
        return FakeConnection(self.database)


@pytest.fixture(autouse=True)
def no_cached_connections():
    """Forget the process's cached connections between tests."""
    postgres_index.reset_connections(close=False)
    yield
    postgres_index.reset_connections(close=False)


def write_npz_index(tmp_path, *, texts=ARTICLES, vectors=VECTORS, **overrides):
    """The npz index of the same chunks, for the comparison tests."""
    chunks_dir = tmp_path / "chunks"
    index_dir = tmp_path / "index"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)

    chunks_path = chunks_dir / "ref-01.jsonl"
    chunks_path.write_text(
        "\n".join(
            json.dumps(
                {
                    "source_id": "ref-01",
                    "title": TITLE,
                    "url": URL,
                    "kind": "article",
                    "article_number": position + 1,
                    "heading": f"المادة {position + 1}",
                    "text": text,
                },
                ensure_ascii=False,
            )
            for position, text in enumerate(texts)
        )
        + "\n",
        encoding="utf-8",
    )

    np.savez(
        index_dir / "ref-01.npz", vectors=np.asarray(vectors, dtype=np.float32)
    )
    metadata = {
        "source_id": "ref-01",
        "model": overrides.pop("model", MODEL),
        "dimensions": overrides.pop("dimensions", DIMENSIONS),
        "vector_count": overrides.pop("vector_count", len(texts)),
        "chunk_file": "ref-01.jsonl",
        "chunk_file_sha256": hashlib.sha256(chunks_path.read_bytes()).hexdigest(),
    }
    (index_dir / "ref-01.index.json").write_text(
        json.dumps(metadata), encoding="utf-8"
    )
    return chunks_dir, index_dir


def run(
    tmp_path,
    *,
    mode=retrieve.DEFAULT_MODE,
    backend=retrieve.BACKEND_POSTGRES,
    database=None,
    config_path=None,
    chunks_dir=None,
    index_dir=None,
    client=None,
    query=QUESTION,
    k=retrieve.DEFAULT_K,
):
    """One query through retrieve.retrieve, with the fakes this file provides."""
    return retrieve.retrieve(
        "ref-01",
        query,
        k=k,
        mode=mode,
        backend=backend,
        config_path=config_path or write_config(tmp_path / "embeddings.toml"),
        chunks_dir=chunks_dir or tmp_path / "no-chunks",
        index_dir=index_dir or tmp_path / "no-index",
        dsn=DSN,
        connect_fn=FakeServer(database or FakeDatabase()),
        client=client or TableClient({QUESTION: QUERY_VECTOR}),
        tokenizer=SimpleNamespace(encode=str.split),
    )


# --- the setting ----------------------------------------------------------


def test_the_setting_defaults_to_npz(tmp_path):
    assert retrieve.index_backend(tmp_path / "absent.env") == retrieve.BACKEND_NPZ


def test_the_setting_reads_the_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INDEX_BACKEND=postgres\n", encoding="utf-8")

    assert retrieve.index_backend(env_file) == retrieve.BACKEND_POSTGRES


def test_an_empty_setting_means_the_default(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INDEX_BACKEND=\n", encoding="utf-8")

    assert retrieve.index_backend(env_file) == retrieve.DEFAULT_BACKEND


def test_the_setting_reads_the_environment_when_the_file_is_silent(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(retrieve.BACKEND_ENV, "postgres")

    assert retrieve.index_backend(tmp_path / "absent.env") == retrieve.BACKEND_POSTGRES


def test_the_setting_names_the_two_backends():
    assert retrieve.BACKENDS == ("npz", "postgres")
    assert retrieve.DEFAULT_BACKEND == "npz"


def test_an_unknown_setting_is_rejected(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INDEX_BACKEND=supabase\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unknown index backend"):
        retrieve.index_backend(env_file)


def test_an_unknown_backend_argument_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown index backend"):
        run(tmp_path, backend="sqlite")


# --- reading the index -----------------------------------------------------


def test_the_rows_become_the_chunks_the_npz_backend_returns(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))

    index = retrieve.load_postgres_index(
        "ref-01",
        config,
        dsn=DSN,
        connect_fn=FakeServer(FakeDatabase()),
    )

    assert [chunk.index for chunk in index.chunks] == [0, 1, 2, 3]
    assert [chunk.article_number for chunk in index.chunks] == [1, 2, 3, 4]
    assert index.chunks[1].text == ARTICLES[1]
    assert index.chunks[0].title == TITLE
    assert index.chunks[0].url == URL
    assert index.backend == retrieve.BACKEND_POSTGRES


def test_the_sidecar_is_the_index_meta_row(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))

    index = retrieve.load_postgres_index(
        "ref-01", config, dsn=DSN, connect_fn=FakeServer(FakeDatabase())
    )

    assert index.metadata == {
        "source_id": "ref-01",
        "model": MODEL,
        "dimensions": DIMENSIONS,
        "vector_count": len(ARTICLES),
    }


def test_the_model_mismatch_is_rejected(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    database = FakeDatabase(meta=meta_row(model="text-embedding-3-large"))

    with pytest.raises(ValueError, match="two models"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_the_dimension_mismatch_is_rejected(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    database = FakeDatabase(meta=meta_row(dimensions=DIMENSIONS + 1))

    with pytest.raises(ValueError, match="dimensions"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_a_vector_count_that_disagrees_with_the_rows_is_rejected(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    database = FakeDatabase(meta=meta_row(vector_count=len(ARTICLES) + 1))

    with pytest.raises(ValueError, match="re-run load_index.py"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_a_source_without_an_index_meta_row_names_the_loader(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    database = FakeDatabase(meta=None)

    with pytest.raises(ValueError, match="load_index.py --source-id ref-01"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_a_source_without_chunk_rows_names_the_loader(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    database = FakeDatabase(chunks=[], vectors=np.zeros((0, DIMENSIONS)))

    with pytest.raises(ValueError, match="load_index.py"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_a_chunk_out_of_its_position_is_rejected(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    rows = chunk_rows()
    rows[2] = (7, 3, "المادة 3", ARTICLES[2], TITLE, URL, 1, 1)
    database = FakeDatabase(chunks=rows)

    with pytest.raises(ValueError, match="chunk 7 where chunk 2 belongs"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


def test_a_chunk_without_text_is_rejected(tmp_path):
    config = retrieve.load_config(write_config(tmp_path / "embeddings.toml"))
    rows = chunk_rows()
    rows[0] = (0, 1, "المادة 1", "   ", TITLE, URL, 1, 1)
    database = FakeDatabase(chunks=rows)

    with pytest.raises(ValueError, match="has no text"):
        retrieve.load_postgres_index(
            "ref-01", config, dsn=DSN, connect_fn=FakeServer(database)
        )


# --- the dense ranking ----------------------------------------------------


def test_the_dense_ranking_is_one_statement_over_every_chunk(tmp_path):
    database = FakeDatabase()

    run(tmp_path, mode=retrieve.MODE_DENSE, database=database, k=1)

    dense = [
        params
        for statement, params in database.statements
        if statement == DENSE_STATEMENT
    ]
    assert len(dense) == 1
    assert dense[0][1] == "ref-01"
    assert postgres_index.parse_vector(dense[0][0]).tolist() == QUERY_VECTOR


def test_the_scores_are_placed_by_chunk_index():
    database = FakeDatabase()

    scores = postgres_index.dense_scores(
        "ref-01", np.array(QUERY_VECTOR, dtype=np.float32), 4, dsn=DSN,
        connect_fn=FakeServer(database),
    )

    assert scores.shape == (4,)
    for position, cosine in enumerate(COSINES):
        assert scores[position] == pytest.approx(cosine, abs=1e-6)


def test_a_ranking_shorter_than_the_index_is_rejected():
    database = FakeDatabase(vectors=VECTORS[:2])

    with pytest.raises(ValueError, match="re-run load_index.py"):
        postgres_index.dense_scores(
            "ref-01",
            np.array(QUERY_VECTOR, dtype=np.float32),
            4,
            dsn=DSN,
            connect_fn=FakeServer(database),
        )


def test_a_ranked_chunk_past_the_index_is_rejected():
    database = FakeDatabase()
    database.rows_for = lambda sql, params: [(9, 0.9), (0, 0.8), (1, 0.7), (2, 0.6)]

    with pytest.raises(ValueError, match="holds 4 chunks"):
        postgres_index.dense_scores(
            "ref-01",
            np.array(QUERY_VECTOR, dtype=np.float32),
            4,
            dsn=DSN,
            connect_fn=FakeServer(database),
        )


# --- one connection per process -------------------------------------------


def test_one_connection_serves_every_query(tmp_path):
    database = FakeDatabase()
    server = FakeServer(database)
    config = write_config(tmp_path / "embeddings.toml")

    for _ in range(3):
        retrieve.retrieve(
            "ref-01",
            QUESTION,
            mode=retrieve.MODE_HYBRID,
            backend=retrieve.BACKEND_POSTGRES,
            config_path=config,
            dsn=DSN,
            connect_fn=server,
            client=TableClient({QUESTION: QUERY_VECTOR}),
            tokenizer=SimpleNamespace(encode=str.split),
        )

    assert len(server.opened) == 1


def test_a_closed_connection_is_reopened(tmp_path):
    database = FakeDatabase()
    server = FakeServer(database)
    config = write_config(tmp_path / "embeddings.toml")

    def search():
        retrieve.retrieve(
            "ref-01",
            QUESTION,
            mode=retrieve.MODE_DENSE,
            backend=retrieve.BACKEND_POSTGRES,
            config_path=config,
            dsn=DSN,
            connect_fn=server,
            client=TableClient({QUESTION: QUERY_VECTOR}),
            tokenizer=SimpleNamespace(encode=str.split),
        )

    search()
    postgres_index.reset_connections()
    search()

    assert len(server.opened) == 2


def test_the_connection_runs_in_autocommit():
    database = FakeDatabase()
    connection = postgres_index.connection(DSN, connect_fn=FakeServer(database))

    assert connection.autocommit is True


def test_the_connection_is_keyed_by_the_dsn_hash():
    assert postgres_index.connection_key(DSN) != DSN
    assert len(postgres_index.connection_key(DSN)) == 64


def test_lexical_mode_never_ranks_in_the_database(tmp_path):
    database = FakeDatabase()

    results = run(tmp_path, mode=retrieve.MODE_LEXICAL, database=database, k=2)

    assert [result.article_number for result in results] == [2, 3]
    assert not [
        statement
        for statement, _params in database.statements
        if statement == DENSE_STATEMENT
    ]


# --- the two backends agree ----------------------------------------------


@pytest.mark.parametrize("mode", retrieve.MODES)
def test_both_backends_rank_the_query_identically(tmp_path, mode):
    chunks_dir, index_dir = write_npz_index(tmp_path)
    config = write_config(tmp_path / "embeddings.toml")

    npz_results = retrieve.retrieve(
        "ref-01",
        QUESTION,
        k=len(ARTICLES),
        mode=mode,
        backend=retrieve.BACKEND_NPZ,
        config_path=config,
        chunks_dir=chunks_dir,
        index_dir=index_dir,
        client=TableClient({QUESTION: QUERY_VECTOR}),
        tokenizer=SimpleNamespace(encode=str.split),
    )
    postgres_results = run(
        tmp_path,
        mode=mode,
        config_path=config,
        k=len(ARTICLES),
    )

    assert [result.article_number for result in postgres_results] == [
        result.article_number for result in npz_results
    ]
    assert [result.chunk.text for result in postgres_results] == [
        result.chunk.text for result in npz_results
    ]


def test_the_postgres_dense_order_is_the_sql_order(tmp_path):
    results = run(tmp_path, mode=retrieve.MODE_DENSE, k=len(ARTICLES))

    # Cosines 0.9, 0.5, 0.7, 0.2: the dense order is 1, 3, 2, 4 by article.
    assert [result.article_number for result in results] == [1, 3, 2, 4]


def test_the_hybrid_order_is_the_fused_order(tmp_path):
    dense = run(tmp_path, mode=retrieve.MODE_DENSE, k=1)
    hybrid = run(tmp_path, mode=retrieve.MODE_HYBRID, k=1)

    # The dense ranking alone puts the wrong article first; the fusion puts the
    # article the question is about first, which is what the npz backend does too.
    assert dense[0].article_number == 1
    assert hybrid[0].article_number == 2


# --- the command line -----------------------------------------------------


def test_the_cli_reads_the_postgres_index(tmp_path, monkeypatch, capsys):
    database = FakeDatabase()
    client = TableClient({QUESTION: QUERY_VECTOR})

    monkeypatch.setattr(postgres_index, "database_url", lambda: DSN)
    monkeypatch.setattr(
        postgres_index, "connect", lambda dsn: FakeConnection(database)
    )
    monkeypatch.setattr(retrieve, "make_client", lambda _config: client)
    monkeypatch.setattr(
        retrieve,
        "make_tokenizer",
        lambda _config: SimpleNamespace(encode=str.split),
    )

    code = retrieve.main(
        [
            "--source-id",
            "ref-01",
            "--query",
            QUESTION,
            "--k",
            "1",
            "--backend",
            "postgres",
            "--config",
            str(write_config(tmp_path / "embeddings.toml")),
        ]
    )

    assert code == 0
    out = capsys.readouterr().out
    assert "article 2" in out


def test_the_cli_rejects_an_unknown_backend(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        retrieve.main(
            [
                "--source-id",
                "ref-01",
                "--query",
                QUESTION,
                "--backend",
                "sqlite",
            ]
        )

    assert excinfo.value.code == 2


def test_the_postgres_backend_reads_no_file_at_all(tmp_path):
    # The chunk and index paths point at directories that do not exist, and the
    # query still answers: the postgres backend reads no file.
    results = run(tmp_path, mode=retrieve.MODE_DENSE, k=1)

    assert results[0].article_number == 1
