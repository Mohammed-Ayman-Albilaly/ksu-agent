## Prompt 1

Initialize git here with default branch "main" and add remote "origin" = https://github.com/Mohammed-Ayman-Albilaly/ksu-agent.git.
Create docs/prompts/prompts-log.md and append this exact prompt to it under a heading "Prompt 1".
Do not commit. Show me git status and git remote -v.

## Prompt 2

Create .gitignore for Python and Node; also ignore .env, *.zip, data/raw/, data/private/.
Create README.md: title "KSU Agent", one paragraph: phase 1 is a cited RAG assistant for KSU CCIS undergraduates, built with DevAI Desktop.
Append this exact prompt to docs/prompts/prompts-log.md under "Prompt 2".
Do not commit. Show me both files.

## Prompt 3

Create docs/DECISIONS.md: record every decision in the attached Sprint 0 file (ID, date, decision, reason, alternatives, approved by, source section), plus these changes dated 2026-11-07, approved by team and supervisor:
D1: scope narrowed from all KSU majors to CCIS undergraduates (time; sources must be verifiable). D2: REF-01 replaced by the current undergraduate regulation with executive rules, version 2, on dar.ksu.edu.sa (the 1436H copy is outdated). D3: repo is public. D4: DevAI Desktop builds the code; VS Code only for reading and review.
Use only the file and this message; if a field is unknown write "not stated", never guess. Append this prompt to docs/prompts/prompts-log.md under "Prompt 3".
Do not commit. Show me the file.

## Prompt 4

i need you to create a python script inside /backend that download regulation from: https://dar.ksu.edu.sa/sites/dar.ksu.edu.sa/files/users/user980/excutive_regulations_2.pdf
and save it in `data/row` which is ignored by git and record with it the following: URL, the download date and file's hash.
have the script read the URL from a sources list in a file not hard-coded

## Prompt 5

Create backend/scripts/parse_source.py: for a source id in backend/config/sources.toml, read its PDF from data/raw, extract text page by page with pypdf (install it, add backend/requirements.txt), apply Unicode NFKC and remove tatweel (U+0640), then write data/processed/<id>.txt with "[[page N]]" markers and <id>.meta.json (source id, sha256 from the lock file, page count, char count). Add data/processed/ to .gitignore.
Take all paths from the existing config and lock files; no hard-coded source id, URL or filename. Add pytest tests for the cleaning function in backend/tests/ (tatweel removed, NFKC applied, page order kept).
Run `python backend/scripts/parse_source.py --source-id ref-01` and report the page count, the size of both output files, and the first 15 lines of the .txt.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 6

Replace pypdf with PyMuPDF in backend/scripts/parse_source.py: open the PDF with `import pymupdf` (not `fitz`) and read each page with `page.get_text()`, keep NFKC + tatweel removal and the same data/processed outputs and meta.json. Swap the dependency in backend/requirements.txt and delete all pypdf code.
Add a pytest case asserting the cleaned text contains no Arabic presentation forms (U+FE70–U+FEFF) and no U+0640, and that "[[page N]]" markers stay in page order.
Re-run `python backend/scripts/parse_source.py --source-id ref-01` and report the page count plus the counts of "المعدل التراكمي", "الإنذار", "حرمان", "2,75", "علوم الحاسب" in data/processed/ref-01.txt.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 7

Run `python -m pytest backend/tests -q`; if any test fails, stop and report the failures without committing.
If all pass, commit everything on the current branch feat/parse-regulation with message "feat: parse and clean source PDFs into data/processed" and push with `git push -u origin feat/parse-regulation`.
Open a pull request into main titled "feat: parse and clean source PDFs into data/processed"; body: what changed, and the verified numbers (63 pages; counts 15, 3, 3, 3, 2) plus that data/processed is git-ignored.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not merge the pull request.

## Prompt 8

