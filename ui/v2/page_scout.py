"""Screen 1 of Research EZ Scout: Scout & Shortlist.

FB-95 / FB-96 (05/12): the user writes an idea in plain words -> "Let's chat!" -> the agent team of
core/scout_agent.py (Alvin, MiMi, Leo, Bella; LangGraph supervisor) runs in a background job while a chat
dialog shows each real step as a bubble (ui/v2/scout_chat.py); the run stops at the human review (interrupt) where the user ticks the papers to keep
and may write "What makes you curious about this RQ?"; optional snowball round; kept papers go to the
shortlist used by Screens 2 and 3. A pending review survives a restart (SQLite checkpointer).
"""

from __future__ import annotations

import functools
import os
from datetime import date
from typing import Dict, List

import streamlit as st

from core import bg_jobs
from core import journal_tiers as jt
from core import scout_agent as sa
from core import scout_search as ss
from core import scout_store as store
from core import scout_trends as trends
from ui.v2 import bg_ui
from ui.v2 import scout_chat as chat
from ui.v2.common import go, page_header, section_title, t

THREAD_KEY = "sc_thread"
JOB_KEY = "sc_job"            # the running Scout job (search or save + snowball)
DRAFT_JOB_KEY = "sc_draft_job"  # the running "Draft the next 15" job
TIER_OPTIONS = (1, 2, 3, 0)
TOP_N = 10                    # rows shown first in the review table (UX review 04/12)


@st.cache_resource(show_spinner=False)
def _checkpointer(db_path: str):
    return sa.open_checkpointer()


def _ask(on_status=None, grounded: bool = False):
    """ask(prompt, schema) with the saved models, or None when no LLM key is set.
    on_status(code, params) receives the llm_try / llm_switch events of core.llm (live feedback).
    grounded: the Key Paper Reader's strict mode (see core.llm.ask_json). After a call, ask.last holds
    (provider, model) so the model can be logged with the fields it wrote."""
    from dotenv import load_dotenv

    from core.llm import ask_json
    from ui.api_settings import current_api_settings
    load_dotenv(override=True)
    api = current_api_settings()
    if not (api.get("openrouter_key") or api.get("gemini_key")):
        return None

    def ask(prompt, schema):
        extra = {"on_status": on_status} if on_status else {}
        if grounded:
            extra["grounded"] = True
        answer, provider, model = ask_json(prompt, schema, openrouter_models=api.get("openrouter_choice"),
                                           gemini_models=api.get("gemini_choice"), **extra)
        ask.last = (provider, model)
        return answer
    ask.last = None
    return ask


def _openalex_key() -> str:
    from dotenv import load_dotenv
    load_dotenv(override=True)
    return os.getenv("OPENALEX_API_KEY", "")


def _tavily_key() -> str:
    from dotenv import load_dotenv
    load_dotenv(override=True)
    return os.getenv("TAVILY_API_KEY", "")


def _graph(on_status=None):
    import core.db as db
    key = _tavily_key()
    web = functools.partial(trends.web_facts, api_key=key) if key else None
    return sa.build_graph(_openalex_key(), _ask(on_status), checkpointer=_checkpointer(db.DB_PATH),
                          news_fetch=trends.news_trend, web_fetch=web)


def tier_label(tier: int) -> str:
    return t(f"sc_tier_{tier}")


def tier_badge(row: Dict) -> str:
    tier = row.get("tier_tier", row.get("tier", 0)) or 0
    badge = row.get("tier_badge") or ", ".join((row.get("tier_badges") or [])[:2])   # shortlist rows keep the signals
    if tier == 0:
        return f":gray-badge[{t('sc_unranked')}]"
    # icon + text + colour (never colour alone). FB-91 Spark palette (config.toml): T1 star amber ("yellow"),
    # T2 diamond forest ("blue"), T3 dot neutral ("gray")
    color, icon = {1: ("yellow", "★"), 2: ("blue", "◆"), 3: ("gray", "●")}.get(tier, ("gray", "●"))
    return f":{color}-badge[{icon} T{tier} · {badge}]"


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


