"""Screen 1 of Research EZ Scout: Scout & Shortlist.

FB-95 / FB-96 (05/12): the user writes an idea in plain words -> "Let's chat!" -> the agent team of
core/scout_agent.py (Alvin, MiMi, Leo, Bella; LangGraph supervisor) runs in a background job while a chat
dialog shows each real step as a bubble (ui/v2/scout_chat.py); the run stops at the human review (interrupt) where the user ticks the papers to keep
and may write "What makes you curious about this RQ?"; optional snowball round; kept papers go to the
shortlist used by Screens 2 and 3. A pending review survives a restart (SQLite checkpointer).

Batch 2 (FB-97..FB-112, spec docs/specs/scout-ux-2.md): anchored search (core/scout_relevance.py); prompt examples,
"Let's chat!" and "Search settings" above the team strip; "Chat history" that
reopens any run's table (pending: normal review; done: Keep adds straight to the shortlist); review table
without a tick column: a click on a row opens a popup (paper info, Motivation / Research question with a
Translate button, abstract, Keep + Close); "Filter data" popover inside the scrolling table; no curiosity note, no
"Next" button, no shortlist strip; soap bubbles in the chat dialog.
"""

from __future__ import annotations

import functools
import os
import re
from datetime import date
from typing import Dict, List

import streamlit as st

from core import bg_jobs
from core import journal_tiers as jt
from core import scout_agent as sa
from core import scout_relevance as sr
from core import scout_search as ss
from core import scout_store as store
from core import scout_trends as trends
from ui.v2 import bg_ui
from ui.v2 import scout_chat as chat
from ui.v2.common import go, lang, page_header, section_title, t
from ui.v2.i18n import VI, ZH

THREAD_KEY = "sc_thread"
JOB_KEY = "sc_job"            # the running Scout job (search or save + snowball)
DRAFT_JOB_KEY = "sc_draft_job"  # the running batch draft retry
TIER_OPTIONS = (1, 2, 3, 0)
TOP_N = 10                    # rows shown first in the review table (UX review 04/12)
HIST_KEY = "sc_hist_thread"   # FB-100: the finished run reopened from the chat history (read-only review)
POP_KEY = "sc_pop"            # FB-109: {"thread", "rnd", "iid"} of the paper shown in the popup
LANG_CODE = {VI: "vi", ZH: "zh-TW"}   # FB-108: translate the English drafts into these UI languages


@st.cache_resource(show_spinner=False)
def _checkpointer(db_path: str):
    return sa.open_checkpointer()


def _ask(on_status=None, grounded: bool = False, task: str = "standard"):
    """ask(prompt, schema) with the saved models, or None when no LLM key is set.
    on_status(code, params) receives the llm_try / llm_switch events of core.llm (live feedback).
    grounded: the Key Paper Reader's strict mode (see core.llm.ask_json). After a call, ask.last holds
    (provider, model) so the model can be logged with the fields it wrote."""
    from dotenv import load_dotenv

    from core.llm import ask_json
    from ui.api_settings import current_api_settings
    load_dotenv(override=True)
    api = current_api_settings()
    if not (api.get("openrouter_key") or api.get("gemini_key") or api.get("backup_key")):
        return None

    def ask(prompt, schema):
        extra = {"on_status": on_status, "task": task} if on_status else {"task": task}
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


def _ask_safe(on_status=None, grounded: bool = False, task: str = "standard"):
    """Call _ask with `task`, falling back cleanly if a test double uses the older signature."""
    try:
        return _ask(on_status=on_status, grounded=grounded, task=task)
    except TypeError:
        return _ask(on_status, grounded)


def _graph(on_status=None):
    import core.db as db
    key = _tavily_key()
    web = functools.partial(trends.web_facts, api_key=key) if key else None
    # FB-104 (Hân 05/12): no GDELT news (it often does not answer); OpenAlex counts + Tavily only
    return sa.build_graph(_openalex_key(), _ask_safe(on_status, task="standard"),
                          checkpointer=_checkpointer(db.DB_PATH),
                          news_fetch=None, web_fetch=web,
                          ask_fast=_ask_safe(on_status, task="fast"),
                          confirm_keywords=True)


def tier_label(tier: int) -> str:
    return t(f"sc_tier_{tier}")


def tier_span_label(tier: int) -> str:
    """"Tier 1-2" for a cumulative minimum tier of 2 (counter line)."""
    return t(f"sc_tier_span_{tier}")


def tier_badge(row: Dict) -> str:
    tier = row.get("tier_tier", row.get("tier", 0)) or 0
    signals = _rank_signals(row)
    badge = row.get("tier_badge") or ", ".join(signals[:2])
    if "(est.)" in badge and any(sig.startswith("SJR ") for sig in signals):
        badge = next(sig for sig in signals if sig.startswith("SJR "))
    if tier == 0:
        return f":gray-badge[{badge or t('sc_unranked')}]"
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


def _rank_signals(row: Dict) -> List[str]:
    signals = list(row.get("tier_signals") or row.get("tier_badges") or [])
    if row.get("tier_badge"):
        signals.append(row["tier_badge"])
    if any(sig.startswith("SJR ") for sig in signals):
        signals = [sig for sig in signals if "(est.)" not in sig]
    return list(dict.fromkeys(signals))


