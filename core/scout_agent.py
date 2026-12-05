"""Research EZ Scout: the agent team (LangGraph, supervisor pattern) with human approval. No UI text.

FB-95 / FB-96 (Hân 2026-12-05, spec docs/specs/scout-chat.md): the user writes an idea in plain words; four
named agents work on it and the UI shows their work as a chat.

    START -> intake (Alvin) -> coordinator (Alvin) --route()--> trend_finder (MiMi)     --+
                                    ^                      +--> search_openalex (Leo)   --+  every worker returns
                                    |                      +--> score_and_draft (Bella) --+  to the coordinator
                                    +----------------------+--> human_review (You: interrupt()) --+
                                                           +--> snowball (Leo) ----------------------+
                                                           +--> persist_library (Alvin) -> END

- route() is plain Python over the state (never the LLM): trend -> search -> (one broadened search when
  fewer than MIN_FOUND papers pass the tier filter) -> rank -> review -> snowball round or save.
- The LLM makes 2 calls per run: intake (idea -> title, phenomenon, concepts, queries) and the batched
  one-line Motivation + RQ drafts. Search, trends, tiers, ranking, snowball overlap and saving are Python.
- human_review is a pure interrupt() node: LangGraph re-runs an interrupted node from its start when it
  resumes (docs.langchain.com, "Interrupts", checked 2026-12-04), so every API / LLM call is upstream.
- Pending reviews survive a restart: SQLite checkpointer in its own file (scout_checkpoints.db next to
  research_gap.db, git-ignored) and one thread_id per run. A review left pending by the older graph
  (plan_queries -> search -> score -> review) still resumes: human_review marks every earlier stage done.
- Every node appends event codes to state["log"] ({node, code, params}); the UI turns them into chat
  bubbles and the Search & Screening Log. Without an LLM key the agents still run on the raw idea.
"""

from __future__ import annotations

import operator
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Annotated, Callable, Dict, List, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field

import core.db as db
from core import openalex as oa
from core import scout_search as ss
from core import scout_store as store
from core import scout_trends as tr

CHECKPOINT_NAME = "scout_checkpoints.db"
SHOW_N = 25            # papers shown for review in round 1
SNOW_SHOW_N = 15       # papers shown in the snowball round
DRAFT_FIRST = 10       # one-line drafts made before the review opens; the rest on request (UX review 04/12)
DRAFT_ABSTRACT_CHARS = 1400
MAX_WORDS = 30
MIN_FOUND = 5          # fewer papers after the tier filter -> Leo broadens the queries once
IDEA_MIN_WORDS, IDEA_MAX_WORDS = 3, 200
Ask = Callable[[str, type], BaseModel]   # ask(prompt, schema) -> parsed answer; raises on failure
Fetch = Callable[..., object]

# who works in which node (the UI maps these ids to names, avatars and roles)
AGENT_OF = {"intake": "alvin", "coordinator": "alvin", "trend_finder": "mimi", "search_openalex": "leo",
            "snowball": "leo", "score_and_draft": "bella", "human_review": "user", "persist_library": "alvin",
            "plan_queries": "alvin"}
NODES = ("intake", "coordinator", "trend_finder", "search_openalex", "score_and_draft", "human_review",
         "snowball", "persist_library")


# ------------------------------------------------------------------ LLM schemas and prompts
class IdeaPlan(BaseModel):
    title: str = ""
    phenomenon: str = ""
    concepts: List[str] = Field(default_factory=list)
    queries: List[str] = Field(default_factory=list)


class QueryPlan(BaseModel):          # kept for callers of the older graph
    queries: List[str] = Field(default_factory=list)


class DraftItem(BaseModel):
    id: str
    motivation: str = ""
    rq: str = ""


class Drafts(BaseModel):
    items: List[DraftItem] = Field(default_factory=list)


