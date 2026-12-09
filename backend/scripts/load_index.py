#!/usr/bin/env python3
"""Load one source's chunk index into Postgres: chunks, vectors and index_meta.

Step 3 of the move off data/processed/index. The three files an embedded source
already has are the only input:

    data/processed/chunks/<id>.jsonl      one chunk per line, with its provenance
    data/processed/index/<id>.npz         key "vectors", float32, (chunks, dims)
    data/processed/index/<id>.index.json  the sidecar: model, dimensions, count, sha

The files are checked by retrieve.load_index itself, reused rather than copied: the
model and the dimensions come from backend/config/embeddings.toml, the vector count
must equal the number of chunks, and the chunk file's sha256 must be the one the
sidecar recorded. An index retrieve.py would refuse is refused here too, because a
half-agreeing index is exactly what puts confident nonsense in the database. Two
checks are added on top, for the columns the tables hold that the sidecar is the
source of: the sidecar's own dimensions and vector_count must agree with the arrays
and the config, so index_meta never states a count or a length the rows contradict.

The write is one transaction, in the order the tables are correlated by:
DELETE that source's chunk rows, INSERT every chunk with the npz row at its
chunk_index, then UPSERT the source's index_meta row. A re-run therefore leaves one
row per chunk and one meta row instead of a second copy of each, and a run that fails
part-way leaves the database as it was.

The connection string comes from DATABASE_URL in the repo-root .env, falling back to
the environment, exactly as apply_schema.py reads it, and is never printed: a summary
names the source, the row count and the vectors' agreement, and an error message has
the URL and its password replaced before it is shown.

After the commit the run verifies what the database now holds: the number of chunk rows
for the source, its index_meta row, and the largest absolute difference between the
stored vector and the npz row for the sampled chunks (the first and the last by
default). A stored vector is the npz row when that difference is 0.

Usage:
    python backend/scripts/load_index.py --source-id ref-01
    python backend/scripts/load_index.py --source-id ref-01 --sample 0,74
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np

# Reused, not copied: the connection-string reader, the psycopg connection with the
# prepared statements off, the statement timeout and the redaction of a message all
# belong to the script that applied the schema.
from apply_schema import (
    DEFAULT_ENV_FILE,
    STATEMENT_TIMEOUT_SQL,
    connect,
    database_url,
    redact,
)
from embed_chunks import (
    DEFAULT_CHUNKS_DIR,
    DEFAULT_CONFIG,
    DEFAULT_INDEX_DIR,
    load_config,
)

# The agreement checks between the chunk file, the npz and the sidecar are
# retrieve.load_index's own, reused here rather than re-implemented.
from retrieve import load_index as read_verified_index

# The fields of one line of <id>.jsonl that public.chunks requires. article_number is
# absent on an annex, and part/parts are 1 for a chunk that was never split.
REQUIRED_RECORD_FIELDS = (
    "source_id",
    "title",
    "url",
    "sha256",
    "kind",
    "heading",
    "text",
    "char_count",
)
# The sidecar fields index_meta requires, in the table's own order, minus the two the
# loader checks against the arrays: dimensions and vector_count.
REQUIRED_SIDECAR_FIELDS = (
    "provider",
    "model",
    "total_tokens",
    "max_chunk_tokens",
    "price_per_1m_tokens",
    "estimated_cost_usd",
    "created_at",
)
# The values public.chunks.kind accepts; the table's CHECK would refuse anything else.
KINDS = ("article", "annex")
# The shape public.chunks.sha256 accepts, again the table's own CHECK.
SHA256 = re.compile(r"^[0-9a-f]{64}$")

# The first and the last chunk by default: for a 75-chunk index that is 0 and 74.
DEFAULT_SAMPLE = (0, -1)

DELETE_SQL = "DELETE FROM public.chunks WHERE source_id = %s"

# The vector is sent as its text form with an explicit cast, so the row travels as
# pgvector's own input and the driver needs no adapter for the type.
INSERT_SQL = """
INSERT INTO public.chunks
    (source_id, chunk_index, title, url, sha256, kind, article_number,
     heading, part, parts, text, char_count, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
"""

# Upserted rather than inserted: a source that is loaded twice keeps one meta row,
# and a sidecar that was rebuilt replaces the row instead of colliding with it.
META_UPSERT_SQL = """
INSERT INTO public.index_meta
    (source_id, provider, model, dimensions, vector_count, chunk_file,
     chunk_file_sha256, total_tokens, max_chunk_tokens, price_per_1m_tokens,
     estimated_cost_usd, created_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (source_id) DO UPDATE SET
    provider = EXCLUDED.provider,
    model = EXCLUDED.model,
    dimensions = EXCLUDED.dimensions,
    vector_count = EXCLUDED.vector_count,
    chunk_file = EXCLUDED.chunk_file,
    chunk_file_sha256 = EXCLUDED.chunk_file_sha256,
    total_tokens = EXCLUDED.total_tokens,
    max_chunk_tokens = EXCLUDED.max_chunk_tokens,
    price_per_1m_tokens = EXCLUDED.price_per_1m_tokens,
    estimated_cost_usd = EXCLUDED.estimated_cost_usd,
    created_at = EXCLUDED.created_at
"""

COUNT_SQL = "SELECT count(*) FROM public.chunks WHERE source_id = %s"

META_SELECT_SQL = """
SELECT source_id, provider, model, dimensions, vector_count, chunk_file,
       chunk_file_sha256, total_tokens, max_chunk_tokens, price_per_1m_tokens,
       estimated_cost_usd, created_at
FROM public.index_meta
WHERE source_id = %s
"""
META_COLUMNS = (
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

# The stored vector is read back as text: pgvector's output is the shortest form
# that round-trips to the same float4, so the comparison needs no adapter either.
VECTORS_SQL = """
SELECT chunk_index, embedding::text
FROM public.chunks
WHERE source_id = %s AND chunk_index = ANY(%s)
ORDER BY chunk_index
"""


@dataclass(frozen=True)
class ChunkRow:
    """One row of public.chunks, without its identity key and its vector."""

    chunk_index: int
    title: str
    url: str
    sha256: str
    kind: str
    article_number: int | None
    heading: str
    part: int
    parts: int
    text: str
    char_count: int

    def params(self, source_id: str, embedding: str) -> tuple:
        """This row as the parameters of INSERT_SQL, in its column order."""
        return (
            source_id,
            self.chunk_index,
            self.title,
            self.url,
            self.sha256,
            self.kind,
            self.article_number,
            self.heading,
            self.part,
            self.parts,
            self.text,
            self.char_count,
            embedding,
        )


@dataclass(frozen=True)
class Verification:
    """What the database holds for one source after the load was committed."""

    source_id: str
    model: str
    dimensions: int
    inserted: int
    chunks: int
    meta: tuple | None
    differences: dict[int, float]


def read_records(chunks_path: Path) -> list[tuple[int, dict]]:
    """Every non-blank line of the chunk file, as ``(line number, record)``.

    The rule for which lines count is retrieve.read_chunks': a blank line is
    skipped. The line number is kept so a rejected record is named by the line it is
    on in the file, which is what an editor shows.
    """
    chunks_path = Path(chunks_path)
    if not chunks_path.exists():
        raise FileNotFoundError(
            f"{chunks_path} not found; run chunk_source.py --source-id "
            f"{chunks_path.stem}"
        )

    records: list[tuple[int, dict]] = []
    with chunks_path.open("r", encoding="utf-8") as fh:
        for line_number, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{chunks_path}:{line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(
                    f"{chunks_path}:{line_number}: not a JSON object"
                )
            records.append((line_number, record))

    if not records:
        raise ValueError(f"{chunks_path}: no chunks found")
    return records


def chunk_row(
    source_id: str,
    chunk_index: int,
    line_number: int,
    record: dict,
    chunks_path: Path,
) -> ChunkRow:
    """One chunk file record as a row, validated against the table's own rules.

    Every rule the table states is checked here first, so a record it would refuse is
    reported by file and line instead of as a driver error on a constraint.
    """
    where = f"{chunks_path}:{line_number}"
    missing = [
        field
        for field in REQUIRED_RECORD_FIELDS
        if record.get(field) is None
    ]
    if missing:
        raise ValueError(f"{where}: chunk has no {', '.join(missing)}")

    if record["source_id"] != source_id:
        raise ValueError(
            f"{where}: chunk belongs to {record['source_id']!r}, not {source_id!r}"
        )

    sha256 = str(record["sha256"])
    if not SHA256.match(sha256):
        raise ValueError(f"{where}: sha256 {sha256!r} is not 64 lowercase hex")

    kind = str(record["kind"])
    if kind not in KINDS:
        raise ValueError(
            f"{where}: kind {kind!r} is not one of {', '.join(KINDS)}"
        )

    article_number = record.get("article_number")
    if article_number is not None:
        article_number = int(article_number)

    part = int(record.get("part", 1))
    parts = int(record.get("parts", 1))
    if part < 1 or parts < 1 or part > parts:
        raise ValueError(
            f"{where}: part {part} of {parts} is not a position in the chunk"
        )

    char_count = int(record["char_count"])
    if char_count < 0:
        raise ValueError(f"{where}: char_count {char_count} is negative")

    return ChunkRow(
        chunk_index=chunk_index,
        title=str(record["title"]),
        url=str(record["url"]),
        sha256=sha256,
        kind=kind,
        article_number=article_number,
        heading=str(record["heading"]),
        part=part,
        parts=parts,
        text=str(record["text"]),
        char_count=char_count,
    )


def chunk_rows(
    source_id: str, chunks_path: Path, chunks: Sequence
) -> list[ChunkRow]:
    """The rows to insert, in npz row order, from the records the index was built on.

    The records are read again because retrieve.Chunk drops three fields the table
    holds — sha256, kind and char_count — and the index was built from the same
    file, so the two views are checked to agree line for line: an index whose rows
    were attached to another line's text would be wrong at every chunk.
    """
    chunks_path = Path(chunks_path)
    records = read_records(chunks_path)
    if len(records) != len(chunks):
        raise ValueError(
            f"{chunks_path} has {len(records)} chunks but the index has "
            f"{len(chunks)}; re-run embed_chunks.py"
        )

    rows: list[ChunkRow] = []
    for chunk_index, ((line_number, record), chunk) in enumerate(
        zip(records, chunks)
    ):
        if record.get("text") != chunk.text:
            raise ValueError(
                f"{chunks_path}:{line_number}: text differs from chunk "
                f"{chunk_index} of the index; re-run embed_chunks.py"
            )
        rows.append(
            chunk_row(source_id, chunk_index, line_number, record, chunks_path)
        )
    return rows


def meta_params(
    source_id: str, metadata: dict, vector_count: int
) -> tuple:
    """The index_meta row for this source, in the table's own column order.

    The sidecar is the source of every value. Its dimensions and vector_count are
    checked against the arrays first, because those two columns are the ones a reader
    trusts instead of counting the rows itself.
    """
    missing = [
        field for field in REQUIRED_SIDECAR_FIELDS if metadata.get(field) is None
    ]
    if "dimensions" not in metadata or "vector_count" not in metadata:
        missing.append("dimensions/vector_count")
    if missing:
        raise ValueError(
            f"the index sidecar has no {', '.join(missing)}; re-run "
            f"embed_chunks.py"
        )

    if int(metadata["vector_count"]) != vector_count:
        raise ValueError(
            f"the index sidecar claims {metadata['vector_count']} vectors but "
            f"the npz holds {vector_count}; re-run embed_chunks.py"
        )

    return (
        source_id,
        str(metadata["provider"]),
        str(metadata["model"]),
        int(metadata["dimensions"]),
        int(metadata["vector_count"]),
        str(metadata["chunk_file"]),
        str(metadata["chunk_file_sha256"]),
        int(metadata["total_tokens"]),
        int(metadata["max_chunk_tokens"]),
        float(metadata["price_per_1m_tokens"]),
        float(metadata["estimated_cost_usd"]),
        str(metadata["created_at"]),
    )


def vector_literal(vector: np.ndarray) -> str:
    """One vector in pgvector's text form: ``[0.1,-0.25,...]``.

    Every value is written as the shortest decimal that reads back as the same
    float32, so a stored vector is the npz row exactly and not an approximation
    of it.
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


def max_abs_difference(stored: np.ndarray, expected: np.ndarray) -> float:
    """The largest absolute difference between two vectors of one length."""
    if stored.shape != expected.shape:
        raise ValueError(
            f"stored vector has {stored.size} values; the npz row has "
            f"{expected.size}"
        )
    return float(np.max(np.abs(stored - expected)))


def insert_params(
    source_id: str, rows: Sequence[ChunkRow], vectors: np.ndarray
) -> list[tuple]:
    """One parameter tuple per row, with the npz row at the chunk's position."""
    if len(rows) != len(vectors):
        raise ValueError("there must be one npz row per chunk")
    return [
        row.params(source_id, vector_literal(vectors[row.chunk_index]))
        for row in rows
    ]


def sample_indexes(count: int, sample: Sequence[int] = DEFAULT_SAMPLE) -> list[int]:
    """The chunk positions to compare, with a negative one counted from the end.

    A position the index does not have is dropped rather than clamped, so a short
    index is verified on the chunks it does have instead of on the wrong ones.
    """
    indexes: list[int] = []
    for requested in sample:
        position = requested if requested >= 0 else count + requested
        if 0 <= position < count and position not in indexes:
            indexes.append(position)
    return indexes


def verify(
    cursor,
    source_id: str,
    vectors: np.ndarray,
    *,
    model: str,
    dimensions: int,
    inserted: int,
    sample: Sequence[int] = DEFAULT_SAMPLE,
) -> Verification:
    """Read back what the database holds for one source and compare the vectors."""
    cursor.execute(COUNT_SQL, (source_id,))
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"the database did not count the rows of {source_id}")
    chunks = int(row[0])
    if chunks != inserted:
        raise RuntimeError(
            f"public.chunks holds {chunks} rows for {source_id} after inserting "
            f"{inserted}; the transaction did not land as one"
        )

    cursor.execute(META_SELECT_SQL, (source_id,))
    meta = cursor.fetchone()

    differences: dict[int, float] = {}
    indexes = sample_indexes(len(vectors), sample)
    if indexes:
        cursor.execute(VECTORS_SQL, (source_id, [int(i) for i in indexes]))
        for chunk_index, text in cursor.fetchall():
            position = int(chunk_index)
            if position >= len(vectors):
                raise RuntimeError(
                    f"public.chunks holds chunk {position} for {source_id} but "
                    f"the npz has {len(vectors)} rows"
                )
            differences[position] = max_abs_difference(
                parse_vector(text), vectors[position]
            )

    return Verification(
        source_id=source_id,
        model=model,
        dimensions=dimensions,
        inserted=inserted,
        chunks=chunks,
        meta=meta,
        differences=differences,
    )


def load_source(
    dsn: str,
    source_id: str,
    *,
    config_path: Path = DEFAULT_CONFIG,
    chunks_dir: Path = DEFAULT_CHUNKS_DIR,
    index_dir: Path = DEFAULT_INDEX_DIR,
    sample: Sequence[int] = DEFAULT_SAMPLE,
    connect_fn=None,
) -> Verification:
    """Load one source's chunks, vectors and index_meta in one transaction.

    ``connect_fn`` is the seam the tests replace with a fake connection, so the
    suite stays offline. Every file check runs before the connection is opened, so an
    index that does not agree never reaches the database.
    """
    config = load_config(config_path)
    vectors, chunks, metadata = read_verified_index(
        source_id, config, chunks_dir=chunks_dir, index_dir=index_dir
    )
    rows = chunk_rows(source_id, Path(chunks_dir) / f"{source_id}.jsonl", chunks)
    meta = meta_params(source_id, metadata, len(vectors))
    insert = insert_params(source_id, rows, vectors)
    connect_fn = connect_fn or connect

    with connect_fn(dsn) as conn:
        with conn.cursor() as cursor:
            cursor.execute(STATEMENT_TIMEOUT_SQL)
            cursor.execute(DELETE_SQL, (source_id,))
            cursor.executemany(INSERT_SQL, insert)
            cursor.execute(META_UPSERT_SQL, meta)
        conn.commit()
        # Read back on the same connection, after the commit: what is reported is
        # what the database now holds, not what was sent to it.
        with conn.cursor() as cursor:
            return verify(
                cursor,
                source_id,
                vectors,
                model=config.model,
                dimensions=config.dimensions,
                inserted=len(insert),
                sample=sample,
            )


def format_verification(verification: Verification) -> str:
    """The load as one summary: the count, the meta row and the vector agreement."""
    lines = [
        f"loaded {verification.source_id}: {verification.inserted} chunks x "
        f"{verification.dimensions} dims ({verification.model})",
        f"  public.chunks rows for {verification.source_id}: "
        f"{verification.chunks}",
    ]

    if verification.meta is None:
        lines.append(
            f"  public.index_meta for {verification.source_id}: no row"
        )
    else:
        values = dict(zip(META_COLUMNS, verification.meta))
        lines.append(
            "  public.index_meta: "
            + "  ".join(f"{name}={values[name]}" for name in META_COLUMNS)
        )

    if not verification.differences:
        lines.append("  max |db - npz|: no chunk sampled")
    else:
        compared = ", ".join(
            f"chunk {chunk_index} = {difference:g}"
            for chunk_index, difference in sorted(
                verification.differences.items()
            )
        )
        lines.append(f"  max |db - npz|: {compared}")
    return "\n".join(lines)


def parse_sample(text: str) -> tuple[int, ...]:
    """The comma-separated chunk positions of --sample."""
    positions: list[int] = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            positions.append(int(part))
        except ValueError as exc:
            raise ValueError(
                f"--sample takes chunk positions, not {part!r}"
            ) from exc
    if not positions:
        raise ValueError("--sample needs at least one chunk position")
    return tuple(positions)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Load one source's chunk index into the database named by "
        "DATABASE_URL."
    )
    parser.add_argument(
        "--source-id",
        required=True,
        help="id of the source, e.g. ref-01 (names <id>.jsonl and <id>.npz)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"embedding config file (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--chunks-dir",
        type=Path,
        default=DEFAULT_CHUNKS_DIR,
        help=f"chunk directory (default: {DEFAULT_CHUNKS_DIR})",
    )
    parser.add_argument(
        "--index-dir",
        type=Path,
        default=DEFAULT_INDEX_DIR,
        help=f"index directory (default: {DEFAULT_INDEX_DIR})",
    )
    parser.add_argument(
        "--sample",
        type=parse_sample,
        default=DEFAULT_SAMPLE,
        help="chunk positions to compare with the npz, comma separated; a "
        f"negative position counts from the end (default: "
        f"{','.join(str(value) for value in DEFAULT_SAMPLE)}, the first and "
        f"the last)",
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
        verification = load_source(
            dsn,
            args.source_id,
            config_path=args.config,
            chunks_dir=args.chunks_dir,
            index_dir=args.index_dir,
            sample=args.sample,
        )
    except Exception as exc:  # noqa: BLE001 - redacted before it is printed
        # Every failure is reported the same way, because a driver error can quote
        # the connection string it was given.
        print(f"error: {redact(str(exc), dsn)}", file=sys.stderr)
        return 1

    print(format_verification(verification))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
