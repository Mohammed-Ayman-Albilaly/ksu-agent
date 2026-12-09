#!/usr/bin/env python3
"""Read one source's chunk index from Postgres: public.chunks and public.index_meta.

Step 4 of the move off data/processed/index. The rows are the ones load_index.py
wrote: one public.chunks row per chunk of one source, carrying that chunk's vector,
and one public.index_meta row per source, carrying the sidecar's model, dimensions
and vector count.

This module is the database side only: the connection, the SQL, and the rows it
returns. It knows nothing about ranking modes or RRF. retrieve.py maps these rows to
its own Chunk and ranks them, so the npz backend and the postgres backend go
through one ranking path and the fusion of a hybrid query is the same in both.

One connection per process, never one per query: ``connection`` opens it on first use
and keeps it in ``CONNECTIONS``, keyed by the DSN's SHA-256 rather than the DSN
itself, and reopens it only when it was closed or interrupted. Every statement
takes ``LOCK``, because the API answers questions from a thread pool and one psycopg
connection must not run two statements at once. The connection is in autocommit:
this module only reads, so no transaction, snapshot or row lock is held between two
questions.

The connection string is read exactly as apply_schema.py reads it — DATABASE_URL from
the repo-root .env, then the environment — and is never printed: a driver error is
re-raised with the DSN and its password redacted.

The dense ranking is Postgres's own: ``embedding <=> %s::vector`` is pgvector's
cosine distance, so ``1 - distance`` is the cosine similarity retrieve.py reports
for the npz vectors, and the ORDER BY is the same expression over every chunk of
the source. The rows arrive in rank order and are placed by chunk_index, so the array
that comes back is the one the npz backend builds from its matrix, and a fused
ranking is unchanged.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

# Reused, not copied: the connection-string reader, the psycopg connection with the
# prepared statements off, and the redaction of a message all belong to the script that
# applied the schema, exactly as load_index.py reuses them.
from apply_schema import connect, database_url, redact

# The chunks of one source, in the order of the npz rows: chunk_index is the position
# in data/processed/chunks/<id>.jsonl, which is the row of the vector index.
CHUNKS_SQL = """
SELECT chunk_index, article_number, heading, text, title, url, part, parts
FROM public.chunks
WHERE source_id = %s
ORDER BY chunk_index
"""

META_SQL = """
SELECT model, dimensions, vector_count
FROM public.index_meta
WHERE source_id = %s
"""

# The dense ranking, in one statement over every chunk of the source. The vector is
# sent once, in a one-row CTE, so the SELECT and the ORDER BY compare against the
# same value and the driver needs no adapter for the type.
DENSE_SQL = """
WITH q AS (SELECT %s::vector AS v)
SELECT c.chunk_index, 1 - (c.embedding <=> q.v) AS similarity
FROM public.chunks c, q
WHERE c.source_id = %s
ORDER BY c.embedding <=> q.v, c.chunk_index
"""

# The process's connections, keyed by the DSN's SHA-256 so the secret is not kept in
# a dictionary key, and the lock every statement takes.
CONNECTIONS: dict[str, Any] = {}
LOCK = threading.Lock()


@dataclass(frozen=True)
class ChunkRow:
    """One row of public.chunks, without its identity key and its vector."""

    chunk_index: int
    article_number: int | None
    heading: str
    text: str
    title: str
    url: str
    part: int
    parts: int


@dataclass(frozen=True)
class IndexMeta:
    """The public.index_meta row of one source: what makes its index reproducible."""

    source_id: str
    model: str
    dimensions: int
    vector_count: int

    def as_metadata(self) -> dict:
        """The row as the dict the npz backend's sidecar is read into.

        The fields are the ones both hold: the sidecar has more (the chunk file's
        sha256, the token counts, the creation time), and those are the loader's.
        """
        return {
            "source_id": self.source_id,
            "model": self.model,
            "dimensions": self.dimensions,
            "vector_count": self.vector_count,
        }


@dataclass(frozen=True)
class SourceIndex:
    """One source's index as the database holds it: its sidecar and its chunks."""

    source_id: str
    meta: IndexMeta
    chunks: tuple[ChunkRow, ...]


def vector_literal(vector) -> str:
    """One vector in pgvector's text form: ``[0.1,-0.25,...]``.

    Every value is written as the shortest decimal that reads back as the same
    float32, so a vector sent to Postgres is the row exactly and not an
    approximation of it.
    """
    values = np.asarray(vector, dtype=np.float32).ravel()
    if values.size == 0:
        raise ValueError("a vector must have at least one value")
    if not np.all(np.isfinite(values)):
        raise ValueError("a vector holds a value that is not finite")
    return "[" + ",".join(repr(float(value)) for value in values) + "]"


def parse_vector(text: str) -> np.ndarray:
    """The float32 vector in a pgvector text form."""
    body = str(text).strip()
    if not (body.startswith("[") and body.endswith("]")):
        raise ValueError(f"{body[:40]!r} is not a vector")
    inner = body[1:-1].strip()
    if not inner:
        raise ValueError("a vector must have at least one value")
    return np.array([float(value) for value in inner.split(",")], dtype=np.float32)


def connection_key(dsn: str) -> str:
    """The cache key of a DSN: its SHA-256, so the secret is not the key."""
    return hashlib.sha256(dsn.encode("utf-8")).hexdigest()


