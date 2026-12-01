"""Check that every figure in an answer comes from the agent's own query results."""

import json
import re

# A figure, with optional thousands commas and decimals, plus an optional percent sign.
FIGURE = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(%?)")
PLACEHOLDER = "[unverified]"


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


def _needs_check(number: float, question: str) -> bool:
    """Skip years, months/quarters/list numbers and anything the user typed."""
    if number in extract_numbers(question):
        return False
    return not (2023 <= number <= 2026 or number <= 12)


def _is_grounded(number: float, grounded: list[float]) -> bool:
    # Allow one-decimal and whole-number rounding of a returned value.
    return any(abs(number - value) <= 0.051 or number == round(value) for value in grounded)


def ungrounded_figures(answer: str, question: str, grounded: list[float]) -> list[str]:
    """Figures in the answer that no query returned, in order, without repeats."""
    found: list[str] = []
    for match in FIGURE.finditer(answer):
        number = float(match.group(1).replace(",", ""))
        if (
            _needs_check(number, question)
            and not _is_grounded(number, grounded)
            and match.group(0) not in found
        ):
            found.append(match.group(0))
    return found


def remove_figures(answer: str, question: str, grounded: list[float]) -> str:
    """Replace every unverified figure with a placeholder."""

    def replace(match: re.Match) -> str:
        number = float(match.group(1).replace(",", ""))
        if _needs_check(number, question) and not _is_grounded(number, grounded):
            return PLACEHOLDER
        return match.group(0)

    return FIGURE.sub(replace, answer)