Create backend/scripts/chunk_source.py: read data/processed/<id>.txt, drop every line containing ".....", and split on heading lines that are exactly "المادة <ordinal>" with at most 4 tokens; parse the Arabic ordinal to an int and attach any following "القاعدة التنفيذية للمادة X" block to that article's chunk. Text after article 73 becomes one chunk with kind "annex".
Write one JSON object per line to data/processed/chunks/<id>.jsonl: source_id, title, url, sha256 (from sources.toml and sources.lock.json, never hard-coded), kind ("article"/"annex"), article_number, heading, text, char_count.
Add pytest tests for the ordinal parser (الأولى=1, الحادية عشرة=11, العشرون=20, الثالثة والعشرون=23, الثالثة والسبعون=73) and for TOC lines being dropped. Run it on ref-01 and report chunk count, how many distinct article_number values, min and max char_count, and the char_count of chunk 62.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 9

Run `python -m pytest backend/tests -q`; if anything fails, stop and report without committing.
If it passes, commit on feat/chunk-regulation with message "feat: chunk parsed sources into per-article JSONL" and push with `git push -u origin feat/chunk-regulation`.
Open a pull request into main with that title; body: what changed, and the verified numbers (74 chunks, articles 1-73, min/max char_count 65/13546, 52 tests pass), and that data/processed/chunks/ is git-ignored.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not merge the pull request.

## Prompt 10

Create backend/config/embeddings.toml (provider, model "text-embedding-3-small", dimensions 1536, price per 1M tokens) and backend/scripts/embed_chunks.py: read data/processed/chunks/<id>.jsonl, count tokens per chunk with tiktoken, and abort listing the article numbers if any chunk exceeds the model's 8191-token limit instead of truncating. Add openai and tiktoken to backend/requirements.txt; the key comes only from OPENAI_API_KEY in .env (git-ignored), never printed or committed, and add .env.example with the variable name.
Embed in batches and write data/processed/index/<id>.npz (float32 vectors) plus <id>.index.json with model, dimensions, vector count, chunk-file sha256, total tokens and estimated cost from the configured price.
Add pytest tests with a fake client (no network): vector count equals chunk count, dimensions match config, a re-run gives identical vectors. Run it on ref-01 and report vector count, dimensions, total tokens, estimated cost, and the token count of the largest chunk.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 11

Option 1, with two changes: split only the chunks that exceed the model limit, and repeat the article heading at the start of every part so each part stands alone. Add "part" and "parts" fields to the JSONL and keep the same article_number for all parts of an article; still abort if any part stays over 8,191 tokens.
Re-chunk ref-01, then re-run embed_chunks.py and report chunk count, vector count, dimensions, total tokens, estimated cost, and the largest chunk's token count.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 12

Create backend/scripts/retrieve.py: read a source's .npz vectors and .jsonl chunks, embed a query using the same model/tokenizer from embeddings.toml, and return the top-k chunks sorted by cosine similarity. The query must be normalized using the same NFKC + tatweel removal as the parser. 
Add a CLI to run a single query and output: the top-k result's article_number, its score, and a snippet of its text.
Add pytest tests with a fake client: verify that a query exactly matching a chunk's text returns that chunk at position 0 with score 1.0.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 13

The retrieval scores are far too low (0.56 for an exact match), which suggests the query is not being normalized. In backend/scripts/retrieve.py, import the clean_text function from backend.scripts.parse_source and apply it to the query string before embedding it. 
Verify the fix by running the "Perfect Match" test: the score for "الحد الأدنى للمعدل المطلوب للتخرج هو 2,75" must be > 0.90.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 14

The retrieval scores are far too low (0.56 for an exact match), which suggests the query is not being normalized. In backend/scripts/retrieve.py, import the clean_text function from backend.scripts.parse_source and apply it to the query string before embedding it. 
Verify the fix by running the "Perfect Match" test: the score for "الحد الأدنى للمعدل المطلوب للتخرج هو 2,75" must be > 0.90.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 15

