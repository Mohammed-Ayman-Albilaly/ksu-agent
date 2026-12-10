# ADR 0004 — Route questions with patterns first, then a small classifier

| | |
| :--- | :--- |
| **Status** | Accepted |
| **Date** | 2026-11-20 (PR #23, patterns), 2026-11-21 (PR #25, classifier and route token) |
| **Recorded** | 2026-12-10, in the MADR format; replaces Sprint 0 decision SD-20 (a tool-calling loop) for routing |
| **Affects** | SD-14, SD-20, US-01, US-12, US-13, NFR-03, NFR-07, NFR-12, R-08, R-09 |

## Context and problem

One chat box receives greetings, regulation questions, plan and date questions, and
questions about the student's own data. Sending a personal question to the regulation, or a
rule question to a student-data tool, gives a wrong answer. Sprint 0 planned native tool
calling (SD-14, SD-20), but the gateway reports `tool_call: false`. Quality scenarios: every
row of the router evaluation sets gets its expected route; a routed question adds no more
than one short model call; the question text is never logged.

## Considered options

- **A. Native LLM tool calling** in an agent loop (SD-20).
- **B. A model classifier for every question.**
- **C. Regex patterns first, a JSON classifier only when no pattern matches**, and a signed route token for reasoning routes.

## Decision

Chose **C**. Patterns cost nothing and answer most questions with no model call; the
classifier covers wording the patterns miss; the route token stops `/chat/with-data`
from routing a second time with different data. Measured on 2026-12-10:
`eval/phase2_router.json` 107/107 and the held-out set 33/33.

## Consequences

- Positive: deterministic, testable routes; small talk, plans and dates cost no model call (R-09, NFR-12).
- Cost and energy: at most one short classifier call (`json_object`, `reasoning_effort: none`) when no pattern matches.
- Accepted downside: patterns are keyword lists that need maintenance. A bare word can send a rule question to a tool: «الفاينل» sent golden q2 to `get_final_exams` until PR #37. Every fix adds rows to the eval set first. A question needs one route; a question that needs two sources is not combined yet.
- Rejected: **A** because the gateway has no tool calling; **B** because every question would pay a model call and a model's route is not repeatable.
