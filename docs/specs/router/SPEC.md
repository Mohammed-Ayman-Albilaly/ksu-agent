# SPEC: Question router

Status: retroactive (written 2026-12-10 from merged code; see `docs/specs/README.md`).
Requirements: US-01, US-02 AC-02, US-12, US-13. Decision: ADR 0004.

## Goal

Send every question to exactly one answer path (small talk, a student-data tool, a
reasoning question, a study plan, the calendar, or the regulation) before any model
writes an answer.

## Acceptance criteria (Given–When–Then)

- Given «هلا والله» or «شكرا لك», When it is asked, Then it gets a fixed reply with `basis: "smalltalk"`, no retrieval and no model call.
- Given «وش رايك بالهلال؟», When it is asked, Then the reply says what the assistant covers instead of answering from the regulation.
- Given «متى الفاينل حقي؟», When it is asked, Then the response is `{type: "tool", tool: "get_final_exams"}` and no value is read on the server.
- Given «اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟», When it is asked, Then it goes to the regulation, not to `get_final_exams` (a rule word outranks the bare word «الفاينل»).
- Given a question the patterns do not recognise, When it is asked, Then one short classifier call names the route, and an unknown or malformed reply falls back to the regulation.
- Given every row of `eval/phase2_router.json` and `eval/phase2_router_heldout.json`, When `test_router_eval.py` runs, Then every row gets its expected route (107/107 and 33/33 on 2026-12-10).

## Constraints

- Order is fixed in `app/main.py::_route`: small talk → follow-up rewrite → regex tools → plan table → calendar table → classifier → regulation.
- The regex decides first and is never second-guessed by the classifier.
- Only the route name is logged, never the question.
- A reasoning route is bound to its question by a signed route token (`app/route_token.py`).

## Non-goals

- No question is split across two routes (see Extensions).
- The classifier never answers; it only names a route.

## Input / output contract

Input: the student's message and the earlier turns. Output: one of `ChatResponse`
(smalltalk, plan, calendar, regulation), `ToolResponse` (`{type: "tool", tool}`) or
`ReasonResponse` (`{type: "reason", tools, route_token}`), as in `docs/api-contract.md`.

## Worked example

Input: «متى ينتهي الفصل الأول»
Output: `basis: "calendar"`, answered from the calendar table with no model call.

Input: «كم معدلي؟»
Output: `{type: "tool", tool: "get_gpa"}`.

## Definitions

- **Route**: the name of the answer path, such as `get_gpa`, `reason:academic_warning`, `plan`, `calendar`, `smalltalk` or the regulation.
- **Held-out set**: router questions the patterns were not written against, used to catch over-fitting.

## Plan

Regex patterns per route in `app/tools.py`, `app/intent.py` and `scripts/smalltalk.py`;
a JSON classifier for the rest; a router evaluation that every change must keep at 100%.

## Source files in scope

`backend/app/{main,intent,tools,followup,route_token}.py`, `backend/scripts/smalltalk.py`,
`backend/scripts/calendar_answers.py::is_calendar_question`, `eval/phase2_router*.json`.

## Extensions

- A rule word that is not in the veto list, together with a date word, can still reach the exam tool (for example «متى الفاينل للطالب الممنوع؟»). Adding such phrasings to the eval set comes before widening the list.
- Questions that need two sources need a route that can call more than one answer path.
