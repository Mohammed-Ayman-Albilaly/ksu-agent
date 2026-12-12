# Requirements package — KSU Agent

SWE 485 Milestone 1, part 2 (weeks 4 and 6). The requirements are the Sprint 0 report's
(§2, version 1.0), kept with their IDs so that [`traceability.md`](traceability.md),
the [specs](specs/README.md) and the ADRs keep pointing at the same items. This file adds
what M1 asks for on top: a review of each requirement against the quality criteria and a
**correction log** of what was wrong, missing or not testable, and what was changed.

**How the requirements were written.** The Sprint 0 report was drafted with an AI
assistant (Claude) from the team's working document ("KSU Agent — Sprint 0", REF-12) and
the course template, then reviewed by the team. The review below was done on 2026-12-12
against the week 6 criteria, using what building Phases 1 and 2 taught us. A requirement
that was a fluent sentence but not a checkable one is exactly what week 6 warns about,
so each correction says which criterion it failed.

Criteria (week 6): **correct**, **complete**, **consistent**, **feasible**, **testable**,
**traceable**. Priority: MoSCoW 1 Must, 2 Should, 3 Could, 4 Would.

## Functional requirements (user stories)

| ID | Requirement | Priority | Phase | Status (traceability) |
| :--- | :--- | :--- | :--- | :--- |
| US-01 | Ask a regulation question in Arabic or English; get an answer citing the article and URL | 1 | 1 | Partial: Arabic done; English answer not measured |
| US-02 | Say "I don't know" and name the responsible office instead of guessing; decline out-of-scope | 1 | 1 | AC-03 met: 10/10 unanswerable questions return the fallback with no citation |
| US-03 | View a major's study plan by level: codes, names, hours, prerequisites | 1 | 1 | Done for 7 CCIS plans |
| US-04 | Look up a course's exact prerequisite | 1 | 1 | Partial: no nearest-code suggestion for an unknown code |
| US-05 | Exact dates of academic calendar events | 1 | 1 | Done |
| US-06 | Orientation and FAQ answers | 2 | 1 | Not started (no source ingested) |
| US-07 | Chat on phone and desktop, RTL Arabic | 1 | 1 | Partial: built; no 360 px end-to-end test |
| US-08 | Rate an answer | 2 | 1 | Not started |
| US-09 | Re-ingest updated documents with one command; track source versions | 1 | 1 | Partial: one command per step |
| US-10 | Run the evaluation set on every change and report the score | 1 | 1 | Partial: CI runs the router set; retrieval and answer sets need the model key and run by hand |
| US-11 | Connect Edugate/LMS without giving the password to KSU Agent | 1 | 2 | Done (browser extension, [ADR 0001](adr/0001-phase2-data-access.md)) |
| US-12 | My GPA and this term's grades | 1 | 2 | Done (+ reasoning questions, see C-10) |
| US-13 | My courses, assignments and deadlines | 1 | 2 | Done |
| US-14 | See what was read; disconnect and delete it | 1 | 2 | Partial: activity history and Disconnect in the extension; no privacy page on the site |
| US-15 | Registration assistant with confirmation | 2 | 3 | Not started |
| US-16 | Submit homework after confirmation | 3 | 3 | Not started |
| US-17 | Email an instructor after approval | 3 | 3 | Not started |
| US-18 | Log every action for review | 1 | 3 | Not started |

Acceptance criteria are in Given–When–Then form in Sprint 0 §2.4 and, for built
features, in each [`docs/specs/*/SPEC.md`](specs/README.md).

## Nonfunctional requirements

| ID | Requirement (as corrected) | How it is verified | Status |
| :--- | :--- | :--- | :--- |
| NFR-01 Accuracy | ≥ 85% of regulation questions retrieve the expected article in the top 5 and cite it, on the evaluation set | `run_retrieval_eval.py`, `run_answer_eval.py` | Not met: expected article cited on 66/90 (0.73) of the 100-question set, 2026-12-12 |
| NFR-02 Traceability | 100% of regulation answers cite title, article and URL | `run_answer_eval.py` | Met |
| NFR-03 Performance | Median time to the first streamed token < 5 s; p95 full answer < 10 s | Timed run against staging | Partial: answer pipeline median 3.7 s, p95 14.2 s on 100 questions (p95 not met); API end to end not measured |
| NFR-04 Language | Every feature works in Arabic and English | Per story, tests in both languages | Partial |
| NFR-05 Usability | Works from 360 px to desktop; 3 students finish 5 tasks unaided | Usability session; Playwright | Not done |
| NFR-06 Credentials | 0 KSU passwords sent to or stored on our servers | `manifest.test.ts`, privacy audit | Met |
| NFR-07 Privacy | Personal academic values are never stored on the server or logged; read only after consent; Disconnect deletes everything the extension stored | `test_privacy_audit.py`, `storage.test.ts` | Met |
| NFR-08 Safety of actions | Every write action needs explicit confirmation and is logged | Tests per write tool | Phase 3, not started |
| NFR-09 Secrets | No secret in the repository; a secret scan runs on every pull request | `.github/workflows/ci.yml` (gitleaks) | Added 2026-12-12 |
| NFR-10 Availability | Staging available ≥ 95% during UAT and reviews | Health check of the Render URL | Not monitored |
| NFR-11 Maintainability | Backend coverage ≥ 70%; every pull request reviewed by another member | CI coverage gate; branch protection | Coverage 86%, gated in CI; review rule not enforced by branch protection yet |
| NFR-12 Cost | LLM spend < 100 SAR / month | Gateway usage | Most routes make no model call; spend not reported |

