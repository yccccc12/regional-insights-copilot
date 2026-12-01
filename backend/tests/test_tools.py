from app.tools import RunSqlInput, run_sql


def test_valid_query_returns_rows():
    args = RunSqlInput(query="SELECT DISTINCT region_id FROM sales_monthly", purpose="check scope")
    assert run_sql(args, region_id=1) == {"rows": [{"region_id": 1}], "row_count": 1}


def test_guardrail_error_is_returned_not_raised():
    args = RunSqlInput(query="DELETE FROM sales_monthly", purpose="x")
    result = run_sql(args, region_id=1)
    assert "rejected" in result["error"]


def test_database_error_is_returned():
    args = RunSqlInput(query="SELECT no_such_column FROM sales_monthly", purpose="x")
    assert "failed" in run_sql(args, region_id=1)["error"]


def test_common_analytics_sql_passes_guardrail():
    sql = (
        "SELECT p.name, SUM(s.units) AS units, "
        "ROUND((SUM(s.units) - LAG(SUM(s.units)) OVER (ORDER BY MIN(s.month))) "
        "/ NULLIF(LAG(SUM(s.units)) OVER (ORDER BY MIN(s.month)), 0) * 100, 1) AS pct "
        "FROM sales_monthly s JOIN products p USING (product_id) "
        "WHERE p.name = 'Sprite' GROUP BY p.name, s.month ORDER BY s.month"
    )
    assert "error" not in run_sql(RunSqlInput(query=sql, purpose="trend"), region_id=1)