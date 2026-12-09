"""Plain-language progress messages for the UI while the agent works."""

from collections.abc import Callable

from langchain_core.callbacks import BaseCallbackHandler

StepReporter = Callable[[str], None]


class ProgressHandler(BaseCallbackHandler):
    """Turns the agent's model and tool calls into short steps a manager can read.

    Only the model's own one-line purpose and chart title are shown, never SQL or results.
    """

    def __init__(self, report: StepReporter) -> None:
        self._report = report
        self._model_calls = 0

    def on_chat_model_start(self, serialized, messages, **kwargs) -> None:
        self._model_calls += 1
        self._report("Reading your question" if self._model_calls == 1 else "Analysing the results")

    def on_tool_start(self, serialized, input_str, *, inputs=None, **kwargs) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name")
        args = inputs or {}
        if name == "run_sql":
            self._report(f"Querying the data: {args.get('purpose', '').strip()}".rstrip(": "))
        elif name == "create_chart":
            self._report(f"Drawing a chart: {args.get('title', '').strip()}".rstrip(": "))
