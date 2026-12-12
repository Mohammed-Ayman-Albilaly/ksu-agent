# Review passes

A second-pass review of work an agent did, in the SWE 485 format: what the agent did,
what we checked, what we found, and what we fixed. Only verified findings were fixed.
Newest first. From 2026-12-12 each finding carries its [rubric](review-rubric.md) check and
verdict; the entries for Phase 2 (2026-11-18 to 2026-11-21) were written on 2026-12-12 from
the review record of that work, with the commits that show each fix
([two-commit trail](two-commit-trail.md)).

## 2026-12-12 — Security review of the deployed system

**What was reviewed.** The backend's endpoints, authentication, route token and data
block; the extension's manifest and message handling; the web app's configuration; the
dependencies. Full report: [`security-review.md`](security-review.md).

**What we checked.** Every path in scope against rubric sections C and D; `pip-audit`;
`npm audit`; a pattern scan of the git history for secrets; the privacy audit.

**What we found.**
- **FAIL, C2 (fixed):** the 20 KB limit on `/chat/with-data` compared `request.url.path`,
  which Starlette rebuilds from the `Host` header; `Host: testserver/x` let a 25 KB data
  block reach the model (200 on the old code). The check now reads `scope["path"]` (`c28804e`); the
  test returns 422 on the fix.
- **WARN, C8:** Starlette 0.49.3 (five advisories; the reachable one is closed by the fix
  above) and PostCSS inside Next 15.5 (build time only). Upgrades planned (R-18).
- **WARN, C9:** no login throttle, no per-user cap on model calls (R-17).
- **WARN:** e-mail verification off in production; `localhost:3000` allowed by the
  released extension; no frame or content-security headers; `/docs` public.
- 14 checks PASS, with evidence in the report.

## 2026-12-12 — Mutation testing of `facts.py`

**What the agent did.** `facts.py` was written by DevAI in PR #23 (raw commits
`fff2b15`, `ddd7def`).

**What we checked.** mutmut on `facts.py` against its 85 tests:
[mutation report](mutation-report.md).

**What we found.**
- **B4 WARN → PASS:** 148 of 567 mutants survived (73.9%): boundaries at a threshold,
  output keys, English fields and Arabic counts were untested. 61 tests added; 97.0%, the 17
  survivors left are equivalent and explained.
- **FAIL, A3 (fixed):** `_free_blocks` offered free time after the due time (`ac07fe6`).
- `DAY_NAMES` was dead code; removed.

## 2026-11-21 — Fallback classifier and route token (PR #25)

**What the agent did.** DevAI added a small classifier (`intent.py`) for questions the
patterns miss.

**What we checked.** A reasoning question routed by the classifier, end to end.

**What we found.**
- **FAIL, A1 (fixed):** `/chat/with-data` re-ran only the patterns, so it refused a question
  the classifier had routed. Required an HMAC route token binding the route to the question
  and the student (`route_token.py`).
- Router eval with the real model, three repeats: 101/101 and 33/33 held out; no regulation
  question sent to a reasoning route. 740 backend tests.

## 2026-11-20 — Privacy audit and router evaluation (PR #24)

**What the agent did.** Tests proving ADR 0001's rules; a router evaluation set.

**What we checked.** 33 new questions DevAI had not seen.

**What we found.**
- **FAIL, E2 (fixed in PR #25):** 22/33 on the held-out questions: the patterns were
  overfitted to their own set.
- **FAIL, D2 (fixed, `1ae2aa5`):** FastAPI's own 422 body repeated the offending input, and
  an error in the facts was a 500 whose logged traceback could carry a value. Both answer
  paths now answer with a code only.
- **FAIL, D2 (fixed, `e241d4b`):** the chat was written to `sessionStorage` as handed over, so
  a tool's payload could have been stored.

## 2026-11-20 — Reasoning questions (PR #23)

**What the agent did.** `/chat/with-data`, the consent card, and the model explaining the
student's data against the regulation.

**What we checked.** Real questions on Ahmed's own data.

**What we found.**
- **FAIL, A2 (fixed):** the model said a course was over 25% absence (the maximum was 15%)
  and that Ahmed was under academic warning (GPA 4.9; the regulation states no threshold).
  Verdicts are now computed in `facts.py` and answered from templates with no model call.
- **FAIL, A1 (fixed):** "over the term load" ignored article 24's exception (up to 24 hours
  with approval).
- **FAIL, A3 (fixed, `9ee84f6`):** the week plan was one day late (`isoweekday` against
  Edugate's 1 = Sunday), and the tests had the same mistake.
- **FAIL, C4 (fixed, `1c4102a`):** a course name containing `</student_data>` closed the
  data block.

## 2026-11-19 — Edugate and LMS readers (PRs #18–#22)

**What the agent did.** The GPA reader, five Edugate readers and three LMS readers.

**What we checked.** Each reader on Ahmed's real pages (`check:real`, `lms-check.js`),
not only on fixtures.

**What we found.**
- **FAIL, A4 (fixed, `0a5b72b`, `5c430e9`):** the GPA came from the wrong term.
- **FAIL, A4 (fixed, PR #21):** the absences table is not `warningTable`; times are 12-hour;
  one cell can hold two slots; summing the plan's remaining rows counted every elective.
  In Chrome every page failed: Edugate first returns an 850-byte self-submitting form,
  now replayed once.
- **FAIL, E1 (fixed, `732a1a8`):** the LMS readers used fields the API does not have.
- **FAIL, A1 (fixed):** 2 of 9 LMS router phrases matched.

## 2026-11-18 — Page map, contract and extension skeleton (PRs #15–#17)

**What we found.**
- **FAIL, C5 (fixed before commit):** the fixture checker held Ahmed's name and student
  ID; moved to the `KSU_PRIVATE_TERMS` environment variable.
- **FAIL, C10 (fixed):** the skeleton added `web_accessible_resources`; removed, with an
  esbuild bundle instead.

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
