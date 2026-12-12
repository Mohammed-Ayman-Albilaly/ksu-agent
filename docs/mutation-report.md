# Mutation testing — `backend/app/facts.py`

SWE 485 week 9: are the tests strong enough to notice a wrong program? Coverage says a
line ran; mutation testing changes the code on purpose (a `<` becomes `<=`, a string
changes, a `continue` becomes `break`) and checks that some test fails. A mutant that no
test notices — a **survivor** — is either a missing test or a change that cannot alter
behaviour (an **equivalent** mutant).

## Why this module

`facts.py` computes every number and verdict in the Phase 2 reasoning answers: absence
against the 25% limit, GPA against the warning threshold, the average needed for a target
GPA, whether the remaining hours fit one term, exam clashes, and the week plan. The model
never computes these ([ADR 0001](adr/0001-phase2-data-access.md)); a wrong comparison here
is a wrong answer about the student's own record. It had 99% line coverage before this
work, so coverage alone could not say whether its boundaries were tested.

## How it was run

```bash
pip install mutmut==2.4.5
cd backend
mutmut run --paths-to-mutate app/facts.py --tests-dir tests \
  --runner "python -m pytest -x -q -p no:cacheprovider tests/test_facts.py tests/test_with_data.py tests/test_facts_mutation.py"
mutmut results          # list survivors
mutmut show <id>        # the diff of one mutant
```

The runner uses the tests that exercise `facts.py` (the full suite takes 20 s per mutant;
these take about 1 s). The first run used only `test_facts.py` and `test_with_data.py`,
because `test_facts_mutation.py` did not exist yet.

## Results

| Run | Mutants | Killed | Survived | Not run | Score (killed / run) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Before (85 existing tests) | 587 | 419 | 148 | 20¹ | **73.9%** |
| After (+61 tests, one fix, dead code removed) | 574 | 557 | 17 | 0 | **97.0%** |

¹ The first run was stopped when a defect was found (below); the 20 mutants not run were
in the last lines of the file, which the second run covers.

The mutant count changed because the fix added two lines and an unused constant was
removed (see "Dead code").

## What the survivors showed

Grouped from the 148 survivors of the first run:

| Group | Example mutant that survived | What was missing | Test added |
| :--- | :--- | :--- | :--- |
| Absence status at its edges | `"below" if margin > 0` → `margin > 1` | No course between 0 and 1 point under the limit | `test_absence_status_and_near_limit_edges` (24.5, 25, 25.5, 20, 19.5) |
| "Near the limit" band | `0 <= margin` → `1 <= margin`; `NEAR_LIMIT_PERCENT = 5.0` → `6.0` | No case exactly at 0 and exactly 5 points away | same test |
| Equality at a threshold | `gpa < threshold` → `<=`; `required > scale` → `>=`; `remaining <= exception` → `<` | GPA equal to the warning line; required average equal to the scale; remaining hours equal to the exception | `test_gpa_equal_to_the_warning_threshold_is_not_below_it`, `test_required_average_equal_to_the_scale_is_possible`, `test_remaining_hours_equal_to_the_exception_need_the_exception` |
| Missing data | `gpa is None or earned is None` → `and` | Only "both missing" was tested | `test_target_with_either_number_missing_is_data_missing` |
| Loop control | `continue` → `break` (undated exams, non-sequence names, classes without times) | No valid item after a skipped one | `test_undated_exams_are_counted_and_do_not_stop_the_scan` and two more |
| Output keys read by the templates | `"code"` → `"XXcodeXX"`, `"near_limit"` → … | Tests read values, not the shape | key-set assertions per fact kind |
| English week plan | every `*_en` field | No test read an English field | `test_week_plan_first_day_in_full`, `test_week_plan_header_in_both_languages` |
| Clock and counts | `hour < 12` → `<=`; `_counted` forms | Noon, midnight, 1/2/3–10/11 minutes | `test_clock_text`, `test_duration_text`, `test_arabic_plural_counts` |
| Timezone of naive times | `RIYADH = +3` → `+4` | A naive due time close to "now" | `test_week_plan_includes_the_seventh_day_and_reads_naive_times_as_riyadh` |
| Free-block length | `start - cursor >= 30` → `start + cursor >= 30` | A 10-minute gap between classes | `test_a_short_gap_between_classes_is_not_a_free_block` |

## Defect found

Writing the test for the week plan's free blocks showed that `_free_blocks` suggested
time **after** the work was due. An assignment due at 08:00 on a day with classes at 10:00
and 12:00 was given "8:00–10:00" and "11:30–12:00" as times to work on it. The loop added
every gap between the day's classes without checking the due time.

- Fix: a class that starts at or after the due time ends the search (`facts.py`,
  `_free_blocks`).
- Evidence: `test_no_free_block_is_suggested_after_the_due_time` and
  `test_week_plan_first_day_in_full` **fail on the old code** (2 failed, 39 passed) and
  pass on the fixed code.

## Dead code

`DAY_NAMES` (schedule day number → Arabic name) was used nowhere: day matching goes through
`contract_day` and names through `_weekday_text`. Its 7 mutants could never be killed. It
was removed.

## The 17 survivors left, all equivalent

| Mutants | Why no test can kill them |
| :--- | :--- |
| 10 × `"en"` → `"XXenXX"` in `_clock_text`, `_weekday_text`, `_date_text`, `_dated_text`, `_duration_text` calls | The helpers test `lang == "ar"` / `lang != "ar"`; any other string means English |
| `rstrip("0")` → `rstrip("XX0XX")`, `rstrip(".")` → `rstrip("XX.XX")` in `format_number` | `rstrip` takes a set of characters; a formatted number never contains `X` |
| `question or ""` → `or "XXXX"`; `type or ""` → `or "XXXX"` | Neither replacement contains a digit or starts with «إجباري», so the result is the same |
| `start >= until` → `start > until` | A class starting exactly at the due time: the gap before it already ends at the due time, and the class's end moves the cursor past it, so the blocks are identical |
| `break` → `continue` after that check | Classes arrive sorted by start time, so every later class also starts after the due time |
| `start > cursor and …` → `start >= cursor and …` | When `start == cursor` the second condition (`0 >= 30`) is false anyway |

## Regression check

Full backend suite against a real Postgres, with coverage: **1411 passed, 2 skipped,
coverage 86%** (`facts.py` 99%). CI runs the same suite on every pull request
(`.github/workflows/ci.yml`). Mutation testing is not in CI: one run takes about 20 minutes
on a laptop; re-run it by hand when `facts.py` changes.