NEXT_NODE = {"intake": "coordinator", "trend_finder": "coordinator", "search_openalex": "coordinator",
             "score_and_draft": "coordinator", "snowball": "coordinator", "human_review": "coordinator"}
RUN_STEPS = 10                # intake + 4 coordinator turns + 4 workers (+1 when Leo broadens)


class _Cancelled(Exception):
    """Raised between two graph steps when the user pressed Cancel."""


def _start_job(fn, thread_id: str, total: int, first: str, *args) -> None:
    """Run the Scout graph (sa.start / sa.resume) in a background job (UX review 04/12, issue 1).
    The graph and the LLM settings are made here, in the page's thread; the worker only writes the
    jobs table (progress, event codes) and the LangGraph checkpoint."""
    sink: Dict = {}

    def on_status(code, params=None):   # which free model is being tried
        if sink.get("job") is not None:
            sink["job"].log(code, **(params or {}))

    graph = _graph(on_status)

    def work(job):
        sink["job"] = job
        count = {"n": 0}

        def on_node(node, update):
            count["n"] += 1
            job.log("node", node=node)
            for ev in update.get("log") or []:
                job.log(ev["code"], **(ev.get("params") or {}))
            nxt = (update or {}).get("next") if node == "coordinator" else NEXT_NODE.get(node)
            job.step(min(count["n"], total), nxt or "")
            if job.cancelled():
                raise _Cancelled()

        job.step(0, first)
        try:
            fn(graph, *args, on_node=on_node)
        except _Cancelled:
            return {"thread_id": thread_id}
        return {"thread_id": thread_id}

    st.session_state[JOB_KEY] = bg_jobs.start("scout", thread_id, total, work)
    st.session_state.pop("sc_values", None)


def _start_drafts(values: Dict, thread_id: str, rows: List[Dict]) -> None:
    """"Draft the next 15": one LLM call for the shown rows without a draft, in a background job."""
    ask = _ask()
    if ask is None:
        return
    run_id = values.get("run_id") or ""
    todo = [r for r in rows if r.get("abstract") and not r.get("motivation")]

    def work(job):
        job.step(0, "")
        drafts = sa.draft_more(todo, ask)
        store.save_drafts(run_id, drafts)
        job.log("sc_drafts_done", n=len(drafts), of=len(todo))
        job.step(1, "")
        return {"n": len(drafts)}

    st.session_state[DRAFT_JOB_KEY] = bg_jobs.start("draft", thread_id, 1, work)


# ------------------------------------------------------------------ review (master-detail, UX review 04/12)
def _kept(thread_id: str, rnd: int) -> Dict[str, bool]:
    return st.session_state.setdefault(f"sc_kept_{thread_id}_{rnd}", {})


def _curs(thread_id: str) -> Dict[str, str]:
    return st.session_state.setdefault(f"sc_curs_{thread_id}", {})


def _toggle_keep(thread_id: str, rnd: int, iid: str) -> None:
    kept = _kept(thread_id, rnd)
    kept[iid] = not kept.get(iid)


def _next_row(sel_key: str, n: int) -> None:
    st.session_state[sel_key] = min(int(st.session_state.get(sel_key) or 0) + 1, max(0, n - 1))


def _save_cur(thread_id: str, iid: str) -> None:
    _curs(thread_id)[iid] = st.session_state.get(f"sc_cur_{thread_id}_{iid}", "")


def _table(rows: List[Dict], kept: Dict[str, bool], sel: int = -1):
    import pandas as pd
    return pd.DataFrame([{"keep": ("▶ " if i == sel else "") + ("✓" if kept.get(r["openalex_id"]) else ""),
                          "tier": f"T{r.get('tier_tier') or r.get('tier') or 0}" if (r.get("tier_tier") or r.get("tier"))
                          else "—",
                          "year": r.get("year") or 0, "title": r.get("title") or "?", "journal": r.get("journal") or "?",
                          "score": round(float(r.get("score") or 0), 1)} for i, r in enumerate(rows)])