The retrieval scores are far too low (0.56 for an exact match), which suggests the query is not being normalized. In backend/scripts/retrieve.py, import the clean_text function from backend.scripts.parse_source and apply it to the query string before embedding it. 
Verify the fix by running the "Perfect Match" test: the score for "الحد الأدنى للمعدل المطلوب للتخرج هو 2,75" must be > 0.90.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 16

Keep the query clean_text call in backend/scripts/retrieve.py. Create eval/questions_regulation.json with these 10 items, each {id, question, expected_articles, note}: q1 "كم نسبة الغياب اللي تمنعني من دخول الاختبار النهائي؟" -> [25,26]; q2 "اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟" -> [32]; q3 "أقدر أأجل الترم كامل؟" -> [54]; q4 "أبغى أنسحب من مقرر، وش الشروط؟" -> [56]; q5 "كم إنذار يجيني قبل ما أفصل من الجامعة؟" -> [58]; q6 "انقطعت عن الدراسة سنة، كيف أرجع؟" -> [60]; q7 "أبغى أحول من تخصص لتخصص ثاني داخل الكلية" -> [38]; q8 "كم المعدل المطلوب عشان أتخرج؟" -> [62]; q9 "درست مقرر برا الجامعة، كيف يعادلونه؟" -> [37]; q10 "الدراسة فصلين ولا ثلاثة، وفيه صيفي؟" -> [8].
Create eval/run_retrieval_eval.py: for each question call the retriever, take top 5, print the rank of the expected article per question, then hit@1, hit@3 and hit@5 over all 10.
Add pytest tests with a fake retriever so the scoring logic is covered offline. Run the script on ref-01 and report hit@1, hit@3, hit@5 and every question that missed at k=5.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 17

Run `python -m pytest backend/tests -q`; if anything fails, stop and report.
If it passes, commit on fix/retrieve-normalization with message "feat: normalize queries and measure retrieval hit@k" and push with `git push -u origin fix/retrieve-normalization`.
Open a pull request into main with that title; body: what changed, the measured numbers (hit@1 0.50, hit@3 0.80, hit@5 0.80), and that q3 and q5 miss because of dialect-vs-legal wording.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not merge the pull request.

## Prompt 18

Add backend/config/chat.toml (model default gpt-4o-mini, temperature 0, max_output_tokens 700, price_per_1m_input/output) and backend/scripts/answer.py: retrieve top-k, put ONLY those articles in the prompt with their article number, heading and url, and ask for an Arabic answer that cites the article numbers; if the retrieved articles do not support an answer, return exactly the fallback text that says the information is not available in the regulation and refers the student to عمادة القبول والتسجيل, with an empty citations list.
Add POST /chat in the FastAPI app matching docs/api-contract.md ({message, session_id} -> {answer, citations:[{title, article, url}]}), returning 422 for an empty message or one over 1000 characters, and reading the key from .env only (never logging it).
Add pytest tests with a fake LLM and fake retriever: an answerable question returns citations, and an unsupported question returns the fallback with no citations. Then run the endpoint against 3 real questions and report the answers and citations.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 19

In backend/scripts/parse_source.py, reverse every maximal run of Arabic-Indic digits (U+0660-U+0669) and then map them to ASCII 0-9, because the PDF extraction reverses them: ٪٥٧ must become 75 and ٢٤٤١ must become 1442. Leave ASCII digit runs such as 2,75 untouched.
Add tests: '٪٥٧'->'75', '٢٤٤١'->'1442', '4,5٠'->'4,50', and '2,75' unchanged. Then re-run parse, chunk and embed for ref-01 and report: every percentage value found (all must be in 10,15,20,25,30,40,50,60,75) and the number of Arabic-Indic digits left (must be 0).
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 20

Run python -m pytest backend/tests -q; if anything fails, stop and report.
If it passes, commit on the current branch with message "feat: answer with citations, digit-order fix" and push with git push -u origin HEAD.
Open a pull request into main; body: what changed, the numbers before and after the digit fix (21 reversed percentages and 57% for attendance, now 75% and zero Arabic-Indic digits), hit@k 0.50/0.80/0.80, and that q3 and q5 still miss.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not merge the pull request.

