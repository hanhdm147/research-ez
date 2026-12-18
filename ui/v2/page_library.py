"""Screen 1 - Papers: scope | list & progress / import PDF / analyze / more (segmented control).

Redesign step 7 (FB-54): the first of four linear screens (Home was removed).
- Scope (FB-20): review topic + focal DV, typed once here (data/project_scope.json).
- An empty library shows the start buttons and the "Research EZ fits / does not fit" box (FB-53);
  the box is not shown once there are papers.
- List & progress: filter pills with counts, search, a table with a progress column and the
  page-1 design pre-check of papers not analyzed yet (step 9b), and a detail panel.
- Import and Analyze are the Upload and Analyze tabs of the classic ui/classic_tools.py (ui/classic_embed.py);
  Analyze shows the design pre-check first (✓ / ⚠ / ✗, one-click override, logged). Nothing is locked.
- More: Find papers (OpenAlex snowballing, classic ui/classic_tools.py) and the coming Zotero import.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import core.db as db
from ui.classic_embed import embed_classic
from ui.v2.common import go, open_tool, page_header, t
from ui.v2.components import pdf_path
from ui.v2.progress import PAPER_STAGES, paper_rows
from ui.v2.support_ui import ICON, _support, fits_box, support_cell, support_panel

VIEWS = ("list", "import", "analyze", "more")
OLD_VIEWS = {"find": "more"}          # links of the earlier layout
PRECHECK_BADGES = ("good", "partial", "none")


def _prechecks() -> dict:
    try:
        from core.precheck import precheck_waiting
        return precheck_waiting()
    except Exception:  # noqa: BLE001 - a hint must never break the page
        return {}


def precheck_cell(info) -> str:
    if not info:
        return "—"
    return f"{ICON.get(info['badge'], '?')} {t('pc_' + info['badge'])}" + (" ✎" if info.get("override") else "")


def _precheck_pick(ck: str, info: dict) -> None:
    key = f"pc_pick_{ck}"

    def changed():
        from core.precheck import set_override
        if st.session_state.get(key) in PRECHECK_BADGES:
            set_override(ck, st.session_state[key])
    if st.session_state.get(key) not in PRECHECK_BADGES and info["badge"] in PRECHECK_BADGES:
        st.session_state[key] = info["badge"]
    st.segmented_control(t("pc_change"), PRECHECK_BADGES, key=key, on_change=changed,
                         format_func=lambda b: f"{ICON[b]} {t('pc_' + b)}")


def precheck_panel(checks: dict) -> None:
    """Step 9b: the fast design pre-check of every paper waiting for the AI analysis (no AI call)."""
    if not checks:
        return
    counts = {b: sum(1 for c in checks.values() if c["badge"] == b) for b in ("good", "partial", "none", "unknown")}
    with st.expander(t("pc_title", n=len(checks), **counts), expanded=counts["none"] + counts["partial"] > 0,
                     key="pc_box"):
        st.caption(t("pc_intro"))
        for ck, info in sorted(checks.items(), key=lambda kv: ("none", "partial", "unknown", "good").index(kv[1]["badge"])):
            c1, c2 = st.columns([0.55, 0.45], vertical_alignment="center")
            cues = ", ".join(info["cues"]) or t("pc_no_cue")
            c1.markdown(f"**{ck}** · {precheck_cell(info)}")
            c1.caption(t("pc_cues", cues=cues) + (" · " + t("pc_why_" + info["badge"]) if info["badge"] != "good" else ""))
            with c2:
                _precheck_pick(ck, info)


def _scope_box() -> None:
    """FB-20 on Screen 1 (redesign step 7): the review topic and the focal outcome (DV)."""
    from core.scope import load_scope, save_scope
    cur = load_scope()
    empty = not (cur["topic"] or cur["focal_dv"])
    label = f"🎯 {t('scope_title')}" + ("" if empty else f" · {cur['topic'] or '—'} · DV: {cur['focal_dv'] or '—'}")
    with st.expander(label, expanded=empty, key="lib_scope_box"):
        st.caption(t("scope_body"))
        c1, c2 = st.columns(2)
        topic = c1.text_input(t("scope_topic"), value=cur["topic"], key="lib_scope_topic",
                              placeholder=t("scope_topic_ph"))
        dv = c2.text_input(t("scope_dv"), value=cur["focal_dv"], key="lib_scope_dv", placeholder=t("scope_dv_ph"))
        if st.button(t("scope_save"), key="lib_scope_save",
                     disabled=(topic.strip(), dv.strip()) == (cur["topic"], cur["focal_dv"])):
            save_scope(topic, dv)
            st.success(t("scope_saved"))


def _start() -> None:
    """Empty library: two start buttons and the fits / does-not-fit box (only here, FB-53 / FB-54)."""
    with st.container(border=True, key="lib_start"):
        st.markdown(f"### 👋 {t('home_welcome_title')}")
        st.markdown(t("home_welcome_body"))
        c1, c2 = st.columns(2)
        if c1.button(f"📥 {t('lib_btn_upload')}", key="lib_empty_upload", type="primary", width="stretch",
                     help=t("tip_upload")):
            open_tool("ingest")
        if c2.button(f"🔎 {t('lib_btn_find')}", key="lib_empty_find", width="stretch", help=t("tip_find")):
            open_tool("find")
    fits_box()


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
    pre = _prechecks()
    df = pd.DataFrame([{"citekey": r["citekey"], "title": f"{r['title']} ({r['year'] or '?'})",
                        "stage": t("stage_" + r["stage"]),
                        "support": support_cell(sup.get(r["citekey"])) if r["citekey"] in sup
                        else precheck_cell(pre.get(r["citekey"])),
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
        pre = _prechecks().get(r["citekey"])
        if pre:                          # step 9b: not analyzed yet -> the page-1 pre-check
            st.markdown(f"**{t('pc_detail')}** · {precheck_cell(pre)}")
            st.caption(t("pc_cues", cues=", ".join(pre["cues"]) or t("pc_no_cue")))
            _precheck_pick(r["citekey"], pre)
        c1, c2 = st.columns(2)
        if c1.button(f"🔬 {t('lib_btn_review_this')}", key="lib_review_this", type="primary", width="stretch",
                     disabled=r["n_rels"] == 0, help=t("tip_review_this")):
            st.session_state["v2_review_paper"] = r["citekey"]
            st.session_state["v2_review_view"] = "focus"
            go("review")
        if c2.button(f"✏️ {t('lib_btn_edit_classic')}", key="lib_edit_classic", width="stretch",
                      help=t("tip_edit_classic")):
            open_tool("ingest")


def _view_more() -> None:
    """FB-54: the tools used less often, out of the main flow."""
    with st.container(border=True, key="lib_zotero"):
        z1, z2 = st.columns([0.75, 0.25], vertical_alignment="center")
        z1.markdown(f"**🔗 {t('start_zotero_title')}** · {t('start_zotero_body')}")
        z2.button(t("btn_coming_soon"), key="lib_zotero_btn", disabled=True, width="stretch")
    st.markdown(f"#### 🔎 {t('lib_more_find')}")
    embed_classic("find")          # OpenAlex search, DOI snowballing, reading list (classic ui/classic_tools.py)


def render() -> None:
    page_header("📚", "nav_library", "lib_caption", step=1, help_page="library")
    _scope_box()
    cur = st.session_state.get("v2_lib_view")
    st.session_state["v2_lib_view"] = OLD_VIEWS.get(cur, cur) if OLD_VIEWS.get(cur, cur) in VIEWS else "list"
    papers = db.list_papers()
    if not papers and st.session_state["v2_lib_view"] == "list":
        _start()
    view = st.segmented_control(t("lib_view"), VIEWS, key="v2_lib_view", label_visibility="collapsed",
                                format_func=lambda v: t("lib_view_" + v)) or "list"
    if view == "import":
        embed_classic("ingest")    # upload, local folder, metadata table, edit / delete (classic ui/classic_tools.py)
    elif view == "more":
        _view_more()
    elif view == "analyze":
        precheck_panel(_prechecks())   # step 9b: ✓ / ⚠ / ✗ before the full extraction (never blocks)
        embed_classic("analyze")   # AI extraction with progress; followed on this view while it runs
    elif papers:
        _view_list(paper_rows(papers, db.list_relationships()), len(db.list_candidates()))
