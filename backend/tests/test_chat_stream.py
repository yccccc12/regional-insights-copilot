import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.tools import tool

from app import main
from app.agent import AgentResult, Source
from app.auth import CurrentUser, get_current_user
from app.main import app
from app.progress import ProgressHandler
from app.ratelimit import RateLimiter, RunLimiter
from app.tools import RunSqlInput

client = TestClient(app)
MANAGER = CurrentUser("u1", "regional_manager", 1)


def fake_ask(question, *, region_id, history=(), on_step=None, user_id=None):
    on_step("Querying the data: check")
    return AgentResult(answer=f"region {region_id}: {question}", sources=[Source(purpose="check", sql="SELECT 1")])


def failing_ask(question, *, region_id, history=(), on_step=None, user_id=None):
    raise RuntimeError("database exploded: secret detail")


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    app.dependency_overrides.clear()


def login_as(user: CurrentUser) -> None:
    app.dependency_overrides[get_current_user] = lambda: user


def events_of(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines()]


def test_stream_sends_steps_then_the_result(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    login_as(MANAGER)

    response = client.post("/chat/stream", json={"question": "hi"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    steps, result = events_of(response)
    assert steps == {"type": "step", "text": "Querying the data: check"}
    assert result["type"] == "result"
    assert result["result"]["answer"] == "region 1: hi"
    assert result["result"]["sources"] == [{"purpose": "check", "sql": "SELECT 1"}]


def test_stream_uses_the_region_of_the_logged_in_user(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    login_as(CurrentUser("u2", "regional_manager", 3))

    result = events_of(client.post("/chat/stream", json={"question": "hi", "region_id": 1}))[-1]

    assert result["result"]["answer"] == "region 3: hi"


def test_stream_error_is_generic_and_hides_the_cause(monkeypatch):
    monkeypatch.setattr("app.main.ask", failing_ask)
    login_as(MANAGER)

    response = client.post("/chat/stream", json={"question": "hi"})

    assert events_of(response) == [{"type": "error", "message": "Something went wrong on our side. Try again."}]
    assert "secret detail" not in response.text


def test_stream_requires_login():
    assert client.post("/chat/stream", json={"question": "hi"}).status_code == 401


def test_stream_is_for_regional_managers_only():
    login_as(CurrentUser("a", "admin", None))
    assert client.post("/chat/stream", json={"question": "hi"}).status_code == 403


def test_stream_is_rate_limited(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    monkeypatch.setattr(main, "chat_limiter", RateLimiter(max_calls=1, window_seconds=60))
    login_as(MANAGER)

    assert client.post("/chat/stream", json={"question": "one"}).status_code == 200
    assert client.post("/chat/stream", json={"question": "two"}).status_code == 429


def test_stream_is_refused_at_once_when_every_run_slot_is_busy(monkeypatch):
    monkeypatch.setattr("app.main.ask", fake_ask)
    busy = RunLimiter(1)
    assert busy.try_acquire()
    monkeypatch.setattr(main, "run_limiter", busy)
    login_as(MANAGER)

    response = client.post("/chat/stream", json={"question": "hi"})

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "10"


@pytest.mark.parametrize("ask_function", [fake_ask, failing_ask], ids=["answer", "failure"])
def test_the_stream_gives_its_run_slot_back_when_the_run_ends(monkeypatch, ask_function):
    limiter = RunLimiter(1)
    monkeypatch.setattr("app.main.ask", ask_function)
    monkeypatch.setattr(main, "run_limiter", limiter)
    login_as(MANAGER)

    client.post("/chat/stream", json={"question": "hi"})

    assert limiter.try_acquire()


def test_progress_handler_describes_tool_calls_without_showing_sql():
    steps: list[str] = []

    @tool("run_sql", args_schema=RunSqlInput)
    def run_sql_tool(query: str, purpose: str) -> str:
        """Pretend query tool."""
        return "ok"

    run_sql_tool.invoke(
        {"query": "SELECT secret FROM sales_monthly", "purpose": "Sprite units for Q3"},
        config={"callbacks": [ProgressHandler(steps.append)]},
    )

    assert steps == ["Querying the data: Sprite units for Q3"]


def test_progress_reaches_a_real_agent_loop_in_order():
    from langchain.agents import create_agent
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    class ScriptedModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    call = AIMessage(
        content="",
        tool_calls=[{"name": "run_sql", "id": "c1", "args": {"query": "SELECT 1", "purpose": "Pepsi units"}}],
    )
    model = ScriptedModel(messages=iter([call, AIMessage(content="Done.")]))

    @tool("run_sql", args_schema=RunSqlInput)
    def run_sql_tool(query: str, purpose: str) -> str:
        """Pretend query tool."""
        return "{}"

    steps: list[str] = []
    agent = create_agent(model, tools=[run_sql_tool])
    agent.invoke({"messages": [("user", "How did Pepsi do?")]}, {"callbacks": [ProgressHandler(steps.append)]})

    assert steps == ["Reading your question", "Querying the data: Pepsi units", "Analysing the results"]


def _run_tool_returning(result: str) -> list[str]:
    steps: list[str] = []

    @tool("run_sql", args_schema=RunSqlInput)
    def run_sql_tool(query: str, purpose: str) -> str:
        """Pretend query tool."""
        return result

    run_sql_tool.invoke(
        {"query": "SELECT 1", "purpose": "Pepsi units"},
        config={"callbacks": [ProgressHandler(steps.append)]},
    )
    return steps


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ('{"rows": [{"units": 1}, {"units": 2}], "row_count": 2}', "Got 2 rows for: Pepsi units"),
        ('{"rows": [{"units": 1}], "row_count": 1}', "Got 1 row for: Pepsi units"),
        ('{"rows": [], "row_count": 0}', "No data found for: Pepsi units"),
        ('{"error": "Query failed: relation secret_table does not exist"}', "Adjusting a query for: Pepsi units"),
    ],
    ids=["many", "one", "none", "error"],
)
def test_finished_queries_report_a_row_count_or_a_retry(result, expected):
    assert _run_tool_returning(result) == ["Querying the data: Pepsi units", expected]


def test_error_text_and_values_never_reach_the_steps():
    steps = _run_tool_returning('{"error": "Query failed: relation secret_table does not exist"}')

    assert "secret_table" not in " ".join(steps)


def test_a_result_that_is_not_json_adds_no_step():
    assert _run_tool_returning("ok") == ["Querying the data: Pepsi units"]


def test_row_counts_reach_the_steps_inside_a_real_agent_loop():
    from langchain.agents import create_agent
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    class ScriptedModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    call = AIMessage(
        content="",
        tool_calls=[{"name": "run_sql", "id": "c1", "args": {"query": "SELECT 1", "purpose": "Pepsi units"}}],
    )
    model = ScriptedModel(messages=iter([call, AIMessage(content="Done.")]))

    @tool("run_sql", args_schema=RunSqlInput)
    def run_sql_tool(query: str, purpose: str) -> str:
        """Pretend query tool."""
        return '{"rows": [{"units": 6500}], "row_count": 1}'

    steps: list[str] = []
    agent = create_agent(model, tools=[run_sql_tool])
    agent.invoke({"messages": [("user", "How did Pepsi do?")]}, {"callbacks": [ProgressHandler(steps.append)]})

    assert steps == [
        "Reading your question",
        "Querying the data: Pepsi units",
        "Got 1 row for: Pepsi units",
        "Analysing the results",
    ]
