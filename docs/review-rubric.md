# Review rubric — PASS / WARN / FAIL

SWE 485 portable artefact. Every pull request, and every piece of agent output before it
becomes one, is reviewed against these checks. The reviewer is a team member who did not
write the change, or an AI reviewer working from this rubric whose findings a team
member verifies before anything is fixed ([`REVIEW.md`](REVIEW.md) records the passes).

## Verdicts

| Verdict | Meaning | What happens |
| :--- | :--- | :--- |
| **PASS** | The check holds, with evidence: a test, a command output, a line of code. | Nothing. |
| **WARN** | A gap with low impact, or one an existing control already limits. | Merge allowed. The finding goes into the PR and, if it outlives the PR, into the [risk register](risk-register.md) with an owner and a plan. |
| **FAIL** | A control is missing or broken with a real impact on a student, their data, the budget or the correctness of an answer. | Merge blocked until fixed. The fix comes with a test that fails on the old code. |

"Looks fine" is not a PASS. A check without evidence is a WARN at best.

## Checks

### A. Correctness

| # | Check | FAIL when |
| :--- | :--- | :--- |
| A1 | The change does what its spec or acceptance criteria say ([`specs/`](specs/README.md)) | An acceptance criterion is not met, or the spec was changed to fit the code without a reason |
| A2 | Numbers and verdicts are computed in code, never by the model (ADR 0001, rule 4) | The model computes, compares or invents a number a student will read |
| A3 | Boundaries are handled: equality at a threshold, empty input, missing data | A boundary gives a wrong answer (for example a GPA equal to the threshold called "below") |
| A4 | It was checked against the real page or data, not only fixtures, when it reads Edugate or the LMS | A reader is built on an assumed page or API shape |

### B. Tests

| # | Check | FAIL when |
| :--- | :--- | :--- |
| B1 | New behaviour has tests; a bug fix has a test that fails on the old code | A fix has no test, or the test passes on the old code too |
| B2 | Tests assert values and shapes, not only "no exception" | Assertion-free or tautological tests |
| B3 | The full suite and the coverage gate pass in CI (≥ 70%, NFR-11) | CI is red, or tests were skipped or deleted to make it green |
| B4 | For computation modules (`facts.py`), mutation testing shows the tests catch changed operators ([report](mutation-report.md)) | — (WARN when not run on a changed computation module) |
| B5 | Evaluation sets are not edited to make a change pass; new rows are added, never changed | An existing eval row was edited or removed in the same PR as the code it tests |

### C. Security

| # | Check | FAIL when |
| :--- | :--- | :--- |
| C1 | Every endpoint that touches a student requires a session (`require_user`) | An endpoint answers without one |
| C2 | Input limits are enforced on the path the router actually dispatches | A limit can be skipped (body size, field length, message count) |
| C3 | SQL uses parameters; identifiers come from validated configuration only | User input is formatted into SQL |
| C4 | Text from Edugate, the LMS or the student reaches the model only inside the escaped data block and never as instructions | A value can close the block or be read as an instruction |
| C5 | Secrets: none in the repository or its history; read from the environment; never logged or returned | A real key, password or DSN is committed, printed or returned |
| C6 | Passwords hashed with a slow KDF; tokens random and stored hashed; comparisons in constant time | Plain or fast-hashed passwords; tokens stored in clear |
| C7 | Cookies `httpOnly`, `Secure` in production, `SameSite=lax` or stricter | A session cookie readable by script or sent over HTTP in production |
| C8 | Dependencies: `pip-audit` and `npm audit` show no reachable known vulnerability | A known vulnerability is reachable from our code |
| C9 | Abuse limits: authentication attempts and model calls per user are bounded | — (WARN until limits exist; FAIL if spend can grow without any bound) |
| C10 | The extension asks for the least permissions and talks only to the allowed origins | A permission or origin beyond what the feature needs in the released build |

### D. Privacy (ADR 0001)

| # | Check | FAIL when |
| :--- | :--- | :--- |
| D1 | No KSU password is collected, sent or stored (NFR-06) | Any path handles a KSU credential |
| D2 | No personal value is stored on the server, logged, or echoed in an error body (NFR-07) | `test_privacy_audit.py` fails, or a new path is not covered by it |
| D3 | Data is read only after consent; consent can only be changed by the student in the extension | A page or the backend can read without consent or grant it |

### E. AI-specific

| # | Check | FAIL when |
| :--- | :--- | :--- |
| E1 | No invented API, field, page element or library function | The code calls something that does not exist or reads a shape nobody captured |
| E2 | No overfitting: a routing or retrieval change is checked on a held-out set it was not tuned on | Improvement shown only on the set used to tune it |
| E3 | The AI disclosure log has a row for the change: tool, prompt, what was changed by hand, how it was verified ([`AI_USE_DISCLOSURE.md`](../AI_USE_DISCLOSURE.md)) | Agent-written code merged without a row |
| E4 | The raw agent output and the human fix are separate commits when the review changed the code ([two-commit trail](two-commit-trail.md)) | — (WARN when squashed) |

### F. Maintainability

| # | Check | FAIL when |
| :--- | :--- | :--- |
| F1 | Names, comments and docstrings say what the code does and why | — (WARN) |
| F2 | Decisions that change the architecture have an ADR | An architectural change without one |
| F3 | Traceability updated: requirement → spec → code → tests ([`traceability.md`](traceability.md)) | — (WARN) |

## How a review is recorded

In the PR description, or in [`REVIEW.md`](REVIEW.md) for a review pass over agent work:
the checks that are not PASS, each with its verdict, the evidence, and what was done.
The full security review of 2026-12-12 is [`security-review.md`](security-review.md).
