# Eval

Golden set and evaluation scripts.

```bash
python eval/run_retrieval_eval.py --source-id ref-01 --mode hybrid
python eval/run_answer_eval.py --source-id ref-01
```

`questions_regulation.json` holds 90 questions the regulation answers (73 Arabic,
17 English, `lang` field), each with the article numbers that should answer it.
`questions_unanswerable.json` holds 10 questions it does not answer; the answer run
expects the fallback with no citation for each. Together they are the 100-question set
of NFR-01. The retrieval run also prints hit@k per language. `run_retrieval_eval.py` reports hit@1,
hit@3 and hit@5 for one ranking mode and the median time per question;
`run_answer_eval.py` runs the whole pipeline and reports citations, latency and cost.

Both scripts take `--backend npz|postgres` (default: `INDEX_BACKEND` from `.env`,
else `npz`), so the same set is measured against either index:

```bash
python eval/run_retrieval_eval.py --source-id ref-01 --mode hybrid --backend npz
python eval/run_retrieval_eval.py --source-id ref-01 --mode hybrid --backend postgres
```

The ranks and the median are what the backend choice is judged on: identical ranks
say the answers agree, the median says what each index costs per question.
