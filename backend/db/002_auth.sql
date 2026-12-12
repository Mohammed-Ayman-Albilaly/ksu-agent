-- 002_auth.sql — accounts, sessions and email codes, moved out of SQLite into Postgres.
--
-- On Render's free plan the disk is wiped on every deploy, restart and wake from idle,
-- so data/private/auth.sqlite3 lost every account. These three tables hold the same
-- rows as backend/app/auth/store.py's SQLite schema, column for column, and
-- app/auth/store_pg.py reads and writes them when AUTH_BACKEND=postgres.
--
-- What is stored: a password is only ever its scrypt hash, a session only the SHA-256
-- of its token and an email code only its digest (app/auth/security.py), exactly as in
-- SQLite. Nothing here is the raw token, code or password.
--
-- Every statement is idempotent, so apply_schema.py can be re-run:
--   python backend/scripts/apply_schema.py --sql backend/db/002_auth.sql
--
-- Row level security is on with no policy, as for the chunk tables: the anon and
-- authenticated roles of Supabase's REST API see nothing, and only the backend's own
-- connection (the table owner) reads and writes.

CREATE TABLE IF NOT EXISTS public.app_users (
    id             text        PRIMARY KEY,
    full_name      text        NOT NULL,
    email          text        NOT NULL,
    password_hash  text        NOT NULL,
    lang           text        NOT NULL,
    email_verified boolean     NOT NULL DEFAULT false,
    created_at     timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT app_users_email_key UNIQUE (email)
);

COMMENT ON TABLE public.app_users IS
    'KSU Agent accounts. password_hash is scrypt; the password itself is never stored.';

CREATE TABLE IF NOT EXISTS public.app_sessions (
    token_hash text   PRIMARY KEY,
    user_id    text   NOT NULL REFERENCES public.app_users (id) ON DELETE CASCADE,
    expires_at bigint NOT NULL
);

CREATE INDEX IF NOT EXISTS app_sessions_user_id_idx ON public.app_sessions (user_id);
CREATE INDEX IF NOT EXISTS app_sessions_expires_at_idx ON public.app_sessions (expires_at);

COMMENT ON TABLE public.app_sessions IS
    'Signed-in sessions. token_hash is the SHA-256 of the cookie token; expires_at is Unix seconds.';

CREATE TABLE IF NOT EXISTS public.app_email_codes (
    email      text    PRIMARY KEY,
    code_hash  text    NOT NULL,
    expires_at bigint  NOT NULL,
    sent_at    bigint  NOT NULL,
    attempts   integer NOT NULL DEFAULT 0
);

COMMENT ON TABLE public.app_email_codes IS
    'The pending email verification code per address, as a digest only.';

ALTER TABLE public.app_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.app_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.app_email_codes ENABLE ROW LEVEL SECURITY;
