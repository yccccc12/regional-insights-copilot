import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import AgentResult, Source
from app.auth import CurrentUser, get_current_user
from app.main import app
from app.ratelimit import RateLimiter, RunLimiter

client = TestClient(app)
MANAGER = CurrentUser("u1", "regional_manager", 1)


def fake_ask(question, *, region_id, history=(), on_step=None, user_id=None):
    return AgentResult(
        answer=f"region {region_id}: {question}",
        sources=[Source(purpose="check", sql="SELECT 1")],
    )


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    app.dependency_overrides.clear()


def login_as(user: CurrentUser) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


def test_chat_returns_answer_and_sources(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    login_as(MANAGER)

    response = client.post("/chat", json={"question": "hi"})

    assert response.status_code == 200
    assert response.json() == {
        "answer": "region 1: hi",
        "sources": [{"purpose": "check", "sql": "SELECT 1"}],
        "charts": [],
        "figures_removed": 0,
        "trace_id": None,
    }


def test_chat_uses_the_region_of_the_logged_in_user(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    login_as(CurrentUser("u2", "regional_manager", 3))

    assert client.post("/chat", json={"question": "hi"}).json()["answer"] == "region 3: hi"


def test_chat_ignores_region_in_body(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    login_as(MANAGER)

    response = client.post("/chat", json={"question": "hi", "region_id": 3})

    assert response.json()["answer"] == "region 1: hi"


def test_chat_requires_login():
    assert client.post("/chat", json={"question": "hi"}).status_code == 401


def test_chat_rejects_empty_question():
    login_as(MANAGER)
    assert client.post("/chat", json={"question": ""}).status_code == 422


@pytest.mark.parametrize(
    "user",
    [CurrentUser("a", "admin", None), CurrentUser("m", "regional_manager", None)],
    ids=["admin", "manager-without-region"],
)
def test_only_regional_managers_with_a_region_can_chat(user):
    login_as(user)
    assert client.post("/chat", json={"question": "hi"}).status_code == 403


def test_too_many_questions_get_429(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    monkeypatch.setattr(main, "chat_limiter", RateLimiter(max_calls=1, window_seconds=60))
    login_as(MANAGER)

    assert client.post("/chat", json={"question": "one"}).status_code == 200
    second = client.post("/chat", json={"question": "two"})

    assert second.status_code == 429
    assert second.headers["Retry-After"] == "60"


def failing_ask(question, *, region_id, history=(), on_step=None, user_id=None):
    raise RuntimeError("model exploded")


def test_chat_is_refused_at_once_when_every_run_slot_is_busy(monkeypatch):
    calls = []
    monkeypatch.setattr("app.main.ask", lambda *args, **kwargs: calls.append(1))
    busy = RunLimiter(1)
    assert busy.try_acquire()
    monkeypatch.setattr(main, "run_limiter", busy)
    login_as(MANAGER)

    response = client.post("/chat", json={"question": "hi"})

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "10"
    assert "busy" in response.json()["detail"]
    assert calls == []


def test_the_run_slot_is_free_again_after_an_answer(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    monkeypatch.setattr(main, "run_limiter", RunLimiter(1))
    login_as(MANAGER)

    assert client.post("/chat", json={"question": "one"}).status_code == 200
    assert client.post("/chat", json={"question": "two"}).status_code == 200


def test_the_run_slot_is_free_again_after_a_failure(monkeypatch):
    limiter = RunLimiter(1)
    monkeypatch.setattr(main, "run_limiter", limiter)
    login_as(MANAGER)

    monkeypatch.setattr("app.main.ask", failing_ask)
    with pytest.raises(RuntimeError):
        client.post("/chat", json={"question": "one"})

    assert limiter.try_acquire()
