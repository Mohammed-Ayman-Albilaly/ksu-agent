# ADR 0005 — Answer dates, study plans and verdicts from code, not from the model

| | |
| :--- | :--- |
| **Status** | Accepted |
| **Date** | 2026-11-20 (PR #23, verdict templates), 2026-11-27 to 2026-11-30 (study plans and calendar) |
| **Recorded** | 2026-12-10, in the MADR format; carries out Sprint 0 decision SD-19 |
| **Affects** | SD-19, US-03, US-04, US-05, US-12, NFR-01, NFR-02, R-04 |

## Context and problem

Dates, credit hours, prerequisites and a student's absence percentage have one right
value. A language model predicts text; it can write a plausible date or a rounded number
that is wrong. Quality scenarios: every date and every plan row in an answer matches the
official source exactly; the same question gets the same answer every time.

## Considered options

- **A. Put the calendar and plans into the RAG index** and let the model answer.
- **B. Tables in code**: parse each source into rows, answer with fixed templates, and call no model.
- **C. Tables plus the model** to phrase the rows.

## Decision

Chose **B** for the calendar (`calendar_answers.py`), the study plans
(`plans_answer.py`) and the reasoning verdicts (`facts.py` and templates in `answer.py`). The
model is called only to explain a regulation article, and a number it writes that is not in
the source is rejected.

## Consequences

- Positive: exact and repeatable answers; days left counted from today in Riyadh; a plan that does not add up is refused at load time.
- Cost and energy: no model call for these routes.
- Accepted downside: templates are rigid. A question the template does not cover gets a fixed sentence, not a flexible answer, and each new phrasing needs code and a test.
- Rejected: **A** because similarity search over dates and tables returns near matches, not exact rows (SD-19); **C** because the phrasing step can still change a number.
