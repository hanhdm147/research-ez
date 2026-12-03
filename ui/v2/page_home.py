"""Screen 0 - Home: in 3 seconds, where does the library stand and what is the one next step?

Layout (wireframe): title + quick actions / 4 metric cards (loaded, extracted, reviewed,
normalized) / next best action + background-jobs panel / "needs attention" list (hidden when
empty). With 0 papers the 3 rows are replaced by 3 start cards.
Every button is a deep link: it opens the screen AND the view that does the job (open_view).
Not built yet: Zotero sync (its buttons are disabled) and missing-table audits.
"""

from __future__ import annotations

import streamlit as st

from ui.v2.common import go, help_tip, open_tool, open_view, section_title, t
from ui.v2.support_ui import fits_box
from ui.v2.components import metric_card
from ui.v2.jobs import job_monitor
from ui.v2.progress import attention_items, collect_stats, next_action

# next best action -> (page, {view key: view}): a deep link straight to the screen that does it
ACTION_TARGET = {
    "add_papers": ("library", {"v2_lib_view": "import"}),
    "analyze": ("library", {"v2_lib_view": "analyze"}),
    "review": ("review", {"v2_review_view": "focus"}),
    "normalize": ("normalize", {"v2_norm_view": "assign"}),
    "explore_gaps": ("gaps", {"v2_gapwork_view": "candidates"}),
}


def _do_action(action: str) -> None:
    page, views = ACTION_TARGET.get(action, ACTION_TARGET["explore_gaps"])
    open_view(page, views)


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
        if st.button(t("lib_btn_upload"), key="start_pdf_btn", type="primary", width="stretch",
                     help=t("tip_upload")):
            open_tool("ingest")
    with c3, st.container(border=True, key="start_find"):
        st.markdown(f"**🔎 {t('start_find_title')}**")
        st.caption(t("start_find_body"))
        if st.button(t("lib_btn_find"), key="start_find_btn", width="stretch", help=t("tip_find")):
            open_tool("find")


def _jobs_panel() -> None:
    """The running AI job (refreshed by its own fragment, see ui/v2/jobs.py) and where to start one."""
    with st.container(border=True, key="home_jobs"):
        section_title(f"⚙️ {t('home_jobs_title')}", "help_home_jobs", "home_jobs")
        job_monitor("home")
        st.caption(t("home_jobs_none"))
        b1, b2 = st.columns(2)
        if b1.button(f"🚀 {t('ex_btn_analyze_classic')}", key="home_jobs_classic", width="stretch", help=t("tip_analyze")):
            open_tool("analyze")
        if b2.button(f"⚙️ {t('nav_settings')}", key="home_jobs_settings", width="stretch", help=t("tip_settings")):
            go("settings")


def render() -> None:
    c_title, c_help, c_btn1, c_btn2 = st.columns([0.55, 0.05, 0.2, 0.2], vertical_alignment="bottom")
    c_title.title(f"🏠 {t('home_title')}")
    with c_help:
        help_tip("help_page_home", "page_home")
    c_btn1.button(f"🔗 {t('btn_zotero_sync')}", key="home_zotero", disabled=True, width="stretch",
                  help=t("btn_coming_soon"))
    if c_btn2.button(f"➕ {t('btn_quick_pdf')}", key="home_quick_pdf", width="stretch", help=t("home_quick_pdf_help")):
        open_tool("ingest")
    stats = collect_stats()

    if stats["n_papers"] == 0:
        _start_cards()
        fits_box()                       # FB-53: what Research EZ is for, before the first PDF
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
        section_title(f"👉 {t('home_next_title')}", "help_home_next", "home_next")
        st.markdown(t("next_" + action, **s, n_open=stats["n_vars_open"], n_pairs=stats["n_pairs"],
                      n_rows=stats["n_not_approved"]))
        b1, b2 = st.columns(2)
        if b1.button(t("next_btn_" + action), key="home_next_btn", type="primary", width="stretch",
                      help=t("tip_next_btn")):
            _do_action(action)
        if b2.button(t("btn_progress_table"), key="home_progress_btn", width="stretch", help=t("tip_progress_table")):
            open_view("library", {"v2_lib_view": "list"})
    with right:
        _jobs_panel()

    # ---- row 3: needs attention (hidden when there is nothing)
    items = attention_items(stats)
    if items:
        with st.container(border=True, key="home_attention"):
            section_title(f"⚠️ {t('home_attention_title')}", "help_home_attention", "home_attention")
            for code, n, target in items:
                c1, c2 = st.columns([0.75, 0.25], vertical_alignment="center")
                c1.markdown(t("att_" + code, n=n))
                if c2.button(t("att_btn_" + code), key=f"att_{code}", width="stretch"):
                    if target == "library":
                        st.session_state["lib_stage"] = ["no_text"]
                        open_view("library", {"v2_lib_view": "list"})
                    elif target == "find":
                        open_tool("find")
                    elif target == "review":
                        st.session_state["rv_filter_pills"] = ["unverified"]
                        open_view("review", {"v2_review_view": "focus"})
                    else:
                        open_view("normalize", {"v2_norm_view": "assign"})
