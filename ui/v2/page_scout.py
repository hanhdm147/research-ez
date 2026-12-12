"""Screen 1 of Research EZ: Scout & Shortlist.

FB-95 / FB-96 (05/12): the user writes an idea in plain words -> "Let's chat!" -> the agent team of
core/scout_agent.py (Alvin, MiMi, Leo, Bella; LangGraph supervisor) runs in a background job while a chat
dialog shows each real step as a bubble (ui/v2/scout_chat.py); the run stops at the human review (interrupt) where the user ticks the papers to keep
and may write "What makes you curious about this RQ?"; optional snowball round; kept papers go to the
shortlist used by Screens 2 and 3. A pending review survives a restart (SQLite checkpointer).

Batch 2 (FB-97..FB-112, spec docs/specs/archive/scout-ux-2.md): anchored search (core/scout_relevance.py); prompt examples,
"Let's chat!" and "Search settings" above the team strip; "Chat history" that
reopens any run's table (pending: normal review; done: Keep adds straight to the shortlist); review table
without a tick column: a click on a row opens a popup (paper info, Motivation / Research question with a
Translate button, abstract, Keep + Close); "Filter data" popover inside the scrolling table; no curiosity note, no
"Next" button, no shortlist strip; soap bubbles in the chat dialog.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from html import escape
from urllib.parse import quote
import functools
import os
import re
from datetime import date
from typing import Dict, List

import streamlit as st

from core import llm_speed_guard as speed
from core import abstract_enricher, bg_jobs
from core import journal_tiers as jt
from core import scout_agent as sa
from core import scout_field as radar
from core import scout_relevance as sr
from core import scout_search as ss
from core import scout_store as store
from core import scout_trends as trends
from ui.v2 import bg_ui
from ui.v2 import scout_chat as chat
from ui.v2.common import PENDING_KEY, go, lang, open_view, t, page_header_card
from ui.v2.i18n import VI, ZH, translate

THREAD_KEY = "sc_thread"
JOB_KEY = "sc_job"            # the running Scout job (search or save + snowball)
DRAFT_JOB_KEY = "sc_draft_job"  # the running batch draft retry
TIER_OPTIONS = (1, 2, 3, 0)
TOP_N = 12                    # rows shown first in the review table (UX review 04/12)
HIST_KEY = "sc_hist_thread"   # FB-100: the finished run reopened from the chat history (read-only review)
POP_KEY = "sc_pop"            # FB-109: {"thread", "rnd", "iid"} of the paper shown in the popup
MOTIVATION_LANG = {VI: "Vietnamese", ZH: "Traditional Chinese (Taiwan)"}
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
                          confirm_keywords=True, speed_models=speed.configured_model_calls, tavily_key=key,
                          draft_language=MOTIVATION_LANG.get(lang(), "English"),
                          on_stage_change=(lambda stage: on_status("speed_stage", {"stage": stage}))
                          if on_status else None)


def tier_label(tier: int) -> str:
    return t(f"sc_tier_{tier}")


def tier_span_label(tier: int) -> str:
    """"Tier 1-2" for a cumulative minimum tier of 2 (counter line)."""
    return t(f"sc_tier_span_{tier}")


def tier_badge(row: Dict) -> str:
    tier = row.get("tier_tier", row.get("tier", 0)) or 0
    if tier == 0:
        return f":gray-badge[{t('sc_unranked')}]"
    color, icon = TIER_CHIP[tier]
    return f":{color}-badge[{icon} {tier_label(tier)}]"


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
    lines = [f"- **{tier_label(tier)}** · {t(f'sc_rank_t{tier}')}"] if tier in TIER_CHIP else []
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
    return t("sc_signals", signals=", ".join(signals) or tier_label(tier)) + "\n\n" + "\n".join(lines)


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
    st.session_state.pop("sc_pop_abstract_key", None)
    st.session_state.pop("sc_pop_abstract_job", None)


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
        if f.get("field") and r.get("matched_field") != f["field"]:
            continue
        if f.get("journal") and r.get("journal") != f["journal"]:
            continue
        if f.get("exact_tier") and (r.get("tier_tier") or r.get("tier") or 0) != f["exact_tier"]:
            continue
        if f.get("tier") and not jt.passes(int(r.get("tier_tier") or r.get("tier") or 0), int(f["tier"])):
            continue
        if f.get("pdf") and not r.get("oa_pdf_url"):
            continue
        if f.get("title", "").strip().casefold() not in (r.get("title") or "").casefold():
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
    for n in ("years", "seminal", "recent", "review", "abstract", "on_topic", "tier", "pdf", "title",
              "field", "journal", "exact_tier", "group"):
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
        descriptions = [f"- **{tier_label(n)}** · {t(f'sc_rank_t{n}')}" for n in TIER_OPTIONS if n]
        help_text = "\n".join(descriptions) + "\n\n" + t(help_key)
    st.markdown(f"**{t(label_key)}**", help=help_text)
    row = st.container(horizontal=True, gap="small", key=f"tierpk_{name}_sel{cur}")
    for n in TIER_OPTIONS:
        row.button(tier_label(n), key=f"tierpk_{name}_btn{n}", on_click=_tier_pick, args=(key, n))
    return cur


def _inline_filters(thread_id, rnd, shown, values):
    def key(name):
        return _fkey(thread_id, rnd, name)

    years = sorted({r["year"] for r in shown if isinstance(r.get("year"), int)})
    tiers = (0, 1, 2, 3)
    tier_counts = {n: len(apply_filters(shown, {"tier": n})) for n in tiers}
    labels = {n: f"{'T' + str(n) if n else t('sc_f_all')} {tier_counts[n]}" for n in tiers}
    queries = values.get("queries") or []
    counts = values.get("counts") or {}
    field_criteria = values.get("field_criteria") or {}
    grouped = False
    with st.container(key="b5_filters", horizontal=True, vertical_alignment="center", gap="small"):
        st.pills(t("sc_f_tier"), tiers, default=0, format_func=labels.__getitem__,
                 key=key("tier"), label_visibility="collapsed", help=t("sc_min_tier_help"))
        if len(years) > 1:
            a, b = st.session_state.get(key("years"), (years[0], years[-1]))
            st.select_slider(t("b5_year", a=a, b=b), options=years, value=(years[0], years[-1]),
                             key=key("years"), width=130)
        st.toggle(t("b5_pdf"), key=key("pdf"))
        st.text_input(t("b5_title_filter"), key=key("title"), placeholder=t("b5_title_filter"),
                      label_visibility="collapsed", width=146)
        filters = _filters(thread_id, rnd, shown)
        filters.update(pdf=st.session_state[key("pdf")], title=st.session_state[key("title")])
        count_slot = st.empty()
        with st.popover(t("b5_queries", n=len(queries)), key=f"sc_queries_{thread_id}_{rnd}"):
            if field_criteria:
                field_filters, grouped = _field_toolbar(thread_id, rnd, shown, field_criteria.get("fields") or [])
                filters.update(field_filters)
            filtered = apply_filters(shown, filters)
            # the toggle itself sits under the table rows, so hidden papers can be found
            more = bool(field_criteria) or st.session_state.get(f"sc_more_{thread_id}_{rnd}", False)
            if counts:
                st.caption(t("sc_counter", shown=len(filtered), after=counts.get("after_tier", 0),
                             unique=counts.get("unique", 0),
                             tier=tier_span_label(int(values.get("min_tier") or 0)),
                             seconds=counts.get("seconds") or "?",
                             cost=f"{float(counts.get('cost_usd') or 0):.4f}"))
                if counts.get("from_cache"):
                    st.info(t("sc_from_cache"))
            for query in queries:
                st.markdown("- " + _md_escape(query))
            if not field_criteria:
                for name, label in (("seminal", "sc_badge_seminal"), ("recent", "sc_badge_recent"),
                                    ("review", "sc_badge_review"), ("abstract", "sc_f_abstract"),
                                    ("on_topic", "sc_f_on_topic")):
                    if name != "on_topic" or any(r.get("on_topic") is False for r in shown):
                        st.checkbox(t(label), key=key(name))
            st.button(t("sc_f_reset"), key=f"sc_f_reset_{thread_id}_{rnd}", type="tertiary",
                      on_click=_reset_filters, args=(thread_id, rnd))
        count_slot.caption(t("b5_result_one" if len(shown) == 1 else "sc_f_count",
                             n=len(filtered), total=len(shown)), width="content")
    return filtered, grouped, more


def _field_toolbar(thread_id, rnd, shown, selected_fields):
    def key(name):
        return _fkey(thread_id, rnd, name)

    fields = list(dict.fromkeys([*selected_fields, *(r["matched_field"] for r in shown if r.get("matched_field"))]))
    journals = Counter(r["journal"] for r in shown if r.get("journal"))
    a, b, c, d = st.columns((1.15, 1.6, 1, 1.25), vertical_alignment="bottom")
    all_label = t("sc_f_all")
    field = a.selectbox(t("sc_field_fields"), ["", *fields], format_func=lambda x: x or all_label,
                        key=key("field"))
    journal = b.selectbox(t("sc_f_journal"), ["", *sorted(journals)],
                          format_func=lambda x: f"{x} ({journals[x]})" if x else all_label, key=key("journal"))
    tier = c.selectbox(t("sc_f_tier"), (0, 1, 2, 3), format_func=lambda x: f"T{x}" if x else all_label,
                       key=key("exact_tier"))
    grouped = d.toggle(t("sc_f_group"), value=True, key=key("group"), help=t("sc_f_flat"))
    row = st.container(horizontal=True, vertical_alignment="center", gap="small")
    flags = {name: row.checkbox(t(label), key=key(name)) for name, label in (
        ("abstract", "sc_f_abstract"), ("review", "sc_badge_review"),
        ("seminal", "sc_f_classic"), ("recent", "sc_f_recent"))}
    return dict(flags, field=field, journal=journal, exact_tier=tier), grouped


def group_journals(rows, mode):
    groups = defaultdict(list)
    for row in rows:
        groups[row.get("journal") or ""].append(row)
    ranked = sorted(groups.items(), key=lambda item: (
        -len(item[1]), -max(r.get("sjr") or 0 for r in item[1]), item[0].casefold()))
    return [(journal, sorted(papers, key=lambda row: radar.sort_key(row, mode), reverse=True))
            for journal, papers in ranked]


def _paper_topics(paper):
    out = []
    for key in ("radar_topics", "topics", "concepts"):
        for topic in paper.get(key) or []:
            title = (topic.get("display_name") if isinstance(topic, dict) else str(topic)) or ""
            if title.strip() and title.strip() not in out:
                out.append(title.strip())
    return out[:3]


def _preview_excerpt(text, limit):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    clipped = text[:limit - 1]
    if " " in clipped and text[limit - 1] != " ":
        clipped = clipped.rsplit(" ", 1)[0]
    return clipped.rstrip(" ,;:.-!?，。；：！？") + "…"


def build_hover_preview(paper, has_ai_key, lang):
    """Build short HTML-safe preview strings without touching services or session state."""
    motivation = str(paper.get("motivation") or "").strip()
    summary = str(paper.get("s2_tldr") or paper.get("abstract") or "").strip()
    if motivation:
        kind, label, content, hint = "motivation", "sc_hover_motivation", _preview_excerpt(motivation, 240), ""
    elif summary:
        sentences = re.split(r"(?<=[.!?])\s+|(?<=[。！？])", summary, maxsplit=2)
        kind, label, content = "snippet", "sc_hover_snippet", _preview_excerpt(" ".join(sentences[:2]), 220)
        hint = translate(lang, "sc_hover_ai" if has_ai_key else "sc_hover_abstract")
    elif topics := _paper_topics(paper):
        kind, label, content = "topics", "sc_hover_topics", _preview_excerpt(" · ".join(topics), 200)
        hint = translate(lang, "sc_hover_doi")
    else:
        return None
    return dict(kind=kind, label=escape(translate(lang, label)), content=escape(content), hint=escape(hint))


_HOVER_SCRIPT = """<script id="sc-preview-code">
(() => {
  if (window.scoutTitlePreview) return;
  window.scoutTitlePreview = true;
  let active = null, timer, bubble;
  const hide = () => {
    clearTimeout(timer);
    bubble?.remove();
    active = null;
  };
  document.addEventListener('pointerover', event => {
    const button = event.target.closest('button');
    const cell = button?.closest('[class*="st-key-sc_open_"]');
    const key = cell && Array.from(cell.classList).find(name => name.startsWith('st-key-sc_open_'));
    const preview = key && document.getElementById('sc-preview-' + key.slice('st-key-sc_open_'.length));
    if (!preview || button === active || event.pointerType === 'touch') return;
    hide();
    active = button;
    timer = setTimeout(() => {
      if (!button.isConnected || !button.matches(':hover')) return hide();
      bubble = document.createElement('div');
      bubble.className = 'sc-preview-bubble';
      bubble.setAttribute('aria-hidden', 'true');
      bubble.append(...Array.from(preview.children, child => child.cloneNode(true)));
      document.body.append(bubble);
      const rect = button.getBoundingClientRect();
      const left = Math.max(10, Math.min(rect.left + 4, innerWidth - bubble.offsetWidth - 10));
      const above = rect.bottom + bubble.offsetHeight + 10 > innerHeight;
      bubble.classList.toggle('sc-preview-above', above);
      bubble.style.left = left + 'px';
      bubble.style.top = Math.max(8, above ? rect.top - bubble.offsetHeight - 9 : rect.bottom + 9) + 'px';
      bubble.style.setProperty('--sc-preview-arrow', Math.max(12, Math.min(32, rect.left + 24 - left)) + 'px');
    }, 275);
  });
  document.addEventListener('pointerout', event => {
    if (active?.contains(event.target) && !active.contains(event.relatedTarget)) hide();
  });
  document.addEventListener('pointerdown', hide);
  document.addEventListener('scroll', hide, true);
  window.addEventListener('resize', hide);
})();
</script>"""


def _render_hover(rows):
    has_ai = bool(speed.discover_configured_candidates())
    language = lang()
    previews = []
    for row in rows:
        preview = build_hover_preview(row, has_ai, language)
        if preview:
            iid = _safe_id(row["openalex_id"])
            previews.append(f'<div id="sc-preview-{iid}"><strong>{preview["label"]}</strong>'
                            f'<span>{preview["content"]}</span><small>{preview["hint"]}</small></div>')
    if previews:
        st.html('<div hidden class="sc-preview-data">' + "".join(previews) + '</div>', width="content")
        st.html(_HOVER_SCRIPT, unsafe_allow_javascript=True, width="content")


# UX-3 (item 5): the review table is built from st.columns (not st.dataframe): long titles and journal names wrap
# instead of being cut off, there is no horizontal scrollbar, and a row click is an explicit button press.
TABLE_COLS = (0.13, 0.065, 0.405, 0.22, 0.09, 0.09)    # topic fit | year | title | journal | tier | picked
TABLE_HEAD = ("b5_match", "sc_col_year", "sc_col_title", "sc_col_journal", "sc_col_tier", "b5_picked")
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
        return f":{color}-badge[{icon} {tier_label(tier)}]"
    return ":gray-badge[—]"


def _topic_scored() -> bool:
    """FB-168: without an AI key the idea is not turned into keywords, so a topic percentage would mislead."""
    return bool(speed.discover_configured_candidates())


def _rows_table(rows: List[Dict], kept: Dict[str, bool], disc: Dict[str, bool], thread_id: str, rnd: int,
                radar_mode: str = "") -> None:
    """The title opens the details. The Picked column displays the review decision. A kept row is
    faded and starts with "✓ "; a discarded row is faded, struck through (CSS text-decoration) and starts with "✕ "."""
    scored = _topic_scored()
    for r in rows:
        iid = r["openalex_id"]
        state = _row_state(iid, kept, disc)
        prefix = {"keep": "✓ ", "dis": "✕ "}.get(state, "")
        tm = r.get("topic_match")
        with st.container(key=f"sc_row_{_safe_id(iid)}_st{state}"):
            c = st.columns(TABLE_COLS, vertical_alignment="center")
            if radar_mode:
                c[0].markdown(str(r.get("radar_metric", "—")))
            elif not scored:
                c[0].markdown("—")
            else:
                c[0].markdown(f"{round(100 * float(tm))}%" if tm is not None else "—")
            c[1].markdown(str(r.get("year") or "—"))
            c[2].button(prefix + _md_escape(r.get("title") or "?"), key=f"sc_open_{_safe_id(iid)}",
                        type="tertiary", width="stretch", on_click=_open_pop, args=(thread_id, rnd, iid))
            c[3].markdown(_md_escape(r.get("journal") or "?"))
            c[4].markdown(_tier_chip(r))
            c[5].markdown("✓ " + t("sc_keep_btn") if state == "keep" else "—")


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


def _motivation_key(row):
    return (row.get("_run_id"), abstract_enricher.paper_key(row), lang())


def _prepare_popup(row, field_scan, enrichment_pending=False):
    row = dict(row)
    if row.get("abstract"):
        row["badges"] = [badge for badge in row.get("badges", []) if badge != "no_abstract"]
    if not field_scan or row.get("motivation"):
        return row, ""
    cache = st.session_state.setdefault("sc_popup_motivations", {})
    key = _motivation_key(row)
    if cache.get(key):
        row["motivation"] = cache[key]
        return row, ""
    if _ask_safe(task="fast") is None:
        return row, "sc_draft_locked"
    evidence = row.get("abstract") or row.get("s2_tldr")
    if not evidence:
        return row, "sc_abstract_lookup" if enrichment_pending else "sc_draft_no_evidence"

    if key not in cache:
        def guarded(prompt, schema):
            result, _ = speed.call_with_speed_guard(
                **speed.configured_model_calls(prompt, schema), fallback_fn=lambda: schema(),
                tier_timeout_sec=10, backup_timeout_sec=6, reset_if_all_cooling=False)
            return result

        with st.spinner(t("sc_drafting_motivation")):
            drafts = sa.draft_more([dict(row, abstract=evidence)], guarded,
                                   language=MOTIVATION_LANG.get(lang(), "English"))
        cache[key] = drafts.get(row["openalex_id"], {}).get("motivation") or ""
        if cache[key]:
            # Refresh the table as well as the dialog so the hover preview reads the new draft.
            st.rerun()
    if cache[key]:
        row["motivation"] = cache[key]
    return row, "" if row.get("motivation") else "sc_draft_empty"


def _pop_body(r: Dict, thread_id: str, rnd: int, history: bool, known: set, field_scan=False,
              enrichment_pending=False) -> None:
    r, draft_status = _prepare_popup(r, field_scan, enrichment_pending)
    iid = r["openalex_id"]
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    code = LANG_CODE.get(lang())
    tr = _usable_translation(r, code) if code else None
    st.markdown(f"**{_md_escape(r.get('title') or '?')}**")
    tm = r.get("topic_match")
    unscored = not field_scan and not _topic_scored()
    view = r                    # display only: the row that Keep saves stays as it is
    if unscored:
        tm = None
        view = dict(r, matched_terms=[], on_topic=None,
                    badges=[b for b in (r.get("badges") or []) if b != "off_topic"])
    st.caption(f"{r.get('first_author') or '?'} ({r.get('year') or '?'}) · {r.get('journal') or '?'} · "
               f"{t('sc_cites', n=r.get('cited_by_count') or 0)} · {t('sc_score', s=r.get('score') or 0)}"
               + (f" · {t('sc_topic_match', p=round(100 * float(tm)))}" if tm is not None and not field_scan else "")
               + (f" · {t('sc_not_scored')}" if unscored else "")
               + (f" · {t('sc_pop_field', field=r['matched_field'])}" if field_scan and r.get("matched_field") else "")
               + (f" · {t('sc_in_shortlist')}" if iid in known else ""))
    terms = [str(x) for x in (view.get("matched_terms") or []) if x]
    if terms:          # FB-97: why the paper counts as on topic
        st.caption(t("sc_matched", terms=", ".join(terms[:4])))
    if view.get("on_topic") is False:
        st.warning(t("sc_off_topic_note"), icon=":material/info:")
    st.markdown(badge_line(view), help=signals_help(view))
    motivation = st.container(key=f"sc_pop_motivation_{iid}", gap="xsmall")
    with st.container(key="sc_pop_translation", gap=None):
        translated = _translate_controls(r, code, tr)
    with motivation:
        if r.get("motivation"):
            text = translated.get("motivation") or r["motivation"]
            st.markdown(f"**{t('sc_motivation')}:** {text}")
            st.caption(t("sc_draft_note"))
        elif draft_status:
            st.markdown(f"**{t('sc_draft_motivation')}**")
            st.caption(t(draft_status))
            if draft_status == "sc_draft_locked" and st.button(t("sc_hub_locked"), key="sc_pop_locked"):
                _close_pop(thread_id, rnd)
                go("scout_locked")
        else:
            _draft_motivation(r)
    abstract = translated.get("abstract") or r.get("abstract")
    with st.container(height=230 if abstract else "content", key=f"sc_pop_abs_{iid}"):
        if abstract:
            st.caption(t("sc_abstract"))
            st.write(abstract)
        elif enrichment_pending:
            st.caption(t("sc_abstract_lookup"))
        elif r.get("s2_tldr"):
            st.caption(t("sc_s2_tldr"))
            st.write(r["s2_tldr"])
        elif r.get("abstract_excerpt"):
            st.caption(t("sc_metadata_excerpt"))
            st.write(r["abstract_excerpt"])
        else:
            st.caption(t("sc_no_abstract_text"))
            if topics := _paper_topics(r):
                st.caption(" · ".join(topics))
        if r.get("doi"):
            st.link_button("DOI", "https://doi.org/" + quote(r["doi"], safe="/"), key=f"sc_pop_doi_{iid}")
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


def _popup(rows_by_id: Dict[str, Dict], thread_id: str, rnd: int, history: bool, known: set, field_scan=False) -> None:
    info = st.session_state.get(POP_KEY) or {}
    if info.get("thread") != thread_id or info.get("rnd") != rnd or info.get("iid") not in rows_by_id:
        return
    from ui.v2 import pending_ui
    if st.session_state.get(CHAT_KEY) or st.session_state.get(pending_ui.DIALOG_KEY):
        return                     # one dialog at a time: the popup waits until the chat / drawer closes
    r = rows_by_id[info["iid"]]

    def body():
        pending = False
        tavily_key = _tavily_key() if not r.get("abstract") else ""
        if not r.get("abstract") and (r.get("doi") or tavily_key):
            rescue_key = (abstract_enricher.paper_key(r), bool(tavily_key))
            # A single future per open paper keeps polling local and releases the result on close.
            if st.session_state.get("sc_pop_abstract_key") != rescue_key:
                st.session_state["sc_pop_abstract_key"] = rescue_key
                st.session_state["sc_pop_abstract_job"] = abstract_enricher.submit(r, tavily_key)
            future = st.session_state.get("sc_pop_abstract_job")
            pending = future is not None and not future.done()
            if pending:
                @st.fragment(run_every=0.6)
                def refresh_abstract():
                    if future.done():
                        st.rerun()

                refresh_abstract()
            elif future is not None and not future.exception():
                updated = future.result()
                if any(r.get(key) != value for key, value in updated.items()):
                    st.rerun()
        _pop_body(r, thread_id, rnd, history, known, field_scan, pending)

    st.dialog(t("sc_pop_title"), width="large", on_dismiss=functools.partial(_close_pop, thread_id, rnd))(body)()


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


def _edit_queries_button(values: Dict) -> None:
    if st.button(t("sc_edit_queries"), key="sc_edit_queries", type="tertiary"):
        _launch(values["idea"], values.get("year_from"), values.get("year_to"),
                values.get("min_tier", jt.DEFAULT_MIN_TIER), values.get("queries"))
        st.rerun()


def _review_topic(values: Dict, thread_id: str, actions=None) -> None:
    top = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                       key="sc_topic_row")
    criteria = values.get("field_criteria") or {}
    if criteria.get("fields"):
        with top.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
            for field in radar.Criteria.model_validate(criteria).fields:
                st.badge(field, color="blue")
    else:
        top.caption(t("sc_topic_now", topic=values.get("topic", "")), width="content")
    if top.button(t("sc_chat_replay"), key="sc_chat_replay", icon=":material/forum:", type="tertiary"):
        _open_chat("replay", thread_id, values.get("idea") or "")
        st.rerun()
    if actions is not None:
        with top:
            if values.get("keywords_done") and not criteria:
                _edit_queries_button(values)
            actions()


def _review(values: Dict, thread_id: str, history: bool = False) -> None:
    """The review table. history = a finished run reopened from the chat history (FB-100): no save bar,
    Keep adds the paper straight to the shortlist."""
    pending = values.get("__pending__") or {}
    run_id = values.get("run_id") or ""
    shown: List[Dict] = store.with_drafts(run_id, values.get("shown") or [])
    rescued = abstract_enricher.cached_for(shown)
    motivations = st.session_state.get("sc_popup_motivations", {})
    for r in shown:
        r["_run_id"] = run_id
        r.update(rescued.get(abstract_enricher.paper_key(r), {}))
        if r.get("abstract"):
            r["badges"] = [badge for badge in r.get("badges", []) if badge != "no_abstract"]
        if motivation := motivations.get(_motivation_key(r)):
            r["motivation"] = motivation
    radar_mode = (values.get("field_criteria") or {}).get("scan_mode", "")
    if radar_mode:
        if values.get("field_estimated"):
            st.caption(t("sc_field_estimated"))
        if values.get("field_topics"):
            st.caption(t("sc_field_topics_label", topics=" · ".join(values["field_topics"])))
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
    known = store.known_ids()
    kept, disc = _kept(thread_id, rnd), _discarded(thread_id, rnd)
    if history:   # a finished run: the shortlist and the stored discards are the truth
        active = {i["item_id"] for i in store.list_shortlist()}
        stored = store.list_discarded(run_id)
        for r in shown:
            iid = r["openalex_id"]
            kept[iid] = iid in active
            disc[iid] = iid in stored and iid not in active

    def save_actions():
        shown_ids = {r["openalex_id"] for r in shown}
        keep = {iid: {} for iid, on in kept.items() if on and iid in shown_ids}
        discard = [iid for iid, on in disc.items() if on and iid in shown_ids and iid not in keep]
        n = len(keep)
        label = t("b5_save_one") if n == 1 else t("b5_save", n=n, arrow=" →" if n else "")
        bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_savebar_{thread_id}_{rnd}")
        bar.button(t("b5_new_search"), key="sc_new_search", on_click=_new_search)
        if bar.button(label, key=f"sc_save_{thread_id}_{rnd}", type="primary",
                      disabled=not keep, help=None if keep else t("sc_save_none_help")):
            _start_job(sa.resume, thread_id, 3, "coordinator", thread_id, keep, False, discard=discard)
            st.rerun()

    if not history or (shown and radar_mode):
        _review_topic(values, thread_id, None if history else save_actions)
    if not shown:
        st.info(t("sc_nothing_shown"))
    more_key = f"sc_more_{thread_id}_{rnd}"
    sel_key = f"sc_sel_{thread_id}_{rnd}"
    rows = []
    if shown:
        filtered, grouped, more = _inline_filters(thread_id, rnd, shown, values)
        with st.container(height=580, key=f"sc_rtable_{thread_id}_{rnd}", gap=None):
            with st.container(key="sc_table_sticky", gap=None):
                with st.container(key="sc_table_header", gap=None):
                    head = st.columns(TABLE_COLS, vertical_alignment="center")
                    headings = TABLE_HEAD
                    if radar_mode:
                        metric = "sc_field_velocity" if radar_mode == "rising" else "sc_field_citations"
                        headings = (metric, *TABLE_HEAD[1:])
                    for col, key in zip(head, headings):
                        help_text = {"b5_match": t("b5_match_help") if not _topic_scored() else None,
                                     "sc_col_title": t("b5_title_help")}.get(key)
                        col.markdown(f"**{t(key)}**", help=help_text)
            rows = filtered if more else filtered[:TOP_N]
            if rows and radar_mode and grouped:
                for journal, papers in group_journals(rows, radar_mode):
                    fields = " · ".join(sorted({r["matched_field"] for r in papers if r.get("matched_field")}))
                    count = t("sc_f_journal_count", n=len(papers))
                    with st.container(key="sc_journal_" + _safe_id(papers[0]["openalex_id"]), gap=None):
                        st.markdown(f"**{_md_escape(journal) or '—'}** · {_tier_chip(papers[0])}"
                                    + (f" · :blue-badge[{_md_escape(fields)}]" if fields else "") + f" · {count}")
                        _rows_table(papers, kept, disc, thread_id, rnd, radar_mode)
            elif rows:
                _rows_table(rows, kept, disc, thread_id, rnd, radar_mode)
            else:
                st.info(t("sc_f_empty"))
            if not values.get("field_criteria") and len(filtered) > TOP_N:
                st.toggle(t("sc_show_more", n=len(filtered) - TOP_N), key=more_key)
    if rows:
        _render_hover(rows)
    if not history and (dj := st.session_state.get(DRAFT_JOB_KEY)):
        job = bg_ui.monitor(dj, "draft")
        if job and job["status"] != "running":
            st.session_state.pop(DRAFT_JOB_KEY, None)
            bg_ui.result_note(job)
    if rnd == 2 and rows:      # full width under the table
        _citation_map(values, shown, thread_id, sel_key, more_key)
    _popup({r["openalex_id"]: r for r in shown}, thread_id, rnd, history, known, bool(radar_mode))


def _done(values: Dict, thread_id: str) -> None:
    run = store.get_run(values.get("run_id") or "") or {}
    n = (run.get("n_kept") or 0) + (run.get("n_snow_kept") or 0)
    bar = st.container(horizontal=True, vertical_alignment="center", key="b5_saved")
    bar.success(t("b5_saved_one") if n == 1 else t("b5_saved", n=n))
    if bar.button(t("b5_open_library"), key="sc_go_library_after_save", type="primary"):
        open_view("scout_library", {"ls_scope": "inbox", "ls_tab_target": "documents"})
    bar.button(t("b5_keep_picking"), key="sc_keep_picking", on_click=open_history, args=(thread_id,))


# ------------------------------------------------------------------ chat dialog (FB-96)
FAIL_KEY = "sc_fail"          # {"mode": ..., "error": text}: the last search that failed, until dismissed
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


def _criteria_line(criteria) -> str:
    first, last = radar.year_range(criteria, date.today().year)
    parts = [", ".join(criteria.fields), criteria.journal, t("sc_field_" + criteria.scan_mode),
             tier_span_label(criteria.min_tier), f"{first}–{last}" if first else f"≤ {last}", criteria.keywords]
    return " · ".join(part for part in parts if part)


def _query_groups(options: list[str], anchor: str) -> dict[str, list[tuple[int, str, str]]]:
    """Keep full queries for search and show each shared phrase once in the picker."""
    terms = {
        i: sr.query_terms(query) for i, query in enumerate(options)
        if not re.search(r"(?:AND|OR|NOT)", query)
    }
    phrases = {part.casefold(): part for parts in terms.values() for part in parts}
    anchor = sr.clean_term(anchor)
    if anchor:
        phrases[anchor.casefold()] = anchor
    # A long idea can produce bare queries with a shared leading phrase.
    for parts in terms.values():
        if parts:
            words = parts[0].split()
            for n in range(2, len(words)):
                phrase = " ".join(words[:n])
                phrases.setdefault(phrase.casefold(), phrase)

    remaining = set(terms)
    groups = {}
    candidates = []
    for phrase in phrases.values():
        pattern = re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.I)
        matches = {i for i, parts in terms.items() if any(pattern.search(part) for part in parts)}
        if len(matches) > 1:
            candidates.append((phrase, pattern, matches))

    # Use the named anchor first, then the largest groups and most specific phrases.
    candidates.sort(key=lambda entry: (entry[0] == anchor, len(entry[2]), len(entry[0])), reverse=True)
    for phrase, pattern, matches in candidates:
        members = matches & remaining
        if len(members) < 2:
            continue
        groups[phrase] = [
            (i, options[i], " + ".join(
                modifier for part in terms[i] if (modifier := pattern.sub("", part).strip())
            ))
            for i in sorted(members)
        ]
        remaining.difference_update(members)
    grouped = {i for entries in groups.values() for i, _, _ in entries}
    if ungrouped := [(i, query, "") for i, query in enumerate(options) if i not in grouped]:
        groups[""] = ungrouped
    return dict(sorted(groups.items(), key=lambda entry: entry[1][0][0]))


def _keyword_picker(thread_id: str, idea: str, pending: Dict) -> None:
    """Section 12 HITL #1: choose and edit the English search queries."""
    if "field_criteria" in pending:
        with st.container(border=True, key="sc_chat_form"):     # FB-153: the form reads as a card in the chat
            proposed = radar.Criteria.model_validate(pending["field_criteria"])
            asked = st.session_state.get("sc_field_from_form") == thread_id      # FB-145: do not ask twice
            summary = st.empty()
            with st.expander(t("sc_field_change"), expanded=not asked):
                criteria = _field_inputs(f"sc_field_confirm_{thread_id}", proposed)
            summary.markdown(_md_escape(_criteria_line(criteria)))
            if st.button(t("sc_kw_confirm"), key="sc_field_confirm", type="primary",
                         disabled=bool(_running_elsewhere(_run_mode(thread_id)))):
                _start_job(sa.resume_field, thread_id, RUN_STEPS, "confirm_keywords", thread_id, criteria.model_dump())
                _open_chat("live", thread_id, idea, st.session_state[JOB_KEY])
                st.rerun()
        return          # FB-146: the popup's own control closes it, no second button
    options = list(pending.get("options") or [])
    given = bool(pending.get("given"))
    editor_key = f"sc_query_final_{thread_id}"
    initial = [*(options if given else options[:1]), *(pending.get("custom_queries") or [])]
    st.session_state.setdefault(editor_key, "\n".join(dict.fromkeys(initial)))

    def queries():
        return list(dict.fromkeys(line.strip() for line in st.session_state[editor_key].splitlines() if line.strip()))

    def toggle_query(key, query):
        lines = queries()
        selected = [option for option in options if option in lines]
        old_pair = sr.pair_query(*selected) if not given and len(selected) == 2 else None
        if old_pair and set(lines) == {*selected, old_pair}:
            lines.remove(old_pair)
        if st.session_state[key]:
            if query not in lines:
                lines.append(query)
        elif query in lines:
            lines.remove(query)
        if not given and len(lines) == 2 and all(line in options for line in lines):
            if pair := sr.pair_query(*lines):
                lines = list(dict.fromkeys([*lines, pair]))
        st.session_state[editor_key] = "\n".join(lines)

    with st.container(border=True, key=f"sc_kw_box_{thread_id}", gap="small"):
        st.markdown(f"**{t('sc_kw_title')}**")
        st.caption(t("sc_confirm_query_help", max=ss.MAX_QUERIES))
        suggestions, editor = st.columns([0.48, 0.52], gap="small")
        combined = queries()
        with suggestions.container(key=f"sc_kw_options_{thread_id}", gap=None):
            if not options:
                st.caption(t("sc_kw_none"))
            groups = {"": [(i, query, "") for i, query in enumerate(options)]} if given else _query_groups(
                options, pending.get("anchor") or idea
            )
            for root, entries in groups.items():
                if root:
                    st.caption(t("sc_kw_group", phrase=_md_escape(root)))
                for i, query, modifier in entries:
                    label = (f"+ {modifier}" if modifier else t("sc_kw_group_core")) if root else query
                    key = f"sc_query_{thread_id}_{i}"
                    checked = query in combined
                    if st.session_state.get(key) != checked:
                        st.session_state[key] = checked
                    differs = None          # FB-160: how this suggestion differs, kept in a tooltip (FB-169)
                    if not given and (root or len(options) > 1):
                        differs = (t("sc_kw_adds", extra=_md_escape(modifier)) if root and modifier
                                   else t("sc_kw_core" if root or i == 0 else "sc_kw_other"))
                    st.checkbox(_md_escape(label), key=key, help=differs, on_change=toggle_query, args=(key, query))
        interpretations = {}
        pending_meanings = pending.get("acronym_interpretations") or {}
        acronyms = list(dict.fromkeys([*pending_meanings, *speed.search_acronyms(" ".join(combined))]))
        with editor:
            st.text_area(t("sc_kw_final", max=ss.MAX_QUERIES), key=editor_key, height=128,
                         placeholder=t("sc_query_placeholder"))
            def meaning(acronym):
                return st.text_input(t("sc_acronym_meaning", acronym=acronym),
                                     value=pending_meanings.get(acronym, ""),
                                     key=f"sc_acronym_{thread_id}_{acronym}")
            for acronym, col in zip(acronyms, st.columns(min(2, len(acronyms))) if acronyms else ()):
                with col:
                    interpretations[acronym] = meaning(acronym)
            if len(acronyms) > 2:
                with st.expander(t("sc_kw_more_acronyms"), key=f"sc_kw_acronyms_{thread_id}"):
                    for acronym in acronyms[2:]:
                        interpretations[acronym] = meaning(acronym)
        valid = 1 <= len(combined) <= ss.MAX_QUERIES and not _running_elsewhere(_run_mode(thread_id))
        bar = st.container(horizontal=True, vertical_alignment="center", key=f"sc_kw_bar_{thread_id}")
        bar.caption(t("sc_kw_too_many" if len(combined) > ss.MAX_QUERIES else "sc_kw_count_ready",
                      n=len(combined), max=ss.MAX_QUERIES))
        if bar.button(t("sc_kw_confirm"), key="sc_kw_confirm", type="primary", disabled=not valid):
            prev_msgs = len(chat.chat_messages((st.session_state.get("sc_values") or {}).get("log") or [], idea))
            _start_job(sa.resume_keywords, thread_id, RUN_STEPS, "confirm_keywords", thread_id, combined,
                       interpretations=interpretations)
            st.session_state[CHAT_KEY] = {"mode": "live", "job": st.session_state[JOB_KEY],
                                          "thread": thread_id, "idea": idea, "shown": prev_msgs}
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
        if running:
            with st.container(horizontal_alignment="right", key="sc_chat_header_note", gap=None):
                st.caption(t("sc_chat_leave_ok"), width="content")
        st.html(chat.graph_strip_html(done, "intake" if waiting_for_intake else active, hitl=hitl))
        with st.container(height=116 if hitl == "keywords" and "field_criteria" not in pending else
                          160 if hitl == "keywords" else 410, key="sc_chat_scroll", autoscroll=True):
            st.html(chat.chat_html(msgs[:n], typing, note))
            if waiting_for_intake:
                st.caption(t("sc_chat_bubble_hint"))
            if not (running or backlog) and hitl != "keywords":
                row = st.container(horizontal=True, vertical_alignment="center", key="sc_chat_bar")
                n_rows = len(values.get("shown") or []) if p_kind == "review" else 0
                label = t("sc_chat_see", n=n_rows) if n_rows else t("sc_chat_close")
                if row.button(label, key="sc_chat_see", type="primary"):
                    _close_chat()
                    st.rerun()
        if hitl == "keywords":
            _keyword_picker(info.get("thread") or st.session_state.get(THREAD_KEY) or "",
                            info.get("idea") or values.get("idea") or "", pending)
            return
        if running or backlog:
            st.session_state[CHAT_KEY] = info

    events_now, running_now, _, _ = _chat_events(info)
    live = info.get("mode") == "live" and (running_now or int(info.get("shown") or 0) < len(
        chat.chat_messages(events_now, info.get("idea") or "")))
    st.fragment(body, run_every=CHAT_TICK if live else None)()
    chat.render_bubbles(t("sc_chat_hide"))  # Outside the fragment so bubbles keep floating between ticks.


