from datetime import date
from decimal import Decimal

from app.charts import MAX_CHARTS, MAX_PIE_SLICES, MAX_POINTS, ChartBook, ChartInput

ROWS = [
    {"month": date(2026, 7, 1), "product": "Sprite", "units": 12482, "price": Decimal("1.20")},
    {"month": date(2026, 8, 1), "product": "Sprite", "units": 12000, "price": Decimal("1.20")},
    {"month": date(2026, 9, 1), "product": "Sprite", "units": 14000, "price": Decimal("1.06")},
]


def chart_input(**overrides) -> ChartInput:
    values = {
        "query_id": "q1",
        "chart_type": "line",
        "x": "month",
        "y": "units",
        "title": "Sprite units",
    }
    return ChartInput(**{**values, **overrides})


def book_with(rows) -> ChartBook:
    book = ChartBook()
    assert book.remember(rows) == "q1"
    return book


def test_valid_chart_copies_rows_and_makes_values_json_friendly():
    book = book_with(ROWS)

    assert book.add_chart(chart_input(y="price")) is None

    chart = book.charts[0]
    assert chart.data[0] == {"month": "2026-07-01", "price": 1.2}
    assert chart.data[2]["price"] == 1.06
    assert [point["month"] for point in chart.data] == ["2026-07-01", "2026-08-01", "2026-09-01"]


def test_only_the_chosen_columns_are_kept():
    book = book_with(ROWS)

    book.add_chart(chart_input(series="product"))

    assert set(book.charts[0].data[0]) == {"month", "units", "product"}


def test_query_ids_increase():
    book = ChartBook()
    assert [book.remember(ROWS), book.remember(ROWS)] == ["q1", "q2"]


def test_unknown_query_id_is_rejected():
    error = book_with(ROWS).add_chart(chart_input(query_id="q9"))
    assert "Unknown query_id" in error


def test_unknown_column_is_rejected_with_the_available_ones():
    error = book_with(ROWS).add_chart(chart_input(y="revenue"))
    assert "revenue" in error
    assert "units" in error


def test_non_numeric_y_is_rejected():
    error = book_with(ROWS).add_chart(chart_input(y="product"))
    assert "numeric" in error


def test_too_few_rows_is_rejected():
    assert "at least 2" in book_with(ROWS[:1]).add_chart(chart_input())


def test_too_many_points_is_rejected():
    rows = [{"month": index, "units": index} for index in range(MAX_POINTS + 1)]
    assert "Too many rows" in book_with(rows).add_chart(chart_input())


def test_too_many_series_is_rejected():
    rows = [{"month": 1, "product": f"P{index}", "units": index} for index in range(7)]
    assert "Too many series" in book_with(rows).add_chart(chart_input(series="product"))


CHANNELS = [
    {"channel": "supermarket", "units": 6071},
    {"channel": "convenience", "units": 3907},
    {"channel": "online", "units": 2035},
    {"channel": "on_trade", "units": 1987},
]


def pie_input(**overrides) -> ChartInput:
    return chart_input(chart_type="pie", x="channel", title="Sprite by channel", **overrides)


def test_valid_pie_keeps_one_row_per_slice():
    book = book_with(CHANNELS)

    assert book.add_chart(pie_input()) is None

    chart = book.charts[0]
    assert chart.chart_type == "pie"
    assert chart.data == CHANNELS


def test_pie_with_a_series_is_rejected():
    assert "no series" in book_with(CHANNELS).add_chart(pie_input(series="channel"))


def test_pie_with_too_many_slices_is_rejected():
    rows = [{"channel": f"C{index}", "units": index + 1} for index in range(MAX_PIE_SLICES + 1)]
    assert "Too many slices" in book_with(rows).add_chart(pie_input())


def test_pie_with_repeated_labels_is_rejected():
    rows = [{"channel": "online", "units": 5}, {"channel": "online", "units": 7}]
    assert "once" in book_with(rows).add_chart(pie_input())


def test_pie_with_negative_or_zero_total_is_rejected():
    negative = [{"channel": "a", "units": 10}, {"channel": "b", "units": -2}]
    zero = [{"channel": "a", "units": 0}, {"channel": "b", "units": 0}]
    assert "non-negative" in book_with(negative).add_chart(pie_input())
    assert "non-negative" in book_with(zero).add_chart(pie_input())


def test_duplicate_chart_is_rejected():
    book = book_with(ROWS)
    assert book.add_chart(chart_input()) is None
    assert "already exists" in book.add_chart(chart_input())
    assert len(book.charts) == 1


def test_chart_limit_per_answer():
    book = book_with(ROWS)
    book.add_chart(chart_input(y="units"))
    book.add_chart(chart_input(y="price"))
    assert len(book.charts) == MAX_CHARTS
    error = book.add_chart(chart_input(chart_type="bar"))
    assert "already created" in error
    assert "Do not call create_chart again" in error
