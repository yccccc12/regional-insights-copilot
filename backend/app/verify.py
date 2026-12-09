"""Check that every figure in an answer comes from the agent's own query results.

A figure is flagged when:
- no query returned it;
- it only appears in rows about other products or channels than the sentence names;
- the sentence says a measure grew, but every matching value in the data is negative;
- the sentence says a percentage fell, but every matching value is positive (the prompt
  requires signed percent change);
- the figure is closest to one product while the data gives it to another named product;
- it is a count of units, outlets, stores or days that no query returned.

Figures such as "14k" and "1.2M" are read at their full value. The rules lean towards
staying quiet: rows without labels (plain totals) never trigger the entity check, and a
fall in a plain number is not checked, because "fell by 1,500" legitimately matches a
positive "drop" column.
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
# "September 2026", "Sep 30, 2026", "Q3 2026" and "FY2027" end right before a year.
MONTH_NAME = r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DAY_BEFORE = re.compile(MONTH_NAME + r"\s*$", re.IGNORECASE)
YEAR_BEFORE = re.compile(
    r"(?:" + MONTH_NAME + r"|\bQ[1-4]|\bFY)\s*(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?$",
    re.IGNORECASE,
)
ISO_DATE_SUFFIX = re.compile(r"-\d{2}")

# Small whole numbers are only checked when they count something the data records.
COUNT_UNIT = re.compile(r"\s+(?:units|outlets|stores|days)\b", re.IGNORECASE)
# Suggestions ("check 3 outlets") are not claims about the data.
SUGGESTIONS_HEADING = re.compile(r"^\W*next steps?\b", re.IGNORECASE | re.MULTILINE)
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n\s*")
# A growth word shortly before a figure, with no other figure in between.
GROWTH_BEFORE = re.compile(
    r"\b(?:grew|grow|grown|growth|rose|rise|risen|up|increased?|gained?|higher|climbed|jumped|surged?|improved?)\b"
    r"[^\d%]{0,25}$",
    re.IGNORECASE,
)
DECLINE_BEFORE = re.compile(
    r"\b(?:fell|fall|fallen|dropped|drop|declined?|decreased?|down|lower|slipped|dipped|shrank)\b"
    r"[^\d%]{0,25}$",
    re.IGNORECASE,
)
DATE_LIKE = re.compile(r"^\d{4}-\d{2}")
PLAIN_NUMBER = re.compile(r"^-?\d+(?:\.\d+)?$")
MIN_LABEL_LENGTH = 3


@dataclass(frozen=True)
class Row:
    labels: frozenset[str]  # lower-case text values, such as a product or channel name
    values: tuple[float, ...]  # every number in the row, with its sign


@dataclass(frozen=True)
class Evidence:
    """What the agent's successful queries returned."""

    rows: tuple[Row, ...] = ()

    @property
    def numbers(self) -> list[float]:
        return [value for row in self.rows for value in row.values]

    @property
    def labels(self) -> frozenset[str]:
        return frozenset(label for row in self.rows for label in row.labels)


def _suffix(match: re.Match) -> str:
    return (match["word"] or match["abbr"] or "").lower()


def figure_value(match: re.Match) -> float:
    """The number as written, scaled for "k", "M" and "million"."""
    return float(match["number"].replace(",", "")) * MULTIPLIER.get(_suffix(match), 1)


def extract_numbers(text: str) -> list[float]:
    return [figure_value(match) for match in FIGURE.finditer(text)]


def _read_row(row: dict) -> Row:
    labels: set[str] = set()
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
        if len(text) >= MIN_LABEL_LENGTH:
            labels.add(text.lower())
    return Row(frozenset(labels), tuple(values))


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


def _is_calendar_number(match: re.Match) -> bool:
    """A year ("September 2026", "2026-09-01", "of 2026 volume") or a day of the month ("Sep 30").

    A plain 2000-2100 is read as a year unless it is a percentage, abbreviated or a count
    ("2050 units"); a figure written with a comma ("2,026") is never a year.
    """
    digits = match["number"]
    if not digits.isdigit():
        return False
    before = match.string[: match.start()]
    after = match.string[match.end() :]
    if len(digits) == 4:
        if YEAR_BEFORE.search(before) or ISO_DATE_SUFFIX.match(after):
            return True
        is_plain = not match["percent"] and not _suffix(match) and not COUNT_UNIT.match(after)
        return is_plain and 2000 <= int(digits) <= 2100
    return len(digits) <= 2 and 1 <= int(digits) <= 31 and bool(DAY_BEFORE.search(before))


def _needs_check(match: re.Match, question: str, suggestions_start: int) -> bool:
    """Skip years, small counts (months, quarters, list numbers) and anything the user typed.

    A small number is still checked when it is a decimal, a percentage or an abbreviation,
    because prices, stock rates and attainment figures are often below 12, and when it
    counts units, outlets, stores or days outside the suggestions.
    """
    if figure_value(match) in extract_numbers(question) or _is_calendar_number(match):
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


def _sentences(text: str):
    start = 0
    for boundary in SENTENCE_BREAK.finditer(text):
        yield start, boundary.start()
        start = boundary.end()
    yield start, len(text)


def _named_in(sentence: str, labels: frozenset[str]) -> set[str]:
    return {
        label
        for label in labels
        if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", sentence, re.IGNORECASE)
    }


def _owner_label(sentence: str, figure_start: int, named: set[str]) -> str | None:
    """The named label closest before the figure, unless another figure sits between them."""
    owner_end, owner = -1, None
    for label in named:
        for found in re.finditer(rf"(?<!\w){re.escape(label)}(?!\w)", sentence[:figure_start], re.IGNORECASE):
            if found.end() > owner_end:
                owner_end, owner = found.end(), label
    if owner is None or FIGURE.search(sentence, owner_end, figure_start):
        return None
    return owner


def find_unverified(answer: str, question: str, evidence: Evidence) -> list[re.Match]:
    """The figures in the answer that the evidence does not support, in order."""
    suggestions = SUGGESTIONS_HEADING.search(answer)
    suggestions_start = suggestions.start() if suggestions else len(answer)
    labels = evidence.labels
    unverified: list[re.Match] = []

    for start, end in _sentences(answer):
        named: set[str] | None = None
        for match in FIGURE.finditer(answer, start, end):
            if not _needs_check(match, question, suggestions_start):
                continue

            rows = [row for row in evidence.rows if any(_matches(match, value) for value in row.values)]
            if not rows:
                unverified.append(match)
                continue

            if named is None:
                named = _named_in(answer[start:end], labels)
            if named and all(row.labels and not row.labels & named for row in rows):
                unverified.append(match)  # the figure belongs to another product or channel
                continue

            if len(named) > 1:
                owner = _owner_label(answer[start:end], match.start() - start, named)
                if owner and all(row.labels and owner not in row.labels for row in rows):
                    unverified.append(match)  # the figure belongs to the other product named
                    continue

            before = answer[start : match.start()]
            matching = [value for row in rows for value in row.values if _matches(match, value)]
            if GROWTH_BEFORE.search(before) and all(value < 0 for value in matching):
                unverified.append(match)  # said to grow, but the data fell
            elif DECLINE_BEFORE.search(before) and match["percent"] and all(value > 0 for value in matching):
                unverified.append(match)  # said to fall, but the percent change grew

    return unverified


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
    return any(
        _needs_check(match, question, len(text)) and any(_matches(match, value) for value in numbers)
        for match in FIGURE.finditer(text)
    )
