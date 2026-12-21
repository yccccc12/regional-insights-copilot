import json

import pytest
from langchain_core.messages import ToolMessage

from app.verify import (
    collect_evidence,
    evidence_from_rows,
    extract_numbers,
    remove_figures,
    ungrounded_figures,
)

QUESTION = "How did Pepsi do in September 2026?"
PEPSI = {"product": "Pepsi", "month": "2026-09-01", "units": 6500, "prior": 8000, "pct_change": "-18.75"}
SPRITE = {"product": "Sprite", "month": "2026-09-01", "units": 14000, "prior": 12000, "pct_change": "16.67"}


def flagged(answer: str, *rows: dict, question: str = QUESTION) -> list[str]:
    return ungrounded_figures(answer, question, evidence_from_rows(list(rows)))


def test_extract_numbers_handles_commas_decimals_and_percent():
    assert extract_numbers("fell 1,500 units (-18.8%), now 6,500.") == [1500, 18.8, 6500]


def test_extract_numbers_scales_abbreviations():
    assert extract_numbers("9k, 1.2M, 3 thousand and 2 million") == [9000, 1_200_000, 3000, 2_000_000]


def test_evidence_reads_only_successful_rows_and_keeps_the_sign():
    ok = ToolMessage(json.dumps({"rows": [{"units": 6500, "pct": "-18.75"}]}), tool_call_id="1")
    failed = ToolMessage(json.dumps({"error": "Query failed: 9999"}), tool_call_id="2")

    assert collect_evidence([ok, failed]).numbers == [6500, -18.75]


def test_dates_are_not_evidence():
    evidence = evidence_from_rows([PEPSI])

    assert 9 not in evidence.numbers


def test_day_inside_an_iso_date_is_not_a_figure():
    promotion = {"name": "Back-to-School Bundle", "end_date": "2026-09-30", "discount_pct": 15.0}

    assert flagged("The Back-to-School Bundle ran 2026-09-01 to 2026-09-30 at 15% off.", promotion) == []


@pytest.mark.parametrize(
    "answer",
    [
        "It ran 1-30 September.",
        "It ran 1\u201330 Sep at 15% off.",
        "It ended on 30th September.",
        "It ran from 2026-09-01 to 2026-09-30.",
        "It ended on Sep 30, 2026.",
    ],
)
def test_dates_are_never_checked(answer):
    assert flagged(answer, {"name": "Bundle", "discount_pct": 15.0}) == []


def test_a_number_after_a_month_name_is_still_checked_when_it_is_not_a_date():
    assert flagged("In September 6,500 units were sold.", {"units": 7000}) == ["6,500"]


def test_figures_from_queries_pass():
    assert flagged("Pepsi sold 6,500 units, down 18.8% from 8,000.", PEPSI) == []


def test_computed_figure_is_flagged():
    assert flagged("Pepsi fell from 8,000 to 6,500, a drop of 1,500 units.", PEPSI) == ["1,500"]


def test_percent_rounding_is_allowed():
    assert flagged("Attainment was 130%.", {"attainment": 130.23}) == []
    assert flagged("Attainment was 130.2%.", {"attainment": 130.23}) == []


def test_years_months_and_question_numbers_are_ignored():
    answer = "In Q3 2026 (2026-09-01), the 3 months showed 12 weeks of Sep 2025 data."
    assert flagged(answer) == []


def test_a_year_on_its_own_is_not_a_figure():
    channels = {"channel": "supermarket", "units_2026": 196926, "share_pct": "41.1"}
    answer = "Supermarket is the biggest channel, at 41.1% of 2026 volume (196,926 units)."
    assert flagged(answer, channels) == []
    assert flagged("In 2026, supermarket led; 2025 was similar.", channels) == []


@pytest.mark.parametrize("answer", ["Pepsi sold 2,026 units.", "Pepsi sold 2050 units.", "Share was 2026%."])
def test_numbers_that_only_look_like_years_are_still_checked(answer):
    assert flagged(answer, PEPSI, question="How did Pepsi do?") != []


