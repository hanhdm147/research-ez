"""Shared helpers of the new interface: language, translation, navigation between pages.

The pages are registered by APP_v2.py on every run (register_pages), so a page can send the
user to another one with go("gaps") without importing APP_v2.py.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

import streamlit as st

from ui.v2.i18n import DEFAULT_LANG, LANG_NAMES, translate

LANG_KEY = "v2_lang"
_PAGES: Dict[str, object] = {}

# Tab order of the classic APP.py (st.tabs(key="main_tab")): used to open the classic view
# on the right tab. If APP.py changes its tabs, the classic view simply opens on its first tab.
CLASSIC_TABS = ("ingest", "find", "analyze", "review", "normalize", "graph", "chat")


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


def open_classic(tab: str = "ingest") -> None:
    """Open the classic 7-tab interface on one of its tabs.

    APP.py keeps the open tab by index: when st.session_state["main_tab"] is not one of the
    current labels, it looks the value up in st.session_state["main_tab_labels"] and opens the tab
    with the same position. Placeholder labels are used for that look-up."""
    idx = CLASSIC_TABS.index(tab) if tab in CLASSIC_TABS else 0
    placeholders = [f"__v2_tab_{i}__" for i in range(len(CLASSIC_TABS))]
    st.session_state["main_tab_labels"] = placeholders
    st.session_state["main_tab"] = placeholders[idx]
    go("classic")


def page_header(icon: str, title_key: str, caption_key: str, step: Optional[int] = None) -> None:
    if step is not None:
        st.caption(t("step_badge", n=step, total=3))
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
