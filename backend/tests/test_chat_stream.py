"""Tests for POST /chat/stream — fake retriever and fake streaming model, so no network.

The model's answer is streamed as its raw text, so the deltas here are pieces of the same JSON
reply `test_answer.py`'s fake returns whole, and the final event is the body `/chat` returns for
the same question. Nothing depends on the real model, the real index or a real API key.
"""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import answer
from app import main
from app.auth.routes import require_user
from app.auth.store import User

from test_answer import (
    GRADUATION_TEXT,
    TITLE,
    URL,
    FakeRetriever,
    make_result,
    reply,
    write_config,
)
from test_calendar import TODAY as CALENDAR_TODAY
from test_calendar import write_calendar
from test_plans_answer import write_incoming

QUESTION = "كم المعدل المطلوب عشان أتخرج؟"
PLAN_QUESTION = "وش مستوى ٤ في هندسة البرمجيات"
CALENDAR_QUESTION = "متى أقرب إجازة؟"
SMALLTALK_QUESTION = "السلام عليكم"
REASON_QUESTION = "هل أقدر أتخرج الفصل القادم؟"
TOOL_QUESTION = "كم معدلي التراكمي؟"

ANSWER_TEXT = "الحد الأدنى للمعدل التراكمي 2,75 من 5,00 (المادة 62)."
# The model's whole reply: the JSON object the client buffers until "answer": appears.
ANSWER_REPLY = reply(True, ANSWER_TEXT)
# The classifier's reply, which costs one short call before the answer.
REGULATION_ROUTE = json.dumps({"route": "regulation"})

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


class FakeStreamingClient:
    """A chat model whose answer arrives in pieces, and whose routing reply is whole.

    `contents` is what `invoke` answers, one entry per call and the last entry repeated; `pieces`
    is what `stream` yields, one chunk each. `fail_after` pieces are streamed and then the call
    raises `error`, which is how a provider that dies mid-answer is played back.
    """

    def __init__(
        self,
        contents=None,
        *,
        pieces=None,
        error=None,
        fail_after=None,
    ):
        self.contents = (
            list(contents) if isinstance(contents, list) else [contents]
        )
        self.pieces = list(pieces if pieces is not None else self.contents)
        self.error = error
        self.fail_after = fail_after
        self.calls = []
        self.stream_calls = []
        # What the model itself has handed over, and whether its stream was closed.
        self.read = 0
        self.closed = False

    def invoke(self, messages, **kwargs):
        """The LangChain call shape: the messages are the input, the rest a request."""
        self.calls.append({"messages": messages, **kwargs})
        content = (
            self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        )
        return SimpleNamespace(
            content=content,
            usage_metadata={"input_tokens": 1200, "output_tokens": 80},
        )

    def stream(self, messages, **kwargs):
        """The reply as it arrives, one piece at a time."""
        self.stream_calls.append({"messages": messages, **kwargs})
        try:
            for index, piece in enumerate(self.pieces):
                if self.fail_after is not None and index == self.fail_after:
                    raise self.error or RuntimeError("provider is down")
                self.read += 1
                yield SimpleNamespace(content=piece)
        finally:
            self.closed = True


def pieces_of(text, size=9):
    """The reply cut into the pieces a stream sends, in order."""
    return [text[index : index + size] for index in range(0, len(text), size)]


def events(text):
    """The events of an SSE body, in the order they were sent, with their JSON payloads."""
    parsed = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        name = None
        data = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data.append(line[len("data:") :].strip())
        assert name is not None, block
        parsed.append((name, json.loads("\n".join(data))))
    return parsed


def deltas(parsed):
    """The text of every delta event, in order."""
    return [payload["text"] for name, payload in parsed if name == "delta"]


def final_of(parsed):
    """The payload of the one final event."""
    finals = [payload for name, payload in parsed if name == "final"]
    assert len(finals) == 1
    return finals[0]


