"""Screen 3 - Normalize constructs: construct groups | full table and AI tools (segmented control).

Groups (ui/v2/page_extract.py): constructs with their raw variables; confirm or reopen a group.
Table: the Normalize tab of the classic APP.py (AI construct suggestions, the editable variable
table, the dictionary, construct families), drawn here by ui/classic_embed.py. AI jobs started
there are followed on this view; the sidebar job monitor shows them on every other screen.
"""

from __future__ import annotations

import streamlit as st

from ui.classic_embed import embed_classic
from ui.v2.common import page_header, t
from ui.v2.page_extract import view_normalize

VIEWS = ("groups", "table")


def render() -> None:
    page_header("🔀", "nav_normalize", "nm_caption", step=3)
    if st.session_state.get("v2_norm_view") not in VIEWS:
        st.session_state["v2_norm_view"] = "groups"
    view = st.segmented_control(t("nm_view"), VIEWS, key="v2_norm_view", label_visibility="collapsed",
                                format_func=lambda v: t("nm_view_" + v)) or "groups"
    if view == "table":
        embed_classic("normalize")
    else:
        view_normalize()