def _detail(r: Dict, thread_id: str, rnd: int, sel_key: str, n: int, known: set) -> None:
    iid = r["openalex_id"]
    kept = _kept(thread_id, rnd)
    with st.container(border=True, key=f"sc_detail_{thread_id}_{rnd}"):
        # Keep / Next first: below the abstract they fell under the fold on a laptop (browser walk 04/12)
        row = st.container(horizontal=True, vertical_alignment="center")
        row.button(t("sc_kept_btn") if kept.get(iid) else t("sc_keep_btn"), key=f"sc_kbtn_{thread_id}_{rnd}",
                   type="secondary" if kept.get(iid) else "primary", shortcut="K", on_click=_toggle_keep,
                   args=(thread_id, rnd, iid), help=t("sc_keep_help"))
        row.button(t("sc_next_btn"), key=f"sc_nbtn_{thread_id}_{rnd}", shortcut="N", on_click=_next_row,
                   args=(sel_key, n), disabled=int(st.session_state.get(sel_key) or 0) >= n - 1)
        st.markdown(f"**{r.get('title') or '?'}**")
        st.caption(f"{r.get('first_author') or '?'} ({r.get('year') or '?'}) · {r.get('journal') or '?'} · "
                   f"{t('sc_cites', n=r.get('cited_by_count') or 0)} · {t('sc_score', s=r.get('score') or 0)}"
                   + (f" · {t('sc_in_shortlist')}" if iid in known else ""))
        st.markdown(badge_line(r), help=signals_help(r))
        if r.get("motivation") or r.get("rq"):
            st.markdown(f"**{t('sc_motivation')}:** {r.get('motivation') or '—'}  \n"
                        f"**{t('sc_rq')}:** {r.get('rq') or '—'}")
            st.caption(t("sc_draft_note"))
        elif r.get("abstract"):
            st.caption(t("sc_no_draft_yet"))
        with st.container(height=150, key=f"sc_abs_{thread_id}_{rnd}"):
            st.caption(t("sc_abstract"))
            st.write(r.get("abstract") or t("sc_no_abstract_text"))
            if r.get("doi"):
                st.markdown(f"[doi.org/{r['doi']}](https://doi.org/{r['doi']})")
        ck = f"sc_cur_{thread_id}_{iid}"
        if ck not in st.session_state:
            st.session_state[ck] = _curs(thread_id).get(iid, "")
        st.text_input(t("sc_curiosity"), key=ck, placeholder=t("sc_curiosity_ph"), max_chars=160,
                      on_change=_save_cur, args=(thread_id, iid))



