"""Greetings, thanks and questions outside the scope — fixed text, no model call, no retrieval.

`backend/scripts/smalltalk.py` answers a greeting, a thanks and a question this assistant does not
cover with one fixed reply each, and `app/intent.py`'s `smalltalk` route is that module's own test. Two
rules are tested here: a greeting or a thanks must be the whole message, so a real question is never
answered with a greeting, and a smalltalk reply carries no citation and calls nothing.
"""

import json

import pytest
from fastapi.testclient import TestClient

import answer
import smalltalk
from app import intent, main
from app.auth.routes import require_user
from app.auth.store import User

from test_answer import (
    FakeChatClient,
    FakeRetriever,
    make_result,
    reply,
    write_config,
)

GREETINGS = (
    "السلام عليكم",
    "السلام عليكم ورحمة الله وبركاته",
    "هلا",
    "هلا والله",
    "مرحبا",
    "أهلا وسهلا",
    "صباح الخير",
    "مساء الخير",
    "hello",
    "hi",
)

THANKS = (
    "شكرا",
    "شكرا جزيلا",
    "مشكور",
    "مشكورة",
    "يعطيك العافية",
    "الله يعطيك العافية",
    "جزاك الله خير",
    "thanks",
    "thank you",
)

OUT_OF_SCOPE = (
    "وش أفضل مطعم في الرياض؟",
    "اكتب لي قصيدة",
    "اقترح لي فيلم أشوفه",
    "وش الطقس بكرة؟",
)

# Real questions: a greeting in front of a question is the question, and so is a thanks in front
# of one. Answering any of these with a greeting would lose what the student asked.
REAL_QUESTIONS = (
    "كيف أقدم على اختبار بديل؟",
    "هلا، كيف أقدم على اختبار بديل؟",
    "السلام عليكم، ما شروط الحرمان؟",
    "شكرا، وش معدلي؟",
    "ما شروط الحرمان؟",
    "كم نسبة الحرمان؟",
    "هل أقدر أتخرج الفصل القادم؟",
    "متى الاختبارات النهائية؟",
)

REGULATION_QUESTION = "كيف أقدم على اختبار بديل؟"

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


# --- the route's own words -------------------------------------------------


@pytest.mark.parametrize("message", GREETINGS)
def test_a_greeting_is_a_smalltalk_route(message):
    assert smalltalk.route_for(message) == smalltalk.GREETING
    assert intent.detect_smalltalk_route(message) == intent.SMALLTALK


@pytest.mark.parametrize("message", THANKS)
def test_a_thanks_is_a_smalltalk_route(message):
    assert smalltalk.route_for(message) == smalltalk.THANKS
    assert intent.detect_smalltalk_route(message) == intent.SMALLTALK


@pytest.mark.parametrize("message", OUT_OF_SCOPE)
def test_a_question_outside_the_scope_is_a_smalltalk_route(message):
    assert smalltalk.route_for(message) == smalltalk.OUT_OF_SCOPE
    assert intent.detect_smalltalk_route(message) == intent.SMALLTALK


@pytest.mark.parametrize("message", REAL_QUESTIONS)
def test_a_real_question_never_takes_the_route(message):
    """A greeting must be the whole message, or the question after it is what is routed."""
    assert smalltalk.route_for(message) is None
    assert intent.detect_smalltalk_route(message) is None


# --- the three replies ----------------------------------------------------


def test_the_greeting_reply_greets_and_offers_to_help():
    text = smalltalk.reply("السلام عليكم")

    assert text == smalltalk.GREETING_REPLY
    assert "حياك" in text
    # What the assistant covers, so the student knows what to ask next.
    assert "لائحة" in text
    assert "التقويم" in text


def test_the_thanks_reply_answers_the_thanks():
    text = smalltalk.reply("يعطيك العافية")

    assert text == smalltalk.THANKS_REPLY
    assert "العفو" in text
    assert "يعافيك" in text


def test_the_out_of_scope_reply_says_what_it_covers_and_offers_to_help():
    text = smalltalk.reply("وش أفضل مطعم في الرياض؟")

    assert text == smalltalk.OUT_OF_SCOPE_REPLY
    # It says briefly what the assistant does cover: a regulation, a plan, a calendar.
    assert "لائحة" in text
    assert "الخطة" in text
    assert "التقويم" in text
    # And it offers to help with one of them, rather than only refusing.
    assert "؟" in text


@pytest.mark.parametrize("message", GREETINGS + THANKS + OUT_OF_SCOPE)
def test_a_smalltalk_reply_cites_no_article(message):
    text = smalltalk.reply(message)

    assert "المادة" not in text
    assert "article" not in text.lower()


def test_every_reply_is_one_short_paragraph():
    for message in GREETINGS + THANKS + OUT_OF_SCOPE:
        text = smalltalk.reply(message)

        assert "\n" not in text
        assert 0 < len(text) < 300


# --- the endpoint: a smalltalk reply costs nothing --------------------------


