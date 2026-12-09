import threading
import time
from datetime import date

import psycopg
import pytest

from app import schema_prompt
from app.guardrail import GuardrailError
from app.schema_prompt import UNKNOWN_PRODUCTS, UNKNOWN_RANGE, schema_brief

RANGE_ROW = {"first_month": date(2023, 10, 1), "last_month": date(2026, 9, 1), "last_promotion": date(2026, 9, 30)}
PRODUCT_ROWS = [{"product_id": 1, "name": "Sprite"}, {"product_id": 2, "name": "Pepsi"}]
REGION_ROWS = [{"name": "North"}]


def rows_for(sql: str) -> list[dict]:
    return {
        schema_prompt.RANGE_QUERY: [RANGE_ROW],
        schema_prompt.PRODUCTS_QUERY: PRODUCT_ROWS,
        schema_prompt.REGION_QUERY: REGION_ROWS,
    }[sql]


@pytest.fixture(autouse=True)
def empty_cache():
    schema_prompt._cache.clear()
    yield
    schema_prompt._cache.clear()


def fake_database(monkeypatch, calls: list[int] | None = None):
    def run_query(sql, *, region_id):
        if calls is not None:
            calls.append(region_id)
        return rows_for(sql)

    monkeypatch.setattr(schema_prompt, "run_query", run_query)


def test_brief_lists_the_products_and_data_range_from_the_database(monkeypatch):
    fake_database(monkeypatch)

    brief = schema_brief(1)

    assert "Data runs from 2023-10 to 2026-09 (promotions to 2026-09-30)." in brief
    assert "The latest month is 2026-09" in brief
    assert "without querying MAX(month)" in brief
    assert "Products (product_id, name): 1 Sprite, 2 Pepsi." in brief


def test_brief_is_cached_until_it_expires(monkeypatch):
    calls: list[int] = []
    fake_database(monkeypatch, calls)
    now = [1000.0]
    monkeypatch.setattr(schema_prompt.time, "monotonic", lambda: now[0])

    schema_brief(1)
    schema_brief(1)
    assert len(calls) == 3  # range, products and region, each only once

    now[0] += schema_prompt.CACHE_SECONDS + 1
    schema_brief(1)
    assert len(calls) == 6


def test_each_region_gets_its_own_brief(monkeypatch):
    calls: list[int] = []
    fake_database(monkeypatch, calls)

    schema_brief(1)
    schema_brief(2)

    assert set(calls) == {1, 2}


def failing_database(monkeypatch, error: Exception, calls: list[int] | None = None):
    def run_query(sql, *, region_id):
        if calls is not None:
            calls.append(region_id)
        raise error

    monkeypatch.setattr(schema_prompt, "run_query", run_query)


@pytest.mark.parametrize(
    "error",
    [psycopg.OperationalError("down"), GuardrailError("Function not allowed"), KeyError("database_url")],
    ids=["database", "guardrail", "settings"],
)
def test_any_lookup_failure_falls_back_to_generic_wording(monkeypatch, error):
    failing_database(monkeypatch, error)

    brief = schema_brief(1)

    assert UNKNOWN_RANGE in brief
    assert 'Use MAX(month) as "latest month"' in brief  # without the range, it must look it up
    assert UNKNOWN_PRODUCTS in brief


def test_fallback_text_reads_cleanly(monkeypatch):
    failing_database(monkeypatch, psycopg.OperationalError("down"))

    brief = schema_brief(1)

    assert "products table.." not in brief
    assert "{" not in brief
    assert "Products (product_id, name): not available here, so look names up in the products table." in brief


def test_fallback_is_reused_briefly_then_retried(monkeypatch):
    calls: list[int] = []
    failing_database(monkeypatch, psycopg.OperationalError("down"), calls)
    now = [1000.0]
    monkeypatch.setattr(schema_prompt.time, "monotonic", lambda: now[0])

    schema_brief(1)
    schema_brief(1)
    assert len(calls) == 1  # the second request did not touch the database

    now[0] += schema_prompt.FALLBACK_CACHE_SECONDS + 1
    fake_database(monkeypatch)
    assert "Data runs from 2023-10" in schema_brief(1)  # recovered as soon as the database is back


def test_braces_in_the_template_are_left_alone(monkeypatch):
    fake_database(monkeypatch)
    template = "Range: {data_range} Products: {products} Example: {\"a\": 1}"
    monkeypatch.setattr(schema_prompt, "SCHEMA_TEMPLATE", template)

    brief = schema_brief(1)

    assert brief.endswith("Products: 1 Sprite, 2 Pepsi Example: {\"a\": 1}")
    assert "{data_range}" not in brief


def test_simultaneous_requests_share_one_lookup(monkeypatch):
    calls: list[int] = []

    def slow_run_query(sql, *, region_id):
        calls.append(region_id)
        time.sleep(0.05)
        return rows_for(sql)

    monkeypatch.setattr(schema_prompt, "run_query", slow_run_query)
    start = threading.Barrier(8)
    briefs: list[str] = []

    def ask_for_brief():
        start.wait()
        briefs.append(schema_brief(1))

    threads = [threading.Thread(target=ask_for_brief) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(calls) == 3  # range, products and region, once in total
    assert len(set(briefs)) == 1


def test_brief_matches_the_real_database():
    brief = schema_brief(1)

    assert "Data runs from 2023-10 to 2026-09" in brief
    assert "Sprite" in brief
    assert "{" not in brief


def test_brief_names_only_the_managers_own_region(monkeypatch):
    fake_database(monkeypatch)

    brief = schema_brief(1)

    assert "Region: North (the only region you can see)." in brief
    assert "South" not in brief
    assert "East" not in brief
    assert "West" not in brief


def test_brief_still_works_when_the_region_cannot_be_found(monkeypatch):
    def run_query(sql, *, region_id):
        return [] if sql == schema_prompt.REGION_QUERY else rows_for(sql)

    monkeypatch.setattr(schema_prompt, "run_query", run_query)

    assert f"Region: {schema_prompt.UNKNOWN_REGION} (the only region you can see)." in schema_brief(1)