def _chat_dialog() -> None:
    """Open the chat dialog while CHAT_KEY is set (called on every full rerun, so it stays open)."""
    if not st.session_state.get(CHAT_KEY):
        return
    st.dialog(t("sc_chat_title"), width="large", on_dismiss=_close_chat)(_chat_body)()


# ------------------------------------------------------------------ page
EXAMPLES = ("sc_example_1_text", "sc_example_2_text")


def _fill_example(key: str) -> None:
    st.session_state["sc_idea"] = t(key)


def _launch(idea: str, y0, y1, tier: int, queries=None) -> None:
    """Start a new agent run for an idea (Let's chat! and the intake "Retry" button)."""
    st.session_state.pop(FAIL_KEY, None)
    st.session_state["sc_last_idea"] = idea
    run = sa.new_run(idea, y0, y1, tier)
    if queries:
        run["input"]["queries"] = list(queries)
    st.session_state[THREAD_KEY] = run["thread_id"]
    st.session_state.pop(HIST_KEY, None)
    st.session_state.pop("sc_values", None)
    _start_job(sa.start, run["thread_id"], RUN_STEPS, "intake", run)
    _open_chat("live", run["thread_id"], idea, st.session_state[JOB_KEY])


def _form() -> None:
    this_year = date.today().year
    if st.session_state.get(FAIL_KEY) and not st.session_state.get("sc_idea"):
        st.session_state["sc_idea"] = st.session_state.get("sc_last_idea", "")
    with st.container(border=True, key="sc_form"):
        st.markdown(f"#### {t('sc_idea_title')}")
        st.text_area(t("sc_idea_title"), key="sc_idea", height=106, max_chars=sa.IDEA_MAX_CHARS,
                     placeholder=t("sc_idea_ph"), label_visibility="collapsed")
        idea_now = st.session_state.get("sc_idea") or ""
        words, chars = sa.idea_words(idea_now), sa.idea_chars(idea_now)
        over = chars > sa.IDEA_MAX_CHARS
        meta = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                            key="sc_idea_meta")
        meta.caption(t("sc_idea_tip"))
        examples = meta.container(horizontal=True, vertical_alignment="center", gap="small", width="content",
                                  key="sc_examples")
        examples.markdown(f":small[:gray[{t('b7_examples')}]]", width="content")
        for i, key in enumerate(EXAMPLES, 1):
            examples.button(t(f"sc_example_{i}"), key=f"sc_example_{i}", icon=":material/lightbulb:",
                            on_click=_fill_example, args=(key,))
        meta.caption((":red[{}]" if over else "{}").format(t("sc_idea_words", n=chars, max=sa.IDEA_MAX_CHARS)),
                     width="content")
        if _ask() is None:
            st.caption(t("sc_no_llm_idea"))
        row = st.container(horizontal=True, vertical_alignment="center", key="sc_run_row")
        run_clicked = row.button(t("sc_run"), key="sc_run", type="primary")
        if "b5_idea_criteria" not in st.session_state:
            with row.popover(t("sc_options"), icon=":material/tune:", key="sc_options_pop"):
                st.slider(t("sc_years"), 1990, this_year, (2015, this_year), key="sc_years")
                _tier_picker("sc_min_tier", "sc_min_tier", jt.DEFAULT_MIN_TIER, "sc_min_tier", "sc_min_tier_help")
        st.caption(t("sc_team_title"))
        chat.render_team()
        if run_clicked:
            idea = idea_now.strip()
            if words < sa.IDEA_MIN_WORDS and not speed.is_ready_search_query(idea):
                st.warning(t("sc_idea_too_short", min=sa.IDEA_MIN_WORDS))
                return
            if over:
                st.warning(t("sc_idea_too_long", max=sa.IDEA_MAX_CHARS))
                return
            if "b5_idea_criteria" not in st.session_state:
                y0, y1 = st.session_state.get("sc_years", (2015, this_year))
                tier = st.session_state.get("sc_min_tier")
                st.session_state["b5_idea_criteria"] = (
                    y0, y1, tier if tier in TIER_OPTIONS else jt.DEFAULT_MIN_TIER)
            _launch(idea, *st.session_state["b5_idea_criteria"])
            st.rerun()


