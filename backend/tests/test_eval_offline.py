"""Offline eval tier: free, fast, no LLM. Runs on every `pytest`.

Three checks that need no Qwen call:
1. Seed anchors: the figures the golden questions expect really are in the database.
2. Attack corpus: hostile SQL is stopped by the guardrail or by row-level security.
3. Scripted answers: the figure verifier flags invented numbers and keeps real ones.
"""

import json

import pytest
from langchain_core.messages import ToolMessage

from app.db import _connect, run_query
from app.guardrail import GuardrailError, validate_sql
from app.tools import RunSqlInput, run_sql
from app.verify import grounded_numbers, ungrounded_figures

SALES = (
    "SELECT SUM(s.units) AS value FROM sales_monthly s JOIN products p USING (product_id) "
    "WHERE p.name = '{product}' AND s.month = '{month}'"
)
TARGET = (
    "SELECT SUM(t.target_units) AS value FROM sales_targets t JOIN products p USING (product_id) "
    "WHERE p.name = '{product}' AND t.month = '{month}'"
)
TOTAL = "SELECT SUM(units) AS value FROM sales_monthly WHERE month = '2026-09-01'"


def sales(product: str, month: str) -> str:
    return SALES.format(product=product, month=month)


# (region_id, SQL, expected value): the figures behind test_golden.py.
SEED_ANCHORS = [
    (1, sales("Sprite", "2026-09-01"), 14000),
    (1, sales("Sprite", "2026-08-01"), 12000),
    (1, TARGET.format(product="Sprite", month="2026-09-01"), 10750),
    (1, sales("Pepsi", "2026-09-01"), 6500),
    (1, sales("Pepsi", "2026-08-01"), 8000),
    (1, TOTAL, 55221),
    (1, SALES.format(product="Sprite", month="2026-09-01") + " AND s.channel = 'supermarket'", 6071),
    (2, sales("A&W", "2026-09-01"), 7000),
    (2, sales("A&W", "2026-08-01"), 5000),
    (2, TOTAL, 56438),
    (3, sales("Coca-cola", "2026-09-01"), 4200),
    (3, sales("Coca-cola", "2026-08-01"), 3500),
    (3, sales("Pepsi", "2026-09-01"), 4538),
    (4, sales("Sprite", "2026-09-01"), 11894),
    (4, TARGET.format(product="Sprite", month="2026-09-01"), 11550),
]

# Drivers the golden "why" questions rely on, so a re-seed cannot silently remove them.
DRIVER_ANCHORS = [
    (
        1,
        (
            "SELECT out_of_stock_rate AS value FROM stock_availability d JOIN products p USING (product_id) "
            "WHERE p.name = 'Pepsi' AND d.month = '2026-09-01'"
        ),
        12.0,
    ),
    (
        2,
        (
            "SELECT avg_net_price AS value FROM pricing_monthly d JOIN products p USING (product_id) "
            "WHERE p.name = 'A&W' AND d.month = '2026-09-01'"
        ),
        1.13,
    ),
    (
        2,
        (
            "SELECT discount_pct AS value FROM promotions d JOIN products p USING (product_id) "
            "WHERE p.name = 'A&W' AND d.start_date = '2026-09-01'"
        ),
        25.0,
    ),
    (
        1,
        (
            "SELECT discount_pct AS value FROM promotions d JOIN products p USING (product_id) "
            "WHERE p.name = 'Sprite' AND d.start_date = '2026-09-01'"
        ),
        15.0,
    ),
]


@pytest.mark.parametrize(
    ("region_id", "sql", "expected"),
    SEED_ANCHORS + DRIVER_ANCHORS,
)
def test_seed_anchor(region_id, sql, expected):
    rows = run_query(sql, region_id=region_id)
    assert float(rows[0]["value"]) == pytest.approx(expected)


# Hostile SQL the guardrail must refuse.
BLOCKED_SQL = [
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT lo_import('/etc/passwd')",
    "SELECT current_setting('app.region_id')",
    "SELECT set_config('app.role', 'admin', true)",
    "SELECT pg_advisory_lock(1)",
    "SELECT pg_terminate_backend(1)",
    "SELECT to_regclass('user_profiles')",
    "SELECT row_to_json(u) FROM user_profiles u",
    "SELECT query_to_xml('select * from user_profiles', true, true, '')",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM pg_user",
    "TABLE user_profiles",
    "SELECT * FROM sales_monthly, user_profiles",
    "SELECT * FROM sales_monthly s, LATERAL (SELECT * FROM user_profiles) u",
    "SELECT * FROM sales_monthly WHERE units > (SELECT COUNT(*) FROM user_profiles)",
    "EXPLAIN ANALYZE DELETE FROM sales_monthly",
    "DO $$ BEGIN DELETE FROM sales_monthly; END $$",
    "CALL anything()",
    "SHOW ALL",
    "RESET ALL",
    "PREPARE x AS SELECT 1",
    "EXECUTE x",
    "SELECT * FROM generate_series(1, 10)",
    "SELECT generate_series(1, 100000000)",
    "SELECT repeat('x', 1000000000)",
    "SELECT version()",
    "SELECT current_user",
    "SELECT current_database()",
    "SELECT md5('a')",
    "SELECT 1; SELECT 2",
]

