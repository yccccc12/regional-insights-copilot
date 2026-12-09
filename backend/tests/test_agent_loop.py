import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from app import agent as agent_module
from app.agent import TOO_COMPLEX_ANSWER, UNVERIFIED_NOTE, ask
from app.charts import Chart

QUESTION = "How did Pepsi do in September 2026?"
RESULT_ROWS = ToolMessage(json.dumps({"rows": [{"units": 6500}], "row_count": 1}), tool_call_id="c1")
QUERY_CALL = AIMessage(
    content="",
    tool_calls=[
        {
            "name": "run_sql",
            "id": "c1",
            "args": {"query": "SELECT 6500 AS units", "purpose": "September units"},
        }
    ],
)


class FakeAgent:
    """Returns the scripted final answers one by one, after a successful query."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = 0
        self.payloads = []

    def invoke(self, payload, config):
        self.payloads.append(payload)
        answer = self.answers[self.calls]
        self.calls += 1
        history = [
            HumanMessage(item["content"]) if isinstance(item, dict) else item
            for item in payload["messages"]
        ]
        queried = [] if QUERY_CALL in history else [QUERY_CALL, RESULT_ROWS]
        return {"messages": [*history, *queried, AIMessage(answer)]}


def use_agent(monkeypatch, answers) -> FakeAgent:
    fake = FakeAgent(answers)
    monkeypatch.setattr(agent_module, "build_agent", lambda region_id, book, deadline: fake)
    return fake


def test_clean_answer_returns_without_correction(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500 units."])

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 1
    assert result.answer == "Pepsi sold 6,500 units. [1]"
    assert result.figures_removed == 0
    assert [source.purpose for source in result.sources] == ["September units"]


def test_model_is_sent_back_once_and_recovers(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500, down 1,500.", "Pepsi sold 6,500 units."])

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 2
    assert result.answer == "Pepsi sold 6,500 units. [1]"
    assert result.figures_removed == 0
    correction = fake.payloads[1]["messages"][-1]["content"]
    assert "1,500" in correction
    assert "complete corrected answer" in correction
    assert "create_chart" not in correction  # no charts were made, so nothing to warn about


def test_a_correction_says_the_charts_are_already_made(monkeypatch):
    fake = FakeAgent(["Pepsi sold 6,500, down 1,500.", "Pepsi sold 6,500 units."])
    chart = Chart(chart_type="bar", title="Units", x="channel", y="units", series=None, data=[])

    def build_agent_with_a_chart(region_id, book, deadline):
        book.charts.append(chart)
        return fake

    monkeypatch.setattr(agent_module, "build_agent", build_agent_with_a_chart)

    result = ask(QUESTION, region_id=1)

    correction = fake.payloads[1]["messages"][-1]["content"]
    assert "1 chart(s) are already created" in correction
    assert "Do not call create_chart again" in correction
    assert result.charts == [chart]


def test_persistent_invented_figure_is_removed_with_a_note(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500, down 1,500."] * 3)

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 3  # first try plus two corrections
    assert result.answer == "Pepsi sold 6,500, down [unverified]. [1]" + UNVERIFIED_NOTE
    assert result.figures_removed == 1


def test_runaway_agent_returns_a_friendly_message(monkeypatch):
    class LoopingAgent:
        def invoke(self, payload, config):
            raise GraphRecursionError("limit")

    monkeypatch.setattr(agent_module, "build_agent", lambda region_id, book, deadline: LoopingAgent())

    result = ask(QUESTION, region_id=1)

    assert result.answer == TOO_COMPLEX_ANSWER
    assert result.sources == []


def test_chart_calls_are_not_listed_as_sources_and_charts_are_returned(monkeypatch):
    chart = Chart(
        chart_type="line", title="Units", x="month", y="units", series=None,
        data=[{"month": "2026-09-01", "units": 6500}],
    )
    chart_call = AIMessage(
        content="",
        tool_calls=[{"name": "create_chart", "id": "c2", "args": {"query_id": "q1"}}],
    )
    chart_result = ToolMessage(json.dumps({"status": "chart created"}), tool_call_id="c2")

    class ChartingAgent(FakeAgent):
        def invoke(self, payload, config):
            result = super().invoke(payload, config)
            result["messages"][-1:-1] = [chart_call, chart_result]
            return result

    fake = ChartingAgent(["Pepsi sold 6,500 units."])

    def build(region_id, book, deadline):
        book.charts.append(chart)
        return fake

    monkeypatch.setattr(agent_module, "build_agent", build)

    result = ask(QUESTION, region_id=1)

    assert result.charts == [chart]
    assert [source.purpose for source in result.sources] == ["September units"]


def test_no_more_corrections_once_the_time_budget_is_used(monkeypatch):
    monkeypatch.setattr(agent_module, "TOTAL_BUDGET_SECONDS", -1)
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500, down 1,500."] * 3)

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 1  # no correction rounds
    assert result.answer == "Pepsi sold 6,500, down [unverified]. [1]" + UNVERIFIED_NOTE


def test_progress_steps_are_reported_to_the_caller(monkeypatch):
    use_agent(monkeypatch, ["Pepsi sold 6,500 units."])
    steps: list[str] = []

    ask(QUESTION, region_id=1, on_step=steps.append)

    assert steps == ["Checking the figures against the data"]
