# Traceability matrix

Each requirement of the Sprint 0 report (user stories US-xx and non-functional requirements
NFR-xx) mapped to the decision behind it, the code that implements it and the tests or
evaluation that verify it. State as of 2026-12-10, `main` at `fdc670c`.

This table brings together links that were already spread across `docs/DECISIONS.md`,
the ADRs, the specs, the tests and `eval/`. Status: **Done** (built and verified),
**Partial** (built, with acceptance criteria still open), **Not started**.

## User stories

| Req ID | Requirement (testable) | Design / ADR | Code (file:symbol) | Test(s) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| US-01 | A regulation question gets an answer that cites the article and URL | ADR 0002, [spec](specs/regulation-answer/SPEC.md) | `backend/scripts/retrieve.py:retrieve`, `backend/scripts/answer.py:answer_question` | `test_retrieve*.py`, `test_answer.py`, `test_chat_endpoint.py`, `eval/run_retrieval_eval.py`, `eval/run_answer_eval.py` | Partial: Arabic done; AC-02 (English question answered in English) not measured; AC-04 measured at 8/10 expected articles cited, below 85% |
| US-02 | Say "I don't know" instead of guessing; decline out-of-scope | ADR 0002, ADR 0004 | `answer.py:FALLBACK_ANSWER`, `answer.py:numbers_not_allowed`, `backend/scripts/smalltalk.py:reply` | `test_answer.py`, `test_smalltalk.py`, `eval/run_answer_eval.py` (q11) | Partial: fallback and out-of-scope done; AC-03 needs 10 unanswerable questions, the set has 1 |
| US-03 | List a level of the student's major with codes, names, hours, prerequisites | ADR 0005, [spec](specs/study-plans/SPEC.md) | `backend/scripts/plans_answer.py:answer_plan_question`, `backend/scripts/plans.py` | `test_plans.py`, `test_plans_answer*.py`, `test_chat_plan.py`, `test_intent_plan.py` | Done for 7 CCIS plans (SWE, CE, CS, IS, 3 IT tracks) |
| US-04 | Exact prerequisite of a course from the table | ADR 0005, [spec](specs/study-plans/SPEC.md) | `plans_answer.py:answer_plan_question` | `test_plans_answer_questions.py` | Partial: AC-03 (closest codes for an unknown code) not built |
| US-05 | Exact date of an academic event; days left from today | ADR 0005, [spec](specs/calendar/SPEC.md) | `backend/scripts/calendar_answers.py:answer_calendar_question`, `days_left` | `test_calendar.py`, `test_chat_calendar.py`, `test_intent_calendar.py`, `test_fetch_calendar.py` | Done |
| US-06 | Orientation and FAQ answers | — | — | — | Not started (no orientation source ingested) |
| US-07 | Chat on phone and desktop, RTL, loading and retry, clickable citations | SD-12 | `frontend/src/components/chat/ChatScreen.tsx`, `Citations.tsx`, `PendingBubble.tsx` | `ChatScreen.test.tsx`, `ChatScreen.stream.test.tsx`, `Citations.test.tsx`, `Composer.test.tsx` | Partial: built; no Playwright test at 360 px |
| US-08 | Rate an answer | — | — | — | Not started |
| US-09 | Re-ingest a changed source with one command; skip an unchanged one | ADR 0003 | `backend/scripts/fetch_sources.py:run`, `backend/scripts/load_index.py` | `test_fetch_sources.py:test_run_skips_when_hash_is_unchanged`, `test_load_index.py` | Partial: per-step commands, not one command for the whole pipeline |
| US-10 | Run the evaluation set on every change | ADR 0002 | `eval/run_retrieval_eval.py`, `eval/run_answer_eval.py`, `eval/run_router_eval.py` | `test_retrieval_eval.py`, `test_answer_eval.py`, `test_router_eval.py` | Partial: router eval runs inside pytest; no CI pipeline posts scores on PRs |
| US-11 | Connect Edugate/LMS without giving the password; consent before reading | ADR 0001, [spec](specs/student-data/SPEC.md) | `extension/src/`, `frontend/src/lib/consent.ts`, `frontend/src/components/chat/ConsentCard.tsx` | `extension/test/`, `consent.test.ts`, `ConsentCard.test.tsx` | Done (tested against scrubbed fixtures) |
| US-12 | GPA and grades from the student's own data | ADR 0001 | `extension/src/readers/`, `backend/app/tools.py`, `backend/app/facts.py` | `test_tools.py`, `test_facts.py`, `test_with_data.py`, `extension/test/readers/` | Done |
| US-13 | Courses, assignments and deadlines | ADR 0001 | `extension/src/lms/`, `backend/app/tools.py` | `extension/test/`, `test_tools.py` | Done |
| US-14 | See and delete my data | ADR 0001 | `frontend/src/lib/chatStorage.ts` (local activity history) | `chatStorage.test.ts` | Partial: no server-side data to delete by design; no privacy page |
| US-15 – US-18 | Phase 3 write actions and their audit log | — | — | — | Not started |

## Non-functional requirements

| Req ID | Requirement | Evidence | Status |
| :--- | :--- | :--- | :--- |
| NFR-01 | ≥ 85% correct on the evaluation set | Answer eval 8/10 expected articles cited (`docs/eval-baseline.md`); set has 11 questions, not 100 | Not met |
| NFR-02 | 100% of knowledge answers cite a source | Every non-fallback answer cites; fallback answers cite nothing by design | Done |
| NFR-03 | Median < 5 s, p95 < 10 s | Answer eval median 1.6 s, p95 3.3 s; `/chat` median about 2 s warm; first request 9–16 s cold | Done warm; cold start exceeds it |
| NFR-04 | Arabic and English | Arabic built and measured; English templates exist for reasoning answers | Partial |
| NFR-06 | KSU passwords never reach the server | ADR 0001; extension reads in the student's session | Done |
| NFR-07 | Personal data only after consent, never logged | `test_privacy_audit.py`, `test_with_data.py`, `docs/phase2-privacy-evidence.md` | Done |
| NFR-09 | No secrets in the repository | `.gitignore` (`.env`), redaction in `apply_schema.py` and `load_index.py`, `test_apply_schema.py`; no secret scanning in CI | Partial |
| NFR-11 | Coverage ≥ 70%, every PR reviewed | Backend suite 1294 passing; coverage not measured | Partial |
| NFR-12 | LLM spending under 100 SAR/month | Cost estimated per eval run (`run_answer_eval.py`: $0.019 for 11 answers); small talk, plans, dates and verdicts make no model call (ADR 0004, ADR 0005); no monthly alert | Partial |

## What nothing in the code yet covers

US-06, US-08 and US-15 to US-18 have no code. CI (US-10 AC-01, NFR-09 secret scan,
NFR-11 coverage) and mutation testing are not set up. These are tracked in
`docs/risk-register.md`.