def intake_prompt(idea: str) -> str:
    return (
        "You coordinate a team that finds key journal papers for a PhD student in management / information systems.\n"
        "The student described an idea in their own words (it may be Vietnamese, English or Chinese):\n"
        f"<<<{idea}>>>\n\n"
        "Answer in ENGLISH, as JSON with four fields:\n"
        "- title: a short research topic of at most 8 words;\n"
        "- phenomenon: one sentence naming the real-world phenomenon or problem behind the idea;\n"
        "- concepts: 2 to 4 established academic construct names used in top management / IS journals for it\n"
        "  (e.g. \"quiet quitting\", \"work disengagement\", \"employee motivation\"); the first one is the core;\n"
        "- queries: 3 to 5 search queries for the OpenAlex works search (title, abstract, full text); each at most\n"
        "  8 words; put a multi-word concept in double quotes; no years, no journal names, no boolean NOT.\n"
        "Do not invent numbers or findings.\n"
        'Answer as JSON: {"title": "...", "phenomenon": "...", "concepts": ["..."], "queries": ["..."]}')


def plan_prompt(topic: str) -> str:   # older graph; kept for reference and old tests
    return intake_prompt(topic)


def draft_prompt(items: List[Dict]) -> str:
    lines = [f"[{r['openalex_id']}] {r['title']}\n{(r.get('abstract') or '')[:DRAFT_ABSTRACT_CHARS]}" for r in items]
    return (
        "For each abstract below write two short lines, using ONLY that abstract:\n"
        "- motivation: why the authors did this study (the problem or tension they start from), at most 25 words;\n"
        "- rq: the research question the study answers, written as a question, at most 25 words.\n"
        "If the abstract does not say it, write an empty string. Do not invent findings, theories or numbers.\n"
        'Answer as JSON: {"items": [{"id": "W...", "motivation": "...", "rq": "...?"}]}\n\n' + "\n\n".join(lines))


def _quote(term: str) -> str:
    term = " ".join(str(term).replace('"', " ").split())
    return f'"{term}"' if " " in term else term


def clean_queries(topic: str, queries: List[str]) -> List[str]:
    out: List[str] = []
    first = [_quote(topic)] if topic and topic.strip() else []
    for q in first + list(queries or []):
        q = " ".join(str(q).split())[:120]
        if q and q.strip('"').strip() and q.lower() not in {x.lower() for x in out}:
            out.append(q)
    return out[:ss.MAX_QUERIES]


def broaden_queries(concepts: List[str], used: List[str]) -> List[str]:
    """Wider queries for Leo's second try: the concepts and old queries without quotes (OR of the words)."""
    seen = {u.lower() for u in used}
    out: List[str] = []
    for q in list(concepts or []) + list(used or []):
        w = " ".join(str(q).replace('"', " ").split())
        if w and w.lower() not in seen and w.lower() not in {o.lower() for o in out}:
            out.append(w)
    return out[:ss.MAX_QUERIES]


_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")


def idea_words(idea: str) -> int:
    """Words of an idea: space-separated words; Chinese / Japanese text counts 2 characters as one word."""
    text = idea or ""
    cjk = len(_CJK.findall(text))
    rest = _CJK.sub(" ", text)
    return len(rest.split()) + (cjk + 1) // 2


def idea_ok(idea: str) -> bool:
    return IDEA_MIN_WORDS <= idea_words(idea) <= IDEA_MAX_WORDS


def topic_ok(topic: str) -> bool:       # older callers
    return bool(topic and re.search(r"\S", topic) and len(topic.strip()) >= 3)


def fallback_title(idea: str, words: int = 8) -> str:
    return " ".join((idea or "").split()[:words]).strip(" .,;:!?")


def _short(text: str, words: int = MAX_WORDS) -> str:
    w = (text or "").split()
    return " ".join(w[:words]) + ("…" if len(w) > words else "")


