"""Screen 1 of Research EZ Scout: Scout & Shortlist.

Topic + year range + minimum journal tier -> the LangGraph "Key Paper Scout" (core/scout_agent.py) runs
with a live step log, stops at the human review (interrupt) where the user ticks the papers to keep
and may write "What makes you curious about this RQ?"; optional snowball round; kept papers go to the
shortlist used by Screens 2 and 3. A pending review survives a restart (SQLite checkpointer).
"""

from __future__ import annotations

import os
from datetime import date
from typing import Dict, List

import streamlit as st

from core import journal_tiers as jt
from core import scout_agent as sa
from core import scout_store as store
from ui.v2.common import go, page_header, t

THREAD_KEY = "sc_thread"
TIER_OPTIONS = (1, 2, 3, 0)


@st.cache_resource(show_spinner=False)
def _checkpointer(db_path: str):
    return sa.open_checkpointer()


def _ask(on_status=None):
    """ask(prompt, schema) with the saved models, or None when no LLM key is set.
    on_status(code, params) receives the llm_try / llm_switch events of core.llm (live feedback)."""
    from dotenv import load_dotenv

    from core.llm import ask_json
    from ui.api_settings import current_api_settings
    load_dotenv(override=True)
    api = current_api_settings()
    if not (api.get("openrouter_key") or api.get("gemini_key")):
        return None

    def ask(prompt, schema):
        extra = {"on_status": on_status} if on_status else {}
        return ask_json(prompt, schema, openrouter_models=api.get("openrouter_choice"),
                        gemini_models=api.get("gemini_choice"), **extra)[0]
    return ask


def _openalex_key() -> str:
    from dotenv import load_dotenv
    load_dotenv(override=True)
    return os.getenv("OPENALEX_API_KEY", "")


def _graph():
    import core.db as db
    return sa.build_graph(_openalex_key(), _ask(), checkpointer=_checkpointer(db.DB_PATH))


def tier_label(tier: int) -> str:
    return t(f"sc_tier_{tier}")


def tier_badge(row: Dict) -> str:
    tier = row.get("tier_tier", row.get("tier", 0)) or 0
    badge = row.get("tier_badge") or ", ".join((row.get("tier_badges") or [])[:2])   # shortlist rows keep the signals
    if tier == 0:
        return f":gray-badge[{t('sc_unranked')}]"
    color = {1: "violet", 2: "blue", 3: "green"}.get(tier, "gray")
    return f":{color}-badge[T{tier} · {badge}]"


def badge_line(row: Dict) -> str:
    out = [tier_badge(row)]
    for b in row.get("badges") or []:
        out.append(f":orange-badge[{t('sc_badge_' + b)}]")
    if row.get("cited_by_picks"):
        out.append(f":red-badge[{t('sc_cited_by_picks', n=row['cited_by_picks'])}]")
    if row.get("cites_picks"):
        out.append(f":red-badge[{t('sc_cites_picks', n=row['cites_picks'])}]")
    return " ".join(out)


def signals_help(row: Dict) -> str:
    sig = row.get("tier_signals") or []
    text = t("sc_signals", signals=", ".join(sig)) if sig else t("sc_unranked_help")
    if any("(est.)" in s for s in sig):
        text += "\n\n" + t("sc_est_help")
    return text


# ------------------------------------------------------------------ live log
def _log_line(ev: Dict) -> str:
    return t("ev_" + ev["code"], **(ev.get("params") or {}))


NEXT_NODE = {"plan_queries": "search_openalex", "search_openalex": "score_and_draft",
             "score_and_draft": "human_review", "snowball": "score_and_draft"}


def _run(fn, *args, first: str = "plan_queries", **kwargs):
    """Run the graph with a live log; a "Running: <next step>" line shows what the agent is doing now."""
    with st.status(t("sc_running"), expanded=True) as box:
        state = {"slot": None}

        def running(node):
            if state["slot"] is not None:
                state["slot"].empty()
            if not node or node in ("human_review", "persist_library"):
                return
            state["slot"] = box.empty()
            with state["slot"].container():
                st.caption(t("sc_next_running", step=t("sc_node_" + node)))
                if node == "score_and_draft":
                    st.caption(t("sc_wait_draft"))

        def on_node(node, update):
            running(None)
            box.write(f"**{t('sc_node_' + node)}**")
            for ev in update.get("log") or []:
                box.caption(_log_line(ev))
            running(NEXT_NODE.get(node) or (first if node == "human_review" else None))

        running(first)
        try:
            values = fn(*args, on_node=on_node, **kwargs)
        except Exception as e:  # noqa: BLE001 - show the problem, keep the page
            box.update(label=t("sc_failed"), state="error")
            st.error(t("sc_error", err=str(e)[:300]))
            return None
        running(None)
        box.update(label=t("sc_paused") if values.get("__pending__") else t("sc_finished"), state="complete",
                   expanded=False)
    return values


