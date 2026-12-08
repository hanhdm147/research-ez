"""Isolated tests for the standalone reader's Streamlit interface."""

from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from components import pdf_annotator


def test_pdf_annotator_mounts_without_touching_the_reader_screen():
    app = AppTest.from_string(
        """
import streamlit as st
from components.pdf_annotator import render_pdf_annotator

result = render_pdf_annotator("", [], [], key="reader")
st.write(result is None)
"""
    ).run(timeout=20)

    assert not app.exception
    assert len(app.get("bidi_component")) == 1
    assert app.markdown[0].value == "`True`"


def test_pdf_annotator_forwards_inputs_and_returns_trigger(monkeypatch):
    calls = []
    event = {
        "action": "highlight", "page_num": 2, "column_id": 1,
        "quote_text": "Exact words", "color_hex": "#fef08a",
        "rects": [{"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.04}],
    }

    def mount(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(annotation=event)

    monkeypatch.setattr(pdf_annotator, "_mount", mount)
    columns = [
        {"id": 2, "col_order": 6, "name": "Results", "color_hex": "#cccccc"},
        {"id": 1, "col_order": 5, "name": "Method", "color_hex": "#fef08a"},
    ]
    annotations = [{"kind": "translation", "quote_text": "Exact words", "rects_json": "[]"}]
    focus = {"nonce": "review-1", "page_num": 2, "quote_text": "Exact words"}
    result = pdf_annotator.render_pdf_annotator(
        "cGRm", columns, annotations, labels={"page": "Trang"},
        initial_page=3, focus_request=focus, height=500, key="review",
    )

    assert result == event
    [call] = calls
    assert (call["key"], call["width"], call["height"]) == ("review", "stretch", 500)
    assert callable(call["on_annotation_change"])
    assert call["data"] == {
        "pdf_base64": "cGRm",
        "columns": [columns[1], columns[0]],
        "annotations": annotations,
        "labels": {**pdf_annotator._LABELS, "page": "Trang"},
        "initial_page": 3,
        "focus_request": focus,
    }
