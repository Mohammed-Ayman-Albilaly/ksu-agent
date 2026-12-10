# AGENTS.md — project rules for KSU Agent

Read this file before any change. It holds the project-wide rules every coding assistant
(DevAI Cloud, Claude Code or any other) and every team member follows. Rules for one
feature live in that feature's `docs/specs/<feature>/SPEC.md`, not here.

This file is guidance: an assistant can still ignore it. The rules that must hold are
also enforced by a test or a gate, named in the last column of the tables below.

## What the project is

A cited assistant for KSU CCIS undergraduates. It answers from public KSU sources (the
study and examination regulation, the academic calendar, the CCIS study plans) and, with the
student's consent, from the student's own Edugate and LMS pages read in their browser.

| Part | Where | Stack |
| :--- | :--- | :--- |
| Backend API | `backend/app/`, `backend/scripts/` | Python 3.12, FastAPI, LangChain, psycopg 3 |
| Frontend | `frontend/` | Next.js 15, TypeScript, Tailwind |
| Browser extension | `extension/` | Chrome Manifest V3, TypeScript |
| Vector index | Supabase Postgres + pgvector, or `data/processed/index/*.npz` | chosen by `INDEX_BACKEND` |
| Evaluation sets | `eval/` | golden questions with expected articles and routes |

The documents that explain why the system is the way it is:

- Requirements and risks: the Sprint 0 report, mapped in `docs/traceability.md` and `docs/risk-register.md`.
- Decisions: `docs/DECISIONS.md` and the ADRs in `docs/adr/`.
- One spec per feature: `docs/specs/`.
- AI use: `AI_USE_DISCLOSURE.md` (what was asked and how it was verified) and `docs/prompts/` (the raw prompts).

## Rules

| Area | Rule | Enforced by |
| :--- | :--- | :--- |
| Dependencies | No new dependency without the team's approval. Pin the version in `backend/requirements.txt` or `package.json`. | PR review |
| Model calls | Every model call goes through the gateway seam in `backend/scripts/gateway.py`. The chat model is pinned by name, never by an alias. Send `reasoning_effort: none`. Ask for `json_object`, never `json_schema` (the gateway does not offer structured output). | `test_gateway.py` |
| Embeddings | The query and the index use the same model and the same dimensions, read from `backend/config/embeddings.toml`. A mismatch is an error, never a silent fallback. | `test_retrieve.py`, `test_load_index.py` |
| Grounding | A regulation answer quotes only the articles retrieved for it and cites them. When the articles do not support an answer, it returns `FALLBACK_ANSWER`, never a guess. | `test_answer.py`, `run_answer_eval.py` |
| Numbers | A number in an answer comes from the source or from code (`facts.py`, the calendar, the plan tables), never from the model. | `test_answer.py`, `test_facts.py` |
| Exact data | Dates and study-plan rows are answered from tables in code, with no model call. | `test_calendar.py`, `test_plans_answer*.py` |
| Personal data | A student's Edugate/LMS values are read only after consent and only in the browser. The server never stores them and never writes them to a log line or an error body. | `test_privacy_audit.py`, `test_with_data.py` |
| Credentials | KSU passwords never reach the server. | ADR 0001, extension review |
| Secrets | No secret in the repository, a prompt, a log or an error message. `.env` is git-ignored. Scripts that read `DATABASE_URL` redact it in errors. | `.gitignore`, `test_apply_schema.py` |
| Routing | A change to `backend/app/tools.py`, `intent.py` or `smalltalk.py` keeps the router evaluation at 100%. | `test_router_eval.py` (`eval/phase2_router.json`, `eval/phase2_router_heldout.json`) |
| Retrieval | A change to retrieval or the index is measured with `eval/run_retrieval_eval.py` before and after, and the numbers go in the PR. hit@k must not drop without a written reason. | PR review, `docs/eval-baseline.md` |
| Tests | Every change ships with tests: one for the behaviour and one for a failure path. The full suite passes before a PR: `python -m pytest backend/tests -q`. | PR review |
| Eval sets | Rows in `eval/*.json` are only added, never edited or removed to make a change pass. | PR review (check the diff) |

## Workflow

1. Write or update the feature's `SPEC.md` before generating code.
2. Work on a short-lived branch per unit of work. `main` is protected: every change goes through a PR.
3. Append the exact prompt you gave the assistant to `docs/prompts/prompts-log.md`.
4. Run the tests and the evaluation that the change touches.
5. Add one row to `AI_USE_DISCLOSURE.md`: what you asked, what you changed after review, and how you verified it.
6. The assistant runs no git command unless a team member asks for that command in that step.

## Known traps

- `echo` in cmd writes Arabic in the console code page, not UTF-8. Build JSON request bodies with Python.
- Arabic-Indic digits from PyMuPDF are in visual order and must be reversed (`parse_source.fix_arabic_digits`). Digits in HTML are in logical order and must not be.
- The gateway changed the embedding model's dimensions once (1024 → 768) without notice. If dense retrieval fails with a dimension error, re-embed and reload; do not cut the vectors.
- The first request after a start takes 9–16 s while the index and the model client load.
