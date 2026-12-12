"""HTTP API for KSU Agent.

Two endpoints, exactly as written in docs/api-contract.md: POST /chat answers a question
with an Arabic answer plus the regulation articles it cites, or a study plan's rows, or the
academic calendar's dates, or names the tools the website runs; POST /chat/with-data answers
a reasoning question from the values the student approved sending. Retrieval and generation live
in backend/scripts (retrieve.py, answer.py), a plan answer in plans_answer.py and a date
answer in calendar_answers.py; this module validates the request and maps failures to status
codes. The API key is read from .env by answer.make_client and never appears in a response or a
log line.

A reasoning reply carries a `route_token` (app/route_token.py): the route the question was
given, signed. `/chat/with-data` verifies it and answers from the route it names instead of
deciding the kind again, so a question only the classifier routed is not refused there.

A question that arrives with the conversation so far is first rewritten into one that stands on
its own (app/followup.py), and that text is what routing and retrieval read; the route token is still
signed over the student's own message, because `/chat/with-data` sends that text back. A greeting, a
thanks and a question this assistant does not cover are answered from fixed text with no retrieval at
all (backend/scripts/smalltalk.py), and the reply says so with `basis: "smalltalk"`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, AsyncIterator, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

import answer
import calendar_answers
import plans_answer
import smalltalk
from app import facts, followup, intent, route_token
from app.auth.routes import require_user, router as auth_router
from app.auth.store import User
from app.tools import ToolRequest, detect_personal_request
from app.with_data import DataError, data_size, validate_data

LOGGER = logging.getLogger(__name__)

app = FastAPI(title="KSU Agent", version="0.1.0")

# The front-end dev server is the only browser origin allowed, and it sends
# cookies, so the origin is named exactly and never "*": a wildcard with
# credentials is rejected by browsers and would let any page call the API.
# Methods and headers are listed explicitly for the same reason.
ALLOWED_ORIGINS = ["http://localhost:3000"]
ALLOWED_METHODS = ["GET", "POST", "OPTIONS"]
ALLOWED_HEADERS = ["Content-Type", "Accept"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=ALLOWED_METHODS,
    allow_headers=ALLOWED_HEADERS,
)

app.include_router(auth_router)

# The whole body of a reasoning answer is small: one entry per tool the reply named,
# with the fields the contract lists. A body over this is refused before it is parsed.
MAX_WITH_DATA_BYTES = 20 * 1024

# The endpoints whose validation failures answer with a short code.
ANSWER_PATHS = ("/chat", "/chat/stream", "/chat/with-data")

# What a failure of the answer service says: `/chat` answers 503 with this sentence, and
# `/chat/stream` says the same thing as the short code `unavailable` in an error event.
UNAVAILABLE_DETAIL = "the answer service is unavailable; please try again"
STREAM_UNAVAILABLE = "unavailable"

# A streamed answer is one event per frame, so nothing between the process and the browser may
# hold it back, and the browser must read it as it arrives rather than after the last event.
STREAM_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@app.middleware("http")
async def _refuse_oversized_with_data(request, call_next):
    """A body over the contract's limit is a 422 with a code, not a parse attempt.

    The path is the one the router dispatches on (scope["path"]), not request.url.path:
    Starlette rebuilds request.url from the Host header and the raw path (PYSEC-2026-248),
    so a crafted request could make the two differ and skip this check.
    """
    if request.method == "POST" and request.scope.get("path") == "/chat/with-data":
        body = await request.body()
        if len(body) > MAX_WITH_DATA_BYTES:
            LOGGER.info("rejected a with-data request: data_too_large")
            return JSONResponse(
                status_code=422, content={"detail": "data_too_large"}
            )
    return await call_next(request)


def _message_validation_code(exc: RequestValidationError) -> str | None:
    """The short code for a bad `message`, or None for any other failure.

    The front-end switches on these codes, so the body is `{"detail": "<code>"}`
    and never a sentence: `message_empty` for an absent, empty or blank question,
    `message_too_long` for one over the contract's limit.
    """
    for error in exc.errors():
        if "message" not in error.get("loc", ()):
            continue
        if error.get("type") == "string_too_long":
            return "message_too_long"
        if error.get("type") in {"value_error", "missing"}:
            return "message_empty"
    return None


def _validation_code(exc: RequestValidationError) -> str:
    """The short code for a rejected body, whatever field it was.

    FastAPI's own 422 body repeats the offending input, and on /chat/with-data that input is
    a value the student approved for one answer (ADR 0001, rule 2), so both answer paths
    always answer with a code: `data_invalid` for a `data` the contract does not allow,
    `route_invalid` for a `route_token` that does not bind this question to this student,
    `history_invalid` for an earlier turn that is not one this API accepts, and
    `bad_request` for anything else, such as a body that is not JSON.
    """
    code = _message_validation_code(exc)
    if code is not None:
        return code
    if any("history" in error.get("loc", ()) for error in exc.errors()):
        return "history_invalid"
    if any("route_token" in error.get("loc", ()) for error in exc.errors()):
        return "route_invalid"
    if any("data" in error.get("loc", ()) for error in exc.errors()):
        return "data_invalid"
    return "bad_request"


@app.exception_handler(RequestValidationError)
async def _chat_validation_error(request, exc: RequestValidationError):
    """Answer a chat validation failure with a code; leave everything else alone."""
    path = request.scope.get("path")
    if path in ANSWER_PATHS:
        code = _validation_code(exc)
        LOGGER.info("rejected a request to %s: %s", path, code)
        return JSONResponse(status_code=422, content={"detail": code})
    return await request_validation_exception_handler(request, exc)


# The turns a request may carry: the website sends the last three exchanges (six turns) with
# each question, and the server keeps none of it (ADR 0001: no session, no history file, no log
# line carrying the text).
MAX_HISTORY_TURNS = 6


class HistoryTurn(BaseModel):
    """One earlier turn of the conversation, as the website holds it.

    It is context for the answer and never a source of a fact (answer.HISTORY_RULES): the server
    only passes it into this question's prompt and stores nothing.
    """

    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=answer.MAX_QUESTION_CHARS)

    @field_validator("content")
    @classmethod
    def _content_is_not_blank(cls, value: str) -> str:
        """A blank turn carries no conversation, so it is refused rather than sent."""
        content = value.strip()
        if not content:
            raise ValueError("history_invalid")
        return content


class ChatRequest(BaseModel):
    """The request body from docs/api-contract.md."""

    message: str = Field(..., max_length=answer.MAX_QUESTION_CHARS)
    # Accepted so a client can keep its conversation id; the endpoint keeps no
    # history yet, so the value is not used.
    session_id: str | None = Field(default=None, max_length=128)
    # The conversation so far, held by the website and sent with each question. It is
    # passed into this question's prompt and stored nowhere (ADR 0001).
    history: list[HistoryTurn] = Field(
        default_factory=list, max_length=MAX_HISTORY_TURNS
    )

    @field_validator("message")
    @classmethod
    def _message_is_not_blank(cls, value: str) -> str:
        """An empty or whitespace-only question is a 422, not a model call."""
        message = value.strip()
        if not message:
            raise ValueError("message_empty")
        return message


class WithDataRequest(ChatRequest):
    """`/chat/with-data`: the question, the token it was routed with, and its values.

    `route_token` is the one `/chat` issued for this question and this student (app/route_token.py);
    `data` is one entry per tool the token names, and `validate_data` checks the keys against that
    list and each value against the tool's contract fields.
    """

    data: dict[str, Any] = Field(default_factory=dict)
    route_token: str = Field(..., max_length=2048)

class CitationModel(BaseModel):
    """One cited article, in the contract's field order."""

    title: str
    article: int | None
    url: str