def signals_help(row: Dict) -> str:
    signals = _rank_signals(row)
    tier = row.get("tier_tier", row.get("tier", 0)) or 0
    lines = [f"- **T{tier}** · {t(f'sc_rank_t{tier}')}"] if tier in TIER_CHIP else []
    for sig in signals:
        if "(est.)" in sig:
            key = "est"
        elif sig.startswith(("NO-1", "NO-2")):
            key = sig.lower()
        elif sig.startswith(("ABS", "AJG")):
            key = "ajg"
        else:
            key = sig.split()[0].lower()
        label = f"sc_rank_{key}"
        if key in {"est", "sjr", "abdc", "ajg", "ft50", "utd24", "ais-11", "core", "no-1", "no-2", "doaj"}:
            lines.append(f"- **{sig}** · {t(label)}")
    if not lines:
        return t("sc_unranked_help")
    return t("sc_signals", signals=", ".join(signals) or f"T{tier}") + "\n\n" + "\n".join(lines)


# ------------------------------------------------------------------ live log
def _log_line(ev: Dict) -> str:
    return t("ev_" + ev["code"], **(ev.get("params") or {}))


NEXT_NODE = {"intake": "confirm_keywords", "confirm_keywords": "coordinator", "trend_finder": "coordinator",
             "search_openalex": "coordinator", "score_and_draft": "coordinator",
             "snowball": "coordinator", "human_review": "coordinator"}
RUN_STEPS = 11                # intake + confirm_keywords + 4 coordinator turns + 4 workers (+1 when Leo broadens)


class _Cancelled(Exception):
    """Raised between two graph steps when the user pressed Cancel."""


def _start_job(fn, thread_id: str, total: int, first: str, *args, **kw) -> None:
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
            fn(graph, *args, on_node=on_node, **kw)
        except _Cancelled:
            return {"thread_id": thread_id}
        return {"thread_id": thread_id}

    st.session_state[JOB_KEY] = bg_jobs.start("scout", thread_id, total, work)
    st.session_state.pop("sc_values", None)


def _start_drafts(values: Dict, thread_id: str, rows: List[Dict]) -> None:
    """Retry missing drafts in a single background call."""
    ask = _ask_safe(task="fast")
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


# ------------------------------------------------------------------ review table + popup (FB-106, 109, 110, 111; UX-3)
def _kept(thread_id: str, rnd: int) -> Dict[str, bool]:
    return st.session_state.setdefault(f"sc_kept_{thread_id}_{rnd}", {})


def _discarded(thread_id: str, rnd: int) -> Dict[str, bool]:
    """UX-3 (item 8): papers marked Discard in this review. Temporary while the run waits for review (saved with
    the picks on Save); in a finished run reopened from the history they are stored at once (scout_discarded)."""
    return st.session_state.setdefault(f"sc_disc_{thread_id}_{rnd}", {})


def _close_pop(thread_id: str = "", rnd: int = 1) -> None:
    """Close the popup. The popup is opened only by a row button (explicit state), so no later interaction
    (filter, toggle, another popup action) can open it again."""
    st.session_state.pop(POP_KEY, None)


def _open_pop(thread_id: str, rnd: int, iid: str) -> None:
    st.session_state[POP_KEY] = {"thread": thread_id, "rnd": rnd, "iid": iid}


def apply_filters(rows: List[Dict], f: Dict) -> List[Dict]:
    """FB-110 "Filter data": rows that pass every active filter (pure function, tested).
    f: years (y0, y1) or None, seminal, recent, review, abstract, on_topic (bools), tier (0 = any journal;
    1 / 2 / 3 are cumulative: Tier 1, Tier 1-2, Tier 1-3)."""
    out = []
    years = f.get("years")
    for r in rows:
        y = r.get("year")
        badges = set(r.get("badges") or [])
        if years and isinstance(y, int) and not (years[0] <= y <= years[1]):
            continue
        if f.get("seminal") and (r.get("cited_by_count") or 0) <= ss.SEMINAL_CITES:
            continue
        if f.get("recent") and "recent" not in badges:
            continue
        if f.get("review") and not ss.is_review(r):
            continue
        if f.get("abstract") and not r.get("abstract"):
            continue
        if f.get("on_topic") and not r.get("on_topic", True):
            continue
        if f.get("tier") and not jt.passes(int(r.get("tier_tier") or r.get("tier") or 0), int(f["tier"])):
            continue
        out.append(r)
    return out


def _fkey(thread_id: str, rnd: int, name: str) -> str:
    return f"sc_f_{name}_{thread_id}_{rnd}"


def _filters(thread_id: str, rnd: int, shown: List[Dict]) -> Dict:
    """The filter values (the widgets sit above the table and keep their values in session state)."""
    s = st.session_state
    years = [r["year"] for r in shown if isinstance(r.get("year"), int)]
    yk = _fkey(thread_id, rnd, "years")
    rng = s.get(yk)
    full = (min(years), max(years)) if years else None
    return {"years": tuple(rng) if rng and full and tuple(rng) != full else None,
            **{n: bool(s.get(_fkey(thread_id, rnd, n))) for n in ("seminal", "recent", "review", "abstract", "on_topic")},
            "tier": s.get(_fkey(thread_id, rnd, "tier")) or 0}


def _reset_filters(thread_id: str, rnd: int) -> None:
    for n in ("years", "seminal", "recent", "review", "abstract", "on_topic", "tier"):
        st.session_state.pop(_fkey(thread_id, rnd, n), None)


def _tier_pick(key: str, value: int) -> None:
    st.session_state[key] = value


