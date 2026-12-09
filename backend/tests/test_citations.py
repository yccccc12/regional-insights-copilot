from app.agent import HistoryTurn, first_message
from app.citations import add_citations, strip_citations

QUESTION = "How did Pepsi do in September 2026?"
UNITS = [6500.0, 8000.0]
PRICE = [1.25, 1.4]


def test_line_is_tagged_with_the_query_that_returned_its_figure():
    answer = "**Observations**\n- Pepsi sold 6,500 units.\n- Net price fell to 1.25."

    assert add_citations(answer, QUESTION, [UNITS, PRICE]) == (
        "**Observations**\n- Pepsi sold 6,500 units. [1]\n- Net price fell to 1.25. [2]"
    )


def test_line_using_figures_from_two_queries_cites_both():
    cited = add_citations("Sold 6,500 units at 1.25.", QUESTION, [UNITS, PRICE])

    assert cited == "Sold 6,500 units at 1.25. [1][2]"


def test_lines_without_checked_figures_are_left_alone():
    answer = "**Next steps**\n- Check stock in 3 outlets in September 2026."

    assert add_citations(answer, QUESTION, [UNITS]) == answer


def test_figure_the_user_typed_is_not_cited():
    assert add_citations("You asked about 6500.", "Why 6500?", [UNITS]) == "You asked about 6500."


def test_strip_citations_restores_the_plain_answer():
    assert strip_citations("- Sold 6,500 units. [1][2]\n- Fell. [3]") == "- Sold 6,500 units.\n- Fell."


def test_earlier_answers_are_sent_back_without_markers():
    history = [HistoryTurn(question="Pepsi?", answer="Sold 6,500 units. [1]")]

    content = first_message("and August?", history)["content"]

    assert "Sold 6,500 units." in content
    assert "[1]" not in content