# What an answer rests on: the regulation, the student's own numbers, a programme's plan
# table, the academic calendar's dates, or nothing at all (a greeting, a thanks and a question
# outside this assistant's scope). The website says which before the student reads a number no
# article supports.
Basis = Literal["regulation", "student_data", "plan", "calendar", "smalltalk"]


class ChatResponse(BaseModel):
    """An answer, in the contract's field order.

    `basis` says what the answer rests on: "regulation" when the regulation answers the question,
    "student_data" when the student's own numbers are all there is, "plan" when the answer comes from a
    programme's study plan table, "calendar" when it comes from the academic calendar's dates, and
    "smalltalk" when it is a general reply with no source behind it (a greeting, a thanks, or a question
    outside this assistant's scope), so the website can say so before the student reads a number that no
    article supports.
    """

    type: Literal["answer"] = "answer"
    answer: str
    citations: list[CitationModel]
    basis: Basis = "regulation"


class ToolResponse(BaseModel):
    """A tool the website runs in the student's browser, in the contract's order.

    The backend names the tool and nothing else: the values are read and kept on the
    student's device (ADR 0001), so this body never carries them.
    """

    type: Literal["tool"] = "tool"
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class ReasonResponse(BaseModel):
    """The tools a reasoning question needs, in the contract's order, and its route token.

    Nothing but names: the website runs these tools, shows the student what would be sent, and
    asks for consent for this one question (ADR 0001, rule 5). `route_token` binds the answer to
    the route the question was given, so `/chat/with-data` never has to decide it again.
    """

    type: Literal["reason"] = "reason"
    tools: list[str]
    route_token: str