def _map_spec(cmap: Dict) -> Dict:
    """ECharts option for the citation map: graph series on a year category axis (JSON only, no JS)."""
    nodes = cmap["nodes"]
    years = [n["year"] for n in nodes if n["year"]] or [date.today().year]
    # only the years that occur, in order: one old classic (e.g. 1986) must not squeeze the recent papers
    # into a corner of a linear 1985-2027 axis (browser walk 04/12)
    cats = [str(y) for y in sorted(set(years))]
    stack: Dict[tuple, int] = {}
    data = []
    for n in nodes:
        seed = n["kind"] == "seed"
        y = n["year"] or years[0]
        k = stack[(seed, y)] = stack.get((seed, y), -1) + 1
        ypos = (6.0 + 0.9 * k) if seed else (0.6 + 0.9 * k)     # picks on top, linked papers below
        title = "".join(ch for ch in n["title"] if ch not in "{}|")[:90]
        data.append({"name": n["id"], "value": [cats.index(str(y)), ypos], "category": 0 if seed else 1,
                     "symbolSize": (18 if seed else 10 + 3 * min(n["links"], 4)),
                     "label": {"show": True, "formatter": f"{n['first_author'].split(',')[0][:14]} {n['year'] or ''}",
                               "position": "top", "fontSize": 10},   # right: overlapped the next year
                     "tooltip": {"formatter": f"{title} ({n['year'] or '?'}) · T{n['tier'] or '—'}"}})
    top = max([d["value"][1] for d in data] + [7])
    return {"tooltip": {"trigger": "item"},
            "legend": {"top": 0, "data": [t("sc_map_seeds"), t("sc_map_neigh")]},
            "grid": {"left": 10, "right": 70, "top": 30, "bottom": 25, "containLabel": True},
            "xAxis": {"type": "category", "data": cats, "boundaryGap": True},
            "yAxis": {"type": "value", "show": False, "min": 0, "max": top + 1},
            "series": [{"type": "graph", "coordinateSystem": "cartesian2d", "layout": "none",
                        "selectedMode": "single", "data": data,
                        "links": [{"source": e["source"], "target": e["target"]} for e in cmap["edges"]],
                        "categories": [{"name": t("sc_map_seeds")}, {"name": t("sc_map_neigh")}],
                        "lineStyle": {"opacity": 0.35, "width": 1, "curveness": 0.15},
                        "emphasis": {"focus": "adjacency"},
                        "select": {"itemStyle": {"borderWidth": 3, "borderColor": "#e8590c"}}}]}


def _on_map_pick(chart_key: str, nodes: List[Dict], sel_key: str, more_key: str, note_key: str) -> None:
    """Clicking a linked paper selects its card (callback: runs before the page, so the toggle may change)."""
    state = st.session_state.get(chart_key) or {}
    groups = ((state.get("selection") or {}).get("selected")) or []
    idx = next((g["data_indices"][0] for g in groups if g.get("data_type") in ("node", "main") and g.get("data_indices")),
               None)
    st.session_state[note_key] = False
    if idx is None or idx >= len(nodes):
        return
    node = nodes[idx]
    if node["kind"] == "seed":
        st.session_state[note_key] = True
        return
    st.session_state[sel_key] = node["index"]
    if node["index"] >= TOP_N:
        st.session_state[more_key] = True


def _citation_map(values: Dict, shown: List[Dict], thread_id: str, sel_key: str, more_key: str) -> None:
    cmap = ss.citation_map(values.get("kept_rows") or [], shown)
    n_seed = sum(1 for n in cmap["nodes"] if n["kind"] == "seed")
    n_neigh = len(cmap["nodes"]) - n_seed
    with st.expander(t("sc_map_title", n=len(cmap["nodes"])), expanded=True, key=f"sc_map_exp_{thread_id}"):
        if not n_neigh:
            st.caption(t("sc_map_empty"))
            return
        st.caption(t("sc_map_help"))
        chart_key, note_key = f"sc_map_{thread_id}", f"sc_map_note_{thread_id}"
        pick = functools.partial(_on_map_pick, chart_key, cmap["nodes"], sel_key, more_key, note_key)
        st.echarts_chart(_map_spec(cmap), key=chart_key, height=340, on_select=pick,
                         alt=t("sc_map_alt", s=n_seed, n=n_neigh))
        if st.session_state.get(note_key):
            st.caption(t("sc_map_seed_clicked"))


