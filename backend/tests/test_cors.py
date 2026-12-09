from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def preflight(origin: str):
    return client.options(
        "/chat",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def test_the_frontend_origin_may_call_the_api():
    response = preflight("http://127.0.0.1:3000")

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:3000"


def test_other_origins_are_not_allowed():
    response = preflight("http://evil.example")

    assert "access-control-allow-origin" not in response.headers


def test_cookies_are_not_allowed_across_origins():
    response = preflight("http://127.0.0.1:3000")

    assert "access-control-allow-credentials" not in response.headers
