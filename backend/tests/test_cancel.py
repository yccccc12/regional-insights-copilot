import asyncio
import threading
import time

from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from app import main
from app.auth import CurrentUser
from app.main import ChatRequest
from app.progress import ProgressHandler, RequestCancelled
from app.ratelimit import RunLimiter
from app.tools import RunSqlInput

MANAGER = CurrentUser("u1", "regional_manager", 1)


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_a_reporter_can_stop_a_real_agent_loop_before_the_query_runs():
    queries_run = []
    call = AIMessage(
        content="",
        tool_calls=[{"name": "run_sql", "id": "c1", "args": {"query": "SELECT 1", "purpose": "Pepsi units"}}],
    )
    model = ScriptedModel(messages=iter([call, AIMessage(content="Done.")]))

    @tool("run_sql", args_schema=RunSqlInput)
    def run_sql_tool(query: str, purpose: str) -> str:
        """Pretend query tool."""
        queries_run.append(query)
        return "{}"

    def report(step: str) -> None:
        if step.startswith("Querying"):
            raise RequestCancelled

    agent = create_agent(model, tools=[run_sql_tool])
    stopped = False
    try:
        agent.invoke({"messages": [("user", "How did Pepsi do?")]}, {"callbacks": [ProgressHandler(report)]})
    except RequestCancelled:
        stopped = True

    assert stopped
    assert queries_run == []


def test_other_reporter_errors_do_not_break_the_answer():
    def broken_report(step: str) -> None:
        raise ValueError("progress bug")

    model = ScriptedModel(messages=iter([AIMessage(content="Done.")]))
    agent = create_agent(model, tools=[])

    result = agent.invoke({"messages": [("user", "Hi")]}, {"callbacks": [ProgressHandler(broken_report)]})

    assert result["messages"][-1].content == "Done."


def test_closing_the_stream_stops_the_agent(monkeypatch):
    stopped = threading.Event()

    def endless_ask(question, *, region_id, history=(), on_step=None, user_id=None):
        try:
            for _ in range(500):  # at most about 5 seconds, so a failing test cannot hang
                on_step("working")
                time.sleep(0.01)
        except RequestCancelled:
            stopped.set()
            raise
        raise AssertionError("the agent was never told the browser had gone")

    monkeypatch.setattr("app.main.ask", endless_ask)

    async def browser_leaves_after_first_step() -> None:
        response = await main.chat_stream(ChatRequest(question="hi"), MANAGER)
        stream = response.body_iterator
        assert '"type": "step"' in await anext(stream)
        await stream.aclose()  # what the server does when the connection drops
        await asyncio.to_thread(stopped.wait, 3)

    asyncio.run(browser_leaves_after_first_step())

    assert stopped.is_set()


def test_stream_that_is_never_read_still_stops_the_agent(monkeypatch):
    """The browser leaves before the server reads the body: the response's cleanup hook must cancel."""
    stopped = threading.Event()
    started = threading.Event()

    def endless_ask(question, *, region_id, history=(), on_step=None, user_id=None):
        try:
            for _ in range(500):
                started.set()
                on_step("working")
                time.sleep(0.01)
        except RequestCancelled:
            stopped.set()
            raise
        raise AssertionError("the agent was never told the browser had gone")

    monkeypatch.setattr("app.main.ask", endless_ask)

    async def browser_leaves_at_once() -> None:
        response = await main.chat_stream(ChatRequest(question="hi"), MANAGER)
        await asyncio.to_thread(started.wait, 3)
        await response.background()  # Starlette runs this when the response ends or the client goes
        await asyncio.to_thread(stopped.wait, 3)

    asyncio.run(browser_leaves_at_once())

    assert stopped.is_set()


class BrowserThatLeaves:
    """Stands in for the request: it reports a disconnect once the agent has started."""

    def __init__(self, started: threading.Event) -> None:
        self._started = started

    async def is_disconnected(self) -> bool:
        return self._started.is_set()


def test_chat_stops_the_agent_when_the_browser_leaves_and_frees_its_slot(monkeypatch):
    started = threading.Event()
    stopped = threading.Event()

    def endless_ask(question, *, region_id, history=(), on_step=None, user_id=None):
        try:
            for _ in range(500):  # at most about 5 seconds, so a failing test cannot hang
                started.set()
                on_step("working")
                time.sleep(0.01)
        except RequestCancelled:
            stopped.set()
            raise
        raise AssertionError("the agent was never told the browser had gone")

    limiter = RunLimiter(1)
    monkeypatch.setattr("app.main.ask", endless_ask)
    monkeypatch.setattr(main, "run_limiter", limiter)
    monkeypatch.setattr(main, "DISCONNECT_CHECK_SECONDS", 0.01)

    response = asyncio.run(main.chat(ChatRequest(question="hi"), BrowserThatLeaves(started), MANAGER))

    assert response.status_code == main.CLIENT_CLOSED_REQUEST
    assert stopped.is_set()
    assert limiter.try_acquire()  # the slot came back only after the agent had stopped


def test_chat_returns_the_answer_when_the_browser_stays(monkeypatch):
    class StaysConnected:
        async def is_disconnected(self) -> bool:
            return False

    def slow_ask(question, *, region_id, history=(), on_step=None, user_id=None):
        time.sleep(0.05)
        return main.AgentResult(answer="done", sources=[])

    monkeypatch.setattr("app.main.ask", slow_ask)
    monkeypatch.setattr(main, "run_limiter", RunLimiter(1))
    monkeypatch.setattr(main, "DISCONNECT_CHECK_SECONDS", 0.01)

    result = asyncio.run(main.chat(ChatRequest(question="hi"), StaysConnected(), MANAGER))

    assert result.answer == "done"
