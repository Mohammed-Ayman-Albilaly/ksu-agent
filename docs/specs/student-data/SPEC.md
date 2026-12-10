# SPEC: Student data with consent

Status: retroactive (written 2026-12-10 from merged code; the agreed design is ADR 0001,
`docs/phase2-page-map.md`, `docs/phase2-reasoning.md` and `docs/phase2-privacy-evidence.md`).
Requirements: US-11, US-12, US-13; NFR-06, NFR-07. Decision: ADR 0001.

## Goal

Answer a student's questions about their own Edugate and LMS data (GPA, grades,
schedule, final exams, absences, plan progress, assignments, LMS grades) without the
server ever holding the student's KSU password or keeping their values.

## Acceptance criteria (Given–When–Then)

- Given a factual question such as «كم معدلي؟», When it is asked, Then `/chat` returns only the tool name (`get_gpa`), and the extension reads the value in the student's own Edugate session and the website shows it. Nothing is sent to the server.
- Given a reasoning question such as «هل أنا قريب من الحرمان؟», When it is asked, Then `/chat` returns the tool names and a route token, and the website shows one consent card listing what would be sent.
- Given the student approves, When `/chat/with-data` is called, Then the numbers are computed in code (`app/facts.py`), a verdict is written from a fixed template with no model call, and the regulation articles it rests on are cited.
- Given the student cancels, When the card closes, Then nothing is sent and the answer says «لم يُرسل شيء إلى الخادم».
- Given a page that cannot be read, When a tool runs, Then the chat says which site to open and shows no card.
- Given any request, When the backend logs it, Then the log holds tool names, byte size and latency only, never the question or a value (`test_privacy_audit.py`).

## Constraints

- The extension reads in the student's own logged-in session (Chrome Manifest V3). KSU passwords never reach the server (NFR-06, R-02).
- Values live in the component only: never `localStorage`, `sessionStorage`, the URL or the message list.
- Consent is per question; there is no standing approval.
- Values inside the prompt are escaped and fenced in `<student_data>` so a course title cannot act as an instruction (R-08).

## Non-goals

- Writing to Edugate or the LMS (Phase 3, US-15 to US-18).
- Storing any student value on the server, so there is nothing to delete on disconnect (US-14 AC-02 holds by construction).

## Input / output contract

`docs/api-contract.md` and `docs/phase2-page-map.md`: `ToolResponse {type: "tool", tool}`,
`ReasonResponse {type: "reason", tools, route_token}`, and `POST /chat/with-data` with
`{message, route_token, data: {<tool>: <fields>}}`.

## Worked example

Input: «هل أقدر أتخرج الفصل القادم؟»
Output: `{type: "reason", tools: ["get_plan_progress", "get_gpa"], route_token: "…"}`, then a
consent card; on approval, a verdict from the graduation template that cites the
regulation's graduation article.

## Definitions

- **Tool**: a named reader in the extension, such as `get_gpa`, that returns fixed fields.
- **Route token**: a signed value that binds the approved data to the route the question was given, so `/chat/with-data` never routes again.
- **Verdict question**: a reasoning question answered from a template (absences, academic warning, graduation, GPA target, exam clash).

## Plan

Page map and scrubbed fixtures → extension readers per tool → routing to tools → consent
card → facts in code → template verdicts → privacy hardening and audit tests.

## Source files in scope

`extension/src/`, `frontend/src/lib/{consent,extension,personalAnswers}.ts`,
`backend/app/{tools,facts,with_data,route_token}.py`, `backend/config/reasoning.toml`.

## Extensions

- An official KSU API would replace the extension behind the same tool names (ADR 0001, option B).
- Phase 3 write actions need a confirmation step and an audit log (US-18) before any write tool exists.
