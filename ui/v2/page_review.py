"""Screen 2 - Review relationships: focus view | full table (segmented control).

Focus (ui/v2/page_extract.py): one paper at a time, its research model, the list of rows and the
evidence card of the selected row with "Approve & next".
Table: the review table of the classic ui/classic_tools.py (edit every value, re-check quotes, quote viewer),
drawn inside this screen by ui/classic_embed.py, so nothing is copied.
"""

from __future__ import annotations

import streamlit as st

import core.db as db
from ui.classic_embed import embed_classic
from ui.v2.common import empty_state, go, page_header, t
from ui.v2.page_extract import view_review
from ui.v2.progress import paper_rows

VIEWS = ("focus", "table")
MODES = ("check", "spot", "all", "table")


def render(embedded: bool = False, mode: str = "") -> None:
    """embedded (Screen 2): the view bar of page_fix gives the mode; alone: its own focus | table bar."""
    page_header("🔬", "nav_review", "rv_caption", step=2, help_page="review", embedded=embedded)
    if mode not in MODES:
        if st.session_state.get("v2_review_view") not in VIEWS:
            st.session_state["v2_review_view"] = "focus"
        view = st.segmented_control(t("rv_view"), VIEWS, key="v2_review_view", label_visibility="collapsed",
                                    format_func=lambda v: t("rv_view_" + v)) or "focus"
        mode = "table" if view == "table" else "all"     # the old page: every row of a paper
    if mode == "table":
        embed_classic("review")
        return
    rows = paper_rows(db.list_papers(), db.list_relationships())
    if not any(r["n_rels"] for r in rows):
        empty_state("🧪", "ex_no_rels_title", "ex_no_rels_body",
                    [("ex_btn_go_library", lambda: go("library"), "ex_empty_lib")])
        return
    view_review(rows, mode)