def check_drafts(answer: Drafts, known: set) -> Dict[str, Dict]:
    out = {}
    for it in answer.items:
        if it.id in known:
            out[it.id] = {"motivation": _short(it.motivation), "rq": _short(it.rq)}
    return out


# ------------------------------------------------------------------ state
class ScoutState(TypedDict, total=False):
    run_id: str
    idea: str
    topic: str                   # Alvin's short title (the run's name in lists, PRISMA, exports)
    phenomenon: str
    concepts: List[str]
    year_from: Optional[int]
    year_to: Optional[int]
    min_tier: int
    queries: List[str]
    trend: Dict
    trend_done: bool
    searches: int
    broaden: bool
    round: int
    ranked_round: int
    reviewed_round: int
    next: str
    shown: List[Dict]            # rows of the current review round
    counts: Dict
    decisions: Dict[str, Dict]   # item_id -> {curiosity, why_keep}
    kept_rows: List[Dict]
    want_snowball: bool
    log: Annotated[List[Dict], operator.add]


def _ev(node: str, code: str, **params) -> Dict:
    return {"node": node, "code": code, "params": params}


def _slim(r: Dict) -> Dict:
    keep = ("openalex_id", "doi", "title", "authors", "first_author", "year", "journal", "volume", "issue", "pages",
            "cited_by_count", "work_type", "abstract", "abstract_source", "oa_pdf_url", "oa_url", "tier_tier",
            "tier_badge", "tier_signals", "badges", "score", "relevance", "cite_velocity", "recency", "origin",
            "cited_by_picks", "cites_picks", "linked_seeds", "motivation", "rq")
    out = {k: r.get(k) for k in keep if k in r}
    out["q_est"] = (r.get("source") or {}).get("q_est")
    return out


def route(state: ScoutState) -> str:
    """The coordinator's rule: which node works next (pure function of the state)."""
    if not state.get("trend_done"):
        return "trend_finder"
    if not state.get("searches"):
        return "search_openalex"
    rnd = state.get("round") or 1
    if (rnd == 1 and state.get("searches") == 1 and not state.get("ranked_round")
            and (state.get("counts") or {}).get("after_tier", 0) < MIN_FOUND
            and broaden_queries(state.get("concepts") or [], state.get("queries") or [])):
        return "search_openalex"
    if (state.get("ranked_round") or 0) < rnd:
        return "score_and_draft"
    if (state.get("reviewed_round") or 0) < rnd:
        return "human_review"
    if state.get("want_snowball") and rnd == 1:
        return "snowball"
    return "persist_library"