# ------------------------------------------------------------------ review
def _review(values: Dict, thread_id: str) -> None:
    pending = values.get("__pending__") or {}
    shown: List[Dict] = values.get("shown") or []
    counts = values.get("counts") or {}
    rnd = pending.get("round", 1)
    st.subheader(t("sc_review_title_" + ("snow" if rnd == 2 else "main")))
    if rnd == 1 and counts:
        st.caption(t("sc_counter", shown=len(shown), after=counts.get("after_tier", 0), unique=counts.get("unique", 0),
                     tier=tier_label(values.get("min_tier", 0)), seconds=counts.get("seconds") or "?",
                     cost=counts.get("cost_usd") or 0))
        if counts.get("from_cache"):
            st.info(t("sc_from_cache"))
        queries = values.get("queries") or []
        if queries:
            with st.expander(t("sc_queries_used", n=len(queries))):
                st.markdown("\n".join(f"- `{q}`" for q in queries))
    if rnd == 2:
        st.caption(t("sc_snow_help"))
    if not shown:
        st.info(t("sc_nothing_shown"))
    known = store.known_ids()
    for i, r in enumerate(shown):
        iid = r["openalex_id"]
        with st.container(border=True, key=f"sc_card_{thread_id}_{rnd}_{i}"):
            c1, c2 = st.columns([0.07, 0.93])
            c1.checkbox(t("sc_keep"), key=f"sc_keep_{thread_id}_{iid}", label_visibility="collapsed",
                        help=t("sc_keep"))
            c2.markdown(f"**{r.get('title') or '?'}**")
            c2.caption(f"{r.get('first_author') or '?'} ({r.get('year') or '?'}) · {r.get('journal') or '?'} · "
                       f"{t('sc_cites', n=r.get('cited_by_count') or 0)} · {t('sc_score', s=r.get('score') or 0)}"
                       + (f" · {t('sc_in_shortlist')}" if iid in known else ""))
            c2.markdown(badge_line(r), help=signals_help(r))
            if r.get("motivation") or r.get("rq"):
                c2.markdown(f"**{t('sc_motivation')}:** {r.get('motivation') or '—'}  \n"
                            f"**{t('sc_rq')}:** {r.get('rq') or '—'}")
                c2.caption(t("sc_draft_note"))
            with c2.expander(t("sc_abstract")):
                st.write(r.get("abstract") or t("sc_no_abstract_text"))
                if r.get("doi"):
                    st.markdown(f"[doi.org/{r['doi']}](https://doi.org/{r['doi']})")
            c2.text_input(t("sc_curiosity"), key=f"sc_cur_{thread_id}_{iid}", placeholder=t("sc_curiosity_ph"),
                          max_chars=160)
    snow = False
    if rnd == 1:
        snow = st.toggle(t("sc_snow_toggle"), key=f"sc_snow_{thread_id}", help=t("sc_snow_toggle_help"))
    n = sum(1 for r in shown if st.session_state.get(f"sc_keep_{thread_id}_{r['openalex_id']}"))
    if st.button(t("sc_save_picks", n=n), key=f"sc_save_{thread_id}_{rnd}", type="primary"):
        keep = {r["openalex_id"]: {"curiosity": st.session_state.get(f"sc_cur_{thread_id}_{r['openalex_id']}", "")}
                for r in shown if st.session_state.get(f"sc_keep_{thread_id}_{r['openalex_id']}")}
        values = _run(sa.resume, _graph(), thread_id, keep, snow, first="snowball" if snow else "persist_library")
        if values is not None:
            st.session_state["sc_values"] = values
            st.rerun()


def _done(values: Dict) -> None:
    run = store.get_run(values.get("run_id") or "") or {}
    st.success(t("sc_done", kept=(run.get("n_kept") or 0) + (run.get("n_snow_kept") or 0),
                 total=len(store.list_shortlist())))
    if st.button(t("sc_go_reader"), key="sc_go_reader", type="primary"):
        go("reader")


