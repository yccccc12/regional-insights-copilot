import pytest


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch):
    """Tests never send traces to Langfuse, even when the local .env has its keys."""
    monkeypatch.setattr("app.tracing._client", lambda: None)
