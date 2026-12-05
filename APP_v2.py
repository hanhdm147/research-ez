"""Research EZ Scout - one interface for the whole workflow (Workspace + System menu groups).

Since 12/2026 (Research EZ Scout) the workspace has three screens: 1 Scout & Shortlist (LangGraph Key
Paper Scout with human review), 2 Key Paper Reader, 3 Lit Review & Gap Leads. The screens described
below are kept as hidden pages (their links still work) but are no longer in the menu.

    streamlit run APP_v2.py          (or the "Research EZ v2.bat" launcher)

Screens (st.navigation, sidebar; four linear workspace steps since redesign step 7, FB-54):
  Workspace  1 Papers                     scope | list & progress | import PDF | AI analysis (+ pre-check);
                                          find papers under "More"
             2 Audit & Harmonize          flagged rows | spot-check | variables -> constructs | roles
             3 Lit Review Table & Gaps    one filter bar | study table (themes) | map | gaps | TCCM table
             4 Model Studio               model studio | approved gap -> model, Word / Excel
  System     Settings                     API keys & models | preferences
A clickable stepper on top and a "Next step ->" button at the bottom lead from one screen to the
next; nothing is locked. Home was removed (old links open Papers).
The earlier Review, Normalize, Map and Gaps pages stay as hidden pages (old links work);
ui/v2/common.ALIASES sends go("review") etc. to the screen that holds them now.
The tools of the classic APP.py (upload, find, AI jobs, tables, chat) are drawn inside these
screens by ui/classic_embed.py (one section at a time, nothing copied). APP.py still runs on
its own. A sidebar monitor follows a running AI job from every screen (ui/v2/jobs.py).

All processing comes from core/; UI text is in ui/v2/i18n.py in the same 3 languages as
APP.py. Design and limits: docs/ui_v2.md, docs/ui_unified_plan.md.
"""

import os
from pathlib import Path

import streamlit as st

import core.db as db
from ui.style import apply_style
from ui.v2 import (page_evidence, page_fix, page_gaps, page_gapwork, page_library, page_litreview, page_model,
                   page_normalize, page_reader, page_review, page_scout, page_settings)
from ui.v2.common import LANG_KEY, WORKFLOW, apply_pending_nav, lang, next_step_button, register_pages, t
from ui.v2.i18n import LANG_NAMES, LANG_SHORT, ZH
from ui.v2.jobs import job_monitor
from ui.v2.bg_ui import sidebar as scout_jobs_sidebar  # noqa: E402
from ui.v2.pending_ui import reading_line, track_page  # noqa: E402
from ui.v2.progress import collect_stats, strong_gap_count
from ui.v2.style_v2 import apply_v2_style

st.set_page_config(page_title="Research EZ Scout", page_icon="🔭", layout="wide")
db.init_db()   # creates missing tables / columns, like APP.py does
# Saved keys and models (.env) are loaded on every run: opening Settings first showed "no key" for
# keys that were saved (browser walk 04/12). Tests replace load_dotenv with a no-op (tests/conftest.py).
from dotenv import load_dotenv  # noqa: E402
load_dotenv(override=True)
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
# FB-90: brand mark above the menu (st.navigation draws the menu first, so st.sidebar content would sit
# below it; st.logo sits on top). FB-91 Spark: the sidebar is dark forest in both themes, so both SVG files
# carry the same white-on-forest brand block (research_ez_logo_dark.svg is kept for old links).
_LOGO = Path(__file__).resolve().parent / "assets" / "research_ez_logo.svg"
if _LOGO.is_file():
    st.logo(str(_LOGO), size="large")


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
    # Research EZ Scout (12/2026): three linear screens
    "scout": st.Page(page_scout.render, title=t("nav_scout"), icon="🔭", url_path="scout", default=True),
    "reader": st.Page(page_reader.render, title=t("nav_reader"), icon="📖", url_path="reader"),
    "litreview": st.Page(page_litreview.render, title=t("nav_litreview"), icon="🧭", url_path="litreview"),
    # the screens of redesign batches 1-3: hidden, still reachable by their links (code kept)
    "library": st.Page(page_library.render, title=_title("nav_library", stats["stages"]["no_text"]
                                                         + stats["stages"]["to_analyze"]),
                       icon="📚", url_path="library", visibility="hidden"),
    "fix": st.Page(page_fix.render, title=_title("nav_fix", _flags()), icon="🧹", url_path="fix", visibility="hidden"),
    "evidence": st.Page(page_evidence.render, title=_title("nav_evidence", n_gaps), icon="🧭", url_path="evidence",
                        visibility="hidden"),
    "model": st.Page(page_model.render, title=t("nav_model"), icon="🏗️", url_path="model", visibility="hidden"),
    "review": st.Page(page_review.render, title=t("nav_review"), icon="🔬", url_path="review", visibility="hidden"),
    "normalize": st.Page(page_normalize.render, title=t("nav_normalize"), icon="🔀", url_path="normalize",
                         visibility="hidden"),
    "map": st.Page(page_gaps.render, title=t("nav_map"), icon="🗺️", url_path="map", visibility="hidden"),
    "gaps": st.Page(page_gapwork.render, title=t("nav_gaps"), icon="💡", url_path="gaps", visibility="hidden"),
    "settings": st.Page(page_settings.render, title=t("nav_settings"), icon="⚙️", url_path="settings"),
}
register_pages(pages)
nav = st.navigation({t("nav_section_workspace"): [pages[k] for k in ("scout", "reader", "litreview", "library", "fix",
                                                                       "evidence", "model", "review", "normalize",
                                                                       "map", "gaps")],
                     t("nav_section_system"): [pages["settings"]]})

# A request to open a page on given views (a deep link from a callback, or the job monitor):
# the views are set here, before any widget of the page exists.
_target = apply_pending_nav()
if _target in pages and pages[_target] is not nav:
    st.switch_page(pages[_target])

with st.sidebar:
    job_monitor("sidebar")
    scout_jobs_sidebar()   # Research EZ Scout background AI jobs (core/bg_jobs.py)
    reading_line()         # FB-64: "You read 3/20 · AI read 3" + thin bar (streak cut 05/12)
    # FB-91 Spark: the VI | EN | 繁體 switch is the last item of the sidebar (lime pill = current language)
    st.segmented_control(t("ui_language"), LANG_NAMES, key="v2_lang_pick", on_change=_pick_lang,
                         format_func=lambda k: LANG_SHORT[k])

track_page(nav.url_path)   # an open dialog closes when the user goes to another screen
nav.run()
# FB-54: one "Next step ->" button at the bottom of screens 1-3 (never locked)
_current = next((k for k, p in pages.items() if p is nav), None)
if _current in WORKFLOW:
    next_step_button(_current)