## Prompt 21

Add keyword search over the chunk texts in backend/scripts/retrieve.py: BM25 scoring with the same NFKC + tatweel cleaning and Arabic stopword-insensitive tokenization, and fuse it with the dense ranking using Reciprocal Rank Fusion (k=60).
Add --mode dense|lexical|hybrid to the CLI (default hybrid) and keep the existing output format, then make eval/run_retrieval_eval.py accept the same flag and print hit@1, hit@3, hit@5 per mode.
Add pytest tests with fake dense and lexical rankings proving RRF ordering, including one case where dense misses and lexical finds the article.
Run the eval in all three modes on ref-01 and report the three hit@k rows side by side, plus which questions still miss at k=5 in hybrid.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 22

Run python -m pytest backend/tests -q; if anything fails, stop and report. If it passes, commit on feat/hybrid-retrieval with message "feat: fuse BM25 with dense retrieval via RRF" and push with git push -u origin feat/hybrid-retrieval, then open a PR into main with body: hit@1 0.50 -> 0.60, hit@3 and hit@5 unchanged at 0.80, q3 and q5 still miss because BM25 needs exact word forms.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not merge.

## Prompt 23

Create eval/run_answer_eval.py: for each question in eval/questions_regulation.json call the answer pipeline and record the answer text, cited article numbers, whether any citation exists, whether an expected article was cited, and latency in ms. Add one unanswerable question "متى حفل التخرج؟" that must return the fallback with no citations.
Print a per-question table, then the summary: citation_presence, expected_article_cited, median and p95 latency, and the estimated cost from chat.toml.
Add pytest tests with a fake LLM and retriever for the scoring logic, then run it live on ref-01 and report the full table and summary.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.
## Prompt 24

In backend/app/main.py add CORSMiddleware allowing exactly http://localhost:3000 with allow_credentials=True and explicit methods and headers, never "*", and change the /chat 422 responses to short codes (message_empty, message_too_long) instead of sentences.
In docs/api-contract.md add the auth endpoints the front-end team listed (register, login, logout, me, cookie session, 401 on unauthenticated chat, validation codes) under a heading "Planned, not implemented", quoting their shapes and status codes without inventing any behaviour.
Add pytest tests for the CORS headers on an OPTIONS preflight from http://localhost:3000 and for both 422 codes, then run the preflight and report the headers and status codes.
Save this prompt in "docs/prompts/prompts-log.md" under the next "Prompt N" heading. Do not commit and do not open a PR.

## Prompt 25

Yes, build it, but first create a new branch feat/plans-from-csv from an up-to-date main; don't work on main. Do your 4 steps in order and run the tests after each one. Commit locally only: don't push or open a PR until I confirm. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 26

Good work. I ran these offline and they fail: "وش مواد المستوى الخامس في علوم الحاسب" gives the overview, not level 5 (ordinal words); "وش متطلب مشروع التخرج 1 في هندسة البرمجيات" and "متى اقدر اسجل التدريب الميداني في نظم المعلومات" get no answer (course by name, training hours gate); "كم ساعة تخصص هندسة الحاسب" gets nothing (answer 160 and its split from plans-meta); "وش المواد الاختيارية في علوم الحاسب" ignores elective-pools.csv; "وش متطلب هاب 496" with no program gets nothing (answer from every plan holding it, or ask which). Fix each, add each as a test, write natural Saudi-dialect Arabic with correct number agreement (not "6 مستوى", "3 ساعة"), and shorten the source note to one line. Commit locally on the same branch, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 27

