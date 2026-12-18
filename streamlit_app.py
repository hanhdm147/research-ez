"""Research EZ Streamlit entry point.

The Workspace sidebar lists the four steps in order: Scout & Shortlist, Library,
Key Paper Reader, and Refine & Export. Each step expands to its own views. Settings is under System, and the
language switch is at the bottom of the sidebar.

The four-step bar links the workspace pages. The first three steps also offer a
Next step button. The classic tools are embedded through ui/classic_embed.py,
and hidden routes remain registered for direct links.

Run with: streamlit run streamlit_app.py
"""

from pathlib import Path

import streamlit as st

_BRAND = Path(__file__).resolve().parent / "assets" / "brand"
st.set_page_config(page_title="Research EZ", page_icon=str(_BRAND / "favicon32_dark.svg"), layout="wide")

from ui.style import CSS_FILE as BASE_CSS_FILE
from ui.v2.style_v2 import CSS_FILE, CJK_CSS, FONT_IMPORT, active_theme, page_scroll_controls, reader_css
from ui.v2.theme_tokens import css_vars


@st.cache_data(show_spinner=False, max_entries=4)
def _styles(path: Path, mtime_ns: int) -> str:
    return path.read_text(encoding="utf-8") if mtime_ns else ""


def _stylesheet(path: Path) -> str:
    return _styles(path, path.stat().st_mtime_ns if path.is_file() else 0)


from ui.v2.common import (
    LANG_KEY, NAV_KEYS, WORKFLOW, WORKFLOW_ICONS, apply_pending_nav, lang, load_b5_css, load_b7_css, open_view,
    register_pages, t,
)
from ui.v2.i18n import DEFAULT_LANG, LANG_NAMES, LANG_SHORT, ZH

if st.session_state.get(LANG_KEY) not in LANG_NAMES:
    st.session_state[LANG_KEY] = DEFAULT_LANG

st.html(f"<style>{_stylesheet(BASE_CSS_FILE)}</style>")

import core.db as db
from core import library_storage, scout_store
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
# The sidebar is dark in both themes: dark lockup above the menu, the mark alone when it is collapsed.
st.logo(str(_BRAND / "lockup_dark.svg"), size="large", icon_image=str(_BRAND / "mark_dark.svg"))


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


def _matrix_studio():
    from ui.v2 import page_matrix_studio

    page_matrix_studio.render()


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
    "matrix_studio": st.Page(_matrix_studio, title=t("nav_matrix_studio"),
                             icon=WORKFLOW_ICONS["matrix_studio"], url_path="matrix-studio"),
    "litreview": st.Page(_litreview, title=t("nav_litreview"), icon=WORKFLOW_ICONS["litreview"],
                         url_path="litreview", visibility="hidden"),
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
nav = st.navigation(list(pages.values()), position="hidden")
_current = next(key for key, page in pages.items() if page is nav)
register_pages(pages, _current)
_v2_css = _stylesheet(CSS_FILE)
if nav.url_path == "reader":
    _v2_css = reader_css(_v2_css)
st.html(f"<style>{FONT_IMPORT}{css_vars(active_theme())}{_v2_css}"
        f"{CJK_CSS if lang() == ZH else ''}</style>")

# A request to open a page on given views (a deep link from a callback, or the job monitor):
# the views are set here, before any widget of the page exists.
_target = apply_pending_nav()
if _target in pages and pages[_target] is not nav:
    st.switch_page(pages[_target])


# Child ID, translation key, Material icon, destination page, neutral view state.
_SIDEBAR_CHILDREN = {
    "scout": (
        ("scout_idea", "b5_idea", "forum", "scout_idea", {}),
        ("scout_field", "b5_field", "radar", "scout_field", {}),
        ("scout_history", "nav_scout_history", "history", "scout_history", {}),
        ("scout_locked", "sc_nav_locked", "tune", "scout_locked", {}),
    ),
    "scout_library": (
        ("ls_projects", "ls_nav_projects", "folder_open", "scout_library", {"ls_scope": "dashboard"}),
        ("ls_unsorted", "ls_nav_unsorted", "inbox", "scout_library",
         {"ls_scope": "inbox", "ls_tab_target": "documents"}),
        ("ls_snowball", "ls_nav_snowball", "hub", "scout_library", {"ls_tab_target": "snowball"}),
    ),
    "reader": (
        ("rd_read", "rd_nav_read", "article", "reader", {"rm_top_tab": "read"}),
        ("rd_matrix", "rd_nav_matrix", "table_chart", "reader", {"rm_top_tab": "matrix"}),
    ),
}


