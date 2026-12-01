import psycopg
from psycopg.rows import dict_row

from app.config import get_settings
from app.guardrail import validate_sql

CONNECT_TIMEOUT_SECONDS = 5


def run_query(sql: str, *, region_id: int) -> list[dict]:
    """Run guardrail-approved SQL as the read-only role, scoped to one region."""
    safe_sql = validate_sql(sql)
    database_url = get_settings().database_url

    with (
        psycopg.connect(
            database_url,
            autocommit=True,
            row_factory=dict_row,
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
        ) as conn,
        conn.transaction(),
    ):
        conn.execute("SELECT set_config('app.region_id', %s, true)", (str(region_id),))
        return conn.execute(safe_sql).fetchall()

    