def open_history(thread_id: str) -> None:
    """FB-100: "Reopen" in the Chat history page: show that run's review table (or resume pending HITL) on Screen 1."""
    from ui.v2 import pending_ui
    pending_ui.close_dialog()
    st.session_state[THREAD_KEY] = thread_id
    st.session_state.pop("sc_values", None)
    st.session_state.pop(CHAT_KEY, None)
    st.session_state.pop(POP_KEY, None)
    st.session_state.pop("sc_pop_abstract_key", None)
    st.session_state.pop("sc_pop_abstract_job", None)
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
    st.session_state.pop("b5_idea_criteria", None)   # a new conversation asks the search settings again
    for k in (THREAD_KEY, "sc_values", HIST_KEY, POP_KEY):
        st.session_state.pop(k, None)


def _follow_job(mode: str = "idea") -> bool:
    """Show the running Scout job (also after a browser refresh). True while it runs: the page waits."""
    jid = st.session_state.get(JOB_KEY)
    if not jid:
        job = bg_jobs.active("scout")
        if job is None:
            return False
        run = store.get_run(job["ref"].removeprefix("scout-"))
        if run and run.get("mode", "idea") != mode:
            return False
        jid = st.session_state[JOB_KEY] = job["job_id"]
        st.session_state[THREAD_KEY] = job["ref"]
    if not st.session_state.get(DRAFT_JOB_KEY):
        dj = bg_jobs.active("draft", st.session_state.get(THREAD_KEY))
        if dj:
            st.session_state[DRAFT_JOB_KEY] = dj["job_id"]
    job = bg_ui.monitor(jid, "scout", quiet=bool(st.session_state.get(CHAT_KEY)))   # one progress display
    if job and job["status"] == "running":
        return True
    st.session_state.pop(JOB_KEY, None)
    st.session_state.pop("sc_values", None)          # load the new graph state below
    if job:
        if job["status"] == "failed":
            error = re.sub(r"((?:api_?key|key|token)=)[^&\s]+", r"\1***", str(job.get("error") or ""), flags=re.I)
            st.session_state[FAIL_KEY] = {"mode": mode, "error": error}
        else:
            bg_ui.result_note(job)
        if job["status"] != "done":
            try:   # a search that stopped before the review cannot be reviewed: back to the form
                if not sa.snapshot(_graph(), job["ref"]).get("__pending__"):
                    st.session_state.pop(THREAD_KEY, None)
            except Exception:  # noqa: BLE001
                st.session_state.pop(THREAD_KEY, None)
    return False


