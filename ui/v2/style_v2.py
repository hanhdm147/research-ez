"""Inject ui/v2/style_v2.css (look only, no text) - same pattern as ui/style.py.

cjk=True (Traditional Chinese interface) adds a taller line height, so the thick strokes of
CJK characters do not touch button borders (label-budget rules, docs/ui_v2.md).
"""

from __future__ import annotations

from pathlib import Path

from ui.style import load_css, style_block

CSS_FILE = Path(__file__).resolve().parent / "style_v2.css"
CJK_CSS = """
[data-testid="stMainBlockContainer"] p, [data-testid="stMainBlockContainer"] li,
[data-testid="stSidebar"] p, button p, [data-testid="stDataFrame"] { line-height: 1.65; }
"""


def v2_css(cjk: bool = False) -> str:
    return load_css(str(CSS_FILE)) + (CJK_CSS if cjk else "")


def apply_v2_style(cjk: bool = False) -> None:
    import streamlit as st

    block = style_block(v2_css(cjk))
    if block:
        st.html(block)
