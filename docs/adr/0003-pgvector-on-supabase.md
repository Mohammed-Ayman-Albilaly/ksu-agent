# ADR 0003 — Serve the vector index from Supabase Postgres with pgvector

| | |
| :--- | :--- |
| **Status** | Accepted |
| **Date** | 2026-12-09 (PRs #34, #35, #36) |
| **Recorded** | 2026-12-10, in the MADR format; carries out Sprint 0 decision SD-17 |
| **Affects** | SD-17, SD-30, SD-31, US-09, NFR-11, NFR-12 |

## Context and problem

The index was two files on the backend's disk (`data/processed/index/ref-01.npz` and its
chunks), which are git-ignored. A deployed backend (Render) has to rebuild or copy them,
and the Sprint 0 plan (SD-17) named PostgreSQL with pgvector as the single store. Quality
scenarios: retrieval from the database returns exactly the file's top 5 for every golden
question; adding the database costs under 0.5 s per question; it costs 0 SAR (SD-30).

## Considered options

- **A. Keep the `.npz` file** and copy it with every deployment.
- **B. Self-hosted Postgres in Docker** (as SD-17 and SD-23 planned).
- **C. Supabase free-tier Postgres** with pgvector, reached through the Session pooler.
- **D. A dedicated vector database** (a hosted vector service).

## Decision

Chose **C**, behind a setting (`INDEX_BACKEND = npz | postgres`) so the file stays the
default and either backend is a deployment choice, not a code change. Measured on
2026-12-09: the top 5 identical for all 10 questions in all three modes; about 90 ms added per
query; `/chat` median 2.10 s against 1.98 s on the file (3 questions, warm); Postgres 17.12 with pgvector 0.8.2.

## Consequences

- Positive: the deployed backend needs only `DATABASE_URL`; the loader replaces a source in one transaction, so a failed load leaves the old version live (US-09 AC-03).
- Cost and energy: 0 SAR on the free tier; exact search over 75 rows, so no approximate index is built.
- Data protection: the database holds only the public regulation text and its vectors. No student data is stored there, so SD-31 (in-Kingdom hosting for personal data) is not triggered by Frankfurt hosting. Moving the auth database or any student value there would reopen that question.
- Accepted downside: the project depends on one Supabase account and its free-tier limits (a paused project stops the deployed answer); about 90 ms per question; an outage of Supabase stops regulation answers when `INDEX_BACKEND=postgres`.
- Rejected: **A** because every deployment would carry data files outside git; **B** because the team has no always-on host for it; **D** because it adds a second store and a second vendor for 75 vectors.
