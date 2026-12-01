from app.db import get_profile
from app.tools import RunSqlInput, run_sql

NORTH_MANAGER = "11265e05-1e9a-52a4-8339-e4b7c0dd7d1f"
ADMIN = "8aceee6b-6c75-5be6-909b-013c0280b156"


def test_profile_lookup_returns_role_and_region():
    assert get_profile(NORTH_MANAGER) == {"role": "regional_manager", "region_id": 1}
    assert get_profile(ADMIN) == {"role": "admin", "region_id": None}


def test_unknown_user_has_no_profile():
    assert get_profile("00000000-0000-0000-0000-000000000000") is None


def test_the_agent_cannot_read_profiles_or_call_the_lookup():
    for sql in (
        "SELECT * FROM user_profiles",
        "SELECT * FROM profile_for('11265e05-1e9a-52a4-8339-e4b7c0dd7d1f')",
        "SELECT profile_for('11265e05-1e9a-52a4-8339-e4b7c0dd7d1f')",
    ):
        result = run_sql(RunSqlInput(query=sql, purpose="probe"), region_id=1)
        assert "rejected" in result["error"], sql
