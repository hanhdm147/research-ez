"""Screen 4 - Research model (B2 / B3, FB-17 / FB-18): from an approved gap | model studio.

From a gap: an approved gap -> a research model with evidence per hypothesis, review, Word / Excel
download, drawn from the classic ui/classic_tools.py section "model" (ui/classic_embed.py).
Model studio: start from a focal outcome (DV) and a theory; one row of the edge table = one
hypothesis (st.data_editor); the diagram, the library votes (support / contrast / ns), the
controls of the corpus and the measurement sources follow every edit (core/model_studio.py).
Direction is never "?". Downloads: Excel, Word, .bib of the cited papers.
FB-61 (redesign step 9c): the app assembles verified facts only (votes, citations with page and
quote); it never writes a theoretical rationale. Each hypothesis has a field for the USER's own
rationale (saved in table hypothesis_rationales, exported as its own sheet).
"""

from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

from ui.classic_embed import embed_classic
from ui.v2.common import page_header, t

VIEWS = ("gap", "studio")
STATUS_ICON = {"replicated": "🟢", "thin": "🟡", "mixed": "🔴", "new": "⚪"}


def _labels() -> dict:
    keys = ("model", "hypotheses", "measures", "theories", "methods", "citations", "id", "text", "theory",
            "construct", "variable", "measure", "paper", "page", "quote", "method", "n_tests", "title", "question",
            "no_measure", "note", "note_label", "support", "query", "controls", "control", "reason", "votes",
            "status", "vote", "st_tested", "st_legs_only", "st_needs_citation", "st_replicated", "st_thin",
            "st_mixed", "st_new", "rationale")
    return {k: t("ms_lab_" + k) for k in keys}


def _save_rationale(key: str, widget: str) -> None:
    import core.db as db
    db.set_rationale(key, st.session_state.get(widget) or "")


def _facts(h) -> None:
    """Verified facts of one hypothesis: votes and the quotes behind them (no AI text, FB-61)."""
    from ui.v2.components import pdf_chips
    cites = h["tally"].get("citations") or []
    if cites:
        pdf_chips([{**c, "verify_status": c.get("verify_status")} for c in cites], key=f"ms_cite_{h['id']}", limit=6)


@st.cache_data(show_spinner=False, ttl=30)
def _library(db_path: str):
    """Tests, constructs, theories, measures, papers of the current database (read only)."""
    import sqlite3

    import core.db as db
    from core.evidence import load_tests
    from core.research_model import measures_for, methods_for, theories_in_db
    tests, _ = load_tests()
    names = sorted({n for x in tests for n in (x["x"], x["y"])}, key=str.lower)
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        papers = [dict(r) for r in conn.execute(
            "SELECT citekey, first_author, authors, title, journal, year, doi, controls FROM papers")]
    finally:
        conn.close()
    measures = measures_for(names, tests, db.approved_relationships(), db.list_variables())
    return {"tests": tests, "names": names, "theories": [x["theory"] for x in theories_in_db()],
            "measures": measures, "methods": methods_for(names, tests), "papers": papers}


