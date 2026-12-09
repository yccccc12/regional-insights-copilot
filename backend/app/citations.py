"""Tag each answer line with the queries that returned its figures, as [1], [2]."""

import re

from app.verify import uses_figures_from

MARKER = re.compile(r"\s*\[\d{1,2}\]")


def strip_citations(text: str) -> str:
    """Remove the markers, so earlier answers can be sent back to the model as plain text."""
    return MARKER.sub("", text)


def add_citations(answer: str, question: str, query_numbers: list[list[float]]) -> str:
    """Append [n] to every line whose figures appear in the rows of query n (1-based)."""
    lines = []
    for line in answer.split("\n"):
        cited = [
            number
            for number, numbers in enumerate(query_numbers, start=1)
            if uses_figures_from(line, question, numbers)
        ]
        lines.append(line + " " + "".join(f"[{number}]" for number in cited) if cited else line)
    return "\n".join(lines)
