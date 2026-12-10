# AI use disclosure — KSU Agent

One row per non-trivial AI assist, in the SWE 485 format. This is the project's
provenance record: what we asked an AI tool to do, what we changed after reviewing
its output, and the independent check that shows the result is right.

The exact prompts are kept verbatim in `docs/prompts/prompts-log.md` (prompts to the
coding agent) and `docs/prompts/subagent-prompts-log.md` (briefs to its sub-agents). This
file adds what the prompt log does not hold: the review and the verification. Each row
names its prompt numbers and its commit.

Rows dated before 2026-12-09 were reconstructed on 2026-12-10 from the prompt log, the
commits and the tests added with them; their authors should confirm the last two columns.
Rows from 2026-12-09 on were recorded from the checks as they were run.

**Autonomy rung** (SWE 485, week 1): 1 completion, 2 inline assistant, 3 IDE automation,
4 autonomous agent, 5 multi-agent system.

## Oversight gate, asked before accepting each row

1. **Autonomy**: which rung (1–5) is this running at?
2. **Blast**: if this is wrong, what breaks, and how reversible is it?
3. **Evidence**: what independent check (tests, eval, a run) proves it works, without relying on the model's own say-so?
4. **Ownership**: can I explain and defend every change here in an oral defense?

If the blast is high or the evidence is missing, drop a rung or add a check before accepting.

## Log

