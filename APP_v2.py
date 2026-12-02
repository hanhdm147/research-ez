"""Research EZ - new 4-screen interface (try it side by side with the classic APP.py).

    streamlit run APP_v2.py

Screens (st.navigation, sidebar):
  0 Home           where the library stands + the one next step
  1 Library        papers, their stage, adding / finding papers
  2 Verify         review relationships next to their evidence, then normalize constructs
  3 Map & gaps     gap map, knowledge graph, deterministic gap candidates with evidence chips
plus "Classic view": the unchanged APP.py with all its tools (upload, AI jobs, API keys, chat).

All processing comes from core/ (nothing is copied); UI text is in ui/v2/i18n.py in the same
3 languages as APP.py. Design and limits: docs/ui_v2.md.
"""

import os

import streamlit as st

import core.db as db
from ui.style import apply_style
from ui.v2 import page_extract, page_gaps, page_home, page_library
from ui.v2.common import LANG_KEY, lang, register_pages, t
from ui.v2.i18n import LANG_NAMES, LANG_SHORT, ZH
from ui.v2.progress import collect_stats, strong_gap_count
from ui.v2.style_v2 import apply_v2_style

st.set_page_config(page_title="Research EZ", page_icon="🚀", layout="wide")
db.init_db()   # creates missing tables / columns, like APP.py does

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


def _title(key: str, n: int) -> str:
    return f"{t(key)} ({n})" if n else t(key)


pages = {
    "home": st.Page(page_home.render, title=t("nav_home"), icon="🏠", url_path="home", default=True),
    "library": st.Page(page_library.render, title=_title("nav_library", stats["stages"]["no_text"]
                                                         + stats["stages"]["to_analyze"]),
                       icon="📚", url_path="library"),
    "extract": st.Page(page_extract.render, title=_title("nav_extract", stats["n_not_approved"]),
                       icon="🔬", url_path="extract"),
    "gaps": st.Page(page_gaps.render, title=_title("nav_gaps", n_gaps), icon="🕸️", url_path="gaps"),
    "classic": st.Page("APP.py", title=t("nav_classic"), icon="🗂️", url_path="classic"),
}
register_pages(pages)
nav = st.navigation({t("nav_section_workflow"): [pages["home"], pages["library"], pages["extract"], pages["gaps"]],
                     t("nav_section_more"): [pages["classic"]]})

with st.sidebar:
    st.segmented_control(t("ui_language"), LANG_NAMES, key="v2_lang_pick", on_change=_pick_lang,
                         format_func=lambda k: LANG_SHORT[k])
    st.caption(t("nav_counts_help"))
    if nav is pages["classic"]:
        st.caption(t("classic_lang_note"))

nav.run()
