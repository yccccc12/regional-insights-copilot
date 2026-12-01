import psycopg
from pydantic import BaseModel, Field

from app.db import run_query
from app.guardrail import GuardrailError


class RunSqlInput(BaseModel):
    query: str = Field(description="One read-only PostgreSQL SELECT statement.")
    purpose: str = Field(description="One short sentence: what this query answers.")

def run_sql(args: RunSqlInput, *, region_id: int) -> dict:
    """Run the agent's SQL. Return rows, or an error messagee the model can fix."""
    try:
        rows = run_query(args.query, region_id=region_id)
    except GuardrailError as error:
        return {"error": f"Query rejected: {error}"}

    except psycopg.Error as error:
        return {"error": f"Query failed: {error}"}

    return {"rows": rows, "row_count": len(rows)}


