"""Check that every figure in an answer comes from the agent's own query results."""

import json
import re

# A figure, with optional thousands commas and decimals, plus an optional percent sign.
FIGURE = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(%?)")
PLACEHOLDER = "[unverified]"
# "September 2026", "Sep 30, 2026", "Q3 2026" and "FY2027" end right before a year.
MONTH_NAME = r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DAY_BEFORE = re.compile(MONTH_NAME + r"\s*$", re.IGNORECASE)
YEAR_BEFORE = re.compile(
    r"(?:" + MONTH_NAME + r"|\bQ[1-4]|\bFY)\s*(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?$",
    re.IGNORECASE,
)
ISO_DATE_SUFFIX = re.compile(r"-\d{2}")


def extract_numbers(text: str) -> list[float]:
    return [float(match.group(1).replace(",", "")) for match in FIGURE.finditer(text)]


def grounded_numbers(messages: list) -> list[float]:
    """Numbers in the rows returned by successful run_sql calls."""
    numbers: list[float] = []
    for message in messages:
        if message.type != "tool":
            continue
        try:
            payload = json.loads(message.content)
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        for row in payload.get("rows", []):
            numbers.extend(extract_numbers(" ".join(str(value) for value in row.values())))
    return numbers


def _is_calendar_number(match: re.Match) -> bool:
    """A year ("September 2026", "2026-09-01") or a day of the month ("Sep 30")."""
    digits = match.group(1)
    if not digits.isdigit():
        return False
    before = match.string[: match.start()]
    after = match.string[match.end() :]
    if len(digits) == 4:
        return bool(YEAR_BEFORE.search(before) or ISO_DATE_SUFFIX.match(after))
    return len(digits) <= 2 and 1 <= int(digits) <= 31 and bool(DAY_BEFORE.search(before))


def _needs_check(match: re.Match, question: str) -> bool:
    """Skip years, small counts (months, quarters, list numbers) and anything the user typed.

    A small number is still checked when it is a decimal or a percentage, because
    prices, stock rates and attainment figures are often below 12.
    """
    number = float(match.group(1).replace(",", ""))
    if number in extract_numbers(question) or _is_calendar_number(match):
        return False
    is_measure = "." in match.group(1) or match.group(2) == "%"
    return number > 12 or is_measure


def _is_grounded(number: float, grounded: list[float]) -> bool:
    # Allow one-decimal and whole-number rounding of a returned value.
    return any(abs(number - value) <= 0.051 or number == round(value) for value in grounded)


def ungrounded_figures(answer: str, question: str, grounded: list[float]) -> list[str]:
    """Figures in the answer that no query returned, in order, without repeats."""
    found: list[str] = []
    for match in FIGURE.finditer(answer):
        number = float(match.group(1).replace(",", ""))
        if (
            _needs_check(match, question)
            and not _is_grounded(number, grounded)
            and match.group(0) not in found
        ):
            found.append(match.group(0))
    return found


def remove_figures(answer: str, question: str, grounded: list[float]) -> str:
    """Replace every unverified figure with a placeholder."""

    def replace(match: re.Match) -> str:
        number = float(match.group(1).replace(",", ""))
        
        if _needs_check(match, question) and not _is_grounded(number, grounded):
            return PLACEHOLDER
        
        return match.group(0)

    return FIGURE.sub(replace, answer)


def uses_figures_from(text: str, question: str, numbers: list[float]) -> bool:
    """True when text has a checked figure that one query's rows contain."""
    return any(
        _needs_check(match, question) and _is_grounded(float(match.group(1).replace(",", "")), numbers)
        for match in FIGURE.finditer(text)
    )
