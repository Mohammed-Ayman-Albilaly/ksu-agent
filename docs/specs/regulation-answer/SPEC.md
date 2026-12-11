# SPEC: Regulation answer with citations

Status: retroactive (written 2026-12-10 from merged code; see `docs/specs/README.md`).
Requirements: US-01, US-02, US-10; NFR-01, NFR-02, NFR-03. Decision: ADR 0002.

## Goal

Answer a student's question about the KSU study and examination regulation (ref-01)
from the regulation's own articles, and cite the article numbers the answer rests on.

## Acceptance criteria (Given–When–Then)

- Given the ref-01 index is loaded, When a student asks «كم نسبة الغياب اللي تمنعني من دخول الاختبار النهائي؟», Then the answer explains the rule in Saudi dialect, quotes the article text verbatim and cites article 25 or 26 with the source URL.
- Given the retrieved articles do not support an answer, When the model replies, Then the response is `FALLBACK_ANSWER` with an empty `citations` list.
- Given the model's reply contains a number that is not in the retrieved articles, When the reply is checked, Then the number is rejected and the fallback is returned.
- Given the question set `eval/questions_regulation.json`, When `eval/run_retrieval_eval.py --mode hybrid` runs, Then hit@k is reported per question and the PR states whether it moved.
- Given a follow-up such as «وإذا عندي عذر؟» with earlier turns, When it is asked, Then it is first rewritten into a standalone question (`app/followup.py`) and that question is retrieved.

## Constraints

- Python 3.12; retrieval in `backend/scripts/retrieve.py`, answer in `backend/scripts/answer.py`.
- Hybrid ranking: BM25 and dense cosine fused by Reciprocal Rank Fusion, k = 60.
- Query and chunks are normalised the same way (NFKC, tatweel removed).
- The model sees only the top-k retrieved articles and at most the last six turns; nothing is stored on the server.
- The chat model is pinned by name on the gateway, temperature 0, `json_object` output.

## Non-goals

- No answers from sources other than ref-01 in this feature (plans and calendar have their own).
- No English corpus; an English question is answered from the Arabic articles.
- No reranker (SD-16 stays open).

## Input / output contract

`POST /chat` and `POST /chat/stream`, body `{message, session_id?, history?}`, as in
`docs/api-contract.md`. The answer is a `ChatResponse`:
`{type: "answer", answer, citations: [{title, article, url}], basis: "regulation"}`.

## Worked example

Input: `{"message": "اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟"}`
Output: an answer that explains the alternative-exam rule and cites article 32
(golden question q2; verified live on 2026-12-10 after PR #37).

## Definitions

- **Chunk**: one regulation article, or one part of an article that exceeds the model limit, with the article heading repeated.
- **hit@k**: the share of golden questions whose expected article is in the top k results.
- **Fallback**: the fixed sentence that says the regulation does not answer the question.

## Plan

1. Fetch the PDF with its hash (`fetch_sources.py`). 2. Parse and clean it (`parse_source.py`).
3. Chunk per article (`chunk_source.py`). 4. Embed (`embed_chunks.py`). 5. Retrieve hybrid
(`retrieve.py`). 6. Answer with citations and the number check (`answer.py`). 7. Measure with `eval/`.

## Source files in scope

`backend/scripts/{fetch_sources,parse_source,chunk_source,embed_chunks,retrieve,answer}.py`,
`backend/app/{main,followup}.py`, `backend/config/{sources,embeddings,chat}.toml`, `eval/`.

## Extensions

- More sources (orientation guide, US-06) are another `source_id` through the same pipeline.
- A reranker would sit between `retrieve` and `answer`; the eval set measures whether it helps.
- Answers that need two sources at once (for example a calendar date and a regulation rule) are not handled yet: the router picks one route.