# ------------------------------------------------------------------ page
def _form() -> None:
    this_year = date.today().year
    with st.container(border=True, key="sc_form"):
        st.text_input(t("sc_topic"), key="sc_topic", placeholder=t("sc_topic_ph"))
        c1, c2 = st.columns([0.55, 0.45])
        c1.slider(t("sc_years"), 1990, this_year, (2015, this_year), key="sc_years")
        if st.session_state.get("sc_min_tier") not in TIER_OPTIONS:
            st.session_state["sc_min_tier"] = jt.DEFAULT_MIN_TIER
        c2.segmented_control(t("sc_min_tier"), TIER_OPTIONS, key="sc_min_tier", format_func=tier_label,
                             help=t("sc_min_tier_help"))
        with st.expander(t("sc_own_queries")):
            st.text_area(t("sc_own_queries_label"), key="sc_queries", height=90, placeholder='"algorithm aversion"')
        ready = bool(_openalex_key())
        if not ready:
            st.warning(t("sc_no_openalex"))
        if _ask() is None:
            st.caption(t("sc_no_llm"))
        if st.button(t("sc_run"), key="sc_run", type="primary", disabled=not ready):
            topic = st.session_state.get("sc_topic", "")
            if not sa.topic_ok(topic):
                st.warning(t("sc_topic_needed"))
                return
            y0, y1 = st.session_state.get("sc_years", (2015, this_year))
            tier = st.session_state.get("sc_min_tier")
            run = sa.new_run(topic, y0, y1, tier if tier in TIER_OPTIONS else jt.DEFAULT_MIN_TIER)
            own = [q for q in (st.session_state.get("sc_queries") or "").splitlines() if q.strip()]
            if own:
                run["input"]["queries"] = own
            st.session_state[THREAD_KEY] = run["thread_id"]
            values = _run(sa.start, _graph(), run)
            if values is not None:
                st.session_state["sc_values"] = values
                st.rerun()


def _pending_picker() -> None:
    runs = sa.pending_runs()
    if not runs or st.session_state.get(THREAD_KEY):
        return
    with st.container(border=True, key="sc_pending_box"):
        st.markdown(t("sc_pending", n=len(runs)))
        labels = {r["thread_id"]: f"{r['topic']} · {(r.get('created_at') or '')[:16]}" for r in runs}
        pick = st.selectbox(t("sc_pending_pick"), list(labels), format_func=labels.get, key="sc_pending_pick")
        if st.button(t("sc_pending_open"), key="sc_pending_open"):
            st.session_state[THREAD_KEY] = pick
            st.session_state.pop("sc_values", None)
            st.rerun()


def _shortlist_strip() -> None:
    items = store.list_shortlist()
    if not items:
        return
    st.divider()
    st.markdown(t("sc_shortlist_now", n=len(items), t1=sum(1 for i in items if i.get("tier") == 1),
                  star=sum(1 for i in items if i.get("starred"))))
    for it in items[:8]:
        cur = f" · _{it['curiosity']}_" if it.get("curiosity") else ""
        st.caption(f"{tier_badge(it)} {it.get('first_author')} ({it.get('year')}) · {it.get('title', '')[:90]}{cur}")


def render() -> None:
    page_header("🔭", "nav_scout", "sc_caption", step=1, help_page="scout")
    thread = st.session_state.get(THREAD_KEY)
    values = st.session_state.get("sc_values")
    if thread and values is None:
        try:
            values = sa.snapshot(_graph(), thread)
            st.session_state["sc_values"] = values
        except Exception:  # noqa: BLE001 - a broken checkpoint must not block a new search
            st.session_state.pop(THREAD_KEY, None)
            values = None
    if thread and values and values.get("__pending__"):
        st.caption(t("sc_topic_now", topic=values.get("topic", "")))
        _review(values, thread)
        if st.button(t("sc_new_search"), key="sc_new_search"):
            st.session_state.pop(THREAD_KEY, None)
            st.session_state.pop("sc_values", None)
            st.rerun()
        return
    if thread and values and not values.get("__next__"):
        _done(values)
        if st.button(t("sc_new_search"), key="sc_new_search2"):
            st.session_state.pop(THREAD_KEY, None)
            st.session_state.pop("sc_values", None)
            st.rerun()
    _pending_picker()
    _form()
    _shortlist_strip()