def _tier_picker(key: str, name: str, default: int, label_key: str, help_key: str = "") -> int:
    """UX-3 (item 3): four cumulative buttons "Tier 1 | Tier 2 | Tier 3 | All journals". The chosen level and every
    level below it are shaded (style_v2.css reads the `_sel<level>` suffix of the row's key), so it is clear that
    Tier 2 means Tier 1 + Tier 2. Returns the chosen level (0 = all journals)."""
    cur = st.session_state.get(key)
    if cur not in TIER_OPTIONS:
        cur = st.session_state[key] = default
    help_text = None
    if help_key:
        descriptions = [f"- **T{n}** · {t(f'sc_rank_t{n}')}" for n in TIER_OPTIONS if n]
        help_text = "\n".join(descriptions) + "\n\n" + t(help_key)
    st.markdown(f"**{t(label_key)}**", help=help_text)
    row = st.container(horizontal=True, gap="small", key=f"tierpk_{name}_sel{cur}")
    for n in TIER_OPTIONS:
        row.button(tier_label(n), key=f"tierpk_{name}_btn{n}", on_click=_tier_pick, args=(key, n))
    return cur


def _filter_box(thread_id: str, rnd: int, shown: List[Dict], n: int) -> None:
    years = [r["year"] for r in shown if isinstance(r.get("year"), int)]
    with st.popover(t("sc_filter_title"), key=f"sc_filter_pop_{thread_id}_{rnd}",
                    icon=":material/filter_list:"):
        if years and min(years) < max(years):
            st.slider(t("sc_f_years"), min(years), max(years), (min(years), max(years)),
                      key=_fkey(thread_id, rnd, "years"))
        _tier_picker(_fkey(thread_id, rnd, "tier"), f"f_{thread_id}_{rnd}", 0, "sc_f_tier", "sc_min_tier_help")
        row = st.container(horizontal=True, key=f"sc_filter_row_{thread_id}_{rnd}")
        row.checkbox(t("sc_badge_seminal"), key=_fkey(thread_id, rnd, "seminal"))
        row.checkbox(t("sc_badge_recent"), key=_fkey(thread_id, rnd, "recent"))
        row.checkbox(t("sc_badge_review"), key=_fkey(thread_id, rnd, "review"))
        row.checkbox(t("sc_f_abstract"), key=_fkey(thread_id, rnd, "abstract"))
        if any(r.get("on_topic") is False for r in shown):
            row.checkbox(t("sc_f_on_topic"), key=_fkey(thread_id, rnd, "on_topic"))
        bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_filter_bar_{thread_id}_{rnd}")
        bar.caption(t("sc_f_count", n=n, total=len(shown)))
        bar.button(t("sc_f_reset"), key=f"sc_f_reset_{thread_id}_{rnd}", type="tertiary",
                   on_click=_reset_filters, args=(thread_id, rnd))


# UX-3 (item 5): the review table is built from st.columns (not st.dataframe): long titles and journal names wrap
# instead of being cut off, there is no horizontal scrollbar, and a row click is an explicit button press.
TABLE_COLS = (0.14, 0.07, 0.44, 0.26, 0.09)    # topic match | year | title | journal | tier
TABLE_HEAD = ("sc_col_match", "sc_col_year", "sc_col_title", "sc_col_journal", "sc_col_tier")
TIER_CHIP = {1: ("yellow", "★"), 2: ("blue", "◆"), 3: ("gray", "●")}


def _md_escape(text) -> str:
    """Text for a markdown label (button / markdown) shown literally."""
    out = str(text or "")
    for ch in ("\\", "`", "*", "_", "[", "]", "~", "$", "<", ">", "|"):
        out = out.replace(ch, "\\" + ch)
    return out


def _safe_id(iid: str) -> str:
    return re.sub(r"\W", "_", str(iid))


def _row_state(iid: str, kept: Dict[str, bool], disc: Dict[str, bool]) -> str:
    """"keep" (prefix ✓, faded), "dis" (prefix ✕, faded and struck through), or "new"."""
    if kept.get(iid):
        return "keep"
    return "dis" if disc.get(iid) else "new"


def _tier_chip(row: Dict) -> str:
    tier = int(row.get("tier_tier") or row.get("tier") or 0)
    if tier in TIER_CHIP:
        color, icon = TIER_CHIP[tier]
        return f":{color}-badge[{icon} T{tier}]"
    return ":gray-badge[—]"


def _rows_table(rows: List[Dict], kept: Dict[str, bool], disc: Dict[str, bool], thread_id: str, rnd: int) -> None:
    """Topic match · Year · Title · Journal · Tier. The title is the button that opens the popup. A kept row is
    faded and starts with "✓ "; a discarded row is faded, struck through (CSS text-decoration) and starts with "✕ "."""
    for r in rows:
        iid = r["openalex_id"]
        state = _row_state(iid, kept, disc)
        prefix = {"keep": "✓ ", "dis": "✕ "}.get(state, "")
        tm = r.get("topic_match")
        with st.container(key=f"sc_row_{_safe_id(iid)}_st{state}"):
            c = st.columns(TABLE_COLS, vertical_alignment="center")
            c[0].markdown(f"{round(100 * float(tm))}%" if tm is not None else "—")
            c[1].markdown(str(r.get("year") or "—"))
            c[2].button(prefix + _md_escape(r.get("title") or "?"), key=f"sc_open_{_safe_id(iid)}",
                        type="tertiary", width="stretch", on_click=_open_pop, args=(thread_id, rnd, iid))
            c[3].markdown(_md_escape(r.get("journal") or "?"))
            c[4].markdown(_tier_chip(r))


