from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_chat_returns_answer(monkeypatch):
    monkeypatch.setattr("app.main.ask", lambda question, *, region_id: f"region {region_id}: {question}")

    response = client.post("/chat", json={"question": "hi"})

    assert response.status_code == 200
    assert response.json() == {"answer": "region 1: hi"}


def test_chat_rejects_empty_question():
    assert client.post("/chat", json={"question": ""}).status_code == 422


def test_chat_ignores_region_in_body(monkeypatch):
    monkeypatch.setattr("app.main.ask", lambda question, *, region_id: str(region_id))

    response = client.post("/chat", json={"question": "hi", "region_id": 3})

    assert response.json() == {"answer": "1"}
