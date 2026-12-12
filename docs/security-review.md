# Security review — 2026-12-12

SWE 485 Milestone 3. The [review rubric](review-rubric.md) section C (security) and D
(privacy), applied to the whole system as deployed on Render.

**Scope.** `backend/app/main.py`, `backend/app/auth/`, `backend/app/route_token.py`,
`backend/app/with_data.py`, `backend/scripts/answer.py`, `backend/db/`, the extension's
manifest, `background.ts`, `handler.ts`, `config.ts` and `storage.ts`, `frontend/next.config`,
`render.yaml`, and the dependencies in `backend/requirements.txt`,
`frontend/package.json` and `extension/package.json`.

**Method.** Reading the code paths above; `pip-audit -r backend/requirements.txt`;
`npm audit --omit=dev` in `frontend/` and `extension/`; a pattern scan of every added line
in the git history for keys, tokens and DSNs with a password; the existing privacy audit
(`test_privacy_audit.py`); and a test for each FAIL that fails on the old code.

**Reviewer.** Claude, working from the rubric at Ahmed's request; every finding below was
checked against the code or a command output before it was written down.

## Summary

| Verdict | Count | Findings |
| :--- | :---: | :--- |
| FAIL | 1 (fixed) | S1 |
| WARN | 7 | S2–S8 |
| PASS | 14 | P1–P14 |

## FAIL — fixed in this review

### S1. The 20 KB limit on `/chat/with-data` could be skipped (C2)

**What.** The middleware that refuses a body over `MAX_WITH_DATA_BYTES` (20 KB) compared
`request.url.path` with `"/chat/with-data"`. Starlette rebuilds `request.url` from the
`Host` header and the raw path without validating them (PYSEC-2026-248, the same family as
PYSEC-2026-161). A request with `Host: testserver/x` has `request.url.path ==
"/x/chat/with-data"`, so the check did not match, while the router still dispatched the
request to `/chat/with-data`.

**Impact.** A signed-in student with a valid route token could send a data block of any
size to the model: the cost per call (NFR-12) and the latency grow with it, and the 20 KB
contract the privacy design relies on (the data block is small and only what the
question needs) did not hold. Requires a session and a route token, so not anonymous.

**Evidence.** `test_a_host_header_carrying_a_path_does_not_skip_the_size_check` sends a
25 KB data block with that `Host` header. On the old code: **200 OK**, the model was
called. On the fixed code: 422 `data_too_large`, no model call.

**Fix.** The middleware and the validation handler read `request.scope["path"]`, the path
the router dispatches on, instead of `request.url.path`. Nothing else in the backend
reads `request.url` for a decision.

## WARN

