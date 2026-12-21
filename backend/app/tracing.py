"""Optional Langfuse tracing: one trace per question. Off unless both Langfuse keys are set.

Each trace has an `answer-question` agent observation as its root, with the question as
input and the final answer as output. The LangChain handler nests every Qwen call and
tool call under it, and each figure check is a `check-figures` guardrail observation.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from langfuse import Langfuse, LangfuseAgent, propagate_attributes
from langfuse.langchain import CallbackHandler

from app.config import get_settings

TRACE_NAME = "answer-question"
# Query results are company sales data: only the first rows of each are sent to Langfuse.
MAX_TRACED_ROWS = 20


def cap_rows(*, data: Any, **_kwargs: Any) -> Any:
    """Langfuse mask: shorten every query result in a trace to its first MAX_TRACED_ROWS rows.

    Results appear as JSON text, both as the SQL tool's output and inside the model's input.
    The agent and the app still see every row; only what is sent to Langfuse is shortened.
    """
    if isinstance(data, dict):
        return {key: cap_rows(data=value) for key, value in data.items()}
    if isinstance(data, list):
        return [cap_rows(data=item) for item in data]
    if isinstance(data, str) and data.startswith("{") and '"rows"' in data:
        try:
            result = json.loads(data)
        except ValueError:
            return data
        rows = result.get("rows") if isinstance(result, dict) else None
        if isinstance(rows, list) and len(rows) > MAX_TRACED_ROWS:
            result["rows"] = rows[:MAX_TRACED_ROWS]
            result["rows_not_traced"] = len(rows) - MAX_TRACED_ROWS
            return json.dumps(result, default=str)
    return data


@lru_cache
def _client() -> Langfuse | None:
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
        environment=settings.langfuse_environment,
        mask=cap_rows,
    )


def record_feedback(trace_id: str, *, positive: bool, comment: str) -> None:
    """Attach a manager's thumbs up or down to the trace of the answer they rated."""
    client = _client()
    if client:
        client.create_score(
            trace_id=trace_id,
            name="user_feedback",
            value=1.0 if positive else 0.0,
            data_type="BOOLEAN",
            comment=comment or None,
        )


def shutdown() -> None:
    """Send any traces still buffered. Call when the app stops."""
    client = _client()
    if client:
        client.shutdown()


class QuestionTrace:
    """The trace of one question. Every method does nothing when tracing is off."""

    def __init__(self, root: LangfuseAgent | None) -> None:
        self._root = root

    @property
    def trace_id(self) -> str | None:
        """The id the manager's thumbs up or down is sent back with, or None when tracing is off."""
        return self._root.trace_id if self._root else None

    def callbacks(self) -> list[CallbackHandler]:
        """The LangChain callback that records model and tool calls under this trace."""
        return [CallbackHandler()] if self._root else []

    def check_figures(self, answer: str, unverified: list[str]) -> None:
        if self._root:
            self._root.start_observation(
                name="check-figures", as_type="guardrail", input=answer, output={"unverified": unverified}
            ).end()

    def score(self, name: str, value: float) -> None:
        if self._root:
            self._root.score_trace(name=name, value=value)

    def finish(self, answer: str, *, figures_removed: int) -> None:
        if self._root:
            self._root.update(output=answer, metadata={"figures_removed": figures_removed})


@contextmanager
def trace_question(question: str, *, user_id: str | None, region_id: int) -> Iterator[QuestionTrace]:
    """Open the trace for one question. The question alone is the input, not the history."""
    client = _client()
    if client is None:
        yield QuestionTrace(None)
        return

    with (
        client.start_as_current_observation(name=TRACE_NAME, as_type="agent", input=question) as root,
        propagate_attributes(trace_name=TRACE_NAME, user_id=user_id, metadata={"region_id": str(region_id)}),
    ):
        yield QuestionTrace(root)
