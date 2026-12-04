"""Research EZ - one interface for the whole workflow (Workspace + System menu groups).

    streamlit run APP_v2.py          (or the "Research EZ v2.bat" launcher)

Screens (st.navigation, sidebar; four workspace steps since B2 / FB-17):
  Workspace  0 Home              where the library stands + the one next step (deep links)
             1 Papers            list & progress | import PDF | find papers | AI analysis
             2 Fix flags         flagged relationship rows | variables -> constructs
             3 Evidence & gaps   map | gap candidates + gap chat (agent) | TCCM table
             4 Research model    approved gap -> model, evidence per hypothesis, Word / Excel
  System     Settings            API keys & models | scope & preferences
The earlier Review, Normalize, Map and Gaps pages stay as hidden pages (old links work);
ui/v2/common.ALIASES sends go("review") etc. to the screen that holds them now.
The tools of the classic APP.py (upload, find, AI jobs, tables, chat) are drawn inside these
screens by ui/classic_embed.py (one section at a time, nothing copied). APP.py still runs on
its own. A sidebar monitor follows a running AI job from every screen (ui/v2/jobs.py).

All processing comes from core/; UI text is in ui/v2/i18n.py in the same 3 languages as
APP.py. Design and limits: docs/ui_v2.md, docs/ui_unified_plan.md.
"""

import os

import streamlit as st

import core.db as db
from ui.style import apply_style
from ui.v2 import (page_evidence, page_fix, page_gaps, page_gapwork, page_home, page_library, page_model,
                   page_normalize, page_review, page_settings)
from ui.v2.common import LANG_KEY, apply_pending_nav, lang, register_pages, t
from ui.v2.i18n import LANG_NAMES, LANG_SHORT, ZH
from ui.v2.jobs import job_monitor
from ui.v2.progress import collect_stats, strong_gap_count
from ui.v2.style_v2 import apply_v2_style

st.set_page_config(page_title="Research EZ", page_icon="🚀", layout="wide")
db.init_db()   # creates missing tables / columns, like APP.py does
if not st.session_state.get("_auto_rule_done"):   # FB-57: rows saved before the rule changed
    try:
        from core.flags import auto_approve
        auto_approve()
    except Exception:  # noqa: BLE001 - the rule must never stop the app from starting
        pass
    st.session_state["_auto_rule_done"] = True

# ---- interface language: [VI | EN | 繁體] (a segmented control can be clicked off: keep the last choice)
if st.session_state.get(LANG_KEY) not in LANG_NAMES:
    st.session_state[LANG_KEY] = LANG_NAMES[0]


def _pick_lang():
    if st.session_state.get("v2_lang_pick") in LANG_NAMES:
        st.session_state[LANG_KEY] = st.session_state["v2_lang_pick"]


st.session_state["v2_lang_pick"] = st.session_state[LANG_KEY]
apply_style()
apply_v2_style(cjk=lang() == ZH)


@st.cache_data(show_spinner=False, max_entries=8)
def _strong_gaps(db_path: str, mtime: float) -> int:   # mtime: recompute only after a DB change
    try:
        return strong_gap_count()
    except Exception:
        return 0


# ---- to-do counts next to the menu items (only from data that exists today)
stats = collect_stats()
_mtime = os.path.getmtime(db.DB_PATH) if os.path.exists(db.DB_PATH) else 0.0
n_gaps = _strong_gaps(db.DB_PATH, _mtime) if stats["n_tests"] else 0


def _flags() -> int:
    """Rows waiting for a check: the SAME number as the status bar and the Screen 2 view bar (FB-59;
    the menu used to add the open variables, which showed 269 next to a status bar of 256)."""
    return stats["counts"]["flags"]


def _title(key: str, n: int) -> str:
    return f"{t(key)} ({n})" if n else t(key)


pages = {
    "home": st.Page(page_home.render, title=t("nav_home"), icon="🏠", url_path="home", default=True),
    "library": st.Page(page_library.render, title=_title("nav_library", stats["stages"]["no_text"]
                                                         + stats["stages"]["to_analyze"]),
                       icon="📚", url_path="library"),
    "fix": st.Page(page_fix.render, title=_title("nav_fix", _flags()), icon="🧹", url_path="fix"),
    "evidence": st.Page(page_evidence.render, title=_title("nav_evidence", n_gaps), icon="🧭", url_path="evidence"),
    "model": st.Page(page_model.render, title=t("nav_model"), icon="🏗️", url_path="model"),
    # earlier screens: hidden, still reachable by their links (ALIASES route go() to the new ones)
    "review": st.Page(page_review.render, title=t("nav_review"), icon="🔬", url_path="review", visibility="hidden"),
    "normalize": st.Page(page_normalize.render, title=t("nav_normalize"), icon="🔀", url_path="normalize",
                         visibility="hidden"),
    "map": st.Page(page_gaps.render, title=t("nav_map"), icon="🗺️", url_path="map", visibility="hidden"),
    "gaps": st.Page(page_gapwork.render, title=t("nav_gaps"), icon="💡", url_path="gaps", visibility="hidden"),
    "settings": st.Page(page_settings.render, title=t("nav_settings"), icon="⚙️", url_path="settings"),
}
register_pages(pages)
nav = st.navigation({t("nav_section_workspace"): [pages[k] for k in ("home", "library", "fix", "evidence", "model",
                                                                       "review", "normalize", "map", "gaps")],
                     t("nav_section_system"): [pages["settings"]]})

# A request to open a page on given views (a deep link from a callback, or the job monitor):
# the views are set here, before any widget of the page exists.
_target = apply_pending_nav()
if _target in pages and pages[_target] is not nav:
    st.switch_page(pages[_target])

with st.sidebar:
    st.segmented_control(t("ui_language"), LANG_NAMES, key="v2_lang_pick", on_change=_pick_lang,
                         format_func=lambda k: LANG_SHORT[k])
    job_monitor("sidebar")
    st.caption(t("nav_counts_help"))

nav.run()