| # | Check | Finding | Why WARN, not FAIL | Plan |
| :--- | :--- | :--- | :--- | :--- |
| S2 | C8 | `starlette 0.49.3` (pulled in by `fastapi 0.121.0`) has five advisories: PYSEC-2026-161, -248, -249, -2280, -2281 | The one reachable from our code (-248, via `request.url`) is closed by S1. We serve no static files (-2281, and it is Windows only), define no `HTTPEndpoint` (-2280) and parse no forms (-249); -161 needs `request.url` for a decision, which we no longer do | Upgrade FastAPI to a release on Starlette ≥ 1.3.1 in its own PR with the full suite (R-18) |
| S3 | C8 | `npm audit` in `frontend/`: PostCSS ≤ 8.5.22 inside Next 15.5.29 (one high, one moderate), source-map file read and an XSS in CSS stringify | PostCSS runs at build time on our own CSS; no student or third-party CSS reaches it. The fix npm offers is Next 16, a breaking upgrade. `extension/`: 0 vulnerabilities | Upgrade Next in its own PR (R-18) |
| S4 | C9 | `/auth/login` has no limit on attempts per email or per address | scrypt (N = 2¹⁴) makes each guess cost tens of milliseconds; the e-mail code has its own limit of 5 attempts; accounts hold no academic data (ADR 0001) | Per-email and per-IP throttle with a 429 (R-17) |
| S5 | C9 | No limit on questions per user: every signed-in student can call the model without bound | Most routes make no model call; the gateway key has its own spend limit; the free Render instance bounds throughput | Daily question cap per user, counted in Postgres (R-17, NFR-12) |
| S6 | C1 | `email_verification = false` in `auth.toml`, and Render does not override it: anyone can register any `@student.ksu.edu.sa` address without owning it | The account gives access to a chat whose history lives in the browser and to no stored personal data; Edugate/LMS data is read only through the extension in the student's own session | Turn verification on once SMTP is configured on Render |
| S7 | C10 | The extension's `externally_connectable` and `ALLOWED_ORIGINS` include `http://localhost:3000` in the build students install | Consent is set only in the popup (`popup.ts`), and only for the categories the student ticked; a local page needs the student's own machine | Build the released extension without the localhost origin |
| S8 | C7 | The web app sends no `X-Frame-Options` / `frame-ancestors` and no CSP; the API serves `/docs` publicly (it is Render's health check) | The pages hold no secrets and every state change needs the session cookie, which is `SameSite=lax`; `/docs` shows the API shape, which is in the repository anyway | Add `headers()` in `next.config` with `frame-ancestors 'none'`; health-check a small `/health` instead of `/docs` |

## PASS

| # | Check | Evidence |
| :--- | :--- | :--- |
| P1 | C1 | `/chat`, `/chat/stream` and `/chat/with-data` depend on `require_user` (401 without a session) |
| P2 | C3 | Every query in `store_pg.py` and `postgres_index.py` passes values as parameters; the only formatted part is the schema name, checked against a pattern at construction (`invalid schema name`) |
| P3 | C4 | The data block is JSON with `<`, `>` and `&` escaped (`answer.py`, fixed in `1c4102a` after a review); the system prompt says the block is data, never instructions |
| P4 | C4 | The route token is an HMAC-SHA256 over user, question hash, kind, tools and time; compared with `hmac.compare_digest`; non-canonical base64 refused (`2c922cd`) |
| P5 | C5 | No real secret in the history: the pattern scan of every added line found four DSNs, all test placeholders (`s3cr3t-pass`, `SENT-PW-8q`, `not-a-real-password`, the `.env.example` template). Keys come from `.env` or the environment; `DATABASE_URL` is redacted in errors; gitleaks runs in CI |
| P6 | C6 | Passwords: scrypt with a 16-byte random salt, constant-time comparison, and a dummy hash for unknown e-mails so timing does not reveal which accounts exist |
| P7 | C6 | Session tokens: 32 random bytes; only their SHA-256 is stored; logout deletes the server session; sessions expire after 7 days |
| P8 | C7 | Session cookie `httpOnly`, `SameSite=lax`, `Secure` on Render (`AUTH_COOKIE_SECURE=true` in `render.yaml`) |
| P9 | C2 | Message length, history length, session-id and route-token lengths are bounded by the request models; the with-data body by S1's check |
| P10 | C10 | Extension permissions: `storage` and the two KSU hosts only; no `tabs`, no `<all_urls>` |
| P11 | D1 | No KSU password anywhere: the extension reads pages in the student's own session (NFR-06, `manifest.test.ts`) |
| P12 | D2 | `test_privacy_audit.py` puts a sentinel in every field of every tool and checks logs at DEBUG and every error body: no value appears |
| P13 | D3 | Consent changes only in the extension popup; a web page can ask for a tool but not grant itself a category (`handler.ts` checks `categoriesAllowed`) |
| P14 | — | Database: row-level security on every table (`001_chunks.sql`, `002_auth.sql`) with no policy, so only the service connection reads them; CORS allows only `localhost:3000`, and on Render the browser reaches the API through the web app's same-origin `/api` rewrite |

## Re-run

```bash
python -m pip install pip-audit && python -m pip_audit -r backend/requirements.txt
(cd frontend && npm audit --omit=dev); (cd extension && npm audit --omit=dev)
python -m pytest backend/tests/test_with_data.py backend/tests/test_privacy_audit.py -q
```
