"""Shared helpers of the new interface: language, translation, navigation between pages.

The pages are registered by APP_v2.py on every run (register_pages), so a page can send the
user to another one with go("gaps") without importing APP_v2.py. open_tool("chat") opens the
screen and view that holds a tool of the classic APP.py (TOOL_ROUTES).
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

import streamlit as st

from ui.v2.i18n import DEFAULT_LANG, LANG_NAMES, translate

LANG_KEY = "v2_lang"
_PAGES: Dict[str, object] = {}

# Where each tool of the classic APP.py lives in the unified interface: (page, view key, view).
# The view key is the st.segmented_control of that page.
TOOL_ROUTES = {
    "ingest": ("library", "v2_lib_view", "import"),
    "find": ("library", "v2_lib_view", "find"),
    "analyze": ("library", "v2_lib_view", "analyze"),
    "review": ("review", "v2_review_view", "table"),
    "normalize": ("normalize", "v2_norm_view", "table"),
    "graph": ("map", "v2_gaps_view", "explore"),
    "chat": ("gaps", "v2_gapwork_view", "chat"),
}
PENDING_KEY = "_pending_nav"
STEPS = 5   # Library, Review, Normalize, Map, Gaps (shown as "Step n/5")


def lang() -> str:
    value = st.session_state.get(LANG_KEY)
    return value if value in LANG_NAMES else DEFAULT_LANG


def t(key: str, **params) -> str:
    """Translated UI text of `key` in the current language (see ui/v2/i18n.py)."""
    return translate(lang(), key, **params)


def register_pages(pages: Dict[str, object]) -> None:
    _PAGES.clear()
    _PAGES.update(pages)


def go(name: str) -> None:
    """Switch to a registered page (no-op when it is not registered, e.g. in a unit test)."""
    page = _PAGES.get(name)
    if page is not None:
        st.switch_page(page)


def open_view(page: str, views: Optional[Dict[str, str]] = None) -> None:
    """Open a page on given segmented-control views. The views are applied by apply_pending_nav()
    at the top of the next run, before any widget exists (a drawn widget's key cannot be set)."""
    st.session_state[PENDING_KEY] = {"page": page, "views": dict(views or {})}
    page_obj = _PAGES.get(page)
    if page_obj is not None:
        st.switch_page(page_obj)


def open_tool(tool: str) -> None:
    """Open the screen and view that holds a tool (see TOOL_ROUTES)."""
    page, key, view = TOOL_ROUTES.get(tool, TOOL_ROUTES["ingest"])
    open_view(page, {key: view})


def apply_pending_nav() -> Optional[str]:
    """Called by APP_v2.py before the pages run: sets the requested views and returns the page
    to switch to when the request came from a callback (which cannot switch pages itself)."""
    req = st.session_state.pop(PENDING_KEY, None)
    if not req:
        return None
    for key, value in (req.get("views") or {}).items():
        st.session_state[key] = value
    return req.get("page")


def page_header(icon: str, title_key: str, caption_key: str, step: Optional[int] = None,
                help_page: Optional[str] = None) -> None:
    """Step badge, title (with a "?" that explains the whole page: text key help_page_<help_page>), caption."""
    if step is not None:
        st.caption(t("step_badge", n=step, total=STEPS))
    if help_page:
        c1, c2 = st.columns([0.93, 0.07], vertical_alignment="center")
        c1.title(f"{icon} {t(title_key)}")
        with c2:
            help_tip("help_page_" + help_page, "page_" + help_page)
    else:
        st.title(f"{icon} {t(title_key)}")
    st.caption(t(caption_key))


def empty_state(icon: str, title_key: str, body_key: str,
                actions: Sequence[Tuple[str, Callable[[], None], str]] = (), **params) -> None:
    """A guided empty state: what is missing, why it matters, and buttons to fix it.
    actions = [(label key, callback, widget key)]; the first action is the primary one."""
    with st.container(border=True, key=f"empty_{title_key}"):
        st.markdown(f"### {icon} {t(title_key, **params)}")
        st.markdown(t(body_key, **params))
        if actions:
            cols = st.columns(len(actions))
            for i, (label_key, callback, key) in enumerate(actions):
                # called in the script, not as on_click: st.switch_page does not work in callbacks
                if cols[i].button(t(label_key), key=key, type="primary" if i == 0 else "secondary",
                                  width="stretch"):
                    callback()


def help_tip(text_key: str, key: str, **params) -> None:
    """A small round "?" button; a click opens a short explanation of the feature next to it."""
    with st.popover("?", key=f"help_{key}", help=t("help_tip_hint")):
        st.markdown(t(text_key, **params))


def section_title(title: str, help_key: str, key: str, level: int = 4, **params) -> None:
    """A section heading with its "?" explanation on the right."""
    c1, c2 = st.columns([0.92, 0.08], vertical_alignment="center")
    c1.markdown(f"{'#' * level} {title}")
    with c2:
        help_tip(help_key, key, **params)


def state_badge(state: str) -> str:
    """Markdown badge for a step state (todo / active / done)."""
    color = {"done": "green", "active": "orange", "todo": "gray"}.get(state, "gray")
    return f":{color}-badge[{t('state_' + state)}]"


def verify_badge(status: str) -> str:
    color = {"VERIFIED": "green", "PAGE_FIXED": "blue", "UNVERIFIED": "red"}.get(status, "gray")
    return f":{color}-badge[{t('vs_' + status)}]"


def fmt_list(values: List[str], limit: int = 6) -> str:
    vals = [v for v in values if v]
    more = len(vals) - limit
    return ", ".join(vals[:limit]) + (f" (+{more})" if more > 0 else "")