def test_remove_figures_replaces_only_unverified_ones():
    answer = "Sales fell from 8,000 to 6,500 (-1,500, -18.8%)."
    cleaned = remove_figures(answer, QUESTION, evidence_from_rows([{"a": 8000, "b": 6500}]))
    assert cleaned == "Sales fell from 8,000 to 6,500 (-[unverified], -[unverified])."


# ---- the check is only "did a query return this figure" ----


def test_a_figure_is_accepted_whichever_product_it_is_attributed_to():
    assert flagged("Pepsi sold 14,000 units in September.", PEPSI, SPRITE) == []


def test_a_total_is_accepted_next_to_a_named_product():
    assert flagged("Pepsi sold 6,500 of the 20,500 units.", PEPSI, SPRITE, {"total": 20500}) == []


@pytest.mark.parametrize(
    "answer",
    [
        "Pepsi coverage fell from 65.3% to 62.0%.",
        "Pepsi grew 18.75% to 6,500 units.",
        "Sprite fell 16.67%.",
        "Pepsi fell by 1,500 units.",
    ],
)
def test_direction_words_are_not_checked(answer):
    rows = [{"product": "Pepsi", "units": 6500, "pct_change": -18.75, "drop": 1500, "coverage": 65.3, "later": 62.0}, SPRITE]
    assert flagged(answer, *rows) == []


# ---- small counts ----


@pytest.mark.parametrize("answer", ["Pepsi lost 9 units.", "Stock was out in 7 outlets.", "Cover is 4 days."])
def test_small_counts_of_what_the_data_records_must_come_from_a_query(answer):
    assert len(flagged(answer, PEPSI)) == 1


def test_a_small_count_that_a_query_returned_is_accepted():
    assert flagged("Stock was out in 7 outlets.", {"product": "Pepsi", "out_of_stock_outlets": 7}) == []


def test_digits_of_a_date_do_not_support_a_small_count():
    assert flagged("Pepsi sold 9 units.", PEPSI) == ["9"]


@pytest.mark.parametrize("answer", ["Q3 had 3 months.", "The top 5 products fell.", "Reviewed 4 campaigns."])
def test_other_small_numbers_are_still_ignored(answer):
    assert flagged(answer, PEPSI) == []


def test_suggestions_may_use_round_numbers_but_figures_there_are_still_checked():
    answer = "**Next steps to investigate**\n- Check stock in 7 outlets.\n- Review the 9,999 unit gap."
    assert flagged(answer, PEPSI) == ["9,999"]


def test_small_counts_in_explanations_are_checked():
    answer = "**Possible explanations**\n- Stock-outs in 7 outlets may have cut sales."
    assert flagged(answer, PEPSI) == ["7"]


# ---- abbreviations ----


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("Pepsi sold about 9k units.", ["9k"]),
        ("Pepsi sold 6.5k units.", []),
        ("Pepsi sold 6.5 thousand units.", []),
        ("Pepsi sold 10k units.", ["10k"]),
        ("Pepsi sold 9 thousand units.", ["9 thousand"]),
        ("Sprite sold 14K units.", []),
    ],
)
def test_abbreviated_figures_are_read_at_their_full_value(answer, expected):
    assert flagged(answer, PEPSI, SPRITE) == expected


def test_millions_are_matched_to_the_precision_written():
    assert flagged("Revenue reached 1.2M.", {"revenue": 1_234_567}) == []
    assert flagged("Revenue reached 1.3M.", {"revenue": 1_234_567}) == ["1.3M"]


def test_a_figure_the_user_typed_is_not_checked_even_when_abbreviated():
    assert flagged("Pepsi stayed below 9k units.", PEPSI, question="Did Pepsi pass 9k?") == []


def test_units_that_only_look_like_abbreviations_are_left_alone():
    assert flagged("Pepsi trucks drove a 3km route, a 5mm gap and 6months of data.", PEPSI) == []
