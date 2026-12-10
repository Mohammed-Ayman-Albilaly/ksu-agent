# Review passes

A second-pass review of work an agent did, in the SWE 485 format: what the agent did,
what we checked, what we found, and what we fixed. Only verified findings were fixed.
Newest first.

## 2026-12-10 — Final-exam routing (PR #37)

**What the agent did.** DevAI Cloud's Developer agent removed the bare word «الفاينل»
from `_ARABIC_OWN_FINAL_EXAMS` in `backend/app/tools.py`, added patterns for colloquial
exam questions, a list of when/where words and a list of rule words that veto the exam
tool, adjusted `calendar_answers.py`, and added 6 rows to `eval/phase2_router.json`.

**What we checked.**
- The diff of `eval/phase2_router.json`: 6 rows added, 0 removed or edited.
- The router eval (107/107) and the held-out set (33/33); the full suite (1294 passed).
- Live `/chat` with the real model: golden q2 cites article 32; «وش يصير لو غبت عن الفاينل بدون عذر؟» cites articles 32 and 31; «متى الفاينل حقي؟» and «وين قاعة الفاينل؟» still return the `get_final_exams` tool.

**What we found.**
- A rule word outside the veto list together with a date word still reaches the exam tool (for example «متى الفاينل للطالب الممنوع؟»). Recorded in the router spec and R-13; not fixed, because the fix is to add such questions to the eval set first.
- The first question after a start took 16 s (cold start, R-14). Not caused by this change.

## 2026-12-09 — Vector index moved to Supabase Postgres (PRs #33–#36)

**What the agent did.** In four steps: re-embedded ref-01 at 768 dimensions after the
gateway changed its model; added the schema and an apply script; added a loader;
let retrieval read from Postgres behind `INDEX_BACKEND`, with `npz` as the default.

**What we checked.**
- Before any change, a retrieval baseline in three modes (the table in ADR 0002 and `docs/eval-baseline.md`).
- After the schema step, in the database itself: both tables, row-level security on, no policy, `vector(768)`; a second apply changed nothing.
- After the loader: 75 rows; the largest difference between any database vector and the file vector was 0.0; texts and article numbers identical; `index_meta` hash equal to the chunk file's; a reload kept 75 rows.
- After the retrieval step: the top 5 of all 10 golden questions identical on both backends in hybrid, dense and lexical modes.
- Live `/chat` on both backends for q1, q4 and q7: the same articles cited; median 1.98 s (file) and 2.10 s (Postgres).
- No secret printed: the scripts redact `DATABASE_URL`, and `.env` was not staged.

**What we found.**
- hit@1 dropped from 0.70 to 0.60 with the new 768-dimension embedder. Accepted and recorded in ADR 0002; it is the gateway's model, not this change.
- Golden q2 was routed to the exam tool instead of the regulation. A routing defect older than this work; fixed separately in PR #37.
- `docs/eval-baseline.md` and `HANDOFF.md` still named 1024 dimensions. Updated on 2026-12-10.