1) Yes, collapse electives to groups + hours and list one group when asked. 2) Keep Latin digits, and write ساعات not CH. Also: accept names without ال (هندسة برمجيات), and تقنية المعلومات with no track asks which track. Commit that, then on a new branch feat/academic-calendar from this one build the calendar: a script reads https://dar.ksu.edu.sa/ar/current into data/processed/calendar.json (label, start, end, Gregorian + Hijri, fetched_at) and refreshes when the page changes; a calendar route in intent.py; dates answered in code from today in Asia/Riyadh (next holiday, days left, when finals start), no model call; the fixed fallback for what the table lacks (e.g. add/drop deadlines). Test each, commit locally, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 28

When this step is done, delegate every next coding step (the calendar and after) to the Developer sub-agent, not ai-ml-engineer, and run the tests yourself after each step. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 29

Nearest event: the code is right, fix the two tests to 13, and the answer must name the event (بداية الاختبارات النهائية). Questions about الإجازة still use next_break. Commit locally only: do NOT push or open a PR. Keep using the Developer sub-agent. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 30

Add tzdata to requirements.txt. I tested offline and these fail: "متى يبدا الترم الثاني" gives أسبوع التعزيز (must be بداية الدراسة للفصل الثاني; ترم = فصل); "متى تبدأ الدراسة السنة الجاية" gives term 2 (must be the 2027/2028 start); "كم باقي", "متى بداية الصيفي" and "هل بكرة دوام" get no route (بكرة: say if tomorrow is Friday/Saturday or inside a break in the table, else that the table shows no holiday). Fix each, add each as a test, Developer sub-agent, commit locally, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 31

خلّك أنت تكملها، لا ترجعها للـ Developer Next, after the calendar fixes, on a new branch feat/chat-quality from this one, in ONE round with the Developer sub-agent: (1) follow-ups: when history exists, rewrite the question into a standalone one with one short model call before routing and retrieval, and give the classifier the history; test "كم نسبة الحرمان؟" then "وإذا عندي عذر؟". (2) the fallback and the verdict templates in Saudi dialect; quoted articles stay formal. (3) greetings, thanks and out-of-scope questions get a short dialect reply with no retrieval and no citation. Test each, run the full suite, commit locally, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 32

Two misses I found live: "شكرا لك" and "وش رايك بالهلال؟" get the regulation fallback; thanks needs a short dialect reply, and out-of-scope must say what the assistant covers instead of sending them to the registration deanship. Fix and test. Then on a new branch feat/streaming from this one: stream the regulation answer token by token over SSE (plan, calendar, small talk and templates can arrive whole), the frontend renders text as it arrives, the stop button aborts the stream, citations come in a final event. Developer sub-agent, run the full backend and frontend suites, commit locally, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 33

On branch feat/streaming there is uncommitted SSE streaming work with 3 failing tests: backend test_chat_stream.py::test_a_stopped_answer_stops_reading_the_model, frontend chatStream.test.ts (escape decoding: decode a whole escape, wait for half of one) and ChatScreen.stream.test.tsx (final body and citations replace the streamed text). Use the Developer sub-agent (not ai-ml-engineer) to fix them, and also change the reply wording 'تبي أسأل' to 'تبي تسأل'. Run the full backend and frontend suites, then commit locally on feat/streaming; do not push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 34

Two calendar routing bugs I found live (same in /chat and /chat/stream): (1) "متى يبدأ الفصل الثاني؟" and "متى ينتهي الفصل الأول" miss the calendar: accept الفصل + الأول/الثاني/الصيفي as a term, but "متى يتم فصل الطالب من الجامعة؟" must stay regulation. (2) "متى أقدر أؤجل الدراسة؟" is a deferral rule but gets the term-2 start date: متى + الدراسة alone must not route to the calendar unless the question asks when study starts or ends (تبدأ/بداية/تنتهي/نهاية). Add each sentence as a test, Developer sub-agent, full backend suite, commit locally on feat/streaming, no push. Append this prompt to docs/prompts/prompts-log.md.

## Prompt 35