| Date | Task / file | Tool & mode (rung) | What I asked | What I changed after review | How I verified |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-11-07 | Repo scaffold, `.gitignore`, `README.md`, `docs/DECISIONS.md` (`397fe25`) | DevAI Desktop, agent (4) | Prompts 1–3: initialise the repo, ignore secrets and raw data, record every Sprint 0 decision with "not stated" for unknown fields | Required "never guess" for missing fields | Every row cites its Sprint 0 section; unknown fields say "not stated" |
| 2026-11-07 | Source download with hash (`fetch_sources.py`, `fdfdc28`) | DevAI Desktop, agent (4) | Prompt 4: download the regulation PDF, record URL, date and hash, read the URL from a config file | — | `test_fetch_sources.py`; a second run skips the unchanged file |
| 2026-11-09 | PDF parsing and cleaning (`parse_source.py`, `5f73362`) | DevAI Desktop, agent (4) | Prompts 5–7: extract text per page, NFKC, remove tatweel | Replaced pypdf with PyMuPDF after reading the extracted text (prompt 6) | `test_parse_source.py`; pytest run (prompt 7) |
| 2026-11-09 | Chunking per article (`chunk_source.py`, `a340d1c`) | DevAI Desktop, agent (4) | Prompts 8–9: split on «المادة <ordinal>» headings | — | `test_chunk_source.py`; pytest run (prompt 9) |
| 2026-11-09 | Embedding (`embed_chunks.py`, `e1c63cd`) | DevAI Desktop, agent (4) | Prompts 10–11: embed chunks, count tokens and cost | Chose to split only over-long chunks and repeat the heading in each part (prompt 11) | `test_embed_chunks.py` |
| 2026-11-10 | Retrieval and the golden set (`retrieve.py`, `eval/questions_regulation.json`, `8a460a2`) | DevAI Desktop, agent (4) | Prompts 12–17: top-k cosine retrieval; 10 golden questions with expected articles | Noticed an exact match scored 0.56 and required query normalisation (prompts 13–15) | `test_retrieve.py`; `run_retrieval_eval.py` hit@k |
| 2026-11-10 | Cited answers (`answer.py`, `3baf0d0`) | DevAI Desktop, agent (4) | Prompts 18–20: answer only from retrieved articles, with citations | Found reversed Arabic-Indic digits (٪٥٧ for 75) and required a fix (prompt 19) | `test_answer.py`, `test_parse_source.py`; pytest run (prompt 20) |
| 2026-11-11 | Hybrid retrieval (`retrieve.py`, `92a8afa`) | DevAI Desktop, agent (4) | Prompts 21–22: BM25 fused with dense by RRF | — | `test_retrieve_hybrid.py`; hit@k compared before and after (ADR 0002) |
| 2026-11-12 | Answer-level eval (`run_answer_eval.py`, `6b8a4c8`) | DevAI Desktop, agent (4) | Prompt 23: record citations, expected article, latency, cost | — | `test_answer_eval.py`; results in `docs/eval-baseline.md` |
| 2026-11-12 | CORS and validation codes (`main.py`, `ba4ff89`) | DevAI Desktop, agent (4) | Prompt 24: exact origin, never "*" | — | `test_chat_endpoint.py` |
| 2026-11-14 – 2026-11-21 | Frontend chat, auth, Phase 2 extension, reasoning, router (PRs #11–#25) | DevAI Desktop | Not in the prompt log | To be completed by the author of each PR | Tests added in each PR (`test_auth.py`, `test_tools.py`, `test_facts.py`, `test_with_data.py`, `test_privacy_audit.py`, `test_router_eval.py`, `extension/test/`); ADR 0001 |
| 2026-11-24 | Gateway provider seam (PR #26) | DevAI Desktop with sub-agents (5) | Tasks 1–6 in `subagent-prompts-log.md` | A code review found 7 issues; only the verified ones were fixed (task 6) | `test_gateway.py`; retrieval eval with the new embedder (`docs/eval-baseline.md`) |
| 2026-11-27 – 2026-11-29 | Study plans from CSV (`plans.py`, `plans_answer.py`, `e81c25d`, `f29c266`) | DevAI Desktop, agent (4) | Prompts 25–26: read the plan from CSV, answer from the table | Found offline that ordinal levels and «مشروع التخرج 1» failed, and sent them back (prompt 26) | `test_plans.py` (every plan balances); `test_plans_answer*.py` |
| 2026-11-30 | Electives, wording, calendar (`86ea207`, `339e38c`) | DevAI Desktop with Developer sub-agent (5) | Prompts 27–29: elective pools, «ساعات», the calendar table | Decided the nearest-event answer must name the event (prompt 29) | `test_calendar.py`, `test_chat_calendar.py` |
| 2026-11-30 | Calendar fixes, follow-ups, small talk, streaming (`4ca1f07` – `cec9178`, PR #32) | DevAI Desktop with Developer sub-agent (5) | Prompts 30–34 | Found live: «متى يبدا الترم الثاني» answered the wrong event; «شكرا لك» and «وش رايك بالهلال؟» got the regulation fallback; two calendar routing misses. Each went back with the exact question (prompts 30, 32, 34) | `test_followup.py`, `test_smalltalk.py`, `test_chat_stream.py`, `test_intent_calendar.py`; frontend `ChatScreen.stream.test.tsx` |
| 2026-12-09 | Re-embed at 768 dimensions (PR #33) | DevAI Cloud, Developer agent, driven by Claude Code (5) | Prompt 35: set 768, re-embed ref-01 | — | Retrieval eval: hybrid hit@1 0.60 / hit@3 0.70 / hit@5 0.80; the drop from 0.70 at hit@1 recorded in ADR 0002 |
| 2026-12-09 | Postgres schema (`001_chunks.sql`, `apply_schema.py`, PR #34) | DevAI Cloud, Developer agent, driven by Claude Code (5) | Prompt 36: tables, RLS, apply script that never prints the URL | — | Checked in the database: both tables, RLS on, no policy, `vector(768)`; second apply succeeded; 1201 tests passed |
| 2026-12-09 | Loader (`load_index.py`, PR #35) | DevAI Cloud, Developer agent, driven by Claude Code (5) | Prompt 37: load in one transaction, refuse disagreeing files | — | 75 rows; largest difference between database and file vectors 0.0; texts and article numbers identical; reload kept 75 rows; 1224 tests passed |
| 2026-12-09 | Retrieval from Postgres (`postgres_index.py`, `retrieve.py`, PR #36) | DevAI Cloud, Developer agent, driven by Claude Code (5) | Prompt 38: `INDEX_BACKEND` setting, default `npz` | — | Top 5 identical on both backends for all 10 questions in 3 modes; live `/chat` on both; 1263 tests passed |
| 2026-12-10 | Final-exam routing (`tools.py`, PR #37) | DevAI Cloud, Developer agent, driven by Claude Code (5) | Prompt 39: a rule question about the final must reach the regulation | Removed the bare word «الفاينل» from the exam pattern; added 6 router eval rows (additions only, checked in the diff) | Router eval 107/107, held-out 33/33; 1294 tests passed; asked live: q2 cites article 32, «متى الفاينل حقي؟» still goes to the exam tool |
| 2026-12-10 | Course documents: `AGENTS.md`, `docs/specs/`, ADRs 0002–0005, `docs/traceability.md`, `docs/risk-register.md`, this file, `docs/REVIEW.md` | Claude Code, agent (4) | Reorganise the existing decisions, prompts, requirements and evidence into the SWE 485 artefacts; no code change | — | Each number and file name checked against the repository, the eval output and the Sprint 0 report; to be read and approved by the team before merge |
