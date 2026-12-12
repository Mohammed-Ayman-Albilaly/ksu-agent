# Risk register

R-01 to R-10 are the risks of the Sprint 0 report (section 9.5), with the rating scale it
defines: likelihood 1–3 × impact 1–3; 1–2 Low, 3–4 Medium, 6–9 High. The status column
records what the project has done about each one as of 2026-12-10. R-11 onward are risks
found during the build.

| ID | Risk | L × I (score) | Mitigation | Owner | Status on 2026-12-10 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| R-01 | No official API or OAuth access to Edugate/LMS | 3 × 3 (High, 9) | Adapter behind tool names; browser extension in the student's session; mock data for development | Ahmed Ali Alqahtani | Mitigated by ADR 0001; still no official access |
| R-02 | Server-side password collection seen as phishing or a policy breach | 1 × 3 (Medium, 3) | Never collect or store KSU passwords | Mohannad Alblali | Closed: passwords never leave the KSU page (ADR 0001) |
| R-03 | Personal data handled without proper consent | 2 × 3 (High, 6) | Consent per question, minimum data, no server storage | Sannad Alkhemali | Mitigated: consent card, no storage, `test_privacy_audit.py` |
| R-04 | Wrong regulation answers mislead students | 2 × 3 (High, 6) | Citations, fallback, evaluation gate | Sannad Alkhemali | Open: citations and fallback done; 8/10 expected articles cited; no CI gate |
| R-05 | Arabic retrieval quality is weak | 2 × 2 (Medium, 4) | Hybrid search, compare embedders | Sannad Alkhemali | Open: hybrid hit@5 0.80; q3 and q5 miss (ADR 0002) |
| R-06 | Edugate/LMS page changes break the extension | 2 × 2 (Medium, 4) | Selectors in one file, smoke tests, "couldn't read this page" | Mohannad Alblali | Mitigated: `extension/src/selectors.json`, fixture tests, the message exists |
| R-07 | Write actions misfire | 1 × 3 (Medium, 3) | Confirmation, preview, audit log | Ahmed Ali Alqahtani | Not active: Phase 3 not started |
| R-08 | Prompt injection through course titles, files or announcements | 2 × 3 (High, 6) | Treat fetched content as data | Ahmed Ali Alqahtani | Mitigated for reads: values escaped and fenced in `<student_data>`; verdicts need no model call |
| R-09 | LLM cost exceeds budget | 2 × 2 (Medium, 4) | Cheap routing, cost cap | Ahmed Ali Alqahtani | Mitigated: most routes make no model call (ADR 0004, ADR 0005) |
| R-10 | Team availability drops during exams | 3 × 2 (High, 6) | Lighter sprints, cross-training | Ahmed Ali Alqahtani | Open |
| R-11 | The gateway changes a model without notice | 2 × 3 (High, 6) | Pin the chat model by name; check the embedding dimensions on load and refuse a mismatch | Team | Happened on 2026-12-09 (1024 → 768); caught by the dimension check; re-embedded in PR #33; hit@1 dropped 0.70 → 0.60 |
| R-12 | The hosted index depends on one Supabase free-tier account | 2 × 3 (High, 6) | Keep `INDEX_BACKEND=npz` working as a fallback; give a second team member access | Supabase account holder | Open |
| R-13 | Router keyword lists send a question to the wrong path | 2 × 2 (Medium, 4) | Router eval at 100% plus a held-out set; add the failing phrasing to the set before the fix | Team | Mitigated; one known gap in the router spec («متى الفاينل للطالب الممنوع؟») |
| R-14 | Cold start: the first question after a start takes 9–16 s | 3 × 1 (Medium, 3) | Warm the index and client at start-up | Team | Open (NFR-03 is met only warm) |
| R-15 | Tests pass without catching real defects | 2 × 2 (Medium, 4) | Mutation testing on the core modules (SWE 485 week 10) | Team | Mitigated for `facts.py` on 2026-12-12: score 73.9% → 97.0%, one defect found and fixed ([report](mutation-report.md)); other modules not measured |
| R-16 | No CI: evaluation, secret scan and coverage run only by hand | 2 × 3 (High, 6) | A GitHub Actions workflow running pytest, the router eval and a secret scan on every PR | Team | Mitigated on 2026-12-12: `.github/workflows/ci.yml` runs the three test suites, the 70% coverage gate and gitleaks; the router eval runs in the backend tests; retrieval and answer evals stay manual (they need the model key) |
| R-17 | No limit on login attempts or on model calls per user | 2 × 2 (Medium, 4) | Per-email and per-IP login throttle; daily question cap per user | Ahmed Ali Alqahtani | Open; WARN S4 and S5 in the [security review](security-review.md) |
| R-18 | Known vulnerabilities in pinned dependencies (Starlette 0.49.3, PostCSS via Next 15.5) | 2 × 2 (Medium, 4) | The reachable one is closed in code (S1); upgrade FastAPI/Starlette and Next in their own PRs with the full suite | Mohannad Alblali | Open; WARN S2 and S3 in the [security review](security-review.md) |
