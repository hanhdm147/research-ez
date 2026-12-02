"""Research-model drawing shared by the classic review tab (APP.py) and the Verify screen (APP_v2.py).

The caller passes the texts already translated (both interfaces have their own text tables),
so this module holds no UI text. The DOT text comes from core/model_diagram.py.
"""

from __future__ import annotations

from typing import Dict, List

import streamlit as st

from core.model_diagram import build_model


def render_model(rows: List[Dict], texts: Dict[str, str], key: str, disabled: bool = False) -> None:
    """texts: header, only_ok, legend, empty. key: unique prefix for the widgets of this place."""
    with st.container(border=True, key=f"{key}_box"):
        c_head, c_toggle = st.columns([0.7, 0.3], vertical_alignment="center")
        c_head.markdown(texts["header"])
        only_ok = c_toggle.toggle(texts["only_ok"], key=f"{key}_only_ok", disabled=disabled)
        dot, n_arrows = build_model(rows, approved_only=only_ok)
        if not n_arrows:
            st.info(texts["empty"])
            return
        st.graphviz_chart(dot)   # natural size: "stretch" blows a small model up
        st.caption(texts["legend"])
