import json

from langchain_core.messages import ToolMessage

from app.verify import (
    extract_numbers,
    grounded_numbers,
    remove_figures,
    ungrounded_figures,
)

QUESTION = "How did Pepsi do in September 2026?"


def test_extract_numbers_handles_commas_decimals_and_percent():
    assert extract_numbers("fell 1,500 units (-18.8%), now 6,500.") == [1500, 18.8, 6500]


def test_grounded_numbers_reads_only_successful_rows():
    ok = ToolMessage(json.dumps({"rows": [{"units": 6500, "pct": "-18.75"}]}), tool_call_id="1")
    failed = ToolMessage(json.dumps({"error": "Query failed: 9999"}), tool_call_id="2")
    assert grounded_numbers([ok, failed]) == [6500, 18.75]


def test_figures_from_queries_pass():
    answer = "Pepsi sold 6,500 units, down 18.8% from 8,000."
    assert ungrounded_figures(answer, QUESTION, [6500, 18.75, 8000]) == []


def test_computed_figure_is_flagged():
    answer = "Pepsi fell from 8,000 to 6,500, a drop of 1,500 units."
    assert ungrounded_figures(answer, QUESTION, [8000, 6500]) == ["1,500"]


def test_percent_rounding_is_allowed():
    assert ungrounded_figures("Attainment was 130%.", QUESTION, [130.23]) == []
    assert ungrounded_figures("Attainment was 130.2%.", QUESTION, [130.23]) == []


def test_years_months_and_question_numbers_are_ignored():
    answer = "In Q3 2026 (2026-09-01), the 3 months showed 12 weeks of Sep 2025 data."
    assert ungrounded_figures(answer, QUESTION, []) == []


def test_remove_figures_replaces_only_unverified_ones():
    answer = "Sales fell from 8,000 to 6,500 (-1,500, -18.8%)."
    cleaned = remove_figures(answer, QUESTION, [8000, 6500])
    assert cleaned == "Sales fell from 8,000 to 6,500 (-[unverified], -[unverified])."
