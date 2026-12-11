"""Batch R2: text selected in a PDF is cleaned before it goes into a matrix cell."""

import pytest

from core.pdf_text_clean import clean_quote, merge_cell_text, page_markers, remove_from_cell


@pytest.mark.parametrize(("raw", "expected"), [
    ("perfec-\ntionism", "perfectionism"),
    ("perfec-\r\n  tionism at\nwork", "perfectionism at work"),
    ("human-\nAI collaboration", "human-AI collaboration"),
    ("COVID-\n19 cohort", "COVID-19 cohort"),
    ("a  well-known effect\n(N = 412)", "a well-known effect (N = 412)"),
    ("algo­rithm aversion", "algorithm aversion"),
    ("pre- and post-test", "pre- and post-test"),
    ("2019 -\n2021", "2019 - 2021"),
    ("", ""),
])
def test_clean_quote(raw, expected):
    assert clean_quote(raw) == expected


def test_merge_keeps_one_marker_per_page():
    cell = merge_cell_text("", "First quote", 3)
    assert cell == "First quote (p.3)"
    cell = merge_cell_text(cell, "Second quote", 3)
    assert cell == "First quote • Second quote (p.3)"
    cell = merge_cell_text(cell, "Third quote (p.5)", 5)
    assert cell == "First quote • Second quote (p.3)\nThird quote (p.5)"
    assert merge_cell_text(cell, "First quote", 3) == cell          # the same quote is not added twice
    assert cell.count("(p.3)") == 1
    assert page_markers(cell) == [3, 5]
    assert merge_cell_text("typed by hand", "Quote", 2) == "typed by hand\nQuote (p.2)"


def test_remove_one_quote_with_its_note():
    cell = "First quote — my note • Second quote (p.3)\nThird (p.5)"
    assert remove_from_cell(cell, "First quote", 3) == "Second quote (p.3)\nThird (p.5)"
    assert remove_from_cell(cell, "Third", 5) == "First quote — my note • Second quote (p.3)"
    assert remove_from_cell("Third (p.5)", "Third", 5) == ""
    assert remove_from_cell("rewritten by hand (p.5)", "Third", 5) == "rewritten by hand (p.5)"
