# Eval baseline

Measured on the golden question sets in `eval/`. The question set did not change, so
a movement here is the model's or the embedder's, not the corpus's.

## Retrieval — `eval/run_retrieval_eval.py`

10 questions, k=5, mode=hybrid, index `ref-01` (75 chunks).

| Metric | Hybrid + `text-embedding-3-small` (1536) | Hybrid + `local-embedding-model` (1024) |
| :--- | :--- | :--- |
| hit@1 | 0.60 | **0.70** |
| hit@3 | 0.80 | 0.80 |
| hit@5 | 0.80 | 0.80 |
| missed at k=5 | q3, q5 | q3, q5 |

On 2026-12-09 the gateway's `local-embedding-model` started returning 768 dimensions
instead of 1024, and ref-01 was re-embedded (PR #33). Measured the same way, all three modes:

| Metric | Hybrid, 768 | Dense, 768 | Lexical (BM25) |
| :--- | :--- | :--- | :--- |
| hit@1 | 0.60 | 0.50 | 0.30 |
| hit@3 | 0.70 | 0.60 | 0.50 |
| hit@5 | 0.80 | 0.80 | 0.50 |
| missed at k=5 | q3, q5 | q5, q9 | q3, q4, q5, q6, q9 |

The 768-dimension model is one hit lower than the 1024 one at hit@1 and hit@3; hit@5 is
unchanged. The same numbers come from the `npz` index and from Postgres (ADR 0003).

The 1024-dimension embedder had moved hit@1 by +0.10 and held hit@3 and hit@5. The two questions
that miss at k=5 are the same two: their wording is dialect, and neither embedder
finds the article the regulation words differently. That is a corpus and query-set
limit, not an embedder one.

## The 100-question set (2026-12-12)

The set grew from 10 + 1 to the 100 questions Sprint 0 planned (NFR-01, US-10):

| File | Questions | Arabic | English |
| :--- | ---: | ---: | ---: |
| `eval/questions_regulation.json` (answerable, each with its articles) | 90 | 73 | 17 |
| `eval/questions_unanswerable.json` (must return the fallback, no citation) | 10 | 7 | 3 |

The first ten questions are unchanged. The new ones cover articles 1, 8–9, 12–14, 18–20,
23–49, 52–62, 65–67 and 73, in student wording, and every expected article was checked
against the text of ref-01. The unanswerable ones are campus services the regulation does
not cover (stipend, parking, housing, library, gym, bus, e-mail password) and three
questions outside the university.

Lexical (BM25), the only mode that runs without the embedding key, on the new set:

| Metric | All 90 | Arabic (73) | English (17) |
| :--- | :--- | :--- | :--- |
| hit@1 | 0.32 | 0.40 | 0.00 |
| hit@3 | 0.48 | 0.59 | 0.00 |
| hit@5 | 0.53 | 0.66 | 0.00 |

On the first ten questions this run gives 0.30 / 0.50 / 0.50, the same as the lexical
column above, so the larger set did not change how the old questions are scored. English
scores 0 lexically because the regulation is Arabic and BM25 matches words; English
questions depend entirely on the dense half of hybrid retrieval. **Hybrid and the answer
run on the 100 questions are not measured yet**: they need the gateway key and the
Postgres index, and are run with

```bash
python eval/run_retrieval_eval.py --source-id ref-01 --mode hybrid --backend postgres
python eval/run_answer_eval.py --source-id ref-01 --backend postgres
```

## Answers — `eval/run_answer_eval.py`

11 questions, k=5, `DeepSeek-V4.1-Flash` on the gateway.

| Metric | Value |
| :--- | :--- |
| citation_presence | 8/11 (0.73) |
| expected_article_cited | 8/10 (0.80) |
| latency median | 1587 ms |
| latency p95 | 3281 ms |
| estimated cost | $0.018612 (11 calls, $0.3/1.2 per 1M) |

The three answers without a citation are q3, q5 and q11: the first two are the
retrieval misses above, and q11 is the set's unanswerable question. All three
returned the fallback answer, which is what the contract requires, and the unanswerable
question returned no citation on every run.

This is the first recorded answer baseline. There is no earlier number to compare
against, because the previous index was built with a different embedder and could not
be re-measured after the swap.

## What this settles

The Arabic corpus was never the reason retrieval was weak at hit@1. A stronger
embedder moved it from 0.60 to 0.70 with the corpus untouched, so replacing
Arabic with English would have spent a slice on the wrong suspect. The English corpus
stays out of scope until a query-set or corpus problem is the measured cause.
