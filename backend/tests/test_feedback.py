import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth import CurrentUser, get_current_user
from app.main import app
from app.ratelimit import RateLimiter

client = TestClient(app)
MANAGER = CurrentUser("u1", "regional_manager", 1)
TRACE_ID = "0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def clean_overrides(monkeypatch):
    monkeypatch.setattr(main, "feedback_limiter", RateLimiter(max_calls=30, window_seconds=60))
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def recorded(monkeypatch) -> list[dict]:
    calls: list[dict] = []
    monkeypatch.setattr(
        "app.main.tracing.record_feedback",
        lambda trace_id, *, positive, comment: calls.append(
            {"trace_id": trace_id, "positive": positive, "comment": comment}
        ),
    )
    return calls


def login_as(user: CurrentUser) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


def test_a_thumbs_up_is_recorded_on_the_trace(recorded):
    login_as(MANAGER)

    response = client.post("/feedback", json={"trace_id": TRACE_ID, "rating": "up"})

    assert response.status_code == 204
    assert recorded == [{"trace_id": TRACE_ID, "positive": True, "comment": ""}]


def test_a_thumbs_down_keeps_the_trimmed_comment(recorded):
    login_as(MANAGER)

    response = client.post("/feedback", json={"trace_id": TRACE_ID, "rating": "down", "comment": "  Wrong region  "})

    assert response.status_code == 204
    assert recorded == [{"trace_id": TRACE_ID, "positive": False, "comment": "Wrong region"}]


@pytest.mark.parametrize(
    "body",
    [
        {"trace_id": "not-a-trace-id", "rating": "up"},
        {"trace_id": TRACE_ID.upper(), "rating": "up"},
        {"trace_id": TRACE_ID, "rating": "sideways"},
        {"trace_id": TRACE_ID, "rating": "down", "comment": "x" * 501},
        {"rating": "up"},
    ],
)
def test_invalid_feedback_is_rejected(recorded, body):
    login_as(MANAGER)

    assert client.post("/feedback", json=body).status_code == 422
    assert recorded == []


def test_feedback_needs_a_login(recorded):
    assert client.post("/feedback", json={"trace_id": TRACE_ID, "rating": "up"}).status_code == 401
    assert recorded == []


def test_only_regional_managers_can_send_feedback(recorded):
    login_as(CurrentUser("u2", "admin", None))

    assert client.post("/feedback", json={"trace_id": TRACE_ID, "rating": "up"}).status_code == 403
    assert recorded == []


def test_feedback_is_rate_limited(monkeypatch, recorded):
    monkeypatch.setattr(main, "feedback_limiter", RateLimiter(max_calls=1, window_seconds=60))
    login_as(MANAGER)
    body = {"trace_id": TRACE_ID, "rating": "up"}

    assert client.post("/feedback", json=body).status_code == 204
    second = client.post("/feedback", json=body)

    assert second.status_code == 429
    assert len(recorded) == 1