def _keep_click(thread_id: str, rnd: int, iid: str, history: bool, row: Dict) -> None:
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    run_id = row.get("_run_id") or ""
    if history:   # FB-100: a finished run reopened from the history: straight to the shortlist
        if kept.get(iid):          # "Undo keep": soft delete (the row stays, removed = 1)
            store.set_item(iid, removed=1)
            st.toast(t("sc_hist_removed", title=(row.get("title") or "")[:60]))
            kept[iid] = False
        else:                      # save_kept updates an existing row (no duplicate) and clears removed
            store.save_kept(run_id, [row], {iid: {}})
            store.set_discarded(run_id, iid, False)
            st.toast(t("sc_hist_added", title=(row.get("title") or "")[:60]))
            kept[iid] = True
            disc[iid] = False
    else:
        kept[iid] = not kept.get(iid)
        if kept[iid]:
            disc[iid] = False
    _close_pop(thread_id, rnd)


def _discard_click(thread_id: str, rnd: int, iid: str, history: bool, row: Dict, on: bool) -> None:
    """UX-3 (item 8): Discard / Restore. Pending review: kept in the session until Save. History: stored now."""
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    disc[iid] = on
    if on:
        kept[iid] = False
    if history:
        store.set_discarded(row.get("_run_id") or "", iid, on)
        st.toast(t("sc_hist_discarded" if on else "sc_hist_restored", title=(row.get("title") or "")[:60]))
    _close_pop(thread_id, rnd)


def _usable_translation(r: Dict, code: str):
    """The cached translation when it covers what the paper has (an older cache without the abstract is stale)."""
    cached = store.get_translation(r["openalex_id"], code)
    if not cached:
        return None
    if r.get("motivation") and not cached.get("motivation"):
        return None
    if r.get("abstract") and not cached.get("abstract"):
        return None
    return cached


def _translate_controls(r: Dict, code: str, cached) -> Dict:
    """Handle translation inside the paper dialog fragment and return the active text."""
    if not code or not (r.get("motivation") or r.get("abstract")):
        return {}
    iid = r["openalex_id"]
    on_key = f"sc_tr_on_{iid}_{code}"
    err_key = f"sc_tr_err_{iid}_{code}"
    slot = st.empty()

    def show_original_button():
        return slot.button(t("sc_show_original"), key=f"sc_tr_off_{iid}", type="tertiary",
                           icon=":material/undo:", help=t("sc_translated_note"))

    if cached and st.session_state.get(on_key):
        if not show_original_button():
            return cached
        st.session_state[on_key] = False
        slot.empty()

    from ui.v2 import llm_ui

    ask = _ask_safe(task="fast") if cached is None else None
    error = st.session_state.get(err_key)
    if error:
        with slot.container():
            clicked = llm_ui.error_box(error, f"sc_tr_{iid}")
    elif cached or ask:
        clicked = slot.button(t("sc_translate"), key=f"sc_tr_{iid}", type="tertiary",
                              icon=":material/translate:")
    else:
        return {}
    if not clicked:
        return {}
    if cached is None:
        from core import llm_errors

        try:
            with st.spinner(t("sc_translating")):
                cached = sa.translate_drafts(r.get("motivation") or "", r.get("abstract") or "", code, ask)
            store.save_translation(iid, code, cached["motivation"], cached["abstract"])
        except Exception as exc:  # Keep the English text visible and offer another attempt.
            st.session_state[err_key] = llm_errors.classify_error(exc)
            if not error:
                with slot.container():
                    llm_ui.error_box(st.session_state[err_key], f"sc_tr_{iid}")
            return {}
    st.session_state.pop(err_key, None)
    st.session_state[on_key] = True
    show_original_button()
    return cached


def _draft_motivation(row: Dict) -> None:
    has_abstract = bool(row.get("abstract"))
    ask = _ask_safe(task="fast") if has_abstract else None
    help_text = t("sc_no_abstract_text") if not has_abstract else t("sc_draft_needs_key") if ask is None else None
    iid = row["openalex_id"]
    if st.button(t("sc_draft_motivation"), key=f"sc_draft_one_{iid}", type="tertiary",
                 disabled=ask is None, help=help_text):
        try:
            with st.spinner(t("sc_drafting_motivation")):
                drafts = sa.draft_more([row], ask)
                if drafts.get(iid, {}).get("motivation"):
                    store.save_drafts(row["_run_id"], drafts)
                else:
                    st.caption(t("sc_draft_empty"))
                    return
        except Exception as exc:  # Keep the paper open and allow another attempt.
            from core import llm_errors
            st.warning(t("llm_err_" + llm_errors.classify_error(exc)))
            return
        st.rerun()


