"""Screen 3 - Lit Review Table & Gaps (FB-54): study table (FB-55) | map | gaps (candidates + chat) | TCCM.

A readiness strip on top says which gap kinds the library supports now (FB-13,
core/gaps_small.readiness). Redesign step 8: ONE filter bar (year, design, theme, country;
core/corpus_filter.py) is shared by the study table, the evidence map and the TCCM counts, so the
three views always show the same papers. The gap finders keep using the whole library (a caption
says so on the Gaps view). The TCCM view (FB-21, A4) is the Theory-Context-Characteristics-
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
FILTERED_VIEWS = ("table", "map", "tccm")   # step 8: the views that follow the shared filter bar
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


def _design_label(code: str) -> str:
    from ui.v2.i18n import V2_TEXT, EN
    if not code:
        return t("flt_none")
    return t("stt_design_" + code) if "stt_design_" + code in V2_TEXT[EN] else code.replace("_", " ").title()


def _reset_filter() -> None:
    for k in ("ev_f_designs", "ev_f_themes", "ev_f_countries", "ev_f_years"):
        st.session_state.pop(k, None)


def filter_bar():
    """Step 8: the shared filter of Screen 3. Returns the kept citekeys, or None when nothing is filtered."""
    from core import corpus_filter as cf
    papers = cf.load_papers()
    opts = cf.options(papers)
    n_all = len(cf.analyzed(papers))
    if not n_all:
        return None
    with st.container(border=True, key="ev_filter_bar"):
        cols = st.columns([0.27, 0.25, 0.22, 0.16, 0.10], vertical_alignment="bottom")
        flt = {"designs": cols[0].multiselect(t("flt_design"), opts["designs"], key="ev_f_designs",
                                              format_func=_design_label, placeholder=t("flt_all")),
               "themes": cols[1].multiselect(t("flt_theme"), opts["themes"], key="ev_f_themes",
                                             format_func=lambda v: v or t("flt_none"), placeholder=t("flt_all")),
               "countries": cols[2].multiselect(t("flt_country"), opts["countries"], key="ev_f_countries",
                                                format_func=lambda v: v or t("flt_none"), placeholder=t("flt_all"))}
        years = opts["years"]
        if years and years[0] < years[1]:
            picked = cols[3].slider(t("flt_years"), years[0], years[1], value=years, key="ev_f_years")
            flt["years"], flt["years_on"] = picked, tuple(picked) != tuple(years)
        cols[4].button("↺", key="ev_f_reset", on_click=_reset_filter, help=t("flt_reset"),
                       disabled=not cf.is_active(flt))
        if not cf.is_active(flt):
            st.caption(t("flt_line_all", n=n_all))
            return None
        keep = cf.keep_citekeys(papers, flt)
        st.caption(t("flt_line", k=len(keep), n=n_all))
        return keep


def view_tccm(keep=None) -> None:
    from core.tccm import COUNT_COLUMNS, counts, load_tccm
    data = load_tccm()
    if keep is not None:             # step 8: the same papers as the study table and the map
        rows = [r for r in data["rows"] if r["citekey"] in keep]
        data = {**data, "rows": rows, "counts": counts(rows), "n": len(rows)}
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
    keep = filter_bar() if view in FILTERED_VIEWS else None
    if view == "table":
        page_studies.render(keep=keep)
    elif view == "tccm":
        view_tccm(keep)
    elif view == "gaps":
        st.caption(t("flt_gaps_note"))
        page_gapwork.render(embedded=True)
    else:
        page_gaps.render(embedded=True, keep=keep)
