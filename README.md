# KSU Agent

Phase 1 of KSU Agent is a cited RAG assistant for KSU CCIS undergraduates, built with DevAI Desktop.

It answers from the study and examination regulation, the academic calendar and the CCIS
study plans, and, with the student's consent, from the student's own Edugate and
LMS pages read in their browser. How to run it: `backend/README.md`, `frontend/README.md`,
`extension/README.md`.

## Project documents (SWE 485)

| Artefact | File |
| :--- | :--- |
| Project charter | [`docs/charter.md`](docs/charter.md) |
| Requirements and correction log | [`docs/requirements.md`](docs/requirements.md) |
| Architecture: two options and the trade-off matrix | [`docs/architecture.md`](docs/architecture.md) |
| Project rules for every coding assistant | [`AGENTS.md`](AGENTS.md) |
| One spec per feature | [`docs/specs/`](docs/specs/README.md) |
| Architecture decisions | [`docs/adr/`](docs/adr/) and [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| Requirements → design → code → tests | [`docs/traceability.md`](docs/traceability.md) |
| Risks | [`docs/risk-register.md`](docs/risk-register.md) |
| AI use: what was asked, changed and verified | [`AI_USE_DISCLOSURE.md`](AI_USE_DISCLOSURE.md) |
| The exact prompts | [`docs/prompts/`](docs/prompts/) |
| Review passes of agent work | [`docs/REVIEW.md`](docs/REVIEW.md) |
| Review rubric (PASS / WARN / FAIL) | [`docs/review-rubric.md`](docs/review-rubric.md) |
| Security review | [`docs/security-review.md`](docs/security-review.md) |
| Agent output vs. reviewed fix, commit by commit | [`docs/two-commit-trail.md`](docs/two-commit-trail.md) |
| CI: tests, coverage gate, secret scan | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| Mutation testing of the facts module | [`docs/mutation-report.md`](docs/mutation-report.md) |
| Evaluation sets and baselines | [`eval/`](eval/README.md), [`docs/eval-baseline.md`](docs/eval-baseline.md) |
| API contract | [`docs/api-contract.md`](docs/api-contract.md) |
| State and next steps | [`HANDOFF.md`](HANDOFF.md) |