@lru_cache
def get_config() -> answer.ChatConfig:
    """The chat config, read from backend/config/chat.toml once."""
    return answer.load_config()


@lru_cache
def get_retriever() -> answer.Retriever:
    """The retriever for the configured source; the index loads on first use.

    Which index it reads — the npz files or Postgres — is the INDEX_BACKEND
    setting, resolved by retrieve.make_searcher, and the postgres backend opens one
    connection for the process and keeps it.
    """
    return answer.make_searcher(get_config().source_id)


@lru_cache
def get_source() -> answer.SourceRef | None:
    """The regulation's title and URL from sources.toml, for citing an article retrieval missed."""
    return answer.load_source(get_config().source_id)


@lru_cache
def get_client():
    """The chat client; the key is read from .env here and nowhere else."""
    return answer.make_client(get_config())


@lru_cache
def get_plan_source() -> Path:
    """The directory the study-plan tables are read from, for a plan answer.

    The hand-supplied CSV set is what the project ships; a directory of parsed JSON tables is read
    too (plans_answer.load_plan decides which one it has). The answer reads it per question and
    caches nothing, because the table is small and a fetch may have replaced it.
    """
    return plans_answer.DEFAULT_PLANS_DIR


@lru_cache
def get_calendar_source() -> Path:
    """The parsed academic calendar a date answer is built from.

    It is the file `fetch_calendar.py` writes from the page its config names. The answer reads
    it per question and caches nothing, because the table is small and a fetch may have
    replaced it.
    """
    return calendar_answers.DEFAULT


@lru_cache
def get_reasoning() -> facts.ReasoningConfig:
    """The reasoning thresholds and fixed queries, read from reasoning.toml once."""
    return facts.load_config()


@dataclass(frozen=True)
class _RegulationQuestion:
    """A question only the regulation answer can answer, and what that answer needs.

    Every other route is answered from fixed text or a table with no model call, so this is the
    one place a model is asked: `/chat` asks it once, and `/chat/stream` streams it. Both read
    the prompt from `answer.build_answer_prompt`, so the wire request is the same one.
    """

    question: str
    config: answer.ChatConfig
    client: Any
    history: list[dict]


@app.post(
    "/chat",
    response_model=ChatResponse | ToolResponse | ReasonResponse,
)
def chat(
    request: ChatRequest, user: User = Depends(require_user)
) -> ChatResponse | ToolResponse | ReasonResponse:
    """Answer one question: a tool request, a reasoning request, or an answer.

    A greeting, a thanks and a question this assistant does not cover are answered from fixed
    text with `basis: "smalltalk"` and no retrieval at all.

    Only for a signed-in student: require_user answers 401 before this runs. The student is
    taken here rather than through `dependencies`, because a reasoning reply carries a token
    that names the student it was issued for.
    """
    outcome = _route(request, user)

    if isinstance(outcome, _RegulationQuestion):
        return _regulation_answer(outcome)

    return outcome


