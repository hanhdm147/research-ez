"""Inject ui/style.css into the Streamlit page.

Wiring in ui/classic_tools.py (one line, right after st.set_page_config(...)):

    from ui.style import apply_style; apply_style()

The CSS only changes the look (spacing, tabs, buttons, cards). It contains no text,
so the three UI languages are not affected. If the file is missing, nothing happens.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

CSS_FILE = Path(__file__).resolve().parent / "style.css"


@lru_cache(maxsize=1)
def load_css(path: str = str(CSS_FILE)) -> str:
    """Return the CSS text ("" if the file does not exist). Cached: read once per server process."""
    file = Path(path)
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def style_block(css: str) -> str:
    """Wrap CSS in a <style> tag ("" when there is no CSS)."""
    return f"<style>\n{css}\n</style>" if css.strip() else ""


def apply_style() -> None:
    """Add the Research EZ stylesheet to the current page (call once per script run)."""
    import streamlit as st  # imported here so this module can be tested without a running app

    block = style_block(load_css())
    if block:
        st.html(block)