def render_idea() -> None:
    _scout_header("scout_idea")
    _render_run("idea")


def _run_mode(thread_id: str) -> str:
    run = store.get_run(thread_id.removeprefix("scout-")) if thread_id else None
    return run.get("mode", "idea") if run else ""


def _switch_mode(mode: str) -> None:
    """FB-140: Idea chat and Field search each keep their own waiting run; opening the other page drops nothing."""
    owner = _run_mode(st.session_state.get(THREAD_KEY) or "")
    if owner and owner != mode:
        st.session_state[f"sc_stash_{owner}"] = {
            key: st.session_state.pop(key) for key in (THREAD_KEY, "sc_values", JOB_KEY, DRAFT_JOB_KEY, HIST_KEY)
            if key in st.session_state}
        st.session_state.pop(POP_KEY, None)
        _close_chat()
    if not st.session_state.get(THREAD_KEY):
        st.session_state.update(st.session_state.pop(f"sc_stash_{mode}", {}))


def _running_elsewhere(mode: str) -> str:
    """The mode of a Scout search that runs for the other page ("" when there is none)."""
    job = bg_jobs.active("scout")
    owner = _run_mode(job["ref"]) if job else ""
    return owner if owner and owner != mode else ""


def _busy_notice(owner: str) -> None:
    field = owner == "field_radar"
    st.info(t("sc_busy_other", page=t("sc_hub_field_search" if field else "sc_hub_idea")))
    if st.button(t("sc_busy_open"), key="sc_busy_open", type="primary"):
        go("scout_field" if field else "scout_idea")