# ------------------------------------------------------------------ graph
def build_graph(api_key: str, ask: Optional[Ask] = None, client: Optional[oa.Client] = None,
                checkpointer=None, abstract_fetch: Callable[[str], str] = ss.crossref_abstract,
                news_fetch: Optional[Fetch] = None, web_fetch: Optional[Fetch] = None):
    """The compiled agent graph. `ask` = LLM call (None = no LLM); `client` = OpenAlex client (tests pass a fake).
    news_fetch(term) / web_fetch(term): optional trend sources (None = skipped; the page passes
    scout_trends.news_trend and, with a Tavily key, a web_facts partial)."""

    def _client() -> oa.Client:
        return client or oa.Client(api_key)

    def intake(state: ScoutState):
        idea = (state.get("idea") or state.get("topic") or "").strip()
        logs = [_ev("intake", "sc_idea_received", words=idea_words(idea))]
        title, phenomenon, concepts, queries = fallback_title(idea), "", [], []
        if state.get("queries"):                                     # queries given by a caller: used as they are
            concepts = [fallback_title(idea)]
            queries = clean_queries("", state["queries"])
            logs.append(_ev("intake", "sc_queries_user", n=len(queries)))
        elif ask is not None:
            try:
                plan = ask(intake_prompt(idea), IdeaPlan)
                concepts = [" ".join(c.replace('"', " ").split()) for c in plan.concepts if str(c).strip()][:4]
                title = " ".join((plan.title or "").split())[:90] or (concepts[0] if concepts else title)
                phenomenon = " ".join((plan.phenomenon or "").split())[:300]
                queries = clean_queries(concepts[0] if concepts else title, plan.queries)
                logs.append(_ev("intake", "sc_intake_done", title=title, concepts="; ".join(concepts),
                                n_concepts=len(concepts), n_queries=len(queries)))
                store.update_run(state["run_id"], llm_used="yes")
            except Exception as e:  # noqa: BLE001 - any LLM problem: work on the raw idea
                logs.append(_ev("intake", "sc_intake_fallback", err=str(e)[:120]))
        else:
            logs.append(_ev("intake", "sc_intake_fallback", err=""))
        if not queries:
            concepts = concepts or [title]
            queries = clean_queries(title, [])
            logs[-1]["params"]["n_queries"] = len(queries)
        store.update_run(state["run_id"], topic=title, queries=queries)
        return {"idea": idea, "topic": title, "phenomenon": phenomenon, "concepts": concepts or [title],
                "queries": queries, "log": logs}

    def coordinator(state: ScoutState):
        nxt = route(state)
        rnd = state.get("round") or 1
        if nxt == "trend_finder":
            ev = _ev("coordinator", "sc_hand_off", to="mimi", term=(state.get("concepts") or [""])[0])
        elif nxt == "search_openalex" and state.get("searches"):
            ev = _ev("coordinator", "sc_hand_off_broaden", to="leo", n=(state.get("counts") or {}).get("after_tier", 0))
        elif nxt == "search_openalex":
            ev = _ev("coordinator", "sc_hand_off", to="leo", term=(state.get("concepts") or [""])[0],
                     n=len(state.get("queries") or []))
        elif nxt == "score_and_draft":
            ev = _ev("coordinator", "sc_hand_off", to="bella", n=len(state.get("shown") or []))
        elif nxt == "human_review":
            shown = state.get("shown") or []
            ev = _ev("coordinator", "sc_ask_user", round=rnd, n=len(shown),
                     t1=sum(1 for r in shown if r.get("tier_tier") == 1))
        elif nxt == "snowball":
            ev = _ev("coordinator", "sc_hand_off", to="leo_snow", n=len(state.get("kept_rows") or []))
        else:
            ev = _ev("coordinator", "sc_wrap_up", n=len(state.get("kept_rows") or []))
        return {"next": nxt, "broaden": nxt == "search_openalex" and bool(state.get("searches")), "log": [ev]}

    def trend_finder(state: ScoutState):
        term = _quote((state.get("concepts") or [state.get("topic") or ""])[0])
        logs, trend = [], {}
        try:
            trend = tr.paper_trend(_client(), term)
            trend["level"] = tr.trend_level(trend)
            if trend["growth_pct"] is None and trend["n1"] >= tr.MIN_PAPERS_RISING:
                logs.append(_ev("trend_finder", "sc_trend_papers_emerged", term=term, y0=trend["y0"], n0=trend["n0"],
                                y1=trend["y1"], n1=trend["n1"], total=trend["total"]))
            elif trend["growth_pct"] is None:
                logs.append(_ev("trend_finder", "sc_trend_papers_new", term=term, y1=trend["y1"], n1=trend["n1"],
                                total=trend["total"]))
            else:
                logs.append(_ev("trend_finder", "sc_trend_papers", term=term, y0=trend["y0"], n0=trend["n0"],
                                y1=trend["y1"], n1=trend["n1"], growth=trend["growth_pct"], total=trend["total"]))
            logs.append(_ev("trend_finder", "sc_trend_level_" + trend["level"], term=term))
        except Exception as e:  # noqa: BLE001 - trends are optional: the search still runs
            logs.append(_ev("trend_finder", "sc_trend_papers_skip", err=str(e)[:120]))
        if news_fetch is None:
            logs.append(_ev("trend_finder", "sc_trend_news_skip", err="off"))
        else:
            try:
                news = news_fetch(term)
                trend["news"] = {k: news.get(k) for k in ("peak", "change_pct")}
                if news.get("change_pct") is None:
                    logs.append(_ev("trend_finder", "sc_trend_news_flat", term=term, peak=news.get("peak")))
                else:
                    logs.append(_ev("trend_finder", "sc_trend_news", term=term, peak=news.get("peak"),
                                    change=news.get("change_pct")))
            except Exception as e:  # noqa: BLE001
                logs.append(_ev("trend_finder", "sc_trend_news_skip", err=str(e)[:120]))
        if web_fetch is None:
            logs.append(_ev("trend_finder", "sc_trend_web_skip", err="off"))
        else:
            try:
                facts = web_fetch(term) or []
                trend["web"] = facts
                logs.append(_ev("trend_finder", "sc_trend_web", n=len(facts),
                                titles=" · ".join(f["title"][:60] for f in facts)))
            except Exception as e:  # noqa: BLE001
                logs.append(_ev("trend_finder", "sc_trend_web_skip", err=str(e)[:120]))
        return {"trend": trend, "trend_done": True, "log": logs}

    def search_openalex(state: ScoutState):
        c = _client()
        logs = []
        queries = list(state.get("queries") or [])
        if state.get("broaden"):
            queries = broaden_queries(state.get("concepts") or [], queries)
            logs.append(_ev("search_openalex", "sc_search_broaden", n=len(queries)))
            store.update_run(state["run_id"], queries=list(state.get("queries") or []) + queries)
        out = ss.search(api_key, queries, state.get("year_from"), state.get("year_to"), client=c, abstracts=False)
        rows = out["rows"]
        kept = ss.filter_tier(rows, state.get("min_tier", 0))
        shown = [_slim(dict(r, origin="search")) for r in kept[:SHOW_N]]
        counts = dict(out["counts"], after_tier=len(kept), shown=len(shown), calls=out.get("calls", 0),
                      cost_usd=out.get("cost_usd", 0.0), seconds=out.get("seconds"), from_cache=out.get("from_cache"))
        store.update_run(state["run_id"], n_returned=counts["returned"], n_unique=counts["unique"],
                         n_after_tier=counts["after_tier"], n_shown=counts["shown"], calls=counts["calls"],
                         cost_usd=counts["cost_usd"])
        logs.append(_ev("search_openalex", "sc_search_done", returned=counts["returned"], unique=counts["unique"],
                        after_tier=counts["after_tier"], shown=counts["shown"], seconds=counts["seconds"],
                        cost=counts["cost_usd"], cache=bool(counts["from_cache"])))
        upd = {"shown": shown, "counts": counts, "round": 1, "searches": (state.get("searches") or 0) + 1,
               "broaden": False, "log": logs}
        if state.get("broaden"):
            upd["queries"] = list(state.get("queries") or []) + queries
        return upd

    def score_and_draft(state: ScoutState):
        shown = [dict(r) for r in state.get("shown") or []]
        found = ss.fill_abstracts(shown, limit=SHOW_N, fetch=abstract_fetch)
        for r in shown:
            if not r.get("abstract") and "no_abstract" not in (r.get("badges") or []):
                r["badges"] = list(r.get("badges") or []) + ["no_abstract"]
            elif r.get("abstract") and "no_abstract" in (r.get("badges") or []):
                r["badges"] = [b for b in r["badges"] if b != "no_abstract"]
        logs = [_ev("score_and_draft", "sc_abstracts_filled", found=found)]
        todo = [r for r in shown if r.get("abstract") and not r.get("motivation")][:DRAFT_FIRST]
        if todo and ask is not None:
            try:
                drafts = check_drafts(ask(draft_prompt(todo), Drafts), {r["openalex_id"] for r in todo})
                for r in shown:
                    r.update(drafts.get(r["openalex_id"], {}))
                logs.append(_ev("score_and_draft", "sc_drafts_done", n=len(drafts), of=len(todo)))
                store.update_run(state["run_id"], llm_used="yes")
            except Exception as e:  # noqa: BLE001 - drafts are optional: the review still works
                logs.append(_ev("score_and_draft", "sc_drafts_failed", err=str(e)[:120]))
        elif todo:
            logs.append(_ev("score_and_draft", "sc_drafts_skipped", n=len(todo)))
        tiers = [r.get("tier_tier") or 0 for r in shown]
        logs.append(_ev("score_and_draft", "sc_rank_done", n=len(shown), t1=tiers.count(1), t2=tiers.count(2),
                        t3=tiers.count(3), top=(shown[0].get("title") or "")[:90] if shown else ""))
        return {"shown": shown, "ranked_round": state.get("round") or 1, "log": logs}

    def human_review(state: ScoutState):
        # pure node: everything above this line runs again on resume, so nothing else is done here
        rnd = state.get("round", 1) or 1
        answer = interrupt({"kind": "review", "round": rnd, "ids": [r["openalex_id"] for r in state.get("shown") or []]})
        keep = {k: (v or {}) for k, v in ((answer or {}).get("keep") or {}).items()}
        shown_ids = {r["openalex_id"] for r in state.get("shown") or []}
        keep = {k: v for k, v in keep.items() if k in shown_ids}
        decisions = dict(state.get("decisions") or {})
        decisions.update(keep)
        kept_rows = list(state.get("kept_rows") or []) + [r for r in state.get("shown") or [] if r["openalex_id"] in keep]
        want = bool((answer or {}).get("snowball")) and rnd == 1 and bool(kept_rows)
        # every earlier stage counts as done (also for a review left pending by the older graph)
        return {"decisions": decisions, "kept_rows": kept_rows, "want_snowball": want, "round": rnd,
                "reviewed_round": rnd, "ranked_round": max(rnd, state.get("ranked_round") or 0), "trend_done": True,
                "searches": max(1, state.get("searches") or 0),
                "log": [_ev("human_review", "sc_review_done", round=rnd, kept=len(keep), shown=len(shown_ids))]}

    def snowball(state: ScoutState):
        c = _client()
        seeds = [r["openalex_id"] for r in state.get("kept_rows") or []]
        exclude = store.known_ids() | {r["openalex_id"] for r in state.get("shown") or []}
        rows = ss.snowball(c, seeds, exclude=exclude)
        ss.apply_tiers(rows, c)
        ss.score(rows, state.get("year_from"), state.get("year_to"))
        need = min(2, len(seeds))
        linked = [r for r in rows if (r.get("cited_by_picks") or 0) >= need or (r.get("cites_picks") or 0) >= need]
        linked = ss.filter_tier(linked, state.get("min_tier", 0))
        linked.sort(key=lambda r: (-(max(r.get("cited_by_picks") or 0, r.get("cites_picks") or 0)), -r["score"]))
        shown = [_slim(r) for r in linked[:SNOW_SHOW_N]]
        store.update_run(state["run_id"], n_snow_found=len(rows), n_snow_shown=len(shown))
        return {"shown": shown, "round": 2,
                "log": [_ev("snowball", "sc_snowball_done", seeds=len(seeds), found=len(rows), linked=len(linked),
                            shown=len(shown))]}

    def persist_library(state: ScoutState):
        decisions = state.get("decisions") or {}
        rows = state.get("kept_rows") or []
        rows = store.with_drafts(state["run_id"], rows)   # drafts made later ("Draft the next 15")
        n = store.save_kept(state["run_id"], rows, decisions)
        n_search = sum(1 for r in rows if r.get("origin") != "snowball")
        store.update_run(state["run_id"], n_kept=n_search, n_snow_kept=len(rows) - n_search, status="done",
                         finished_at=store._now())
        return {"log": [_ev("persist_library", "sc_saved", n=n)]}

    g = StateGraph(ScoutState)
    for name, fn in (("intake", intake), ("coordinator", coordinator), ("trend_finder", trend_finder),
                     ("search_openalex", search_openalex), ("score_and_draft", score_and_draft),
                     ("human_review", human_review), ("snowball", snowball), ("persist_library", persist_library)):
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_edge("intake", "coordinator")
    workers = ["trend_finder", "search_openalex", "score_and_draft", "human_review", "snowball", "persist_library"]
    g.add_conditional_edges("coordinator", lambda s: s.get("next") or route(s), workers)
    for w in workers[:-1]:
        g.add_edge(w, "coordinator")
    g.add_edge("persist_library", END)
    return g.compile(checkpointer=checkpointer)


