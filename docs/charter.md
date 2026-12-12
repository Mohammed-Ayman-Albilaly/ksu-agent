# Project charter — KSU Agent

SWE 485 Milestone 1, part 1. Built from the Sprint 0 report (11–22 October 2026,
document version 1.0); where the project has changed since, the change is stated and
points to its decision record. Requirements are in [`requirements.md`](requirements.md),
the architecture in [`architecture.md`](architecture.md).

## Problem

KSU students lose time searching the study and examination regulations, the study
plans, the academic calendar and two separate portals (Edugate and the LMS) for answers
that are scattered, long and mostly in Arabic PDFs. General AI chat tools answer these
questions fluently but without a source, and they cannot see the student's own record.

## Vision

> For KSU students who lose time searching regulations, study plans and portals, KSU
> Agent is a bilingual (Arabic/English) assistant that gives accurate, cited answers
> and, with the student's permission, reads and manages their academic data.
> — Sprint 0, §1.1

## Team and roles

| Member | Student ID | Sprint 0 role | Owner of |
| :--- | :--- | :--- | :--- |
| Ahmed Ali Alqahtani | 445102675 | Scrum Master | Agent core and backend; from Sprint 3 the Phase 2 extension, consent and reasoning |
| Sannad Alkhemali | 445101100 | Product Owner proxy | RAG and data: sources, ingestion, embeddings, evaluation set |
| Mohannad Alblali | 444101589 | QA and DevOps lead | Front end, CI, deployment |

The project supervisor (course instructor) is the Product Owner. Each area has one
owner and one backup (Sprint 0, §5).

## Scope

Three phases, each adding capability on the same chat:

| Phase | Scope | Data | Status on 2026-12-12 |
| :--- | :--- | :--- | :--- |
| 1. Knowledge | Regulations, study plans, academic calendar, orientation/FAQ | Public documents | Regulations, plans and calendar done; orientation/FAQ not started |
| 2. Personal read | GPA, grades, schedule, absences, exams, plan progress, LMS courses, deadlines, LMS grades | The student's own Edugate/LMS data, read-only, with consent | Done: nine read tools and six reasoning questions ([ADR 0001](adr/0001-phase2-data-access.md)) |
| 3. Personal actions | Add/drop, homework submission, email | Write, one action per confirmation | Not started |

Out of scope (Sprint 0, §9.1): collecting, storing or transmitting KSU passwords;
automated, batch or scheduled actions; native mobile apps and voice; features for staff
or other universities; an official Edugate/LMS integration unless KSU grants access.

## Success measures

| Measure | Target (Sprint 0) | Where it stands |
| :--- | :--- | :--- |
| Answer accuracy | ≥ 85% correct on a 100-question evaluation set | Not met: expected article cited on 66/90 (0.73) of the 100-question set; 10/10 unanswerable questions return the fallback ([eval baseline](eval-baseline.md)) |
| Citations | 100% of knowledge answers cite title, article and URL | Met for regulation answers; checked by `run_answer_eval.py` |
| Latency | Median < 5 s, p95 < 10 s | Answer pipeline: median 3.7 s, p95 14.2 s (p95 not met); API end to end not measured |
| Privacy | 0 KSU passwords on our servers; personal data only after consent, never logged | Met and tested ([privacy evidence](phase2-privacy-evidence.md)) |
| Cost | LLM spend < 100 SAR / month | Most routes make no model call ([ADR 0004](adr/0004-router-regex-then-classifier.md), [ADR 0005](adr/0005-exact-answers-from-tables.md)); spend not yet reported weekly |

## Stakeholders

| Stakeholder | Interest | Involvement |
| :--- | :--- | :--- |
| Project supervisor (Product Owner) | A demonstrable increment every sprint; safe handling of student data | Orders the backlog; accepts each phase; approved ADR 0001 on 2026-11-18 |
| KSU students | Fast, correct, cited answers; control over their own data | Real questions for the evaluation set; UAT |
| Deanship of E-Transactions and Communication | Edugate/LMS policy, security, privacy | Access request (Sprint 0, TF-11); no official access granted |
| Faculty | Genuine, confirmed submissions and emails (Phase 3) | Informed before Phase 3 |

## Milestones

| SWE 485 | Week | Content | Project sprint |
| :--- | :--- | :--- | :--- |
| M1 | 7 | Charter, requirements, traceability, architecture, ADRs | Sprints 0–1 (11 Oct – 5 Nov) |
| M2 | 10 | First implemented slice, tests, review pass | Sprints 1–2 (to 19 Nov) |
| M3 | 12 | QA, code review including security, evaluation | Sprint 3 (22 Nov – 3 Dec) |
| M4 | 14 | Release candidate, final report, demo, oral defense | Sprint 4 (6–17 Dec) |

## Constraints and assumptions

- No official Edugate/LMS API or OAuth access (Sprint 0 R-01, D-02): Phase 2 reads in the
  student's own browser session through an extension.
- The model is reached through the DevAI gateway with one project key; the chat model is
  pinned by name ([AGENTS.md](../AGENTS.md)).
- Free hosting (Render) wipes its disk on every deploy and restart, so persistent data
  lives in Supabase Postgres (index: [ADR 0003](adr/0003-pgvector-on-supabase.md); accounts:
  `backend/db/002_auth.sql`).
- Sprint 0 assumptions A-01 to A-06 (public documents usable with attribution, supervisor
  sponsors the access request, budget fits) are unchanged; the access request (A-03)
  has not led to official access (risk register R-01).