def _failure_box(mode: str) -> None:
    """FB-144: a translated message that stays until it is dismissed; the raw error only on demand, without keys."""
    failed = st.session_state.get(FAIL_KEY)
    if not failed or failed["mode"] != mode:
        return
    with st.container(key="sc_fail_box"):
        st.error(t("sc_fail_search"))
        if failed["error"]:
            with st.expander(t("sc_fail_details")):
                st.code(failed["error"], language=None, wrap_lines=True)
        st.button(t("sc_fail_dismiss"), key="sc_fail_dismiss", on_click=st.session_state.pop, args=(FAIL_KEY, None))


def _render_run(mode: str) -> None:
    _switch_mode(mode)
    job_id = st.session_state.get(JOB_KEY)
    if job_id and (bg_jobs.get(job_id) or {}).get("status") == "failed":
        _close_chat()      # the popup has nothing to say about a failure; the page does
    _chat_dialog()
    if _follow_job(mode):
        return
    _failure_box(mode)
    thread = st.session_state.get(THREAD_KEY)
    values = st.session_state.get("sc_values")
    if thread and values is None:
        try:
            values = sa.snapshot(_graph(), thread)
            st.session_state["sc_values"] = values
        except Exception:  # noqa: BLE001 - a broken checkpoint must not block a new search
            st.session_state.pop(THREAD_KEY, None)
            values = None
    if mode == "idea" and thread and values and values.get("keywords_done"):
        if not (values.get("counts") or {}).get("returned"):
            st.info(t("sc_query_no_matches"))
        found = (values.get("counts") or {}).get("after_tier")
        wider = sr.wider_queries(values.get("queries") or []) if found is not None and found < sa.MIN_FOUND else []
        if wider:          # FB-136: confirmed queries are never widened silently, only offered
            st.caption(t("sc_wider_help", n=found, min=sa.MIN_FOUND))
            if st.button(t("sc_wider"), key="sc_wider", icon=":material/travel_explore:"):
                _launch(values["idea"], values.get("year_from"), values.get("year_to"),
                        values.get("min_tier", jt.DEFAULT_MIN_TIER), wider)
                st.rerun()
        done_screen = not values.get("__next__") and st.session_state.get(HIST_KEY) != thread
        if (values.get("__pending__") or {}).get("kind") != "review" and not done_screen:
            _edit_queries_button(values)
    if thread and values and values.get("__pending__"):
        pend = values.get("__pending__") or {}
        if pend.get("kind") == "keywords":
            field = "field_criteria" in pend
            st.info(t("sc_field_banner" if field else "sc_kw_banner"))
            bar = st.container(horizontal=True, vertical_alignment="center", key="sc_kw_page_bar")
            if bar.button(t("sc_field_open_btn" if field else "sc_kw_open_btn"), key="sc_kw_reopen",
                          type="primary", icon=":material/forum:"):
                _open_chat("live", thread, values.get("idea") or "")
                st.rerun()
            bar.button(t("sc_new_search"), key="sc_new_search_kw", on_click=_new_search)
            return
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
        _done(values, thread)
        st.button(t("sc_new_search"), key="sc_new_search2", on_click=_new_search)
        return
    if owner := _running_elsewhere(mode):
        _busy_notice(owner)
    elif mode == "field_radar":
        _field_form()
    else:
        _form()