def draft_more(rows: List[Dict], ask: Ask, limit: int = SHOW_N) -> Dict[str, Dict]:
    """{item_id: {motivation, rq}} for rows with an abstract and no draft yet (one LLM call)."""
    todo = [r for r in rows if r.get("abstract") and not r.get("motivation")][:limit]
    if not todo:
        return {}
    return check_drafts(ask(draft_prompt(todo), Drafts), {r["openalex_id"] for r in todo})


# ------------------------------------------------------------------ running it
def open_checkpointer(path: Optional[str] = None) -> SqliteSaver:
    path = path or str(Path(db.DB_PATH).with_name(CHECKPOINT_NAME))
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def config(thread_id: str) -> Dict:
    return {"configurable": {"thread_id": thread_id}}


def new_run(idea: str, year_from: Optional[int], year_to: Optional[int], min_tier: int) -> Dict:
    """A new run for an idea (plain words) or a short topic. The run's title starts as the idea's first words;
    Alvin replaces it with his short English title in the intake node."""
    idea = (idea or "").strip()
    run_id = "R" + uuid.uuid4().hex[:10]
    thread_id = "scout-" + run_id
    store.start_run(run_id, thread_id, fallback_title(idea, 12) or idea, year_from, year_to, min_tier, idea=idea)
    return {"run_id": run_id, "thread_id": thread_id,
            "input": {"run_id": run_id, "idea": idea, "topic": idea, "year_from": year_from, "year_to": year_to,
                      "min_tier": min_tier, "round": 0, "log": []}}


