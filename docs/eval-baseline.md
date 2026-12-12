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

Answer run on all 100 questions (2026-12-12, `--backend postgres`, k=5,
`DeepSeek-V4.1-Flash`):

| Metric | Value | Target |
| :--- | :--- | :--- |
| citation_presence | 69/100 (0.69) | — |
| expected_article_cited | 66/90 (0.73) | ≥ 0.85 (NFR-01): **not met** |
| unanswerable → fallback, no citation | 10/10 | ≥ 9/10 (US-02 AC-03): **met** |
| latency median | 3675 ms | < 5 s (NFR-03): met for the pipeline |
| latency p95 | 14195 ms | < 10 s (NFR-03): **not met** |
| estimated cost | $0.094 for 100 calls | < 100 SAR / month (NFR-12) |

On the old 10 + 1 the same run gave 0.80 expected-article and a 1.6 s median; the larger
set is harder (more articles, dialect and English wording), so 0.73 is the honest figure
for NFR-01 now. Latency is the eval script calling the pipeline directly, not the API end
to end. Of the 90 answerable questions, 66 cited an expected article and 69 of all 100
answers carried any citation, so most misses came back without a citation rather than
with a wrong one.

Hybrid retrieval on the 90 answerable questions (2026-12-12, `--backend postgres`, k=5):

| Metric | All 90 | Arabic (73) | English (17) |
| :--- | :--- | :--- | :--- |
| hit@1 | 0.52 | 0.60 | 0.18 |
| hit@3 | 0.67 | 0.74 | 0.35 |
| hit@5 | 0.73 | 0.79 | 0.47 |
| median per question | 1540 ms | | |

Missed at k=5 (24): q3, q5, q13, q16, q17, q19, q21, q35, q36, q48, q58, q60, q63, q64,
q67 (Arabic, 15) and q78, q79, q80, q81, q84, q85, q86, q87, q89 (English, 9).

What the two runs say together:

- **Retrieval is the bottleneck, not the answer.** hit@5 is 66/90 and the answer run cited
  an expected article on 66/90. Raising NFR-01 means raising retrieval; the prompt and the
  model are not where the misses are.
- **English is the weakest part.** 9 of the 24 misses are English. Their top results are
  articles 1–10 and the annex (the general, introductory text), so the dense embedding of an
  English question lands near the regulation's opening rather than on the topic. The fix to
  try first is translating an English question to Arabic before retrieval (one extra model
  call, English questions only), then re-running this table.
- **Arabic misses are wording gaps.** For example, q3 «أأجل الترم» and q48 «أنسحب من مقرر»
  use student words where the regulation says «تأجيل الدراسة» and «الاعتذار عن مقرر». A small
  synonym list for query expansion, measured on the same set, is the second thing to try.
- The first ten questions keep their old misses (q3, q5) and still hit the rest, so the
  index did not regress.

Lexical (BM25), the only mode that runs without the embedding key, on the new set:

| Metric | All 90 | Arabic (73) | English (17) |
| :--- | :--- | :--- | :--- |
| hit@1 | 0.32 | 0.40 | 0.00 |
| hit@3 | 0.48 | 0.59 | 0.00 |
| hit@5 | 0.53 | 0.66 | 0.00 |

On the first ten questions this run gives 0.30 / 0.50 / 0.50, the same as the lexical
column above, so the larger set did not change how the old questions are scored. English
scores 0 lexically because the regulation is Arabic and BM25 matches words; English
questions depend entirely on the dense half of hybrid retrieval. The hybrid retrieval run and
the answer run (results above) need the gateway key and the Postgres index:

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