def _route(
    request: ChatRequest, user: User
) -> ChatResponse | ToolResponse | ReasonResponse | _RegulationQuestion:
    """The reply this question is given, or the question the regulation answers.

    Everything that needs no model call is answered here — a greeting, a thanks and an
    out-of-scope question from fixed text, a tool or reasoning request from the route the regex
    or the classifier names, a plan question from the plan table and a date question from the
    calendar table — so `/chat` and `/chat/stream` decide a question exactly once, in one place,
    and the stream never needs a second path.
    """
    # A greeting, a thanks and a question this assistant does not cover are answered with fixed
    # text and no retrieval at all (app/intent.py's `detect_smalltalk_route`): no index is loaded, no
    # model is called, and no article is cited, so the reply costs nothing and can carry no claim.
    if intent.detect_smalltalk_route(request.message) is not None:
        LOGGER.info(
            "answered a %d-character question as %s",
            len(request.message),
            intent.SMALLTALK,
        )
        return _smalltalk_response(request.message)

    # A follow-up names no subject of its own («وإذا عندي عذر؟»), so with the conversation so far it
    # is first rewritten into a question that stands on its own, and that text is what every route below
    # reads (app/followup.py). With no history there is nothing to resolve and the call is skipped. The
    # route token is still signed over the student's own message, because `/chat/with-data` sends that
    # text back.
    question = _standalone_question(request)

    # The regex is the fast path: it costs nothing, so it decides first and its answer is
    # never second guessed. Only tool names and the route are logged — never the question.
    personal = detect_personal_request(question)

    if personal is not None:
        route = intent.route_name(personal, question)
        LOGGER.info("routed a question to %s by regex", route)
        return _personal_response(
            personal, route=route, user_id=user.id, message=request.message
        )

    # A question about a study plan is answered from the plan table (app/intent.py's
    # `detect_plan_route`): the table holds every number, so it costs no model call, and the
    # answer never comes from the regulation corpus. A question that names a course but no programme is
    # answered by the one plan that holds it, or asks which programme when several do; a question with
    # neither costs no plan load. A table that is absent or unreadable falls through to the regulation
    # answer rather than failing the question.
    plan_route = intent.detect_plan_route(question)

    if plan_route is not None:
        LOGGER.info("routed a question to %s by plan table", plan_route)

    plan = _plan_answer(question, plan_route)

    if plan is not None:
        LOGGER.info(
            "answered a %d-character question from %s",
            len(question),
            plan_route or "the plan tables",
        )
        return _plan_response(plan)

    # A question about a date is answered from the academic calendar table (app/intent.py's
    # `detect_calendar_route`): the table holds every date, so it costs no model call, and the
    # answer is counted from today in Riyadh rather than from a model's guess. A question whose
    # date the table does not carry answers the fixed sentence that names the deanship, and a table
    # that is absent or unreadable falls through to the regulation answer it had before.
    if intent.detect_calendar_route(question) == intent.CALENDAR:
        LOGGER.info("routed a question to %s by calendar table", intent.CALENDAR)

        date_answer = _calendar_answer(question)

        if date_answer is not None:
            LOGGER.info(
                "answered a %d-character question from the calendar table",
                len(question),
            )
            return _calendar_response(date_answer)

    # The regex recognised nothing, so the model is asked which route the question takes
    # (app/intent.py). It costs one short call, and it is the only model call a tool answer
    # ever makes: the values are still read in the student's browser.
    # The client, the config and the index are built here rather than through Depends:
    # FastAPI solves dependencies before the request body, so a dependency would load the
    # index for a body it then rejects with a 422. Called after validation, a rejected
    # request costs nothing.
    # All of it runs inside the try, the index and the key included: a missing index file,
    # a missing API key and anything unexpected answer the same 503. Only the exception's
    # type is logged, because an error's message can carry the question and uvicorn logs a
    # chained traceback with it.
    try:
        config = get_config()
        client = get_client()
        # The earlier turns are the conversation so far, and they are context for the route: a
        # follow-up the regex does not recognise can still be routed with them.
        route = intent.classify(
            question,
            client=client,
            config=config,
            history=[turn.model_dump() for turn in request.history],
        )
        personal = intent.request_for(route)

        if personal is not None:
            return _personal_response(
                personal, route=route, user_id=user.id, message=request.message
            )
    except Exception as exc:
        LOGGER.error("chat failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503, detail=UNAVAILABLE_DETAIL
        ) from None

    return _RegulationQuestion(
        question=question,
        config=config,
        client=client,
        # The earlier turns are the website's, not the server's: they go into this question's
        # prompt and are kept nowhere. Only their number is ever logged.
        history=[turn.model_dump() for turn in request.history],
    )


