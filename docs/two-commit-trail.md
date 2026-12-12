# Two-commit trail — the agent's output, then the human-reviewed fix

SWE 485 Milestone 2 asks that when a review changes AI-generated code, the raw output
and the fix are separate commits, so the history shows what the agent produced, what
the review found, and what changed. This file indexes the real cases in this repository.
Nothing was rewritten to create them: each pair is two commits that already exist on
`main` (or on `feat/swe485-artifacts` for the last two), and `git show <hash>` reproduces
every diff below.

Who is who: DevAI ran under Ahmed's git identity, so the author field of both commits
is Ahmed. The **raw** commit is DevAI's output as it was first merged; the **fix** commit
came after a finding by a person or a review step, named in each row. The fix code itself
was often also typed by DevAI, from a prompt that stated the finding; the
[disclosure log](../AI_USE_DISCLOSURE.md) has the prompt and the hand changes per PR.

## Index

| # | Raw commit (agent) | Fix commit (after review) | Found by | Rubric check |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `316d8f9` feat: get_gpa end to end | `0a5b72b` read the newest term by its label · `5c430e9` skip an ungraded current term | Ahmed, on his real academic record | A4 |
| 2 | `0cf0e2f` / `e0ca581` feat: LMS grades and due dates | `732a1a8` read the LMS the way its API answers | Review against shapes captured from the real LMS session | E1, A4 |
| 3 | `ddd7def` feat: answer a verdict question from the template | `9ee84f6` match a calendar date to the schedule day Edugate numbers | Ahmed's real week plan (Thursday's classes on Friday) | A3 |
| 4 | `11a37ca` feat: answer a reasoning question from the approved values | `1c4102a` keep the data block closed | Claude's review of the prompt construction | C4 |
| 5 | `ddd7def` (the same raw commit as 3) | `ac07fe6` no free block after the due time | Mutation testing, 2026-12-12 | A3, B4 |
| 6 | `11a37ca` (the same raw commit as 4) | `c28804e` check the with-data size limit on the router's path | Security review, 2026-12-12 | C2 |

## The cases

### 1. GPA read from the wrong term

- **Raw (`316d8f9`).** The reader took the first term block on the academic record page
  as the newest, and read its cumulative GPA.
- **Finding.** On his real page Ahmed saw 5/5 at first, then 0. Edugate lists terms
  newest first by label, not in the order the reader assumed, and the current term is
  ungraded, with a cumulative GPA of zero or empty.
- **Fix (`0a5b72b`, `5c430e9`).** Terms are ordered by parsing their labels; a term whose
  cumulative GPA is not set is skipped, but a genuine zero is still reported when every term
  is zero. Tests use a fixture with the real layout: «الفصل الصيفي 1447/1448», 104 hours.

### 2. LMS reader built on an invented API

- **Raw (`0cf0e2f`, `e0ca581`).** The readers used fields that did not exist in the
  LMS's API (`grading.type`, `item.start`) and expected an overall grade column.
- **Finding.** The keys captured from Ahmed's real session (by a console script that prints
  names, not values) had none of them; the gradebook has no overall column.
- **Fix (`732a1a8`).** Due dates from `endDate` in Riyadh time; the released, visible
  columns in position order joined with the student's own row; fixtures reduced to the
  captured keys only. This is the rubric's E1 in its plainest form.

### 3. The week plan one day late

- **Raw (`ddd7def`).** The plan matched `date.isoweekday()` (Monday = 1) to a schedule
  numbered 1 = Sunday.
- **Finding.** Every class landed a day late in a real run: Thursday's classes on Friday.
  The tests had encoded the same assumption, so they passed.
- **Fix (`9ee84f6`).** `contract_day(date)` is the only conversion; the wrong tests were
  corrected rather than supplemented, and all seven weekdays are checked.

### 4. A course name could close the data block

- **Raw (`11a37ca`).** The student's data went to the model as JSON inside
  `<student_data>…</student_data>`, unescaped.
- **Finding.** A course name or an LMS title is written by an instructor; one containing
  `</student_data>` would end the block early and its text would read as instructions.
- **Fix (`1c4102a`).** `<`, `>` and `&` are escaped in the JSON; a test puts the closing
  tag in a course name and checks the block has exactly one.

### 5. Free time suggested after the due time

- **Raw (`ddd7def`).** `_free_blocks` added every gap between the day's classes.
- **Finding.** Writing tests for surviving mutants: a task due at 08:00 was offered
  "8:00–10:00" as time to work on it ([mutation report](mutation-report.md)).
- **Fix (`ac07fe6`).** A class that starts at or after the due time ends the search. Two
  tests fail on the raw code and pass on the fix.

### 6. The size limit on `/chat/with-data` could be skipped

- **Raw (`11a37ca`).** The size check compared `request.url.path`.
- **Finding.** Starlette rebuilds `request.url` from the `Host` header (PYSEC-2026-248):
  with `Host: testserver/x` a 25 KB data block reached the model ([security review](security-review.md), S1).
- **Fix (`c28804e`).** The check reads `request.scope["path"]`. The new test gets 200 on the raw code and
  422 on the fix.

## From now on

The rubric's E4 makes this the rule rather than a reconstruction: when a review changes
agent output, commit the agent's output first, unchanged, then the fix with a message that
names the finding. A squashed PR is a WARN.
