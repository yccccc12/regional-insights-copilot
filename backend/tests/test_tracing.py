import json

import pytest
from langchain_core.tools import tool
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import tracing
from app.tracing import trace_question


@pytest.fixture(scope="module")
def in_memory_client() -> tuple[Langfuse, InMemorySpanExporter]:
    """A real Langfuse client that keeps spans in memory instead of sending them.

    Langfuse keeps one client per public key, so the tests share this one.
    """
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key="pk-test",
        secret_key="sk-test",  # noqa: S106 - not a real key; nothing is sent
        base_url="http://localhost:1",
        tracer_provider=TracerProvider(),
        span_exporter=exporter,
        environment="test",
        mask=tracing.cap_rows,
    )
    return client, exporter


@pytest.fixture
def exported(monkeypatch, in_memory_client) -> InMemorySpanExporter:
    client, exporter = in_memory_client
    exporter.clear()
    monkeypatch.setattr(tracing, "_client", lambda: client)
    return exporter


def test_tracing_is_off_without_keys():
    with trace_question("How did Pepsi do?", user_id="manager-1", region_id=3) as trace:
        assert trace.callbacks() == []
        trace.check_figures("Pepsi sold 6,500.", [])
        trace.score("figures_removed", 0)
        trace.finish("Pepsi sold 6,500.", figures_removed=0)


def test_one_question_is_one_trace_with_the_question_in_and_the_answer_out(exported):
    with trace_question("How did Pepsi do?", user_id="manager-1", region_id=3) as trace:
        assert len(trace.callbacks()) == 1
        trace.check_figures("Pepsi sold 9,999.", ["9,999"])
        trace.finish("Pepsi sold 6,500.", figures_removed=1)

    tracing._client().flush()
    spans = {span.name: span for span in exported.get_finished_spans()}
    root, check = spans["answer-question"], spans["check-figures"]

    assert check.parent.span_id == root.context.span_id
    assert root.attributes["langfuse.observation.type"] == "agent"
    assert check.attributes["langfuse.observation.type"] == "guardrail"
    assert root.attributes["langfuse.observation.input"] == "How did Pepsi do?"
    assert root.attributes["langfuse.observation.output"] == "Pepsi sold 6,500."
    assert root.attributes["user.id"] == "manager-1"
    assert root.attributes["langfuse.trace.name"] == "answer-question"
    assert json.loads(root.attributes["langfuse.trace.metadata.region_id"]) == "3"


def query_result(row_count: int) -> str:
    rows = [{"product": f"Product {number}", "units": number} for number in range(row_count)]
    return json.dumps({"rows": rows, "row_count": row_count})


def test_long_query_results_are_cut_to_twenty_rows():
    capped = json.loads(tracing.cap_rows(data=query_result(25)))
    assert len(capped["rows"]) == 20
    assert capped["rows_not_traced"] == 5
    assert capped["row_count"] == 25


def test_short_results_and_other_text_are_left_alone():
    assert tracing.cap_rows(data=query_result(20)) == query_result(20)
    assert tracing.cap_rows(data='{"rows": not json') == '{"rows": not json'
    assert tracing.cap_rows(data="How did Pepsi do?") == "How did Pepsi do?"


def test_results_inside_the_model_input_are_cut_too():
    messages = [{"role": "user", "content": "How did Pepsi do?"}, {"role": "tool", "content": query_result(30)}]
    capped = tracing.cap_rows(data=messages)
    assert capped[0] == messages[0]
    assert len(json.loads(capped[1]["content"])["rows"]) == 20


def test_the_sql_tool_output_sent_to_langfuse_is_capped(exported):
    @tool
    def run_sql(query: str) -> str:
        """Run SQL."""
        return query_result(50)

    with trace_question("Top products?", user_id="manager-1", region_id=3) as trace:
        run_sql.invoke({"query": "SELECT 1"}, config={"callbacks": trace.callbacks()})

    tracing._client().flush()
    tool_span = next(span for span in exported.get_finished_spans() if span.name == "run_sql")
    output = json.loads(tool_span.attributes["langfuse.observation.output"])
    assert len(output["rows"]) == 20
    assert output["rows_not_traced"] == 30


def test_the_trace_id_is_none_when_tracing_is_off():
    with trace_question("How did Pepsi do?", user_id="manager-1", region_id=3) as trace:
        assert trace.trace_id is None


def test_the_trace_id_identifies_the_questions_trace(exported):
    with trace_question("How did Pepsi do?", user_id="manager-1", region_id=3) as trace:
        trace_id = trace.trace_id

    assert len(trace_id) == 32
    tracing._client().flush()
    root = next(span for span in exported.get_finished_spans() if span.name == "answer-question")
    assert format(root.context.trace_id, "032x") == trace_id


class FakeLangfuse:
    def __init__(self) -> None:
        self.scores: list[dict] = []

    def create_score(self, **score) -> None:
        self.scores.append(score)


def test_feedback_becomes_a_score_on_the_trace(monkeypatch):
    fake = FakeLangfuse()
    monkeypatch.setattr(tracing, "_client", lambda: fake)

    tracing.record_feedback("a" * 32, positive=False, comment="Wrong product")
    tracing.record_feedback("b" * 32, positive=True, comment="")

    assert fake.scores == [
        {"trace_id": "a" * 32, "name": "user_feedback", "value": 0.0, "data_type": "BOOLEAN", "comment": "Wrong product"},
        {"trace_id": "b" * 32, "name": "user_feedback", "value": 1.0, "data_type": "BOOLEAN", "comment": None},
    ]


def test_feedback_does_nothing_when_tracing_is_off():
    tracing.record_feedback("a" * 32, positive=True, comment="")
