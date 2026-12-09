"""Plain-language progress messages for the UI while the agent works."""

import json
from collections.abc import Callable

from langchain_core.callbacks import BaseCallbackHandler

StepReporter = Callable[[str], None]


def _payload(output) -> dict:
    """The JSON a tool returned, whether LangChain hands us a ToolMessage or a string."""
    content = getattr(output, "content", output)
    try:
        parsed = json.loads(content)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


class ProgressHandler(BaseCallbackHandler):
    """Turns the agent's model and tool calls into short steps a manager can read.

    Only the model's own one-line purpose, a chart title and a row count are shown.
    Never SQL, result values or error text, which can reveal table names.
    """

    def __init__(self, report: StepReporter) -> None:
        self._report = report
        self._model_calls = 0
        self._purposes: dict[object, str] = {}

    def on_chat_model_start(self, serialized, messages, **kwargs) -> None:
        self._model_calls += 1
        self._report("Reading your question" if self._model_calls == 1 else "Analysing the results")

    def on_tool_start(self, serialized, input_str, *, run_id=None, inputs=None, **kwargs) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name")
        args = inputs or {}
        if name == "run_sql":
            purpose = str(args.get("purpose", "")).strip()
            self._purposes[run_id] = purpose
            self._report(f"Querying the data: {purpose}".rstrip(": "))
        elif name == "create_chart":
            self._report(f"Drawing a chart: {str(args.get('title', '')).strip()}".rstrip(": "))

    def on_tool_end(self, output, *, run_id=None, **kwargs) -> None:
        if run_id not in self._purposes:
            return
        purpose = self._purposes.pop(run_id)
        result = _payload(output)
        label = f" for: {purpose}" if purpose else ""

        if "error" in result:
            self._report(f"Adjusting a query{label}")
        elif "row_count" in result:
            count = result["row_count"]
            if count == 0:
                self._report(f"No data found{label}")
            else:
                self._report(f"Got {count} {'row' if count == 1 else 'rows'}{label}")
