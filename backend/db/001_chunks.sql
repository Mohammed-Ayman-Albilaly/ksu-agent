-- 001_chunks.sql — the vector index, moved out of data/processed/index into Postgres.
--
-- Step 2 of the move: the tables only. No row is written by this file, and
-- retrieve.py still reads the npz and JSONL files, so applying it changes no
-- behaviour. Loading the corpus is a later step.
--
-- Two tables:
--   chunks      one row per chunk of one source, with the chunk's vector
--   index_meta  one row per embedded source: the sidecar that makes an index
--               reproducible, from data/processed/index/<id>.index.json
--
-- Every statement is idempotent — CREATE TABLE IF NOT EXISTS, and ENABLE ROW LEVEL
-- SECURITY, which is a no-op when already on — so apply_schema.py can be re-run on
-- a database that already has the tables, and a half-applied file can be finished.
--
-- The vector length is fixed by the embedding model, not by this file: 768 must equal
-- [embedding].dimensions in backend/config/embeddings.toml. A model with another
-- length is a new migration and a re-embed, never an ALTER of this column, because
-- the vectors of two models are never mixed in one index.
--
-- The two tables are correlated by source_id but carry no foreign key: chunks are
-- written first and the index sidecar last, so a key would make the natural order
-- fail and would gain nothing, as both rows are written by the same run.

-- One chunk of one source. Columns and their types follow
-- data/processed/chunks/<id>.jsonl field for field; chunk_index is the 0-based
-- position of the chunk in that file, which is also the row order of the npz, and
-- embedding is the row of the vector index that belongs to it.
CREATE TABLE IF NOT EXISTS public.chunks (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id      text        NOT NULL,
    chunk_index    integer     NOT NULL,
    title          text        NOT NULL,
    url            text        NOT NULL,
    sha256         text        NOT NULL,
    kind           text        NOT NULL,
    article_number integer,
    heading        text        NOT NULL,
    part           integer     NOT NULL DEFAULT 1,
    parts          integer     NOT NULL DEFAULT 1,
    text           text        NOT NULL,
    char_count     integer     NOT NULL,
    embedding      vector(768)  NOT NULL,

    -- One chunk position per source: a re-ingest updates the row instead of
    -- adding a second vector for the same place in the file.
    CONSTRAINT chunks_source_chunk_key UNIQUE (source_id, chunk_index),
    CONSTRAINT chunks_kind_check CHECK (kind IN ('article', 'annex')),
    CONSTRAINT chunks_chunk_index_check CHECK (chunk_index >= 0),
    CONSTRAINT chunks_part_check CHECK (part >= 1),
    CONSTRAINT chunks_parts_check CHECK (parts >= 1 AND part <= parts),
    CONSTRAINT chunks_char_count_check CHECK (char_count >= 0),
    CONSTRAINT chunks_sha256_check CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

COMMENT ON TABLE public.chunks IS
    'One retrievable chunk of one source, with its embedding. Mirrors data/processed/chunks/<id>.jsonl plus the vector from <id>.npz.';
COMMENT ON COLUMN public.chunks.chunk_index IS
    '0-based position of the chunk in <id>.jsonl, and the row of the vector index it came from.';
COMMENT ON COLUMN public.chunks.sha256 IS
    'SHA-256 of the source document, from the lock file; every chunk of a source repeats it.';
COMMENT ON COLUMN public.chunks.embedding IS
    'Chunk vector. Its length must equal [embedding].dimensions in backend/config/embeddings.toml.';

-- One embedded source. Columns and types follow
-- data/processed/index/<id>.index.json, so a row can be rebuilt from the sidecar
-- and the sidecar from the row.
CREATE TABLE IF NOT EXISTS public.index_meta (
    source_id            text           PRIMARY KEY,
    provider             text           NOT NULL,
    model                text           NOT NULL,
    dimensions           integer        NOT NULL,
    vector_count         integer        NOT NULL,
    chunk_file           text           NOT NULL,
    chunk_file_sha256    text           NOT NULL,
    total_tokens         integer        NOT NULL,
    max_chunk_tokens     integer        NOT NULL,
    price_per_1m_tokens double precision NOT NULL,
    estimated_cost_usd   numeric(14, 8) NOT NULL,
    created_at           timestamptz    NOT NULL,

    -- An index whose metadata claims a length the chunks table cannot hold would
    -- be silently unusable, so the claim is refused here.
    CONSTRAINT index_meta_dimensions_check CHECK (dimensions = 768),
    CONSTRAINT index_meta_vector_count_check CHECK (vector_count >= 0),
    CONSTRAINT index_meta_total_tokens_check CHECK (total_tokens >= 0),
    CONSTRAINT index_meta_max_chunk_tokens_check CHECK (max_chunk_tokens >= 0),
    CONSTRAINT index_meta_price_check CHECK (price_per_1m_tokens >= 0),
    CONSTRAINT index_meta_estimated_cost_check CHECK (estimated_cost_usd >= 0),
    CONSTRAINT index_meta_chunk_file_sha256_check
        CHECK (chunk_file_sha256 ~ '^[0-9a-f]{64}$')
);

COMMENT ON TABLE public.index_meta IS
    'One row per embedded source: the sidecar data/processed/index/<id>.index.json, which makes an index reproducible.';
COMMENT ON COLUMN public.index_meta.vector_count IS
    'Number of vectors in the index; must equal the number of chunks rows for the same source_id.';
COMMENT ON COLUMN public.index_meta.dimensions IS
    'Vector length of the index; must equal the chunks.embedding length.';

-- Row level security on both tables, with no policy. The backend connects as the
-- table owner, which bypasses RLS, so ingestion and retrieval keep working; the anon
-- and authenticated roles that Supabase exposes to clients match no policy and are
-- therefore denied every row. A policy is added only when a client needs to read.
ALTER TABLE public.chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.index_meta ENABLE ROW LEVEL SECURITY;
