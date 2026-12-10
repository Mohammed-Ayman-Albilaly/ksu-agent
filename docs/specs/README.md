# Feature specs

One `SPEC.md` per feature, in the SWE 485 template: Goal, Acceptance criteria
(Given–When–Then), Constraints, Non-goals, Input/output contract and Worked example,
plus Definitions, Plan, Source files in scope and Extensions for features that touch
existing code.

| Feature | Spec | Requirements (Sprint 0) | Decision |
| :--- | :--- | :--- | :--- |
| Regulation answer with citations | [regulation-answer](regulation-answer/SPEC.md) | US-01, US-02, US-10 | [ADR 0002](../adr/0002-hybrid-retrieval.md) |
| Question router | [router](router/SPEC.md) | US-01, US-12, US-13 | [ADR 0004](../adr/0004-router-regex-then-classifier.md) |
| Study plans | [study-plans](study-plans/SPEC.md) | US-03, US-04 | [ADR 0005](../adr/0005-exact-answers-from-tables.md) |
| Academic calendar | [calendar](calendar/SPEC.md) | US-05 | [ADR 0005](../adr/0005-exact-answers-from-tables.md) |
| Student data with consent | [student-data](student-data/SPEC.md) | US-11, US-12, US-13 | [ADR 0001](../adr/0001-phase2-data-access.md) |
| Vector index in Postgres | [pgvector-index](pgvector-index/SPEC.md) | US-09, NFR-11 | [ADR 0003](../adr/0003-pgvector-on-supabase.md) |

## Status of these specs

The pgvector-index spec follows the prompts that drove that work (prompts 36–38).
The other five were written on 2026-12-10, after their code was merged: they were
reconstructed from the Sprint 0 acceptance criteria, the merged code, the tests and the
prompts in `docs/prompts/`. They state what the code was built to do and is tested
for. They are not a claim that a spec existed before the code. The two design documents
that did exist before their code are in `docs/superpowers/specs/`.

From now on a feature's spec is written or updated **before** its code, and its file is
named in the prompt given to the assistant.
