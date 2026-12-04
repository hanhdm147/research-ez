"""Screen 3 - Evidence & gaps (B2, FB-17): study table (FB-55) | map | gaps (candidates + chat) | TCCM table.

A readiness strip on top says which gap kinds the library supports now (FB-13,
core/gaps_small.readiness). The TCCM view (FB-21, A4) is the Theory-Context-Characteristics-
Methodology table of the analyzed papers (core/tccm.py) with counts and a CSV / JSON download.
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from ui.v2 import page_gaps, page_gapwork, page_studies
from ui.v2.common import page_header, t
from ui.v2.support_ui import gap_note

VIEWS = ("table", "map", "gaps", "tccm")   # redesign step 4: the study table is tab 1
READY_KINDS = ("method", "author", "thin", "mechanism", "conflict", "context", "untested")


def readiness_strip() -> None:
    """One line: ✓ kinds the library supports now, ○ the others with 'n / need'."""
    try:
        from core.evidence import load_tests
        from core.gaps_small import load_paper_meta, readiness
        import core.db as db
        meta = load_paper_meta()
        tests, _ = load_tests()
        r = readiness(len(db.list_papers()), meta, tests)
    except Exception:  # noqa: BLE001 - a status line must never break the page
        return
    parts = []
    for k in READY_KINDS:
        v = r.get(k) or {}
        parts.append(("✓ " if v.get("ready") else "○ ") + t("ready_" + k)
                     + ("" if v.get("ready") else f" ({v.get('n', 0)}/{v.get('need', 0)})"))
    st.caption(t("ready_line") + " " + " · ".join(parts))


def view_tccm() -> None:
    from core.tccm import COUNT_COLUMNS, load_tccm
    data = load_tccm()
    if not data["n"]:
        st.info(t("tccm_empty"))
        return
    st.caption(t("tccm_intro", n=data["n"]))
    cols = st.columns(len(COUNT_COLUMNS))
    for col, name in zip(cols, COUNT_COLUMNS):
        with col:
            st.markdown(f"**{t('tccm_c_' + name)}**")
            for item in data["counts"][name][:6]:
                value = t("tccm_unknown") if item["value"] == "unknown" else item["value"]
                st.caption(f"{value}: {item['n']}")
    rows = [{t("tccm_c_" + k): (", ".join(map(str, v)) if isinstance(v, list) else v) for k, v in r.items()}
            for r in data["rows"]]
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, width="stretch", key="tccm_table")
    row = st.container(horizontal=True)
    row.download_button(t("tccm_csv"), df.to_csv(index=False).encode("utf-8-sig"), file_name="tccm.csv",
                        mime="text/csv", key="tccm_csv")
    row.download_button(t("tccm_json"), json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
                        file_name="tccm.json", mime="application/json", key="tccm_json")


def render() -> None:
    page_header("🧭", "nav_evidence", "ev_caption", step=3, help_page="evidence")
    readiness_strip()
    gap_note()                           # FB-53: only when (partial + excluded) / N >= 25 %
    if st.session_state.get("v2_ev_view") not in VIEWS:
        st.session_state["v2_ev_view"] = "table"
    view = st.segmented_control(t("ev_view"), VIEWS, key="v2_ev_view", label_visibility="collapsed",
                                format_func=lambda v: t("ev_view_" + v)) or "table"
    if view == "table":
        page_studies.render()
    elif view == "tccm":
        view_tccm()
    elif view == "gaps":
        page_gapwork.render(embedded=True)
    else:
        page_gaps.render(embedded=True)
