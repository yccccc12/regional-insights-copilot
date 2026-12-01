import pytest

from app.db import run_query
from app.guardrail import GuardrailError


def test_returns_only_own_region():
    rows = run_query("SELECT DISTINCT region_id FROM sales_monthly", region_id=1)
    assert rows == [{"region_id": 1}]

def test_unknown_region_returns_nothing():
    rows = run_query("SELECT * FROM sales_monthly", region_id=99)
    assert rows == []

def test_set_config_is_blocked():
    with pytest.raises(GuardrailError):
        run_query("SELECT set_config('app.region_id', '2', true)", region_id=1)

def test_known_anchor_value():
    rows = run_query(
        "SELECT SUM(units) AS units FROM sales_monthly "
        "WHERE product_id = 2 AND month = '2026-09-01'",
        region_id=1
    )
    assert rows[0]["units"] == 6500