def _pop_body(r: Dict, thread_id: str, rnd: int, history: bool, known: set) -> None:
    iid = r["openalex_id"]
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    code = LANG_CODE.get(lang())
    tr = _usable_translation(r, code) if code else None
    st.markdown(f"**{r.get('title') or '?'}**")
    tm = r.get("topic_match")
    st.caption(f"{r.get('first_author') or '?'} ({r.get('year') or '?'}) · {r.get('journal') or '?'} · "
               f"{t('sc_cites', n=r.get('cited_by_count') or 0)} · {t('sc_score', s=r.get('score') or 0)}"
               + (f" · {t('sc_topic_match', p=round(100 * float(tm)))}" if tm is not None else "")
               + (f" · {t('sc_in_shortlist')}" if iid in known else ""))
    terms = [str(x) for x in (r.get("matched_terms") or []) if x]
    if terms:          # FB-97: why the paper counts as on topic
        st.caption(t("sc_matched", terms=", ".join(terms[:4])))
    if r.get("on_topic") is False:
        st.warning(t("sc_off_topic_note"), icon=":material/info:")
    st.markdown(badge_line(r), help=signals_help(r))
    motivation = st.container(height=122, border=False, key=f"sc_pop_motivation_{iid}")
    with st.container(key="sc_pop_translation", gap=None):
        translated = _translate_controls(r, code, tr)
    with motivation:
        if r.get("motivation"):
            text = translated.get("motivation") or r["motivation"]
            st.markdown(f"**{t('sc_motivation')}:** {text}")
            st.caption(t("sc_draft_note"))
        else:
            _draft_motivation(r)
    abstract = translated.get("abstract") or r.get("abstract")
    with st.container(height=230, key=f"sc_pop_abs_{iid}"):
        st.caption(t("sc_abstract"))
        st.write(abstract or t("sc_no_abstract_text"))
        if r.get("doi"):
            st.markdown(f"[doi.org/{r['doi']}](https://doi.org/{r['doi']})")
    bar = st.container(horizontal=True, vertical_alignment="center", key="sc_pop_bar")
    is_kept = bool(kept.get(iid))
    is_disc = bool(disc.get(iid)) and not is_kept
    if is_disc:
        if bar.button(t("sc_restore_btn"), key="sc_pop_restore", type="primary", help=t("sc_restore_help"),
                      icon=":material/restore:"):
            _discard_click(thread_id, rnd, iid, history, r, False)
            st.rerun()
    else:
        label = (t("sc_unkeep_btn") if history else t("sc_kept_btn")) if is_kept else t("sc_keep_btn")
        if bar.button(label, key="sc_pop_keep", type="secondary" if is_kept else "primary", help=t("sc_keep_help"),
                      icon=":material/bookmark_remove:" if is_kept else ":material/bookmark_add:"):
            _keep_click(thread_id, rnd, iid, history, r)
            st.rerun()
        if not is_kept and bar.button(t("sc_discard_btn"), key="sc_pop_discard", help=t("sc_discard_help"),
                                      icon=":material/block:"):
            _discard_click(thread_id, rnd, iid, history, r, True)
            st.rerun()
    if bar.button(t("sc_close_btn"), key="sc_pop_close"):
        _close_pop(thread_id, rnd)
        st.rerun()


def _popup(rows_by_id: Dict[str, Dict], thread_id: str, rnd: int, history: bool, known: set) -> None:
    info = st.session_state.get(POP_KEY) or {}
    if info.get("thread") != thread_id or info.get("rnd") != rnd or info.get("iid") not in rows_by_id:
        return
    from ui.v2 import pending_ui
    if st.session_state.get(CHAT_KEY) or st.session_state.get(pending_ui.DIALOG_KEY):
        return                     # one dialog at a time: the popup waits until the chat / drawer closes
    r = rows_by_id[info["iid"]]
    st.dialog(t("sc_pop_title"), width="large", on_dismiss=functools.partial(_close_pop, thread_id, rnd))(
        functools.partial(_pop_body, r, thread_id, rnd, history, known))()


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
    if node["index"] >= TOP_N:                     # beyond the first rows: show them all
        st.session_state[more_key] = True
    # FB-109: a linked paper opens its popup (thread and round are in the selection key)
    parts = sel_key.split("_", 3)                  # "sc_sel_<thread>_<round>"
    if len(parts) == 4 and parts[3].isdigit():
        st.session_state[POP_KEY] = {"thread": parts[2], "rnd": int(parts[3]), "iid": node["id"]}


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


def _llm_banner(values: Dict, thread_id: str) -> None:
    """UX-3 / item 10: when the AI part of this run failed (intake fell back to the raw idea, or the Motivation
    drafts failed) say why in plain words, with Retry and "Add a backup key". The OpenAlex table stays."""
    hit = None
    for ev in values.get("log") or []:
        if ev.get("code") in ("sc_intake_fallback", "sc_drafts_failed") and (ev.get("params") or {}).get("llm_code"):
            hit = ev
    if not hit:
        return
    try:
        from ui.v2 import llm_ui
    except ImportError:
        return
    code = hit["params"]["llm_code"]
    st.caption(t("llm_where_" + ("intake" if hit["code"] == "sc_intake_fallback" else "drafts")))
    if llm_ui.error_box(code, f"sc_llm_{thread_id}"):
        if hit["code"] == "sc_drafts_failed":
            shown = store.with_drafts(values.get("run_id") or "", values.get("shown") or [])
            _start_drafts(values, thread_id, shown)
        else:
            _launch(values.get("idea") or "", values.get("year_from"), values.get("year_to"),
                    int(values.get("min_tier") or 0))
        st.rerun()