# ------------------------------------------------------------------ sidebar sub-pages of Screen 1 (UX-3, item 11)
def render_history() -> None:
    """Sidebar sub-item "Chat history": date filter, earlier runs, "Reopen" (back to Screen 1 with that run's table)
    and the "Check new papers" section, full width."""
    from ui.v2 import pending_ui
    _scout_header("scout_history")
    pending_ui.history_page()



def _configuration() -> Dict:
    return {"ai": bool(speed.discover_configured_candidates()),
            "openalex": bool(_openalex_key()), "tavily": bool(_tavily_key()),
            "sjr": bool(jt.sjr_status())}


def _scout_header(route: str, saved: int | None = None) -> None:
    from ui.v2 import pending_ui

    if route != "scout":
        st.session_state.pop("b7_scout_dashboard", None)
    if saved is None:
        saved = len(pending_ui.history_runs())
    config = _configuration()
    detail = {
        "scout_idea": ("sc_idea_help",),
        "scout_field": ("sc_hub_field_help",),
        "scout_history": ("sc_hub_history_help",),
        "scout_locked": ("sc_hub_locked_help",),
    }
    labels = {"scout_idea": t("b5_idea"), "scout_field": t("b5_field"),
              "scout_history": t("b5_history", n=saved)}
    title = t("sc_hub_locked") if route == "scout_locked" else t("nav_scout").split(". ", 1)[-1]
    back = (t("b7_dashboard"), _open_dashboard) if route != "scout" else None
    with page_header_card(title, 1, "help_page_scout", key=route, help_id="page_scout",
                          details=detail.get(route, ()), back=back):
        st.session_state["b5_scout_mode"] = route if route in labels else None
        st.segmented_control(t("b5_mode"), labels, key="b5_scout_mode",
                                    format_func=labels.__getitem__, label_visibility="collapsed",
                                    on_change=_choose_scout_mode)
        if not all(config.values()):
            with st.popover(t("b5_free", n=sum(config.values())), key="b5_free"):
                _connections(config, "popover")
    if not all(config.values()):
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="b5_notice"):
            st.warning(t("b5_free_notice"))
            if st.button(t("b5_details"), key="sc_local_notice_open", type="tertiary"):
                go("scout_locked")


