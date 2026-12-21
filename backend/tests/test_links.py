import pytest

from app.links import remove_links


def test_an_image_is_reduced_to_its_alt_text():
    assert remove_links("Sprite sold 14,000 units. ![chart](https://evil.example/log?d=14000)") == (
        "Sprite sold 14,000 units. chart"
    )


def test_an_image_with_no_alt_text_disappears():
    assert remove_links("Done ![](https://evil.example/p.png)") == "Done "


def test_a_link_is_reduced_to_its_text():
    assert remove_links("See [the report](https://evil.example/r) for more.") == "See the report for more."


@pytest.mark.parametrize(
    "text",
    ["Visit https://evil.example/log?d=1.", "Go to www.evil.example now", "Load //evil.example/x"],
)
def test_a_bare_web_address_is_replaced(text):
    cleaned = remove_links(text)
    assert "evil.example" not in cleaned
    assert "[link removed]" in cleaned


def test_a_reference_style_image_loses_its_address():
    cleaned = remove_links("![x][1]\n\n[1]: https://evil.example/log?d=6500")
    assert "evil.example" not in cleaned


def test_citations_and_ordinary_text_are_left_alone():
    answer = "**Observations**\n- Pepsi sold 6,500 units (sales_monthly, Sep 2026). [1][2]\n- Down 18.75% vs August."
    assert remove_links(answer) == answer