def connection(dsn: str | None = None, *, connect_fn=None):
    """The process's connection to ``dsn``, opened on first use and then kept.

    A connection that was closed or interrupted is replaced, so a dropped session
    costs the next question one reconnect instead of every question one.
    """
    dsn = dsn or database_url()
    connection = CONNECTIONS.get(connection_key(dsn))
    if (
        connection is None
        or getattr(connection, "closed", False)
        or getattr(connection, "broken", False)
    ):
        try:
            connection = (connect_fn or connect)(dsn)
        except Exception as exc:  # noqa: BLE001 - redacted before it is raised
            raise RuntimeError(redact(str(exc), dsn)) from exc
        # Reads only: no transaction is left open between two questions, so a
        # pooled session is not held in a snapshot or on a lock.
        connection.autocommit = True
        CONNECTIONS[connection_key(dsn)] = connection
    return connection


def reset_connections(*, close: bool = True) -> None:
    """Forget the process's connections, closing them unless ``close`` is off."""
    with LOCK:
        for connection in CONNECTIONS.values():
            if close:
                connection.close()
        CONNECTIONS.clear()


def query(connection, sql: str, params: tuple, *, dsn: str) -> list[tuple]:
    """Run one statement and return its rows, with a driver error redacted."""
    try:
        with LOCK:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return cursor.fetchall()
    except Exception as exc:  # noqa: BLE001 - redacted before it is raised
        raise RuntimeError(redact(str(exc), dsn)) from exc


def chunk_row(values: tuple, position: int) -> ChunkRow:
    """One public.chunks row, checked against the chunk position it claims."""
    chunk_index, article_number, heading, text, title, url, part, parts = values
    if int(chunk_index) != position:
        raise ValueError(
            f"public.chunks holds chunk {chunk_index} where chunk {position} "
            f"belongs; re-run load_index.py"
        )
    if not str(text).strip():
        raise ValueError(f"chunk {position} in public.chunks has no text")
    return ChunkRow(
        chunk_index=int(chunk_index),
        article_number=None if article_number is None else int(article_number),
        heading=str(heading),
        text=str(text),
        title=str(title),
        url=str(url),
        part=int(part),
        parts=int(parts),
    )


def index_meta(values: tuple, source_id: str) -> IndexMeta:
    """One public.index_meta row."""
    model, dimensions, vector_count = values
    return IndexMeta(
        source_id=source_id,
        model=str(model),
        dimensions=int(dimensions),
        vector_count=int(vector_count),
    )


def load_source(source_id: str, *, dsn: str | None = None, connect_fn=None) -> SourceIndex:
    """One source's index_meta row and its chunk rows, read in one connection."""
    dsn = dsn or database_url()
    db = connection(dsn, connect_fn=connect_fn)

    rows = query(db, META_SQL, (source_id,), dsn=dsn)
    if not rows:
        raise ValueError(
            f"no index_meta row for {source_id}; run load_index.py --source-id "
            f"{source_id}"
        )
    meta = index_meta(rows[0], source_id)

    rows = query(db, CHUNKS_SQL, (source_id,), dsn=dsn)
    chunks = tuple(chunk_row(values, position) for position, values in enumerate(rows))
    if not chunks:
        raise ValueError(
            f"public.chunks holds no rows for {source_id}; run load_index.py "
            f"--source-id {source_id}"
        )
    return SourceIndex(source_id=source_id, meta=meta, chunks=chunks)


def dense_scores(
    source_id: str,
    query_vector,
    chunk_count: int,
    *,
    dsn: str | None = None,
    connect_fn=None,
) -> np.ndarray:
    """Cosine similarity of every chunk of ``source_id`` to ``query_vector``.

    Postgres ranks the chunks: the statement's ORDER BY is pgvector's cosine
    distance, so the rows come back best first, and each similarity is placed at
    its chunk_index. The array is then the one the npz backend builds from its
    matrix, which is what keeps the fused ranking identical in both backends.
    """
    if chunk_count < 1:
        raise ValueError("a source needs at least one chunk to rank")
    dsn = dsn or database_url()
    db = connection(dsn, connect_fn=connect_fn)

    rows = query(
        db,
        DENSE_SQL,
        (vector_literal(query_vector), source_id),
        dsn=dsn,
    )
    if len(rows) != chunk_count:
        raise ValueError(
            f"public.chunks ranked {len(rows)} chunks for {source_id} but the "
            f"index holds {chunk_count}; re-run load_index.py"
        )

    scores = np.zeros(chunk_count, dtype=np.float64)
    for values in rows:
        chunk_index, similarity = values
        position = int(chunk_index)
        if not 0 <= position < chunk_count:
            raise ValueError(
                f"public.chunks ranked chunk {position} for {source_id} but the "
                f"index holds {chunk_count} chunks"
            )
        scores[position] = float(similarity)
    return scores


def dense_scorer(
    source_id: str,
    chunk_count: int,
    *,
    dsn: str | None = None,
    connect_fn=None,
) -> Callable[[np.ndarray], np.ndarray]:
    """``scores(query_vector)`` for one source: the dense ranking, in Postgres.

    The source and its chunk count are fixed when the index is loaded, so a query
    is one statement and nothing else.
    """

    def scores(query_vector) -> np.ndarray:
        return dense_scores(
            source_id,
            query_vector,
            chunk_count,
            dsn=dsn,
            connect_fn=connect_fn,
        )

    return scores
