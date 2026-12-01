import psycopg
from psycopg.rows import dict_row

from app.config import get_settings
from app.guardrail import validate_sql

CONNECT_TIMEOUT_SECONDS = 5


def _connect() -> psycopg.Connection:
    return psycopg.connect(
        get_settings().database_url,
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
    )


def run_query(sql: str, *, region_id: int) -> list[dict]:
    """Run guardrail-approved SQL as the read-only role, scoped to one region."""
    safe_sql = validate_sql(sql)

    with _connect() as conn, conn.transaction():
        conn.execute("SELECT set_config('app.region_id', %s, true)", (str(region_id),))
        return conn.execute(safe_sql).fetchall()


def get_profile(user_id: str) -> dict | None:
    """Role and region of one user, or None if they have no profile."""
    with _connect() as conn:
        return conn.execute(
            "SELECT role, region_id FROM public.profile_for(%s::uuid)", (user_id,)
        ).fetchone()