@pytest.fixture
def api(tmp_path, monkeypatch):
    """A TestClient whose retriever, streaming model and config are local fakes."""

    # The plan and calendar tables are written here, so no question reads the real data dir,
    # and today is pinned, so a date answer does not depend on the day the tests run.
    plans = write_incoming(tmp_path / "incoming")
    calendar = write_calendar(tmp_path)
    monkeypatch.setattr(
        main.calendar_answers, "today_in_riyadh", lambda: CALENDAR_TODAY
    )

    def make(
        *,
        reply_content=ANSWER_REPLY,
        pieces=None,
        error=None,
        fail_after=None,
    ):
        chat_client = FakeStreamingClient(
            [REGULATION_ROUTE, reply_content],
            pieces=pieces_of(reply_content) if pieces is None else pieces,
            error=error,
            fail_after=fail_after,
        )
        retriever = FakeRetriever([make_result(62, GRADUATION_TEXT)])
        config = answer.load_config(write_config(tmp_path / "chat.toml"))

        monkeypatch.setattr(main, "get_retriever", lambda: retriever)
        monkeypatch.setattr(main, "get_client", lambda: chat_client)
        monkeypatch.setattr(main, "get_config", lambda: config)
        monkeypatch.setattr(main, "get_plan_source", lambda: plans)
        monkeypatch.setattr(main, "get_calendar_source", lambda: calendar)
        monkeypatch.setitem(
            main.app.dependency_overrides, require_user, lambda: SIGNED_IN
        )

        return TestClient(main.app), chat_client

    yield make


# --- the regulation answer streams ---------------------------------------------------


def test_a_regulation_answer_streams_its_text_then_one_final_event(api):
    client, _fake = api()

    response = client.post("/chat/stream", json={"message": QUESTION})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    parsed = events(response.text)
    names = [name for name, _payload in parsed]
    # One or more deltas, then exactly one final event, which is the last thing sent.
    assert names[-1] == "final"
    assert names.count("final") == 1
    assert set(names[:-1]) == {"delta"}
    # The deltas are the model's own raw text, in the order it sent it.
    assert "".join(deltas(parsed)) == ANSWER_REPLY


def test_the_final_event_is_the_body_chat_returns_for_the_same_question(api):
    stream_client, _fake = api()
    streamed = events(stream_client.post("/chat/stream", json={"message": QUESTION}).text)

    chat_client, _fake = api()
    chatted = chat_client.post("/chat", json={"message": QUESTION}).json()

    assert final_of(streamed) == chatted


def test_the_final_event_carries_the_validated_answer_and_its_citations(api):
    client, _fake = api()

    body = final_of(
        events(client.post("/chat/stream", json={"message": QUESTION}).text)
    )

    # The answer is the model's answer field, never the raw JSON it arrived in.
    assert body["answer"] == ANSWER_TEXT
    assert "supported" not in body["answer"]
    # The citations are the ones /chat selects for this answer: article 62 was retrieved.
    assert body["citations"] == [{"title": TITLE, "article": 62, "url": URL}]
    assert body["basis"] == "regulation"


def test_the_streamed_request_is_the_one_chat_sends(api):
    """The JSON mode still travels in extra_body: a truncated reply must be readable."""
    stream_client, streamed = api()
    stream_client.post("/chat/stream", json={"message": QUESTION})

    chat_client, chatted = api()
    chat_client.post("/chat", json={"message": QUESTION})

    sent = streamed.stream_calls[0]
    asked = chatted.calls[-1]

    for key in ("model", "temperature", "max_tokens", "extra_body"):
        assert sent[key] == asked[key]

    # A top-level response_format would take LangChain's structured-output path, which raises
    # on a reply cut off at the output limit instead of returning the text.
    assert "response_format" not in sent


def test_a_truncated_reply_still_answers_the_fixed_fallback(api):
    """A reply cut off at the output limit is the fallback, exactly as /chat answers it."""
    truncated = '{"supported": true, "answer": "الحد الأدنى للمعدل'
    client, _fake = api(reply_content=truncated)

    body = final_of(
        events(client.post("/chat/stream", json={"message": QUESTION}).text)
    )

    assert body["answer"] == answer.FALLBACK_ANSWER
    assert body["citations"] == []


def test_a_model_that_fails_emits_error_and_no_final(api):
    client, _fake = api(error=RuntimeError("provider is down"), fail_after=1)

    response = client.post("/chat/stream", json={"message": QUESTION})
    parsed = events(response.text)
    names = [name for name, _payload in parsed]

    # The text that arrived is not sent as a final: the citation contract was never checked.
    assert "final" not in names
    assert names.count("error") == 1
    assert parsed[-1] == ("error", {"detail": "unavailable"})
    # Neither the provider's message nor the question reaches the body.
    assert "provider is down" not in response.text
    assert QUESTION not in response.text


