"""A follow-up becomes a question that stands on its own — a fake chat client, so no network.

`app/followup.py` makes one short model call with the conversation so far and uses its reply for
routing and retrieval, because a follow-up names no subject of its own. Two rules are tested here: the
second question of the pair «كم نسبة الحرمان؟» then «وإذا عندي عذر؟» is routed and retrieved as a question
about the excuse for an absence, and the question a route token is signed over stays the student's own
message — the rewritten one never replaces it.
"""

import json

import pytest
from fastapi.testclient import TestClient

import answer
from app import followup, intent, main, route_token
from app.auth.routes import require_user
from app.auth.store import User

from test_answer import (
    TITLE,
    URL,
    FakeChatClient,
    FakeRetriever,
    make_result,
    reply,
    write_config,
)

CONFIG = answer.ChatConfig(
    provider="openai",
    model="gpt-4o-mini",
    temperature=0.0,
    max_output_tokens=700,
    price_per_1m_input=0.15,
    price_per_1m_output=0.60,
    source_id="ref-01",
)

FIRST_QUESTION = "كم نسبة الحرمان؟"
FOLLOW_UP = "وإذا عندي عذر؟"
STANDALONE = "كم نسبة الحرمان وهل يقبل العذر عن الغياب؟"

HISTORY = [
    {"role": "user", "content": FIRST_QUESTION},
    {
        "role": "assistant",
        "content": "إذا زاد غيابك عن 25% تحرم من الاختبار النهائي (المادة 25).",
    },
]

# Article 26 of the ingested regulation: the excuse an absence may be accepted for.
ARTICLE_26 = make_result(
    26,
    "يجوز لمجلس الكلية أو المعهد رفع الحرمان والسماح للطالب بدخول الاختبار النهائي، "
    "شريطة أن يقدم الطالب عذرًا يقبله المجلس.",
)

ANSWER_ABOUT_THE_EXCUSE = (
    "إذا عندك عذر يقبله المجلس، يقدر يرفع الحرمان ويدخلك الاختبار النهائي (المادة 26)."
)

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


def rewritten(question=STANDALONE):
    """The model's rewrite reply, as it arrives in message.content."""
    return json.dumps({"question": question}, ensure_ascii=False)


def resolved(content=None, error=None, history=HISTORY, message=FOLLOW_UP):
    """The question `followup.resolve` returns, with the fake's calls kept."""
    client = FakeChatClient(content, error)
    question = followup.resolve(message, history, client=client, config=CONFIG)

    return question, client


# --- the rewrite is made only when there is something to resolve --------------


def test_no_history_returns_the_question_and_makes_no_call():
    """A first question has nothing to resolve, so the rewrite costs nothing."""
    question, client = resolved(content=rewritten(), history=[])

    assert question == FOLLOW_UP
    assert client.calls == []


def test_no_history_at_all_makes_no_call():
    question, client = resolved(content=rewritten(), history=None)

    assert question == FOLLOW_UP
    assert client.calls == []


def test_the_follow_up_becomes_a_question_that_stands_on_its_own():
    question, _client = resolved(content=rewritten())

    assert question == STANDALONE


def test_a_question_that_already_stands_on_its_own_is_repeated_unchanged():
    question, _client = resolved(content=rewritten(FIRST_QUESTION), message=FIRST_QUESTION)

    assert question == FIRST_QUESTION


# --- the call the rewrite makes ---------------------------------------------


