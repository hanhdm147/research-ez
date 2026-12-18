"""Research-model drawing shared by the classic review tab (ui/classic_tools.py) and the Verify screen (streamlit_app.py).

The caller passes the texts already translated (both interfaces have their own text tables),
so this module holds no UI text. The DOT text comes from core/model_diagram.py.
"""

from __future__ import annotations

from typing import Dict, List

import streamlit as st

from core.model_diagram import build_model, model_notes

SIGNS = {"linear_positive": "+", "linear_negative": "−", "not_significant": "ns", "nonlinear": "∿"}
NOTE_KEYS = ("compact", "compact_help", "indirect", "moderation", "mod_line")


def _results(forms) -> str:
    """['not_significant', 'linear_negative', 'not_significant'] -> '1 −, 2 ns'."""
    counts = {}
    for f in forms:
        s = SIGNS.get(f or "", "?")
        counts[s] = counts.get(s, 0) + 1
    return ", ".join(f"{n} {s}" for s, n in counts.items())


def render_model(rows: List[Dict], texts: Dict[str, str], key: str, disabled: bool = False) -> None:
    """texts: header, only_ok, legend, empty, and compact, compact_help, indirect, moderation, mod_line
    (mod_line has {w} {labels} {n} {results}). key: unique prefix for the widgets of this place."""
    with st.container(border=True, key=f"{key}_box"):
        c_head, c_compact, c_toggle = st.columns([0.55, 0.17, 0.28], vertical_alignment="center")
        c_head.markdown(texts["header"])
        compact = c_compact.toggle(texts["compact"], value=True, key=f"{key}_compact", disabled=disabled,
                                   help=texts["compact_help"])
        only_ok = c_toggle.toggle(texts["only_ok"], key=f"{key}_only_ok", disabled=disabled)
        dot, n_arrows = build_model(rows, approved_only=only_ok, compact=compact)
        if not n_arrows:
            st.info(texts["empty"])
            return
        st.graphviz_chart(dot)   # natural size: "stretch" blows a small model up
        st.caption(texts["legend"])
        notes = model_notes(rows, approved_only=only_ok)
        if notes["indirect"] or notes["moderation"]:
            c_ind, c_mod = st.columns(2)
            if notes["indirect"]:
                c_ind.markdown(texts["indirect"] + "\n" + "\n".join(
                    f"- {n['h'] or '•'}: {n['x']} → [{n['m']}] → {n['y']} ({SIGNS.get(n['form'], '?')})"
                    for n in notes["indirect"]))
            if notes["moderation"]:
                c_mod.markdown(texts["moderation"] + "\n" + "\n".join(
                    "- " + texts["mod_line"].format(w=m["moderator"], labels=m["labels"] or "•",
                                                    n=len(m["targets"]), results=_results(m["forms"]))
                    for m in notes["moderation"]))
