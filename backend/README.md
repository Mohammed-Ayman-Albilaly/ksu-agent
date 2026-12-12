# Backend
FastAPI server, RAG pipeline and ingestion scripts.

## Source documents

Documents are downloaded, never committed. The URL of each one lives in
[`config/sources.toml`](config/sources.toml); the download date and SHA-256 of
each downloaded file live in [`config/sources.lock.json`](config/sources.lock.json),
which is tracked so the corpus can be verified.

```bash
python backend/scripts/fetch_sources.py              # download everything listed
python backend/scripts/fetch_sources.py --source-id ref-01
python backend/scripts/fetch_sources.py --force      # re-download regardless
```

Files land in `data/raw/` (git-ignored). A source whose saved file still matches
the hash in the lock file is skipped, so re-running is cheap.

## Parsing

```bash
python -m pip install -r backend/requirements.txt
python backend/scripts/parse_source.py --source-id ref-01
```

Writes `data/processed/<id>.txt` (each page preceded by a `[[page N]]` marker)
and `<id>.meta.json` (source id, lock SHA-256, page count, char count). Text is
NFKC-normalised and stripped of tatweel (U+0640). Both files are git-ignored.
The PDF is hashed again before parsing; a mismatch with the lock file stops the
run instead of producing a meta file that lies.

Tests: `python -m pytest backend/tests` (no network needed).
## Retrieval

```bash
python backend/scripts/retrieve.py --source-id ref-01 --query "..." --mode hybrid
python eval/run_retrieval_eval.py --source-id ref-01 --mode hybrid
```

`--mode` is `dense` (cosine over the stored vectors), `lexical` (BM25 over the
chunk texts, same NFKC + tatweel cleaning, Arabic stopwords ignored) or `hybrid`
(the two rankings fused with Reciprocal Rank Fusion, k=60). `hybrid` is the default
and what `answer.py` retrieves with; `lexical` never calls the embedding provider,
so it works without a key. The eval prints hit@1, hit@3 and hit@5 for the mode it ran,
plus the median time per question.

### Where the index is read from

`INDEX_BACKEND` in `.env` picks the index, and both values are ranked by the same
code, so a hybrid ranking does not depend on where it was read:

* `npz` (the default) — `data/processed/index/<id>.npz` and
  `data/processed/chunks/<id>.jsonl`, written by `embed_chunks.py`.
* `postgres` — `public.chunks` and `public.index_meta`, written by
  `load_index.py`. The dense ranking is one SQL statement over every chunk
  (`embedding <=> %s::vector`, pgvector's cosine distance), BM25 is built from the
  texts the database returns, and the process opens one connection, kept for every
  later question.

```bash
python backend/scripts/retrieve.py --source-id ref-01 --query "..." --backend postgres
python eval/run_retrieval_eval.py --source-id ref-01 --backend postgres
```

Both backends refuse an index whose model, dimensions or vector count disagree with
`config/embeddings.toml`. `--backend` overrides the setting; the tests stay on npz.

## Answering

```bash
python backend/scripts/answer.py --source-id ref-01 --question "كم المعدل المطلوب عشان أتخرج؟" --json
```

Retrieves the top 5 chunks with `retrieve.py` and puts **only** those articles —
article number, heading, URL and text — in the prompt, asking the model pinned in
[`config/chat.toml`](config/chat.toml) for an Arabic answer that cites the article
numbers. When the retrieved articles do not support an answer, the fixed fallback
text is returned with no citations. The key is `LLM_API_KEY` from `.env`.

## HTTP API

```bash
uvicorn app.main:app --app-dir backend
```

`POST /chat` per [`../docs/api-contract.md`](../docs/api-contract.md): `{message,
session_id}` in, `{answer, citations: [{title, article, url}]}` out. A message that is
empty (or blank) or over 1000 characters is a 422; a model or index failure is a 503,
so "the service is down" is never reported as "the regulation does not say". `article`
is `null` for the annex chunk, which has no article number.

## Accounts

Accounts, sessions and email codes are kept by one of two stores, chosen with
`AUTH_BACKEND` in `.env` (or the environment):

- `sqlite` (default): `data/private/auth.sqlite3`, for local development.
- `postgres`: the `DATABASE_URL` database, in the tables of
  [`db/002_auth.sql`](db/002_auth.sql). A deployment on a disk that is wiped (Render's
  free plan wipes it on every deploy, restart and wake from idle) must use this, or
  every account is lost.

Create the tables once (idempotent, safe to re-run):

```bash
python backend/scripts/apply_schema.py --sql backend/db/002_auth.sql
```

It prints each table with its row count and RLS (on, no policy: only the backend's own
connection reads them). Passwords are stored as scrypt hashes, sessions as the SHA-256
of their token, codes as digests, in either store. The auth tests run on both stores;
the Postgres run needs `TEST_DATABASE_URL` (a throwaway database; it never reads
`DATABASE_URL`) and is skipped without it.

## Study plans

A study plan is a table — course code, title, credit hours, prerequisite — not prose retention,
so it is not chunked and embedded. SD-19 puts dates and prerequisites in tables, and this
pipeline follows it. Design: [`../docs/superpowers/specs/2026-11-24-study-plans-design.md`](../docs/superpowers/specs/2026-11-24-study-plans-design.md).

```bash
python backend/scripts/fetch_plans.py                 # download every source in config/plans.toml
python backend/scripts/parse_plan.py --plan swe        # write data/processed/plans/swe.json
python backend/scripts/plans.py --program swe --level 1
python backend/scripts/plans.py --program swe --course "MATH 101"
```

Every URL is in [`config/plans.toml`](config/plans.toml), never in a script. Two parsers exist:
a PDF one using `pymupdf`, and an HTML-table one reading the CCIS JSON:API `body.value`.

The parser refuses a source rather than writing a wrong plan, and `config/plans.toml` records
why each refused source is refused. Today SWE (9 levels, 47 courses, 137 CH) and CE (10 levels,
53 courses, 160 CH) parse, and each reconciles against the totals the source itself prints.
CS, IT and IS do not: CS groups two levels into one table, IT prints two levels side by side in
one table, and IS fails its own arithmetic — level 6 parses to 14 CH where its footer says 17,
which is the `stale_risk` flag proving itself.

## Academic calendar

The academic calendar at `https://dar.ksu.edu.sa/ar/current` is a table of dated rows too, so a
date question is answered from it in code: no model call, and no date from a model.

```bash
python backend/scripts/fetch_calendar.py              # download and parse config/calendar.toml
python backend/scripts/calendar_answers.py --question "متى أقرب إجازة"
```

Every URL and path is in [`config/calendar.toml`](config/calendar.toml), never in a script. The
page is saved with a meta file recording its URL, download date and SHA-256, and a re-run whose
hash is unchanged parses nothing (`--force` re-parses anyway). Each row is written with both
calendars as ISO dates, so a comparison is a date comparison; a row whose date cannot be read is an
error that names the row, never a dropped row. The answers are counted from today in `Asia/Riyadh`,
and a date the table does not carry (the add and drop period, for example) answers one fixed
sentence pointing at عمادة القبول والتسجيل.

The module is `calendar_answers` and not `calendar`, because `calendar` is also a standard-library
module: a file of that name in `backend/scripts` shadows it for `http.cookiejar`, which imports it, and
breaks every test and script that downloads a page.