def _review(values: Dict, thread_id: str) -> None:
    pending = values.get("__pending__") or {}
    shown: List[Dict] = store.with_drafts(values.get("run_id") or "", values.get("shown") or [])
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
    kept = _kept(thread_id, rnd)
    more_key = f"sc_more_{thread_id}_{rnd}"
    more = len(shown) > TOP_N and st.toggle(t("sc_show_more", n=len(shown) - TOP_N), key=more_key)
    rows = shown if more else shown[:TOP_N]
    sel_key = f"sc_sel_{thread_id}_{rnd}"
    # the table's own selection: applied before the table is drawn, so the ▶ marker follows a click
    picked = list(((st.session_state.get(f"sc_table_{thread_id}_{rnd}") or {}).get("selection") or {}).get("rows") or [])
    prev_key = sel_key + "_table"
    if picked and picked != st.session_state.get(prev_key):
        st.session_state[sel_key] = picked[0]
    st.session_state[prev_key] = picked
    if rows:
        left, right = st.columns([0.56, 0.44])
        with left:
            sel_now = min(int(st.session_state.get(sel_key) or 0), len(rows) - 1)
            st.dataframe(
                _table(rows, kept, sel_now), key=f"sc_table_{thread_id}_{rnd}", on_select="rerun", selection_mode="single-row",
                hide_index=True, height=38 + 35 * min(len(rows), TOP_N), width="stretch",
                column_config={"keep": st.column_config.TextColumn("✓", width=40),
                               "tier": st.column_config.TextColumn(t("sc_col_tier"), width=45),
                               "year": st.column_config.NumberColumn(t("sc_col_year"), format="%d", width=55),
                               "title": st.column_config.TextColumn(t("sc_col_title"), width="large"),
                               "journal": st.column_config.TextColumn(t("sc_col_journal"), width="small"),
                               "score": st.column_config.NumberColumn(t("sc_col_score"), width=55)})
            missing = [r for r in shown if r.get("abstract") and not r.get("motivation")]
            dj = st.session_state.get(DRAFT_JOB_KEY)
            if dj:
                job = bg_ui.monitor(dj, "draft")
                if job and job["status"] != "running":
                    st.session_state.pop(DRAFT_JOB_KEY, None)
                    bg_ui.result_note(job)
            elif missing and _ask() is not None:
                if st.button(t("sc_draft_more", n=min(len(missing), sa.SHOW_N)), key=f"sc_draft_more_{thread_id}_{rnd}",
                             help=t("sc_draft_more_help")):
                    _start_drafts(values, thread_id, shown)
                    st.rerun()
        sel = min(int(st.session_state.get(sel_key) or 0), len(rows) - 1)
        st.session_state[sel_key] = sel
        with right:
            _detail(rows[sel], thread_id, rnd, sel_key, len(rows), known)
        if rnd == 2:      # full width under the table and card: the left column was too narrow for it
            _citation_map(values, shown, thread_id, sel_key, more_key)
    keep = {iid: {"curiosity": _curs(thread_id).get(iid, "")} for iid, on in kept.items()
            if on and iid in {r["openalex_id"] for r in shown}}
    bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_savebar_{thread_id}_{rnd}")
    snow = False
    if rnd == 1:
        snow = bar.toggle(t("sc_snow_toggle"), key=f"sc_snow_{thread_id}", help=t("sc_snow_toggle_help"))
    if bar.button(t("sc_save_picks", n=len(keep)), key=f"sc_save_{thread_id}_{rnd}", type="primary"):
        _start_job(sa.resume, thread_id, 6 if snow else 3, "coordinator", thread_id, keep, snow)
        if snow:
            _open_chat("live", thread_id, "", st.session_state[JOB_KEY])
        st.rerun()


def _done(values: Dict) -> None:
    run = store.get_run(values.get("run_id") or "") or {}
    st.success(t("sc_done", kept=(run.get("n_kept") or 0) + (run.get("n_snow_kept") or 0),
                 total=len(store.list_shortlist())))
    if st.button(t("sc_go_reader"), key="sc_go_reader", type="primary"):
        go("reader")


# ------------------------------------------------------------------ chat dialog (FB-96)
CHAT_KEY = "sc_chat"          # {"mode": "live"|"replay", "job": job_id, "thread": thread_id, "idea": str}
CHAT_TICK = 0.8               # seconds between two reveals
CHAT_STEP = 2                 # bubbles revealed per tick


def _close_chat() -> None:
    st.session_state.pop(CHAT_KEY, None)


def _open_chat(mode: str, thread_id: str, idea: str, job_id: str = "") -> None:
    st.session_state[CHAT_KEY] = {"mode": mode, "job": job_id, "thread": thread_id, "idea": idea, "shown": 0}