def _regulation_answer(regulation: _RegulationQuestion) -> ChatResponse:
    """The regulation's answer, asked once, as `/chat` has always asked it.

    Only the exception's type is logged, because an error's message can carry the question and
    uvicorn logs a chained traceback with it.
    """
    try:
        result = answer.answer_question(
            regulation.question,
            retriever=get_retriever(),
            client=regulation.client,
            config=regulation.config,
            source=get_source(),
            history=regulation.history,
        )
    except Exception as exc:
        LOGGER.error("chat failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503, detail=UNAVAILABLE_DETAIL
        ) from None

    LOGGER.info(
        "answered a %d-character question with %d citation(s) and %d earlier turn(s)",
        len(regulation.question),
        len(result.citations),
        len(regulation.history),
    )
    return _answer_response(result)


def _standalone_question(request: ChatRequest) -> str:
    """The question as one that stands on its own, or as the student asked it.

    A follow-up names no subject of its own, so the conversation so far is what says what it asks
    about (app/followup.py). One short model call resolves it, and only when there is history to read:
    with none the question is returned as it is and nothing is called.

    A rewrite that fails, or that names no usable question, returns the student's own message, so the
    answer is the one it was before this module existed rather than a 503. Building the client can fail
    too — a missing key does — and that is the same: the question stands as asked.
    """
    if not request.history:
        return request.message

    try:
        return followup.resolve(
            request.message,
            [turn.model_dump() for turn in request.history],
            client=get_client(),
            config=get_config(),
        )
    except Exception as exc:
        LOGGER.error("the follow-up rewrite was unavailable: %s", type(exc).__name__)
        return request.message


def _smalltalk_response(message: str) -> ChatResponse:
    """A greeting, a thanks or a question outside the scope: fixed text and no source.

    Nothing is behind the reply, so it carries no citation and its `basis` says so: the website's note
    under it says it is a general reply rather than a cited answer (frontend's `Citations`).
    """
    return ChatResponse(answer=smalltalk.reply(message), basis="smalltalk", citations=[])


def _personal_response(
    personal: ToolRequest, *, route: str, user_id: str, message: str
) -> ToolResponse | ReasonResponse:
    """The reply for a question answered with tools, whichever router decided it.

    A reasoning reply carries the route token, so `/chat/with-data` answers from the kind and the
    tools this question was given instead of deciding them again with the regex alone.
    """
    if personal.reasoning:
        return ReasonResponse(
            tools=list(personal.tools),
            route_token=route_token.issue(
                user_id=user_id,
                message=message,
                kind=intent.kind_for(route),
                tools=personal.tools,
            ),
        )

    return ToolResponse(tool=personal.tools[0])