def test_a_stopped_answer_stops_reading_the_model(tmp_path):
    """A client that disconnects stops the model call: no more pieces are read."""
    client = FakeStreamingClient(
        [REGULATION_ROUTE, ANSWER_REPLY], pieces=pieces_of(ANSWER_REPLY, 5)
    )
    config = answer.load_config(write_config(tmp_path / "chat.toml"))
    read = []

    for piece in answer.stream_model(
        config,
        client,
        [{"role": "user", "content": QUESTION}],
        should_stop=lambda: bool(read),
    ):
        read.append(piece)

    assert len(read) == 1
    assert client.read == 1
    # The model's own stream is closed, so the provider is told to stop.
    assert client.closed is True


# --- the routes with no model call: one delta, then the final body --------------------


def test_a_plan_answer_is_one_delta_then_the_final_body(api):
    client, fake = api()

    parsed = events(
        client.post("/chat/stream", json={"message": PLAN_QUESTION}).text
    )

    assert [name for name, _payload in parsed] == ["delta", "final"]
    body = final_of(parsed)
    assert body["basis"] == "plan"
    assert deltas(parsed) == [body["answer"]]
    assert fake.calls == [] and fake.stream_calls == []


def test_a_calendar_answer_is_one_delta_then_the_final_body(api):
    client, fake = api()

    parsed = events(
        client.post("/chat/stream", json={"message": CALENDAR_QUESTION}).text
    )

    assert [name for name, _payload in parsed] == ["delta", "final"]
    body = final_of(parsed)
    assert body["basis"] == "calendar"
    assert deltas(parsed) == [body["answer"]]
    assert fake.calls == [] and fake.stream_calls == []


def test_a_smalltalk_answer_is_one_delta_then_the_final_body(api):
    client, fake = api()

    parsed = events(
        client.post("/chat/stream", json={"message": SMALLTALK_QUESTION}).text
    )

    assert [name for name, _payload in parsed] == ["delta", "final"]
    body = final_of(parsed)
    assert body["basis"] == "smalltalk"
    assert body["citations"] == []
    assert deltas(parsed) == [body["answer"]]
    # A greeting costs no model call and no retrieval.
    assert fake.calls == [] and fake.stream_calls == []


# --- the replies that carry no text -------------------------------------------------


def test_a_reasoning_question_still_issues_its_route_token(api):
    client, fake = api()

    parsed = events(
        client.post("/chat/stream", json={"message": REASON_QUESTION}).text
    )

    body = final_of(parsed)
    assert body["type"] == "reason"
    assert body["tools"] == ["get_plan_progress", "get_gpa"]
    assert body["route_token"]
    # No text to stream, so only the final body travels and no model is called.
    assert [name for name, _payload in parsed] == ["final"]
    assert fake.calls == [] and fake.stream_calls == []


def test_a_tool_question_keeps_its_tool_reply(api):
    client, fake = api()

    parsed = events(
        client.post("/chat/stream", json={"message": TOOL_QUESTION}).text
    )

    assert [name for name, _payload in parsed] == ["final"]
    assert final_of(parsed) == {"type": "tool", "tool": "get_gpa", "args": {}}
    assert fake.calls == [] and fake.stream_calls == []


# --- validation and sign-in ---------------------------------------------------------


def test_an_empty_message_is_the_same_422_code_as_chat(api):
    client, fake = api()

    response = client.post("/chat/stream", json={"message": ""})

    assert response.status_code == 422
    assert response.json() == {"detail": "message_empty"}
    assert fake.calls == [] and fake.stream_calls == []


def test_a_message_over_the_limit_is_the_same_422_code_as_chat(api):
    client, _fake = api()

    response = client.post(
        "/chat/stream", json={"message": "س" * (answer.MAX_QUESTION_CHARS + 1)}
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "message_too_long"}


def test_the_stream_requires_a_signed_in_student(api, monkeypatch):
    client, _fake = api()
    monkeypatch.delitem(main.app.dependency_overrides, require_user)

    response = client.post("/chat/stream", json={"message": QUESTION})

    assert response.status_code == 401