def _chat_events(info: Dict) -> tuple:
    """(events, running, current_node) of the chat: the live job log, or the graph state for a replay."""
    if info.get("mode") == "live" and info.get("job"):
        job = bg_jobs.get(info["job"]) or {}
        return job.get("log") or [], job.get("status") == "running", job.get("current") or ""
    values = st.session_state.get("sc_values") or {}
    return values.get("log") or [], False, ""


def _chat_body() -> None:
    info = st.session_state.get(CHAT_KEY) or {}

    def body():
        events, running, current = _chat_events(info)
        msgs = chat.chat_messages(events, info.get("idea") or "")
        n = len(msgs) if info.get("mode") == "replay" else min(len(msgs), int(info.get("shown") or 0) + CHAT_STEP)
        info["shown"] = n
        backlog = n < len(msgs)
        typing = sa.AGENT_OF.get(current) if running else None
        if backlog:
            typing = msgs[n]["who"]
        done = chat.nodes_done(events)
        note = chat.typing_note(events) if running and not backlog else ""
        chat.render_chat(msgs[:n], typing, done, None if not (running or backlog) else (current or None), note)
        row = st.container(horizontal=True, vertical_alignment="center", key="sc_chat_bar")
        if running:
            job = bg_jobs.get(info.get("job") or "") or {}
            if job.get("cancel"):
                row.caption(t("bg_cancelling"))
            else:
                row.button(t("sc_chat_cancel"), key="sc_chat_cancel", on_click=bg_jobs.cancel, args=(info["job"],))
            row.caption(t("sc_chat_leave_ok"))
        elif not backlog:
            values = st.session_state.get("sc_values") or {}
            n_rows = len(values.get("shown") or []) if values.get("__pending__") else 0
            label = t("sc_chat_see", n=n_rows) if n_rows else t("sc_chat_close")
            if row.button(label, key="sc_chat_see", type="primary"):
                _close_chat()
                st.rerun()
        if running or backlog:
            st.session_state[CHAT_KEY] = info

    live = info.get("mode") == "live"
    st.fragment(body, run_every=CHAT_TICK if live else None)()


def _chat_dialog() -> None:
    """Open the chat dialog while CHAT_KEY is set (called on every full rerun, so it stays open)."""
    if not st.session_state.get(CHAT_KEY):
        return
    st.dialog(t("sc_chat_title"), width="large", on_dismiss=_close_chat)(_chat_body)()


# ------------------------------------------------------------------ page
EXAMPLES = ("sc_example_1_text", "sc_example_2_text")


def _fill_example(key: str) -> None:
    st.session_state["sc_idea"] = t(key)


