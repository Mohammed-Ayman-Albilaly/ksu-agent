"""POST /chat on a plan question: answered from the plan table, with no model call.

The endpoint asks the plan route after the personal fast path and before the classifier, so a
question that names a programme never reaches retrieval and never reaches a model. The fakes
here record every call, which is how "no model call" is checked.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import answer
from app import main
from app.auth.routes import require_user
from app.auth.store import User

from test_answer import FakeChatClient, FakeRetriever, make_result, reply, write_config
from test_plans_answer import write_incoming

QUESTION = "وش مستوى ٤ في هندسة البرمجيات"

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


@pytest.fixture
def api(tmp_path, monkeypatch):
    """A TestClient whose plan table, retriever and chat client are local fakes."""
    incoming = write_incoming(tmp_path / "incoming")
    chat_client = FakeChatClient(reply(True, "الحد الأدنى 2,75 (المادة 62)."))
    retriever = FakeRetriever([make_result(62, "نص المادة")])
    config = answer.load_config(write_config(tmp_path / "chat.toml"))

    monkeypatch.setattr(main, "get_retriever", lambda: retriever)
    monkeypatch.setattr(main, "get_client", lambda: chat_client)
    monkeypatch.setattr(main, "get_config", lambda: config)
    monkeypatch.setattr(main, "get_plan_source", lambda: Path(incoming))
    monkeypatch.setitem(main.app.dependency_overrides, require_user, lambda: SIGNED_IN)

    return TestClient(main.app), chat_client


def test_a_plan_question_is_answered_from_the_table_with_no_model_call(api):
    client, fake = api

    response = client.post("/chat", json={"message": QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["basis"] == "plan"
    assert "عال 113" in body["answer"]
    assert "هاب 380" in body["answer"]
    # No classifier call and no answer call: the table holds every number.
    assert fake.calls == []


def test_a_plan_answer_cites_the_plan_and_no_page(api):
    client, _fake = api

    body = client.post("/chat", json={"message": QUESTION}).json()

    assert len(body["citations"]) == 1
    citation = body["citations"][0]
    assert citation["title"].startswith("مبادرة صاد — الخطة الشاملة 1445هـ")
    assert citation["article"] is None
    assert citation["url"] == ""


def test_a_plan_answer_builds_neither_the_retriever_nor_the_model(api, monkeypatch):
    client, _fake = api

    def refuse(*_args, **_kwargs):
        raise AssertionError("a plan answer must not reach retrieval or the model")

    monkeypatch.setattr(main, "get_retriever", refuse)
    monkeypatch.setattr(main, "get_client", refuse)

    response = client.post("/chat", json={"message": QUESTION})

    assert response.status_code == 200
    assert response.json()["basis"] == "plan"


def test_a_plan_question_logs_the_programme_and_the_length_never_the_text(
    api, caplog
):
    client, _fake = api

    with caplog.at_level("INFO", logger="app.main"):
        client.post("/chat", json={"message": QUESTION})

    assert "plan:swe" in caplog.text
    assert str(len(QUESTION)) in caplog.text
    assert QUESTION not in caplog.text
    assert "هندسة" not in caplog.text


def test_a_question_naming_no_programme_still_gets_a_regulation_answer(api):
    """No programme named is no plan route: the question keeps the behaviour it had."""
    client, fake = api

    response = client.post("/chat", json={"message": "كم ساعة يحتاج التخرج؟"})

    assert response.status_code == 200
    assert response.json()["type"] == "answer"
    assert len(fake.calls) == 2
