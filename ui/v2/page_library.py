"""Screen 1 - Library: list & progress / import PDF / find papers / analyze (segmented control).

List & progress: filter pills with counts, search, a table with a progress column, and a detail
panel for the selected paper (files left, counts and warnings right).
Import, Find and Analyze are the Upload, Find papers and Analyze tabs of the classic APP.py,
drawn inside this screen by ui/classic_embed.py (upload widgets, local file pickers, OpenAlex,
AI extraction with live progress). Zotero import is a later step.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import core.db as db
from ui.classic_embed import embed_classic
from ui.v2.common import empty_state, go, open_tool, page_header, t
from ui.v2.components import pdf_path
from ui.v2.progress import PAPER_STAGES, paper_rows
from ui.v2.support_ui import _support, support_cell, support_panel

VIEWS = ("list", "import", "find", "analyze")


def _warnings(r) -> str:
    out = []
    if r["stage"] == "no_text":
        out.append("✖ " + t("warn_no_text"))
    if r["n_unverified"]:
        out.append("⚠ " + t("warn_unverified", n=r["n_unverified"]))
    return " · ".join(out) or "—"


def _view_list(rows, n_cand: int) -> None:
    counts = {s: sum(1 for r in rows if r["stage"] == s) for s in PAPER_STAGES}
    c1, c2 = st.columns([0.68, 0.32], vertical_alignment="bottom")
    stages = c1.pills(t("lib_filter_stage"), PAPER_STAGES, selection_mode="multi", key="lib_stage",
                      format_func=lambda s: f"{t('stage_' + s)} ({counts[s]})")
    query = c2.text_input(t("lib_search"), key="lib_search", placeholder=t("lib_search_ph"),
                          label_visibility="collapsed")
    if n_cand:
        st.caption(t("lib_candidates_waiting", n=n_cand))
    q = (query or "").strip().lower()
    shown = [r for r in rows
             if (not q or q in " ".join(str(r[k]) for k in ("citekey", "title", "authors", "journal", "doi")).lower())
             and (not stages or r["stage"] in stages)]
    if not shown:
        st.info(t("lib_no_match"))
        return
    if any(r["stage"] == "to_analyze" for r in shown):
        a1, a2 = st.columns([0.7, 0.3], vertical_alignment="center")
        a1.caption(t("ex_analyze_where"))
        if a2.button(f"🚀 {t('ex_btn_analyze_classic')}", key="lib_analyze_classic", width="stretch",
                      help=t("tip_analyze")):
            open_tool("analyze")

    sup = _support()
    df = pd.DataFrame([{"citekey": r["citekey"], "title": f"{r['title']} ({r['year'] or '?'})",
                        "stage": t("stage_" + r["stage"]), "support": support_cell(sup.get(r["citekey"])),
                        "design": " · ".join(x for x in ((r.get("design") or "").replace("_", " ").title(),
                                                         f"N={r['sample_n']}" if r.get("sample_n") else "") if x)
                        or "—",
                        "progress": (r["n_approved"] / r["n_rels"]) if r["n_rels"] else 0.0,
                        "rels": f"{r['n_approved']}/{r['n_rels']}", "warn": _warnings(r)} for r in shown])
    event = st.dataframe(
        df, hide_index=True, width="stretch", key="lib_table", on_select="rerun", selection_mode="single-row",
        column_config={
            "citekey": st.column_config.TextColumn(t("col_citekey"), width="small"),
            "title": st.column_config.TextColumn(t("col_title_year"), width="large"),
            "stage": st.column_config.TextColumn(t("col_stage"), width="small"),
            "support": st.column_config.TextColumn(t("col_support"), help=t("sup_why_none"), width="small"),
            "design": st.column_config.TextColumn(t("col_design_n"), help=t("col_design_n_help"), width="small"),
            "progress": st.column_config.ProgressColumn(t("col_progress"), help=t("col_progress_help"),
                                                        min_value=0.0, max_value=1.0, format="percent",
                                                        width="small"),
            "rels": st.column_config.TextColumn(t("col_approved"), help=t("col_approved_help"), width="small"),
            "warn": st.column_config.TextColumn(t("col_warnings"), width="medium"),
        })
    st.caption(t("lib_select_hint"))
    sel = list(getattr(getattr(event, "selection", None), "rows", []) or [])
    if sel and sel[0] < len(shown):
        _detail(shown[sel[0]])


def _detail(r) -> None:
    paper = db.get_paper(r["citekey"]) or {}
    with st.container(border=True, key="lib_detail"):
        st.markdown(f"#### {r['citekey']} · {r['year'] or ''}")
        st.markdown(f"**{r['title']}**")
        st.caption(" · ".join(x for x in (r["authors"], r["journal"], r["doi"]) if x))
        left, right = st.columns(2)
        with left:
            st.markdown(f"**{t('lib_files')}**")
            path = pdf_path(r["citekey"])
            name = paper.get("pdf_filename") or "—"
            st.markdown(f"- {t('lib_pdf_main')}: `{name}` " + ("✅" if path else f"⚠ {t('lib_pdf_missing')}"))
            st.markdown(f"- {t('lib_pdf_text', n=r['pages'])}")
        with right:
            st.markdown(f"**{t('lib_checks')}**")
            st.markdown(t("lib_detail_counts", rels=r["n_rels"], appr=r["n_approved"], trusted=r["n_trusted"],
                          unv=r["n_unverified"]))
            st.caption(t("lib_audit_later"))
        support_panel(r["citekey"])     # FB-53: badge, reason, one-click override
        c1, c2 = st.columns(2)
        if c1.button(f"🔬 {t('lib_btn_review_this')}", key="lib_review_this", type="primary", width="stretch",
                     disabled=r["n_rels"] == 0, help=t("tip_review_this")):
            st.session_state["v2_review_paper"] = r["citekey"]
            st.session_state["v2_review_view"] = "focus"
            go("review")
        if c2.button(f"✏️ {t('lib_btn_edit_classic')}", key="lib_edit_classic", width="stretch",
                      help=t("tip_edit_classic")):
            open_tool("ingest")


def _view_import() -> None:
    with st.container(border=True, key="lib_zotero"):
        z1, z2 = st.columns([0.75, 0.25], vertical_alignment="center")
        z1.markdown(f"**🔗 {t('start_zotero_title')}** · {t('start_zotero_body')}")
        z2.button(t("btn_coming_soon"), key="lib_zotero_btn", disabled=True, width="stretch")
    embed_classic("ingest")   # upload, local folder, metadata table, edit / delete (classic APP.py)


def render() -> None:
    page_header("📚", "nav_library", "lib_caption", step=1, help_page="library")
    if st.session_state.get("v2_lib_view") not in VIEWS:
        st.session_state["v2_lib_view"] = "list"
    view = st.segmented_control(t("lib_view"), VIEWS, key="v2_lib_view", label_visibility="collapsed",
                                format_func=lambda v: t("lib_view_" + v)) or "list"
    if view == "import":
        _view_import()
    elif view == "find":
        embed_classic("find")      # OpenAlex search, DOI snowballing, reading list (classic APP.py)
    elif view == "analyze":
        embed_classic("analyze")   # AI extraction with progress; followed on this view while it runs
    elif not (papers := db.list_papers()):
        empty_state("📭", "lib_empty_title", "lib_empty_body",
                    [("lib_btn_upload", lambda: open_tool("ingest"), "lib_empty_upload"),
                     ("lib_btn_find", lambda: open_tool("find"), "lib_empty_find")])
    else:
        _view_list(paper_rows(papers, db.list_relationships()), len(db.list_candidates()))