def _review(values: Dict, thread_id: str, history: bool = False) -> None:
    """The review table. history = a finished run reopened from the chat history (FB-100): no save bar,
    Keep adds the paper straight to the shortlist."""
    pending = values.get("__pending__") or {}
    run_id = values.get("run_id") or ""
    shown: List[Dict] = store.with_drafts(run_id, values.get("shown") or [])
    for r in shown:
        r["_run_id"] = run_id
    counts = values.get("counts") or {}
    rnd = pending.get("round", 1) if not history else (values.get("round") or 1)
    if rnd == 2:
        st.subheader(t("sc_review_title_snow"))
    if history:
        from ui.v2 import pending_ui
        run = store.get_run(run_id) or {}
        st.info(t("sc_hist_view", name=pending_ui.history_name(run) if run else values.get("topic", "")))
    if not history:
        _llm_banner(values, thread_id)
    if rnd == 2:
        st.caption(t("sc_snow_help"))
    if not shown:
        st.info(t("sc_nothing_shown"))
    known = store.known_ids()
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    if history:   # a finished run: the shortlist and the stored discards are the truth
        active = {i["item_id"] for i in store.list_shortlist()}
        stored = store.list_discarded(run_id)
        for r in shown:
            iid = r["openalex_id"]
            kept[iid] = iid in active
            disc[iid] = iid in stored and iid not in active
    filtered = apply_filters(shown, _filters(thread_id, rnd, shown))
    more_key = f"sc_more_{thread_id}_{rnd}"
    sel_key = f"sc_sel_{thread_id}_{rnd}"
    rows = []
    if shown:
        with st.container(height=430, key=f"sc_rtable_{thread_id}_{rnd}", gap=None):
            with st.container(key="sc_table_sticky", gap=None):
                with st.container(key="sc_table_toolbar", horizontal=True, vertical_alignment="center"):
                    _filter_box(thread_id, rnd, shown, len(filtered))
                    more = len(filtered) > TOP_N and st.toggle(
                        t("sc_show_more", n=len(filtered) - TOP_N), key=more_key)
                with st.container(key="sc_table_header", gap=None):
                    head = st.columns(TABLE_COLS, vertical_alignment="center")
                    for col, key in zip(head, TABLE_HEAD):
                        col.markdown(f"**{t(key)}**")
            rows = filtered if more else filtered[:TOP_N]
            if rows:
                _rows_table(rows, kept, disc, thread_id, rnd)
            else:
                st.info(t("sc_f_empty"))
    if rnd == 1 and counts:
        st.caption(t("sc_counter", shown=len(rows), after=counts.get("after_tier", 0), unique=counts.get("unique", 0),
                     tier=tier_span_label(int(values.get("min_tier") or 0)), seconds=counts.get("seconds") or "?",
                     cost=counts.get("cost_usd") or 0))
        if counts.get("from_cache"):
            st.info(t("sc_from_cache"))
        queries = values.get("queries") or []
        if queries:
            with st.expander(t("sc_queries_used", n=len(queries)), key=f"sc_queries_{thread_id}_{rnd}"):
                st.markdown("\n".join(f"- `{q}`" for q in queries))
    if not history and (dj := st.session_state.get(DRAFT_JOB_KEY)):
        job = bg_ui.monitor(dj, "draft")
        if job and job["status"] != "running":
            st.session_state.pop(DRAFT_JOB_KEY, None)
            bg_ui.result_note(job)
    if rnd == 2 and rows:      # full width under the table
        _citation_map(values, shown, thread_id, sel_key, more_key)
    _popup({r["openalex_id"]: r for r in shown}, thread_id, rnd, history, known)
    if history:
        return
    # FB-111: no curiosity note any more (the column stays for older notes)
    shown_ids = {r["openalex_id"] for r in shown}
    keep = {iid: {} for iid, on in kept.items() if on and iid in shown_ids}
    discard = [iid for iid, on in disc.items() if on and iid in shown_ids and iid not in keep]
    # UX-3 (item 9): the snowball switch is gone from Screen 1 (core code kept for the Library screen); Save always
    # resumes human_review -> persist_library
    bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_savebar_{thread_id}_{rnd}")
    save = bar.button(t("sc_save_picks", n=len(keep)), key=f"sc_save_{thread_id}_{rnd}", type="primary")
    bar.button(t("sc_new_search"), key="sc_new_search", on_click=_new_search)
    if save:
        _start_job(sa.resume, thread_id, 3, "coordinator", thread_id, keep, False, discard=discard)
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


def _chat_state(info: Dict) -> Dict:
    """Snapshot of the thread in the chat dialog (loaded when the background job pauses or finishes)."""
    values = st.session_state.get("sc_values")
    thread = info.get("thread") or st.session_state.get(THREAD_KEY) or ""
    if values is None and thread:
        try:
            values = sa.snapshot(_graph(), thread)
            st.session_state["sc_values"] = values
        except Exception:  # noqa: BLE001
            values = {}
    return values or {}


def _chat_events(info: Dict) -> tuple:
    """(events, running, current_node, values) of the chat: live job while running, else full checkpoint log."""
    if info.get("mode") == "live" and info.get("job"):
        job = bg_jobs.get(info["job"]) or {}
        if job.get("status") == "running":
            return job.get("log") or [], True, job.get("current") or "", {}
        values = _chat_state(info)
        return values.get("log") or job.get("log") or [], False, "", values
    values = _chat_state(info)
    return values.get("log") or [], False, "", values


def _collect_keywords(pills_val, custom_raw: str) -> List[str]:
    """Combine selected pills + optional comma/semicolon-separated custom English keywords (deduped)."""
    chosen = list(pills_val or []) if isinstance(pills_val, (list, tuple)) else ([pills_val] if pills_val else [])
    typed = [x.strip() for x in re.split(r"[,;\n]+", str(custom_raw or "")) if x.strip()]
    return sr.clean_keywords([*chosen, *typed], limit=10)


