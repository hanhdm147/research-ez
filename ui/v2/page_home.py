"""Screen 0 - Home: in 3 seconds, where does the library stand and what is the one next step?

Layout (wireframe): title + quick actions / 4 metric cards (loaded, extracted, reviewed,
normalized) / next best action + background-jobs panel / "needs attention" list (hidden when
empty). With 0 papers the 3 rows are replaced by 3 start cards.
Not built yet, so not shown with numbers: background worker + daily quota (the AI analysis runs
in the classic view), Zotero sync, missing-table audits. Their places show a short note.
"""

from __future__ import annotations

import streamlit as st

from ui.v2.common import go, open_classic, t
from ui.v2.components import metric_card
from ui.v2.progress import attention_items, collect_stats, next_action

EXTRACT_VIEW = {"review": "review", "normalize": "normalize"}


def _do_action(action: str) -> None:
    if action == "add_papers":
        go("library")
    elif action == "analyze":
        st.session_state["v2_lib_view"] = "list"
        st.session_state["lib_stage"] = ["to_analyze"]
        go("library")
    elif action in EXTRACT_VIEW:
        st.session_state["v2_extract_view"] = EXTRACT_VIEW[action]
        go("extract")
    else:
        go("gaps")


def _start_cards() -> None:
    st.markdown(f"#### 👋 {t('home_welcome_title')}")
    st.markdown(t("home_welcome_body"))
    c1, c2, c3 = st.columns(3)
    with c1, st.container(border=True, key="start_zotero"):
        st.markdown(f"**🔗 {t('start_zotero_title')}**")
        st.caption(t("start_zotero_body"))
        st.button(t("btn_coming_soon"), key="start_zotero_btn", disabled=True, width="stretch")
    with c2, st.container(border=True, key="start_pdf"):
        st.markdown(f"**📥 {t('start_pdf_title')}**")
        st.caption(t("start_pdf_body"))
        if st.button(t("lib_btn_upload"), key="start_pdf_btn", type="primary", width="stretch"):
            open_classic("ingest")
    with c3, st.container(border=True, key="start_find"):
        st.markdown(f"**🔎 {t('start_find_title')}**")
        st.caption(t("start_find_body"))
        if st.button(t("lib_btn_find"), key="start_find_btn", width="stretch"):
            open_classic("find")


@st.fragment
def _jobs_panel() -> None:
    """Background jobs and quota. A fragment, so a later auto-refresh (run_every) will not reload
    the page. There is no background worker yet: say where jobs run today."""
    with st.container(border=True, key="home_jobs"):
        st.markdown(f"#### ⚙️ {t('home_jobs_title')}")
        st.caption(t("home_jobs_none"))
        if st.button(f"🚀 {t('ex_btn_analyze_classic')}", key="home_jobs_classic", width="stretch"):
            open_classic("analyze")


def render() -> None:
    c_title, c_btn1, c_btn2 = st.columns([0.6, 0.2, 0.2], vertical_alignment="bottom")
    c_title.title(f"🏠 {t('home_title')}")
    c_btn1.button(f"🔗 {t('btn_zotero_sync')}", key="home_zotero", disabled=True, width="stretch",
                  help=t("btn_coming_soon"))
    if c_btn2.button(f"➕ {t('btn_quick_pdf')}", key="home_quick_pdf", width="stretch", help=t("home_quick_pdf_help")):
        open_classic("ingest")
    stats = collect_stats()

    if stats["n_papers"] == 0:
        _start_cards()
        return

    # ---- row 1: the 4 stages of the pipeline
    s = stats["stages"]
    m = st.columns(4)
    with m[0]:
        metric_card(1, t("mc_loaded"), t("mc_papers", n=stats["n_papers"]),
                    t("mc_loaded_sub", n=stats["n_candidates"]), "loaded")
    with m[1]:
        metric_card(2, t("mc_extracted"), t("mc_papers", n=s["to_review"] + s["reviewed"]),
                    t("mc_extracted_sub", n=s["to_analyze"]), "extracted")
    with m[2]:
        metric_card(3, t("mc_reviewed"), t("mc_papers", n=s["reviewed"]),
                    t("mc_reviewed_sub", n=stats["n_not_approved"]), "reviewed")
    with m[3]:
        metric_card(4, t("mc_normalized"), t("mc_papers", n=stats["n_papers_in_graph"]),
                    t("mc_normalized_sub", n=stats["n_constructs"]), "normalized")

    # ---- row 2: next best action + background jobs
    left, right = st.columns([1.55, 1])
    action, _ = next_action(stats)
    with left, st.container(border=True, key="home_next"):
        st.markdown(f"#### 👉 {t('home_next_title')}")
        st.markdown(t("next_" + action, **s, n_open=stats["n_vars_open"], n_pairs=stats["n_pairs"],
                      n_rows=stats["n_not_approved"]))
        b1, b2 = st.columns(2)
        if b1.button(t("next_btn_" + action), key="home_next_btn", type="primary", width="stretch"):
            _do_action(action)
        if b2.button(t("btn_progress_table"), key="home_progress_btn", width="stretch"):
            st.session_state["v2_lib_view"] = "list"
            go("library")
    with right:
        _jobs_panel()

    # ---- row 3: needs attention (hidden when there is nothing)
    items = attention_items(stats)
    if items:
        with st.container(border=True, key="home_attention"):
            st.markdown(f"#### ⚠️ {t('home_attention_title')}")
            for code, n, target in items:
                c1, c2 = st.columns([0.75, 0.25], vertical_alignment="center")
                c1.markdown(t("att_" + code, n=n))
                if c2.button(t("att_btn_" + code), key=f"att_{code}", width="stretch"):
                    if target == "library":
                        st.session_state["lib_stage"] = ["no_text"]
                        go("library")
                    elif target == "find":
                        open_classic("find")
                    else:
                        st.session_state["v2_extract_view"] = target
                        if target == "review":
                            st.session_state["rv_filter_pills"] = ["unverified"]
                        go("extract")

    with st.expander(t("home_classic_title")):
        st.caption(t("home_classic_body"))
        if st.button(t("btn_open_classic"), key="home_classic_btn"):
            open_classic("ingest")
