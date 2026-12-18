"""Screen 5 - Gaps: gap candidates | gap chat (segmented control).

Candidates (ui/v2/page_gaps.view_gaps): the deterministic gaps of core.gaps, ranked, with their
evidence chips; "Pin" makes a gap the anchor of the chat.
Gap chat: the gap-finding agent of the classic ui/classic_tools.py (LangGraph: Gap Cards, critic, A/B/C
ranking, approval with interrupt(), research model), drawn here by ui/classic_embed.py. The
agent run is followed on this view; the sidebar job monitor shows it on every other screen.
"""

from __future__ import annotations

import streamlit as st

from ui.classic_embed import embed_classic
from ui.v2.common import page_header, t
from ui.v2.page_gaps import no_tests_state, view_gaps

VIEWS = ("candidates", "chat")


def render(embedded: bool = False) -> None:
    page_header("💡", "nav_gaps", "gw_caption", step=3, help_page="gaps", embedded=embedded)
    if st.session_state.get("v2_gapwork_view") not in VIEWS:
        st.session_state["v2_gapwork_view"] = "candidates"
    view = st.segmented_control(t("gw_view"), VIEWS, key="v2_gapwork_view", label_visibility="collapsed",
                                format_func=lambda v: t("gw_view_" + v)) or "candidates"
    if view == "chat":
        embed_classic("chat")
        return
    if no_tests_state():
        return
    view_gaps()