def _keyword_picker(thread_id: str, idea: str, pending: Dict) -> None:
    """Section 12 HITL #1: choose 1–2 English keywords (st.pills + optional custom input)."""
    options = list(pending.get("options") or [])
    max_kw = int(pending.get("max") or sa.MAX_KEYWORDS)
    pills_key = f"sc_kw_pills_{thread_id}"
    custom_key = f"sc_kw_custom_{thread_id}"
    with st.container(border=True, key=f"sc_kw_box_{thread_id}"):
        st.markdown(f"**{t('sc_kw_title')}**")
        st.caption(t("sc_kw_help"))
        if pills_key not in st.session_state and options:
            st.session_state[pills_key] = [options[0]]
        picked_pills = st.pills(t("sc_kw_pills"), options, selection_mode="multi", key=pills_key) if options else []
        custom_txt = st.text_input(t("sc_kw_custom"), key=custom_key, placeholder=t("sc_kw_custom_ph"))
        combined = _collect_keywords(picked_pills, custom_txt)
        valid = 1 <= len(combined) <= max_kw
        if len(combined) == 0:
            st.caption(f":orange[{t('sc_kw_need_one')}]")
        elif len(combined) > max_kw:
            st.warning(t("sc_kw_too_many", n=len(combined), max=max_kw))
        else:
            st.caption(t("sc_kw_selected", n=len(combined), max=max_kw, kw=sr.PAIR_SEP.join(combined)))
        bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_kw_bar_{thread_id}")
        if bar.button(t("sc_kw_confirm"), key="sc_kw_confirm", type="primary", disabled=not valid):
            prev_msgs = len(chat.chat_messages((st.session_state.get("sc_values") or {}).get("log") or [], idea))
            _start_job(sa.resume_keywords, thread_id, RUN_STEPS, "confirm_keywords", thread_id, combined[:max_kw])
            st.session_state[CHAT_KEY] = {"mode": "live", "job": st.session_state[JOB_KEY],
                                          "thread": thread_id, "idea": idea, "shown": prev_msgs}
            st.rerun()
        if bar.button(t("sc_chat_close"), key="sc_kw_later"):
            _close_chat()
            st.rerun()


def _chat_body() -> None:
    info = st.session_state.get(CHAT_KEY) or {}

    def body():
        events, running, current, values = _chat_events(info)
        pending = (values.get("__pending__") or {}) if not running else {}
        p_kind = pending.get("kind") or ("review" if pending else None)
        msgs = chat.chat_messages(events, info.get("idea") or values.get("idea") or "")
        if info.get("mode") == "replay" or p_kind == "keywords":
            n = len(msgs)
        else:
            n = min(len(msgs), int(info.get("shown") or 0) + CHAT_STEP)
        info["shown"] = n
        backlog = n < len(msgs)
        typing = sa.AGENT_OF.get(current) if running and current != "confirm_keywords" else None
        if backlog:
            typing = msgs[n]["who"]
        done = chat.nodes_done(events)
        note = chat.typing_note(events) if running and not backlog else ""
        hitl = p_kind if not (running or backlog) else None
        waiting_for_intake = running and current in ("", "intake") and "intake" not in done
        active = current if running or backlog else None
        st.html(chat.graph_strip_html(done, "intake" if waiting_for_intake else active, hitl=hitl))
        with st.container(height=410, key="sc_chat_scroll", autoscroll=True):
            st.html(chat.chat_html(msgs[:n], typing, note))
            if waiting_for_intake:
                st.caption(t("sc_chat_bubble_hint"))
            if hitl == "keywords":
                _keyword_picker(info.get("thread") or st.session_state.get(THREAD_KEY) or "",
                                info.get("idea") or values.get("idea") or "", pending)
                return
            row = st.container(horizontal=True, vertical_alignment="center", key="sc_chat_bar")
            if running:
                row.caption(t("sc_chat_leave_ok"))
            elif not backlog:
                n_rows = len(values.get("shown") or []) if p_kind == "review" else 0
                label = t("sc_chat_see", n=n_rows) if n_rows else t("sc_chat_close")
                if row.button(label, key="sc_chat_see", type="primary"):
                    _close_chat()
                    st.rerun()
        if running or backlog:
            st.session_state[CHAT_KEY] = info

    events_now, running_now, _, _ = _chat_events(info)
    live = info.get("mode") == "live" and (running_now or int(info.get("shown") or 0) < len(
        chat.chat_messages(events_now, info.get("idea") or "")))
    chat.render_bubbles(t("sc_chat_hide"))             # FB-112: outside the fragment, so the bubbles keep floating between ticks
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


def _launch(idea: str, y0, y1, tier: int) -> None:
    """Start a new agent run for an idea (Let's chat! and the intake "Retry" button)."""
    run = sa.new_run(idea, y0, y1, tier)
    st.session_state[THREAD_KEY] = run["thread_id"]
    st.session_state.pop(HIST_KEY, None)
    st.session_state.pop("sc_values", None)
    _start_job(sa.start, run["thread_id"], RUN_STEPS, "intake", run)
    _open_chat("live", run["thread_id"], idea, st.session_state[JOB_KEY])


