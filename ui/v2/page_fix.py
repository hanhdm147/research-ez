"""Screen 2 - Fix flags (B2, FB-17; one view bar since FB-57): rows to check | spot-check of
auto-approved rows | all rows of a paper | full table | variables to group.

One screen for the two kinds of fixes: relationship rows (ui/v2/page_review.py: only flagged rows
by default, FB-11) and variables -> constructs (ui/v2/page_normalize.py). Both are drawn here
without their own title (embedded=True); their old pages stay as hidden pages.
"""

from __future__ import annotations

import streamlit as st

from ui.v2 import page_normalize, page_review, page_roles
from core.flags import corpus_counts
from ui.v2.common import page_header, t
from ui.v2.support_ui import low_confidence

VIEWS = ("check", "spot", "all", "table", "variables", "roles")   # + roles & aliases (FB-12, step 6)   # FB-57: ONE view bar for the whole screen


def _label(v: str, n_check: int) -> str:
    return t("fix_view_check", n=n_check) if v == "check" else t("fix_view_" + v)


def render() -> None:
    page_header("🧹", "nav_fix", "fix_caption", step=2, help_page="fix")
    if st.session_state.get("v2_fix_view") not in VIEWS:
        st.session_state["v2_fix_view"] = "check"
    try:
        n_check = corpus_counts(with_graph=False)["flags"]
    except Exception:  # noqa: BLE001 - a label count must never break the page
        n_check = 0
    view = st.segmented_control(t("fix_view"), VIEWS, key="v2_fix_view", label_visibility="collapsed",
                                format_func=lambda v: _label(v, n_check)) or "check"
    low_confidence()                     # FB-53: papers whose support label is unsure
    if view == "roles":
        page_roles.render()
    elif view == "variables":
        page_normalize.render(embedded=True)
    else:
        page_review.render(embedded=True, mode=view)
