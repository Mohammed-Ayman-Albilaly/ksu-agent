# SPEC: Academic calendar

Status: retroactive (written 2026-12-10 from merged code; design in section 4 of
`docs/superpowers/specs/2026-11-24-study-plans-design.md`).
Requirements: US-05. Decision: ADR 0005 (SD-19).

## Goal

Answer when an academic event happens, and how many days are left, from the official
2026–2027 calendar table, with no model call.

## Acceptance criteria (Given–When–Then)

- Given the calendar is loaded, When a student asks «متى يبدأ الفصل الثاني؟», Then the answer names the event, gives the Gregorian and Hijri date, the days left from today in Riyadh, and cites the calendar page.
- Given a relative question such as «كم باقي على الاختبارات النهائية؟», When it is asked, Then the days are counted from today's date in Asia/Riyadh.
- Given «الترم» used for «الفصل», When it is asked, Then it is understood as the term.
- Given an event the table does not carry, When it is asked, Then the answer is the fixed sentence that names the deanship and links the calendar, never a guessed date.
- Given a calendar file that is absent or unreadable, When a date question is asked, Then it falls through to the regulation answer instead of failing.

## Constraints

- The table is `data/processed/calendar.json`, fetched from `https://dar.ksu.edu.sa/ar/current` by `fetch_calendar.py`.
- Time zone Asia/Riyadh (`tzdata` is pinned for Windows).
- The answer is built in code; the model is never called.

## Non-goals

- Calendars of other years than the one fetched.
- Personal deadlines (assignments are an LMS tool).

## Input / output contract

Input: a question the router sends to the `calendar` route. Output: `ChatResponse` with
`basis: "calendar"` and one citation to the calendar page.

## Worked example

Input: «متى يبدأ الفصل الثاني؟», today 2026-12-10
Output (from `calendar_answers.py --today 2026-12-10`):

```
«بداية الدراسة للفصل الدراسي الثاني» — الفصل الدراسي الثاني.
الموعد: الأحد 10 يناير 2027م (2 شعبان 1448هـ).
باقي 31 يومًا.

المصدر: التقويم الجامعي 2026-2027م — https://dar.ksu.edu.sa/ar/current
```

## Definitions

- **Event**: a row `{label, start, end}` of the calendar table.
- **Next break**: the nearest future event whose label is a holiday.

## Plan

Fetch and parse the calendar page into rows (`fetch_calendar.py`), answer from them
(`calendar_answers.py`), route with `intent.detect_calendar_route`.

## Source files in scope

`backend/scripts/{fetch_calendar,calendar_answers}.py`, `backend/config/calendar.toml`,
`backend/app/intent.py::detect_calendar_route`, `backend/app/main.py::_calendar_answer`.

## Extensions

- A question that needs a date and a rule together (the last day to withdraw, and its conditions) needs the router to combine this answer with the regulation answer.