@pytest.fixture
def api(tmp_path, monkeypatch):
    """A TestClient whose retriever, chat client and config are fakes."""

    def make(results=None, content=None, error=None):
        chat_client = FakeChatClient(content, error)
        retriever = FakeRetriever(results or [make_result(25, "نص المادة")])
        config = answer.load_config(write_config(tmp_path / "chat.toml"))

        monkeypatch.setattr(main, "get_retriever", lambda: retriever)
        monkeypatch.setattr(main, "get_client", lambda: chat_client)
        monkeypatch.setattr(main, "get_config", lambda: config)
        monkeypatch.setitem(main.app.dependency_overrides, require_user, lambda: SIGNED_IN)

        return TestClient(main.app), chat_client, retriever

    yield make


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("السلام عليكم", smalltalk.GREETING_REPLY),
        ("هلا", smalltalk.GREETING_REPLY),
        ("صباح الخير", smalltalk.GREETING_REPLY),
        ("شكرا", smalltalk.THANKS_REPLY),
        ("مشكور", smalltalk.THANKS_REPLY),
        ("يعطيك العافية", smalltalk.THANKS_REPLY),
        ("وش أفضل مطعم في الرياض؟", smalltalk.OUT_OF_SCOPE_REPLY),
        ("اكتب لي قصيدة", smalltalk.OUT_OF_SCOPE_REPLY),
    ],
)
def test_a_smalltalk_question_is_answered_with_its_reply_and_no_source(
    api, monkeypatch, message, expected
):
    """No index is loaded, no model is called and no article is cited."""
    client, fake, _retriever = api(content=reply(True, "نص المادة (المادة 25)."))

    def refuse(*_args, **_kwargs):
        raise AssertionError("a smalltalk reply must not reach the model or retrieval")

    monkeypatch.setattr(main, "get_retriever", refuse)
    monkeypatch.setattr(main, "get_client", refuse)

    response = client.post("/chat", json={"message": message})

    assert response.status_code == 200
    assert response.json() == {
        "type": "answer",
        "answer": expected,
        "citations": [],
        "basis": "smalltalk",
    }
    assert fake.calls == []


def test_a_regulation_question_is_answered_as_before(api):
    """«كيف أقدم على اختبار بديل؟» is a regulation question, not a greeting."""
    client, fake, retriever = api(
        content=[
            json.dumps({"route": "regulation"}),
            reply(True, "تقدم على اختبار بديل (المادة 25)."),
        ]
    )

    response = client.post("/chat", json={"message": REGULATION_QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] != smalltalk.GREETING_REPLY
    assert body["basis"] == "regulation"
    assert len(fake.calls) == 2
    assert [query for query, _k in retriever.queries] == [REGULATION_QUESTION]


def test_a_greeting_followed_by_a_question_routes_on_the_question(api):
    """The question after the greeting is what is answered, never the greeting."""
    client, _fake, retriever = api(
        content=[
            json.dumps({"route": "regulation"}),
            reply(True, "تقدم على اختبار بديل (المادة 25)."),
        ]
    )

    response = client.post("/chat", json={"message": "هلا، كيف أقدم على اختبار بديل؟"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] != smalltalk.GREETING_REPLY
    assert body["basis"] == "regulation"
    assert [query for query, _k in retriever.queries] == [
        "هلا، كيف أقدم على اختبار بديل؟"
    ]


@pytest.mark.parametrize(
    "message",
    [
        "شكرا لك",
        "شكرا لكم",
        "شكرا لك على المساعدة",
        "الله يعطيك العافية",
    ],
)
def test_a_thanks_carrying_a_pronoun_is_still_a_thanks(message):
    """«شكرا لك» is «شكرا» with a word after it, so it is a thanks and not a question."""
    assert smalltalk.route_for(message) == smalltalk.THANKS


@pytest.mark.parametrize(
    "message",
    [
        "وش رايك بالهلال؟",
        "من أفضل فريق الهلال ولا النصر؟",
        "وش رايك في الاتحاد",
        "مباراة الأهلي اليوم",
    ],
)
def test_a_question_about_a_team_is_out_of_scope(message):
    """A team is named with a preposition in front, and it is not a regulation question."""
    assert smalltalk.route_for(message) == smalltalk.OUT_OF_SCOPE


def test_the_out_of_scope_reply_says_what_the_assistant_covers():
    """It offers the three things it does cover, and never sends the student to the deanship."""
    reply = smalltalk.OUT_OF_SCOPE_REPLY

    assert "أساعدك" in reply
    assert "لائحة" in reply
    assert "خطتك" in reply
    assert "التقويم" in reply
    assert "عمادة" not in reply


def test_a_smalltalk_reply_never_leaks_the_question(api, caplog):
    client, _fake, _retriever = api()

    with caplog.at_level("DEBUG"):
        response = client.post("/chat", json={"message": "وش أفضل مطعم في الرياض؟"})

    assert response.status_code == 200
    assert "وش أفضل مطعم في الرياض؟" not in caplog.text
    assert "مطعم" not in caplog.text
