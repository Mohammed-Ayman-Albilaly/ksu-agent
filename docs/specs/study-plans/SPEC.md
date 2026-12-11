# SPEC: Study plans

Status: retroactive (written 2026-12-10 from merged code; the design that preceded it is
`docs/superpowers/specs/2026-11-24-study-plans-design.md`).
Requirements: US-03, US-04. Decision: ADR 0005 (SD-19).

## Goal

Answer questions about the CCIS study plans (Software Engineering, Computer Engineering,
Computer Science, Information Systems, and the three Information Technology tracks) (levels, courses, credit hours, prerequisites, electives, totals) exactly as
the plan table states them, with no model call.

## Acceptance criteria (Given–When–Then)

- Given the SWE plan is loaded, When a student asks «وش مواد المستوى الخامس في هندسة البرمجيات», Then every course of level 5 is listed with code, name and hours.
- Given a course that has a prerequisite, When a student asks for it, Then the prerequisite codes come from the table and the answer cites the plan source.
- Given a course with an hours gate (graduation project 1 needs 95 completed hours), When it is asked, Then the answer states the gate and says the level is a suggestion.
- Given a programme or level that does not exist, When it is asked, Then the answer says so and does not guess.
- Given a plan whose rows do not add up to its stated total, When it is loaded, Then it is refused (`test_plans.py`: every plan balances and carries no defect).
- Given a programme name without «ال» (هندسة برمجيات), When it is asked, Then it is recognised.

## Constraints

- Answers are built in code from the CSV set in `data/incoming/` (tracked in git so a deployment has it); the model is never called for a plan answer.
- Every answer names whose plan it is and its source, and warns when the source is not the university's own publication.
- Latin digits and the word «ساعات», not «CH».

## Non-goals

- Programmes outside CCIS.
- Checking a student's own progress against the plan (that is `get_plan_progress`, a student-data tool).
- Suggesting the closest course code for an unknown code (US-04 AC-03), not built.

## Input / output contract

Input: a question the router sends to the `plan` route. Output: `ChatResponse` with
`basis: "plan"` and one citation to the plan's source URL.

## Worked example

Input: «وش متطلب مشروع التخرج 1» (programme SWE)
Output (from `plans_answer.py`, 2026-12-10):

```
هاب 496 — مشروع تخرج (1)، 3 ساعات، في مستوى 7 من خطة هندسة البرمجيات.
المتطلبات السابقة: هاب 321.
يحتاج 95 ساعة مكتملة، فمستوى 7 اقتراح وليس قيدًا: تأخذه متى ما كملت الساعات، وغالبًا في آخر فصل أو في الصيف.
الخطة من مبادرة صاد 1445هـ — ليست المنشورة من الجامعة.
```

## Definitions

- **Elective pool**: a group of electives listed once with its required hours, not course by course.
- **Hours gate**: a minimum of completed hours a course requires, separate from its prerequisites.

## Plan

Read the hand-supplied CSV set in `data/incoming/` into a table and validate the totals
(`plans.py`), answer from the table (`plans_answer.py`), route with `intent.detect_plan_route`.

## Source files in scope

`backend/scripts/{plans,plans_answer}.py`, `data/incoming/*.csv`,
`backend/app/intent.py::detect_plan_route`, `backend/app/main.py::_plan_answer`.

## Extensions

- More programmes are another CSV file and another row in `data/incoming/plans-meta.csv`.
- The table could move into Postgres beside the index (SD-17, SD-19).