def _form() -> None:
    this_year = date.today().year
    with st.container(border=True, key="sc_form"):
        section_title(t("sc_idea_title"), "sc_idea_help", "sc_idea")
        st.text_area(t("sc_idea_title"), key="sc_idea", height=130, max_chars=2000, placeholder=t("sc_idea_ph"),
                     label_visibility="collapsed")
        words = sa.idea_words(st.session_state.get("sc_idea") or "")
        info = st.container(horizontal=True, vertical_alignment="center", key="sc_idea_info")
        over = words > sa.IDEA_MAX_WORDS
        info.caption((":red[{}]" if over else "{}").format(t("sc_idea_words", n=words, max=sa.IDEA_MAX_WORDS)))
        info.space("stretch")
        for i, key in enumerate(EXAMPLES, 1):
            info.button(t(f"sc_example_{i}"), key=f"sc_example_{i}", icon=":material/lightbulb:", type="tertiary",
                        on_click=_fill_example, args=(key,))
        st.caption(t("sc_team_title"))
        chat.render_team()
        with st.expander(t("sc_options"), key="sc_options_exp"):
            c1, c2 = st.columns([0.55, 0.45])
            c1.slider(t("sc_years"), 1990, this_year, (2015, this_year), key="sc_years")
            if st.session_state.get("sc_min_tier") not in TIER_OPTIONS:
                st.session_state["sc_min_tier"] = jt.DEFAULT_MIN_TIER
            c2.segmented_control(t("sc_min_tier"), TIER_OPTIONS, key="sc_min_tier", format_func=tier_label,
                                 help=t("sc_min_tier_help"))
        ready = bool(_openalex_key())
        if not ready:
            st.warning(t("sc_no_openalex"))
        if _ask() is None:
            st.caption(t("sc_no_llm_idea"))
        # design review 05/12: one main action; the other ways to add papers sit on its right and open drawers
        from ui.v2 import pending_ui
        row = st.container(horizontal=True, vertical_alignment="center", key="sc_run_row")
        run_clicked = row.button(t("sc_run"), key="sc_run", type="primary", disabled=not ready)
        row.space("stretch")
        pending_ui.scout_buttons(row)
        if run_clicked:
            idea = (st.session_state.get("sc_idea") or "").strip()
            if words < sa.IDEA_MIN_WORDS:
                st.warning(t("sc_idea_too_short", min=sa.IDEA_MIN_WORDS))
                return
            if over:
                st.warning(t("sc_idea_too_long", max=sa.IDEA_MAX_WORDS))
                return
            y0, y1 = st.session_state.get("sc_years", (2015, this_year))
            tier = st.session_state.get("sc_min_tier")
            run = sa.new_run(idea, y0, y1, tier if tier in TIER_OPTIONS else jt.DEFAULT_MIN_TIER)
            st.session_state[THREAD_KEY] = run["thread_id"]
            _start_job(sa.start, run["thread_id"], RUN_STEPS, "intake", run)
            _open_chat("live", run["thread_id"], idea, st.session_state[JOB_KEY])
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


def _follow_job() -> bool:
    """Show the running Scout job (also after a browser refresh). True while it runs: the page waits."""
    jid = st.session_state.get(JOB_KEY)
    if not jid:
        job = bg_jobs.active("scout")
        if job is None:
            return False
        jid = st.session_state[JOB_KEY] = job["job_id"]
        st.session_state[THREAD_KEY] = job["ref"]
    if not st.session_state.get(DRAFT_JOB_KEY):
        dj = bg_jobs.active("draft", st.session_state.get(THREAD_KEY))
        if dj:
            st.session_state[DRAFT_JOB_KEY] = dj["job_id"]
    job = bg_ui.monitor(jid, "scout")
    if job and job["status"] == "running":
        return True
    st.session_state.pop(JOB_KEY, None)
    st.session_state.pop("sc_values", None)          # load the new graph state below
    if job:
        bg_ui.result_note(job)
        if job["status"] != "done":
            try:   # a search that stopped before the review cannot be reviewed: back to the form
                if not sa.snapshot(_graph(), job["ref"]).get("__pending__"):
                    st.session_state.pop(THREAD_KEY, None)
            except Exception:  # noqa: BLE001
                st.session_state.pop(THREAD_KEY, None)
    return False


def render() -> None:
    page_header("🔭", "nav_scout", "sc_caption", step=1, help_page="scout")
    _chat_dialog()
    if _follow_job():
        return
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
        top = st.container(horizontal=True, vertical_alignment="center", key="sc_topic_row")
        top.caption(t("sc_topic_now", topic=values.get("topic", "")))
        if top.button(t("sc_chat_replay"), key="sc_chat_replay", icon=":material/forum:", type="tertiary"):
            _open_chat("replay", thread, values.get("idea") or "")
            st.rerun()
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
    _form()                          # its row holds "Import from Zotero" (FB-72) and "Check new" (FB-66)
    from ui.v2 import pending_ui
    pending_ui.new_check_monitor()   # job card of a running "Check new"
    pending_ui.show_dialog("scout")  # the open drawer, if any
    _shortlist_strip()