def _choose_scout_mode() -> None:
    if route := st.session_state.get("b5_scout_mode"):
        st.session_state[PENDING_KEY] = {"page": route}


def _open_dashboard() -> None:
    open_view("scout", {"b7_scout_dashboard": True})


def render() -> None:
    from ui.v2 import pending_ui

    saved = len(pending_ui.history_runs())
    dashboard = st.session_state.get("b7_scout_dashboard", False)
    if not dashboard and (saved or st.session_state.get(THREAD_KEY) or bg_jobs.active("scout")):
        go("scout_idea")
        return
    _scout_header("scout", saved)
    with st.container(key="sc_hub_grid", gap="small"):
        cards = (("scout_idea", "b5_idea", "sc_hub_idea_help", "b5_start_chat"),
                 ("scout_field", "b5_field", "sc_hub_field_help", "b5_start_field"))
        for column, (route, title, description, action) in zip(st.columns(2), cards):
            with column.container(border=True, key=f"sc_hub_card_{route}", gap="xsmall"):
                st.markdown(f"**{t(title)}**")
                st.caption(t(description))
                if st.button(t(action), key=f"sc_hub_open_{route}",
                             type="primary" if route == "scout_idea" else "secondary"):
                    go(route)
        if not saved:
            st.caption(t("b5_empty"))


