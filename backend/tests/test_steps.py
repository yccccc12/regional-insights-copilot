import json
import logging
import time

from app import agent as agent_module
from app.agent import OUT_OF_TIME, chart_step, run_sql_step
from app.charts import ChartBook, ChartInput

ROWS = [{"month": "2026-08-01", "units": 12000}, {"month": "2026-09-01", "units": 14000}]


def fake_run_sql(result):
    calls = []

    def run(args, *, region_id):
        calls.append((args.query, region_id))
        return result

    return run, calls


def test_successful_query_gets_an_id_and_is_logged(monkeypatch, caplog):
    run, calls = fake_run_sql({"rows": ROWS, "row_count": 2})
    monkeypatch.setattr(agent_module, "run_sql", run)
    book = ChartBook()

    with caplog.at_level(logging.INFO, logger="app.agent"):
        output = json.loads(
            run_sql_step("SELECT 1", "Sprite trend", region_id=1, book=book, deadline=time.monotonic() + 60)
        )

    assert output["query_id"] == "q1"
    assert book.results["q1"] == ROWS
    assert calls == [("SELECT 1", 1)]
    assert "Sprite trend" in caplog.text
    assert "rows=2" in caplog.text


def test_failed_query_is_returned_without_an_id(monkeypatch):
    run, _ = fake_run_sql({"error": "Query rejected: nope"})
    monkeypatch.setattr(agent_module, "run_sql", run)
    book = ChartBook()

    output = json.loads(
        run_sql_step("DELETE", "x", region_id=1, book=book, deadline=time.monotonic() + 60)
    )

    assert output == {"error": "Query rejected: nope"}
    assert book.results == {}


def test_query_after_the_deadline_is_not_run(monkeypatch):
    run, calls = fake_run_sql({"rows": ROWS, "row_count": 2})
    monkeypatch.setattr(agent_module, "run_sql", run)

    output = json.loads(
        run_sql_step("SELECT 1", "late", region_id=1, book=ChartBook(), deadline=time.monotonic() - 1)
    )

    assert output == OUT_OF_TIME
    assert calls == []


def test_chart_step_reports_success_and_errors():
    book = ChartBook()
    book.remember(ROWS)
    good = ChartInput(query_id="q1", chart_type="line", x="month", y="units", title="Units")
    bad = ChartInput(query_id="q9", chart_type="line", x="month", y="units", title="Units")

    assert json.loads(chart_step(good, book=book)) == {"status": "chart created"}
    assert "Unknown query_id" in json.loads(chart_step(bad, book=book))["error"]
