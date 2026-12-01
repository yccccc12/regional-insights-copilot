import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError

from app import agent as agent_module
from app.agent import TOO_COMPLEX_ANSWER, UNVERIFIED_NOTE, ask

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
        return {"messages": [*history, QUERY_CALL, RESULT_ROWS, AIMessage(answer)]}


def use_agent(monkeypatch, answers) -> FakeAgent:
    fake = FakeAgent(answers)
    monkeypatch.setattr(agent_module, "build_agent", lambda region_id: fake)
    return fake


def test_clean_answer_returns_without_correction(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500 units."])

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 1
    assert result.answer == "Pepsi sold 6,500 units."
    assert result.figures_removed == 0
    assert [source.purpose for source in result.sources] == ["September units"]


def test_model_is_sent_back_once_and_recovers(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500, down 1,500.", "Pepsi sold 6,500 units."])

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 2
    assert result.answer == "Pepsi sold 6,500 units."
    assert result.figures_removed == 0
    correction = fake.payloads[1]["messages"][-1]["content"]
    assert "1,500" in correction
    assert "complete corrected answer" in correction


def test_persistent_invented_figure_is_removed_with_a_note(monkeypatch):
    fake = use_agent(monkeypatch, ["Pepsi sold 6,500, down 1,500."] * 3)

    result = ask(QUESTION, region_id=1)

    assert fake.calls == 3  # first try plus two corrections
    assert result.answer == "Pepsi sold 6,500, down [unverified]." + UNVERIFIED_NOTE
    assert result.figures_removed == 1


def test_runaway_agent_returns_a_friendly_message(monkeypatch):
    class LoopingAgent:
        def invoke(self, payload, config):
            raise GraphRecursionError("limit")

    monkeypatch.setattr(agent_module, "build_agent", lambda region_id: LoopingAgent())

    result = ask(QUESTION, region_id=1)

    assert result.answer == TOO_COMPLEX_ANSWER
    assert result.sources == []
