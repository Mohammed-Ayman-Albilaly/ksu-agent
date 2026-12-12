# Architecture — two options and the choice

SWE 485 Milestone 1, part 3 (weeks 5–7). Starts from the Sprint 0 report §7 (the
architecture planned before any code) and compares it with the one we built. The
detailed decisions are the ADRs; this file is the comparison that led to them.

## Fixed constraints (both options)

- Phase 1 answers come only from KSU's published documents, with a citation (NFR-02).
- No official Edugate/LMS API or OAuth; the university has not granted access (R-01, D-02).
- KSU passwords must never reach our servers (NFR-06).
- One hosted model reached through the DevAI gateway; < 100 SAR/month (NFR-12).
- Free hosting; three students; four sprints.

## Option A — single agent core with a tool-calling loop (Sprint 0 §7)

```
Browser chat ─► FastAPI ─► Agent core (LLM) ─┬─► RAG tool (pgvector + full text)
                                             ├─► calendar / study-plan SQL tools
                                             └─► KSU adapter (Phase 2: extension or OAuth)
          personal data cached in Postgres, deleted 24 h after disconnect
```

Every message goes to the model with the list of tools. The model chooses tools, reads
their results and writes the answer, including any numbers and verdicts. Phase 2 reads
arrive through the same loop; the server keeps what was read so later turns can use it.

## Option B — router, fixed pipelines, reading in the student's browser (built)

```
Browser chat ─► FastAPI router: patterns → small classifier
   ├─ regulation question ─► hybrid retrieval (BM25 + dense, ADR 0002, 0003) ─► LLM writes cited answer
   ├─ calendar / plan / prerequisite ─► exact lookup in versioned tables (ADR 0005), no LLM
   ├─ personal read ("my GPA") ─► names the tool ─► extension reads the page in the student's session
   └─ reasoning ("can I graduate?") ─► consent per question ─► /chat/with-data
            └─► facts computed in code (facts.py) ─► verdict template, or LLM wording
                  with numbers checked against the facts (ADR 0001, 0004)
          nothing personal stored or logged on the server
```

The model is used only where language is the job: writing a cited answer from retrieved
articles, classifying a message the patterns missed, and wording an explanation around
facts it cannot change.

## Trade-off matrix

Scores 1 (poor) to 5 (good). The evidence column says why, from what we measured or built.

| Quality attribute | A | B | Evidence |
| :--- | :---: | :---: | :--- |
| Correctness of numbers and verdicts | 2 | 5 | In Phase 2 trials the model, given the student's data, gave a wrong "over 25% absence" answer and a warning-rule verdict that contradicted the regulation. B computes these in `facts.py` and answers from templates; 146 tests cover the calculations, and the mutation test checks they would catch a changed operator ([mutation report](mutation-report.md)) |
| Privacy | 2 | 5 | A sends personal data to the server and keeps it (needed the 24 h deletion rule). B reads in the browser, sends data only for a consented question, stores and logs none (`test_privacy_audit.py`) |
| Security (prompt injection, credentials) | 2 | 4 | In A, page text read from Edugate goes into a loop that can call tools. In B the model cannot call tools; data is escaped inside tags, and the route is bound by an HMAC token |
| Cost | 2 | 5 | A makes one or more model calls per message, plus tool results in the context. B: lookups, personal reads and verdicts make no model call; the router classifier runs only when patterns miss |
| Energy | 2 | 4 | Follows the number and size of model calls; B uses most of its compute on retrieval, which is cheap |
| Latency | 3 | 4 | A waits for at least two model turns. B's lookups answer in milliseconds; a regulation answer is one model call (end-to-end median not yet measured, NFR-03) |
| Flexibility for new questions | 5 | 3 | A handles question shapes nobody planned. B needs a pattern or classifier label and, for reasoning, a fact function per question |
| Testability | 2 | 5 | A's behaviour depends on the model's choices; B's routes, facts and templates are deterministic (1411 backend tests, router 101/101 and held-out 33/33) |
| Maintainability / complexity | 4 | 3 | A has fewer parts. B has more moving parts (router, classifier, templates, extension readers) but each is small and tested alone |
| Fits "no official access" | 3 | 5 | Both need the extension; B was designed around it, A treated it as one adapter among others |

## Decision

**Option B**, approved by the supervisor on 2026-11-18 for the Phase 2 part
([ADR 0001](adr/0001-phase2-data-access.md)). What decided it: the university-data
answers must be exactly right and private, and Option A could guarantee neither. We give
up flexibility: a question nobody planned for gets the fallback answer, not an attempt
by the model. We accept that and add patterns and facts as real questions arrive.

When to revisit: if KSU grants official API access (the extension becomes an adapter
behind the same tool names), or if the question set grows faster than patterns can follow
(then the classifier takes more of the routing, still without tool calls).

## Decision records

| ADR | Decision |
| :--- | :--- |
| [0001](adr/0001-phase2-data-access.md) | Phase 2 data read in the student's browser; consent per question; facts in code |
| [0002](adr/0002-hybrid-retrieval.md) | Hybrid BM25 + dense retrieval for regulations |
| [0003](adr/0003-pgvector-on-supabase.md) | Index in Postgres with pgvector on Supabase |
| [0004](adr/0004-router-regex-then-classifier.md) | Router: patterns first, then a small classifier |
| [0005](adr/0005-exact-answers-from-tables.md) | Calendar, plans and prerequisites answered exactly from tables |

Older, shorter decisions are in [`DECISIONS.md`](DECISIONS.md).