def test_the_call_reads_the_conversation_and_then_the_follow_up():
    _question, client = resolved(content=rewritten())
    messages = client.calls[0]["messages"]

    assert [message["role"] for message in messages] == [
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert messages[1]["content"] == HISTORY[0]["content"]
    assert messages[2]["content"] == HISTORY[1]["content"]
    assert messages[3]["content"] == FOLLOW_UP


def test_the_call_is_one_short_rewrite_and_not_an_answer():
    """The JSON mode is the answer's, and the output limit is a question's, not an answer's."""
    _question, client = resolved(content=rewritten())
    call = client.calls[0]

    assert call["model"] == CONFIG.model
    assert call["temperature"] == 0.0
    assert call["max_tokens"] == followup.FOLLOWUP_MAX_TOKENS
    assert call["max_tokens"] < CONFIG.max_output_tokens
    assert call["timeout"] == followup.FOLLOWUP_TIMEOUT_SECONDS
    # The answer's JSON-mode placement, so a reply cut off at the limit is read as text.
    assert call["extra_body"] == {"response_format": {"type": "json_object"}}
    assert "response_format" not in call


def test_the_call_keeps_the_thinking_mode_the_config_names():
    from dataclasses import replace

    client = FakeChatClient(rewritten())

    followup.resolve(
        FOLLOW_UP,
        HISTORY,
        client=client,
        config=replace(CONFIG, reasoning_effort="none"),
    )

    assert client.calls[0]["extra_body"] == {
        "response_format": {"type": "json_object"},
        "reasoning_effort": "none",
    }


def test_an_old_answer_is_cut_so_it_cannot_crowd_out_the_question():
    long_answer = "س" * 900
    history = [
        {"role": "user", "content": FIRST_QUESTION},
        {"role": "assistant", "content": long_answer},
    ]

    _question, client = resolved(content=rewritten(), history=history)

    assert client.calls[0]["messages"][2]["content"] == long_answer[: followup.TURN_CHARS]


def test_the_conversation_is_read_from_its_last_turns_only():
    history = [{"role": "user", "content": f"س-{index}"} for index in range(10)]

    _question, client = resolved(content=rewritten(), history=history)

    assert len(client.calls[0]["messages"]) == 1 + followup.MAX_TURNS + 1


# --- a rewrite never fails the answer ---------------------------------------


def test_a_failed_call_returns_the_question_as_asked():
    question, client = resolved(error=RuntimeError("network is down"))

    assert question == FOLLOW_UP
    assert len(client.calls) == 1


def test_a_timeout_returns_the_question_as_asked():
    question, _client = resolved(error=TimeoutError("too slow"))

    assert question == FOLLOW_UP


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "   ",
        "ليس سؤالًا",
        json.dumps({"route": "regulation"}),
        json.dumps({"question": ""}),
        json.dumps({"question": "   "}),
        json.dumps({"question": 42}),
        json.dumps(["سؤال"]),
    ],
)
def test_an_unusable_reply_returns_the_question_as_asked(content):
    question, _client = resolved(content=content)

    assert question == FOLLOW_UP


def test_a_rewrite_over_the_contracts_limit_returns_the_question_as_asked():
    too_long = "س" * (answer.MAX_QUESTION_CHARS + 1)

    question, _client = resolved(content=rewritten(too_long))

    assert question == FOLLOW_UP


def test_a_wrapped_rewrite_is_still_read():
    question, _client = resolved(
        content='Here is the question:\n{"question": "' + STANDALONE + '"}\n'
    )

    assert question == STANDALONE


# --- privacy ---------------------------------------------------------------


def test_the_log_names_only_the_lengths_and_whether_a_rewrite_happened(caplog):
    with caplog.at_level("DEBUG", logger="app.followup"):
        resolved(content=rewritten())

    assert "rewritten=True" in caplog.text
    assert FOLLOW_UP not in caplog.text
    assert STANDALONE not in caplog.text
    assert FIRST_QUESTION not in caplog.text
    assert "الحرمان" not in caplog.text


def test_a_failed_rewrite_logs_no_question_and_no_reply(caplog):
    with caplog.at_level("DEBUG", logger="app.followup"):
        resolved(error=RuntimeError(f"provider said no to {FIRST_QUESTION}"))

    assert FOLLOW_UP not in caplog.text
    assert FIRST_QUESTION not in caplog.text
    assert "provider said no" not in caplog.text


# --- the classifier reads the conversation too --------------------------------


def test_the_classifier_is_given_the_conversation_as_context():
    """A follow-up the regex does not recognise can still be routed with the turns."""
    client = FakeChatClient(json.dumps({"route": "reason:absences"}))

    route = intent.classify(FOLLOW_UP, client=client, config=CONFIG, history=HISTORY)

    assert route == "reason:absences"
    call = client.calls[0]
    assert intent.HISTORY_CONTEXT in call["messages"][0]["content"]
    assert HISTORY[0]["content"] in call["messages"][0]["content"]
    # The question is still the only user text sent.
    assert [message["role"] for message in call["messages"]] == ["system", "user"]
    assert call["messages"][1]["content"] == FOLLOW_UP


