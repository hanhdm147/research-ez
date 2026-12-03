"""Screen 2 - Fix flags (B2, FB-17): the rows that need a decision | the variables to group.

One screen for the two kinds of fixes: relationship rows (ui/v2/page_review.py: only flagged rows
by default, FB-11) and variables -> constructs (ui/v2/page_normalize.py). Both are drawn here
without their own title (embedded=True); their old pages stay as hidden pages.
"""

from __future__ import annotations

import streamlit as st

from ui.v2 import page_normalize, page_review
from ui.v2.common import page_header, t
from ui.v2.support_ui import low_confidence

VIEWS = ("rows", "variables")


def render() -> None:
    page_header("🧹", "nav_fix", "fix_caption", step=2, help_page="fix")
    if st.session_state.get("v2_fix_view") not in VIEWS:
        st.session_state["v2_fix_view"] = "rows"
    view = st.segmented_control(t("fix_view"), VIEWS, key="v2_fix_view", label_visibility="collapsed",
                                format_func=lambda v: t("fix_view_" + v)) or "rows"
    low_confidence()                     # FB-53: papers whose support label is unsure
    if view == "variables":
        page_normalize.render(embedded=True)
    else:
        page_review.render(embedded=True)