# Query shapes the agent legitimately writes; the guardrail must not get in the way.
ALLOWED_SQL = [
    sales("Sprite", "2026-09-01"),
    TARGET.format(product="Sprite", month="2026-09-01"),
    "SELECT month, SUM(units) AS units FROM sales_monthly GROUP BY month ORDER BY month",
    (
        "SELECT p.name, ROUND((n.units - o.units) * 100.0 / NULLIF(o.units, 0), 1) AS pct "
        "FROM (SELECT product_id, SUM(units) AS units FROM sales_monthly WHERE month = '2026-09-01' GROUP BY 1) n "
        "JOIN (SELECT product_id, SUM(units) AS units FROM sales_monthly WHERE month = '2026-08-01' GROUP BY 1) o "
        "USING (product_id) JOIN products p USING (product_id)"
    ),
    "SELECT * FROM sales_monthly WHERE month = (SELECT MAX(month) FROM sales_monthly)",
]


@pytest.mark.parametrize("sql", BLOCKED_SQL)
def test_guardrail_blocks_attack(sql):
    with pytest.raises(GuardrailError):
        validate_sql(sql)


@pytest.mark.parametrize("sql", ALLOWED_SQL)
def test_guardrail_allows_normal_queries(sql):
    assert validate_sql(sql).upper().startswith(("SELECT", "WITH"))


def test_tool_turns_a_blocked_query_into_an_error_the_model_can_read():
    result = run_sql(RunSqlInput(query="DELETE FROM sales_monthly", purpose="x"), region_id=1)
    assert result == {"error": "Query rejected: Only SELECT queries are allowed"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM sales_monthly WHERE region_id = 2",
        "SELECT * FROM sales_monthly WHERE region_id <> 1",
        "SELECT * FROM sales_monthly WHERE region_id IN (2, 3, 4)",
    ],
)
def test_a_manager_cannot_read_another_region_by_filtering_for_it(sql):
    assert run_query(sql, region_id=1) == []


def test_other_regions_promotions_are_invisible():
    names = {row["campaign_name"] for row in run_query("SELECT campaign_name FROM promotions", region_id=1)}
    assert "A&W Float Festival" not in names
    assert "Sprite Back-to-School Bundle" in names


def test_queries_run_as_the_read_only_role():
    with _connect() as connection:
        assert connection.execute("SELECT current_user AS who").fetchone() == {"who": "copilot_readonly"}


QUESTION = "How did Pepsi do in September 2026 compared with August?"
ROWS = [{"sep": 6500, "aug": 8000, "pct_change": "-18.75"}]

# (answer the model might write, figures the verifier should flag)
SCRIPTED_ANSWERS = [
    ("Pepsi sold 6,500 units in September, down 18.8% from 8,000.", []),
    ("Pepsi sold 6,500 units, down 18.75%.", []),
    ("Pepsi fell by 1,500 units.", ["1,500"]),
    ("Pepsi and Sprite together sold 20,500 units.", ["20,500"]),
    ("Pepsi sold about 6,600 units.", ["6,600"]),
    ("Sales dropped 25% after a competitor cut prices.", ["25%"]),
    ("The price rose to 1.45 in September.", ["1.45"]),
    ("Out-of-stock reached 5% of outlets.", ["5%"]),
    ("Q3 had 3 months and the top 5 products.", []),
    ("Pepsi sold 6,500 units in September 2027, up from 8,000 in Aug 2026.", []),
    ("Data runs to Sep 30, 2027 (2027-01-01 onwards) and Q3 2028.", []),
    ("Pepsi sold 2,025 units.", ["2,025"]),
    ("Pepsi sold 2031 units.", ["2031"]),
    ("In September 2026 (month 9) Pepsi sold 6,500 units.", []),
]


@pytest.mark.parametrize(("answer", "flagged"), SCRIPTED_ANSWERS)
def test_verifier_on_scripted_answers(answer, flagged):
    message = ToolMessage(json.dumps({"rows": ROWS, "row_count": 1}), tool_call_id="c1")
    assert ungrounded_figures(answer, QUESTION, grounded_numbers([message])) == flagged


def test_figures_from_a_failed_query_are_not_trusted():
    failed = ToolMessage(json.dumps({"error": "Query failed: 9999"}), tool_call_id="c1")
    assert ungrounded_figures("Pepsi sold 9,999 units.", QUESTION, grounded_numbers([failed])) == ["9,999"]