def _form() -> None:
    this_year = date.today().year
    with st.container(border=True, key="sc_form"):
        section_title(t("sc_idea_title"), "sc_idea_help", "sc_idea")
        st.text_area(t("sc_idea_title"), key="sc_idea", height=130, max_chars=sa.IDEA_MAX_CHARS,
                     placeholder=t("sc_idea_ph"), label_visibility="collapsed")
        idea_now = st.session_state.get("sc_idea") or ""
        words, chars = sa.idea_words(idea_now), sa.idea_chars(idea_now)
        over = chars > sa.IDEA_MAX_CHARS
        meta = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                            key="sc_idea_meta")
        meta.caption(t("sc_idea_tip"), width="content")
        meta.caption((":red[{}]" if over else "{}").format(t("sc_idea_words", n=chars, max=sa.IDEA_MAX_CHARS)),
                     width="content")
        ready = bool(_openalex_key())
        if not ready:
            st.warning(t("sc_no_openalex"))
        if _ask() is None:
            st.caption(t("sc_no_llm_idea"))
        row = st.container(horizontal=True, vertical_alignment="center", key="sc_run_row")
        run_clicked = row.button(t("sc_run"), key="sc_run", type="primary", disabled=not ready)
        with row.popover(t("sc_options"), icon=":material/tune:", key="sc_options_pop"):
            st.slider(t("sc_years"), 1990, this_year, (2015, this_year), key="sc_years")
            _tier_picker("sc_min_tier", "sc_min_tier", jt.DEFAULT_MIN_TIER, "sc_min_tier", "sc_min_tier_help")
        for i, key in enumerate(EXAMPLES, 1):
            row.button(t(f"sc_example_{i}"), key=f"sc_example_{i}", type="tertiary",
                       on_click=_fill_example, args=(key,))
        st.caption(t("sc_team_title"))
        chat.render_team()
        if run_clicked:
            idea = idea_now.strip()
            if words < sa.IDEA_MIN_WORDS:
                st.warning(t("sc_idea_too_short", min=sa.IDEA_MIN_WORDS))
                return
            if over:
                st.warning(t("sc_idea_too_long", max=sa.IDEA_MAX_CHARS))
                return
            y0, y1 = st.session_state.get("sc_years", (2015, this_year))
            tier = st.session_state.get("sc_min_tier")
            _launch(idea, y0, y1, tier if tier in TIER_OPTIONS else jt.DEFAULT_MIN_TIER)
            st.rerun()


def open_history(thread_id: str) -> None:
    """FB-100: "Reopen" in the Chat history page: show that run's review table (or resume pending HITL) on Screen 1."""
    from ui.v2 import pending_ui
    pending_ui.close_dialog()
    st.session_state[THREAD_KEY] = thread_id
    st.session_state.pop("sc_values", None)
    st.session_state.pop(CHAT_KEY, None)
    st.session_state.pop(POP_KEY, None)
    try:
        snap = sa.snapshot(_graph(), thread_id)
    except Exception:  # noqa: BLE001
        snap = {}
    pend = snap.get("__pending__") or {}
    if pend.get("kind") == "keywords":
        st.session_state.pop(HIST_KEY, None)
        _open_chat("live", thread_id, snap.get("idea") or "")
    elif pend:
        st.session_state.pop(HIST_KEY, None)
    else:
        st.session_state[HIST_KEY] = thread_id


def _new_search() -> None:
    for k in (THREAD_KEY, "sc_values", HIST_KEY, POP_KEY):
        st.session_state.pop(k, None)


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
    page_header("🔭", "nav_scout", "sc_caption", step=1, help_page="scout", show_kpi=False)   # UX-3: KPI cards move to Library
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
        pend = values.get("__pending__") or {}
        if pend.get("kind") == "keywords":
            st.info(t("sc_kw_banner"))
            bar = st.container(horizontal=True, vertical_alignment="center", key="sc_kw_page_bar")
            if bar.button(t("sc_kw_open_btn"), key="sc_kw_reopen", type="primary", icon=":material/forum:"):
                _open_chat("live", thread, values.get("idea") or "")
                st.rerun()
            bar.button(t("sc_new_search"), key="sc_new_search_kw", on_click=_new_search)
            return
        top = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                           key="sc_topic_row")
        top.caption(t("sc_topic_now", topic=values.get("topic", "")), width="content")
        if top.button(t("sc_chat_replay"), key="sc_chat_replay", icon=":material/forum:", type="tertiary"):
            _open_chat("replay", thread, values.get("idea") or "")
            st.rerun()
        _review(values, thread)
        return
    if thread and values and not values.get("__next__"):
        if st.session_state.get(HIST_KEY) == thread:       # FB-100: a finished run reopened from the history
            if values.get("shown"):
                _review(values, thread, history=True)
            else:
                st.info(t("pf_hist_missing"))
            st.button(t("sc_hist_back"), key="sc_hist_back", on_click=_new_search, icon=":material/arrow_back:")
            return
        _done(values)
        st.button(t("sc_new_search"), key="sc_new_search2", on_click=_new_search)
    _form()
    # FB-101: no shortlist strip (a Library screen is planned)


# ------------------------------------------------------------------ sidebar sub-pages of Screen 1 (UX-3, item 11)
def render_history() -> None:
    """Sidebar sub-item "Chat history": date filter, earlier runs, "Reopen" (back to Screen 1 with that run's table)
    and the "Check new papers" section, full width."""
    from ui.v2 import pending_ui
    page_header("🕘", "nav_scout_history", "sc_hist_page_caption", step=1, show_kpi=False)
    pending_ui.history_page()


def render_zotero() -> None:
    """Sidebar sub-item "Import from Zotero": connect, pick a collection, preview and add, full width."""
    from ui.v2 import pending_ui
    page_header("📥", "nav_scout_zotero", "sc_zi_page_caption", step=1, show_kpi=False)
    pending_ui.zotero_page()
