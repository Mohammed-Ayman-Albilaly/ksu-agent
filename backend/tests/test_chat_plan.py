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
from test_plans_answer_questions import write_plans

QUESTION = "وش مستوى ٤ في هندسة البرمجيات"

SIGNED_IN = User(
    id="u-1",
    full_name="Test Student",
    email="444100001@student.ksu.edu.sa",
    password_hash="scrypt$unused",
    lang="ar",
    email_verified=True,
)


def api_for(incoming, tmp_path, monkeypatch):
    """A TestClient whose plan table, retriever and chat client are local fakes."""
    chat_client = FakeChatClient(reply(True, "الحد الأدنى 2,75 (المادة 62)."))
    retriever = FakeRetriever([make_result(62, "نص المادة")])
    config = answer.load_config(write_config(tmp_path / "chat.toml"))

    monkeypatch.setattr(main, "get_retriever", lambda: retriever)
    monkeypatch.setattr(main, "get_client", lambda: chat_client)
    monkeypatch.setattr(main, "get_config", lambda: config)
    monkeypatch.setattr(main, "get_plan_source", lambda: Path(incoming))
    monkeypatch.setitem(main.app.dependency_overrides, require_user, lambda: SIGNED_IN)

    return TestClient(main.app), chat_client


@pytest.fixture
def api(tmp_path, monkeypatch):
    return api_for(write_incoming(tmp_path / "incoming"), tmp_path, monkeypatch)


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


def test_a_course_code_with_no_programme_is_answered_from_the_plan_that_holds_it(api):
    """«هاب 380» is in one plan, so that plan answers it — no model, no fallback."""
    client, fake = api

    response = client.post("/chat", json={"message": "وش متطلب هاب 380"})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "answer"
    assert body["basis"] == "plan"
    assert "هاب 380" in body["answer"]
    assert body["citations"][0]["article"] is None
    assert fake.calls == []


def test_a_course_code_several_plans_hold_asks_which_programme(tmp_path, monkeypatch):
    """The answer asks which programme and cites none, because no single plan holds it."""
    incoming = write_plans(
        tmp_path / "incoming",
        meta=[
            "swe,هندسة البرمجيات,sad,مبادرة صاد,1445,40,",
            "is,نظم المعلومات,sad,مبادرة صاد,1445,40,",
        ],
        plans_rows={
            "swe": ["3,عال 111,برمجة حاسبات (1),4,,required"],
            "is": ["3,عال 111,برمجة حاسبات (1),4,,required"],
        },
    )
    client, fake = api_for(incoming, tmp_path, monkeypatch)

    response = client.post("/chat", json={"message": "وش متطلب عال 111"})

    assert response.status_code == 200
    body = response.json()
    assert body["basis"] == "plan"
    assert "أي تخصص" in body["answer"]
    assert body["citations"] == []
    assert fake.calls == []


def test_the_it_programme_with_no_track_answers_with_its_tracks(tmp_path, monkeypatch):
    """The plans exist; the student only left out which track, so the answer asks."""
    incoming = write_plans(
        tmp_path / "incoming",
        meta=[
            "it-cyber,تقنية المعلومات - مسار الأمن السيبراني,sad,مبادرة صاد,1445,127,cyber",
            "it-network-iot,تقنية المعلومات - مسار الشبكات وهندسة إنترنت الأشياء,sad,مبادرة صاد,1445,127,network-iot",
            "it-dsai,تقنية المعلومات - مسار علم البيانات والذكاء الاصطناعي,sad,مبادرة صاد,1445,127,dsai",
        ],
        plans_rows={
            "it-cyber": ["3,تم 210,المبادئ الأساسية لتقنية المعلومات,3,,required"],
            "it-network-iot": ["3,تم 210,المبادئ الأساسية لتقنية المعلومات,3,,required"],
            "it-dsai": ["3,تم 210,المبادئ الأساسية لتقنية المعلومات,3,,required"],
        },
    )
    client, fake = api_for(incoming, tmp_path, monkeypatch)

    response = client.post("/chat", json={"message": "وش خطة تقنية المعلومات"})

    assert response.status_code == 200
    body = response.json()
    assert body["basis"] == "plan"
    assert "أي مسار" in body["answer"]
    assert "الأمن السيبراني" in body["answer"]
    # No track is chosen, so no single plan is cited and no model is called.
    assert body["citations"] == []
    assert fake.calls == []


def test_a_question_naming_no_programme_still_gets_a_regulation_answer(api):
    """No programme named is no plan route: the question keeps the behaviour it had."""
    client, fake = api

    response = client.post("/chat", json={"message": "كم ساعة يحتاج التخرج؟"})

    assert response.status_code == 200
    assert response.json()["type"] == "answer"
    assert len(fake.calls) == 2
