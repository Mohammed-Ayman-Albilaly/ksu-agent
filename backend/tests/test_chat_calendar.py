"""POST /chat on a calendar question: answered from the calendar table, no model call.

The endpoint asks the calendar route after the plan route and before the classifier, so a
question about a date never reaches retrieval and never reaches a model. The fakes here record
every call, which is how "no model call" is checked, and today is pinned so the days count is
the same on every run.
"""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import answer
from app import main
from app.auth.routes import require_user
from app.auth.store import User

from test_answer import FakeChatClient, FakeRetriever, make_result, reply, write_config
from test_calendar import SOURCE_URL, write_calendar
from test_plans_answer import write_incoming

QUESTION = "متى أقرب إجازة؟"
ADD_DROP_QUESTION = "متى آخر موعد للحذف والإضافة؟"
TODAY = date(2026, 11, 30)

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


def api_for(table_path: Path, tmp_path: Path, monkeypatch):
    """A TestClient whose calendar table, retriever and chat client are local fakes."""
    chat_client = FakeChatClient(reply(True, "الحد الأدنى 2,75 (المادة 62)."))
    retriever = FakeRetriever([make_result(62, "نص المادة")])
    config = answer.load_config(write_config(tmp_path / "chat.toml"))

    monkeypatch.setattr(main, "get_retriever", lambda: retriever)
    monkeypatch.setattr(main, "get_client", lambda: chat_client)
    monkeypatch.setattr(main, "get_config", lambda: config)
    monkeypatch.setattr(main, "get_calendar_source", lambda: Path(table_path))
    # Today is pinned, so the days count does not depend on the day the tests run.
    monkeypatch.setattr(
        main.calendar_answers, "today_in_riyadh", lambda: TODAY
    )
    monkeypatch.setitem(main.app.dependency_overrides, require_user, lambda: SIGNED_IN)

    return TestClient(main.app), chat_client


@pytest.fixture
def api(tmp_path, monkeypatch):
    return api_for(write_calendar(tmp_path), tmp_path, monkeypatch)


def test_a_date_question_is_answered_from_the_table_with_no_model_call(api):
    client, fake = api

    response = client.post("/chat", json={"message": QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["basis"] == "calendar"
    assert "بداية إجازة منتصف العام الدراسي" in body["answer"]
    # No classifier call and no answer call: the table holds every date.
    assert fake.calls == []


def test_a_calendar_answer_cites_the_page_it_came_from(api):
    client, _fake = api

    body = client.post("/chat", json={"message": QUESTION}).json()

    assert len(body["citations"]) == 1
    citation = body["citations"][0]
    assert citation["title"] == "التقويم الجامعي 2026-2027م"
    assert citation["article"] is None
    assert citation["url"] == SOURCE_URL


def test_a_date_the_table_does_not_carry_answers_the_fallback_with_no_model_call(api):
    client, fake = api

    response = client.post("/chat", json={"message": ADD_DROP_QUESTION})

    assert response.status_code == 200
    body = response.json()
    assert body["basis"] == "calendar"
    assert "عمادة القبول والتسجيل" in body["answer"]
    assert body["citations"][0]["url"] == SOURCE_URL
    assert fake.calls == []


def test_a_calendar_answer_builds_neither_the_retriever_nor_the_model(api, monkeypatch):
    client, _fake = api

    def refuse(*_args, **_kwargs):
        raise AssertionError("a calendar answer must not reach retrieval or the model")

    monkeypatch.setattr(main, "get_retriever", refuse)
    monkeypatch.setattr(main, "get_client", refuse)

    response = client.post("/chat", json={"message": QUESTION})

    assert response.status_code == 200
    assert response.json()["basis"] == "calendar"


def test_a_calendar_question_logs_the_route_and_the_length_never_the_text(
    api, caplog
):
    client, _fake = api

    with caplog.at_level("INFO", logger="app.main"):
        client.post("/chat", json={"message": QUESTION})

    assert "calendar" in caplog.text
    assert str(len(QUESTION)) in caplog.text
    assert QUESTION not in caplog.text
    assert "إجازة" not in caplog.text


def test_a_calendar_table_that_is_absent_keeps_the_regulation_answer(
    tmp_path, monkeypatch
):
    """No table parsed yet is no calendar answer: the question keeps the behaviour it had."""
    client, fake = api_for(tmp_path / "calendar.json", tmp_path, monkeypatch)

    response = client.post("/chat", json={"message": QUESTION})

    assert response.status_code == 200
    assert response.json()["basis"] == "regulation"
    assert len(fake.calls) == 2


def test_a_plan_question_still_wins_over_the_calendar(tmp_path, monkeypatch):
    """The plan route is asked first, so a plan question is never read as a date one."""
    client, fake = api_for(write_calendar(tmp_path), tmp_path, monkeypatch)
    monkeypatch.setattr(
        main, "get_plan_source", lambda: write_incoming(tmp_path / "incoming")
    )

    response = client.post(
        "/chat", json={"message": "متى اقدر اسجل التدريب الميداني في هندسة البرمجيات"}
    )

    assert response.status_code == 200
    assert response.json()["basis"] == "plan"
    assert fake.calls == []
