"""Research EZ Scout - one interface for the whole workflow (Workspace + System menu groups).

The workspace follows four steps: Scout & Shortlist, Library, Key Paper Reader, and Lit Review & Gaps.
Older screens remain reachable by their links.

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

from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Research EZ Scout", page_icon=":material/travel_explore:", layout="wide")

from ui.style import CSS_FILE as BASE_CSS_FILE
from ui.v2.style_v2 import CSS_FILE, CJK_CSS, FONT_IMPORT, active_theme, page_scroll_controls
from ui.v2.theme_tokens import css_vars


@st.cache_data(show_spinner=False, max_entries=4)
def _styles(path: Path, mtime_ns: int) -> str:
    return path.read_text(encoding="utf-8") if mtime_ns else ""


def _stylesheet(path: Path) -> str:
    return _styles(path, path.stat().st_mtime_ns if path.is_file() else 0)


from ui.v2.common import (
    LANG_KEY, WORKFLOW, WORKFLOW_ICONS, apply_pending_nav, lang, next_step_button, register_pages, t,
)
from ui.v2.i18n import LANG_NAMES, LANG_SHORT, ZH

if st.session_state.get(LANG_KEY) not in LANG_NAMES:
    st.session_state[LANG_KEY] = LANG_NAMES[0]

st.html(f"<style>{_stylesheet(BASE_CSS_FILE)}</style>")
st.html(f"<style>{FONT_IMPORT}{css_vars(active_theme())}{_stylesheet(CSS_FILE)}"
        f"{CJK_CSS if lang() == ZH else ''}</style>")

import core.db as db
from ui.v2.jobs import job_monitor
from ui.v2.bg_ui import sidebar as scout_jobs_sidebar
from ui.v2.pending_ui import track_page

if st.session_state.get("_v2_initialized_db") != db.DB_PATH:
    db.init_db()
    st.session_state["_v2_initialized_db"] = db.DB_PATH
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
def _pick_lang():
    if st.session_state.get("v2_lang_pick") in LANG_NAMES:
        st.session_state[LANG_KEY] = st.session_state["v2_lang_pick"]


st.session_state["v2_lang_pick"] = st.session_state[LANG_KEY]
# The sidebar is dark in both themes, so use the white-on-forest brand mark above the menu.
_LOGO = Path(__file__).resolve().parent / "assets" / "research_ez_logo.svg"
if _LOGO.is_file():
    st.logo(str(_LOGO), size="large")


def _scout():
    from ui.v2 import page_scout

    page_scout.render()


def _history():
    from ui.v2 import page_scout

    page_scout.render_history()


def _scout_idea():
    from ui.v2 import page_scout

    page_scout.render_idea()


def _scout_field():
    from ui.v2 import page_scout

    page_scout.render_field()


def _scout_locked():
    from ui.v2 import page_scout

    page_scout.render_locked()


def _reader():
    from ui.v2 import page_reader

    page_reader.render()


def _litreview():
    from ui.v2 import page_litreview

    page_litreview.render()


def _scout_library():
    from ui.v2 import page_scout_library

    page_scout_library.render()      # the page draws its own step bar (dashboard header or above the project)


def _library():
    from ui.v2 import page_library

    page_library.render()


def _fix():
    from ui.v2 import page_fix

    page_fix.render()


def _evidence():
    from ui.v2 import page_evidence

    page_evidence.render()


def _model():
    from ui.v2 import page_model

    page_model.render()


def _review():
    from ui.v2 import page_review

    page_review.render()


def _normalize():
    from ui.v2 import page_normalize

    page_normalize.render()


def _gaps():
    from ui.v2 import page_gaps

    page_gaps.render()


def _gapwork():
    from ui.v2 import page_gapwork

    page_gapwork.render()


def _settings():
    from ui.v2 import page_settings

    page_settings.render()


pages = {
    # Workflow screens and Scout subpages (available for switching and reload).
    "scout": st.Page(_scout, title=t("nav_scout"), icon=WORKFLOW_ICONS["scout"], url_path="scout", default=True),
    "scout_history": st.Page(_history, title=t("nav_scout_history"), icon=":material/history:",
                             url_path="scout-history"),
    "scout_idea": st.Page(_scout_idea, title=t("sc_hub_idea"), url_path="scout-idea", icon=":material/forum:"),
    "scout_field": st.Page(_scout_field, title=t("sc_hub_field_search"), url_path="scout-field", icon=":material/radar:"),
    "scout_locked": st.Page(_scout_locked, title=t("sc_hub_locked"), url_path="scout-locked", icon=":material/lock:"),
    "scout_library": st.Page(_scout_library, title=t("nav_scout_library"),
                             icon=WORKFLOW_ICONS["scout_library"], url_path="scout-library"),
    "reader": st.Page(_reader, title=t("nav_reader"), icon=WORKFLOW_ICONS["reader"], url_path="reader"),
    "litreview": st.Page(_litreview, title=t("nav_litreview"), icon=WORKFLOW_ICONS["litreview"], url_path="litreview"),
    # the screens of redesign batches 1-3: hidden, still reachable by their links (code kept)
    "library": st.Page(_library, title=t("nav_library"),
                       icon=":material/library_books:", url_path="library", visibility="hidden"),
    "fix": st.Page(_fix, title=t("nav_fix"), icon=":material/cleaning_services:", url_path="fix", visibility="hidden"),
    "evidence": st.Page(_evidence, title=t("nav_evidence"), icon=":material/explore:", url_path="evidence",
                        visibility="hidden"),
    "model": st.Page(_model, title=t("nav_model"), icon=":material/architecture:", url_path="model", visibility="hidden"),
    "review": st.Page(_review, title=t("nav_review"), icon=":material/science:", url_path="review", visibility="hidden"),
    "normalize": st.Page(_normalize, title=t("nav_normalize"), icon=":material/swap_horiz:", url_path="normalize",
                         visibility="hidden"),
    "map": st.Page(_gaps, title=t("nav_map"), icon=":material/map:", url_path="map", visibility="hidden"),
    "gaps": st.Page(_gapwork, title=t("nav_gaps"), icon=":material/lightbulb:", url_path="gaps", visibility="hidden"),
    "settings": st.Page(_settings, title=t("nav_settings"), icon=":material/settings:", url_path="settings"),
}
register_pages(pages)
nav = st.navigation(list(pages.values()), position="hidden")

# A request to open a page on given views (a deep link from a callback, or the job monitor):
# the views are set here, before any widget of the page exists.
_target = apply_pending_nav()
if _target in pages and pages[_target] is not nav:
    st.switch_page(pages[_target])


def _sidebar_link(page):
    with st.container(key=f"sidebar_link_{page.url_path or 'scout'}{'_active' if page is nav else ''}", gap=None):
        st.page_link(page, width="stretch")


with st.sidebar:
    scout_children = tuple(pages[key] for key in ("scout_idea", "scout_field", "scout_history", "scout_locked"))
    if nav in scout_children and st.session_state.get("_nav_last_path") != nav.url_path:
        st.session_state["scout_nav_open"] = True
    st.session_state["_nav_last_path"] = nav.url_path
    scout_nav_open = st.session_state.get("scout_nav_open", True)
    with st.container(key="sidebar_nav", gap=None):
        st.caption(t("nav_section_workspace"))
        with st.container(horizontal=True, vertical_alignment="center", gap=None, key="scout_nav_row"):
            _sidebar_link(pages["scout"])
            if st.button("▾" if scout_nav_open else "▸", key="scout_nav_toggle", type="tertiary",
                         help=t("sc_nav_collapse" if scout_nav_open else "sc_nav_expand")):
                st.session_state["scout_nav_open"] = not scout_nav_open
                st.rerun()
        if scout_nav_open:
            with st.container(key="scout_nav_children", gap=None):
                for page in scout_children:
                    _sidebar_link(page)
        for key in WORKFLOW[1:]:
            _sidebar_link(pages[key])
        st.caption(t("nav_section_system"))
        _sidebar_link(pages["settings"])
    job_monitor("sidebar")
    scout_jobs_sidebar()   # Research EZ Scout background AI jobs (core/bg_jobs.py)
    # FB-91 Spark: the VI | EN | 繁體 switch is the last item of the sidebar (lime pill = current language)
    st.segmented_control(t("ui_language"), LANG_NAMES, key="v2_lang_pick", on_change=_pick_lang,
                         format_func=lambda k: LANG_SHORT[k])

track_page(nav.url_path)   # an open dialog closes when the user goes to another screen
nav.run()
# FB-54: one "Next step ->" button at the bottom of screens 1-3 (never locked)
_current = next((k for k, p in pages.items() if p is nav), None)
if _current in WORKFLOW:
    next_step_button(_current)

page_scroll_controls(t("scroll_to_top"), t("scroll_to_bottom"))
