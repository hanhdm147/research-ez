"""Show ONE section of the classic APP.py inside a screen of the new interface (APP_v2.py).

APP.py stays one script (it still runs alone with `streamlit run APP.py`). When
st.session_state["_classic_embed"] holds a section code, APP.py draws only that section, with no
language bar, title, sidebar or tab bar (see EMBED in APP.py). So every tool of the classic view
is available in the new screens without copying its code.
"""

from __future__ import annotations

import runpy
from pathlib import Path

import streamlit as st

APP_FILE = Path(__file__).resolve().parent.parent / "APP.py"
SECTIONS = ("ingest", "find", "analyze", "review", "normalize", "graph", "chat", "model")


def embed_classic(section: str) -> None:
    """Run APP.py for one section. st.rerun / st.stop inside it work as usual."""
    if section not in SECTIONS:
        raise ValueError(section)
    st.session_state["_classic_embed"] = section
    try:
        runpy.run_path(str(APP_FILE), run_name="__classic_embed__")
    finally:
        st.session_state.pop("_classic_embed", None)