def stream(graph, payload, thread_id: str, on_node: Optional[Callable[[str, Dict], None]] = None) -> Dict:
    """Run until the next interrupt or the end. on_node(node, update) is called after every node (live chat).
    Returns the current state values plus "__pending__" = the interrupt payload or None."""
    cfg = config(thread_id)
    for chunk in graph.stream(payload, cfg, stream_mode="updates"):
        for node, update in (chunk or {}).items():
            if node != "__interrupt__" and on_node:
                on_node(node, update or {})
    return snapshot(graph, thread_id)


def start(graph, run: Dict, on_node=None) -> Dict:
    return stream(graph, run["input"], run["thread_id"], on_node)


def resume(graph, thread_id: str, keep: Dict[str, Dict], snowball: bool = False, on_node=None) -> Dict:
    return stream(graph, Command(resume={"keep": keep, "snowball": bool(snowball)}), thread_id, on_node)


def snapshot(graph, thread_id: str) -> Dict:
    st = graph.get_state(config(thread_id))
    values = dict(st.values or {})
    pending = None
    for task in st.tasks or ():
        for itr in getattr(task, "interrupts", ()) or ():
            pending = itr.value
    values["__pending__"] = pending
    values["__next__"] = list(st.next or ())
    return values


def pending_runs() -> List[Dict]:
    """Runs still waiting for a review (status running), newest first."""
    return [r for r in store.list_runs() if r.get("status") == "running"]