## Correction log

| # | Requirement | Criterion failed | What was wrong | Correction |
| :--- | :--- | :--- | :--- | :--- |
| C-01 | NFR-01 | Testable | "Answers judged correct" named no judge and no rule, so no run could pass or fail it | Measured as the expected article retrieved and cited (hit@k) on the golden set; free-text correctness stays a human spot check |
| C-02 | NFR-07, US-14 AC-02 | Correct, consistent | "Deleted within 24 hours of disconnect" assumed the server stores personal data. The design stores none (ADR 0001, rule 2), so the requirement described a system we did not build | Restated: never stored on the server or logged; the extension's Disconnect deletes its local data at once |
| C-03 | US-02 AC-01 | Consistent | Required a "retrieval confidence threshold". Cosine scores of the two embedders are not comparable, and the fallback is decided by whether the cited articles support the answer | Restated as: when the retrieved articles do not support an answer, the fixed fallback is returned with no citation (`answer.py`, regulation-answer SPEC) |
| C-04 | US-12 AC-02 | Feasible | "This term's grades" assumed any term can be read. Edugate's results page opens on the current term; another term needs a form post | Scope: the term Edugate shows; an empty grade is "not recorded yet", never guessed |
| C-05 | US-13 | Complete | Students also ask about their schedule, absences, final exams and remaining hours; none was a requirement | Added as Phase 2 read tools: `get_schedule`, `get_absences`, `get_final_exams`, `get_plan_progress`, `get_lms_grades` ([api-contract](api-contract.md)) |
| C-06 | US-12, US-13 | Complete | No requirement covered questions that combine the student's data with a rule ("can I graduate next term?") or how consent works for them | Added: reasoning questions with consent per question, facts computed in code, verdicts from templates ([phase2-reasoning](phase2-reasoning.md)) |
| C-07 | TF-09, §7.1 | Correct (a design inside a requirement) | "Agent tool-calling loop" prescribed a solution. In practice the model invented numbers and a verdict when it chose and combined tools | Replaced by a router (patterns, then a small classifier) and fixed pipelines ([ADR 0004](adr/0004-router-regex-then-classifier.md)); see [architecture](architecture.md) |
| C-08 | TF-08 | Feasible | "Structured SQL tables" for the calendar and plans; the sources arrive as tables in PDFs and pages, and the team owned no schema work in Phase 1 | Versioned CSV/JSON tables read in code ([ADR 0005](adr/0005-exact-answers-from-tables.md)); Postgres used for the index and accounts |
| C-09 | NFR-03 | Testable | "Response time" was undefined once answers stream | Split into time to first token and time to full answer |
| C-10 | Edugate day codes | Correct (an assumption) | The contract assumed 1 = Sunday without a source | Confirmed on a real Edugate schedule on 2026-11-20 |
| C-11 | US-10 | Feasible | "Run the evaluation set on every change" needs the model key in CI | The router evaluation runs in CI on every change; retrieval and answer evaluations stay manual until a CI secret is approved |
| C-12 | NFR-09, TF-03 | Traceable | Required a secret scan and CI, but no file implemented them | `.github/workflows/ci.yml`: three test suites, coverage gate, gitleaks |
| C-13 | US-01 AC-02, US-02 AC-03, NFR-01 | Testable (evidence missing) | The criteria are testable, but the evaluation set had 10 questions, no English question and one unanswerable question | Set grown to 100 on 2026-12-12: 90 answerable (17 English), 10 unanswerable (3 English); per-language hit@k reported ([eval baseline](eval-baseline.md)) |

## Open items

- NFR-01: expected article cited 0.73 on 100 questions against a 0.85 target. Hybrid
  hit@5 is also 0.73 (Arabic 0.79, English 0.47), so the misses are retrieval misses: try
  translating English questions to Arabic before retrieval, then a synonym list for
  student wording, and re-measure on the same set.
- NFR-03: p95 14.2 s; find the slow questions in the answer run.
- NFR-05, NFR-10: not measured yet.
- NFR-11: turn on branch protection on `main` so the CI checks and one review are required.
- Phase 3 requirements (US-15 to US-18, NFR-08) are unchanged and not started.