def test_the_classifier_is_asked_the_question_alone_without_history():
    client = FakeChatClient(json.dumps({"route": "regulation"}))

    intent.classify(FOLLOW_UP, client=client, config=CONFIG)

    assert client.calls[0]["messages"][0]["content"] == intent.SYSTEM_PROMPT


def test_the_classifier_reads_the_last_six_turns_and_cuts_an_old_answer():
    client = FakeChatClient(json.dumps({"route": "regulation"}))
    history = [{"role": "user", "content": f"س-{index}"} for index in range(9)]
    history.append({"role": "assistant", "content": "س" * 900})

    intent.classify(FOLLOW_UP, client=client, config=CONFIG, history=history)

    system = client.calls[0]["messages"][0]["content"]
    assert "س-3" not in system
    assert "س-4" in system
    assert "س" * 401 not in system
    assert "س" * intent.HISTORY_TURN_CHARS in system


# --- the endpoint: the pair, routed and retrieved as one question ------------


@pytest.fixture
def api(tmp_path, monkeypatch):
    """A TestClient whose retriever, chat client and config are fakes."""

    def make(results=None, content=None, error=None):
        chat_client = FakeChatClient(content, error)
        retriever = FakeRetriever(results or [ARTICLE_26])
        config = answer.load_config(write_config(tmp_path / "chat.toml"))

        monkeypatch.setattr(main, "get_retriever", lambda: retriever)
        monkeypatch.setattr(main, "get_client", lambda: chat_client)
        monkeypatch.setattr(main, "get_config", lambda: config)
        monkeypatch.setitem(main.app.dependency_overrides, require_user, lambda: SIGNED_IN)

        return TestClient(main.app), chat_client, retriever

    yield make


def test_the_follow_up_is_routed_and_retrieved_as_the_rewritten_question(api):
    """«وإذا عندي عذر؟» after «كم نسبة الحرمان؟» is a question about the excuse, not a new one."""
    client, fake, retriever = api(
        content=[
            rewritten(),
            json.dumps({"route": "regulation"}),
            reply(True, ANSWER_ABOUT_THE_EXCUSE),
        ]
    )

    response = client.post(
        "/chat", json={"message": FOLLOW_UP, "history": HISTORY}
    )

    assert response.status_code == 200
    body = response.json()
    # The rewrite reached routing: the classifier's own question is the rewritten one.
    assert fake.calls[1]["messages"][-1]["content"] == STANDALONE
    # And retrieval: the retriever was asked the rewritten question and no other.
    assert [query for query, _k in retriever.queries] == [STANDALONE]
    # The answer is about the excuse for an absence, cited against its article.
    assert "عذر" in body["answer"]
    assert body["answer"] == ANSWER_ABOUT_THE_EXCUSE
    assert body["citations"] == [{"title": TITLE, "article": 26, "url": URL}]
    assert body["basis"] == "regulation"


def test_the_route_token_is_signed_over_the_students_own_message(api):
    """`/chat/with-data` sends the original text back, so the token must bind it."""
    client, _fake, _retriever = api(content=rewritten("هل أنا قريب من الحرمان؟"))

    response = client.post(
        "/chat", json={"message": "وإذا تجاوزت؟", "history": HISTORY}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "reason"
    assert body["tools"] == ["get_absences"]
    # The rewritten question routed it, and the token still binds the question as asked.
    claim = route_token.verify(
        body["route_token"], user_id=SIGNED_IN.id, message="وإذا تجاوزت؟"
    )
    assert claim.kind == "absences"
    with pytest.raises(route_token.RouteTokenError):
        route_token.verify(
            body["route_token"],
            user_id=SIGNED_IN.id,
            message="هل أنا قريب من الحرمان؟",
        )


def test_no_history_costs_no_rewrite_call(api):
    """The pair's first question is answered by the one call an answer makes."""
    client, fake, retriever = api(
        content=[json.dumps({"route": "regulation"}), reply(True, "الحرمان (المادة 25).")]
    )

    response = client.post("/chat", json={"message": FIRST_QUESTION})

    assert response.status_code == 200
    assert len(fake.calls) == 2
    assert [query for query, _k in retriever.queries] == [FIRST_QUESTION]
