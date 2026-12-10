# ADR 0002 — Hybrid retrieval: BM25 and dense vectors fused by RRF

| | |
| :--- | :--- |
| **Status** | Accepted |
| **Date** | 2026-11-11 (PR #8); embedder changed 2026-11-24 (PR #26) and re-embedded at 768 dimensions 2026-12-09 (PR #33) |
| **Recorded** | 2026-12-10, in the MADR format, from `docs/DECISIONS.md` (SD-15, SD-16), `docs/eval-baseline.md` and the PRs above |
| **Affects** | US-01, NFR-01, R-04, R-05 |

## Context and problem

The regulation is Arabic, and students ask in Gulf dialect («أقدر أأجل الترم كامل؟») while
the articles use formal wording («تأجيل الدراسة»). A student must get the right article,
because a wrong one produces a confident wrong answer (R-04). Quality scenario: for the
10 golden questions in `eval/questions_regulation.json`, the expected article is in the
top 5 for at least 8.

## Considered options

- **A. Dense only**: embed the question and rank by cosine similarity.
- **B. BM25 only**: keyword ranking over normalised Arabic tokens.
- **C. Hybrid**: rank both ways and fuse with Reciprocal Rank Fusion (k = 60).
- **D. Hybrid plus a reranker** (SD-16).

## Decision

Chose **C** because it scored best on the golden set at no extra model call, as measured
with `eval/run_retrieval_eval.py` (k = 5, 768-dimension index, 2026-12-09):

| Mode | hit@1 | hit@3 | hit@5 | missed at k=5 |
| :--- | :--- | :--- | :--- | :--- |
| Dense (A) | 0.50 | 0.60 | 0.80 | q5, q9 |
| Lexical (B) | 0.30 | 0.50 | 0.50 | q3, q4, q5, q6, q9 |
| **Hybrid (C)** | **0.60** | **0.70** | **0.80** | q3, q5 |

## Consequences

- Positive: the best hit@1 and hit@3 of the three; one embedding call per question, the same as dense.
- Cost and energy: no extra model call; BM25 runs in memory over 75 chunks.
- Accepted downside: q3 and q5 still miss at k = 5, because their dialect wording shares no word with the article. The previous 1024-dimension embedder had hit@1 0.70; the 768-dimension model the gateway now serves dropped it to 0.60, and we accepted that rather than leave the gateway.
- Rejected: **A** for lower hit@1 and hit@3; **B** for missing half the questions; **D** for now, because no reranker is offered on the gateway and the set is too small to show a gain. It stays open (SD-16).
