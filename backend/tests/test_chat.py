from fastapi.testclient import TestClient

from app.agent import AgentResult, Source
from app.main import app

client = TestClient(app)


def fake_ask(question, *, region_id):
    return AgentResult(
        answer=f"region {region_id}: {question}",
        sources=[Source(purpose="check", sql="SELECT 1")],
    )


def test_chat_returns_answer_and_sources(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)

    response = client.post("/chat", json={"question": "hi"})

    assert response.status_code == 200
    assert response.json() == {
        "answer": "region 1: hi",
        "sources": [{"purpose": "check", "sql": "SELECT 1"}],
        "charts": [],
        "figures_removed": 0,
    }


def test_chat_rejects_empty_question():
    assert client.post("/chat", json={"question": ""}).status_code == 422


def test_chat_ignores_region_in_body(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)

    response = client.post("/chat", json={"question": "hi", "region_id": 3})

    assert response.json()["answer"] == "region 1: hi"
