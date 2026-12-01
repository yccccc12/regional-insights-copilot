import pytest

from app import db


def test_connection_has_a_connect_timeout(monkeypatch):
    seen = {}

    def fake_connect(url, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop here")

    monkeypatch.setattr(db.psycopg, "connect", fake_connect)

    with pytest.raises(RuntimeError):
        db.run_query("SELECT 1", region_id=1)

    assert seen["connect_timeout"] == db.CONNECT_TIMEOUT_SECONDS == 5