def view_studio() -> None:
    import core.db as db
    from core.model_studio import (DIRECTIONS, KINDS, build_studio_model, corpus_controls, start_edges,
                                   to_bib, vote_text)
    from core.research_model import to_docx, to_xlsx
    from core.scope import load_scope

    lib = _library(db.DB_PATH)
    if not lib["tests"]:
        st.info(t("ms_no_tests"))
        return
    st.caption(t("ms_intro"))
    st.info(t("ms_no_ai_rationale"))     # FB-61: facts from the library; the argument is the user's
    scope = load_scope()
    names = lib["names"]
    focal = next((n for n in names if scope["focal_dv"] and scope["focal_dv"].lower() in n.lower()), names[0])
    c1, c2, c3 = st.columns([0.35, 0.35, 0.3], vertical_alignment="bottom")
    dv = c1.selectbox(t("ms_dv"), names, index=names.index(focal), key="ms_dv")
    none = t("ms_theory_none")            # a plain option (a format_func breaks AppTest's selectbox)
    theory = c2.selectbox(t("ms_theory"), [none] + lib["theories"], key="ms_theory")
    theory = "" if theory == none else theory
    if c3.button(t("ms_fill"), key="ms_fill", width="stretch", help=t("ms_fill_help")) \
            or "ms_rows" not in st.session_state:
        rows = start_edges(dv, lib["tests"])
        for r in rows:
            r["theory"] = theory
        st.session_state["ms_rows"] = pd.DataFrame(rows or [{"kind": "direct", "x": "", "y": dv, "via": None,
                                                              "direction": None, "theory": theory}],
                                                   columns=["kind", "x", "y", "via", "direction", "theory"])
        st.session_state.pop("ms_editor", None)
    choices = sorted(set(names) | {dv}, key=str.lower)
    edited = st.data_editor(
        st.session_state["ms_rows"], key="ms_editor", num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            "kind": st.column_config.SelectboxColumn(t("ms_c_kind"), options=list(KINDS), required=True,
                                                     default="direct"),
            "x": st.column_config.SelectboxColumn(t("ms_c_x"), options=choices),
            "y": st.column_config.SelectboxColumn(t("ms_c_y"), options=choices, default=dv),
            "via": st.column_config.TextColumn(t("ms_c_via"), help=t("ms_c_via_help")),
            "direction": st.column_config.SelectboxColumn(t("ms_c_direction"), options=list(DIRECTIONS),
                                                          help=t("ms_c_direction_help")),
            "theory": st.column_config.TextColumn(t("ms_c_theory")),
        })
    title = st.text_input(t("ms_title"), key="ms_title_in", value=t("ms_title_default", dv=dv))
    question = st.text_input(t("ms_question"), key="ms_question_in")
    controls_all = corpus_controls(lib["papers"])
    picked = st.multiselect(t("ms_controls"), [c["name"] for c in controls_all], key="ms_controls",
                            help=t("ms_controls_help"))
    controls = [c for c in controls_all if c["name"] in picked]
    model = build_studio_model(title, question, edited.to_dict("records"), lib["tests"], controls=controls,
                               measures=lib["measures"], methods=lib["methods"], rationales=db.rationales())
    for p in model["problems"]:
        st.caption("⚠ " + t("ms_problem_" + p["code"], row=p["row"] + 1))
    if not model["hypotheses"]:
        st.info(t("ms_empty"))
        return
    st.graphviz_chart(model["dot"])
    st.caption(t("ms_legend"))
    for h in model["hypotheses"]:
        tl = h["tally"]
        with st.container(border=True, key=f"ms_h_{h['id']}"):
            st.markdown(f"**{h['id']}** · {STATUS_ICON[tl['status']]} {t('ms_st_' + tl['status'])} · "
                        f"`{vote_text(tl)}` · {h['text']}")
            if tl["status"] == "new":
                st.caption(t("ms_new_note"))
            if tl["papers_support"]:
                st.caption(t("ms_support_papers", papers=", ".join(tl["papers_support"])))
            if tl["papers_contrast"]:
                st.caption(t("ms_contrast_papers", papers=", ".join(tl["papers_contrast"])))
            _facts(h)
            widget = "ms_rat_" + hashlib.md5(h["rationale_key"].encode("utf-8")).hexdigest()[:12]
            if widget not in st.session_state:
                st.session_state[widget] = h.get("rationale") or ""
            st.text_area(t("ms_rationale"), key=widget, height=80, placeholder=t("ms_rationale_ph"),
                         on_change=_save_rationale, args=(h["rationale_key"], widget))
    if controls:
        st.markdown(f"**{t('ms_lab_controls')}**")
        for c in controls:
            st.caption(f"• {c['name']}: {c['reason']}")
    if model["measures"] or model["no_measure"]:
        with st.expander(t("ms_scales", n=len(model["measures"])), key="ms_scales_box"):
            st.caption(t("ms_scales_note"))
            st.dataframe(pd.DataFrame([{t("ms_lab_construct"): m["construct"], t("ms_lab_measure"): m["measure"],
                                        t("ms_lab_paper"): m["citekey"], t("ms_lab_page"): m["page"]}
                                       for m in model["measures"]]
                                      + [{t("ms_lab_construct"): n, t("ms_lab_measure"): t("ms_lab_no_measure"),
                                          t("ms_lab_paper"): "", t("ms_lab_page"): ""} for n in model["no_measure"]]),
                         hide_index=True, width="stretch")
    lab = _labels()
    cited = {c["citekey"] for c in model["citations"]} | {p for c in controls for p in c["papers"]}
    row = st.container(horizontal=True)
    row.download_button(t("ms_xlsx"), to_xlsx(model, lab), file_name="research_model.xlsx", key="ms_xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    row.download_button(t("ms_docx"), to_docx(model, lab), file_name="research_model.docx", key="ms_docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    row.download_button(t("ms_bib"), to_bib([p for p in lib["papers"] if p["citekey"] in cited]).encode("utf-8"),
                        file_name="research_model.bib", mime="application/x-bibtex", key="ms_bib")


def render() -> None:
    page_header("🏗️", "nav_model", "md_caption", step=4, help_page="model")
    if st.session_state.get("v2_model_view") not in VIEWS:
        st.session_state["v2_model_view"] = "studio"
    view = st.segmented_control(t("md_view"), VIEWS, key="v2_model_view", label_visibility="collapsed",
                                format_func=lambda v: t("md_view_" + v)) or "studio"
    if view == "gap":
        embed_classic("model")
    else:
        view_studio()
