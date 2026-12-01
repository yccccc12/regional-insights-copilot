import pytest

from app.guardrail import GuardrailError, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT region_id, SUM(units) FROM sales_monthly GROUP BY region_id",
        "WITH n AS (SELECT * FROM sales_monthly) SELECT * FROM n",
        "SELECT DATE_TRUNC('month', month), COALESCE(ROUND(AVG(units), 1), 0) FROM sales_monthly GROUP BY 1",
        "SELECT month, LAG(units) OVER (ORDER BY month) FROM sales_monthly",
        "SELECT s.units FROM sales_monthly s JOIN regions r ON r.region_id = s.region_id",
    ],
)
def test_allows_read_only_queries(sql):
    assert validate_sql(sql).upper().startswith(("SELECT", "WITH"))


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "not sql at all",
        "DELETE FROM sales_monthly",
        "UPDATE products SET name = 'x'",
        "DROP TABLE sales_monthly",
        "SELECT 1; DELETE FROM sales_monthly",
        "WITH d AS (DELETE FROM sales_monthly RETURNING *) SELECT * FROM d",
        "SET app.region_id = '3'",
        "SELECT set_config('app.region_id', '3', true)",
        "SELECT pg_sleep(100)",
        "SELECT * FROM user_profiles",
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT * INTO leaked FROM sales_monthly",
        "SELECT * FROM sales_monthly FOR UPDATE",
        "COPY sales_monthly TO PROGRAM 'x'",
        "SELECT 1 UNION SELECT 2",
    ],
)
def test_rejects_unsafe_queries(sql):
    with pytest.raises(GuardrailError):
        validate_sql(sql)


def test_adds_row_limit_when_missing():
    assert "LIMIT 500" in validate_sql("SELECT * FROM sales_monthly")


def test_caps_oversized_row_limit():
    sql = validate_sql("SELECT * FROM sales_monthly LIMIT 100000")
    assert "LIMIT 500" in sql and "100000" not in sql


def test_keeps_smaller_row_limit():
    assert "LIMIT 10" in validate_sql("SELECT * FROM sales_monthly LIMIT 10")