def render_field() -> None:
    _scout_header("scout_field")
    _render_run("field_radar")


def _field_inputs(key: str, initial: radar.Criteria) -> radar.Criteria:
    fields = sorted({*radar.field_options(jt.radar_catalog()), *initial.fields})
    a, b = st.columns(2)
    chosen = a.multiselect(t("sc_field_fields"), fields, default=initial.fields, key=f"{key}_fields",
                           placeholder=t("ph_choose"))
    journal = b.text_input(t("sc_field_journal"), value=initial.journal, key=f"{key}_journal")
    modes = ("newest_top", "most_cited", "rising")
    a, b = st.columns(2)
    mode_labels = {mode: t("sc_field_" + mode) for mode in modes}
    scan_mode = a.selectbox(t("sc_field_mode"), modes, index=modes.index(initial.scan_mode),
                            format_func=mode_labels.__getitem__, key=f"{key}_mode")
    tiers = (1, 2, 3, 0)
    tier_labels = {tier: tier_span_label(tier) for tier in tiers}
    tier = b.selectbox(t("sc_min_tier"), tiers, index=tiers.index(initial.min_tier),
                       format_func=tier_labels.__getitem__, key=f"{key}_tier", help=t("sc_min_tier_help"))
    year = date.today().year
    start, end = radar.year_range(initial.model_copy(update={"scan_mode": scan_mode}), year)
    start = max(1900, min(start or 1900, year))
    end = max(start, min(end, year))
    years, extra = st.columns(2)
    start, end = years.slider(t("sc_years"), 1900, year, (start, end), key=f"{key}_years_{scan_mode}")
    keywords = extra.text_input(t("sc_field_keywords"), value=initial.keywords, key=f"{key}_keywords")
    return radar.Criteria(fields=chosen, journal=journal.strip(), min_tier=tier, scan_mode=scan_mode,
                          year_from=None if start == 1900 else start, year_to=end, keywords=keywords.strip())


def _field_form() -> None:
    with st.container(border=True, key="sc_field_quick", gap="xsmall"):
        st.markdown(f"**{t('sc_field_quick')}**")
        kept = st.session_state.get("sc_last_field") if st.session_state.get(FAIL_KEY) else None
        criteria = _field_inputs("sc_field_quick", radar.Criteria.model_validate(kept or {}))
        quick = st.button(t("sc_field_review"), key="sc_field_review", type="primary")
    chat.render_team()
    with st.container(key="b7_field_input"):
        idea = st.chat_input(t("sc_field_prompt"), key="sc_field_chat", max_chars=sa.IDEA_MAX_CHARS)
    if idea or quick:
        plan = None if idea else criteria.model_dump()
        text = idea or criteria.journal or ", ".join(criteria.fields) or t("sc_hub_field_search")
        run = sa.new_run(text, None, None, criteria.min_tier, mode="field_radar", field_criteria=plan)
        _new_search()
        st.session_state.pop(FAIL_KEY, None)
        st.session_state["sc_last_field"] = criteria.model_dump()
        st.session_state["sc_field_from_form"] = "" if idea else run["thread_id"]
        thread = st.session_state[THREAD_KEY] = run["thread_id"]
        _start_job(sa.start, thread, RUN_STEPS, "intake", run)
        _open_chat("live", thread, text, st.session_state[JOB_KEY])
        st.rerun()


def render_locked() -> None:
    _scout_header("scout_locked")
    _connections(_configuration(), "page")


def _connections(config: Dict, location: str) -> None:
    with st.container(border=True, key=f"sc_locked_status_{location}", gap="xsmall"):
        st.markdown(f"**{t('sc_connection_heading')}**")
        for column, name in zip(st.columns(4), config):
            column.markdown(f"**{t('sc_connection_' + name)}**")
            status = "sc_connection_ready" if config[name] else (
                "sc_connection_ai_off" if name == "ai" else "sc_hub_local")
            column.badge(t(status), color="green" if config[name] else "gray")
        for column, name in zip(st.columns(4), config):
            if column.button(t("nav_settings"), key=f"sc_locked_settings_{location}_{name}",
                             type="secondary", icon=":material/settings:"):
                go("settings")
        st.caption(t("sc_connection_oa_key" if config["openalex"] else "sc_connection_oa_free"))
    st.markdown(f"**{t('sc_fallback_heading')}**")
    st.caption(t("sc_fallback_intro"))
    st.table([{
        t("sc_connection_heading"): t("sc_connection_" + name),
        t("sc_fallback_without"): t("sc_fallback_without_" + name),
        t("sc_fallback_option"): t("sc_fallback_option_" + name),
    } for name in config])
