# SPEC: Vector index in Postgres (Supabase + pgvector)

Status: written with the work, from prompts 36–38 in `docs/prompts/prompts-log.md`
(2026-12-09). Requirements: US-09, NFR-11; Sprint 0 decision SD-17. Decision: ADR 0003.

## Goal

Serve the ref-01 chunks and their vectors from a hosted Postgres database with pgvector,
so a deployed backend does not depend on an index file on its own disk, and return
exactly the same results as the `.npz` index.

## Acceptance criteria (Given–When–Then)

- Given an empty database, When `backend/scripts/apply_schema.py` runs, Then tables `chunks` and `index_meta` exist with row-level security on and no policy, and a second run succeeds without change.
- Given the local chunk and vector files of ref-01, When `load_index.py --source-id ref-01` runs, Then 75 rows are written in one transaction, the source's old rows are replaced, and `index_meta` records the model, the dimensions and the chunk file hash.
- Given chunk, vector and metadata files that disagree (model, dimensions or count), When the loader runs, Then it refuses and writes nothing.
- Given `INDEX_BACKEND=postgres`, When the 10 golden questions are retrieved in hybrid, dense and lexical modes, Then the top 5 of every question equals the `.npz` result.
- Given a connection error, When a script reports it, Then the `DATABASE_URL` (with its password) is never printed.

## Constraints

- Postgres 17 on Supabase (eu-central-1), pgvector 0.8.2 in schema `extensions`; Session pooler for IPv4.
- `embedding vector(768) NOT NULL`, the dimensions of `local-embedding-model` on 2026-12-09.
- The Data API is off; the database is reached only with the connection string.
- Exact search (`embedding <=> query`) over all chunks; no approximate index at 75 rows.
- One `psycopg` connection per process, behind a lock.
- `npz` stays the default backend; the choice is `INDEX_BACKEND` in `.env`, not a code change.

## Non-goals

- Moving the plans, the calendar or the auth database into Postgres.
- An HNSW index or a connection pool.
- Storing any student data in Supabase (SD-31: personal data would need in-Kingdom hosting).

## Input / output contract

`chunks(id, source_id, chunk_index, title, url, sha256, kind, article_number, heading,
part, parts, text, char_count, embedding vector(768))`, unique on
`(source_id, chunk_index)`; `index_meta(source_id PK, provider, model, dimensions = 768,
vector_count, chunk_file, chunk_file_sha256, …)`. Schema in `backend/db/001_chunks.sql`.
Retrieval returns the same `SearchResult` list as before.

## Worked example

Input: `INDEX_BACKEND=postgres`, question q1 «كم نسبة الغياب اللي تمنعني من دخول الاختبار النهائي؟», hybrid, k=5.
Output: the same five chunk ids in the same order as with `INDEX_BACKEND=npz` (checked for all 10 questions on 2026-12-09).

## Definitions

- **Session pooler**: Supabase's IPv4 connection endpoint, used because the direct host is IPv6-only.
- **Backend**: where retrieval reads the index from, `npz` or `postgres`.

## Plan

1. Re-embed at 768 dimensions (PR #33). 2. Schema and apply script (PR #34).
3. Loader (PR #35). 4. Retrieval from Postgres behind `INDEX_BACKEND` (PR #36).
5. Live check of `/chat` on both backends.

## Source files in scope

`backend/db/001_chunks.sql`, `backend/scripts/{apply_schema,load_index,postgres_index,retrieve}.py`,
`backend/app/main.py`, `eval/run_*_eval.py`, `.env.example`.

## Extensions

- An HNSW index once the corpus grows past a few thousand chunks.
- Plans and calendar as SQL tables (SD-19).
