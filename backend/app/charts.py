"""Charts the agent can request.

The model only chooses columns and a chart type. The plotted data is always copied
from the rows a query returned, so a chart cannot contain an invented figure.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

MAX_POINTS = 60
MAX_SERIES = 6
MAX_PIE_SLICES = 6
MAX_CHARTS = 2


class ChartInput(BaseModel):
    query_id: str = Field(description="The query_id returned by an earlier run_sql call.")
    chart_type: Literal["line", "bar", "pie"] = Field(
        description=(
            "line for a trend over time, bar for a comparison, "
            "pie for each part's share of one total."
        )
    )
    x: str = Field(
        description="Column for the horizontal axis (the slice label for a pie), such as month or product."
    )
    y: str = Field(description="Numeric column to plot (the slice size for a pie), such as units.")
    series: str | None = Field(
        default=None,
        description="Optional column that splits the data into several lines or bars. Not used for a pie.",
    )
    title: str = Field(max_length=80, description="Short chart title.")


class Chart(BaseModel):
    chart_type: Literal["line", "bar", "pie"]
    title: str
    x: str
    y: str
    series: str | None
    data: list[dict]


def _plain(value):
    """Make a database value JSON-friendly."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _is_number(value) -> bool:
    return isinstance(value, int | float | Decimal) and not isinstance(value, bool)


class ChartBook:
    """Query results and charts for a single request."""

    def __init__(self) -> None:
        self.results: dict[str, list[dict]] = {}
        self.charts: list[Chart] = []

    def remember(self, rows: list[dict]) -> str:
        query_id = f"q{len(self.results) + 1}"
        self.results[query_id] = rows
        return query_id

    def add_chart(self, args: ChartInput) -> str | None:
        """Add a chart. Return an error message the model can act on, or None."""
        error = self._problem(args)
        if error:
            return error

        columns = [args.x, args.y, *([args.series] if args.series else [])]
        chart = Chart(
            chart_type=args.chart_type,
            title=args.title,
            x=args.x,
            y=args.y,
            series=args.series,
            data=[
                {column: _plain(row[column]) for column in columns}
                for row in self.results[args.query_id]
            ],
        )
        if chart in self.charts:
            return "That chart already exists."
        self.charts.append(chart)
        return None

    def _problem(self, args: ChartInput) -> str | None:
        if len(self.charts) >= MAX_CHARTS:
            return (
                f"The limit of {MAX_CHARTS} charts per answer is reached and they are already created. "
                "Do not call create_chart again; write the answer."
            )

        rows = self.results.get(args.query_id)
        if rows is None:
            return f"Unknown query_id {args.query_id!r}. Use one returned by run_sql."
        if len(rows) < 2:
            return "A chart needs at least 2 rows."
        if len(rows) > MAX_POINTS:
            return f"Too many rows ({len(rows)}). Aggregate to at most {MAX_POINTS}."

        wanted = [args.x, args.y, *([args.series] if args.series else [])]
        missing = [column for column in wanted if column not in rows[0]]
        if missing:
            return f"Unknown column(s) {missing}. Available: {list(rows[0])}."
        if not all(_is_number(row[args.y]) for row in rows):
            return f"Column {args.y!r} must be numeric in every row."
        if args.chart_type == "pie":
            return self._pie_problem(args, rows)
        if args.series and len({row[args.series] for row in rows}) > MAX_SERIES:
            return f"Too many series in {args.series!r} (max {MAX_SERIES})."
        return None

    @staticmethod
    def _pie_problem(args: ChartInput, rows: list[dict]) -> str | None:
        if args.series:
            return "A pie chart has no series. Return one row per slice."
        if len(rows) > MAX_PIE_SLICES:
            return f"Too many slices ({len(rows)}). A pie has at most {MAX_PIE_SLICES}; use a bar chart."
        if len({row[args.x] for row in rows}) != len(rows):
            return f"Each {args.x!r} value must appear once, one row per slice."
        if any(row[args.y] < 0 for row in rows) or sum(row[args.y] for row in rows) <= 0:
            return "A pie needs non-negative values that add up to more than zero."
        return None
