import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_TABLES = {
    "regions", "products", "sales_monthly", "pricing_monthly",
    "outlet_coverage", "stock_availability", "promotions", "sales_targets",
}
# Only these functions may run. Anything else (version, repeat, generate_series, pg_*, ...) is rejected, 
# so a newer sqlglot cannot quietly start allowing a dangerous function.
ALLOWED_FUNCTIONS = (
    exp.Sum, exp.Avg, exp.Count, exp.Min, exp.Max, exp.Stddev, exp.PercentileCont,
    exp.Round, exp.Abs, exp.Floor, exp.Ceil, exp.Greatest, exp.Least,
    exp.Coalesce, exp.Nullif, exp.Cast, exp.TryCast, exp.Case, exp.If, exp.And, exp.Or,
    exp.Lag, exp.Lead, exp.RowNumber, exp.Rank, exp.DenseRank, exp.FirstValue, exp.LastValue,
    exp.TimestampTrunc, exp.DateTrunc, exp.Extract, exp.TimeToStr,
    exp.Lower, exp.Upper, exp.Concat, exp.Length,
)
MAX_ROWS = 500
FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
    exp.Merge, exp.Command, exp.Set, exp.Copy,
)

class GuardrailError(ValueError):
    """Raised when generated SQL is not allowed to run."""

def validate_sql(sql: str) -> str:
    """Return a safe, row-limited version of the SQL, or raise GuardrailError."""
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except ParseError as error:
        raise GuardrailError("SQL could not be parsed") from error
    
    if len(statements) != 1 or statements[0] is None:
        raise GuardrailError("Exactly one statement is allowed")

    statement = statements[0]

    if not isinstance(statement, exp.Select):
        raise GuardrailError("Only SELECT queries are allowed")

    if statement.args.get("into") or statement.args.get("locks"):
        raise GuardrailError("SELECT INTO and row locks are not allowed")

    if statement.find(*FORBIDDEN_NODES):
        raise GuardrailError("Data-changing statements are not allowed")

    for function in statement.find_all(exp.Func):
        if not isinstance(function, ALLOWED_FUNCTIONS):
            raise GuardrailError(f"Function not allowed: {function.key}")

    cte_names = {cte.alias for cte in statement.find_all(exp.CTE)}

    for table in statement.find_all(exp.Table):
        if table.db or table.catalog:
            raise GuardrailError("Schema-qualified tables are not allowed")

        if table.name not in ALLOWED_TABLES | cte_names:
            raise GuardrailError(f"Table not allowed: {table.name}")

    return _with_row_limit(statement).sql(dialect="postgres")

def _with_row_limit(statement: exp.Select) -> exp.Select:
    limit = statement.args.get("limit")
    current = limit.expression if limit else None

    if isinstance(current, exp.Literal) and current.is_int and int(current.name) <= MAX_ROWS:
        return statement

    return statement.limit(MAX_ROWS)


if __name__ == "__main__":
    validate_sql("SELECT * FROM regions; DELETE FROM regions")