The gateway's local-embedding-model now returns 768 dims but the ref-01 index has 1024, so dense and hybrid retrieval fail. Set dimensions = 768 in backend/config/embeddings.toml, re-embed ref-01 with backend/scripts/embed_chunks.py, and fix any test that assumes 1024. Then run eval/run_retrieval_eval.py in hybrid, dense and lexical modes plus the full backend suite, and report each mode's hit@1/3/5 and misses. Run no git command at all (no branch, commit or push); append this prompt to docs/prompts/prompts-log.md.

## Prompt 36

Step 2 of moving the vector index to Supabase Postgres (pgvector 0.8.2 already enabled; DATABASE_URL in .env uses the Session pooler). Add backend/db/001_chunks.sql: table chunks with the fields of data/processed/chunks/ref-01.jsonl plus embedding vector(768) (must equal dimensions in embeddings.toml) and unique(source_id, chunk_index); table index_meta keyed by source_id with the fields of ref-01.index.json; enable RLS on both; idempotent (if not exists). Add backend/scripts/apply_schema.py that applies it with psycopg from DATABASE_URL and never prints the URL; add psycopg[binary] to requirements.txt (install it in venv) and an empty DATABASE_URL= to .env.example. Do not load data or change retrieval yet; tests must stay offline. Apply it once, show both tables are empty and RLS is on, run the full backend suite. Run no git command; append this prompt to docs/prompts/prompts-log.md.

## Prompt 37

Step 3 of the Supabase move: add backend/scripts/load_index.py --source-id ref-01 that reads data/processed/chunks/<id>.jsonl, index/<id>.npz and <id>.index.json, checks they agree exactly as retrieve.load_index does (model and dimensions from embeddings.toml, vector count, chunk-file sha256), then in ONE transaction deletes that source's rows, inserts every chunk with its vector (chunk_index = row order of the npz) and upserts index_meta. Use psycopg and DATABASE_URL like apply_schema.py (never print it), reuse existing helpers instead of copying them, and add offline tests with a fake connection. Load ref-01, then show the chunks count, the index_meta row, and the max absolute difference between the DB vectors and the npz rows for chunks 0 and 74; re-run it and show the count is still 75. Do not change retrieval yet. Run the full backend suite. Run no git command; append this prompt to docs/prompts/prompts-log.md.

## Prompt 38

Step 4 of the Supabase move: let retrieval read the index from Postgres. Add a backend setting ("npz" or "postgres", default stays npz) used by retrieve.py, the eval scripts and the app. With postgres: read the source's chunks and index_meta from the DB, keep the same checks (model, dimensions, vector_count vs embeddings.toml), rank dense with SQL (embedding <=> query vector, cosine) over all chunks so RRF fusion is unchanged, build BM25 from the DB texts, and open the DB connection once per process, never per query. Existing tests stay offline on npz; add offline tests for the postgres path. Then run eval/run_retrieval_eval.py in hybrid, dense and lexical with both backends and show the per-question ranks are identical, plus the median time per query for each backend. Run the full backend suite. Run no git command; append this prompt to docs/prompts/prompts-log.md.

## Prompt 39

Routing bug: "اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟" (golden q2, article 32) goes to the get_final_exams tool because _ARABIC_OWN_FINAL_EXAMS in backend/app/tools.py matches a bare الفاينل. Make الفاينل route to the tool only when the student asks for their own exam date, time or room, and never when the question is about a rule (absence, excuse, alternative/makeup exam, deprivation, passing). Add tests: these go to the regulation: "اذا غبت عن الفاينل بعذر كيف أقدم على اختبار بديل؟", "وش يصير لو غبت عن الفاينل بدون عذر؟", "هل ينحرم الطالب من الفاينل اذا زاد غيابه؟"; these stay get_final_exams: "متى الفاينل حقي؟", "وين قاعة الفاينل؟", "متى اختباراتي النهائية؟". Run eval/run_router_eval.py before and after and the full backend suite. Run no git command; append this prompt to docs/prompts/prompts-log.md.
