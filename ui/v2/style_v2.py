"""Inject ui/v2/style_v2.css (look only, no text) - same pattern as ui/style.py.

The CSS uses var(--rez-*) colours; css_vars() of ui/v2/theme_tokens.py defines them for the
theme that is active in the browser (st.context.theme.type: "light" or "dark"), so one CSS file
serves both themes ("Spark" FB-91, docs/specs/ui-spark.md).

cjk=True (Traditional Chinese interface) adds a taller line height, so the thick strokes of
CJK characters do not touch button borders (label-budget rules, docs/ui_v2.md).
"""

from __future__ import annotations

from pathlib import Path

from ui.style import load_css, style_block
from ui.v2.theme_tokens import css_vars

CSS_FILE = Path(__file__).resolve().parent / "style_v2.css"
# FB-91 "Spark", fonts chosen by Han: Oswald for headings and numbers, Be Vietnam Pro for text (free stand-in for
# Spotify Mix UI, which is not openly licensed); both have a Vietnamese subset on Google Fonts. Noto Sans TC covers
# Traditional Chinese. An @import must be the first rule of the style block. Without internet the request fails quietly
# and the font stack in style_v2.css falls back to Segoe UI / Microsoft JhengHei.
FONT_IMPORT = ('@import url("https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700'
               '&family=Be+Vietnam+Pro:wght@400;500;600;700'
               '&family=Noto+Sans+TC:wght@400;500;700&display=swap");\n')
CJK_CSS = """
[data-testid="stMainBlockContainer"] p, [data-testid="stMainBlockContainer"] li,
[data-testid="stSidebar"] p, button p, [data-testid="stDataFrame"] { line-height: 1.65; }
"""


def v2_css(cjk: bool = False, theme_type: str | None = None) -> str:
    return FONT_IMPORT + css_vars(theme_type) + load_css(str(CSS_FILE)) + (CJK_CSS if cjk else "")


def active_theme() -> str | None:
    """'light' / 'dark' as the browser reports it; None outside a running app."""
    try:
        import streamlit as st

        return st.context.theme.type
    except Exception:  # noqa: BLE001 - bare mode / AppTest without a theme
        return None


def apply_v2_style(cjk: bool = False) -> None:
    import streamlit as st

    block = style_block(v2_css(cjk, active_theme()))
    if block:
        st.html(block)
