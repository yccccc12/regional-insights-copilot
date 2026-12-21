"""Check that every figure in an answer comes from the agent's own query results.

A figure is flagged when:
- no query returned it;
- it is a count of units, outlets, stores or days that no query returned.

The check is deliberately simple: it does not look at which product or channel a figure
belongs to, or whether the sentence says it grew or fell. Signs are ignored when matching.

Figures such as "14k" and "1.2M" are read at their full value.
"""

import json
import re
from dataclasses import dataclass

FIGURE = re.compile(
    r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s(?P<word>thousand|million|billion)\b|(?P<abbr>[km]|bn)\b)?"
    r"(?P<percent>%?)",
    re.IGNORECASE,
)
MULTIPLIER = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
PLACEHOLDER = "[unverified]"
# Dates are never checked: "2026-09-30", "Sep 30, 2026", "1-30 September", "September 2026", "Q3 2026".
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DAY = r"(?:[12]?\d|3[01])(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+\d{4}\b)?"
DATE = re.compile(
    r"\d{4}-\d{2}(?:-\d{2})?"
    rf"|\b(?:{_DAY}\s*[-\u2013\u2014]\s*)?{_DAY}\s+{_MONTH}\b{_YEAR}"
    rf"|\b{_MONTH}\s+{_DAY}\b(?![,.]?\d){_YEAR}"
    rf"|\b{_MONTH}\s+\d{{4}}\b"
    r"|\b(?:Q[1-4]|FY)\s*\d{4}\b",
    re.IGNORECASE,
)

# Small whole numbers are only checked when they count something the data records.
COUNT_UNIT = re.compile(r"\s+(?:units|outlets|stores|days)\b", re.IGNORECASE)
# Suggestions ("check 3 outlets") are not claims about the data.
SUGGESTIONS_HEADING = re.compile(r"^\W*next steps?\b", re.IGNORECASE | re.MULTILINE)
DATE_LIKE = re.compile(r"^\d{4}-\d{2}")
PLAIN_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")


@dataclass(frozen=True)
class Row:
    values: tuple[float, ...]  # every number in the row, with its sign


@dataclass(frozen=True)
class Evidence:
    """What the agent's successful queries returned."""

    rows: tuple[Row, ...] = ()

    @property
    def numbers(self) -> list[float]:
        return [value for row in self.rows for value in row.values]


def _suffix(match: re.Match) -> str:
    return (match["word"] or match["abbr"] or "").lower()


def figure_value(match: re.Match) -> float:
    """The number as written, scaled for "k", "M" and "million"."""
    return float(match["number"].replace(",", "")) * MULTIPLIER.get(_suffix(match), 1)


def extract_numbers(text: str) -> list[float]:
    return [figure_value(match) for match in FIGURE.finditer(text)]


def _read_row(row: dict) -> Row:
    values: list[float] = []
    for value in row.values():
        if value is None or isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            values.append(float(value))
            continue
        text = str(value).strip()
        if DATE_LIKE.match(text):  # a date's digits are not evidence for a figure
            continue
        if PLAIN_NUMBER.match(text):  # decimals arrive as text
            values.append(float(text))
            continue
        values.extend(extract_numbers(text))  # such as the 20 in "Summer 20% off"
    return Row(tuple(values))


def evidence_from_rows(rows: list[dict]) -> Evidence:
    return Evidence(tuple(_read_row(row) for row in rows))


def collect_evidence(messages: list) -> Evidence:
    """The rows returned by successful run_sql calls."""
    rows: list[dict] = []
    for message in messages:
        if message.type != "tool":
            continue
        try:
            payload = json.loads(message.content)
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            rows.extend(payload.get("rows", []))
    return evidence_from_rows(rows)


def _date_spans(text: str) -> list[range]:
    return [range(date.start(), date.end()) for date in DATE.finditer(text)]


def _is_plain_year(match: re.Match) -> bool:
    """A bare 2000-2100 ("of 2026 volume") is a year, unless it is a percentage, abbreviated
    or a count ("2050 units"); a figure written with a comma ("2,026") is never a year."""
    digits = match["number"]
    after = match.string[match.end() :]
    is_plain = not match["percent"] and not _suffix(match) and not COUNT_UNIT.match(after)
    return len(digits) == 4 and digits.isdigit() and is_plain and 2000 <= int(digits) <= 2100


def _needs_check(match: re.Match, question: str, suggestions_start: int, dates: list[range]) -> bool:
    """Skip dates, years, small counts (months, quarters, list numbers) and anything the user typed.

    A small number is still checked when it is a decimal, a percentage or an abbreviation,
    because prices, stock rates and attainment figures are often below 12, and when it
    counts units, outlets, stores or days outside the suggestions.
    """
    in_date = any(match.start() in span for span in dates)
    if figure_value(match) in extract_numbers(question) or in_date or _is_plain_year(match):
        return False
    is_measure = "." in match["number"] or match["percent"] == "%" or bool(_suffix(match))
    is_count = match.start() < suggestions_start and bool(COUNT_UNIT.match(match.string, match.end()))
    return figure_value(match) > 12 or is_measure or is_count


def _matches(match: re.Match, value: float) -> bool:
    """Whether a returned value is the written figure, allowing for rounding."""
    number = figure_value(match)
    value = abs(value)
    if _suffix(match):
        decimals = len(match["number"].partition(".")[2])
        return abs(number - value) <= 0.5 * 10**-decimals * MULTIPLIER[_suffix(match)]
    return abs(number - value) <= 0.051 or number == round(value)


def find_unverified(answer: str, question: str, evidence: Evidence) -> list[re.Match]:
    """The figures in the answer that no query returned, in order."""
    suggestions = SUGGESTIONS_HEADING.search(answer)
    suggestions_start = suggestions.start() if suggestions else len(answer)
    numbers = evidence.numbers
    dates = _date_spans(answer)

    return [
        match
        for match in FIGURE.finditer(answer)
        if _needs_check(match, question, suggestions_start, dates)
        and not any(_matches(match, value) for value in numbers)
    ]


def ungrounded_figures(answer: str, question: str, evidence: Evidence) -> list[str]:
    """Figures in the answer the evidence does not support, in order, without repeats."""
    found: list[str] = []
    for match in find_unverified(answer, question, evidence):
        if match.group(0) not in found:
            found.append(match.group(0))
    return found


def remove_figures(answer: str, question: str, evidence: Evidence) -> str:
    """Replace every unverified figure with a placeholder."""
    for match in reversed(find_unverified(answer, question, evidence)):
        answer = answer[: match.start()] + PLACEHOLDER + answer[match.end() :]
    return answer


def uses_figures_from(text: str, question: str, numbers: list[float]) -> bool:
    """True when text has a checked figure that one query's rows contain."""
    dates = _date_spans(text)
    return any(
        _needs_check(match, question, len(text), dates) and any(_matches(match, value) for value in numbers)
        for match in FIGURE.finditer(text)
    )