def _plan_answer(
    message: str, route: str | None
) -> plans_answer.PlanAnswer | None:
    """The plan table's answer, or None when the tables do not hold it.

    `route` is the plan route the regex found, or None when the question named no programme: then the
    answer comes from the one plan that holds the course the question names, or asks which programme when
    several do.

    A table that is absent (the CSV set is git-ignored), unreadable, or missing the programme answers
    None, so the question falls through to the regulation answer it had before. Only the exception's type is
    logged: its message can name a file, and the question is never logged.
    """
    try:
        if route is not None and intent.needs_a_track(route):
            # The programme's plans exist; the student only left out which track, so the answer asks.
            return plans_answer.answer_track_question(
                route.removeprefix(intent.PLAN_PREFIX),
                plans_dir_or_incoming=get_plan_source(),
            )

        return plans_answer.answer_plan_question(
            message,
            intent.plan_program(route) if route is not None else None,
            plans_dir_or_incoming=get_plan_source(),
        )
    except (OSError, ValueError) as exc:
        LOGGER.error("the plan table answered nothing: %s", type(exc).__name__)
        return None


def _plan_response(plan: plans_answer.PlanAnswer) -> ChatResponse:
    """A plan answer, cited against the plan's own label and with no page to link to.

    An answer that names several plans cites none of them: `citation_title` is empty, so the body
    carries no citation rather than a citation for a plan that may not be the student's.
    """
    if not plan.citation_title:
        return ChatResponse(answer=plan.text, basis="plan", citations=[])

    return ChatResponse(
        answer=plan.text,
        basis="plan",
        citations=[
            CitationModel(
                title=plan.citation_title,
                article=None,
                url=plan.citation_url,
            )
        ],
    )


def _calendar_answer(
    message: str,
) -> calendar_answers.CalendarAnswer | None:
    """The calendar table's answer, or None when it does not hold the date.

    The table is the only source of a date this answer states: no model is called, so no date in
    it comes from one. A table that is absent (it is written by `fetch_calendar.py`, and
    git-ignored), unreadable, or not fit to answer from answers None, so the question falls
    through to the regulation answer rather than failing. Only the exception's type is logged: its
    message can name a file, and the question is never logged.
    """
    try:
        return calendar_answers.answer_calendar_question(
            message, path=get_calendar_source()
        )
    except (OSError, ValueError) as exc:
        LOGGER.error("the calendar table answered nothing: %s", type(exc).__name__)
        return None


def _calendar_response(
    calendar_answer: calendar_answers.CalendarAnswer,
) -> ChatResponse:
    """A date answer, cited against the calendar page it came from.

    The page has a URL of its own, so the citation links to it, unlike a plan's label: the
    student can open the table the date was read from.
    """
    return ChatResponse(
        answer=calendar_answer.text,
        basis="calendar",
        citations=[
            CitationModel(
                title=calendar_answer.citation_title,
                article=None,
                url=calendar_answer.citation_url,
            )
        ],
    )


def _answer_response(
    result: answer.Answer, basis: Basis = "regulation"
) -> ChatResponse:
    """The contract's answer body, in its field order."""
    return ChatResponse(
        answer=result.answer,
        basis=basis,
        citations=[
            CitationModel(
                title=citation.title,
                article=citation.article,
                url=citation.url,
            )
            for citation in result.citations
        ],
    )


@app.post("/chat/stream")
def chat_stream(
    request: ChatRequest,
    http_request: Request,
    user: User = Depends(require_user),
) -> StreamingResponse:
    """Answer one question as `/chat` does, streaming the regulation answer.

    The body, the sign-in and the validation codes are `/chat`'s own: the same `ChatRequest`,
    `require_user` and `_validation_code`. The difference is how the answer arrives. A question
    no model answers (a greeting, a tool request, a reasoning request, a plan or a date question)
    arrives as one `delta` with its text, or with none when it has no text, and then the `final`
    body — so the client reads every route the same way.

    The regulation's answer is streamed from the model as it arrives: each piece is a `delta`
    carrying the model's own raw text, which the client buffers until the answer field of the JSON
    reply begins. When the stream ends the whole reply is parsed and cited exactly as `/chat`
    parses and cites it, and that body is the one `final` event. A failure is one `error` event
    with the short code `/chat` answers with, and no `final` at all: the accumulated text is not
    an answer, because the citation contract was never checked.

    Only for a signed-in student: require_user answers 401 before this runs.
    """
    try:
        outcome = _route(request, user)
    except HTTPException as exc:
        # Nothing has been sent yet, so a failure that came before the first piece is still
        # the one event a client reads, and it is the code `/chat` answers with.
        return StreamingResponse(
            _error_events(exc),
            media_type="text/event-stream",
            headers=STREAM_HEADERS,
        )

    if isinstance(outcome, _RegulationQuestion):
        return StreamingResponse(
            _regulation_events(outcome, http_request),
            media_type="text/event-stream",
            headers=STREAM_HEADERS,
        )

    return StreamingResponse(
        _reply_events(outcome),
        media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )


def _event(name: str, payload: dict[str, Any]) -> str:
    """One server-sent event: its name, its JSON body, and the blank line that ends it."""
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _error_events(exc: HTTPException) -> AsyncIterator[str]:
    """A failure as the one event a client reads: its short code and no final body."""
    yield _event("error", {"detail": _error_code(exc)})


def _error_code(exc: HTTPException) -> str:
    """The short code a failure is streamed as: `/chat`'s 503 is `unavailable`."""
    if exc.status_code == 503:
        return STREAM_UNAVAILABLE

    return str(exc.detail)


async def _reply_events(
    reply: ChatResponse | ToolResponse | ReasonResponse,
) -> AsyncIterator[str]:
    """A reply no model is behind: one delta with its text, then the final body.

    A plan, a calendar and a small-talk answer has text, so it arrives as one delta and the
    client renders it at once; a tool or a reasoning reply has no text of its own, so only the
    final body travels. The client reads both with the same two handlers.
    """
    text = getattr(reply, "answer", "")

    if text:
        yield _event("delta", {"text": text})

    yield _event("final", reply.model_dump())


async def _regulation_events(
    regulation: _RegulationQuestion, http_request: Request
) -> AsyncIterator[str]:
    """The regulation's answer, streamed from the model piece by piece.

    The prompt is built and the model is read in a worker thread, because both block, and the
    pieces travel to this loop through a queue: the first piece leaves as soon as it arrives.
    When the stream ends the accumulated text is parsed and cited exactly as `/chat` does it, and
    that body is the `final` event; a failure is one `error` event and no `final`.

    A client that disconnects sets `stop`: the worker reads no further piece, so a stopped answer
    costs no more tokens, and nothing more is sent.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue()
    stop = threading.Event()

    def put(item: tuple[str, dict[str, Any]] | None) -> None:
        """Hand one item to the loop, unless the client is already gone."""
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # the loop is closed: the client is gone
            pass

    def produce() -> None:
        """Read the model and hand each piece over; the thread never raises."""
        try:
            prompt = answer.build_answer_prompt(
                regulation.question,
                retriever=get_retriever(),
                history=regulation.history,
            )

            if prompt.messages is None:
                # Nothing citable was retrieved, so the fixed fallback is the whole answer
                # and the model is never called: the same body `/chat` returns.
                LOGGER.info("nothing citable retrieved; returning the fallback answer")
                put(
                    (
                        "final",
                        _answer_response(
                            answer.Answer(
                                answer=answer.FALLBACK_ANSWER,
                                citations=(),
                                used_fallback=True,
                            )
                        ).model_dump(),
                    )
                )
                return

            pieces: list[str] = []

            for piece in answer.stream_model(
                regulation.config,
                regulation.client,
                prompt.messages,
                should_stop=stop.is_set,
            ):
                pieces.append(piece)
                put(("delta", {"text": piece}))

            # The whole reply is validated and cited exactly as `/chat` validates and
            # cites it, so a streamed answer can never cite an article `/chat` would refuse.
            result = answer.answer_from_reply(
                "".join(pieces), prompt.results, config=regulation.config
            )

            LOGGER.info(
                "answered a %d-character question with %d citation(s) and %d earlier turn(s)",
                len(prompt.question),
                len(result.citations),
                len(regulation.history),
            )
            put(("final", _answer_response(result).model_dump()))
        except Exception as exc:
            # Only the exception's type is logged: its message can carry the question.
            LOGGER.error("the streamed answer failed: %s", type(exc).__name__)
            put(("error", {"detail": STREAM_UNAVAILABLE}))
        finally:
            # The queue's sentinel is the last thing the reader sees, after any event.
            put(None)

    worker = threading.Thread(target=produce, name="chat-stream", daemon=True)
    worker.start()

    try:
        while True:
            item = await queue.get()

            if item is None:
                return

            name, payload = item
            yield _event(name, payload)

            if await http_request.is_disconnected():
                return
    finally:
        # A client that disconnected stops the model: no further piece is read, and the
        # pieces already read are dropped with the request.
        stop.set()


@app.post(
    "/chat/with-data",
    response_model=ChatResponse,
)
def chat_with_data(
    request: WithDataRequest, user: User = Depends(require_user)
) -> ChatResponse:
    """Answer one reasoning question from the student's own values.

    The body carries the values the website read in the browser, once, after the student
    approved this one question (ADR 0001, rule 5). Only tool names, the size of the data and
    the latency are logged: never the question, never a value, and never the text of an error.

    A verdict kind (absences, academic warning, graduation, GPA target, exam clash) is answered
    from the computed numbers and the template, with no model call at all.

    The kind and the tools come from the token `/chat` issued for this question, not from the
    regex again: a question only the classifier routed would otherwise be refused here.
    """
    started = time.monotonic()

    try:
        claim = route_token.verify(
            request.route_token, user_id=user.id, message=request.message
        )
    except route_token.RouteTokenError:
        # The token's text is never logged: it is a signature, and it names no value anyway.
        LOGGER.info("rejected a with-data request: route_invalid")
        raise HTTPException(status_code=422, detail="route_invalid") from None

    kind = claim.kind

    try:
        data = validate_data(request.data, claim.tools)
    except DataError as exc:
        LOGGER.info("rejected a with-data request: %s", exc.code)
        raise HTTPException(status_code=422, detail=exc.code) from exc

    # Everything that touches the values runs inside the try, the fact computation included: an
    # unexpected error there is the same 503 as one from the answer, and only the exception's
    # type is logged, because an error's message can carry a value from the prompt and uvicorn
    # logs a chained traceback with it.
    try:
        # The numbers are computed here, in code, and never by the model: the answer explains
        # them and states no other number (app/facts.py). The extra queries are the kind's
        # fixed ones, so no value of the student's is ever part of a query.
        reasoning = get_reasoning()
        computed = facts.build_facts(kind, data, reasoning.thresholds, request.message)
        extra_queries = reasoning.retrieval.get(kind, ()) if kind else ()
        needs_regulation = facts.needs_regulation(kind)

        # A verdict kind is answered from the template and the computed numbers alone: there is
        # nothing for the model to phrase and nothing it could get wrong, so it is never called
        # and the client is not even built. Retrieval still runs, for the citations.
        if answer.is_verdict_kind(kind):
            result = answer.answer_from_facts(
                kind,
                request.message,
                retriever=get_retriever(),
                facts=computed,
                needs_regulation=needs_regulation,
                extra_queries=extra_queries,
                source=get_source(),
            )
        else:
            result = answer.answer_question(
                request.message,
                retriever=get_retriever(),
                client=get_client(),
                config=get_config(),
                student_data=data,
                facts=computed,
                extra_queries=extra_queries,
                needs_regulation=needs_regulation,
                source=get_source(),
            )
    except Exception as exc:
        LOGGER.error("with-data failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="the answer service is unavailable; please try again",
        ) from None

    LOGGER.info(
        "answered a %s question with %s (%d bytes of data) in %d ms",
        kind,
        ", ".join(data),
        data_size(data),
        round((time.monotonic() - started) * 1000),
    )
    return _answer_response(
        result, "regulation" if needs_regulation else "student_data"
    )