def _active_child(step):
    state = st.session_state
    if step == "scout":
        return _current
    if step == "scout_library":
        scope = state.get("ls_scope", "dashboard")
        target = state.get("ls_tab_target")
        if target == "snowball":
            return "ls_snowball"
        if scope == "dashboard":
            return "ls_projects"
        if target is None and state.get("ls_tabs") == t("ls_snowball_tab"):
            return "ls_snowball"
        if scope == "inbox":
            return "ls_unsorted"
    if step == "reader":
        return "rd_matrix" if state.get("rm_top_tab") == "matrix" else "rd_read"
    return None


def _sidebar_step(step, active_step, active_child, fresh):
    """Every step keeps the same place in the sidebar: one group with a row and a slot for its sub-links.
    Without it, Streamlit reuses the old sub-links inside the next step's row while the new page is loading."""
    is_open = step == active_step
    suffix = "_active" if is_open else ""
    with st.container(key=f"sb_group_{step}", gap=None):
        with st.container(horizontal=True, vertical_alignment="center", wrap=False, gap=None,
                          key=f"sb_step_row_{step}{suffix}"):
            if st.button(t(NAV_KEYS[step]), key=f"sb_step_{step}", type="tertiary",
                         icon=WORKFLOW_ICONS[step], width="stretch"):
                open_view(step, {"ls_scope": "dashboard"} if step == "scout_library" else None)
            if fresh and step == "scout":
                st.badge(t("b5_start"), color="green")
        slot = st.empty()                      # empty when closed: clears old sub-links at once
        if is_open and step in _SIDEBAR_CHILDREN:
            with slot.container(key=f"sb_children_{step}", gap=None):
                for child, label, icon, page, views in _SIDEBAR_CHILDREN[step]:
                    suffix = "_active" if child == active_child else ""
                    with st.container(key=f"sb_child_{child}{suffix}", gap=None):
                        if st.button(t(label), key=f"sb_go_{child}", type="tertiary",
                                     icon=f":material/{icon}:", width="stretch"):
                            open_view(page, views)


active_step = "scout" if _current.startswith("scout_") and _current != "scout_library" else _current

fresh = not library_storage.list_projects() and not scout_store.list_shortlist() and not any(
    run["status"] == "done" for run in scout_store.list_runs()
)
load_b5_css("scout" if active_step == "scout" else active_step)
load_b7_css()

with st.sidebar:
    with st.container(key="sb_layout", gap=None):
        with st.container(key="sidebar_nav", gap=None):
            st.caption(t("nav_section_workspace"))
            active_child = _active_child(active_step)
            for step in WORKFLOW:
                _sidebar_step(step, active_step, active_child, fresh)
            st.caption(t("nav_section_system"))
            with st.container(key="sb_step_row_settings", gap=None):
                if st.button(t("nav_settings"), key="sb_step_settings", type="tertiary", width="stretch",
                             icon=":material/settings:"):
                    open_view("settings")
        with st.container(key="sb_footer", gap=None):
            job_monitor("sidebar")
            scout_jobs_sidebar()
            st.segmented_control(t("ui_language"), LANG_NAMES, key="v2_lang_pick", on_change=_pick_lang,
                                 label_visibility="collapsed", format_func=LANG_SHORT.__getitem__)

track_page(nav.url_path)   # an open dialog closes when the user goes to another screen
nav.run()
page_scroll_controls(t("scroll_to_top"), t("scroll_to_bottom"))
