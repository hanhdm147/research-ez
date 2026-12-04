"""Research EZ Scout: the "Key Paper Scout" LangGraph agent with human approval. No UI text.

    START -> plan_queries -> search_openalex -> score_and_draft -> human_review --(keep + snowball)--> snowball
                (LLM)          (Python)          (Python + 1 LLM)     interrupt()                         (Python)
                                                       ^                  |                                  |
                                                       +------------------+----------------------------------+
                                                                          |
                                                                          +--(done)--> persist_library -> END

- The LLM only writes search queries (one call) and a one-line Motivation + RQ per abstract (ONE batched
  call per review round). Search, journal tiers, ranking, snowball overlap and saving are Python.
- human_review is a pure interrupt() node: LangGraph re-runs an interrupted node from its start when
  it resumes (docs.langchain.com, "Interrupts", checked 2026-12-04), so every API / LLM call is upstream.
- Pending reviews survive a restart: SQLite checkpointer in its own file (scout_checkpoints.db next
  to research_gap.db, git-ignored) and one thread_id per run.
- Every node appends event codes to state["log"] (the live step log and the Search & Screening Log).
- Without an LLM key the agent still runs: queries fall back to the topic itself and drafts stay empty.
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

CHECKPOINT_NAME = "scout_checkpoints.db"
SHOW_N = 25            # papers shown for review in round 1
SNOW_SHOW_N = 15       # papers shown in the snowball round
DRAFT_FIRST = 10       # one-line drafts made before the review opens; the rest on request (UX review 04/12)
DRAFT_ABSTRACT_CHARS = 1400
MAX_WORDS = 30
Ask = Callable[[str, type], BaseModel]   # ask(prompt, schema) -> parsed answer; raises on failure


# ------------------------------------------------------------------ LLM schemas and prompts
class QueryPlan(BaseModel):
    queries: List[str] = Field(default_factory=list)


class DraftItem(BaseModel):
    id: str
    motivation: str = ""
    rq: str = ""


class Drafts(BaseModel):
    items: List[DraftItem] = Field(default_factory=list)


def plan_prompt(topic: str) -> str:
    return (
        "You help a PhD student in management / information systems find key journal papers.\n"
        f"Topic: {topic}\n\n"
        "Write 3 to 5 search queries for the OpenAlex works search (it matches title, abstract and full text).\n"
        "Rules: each query at most 8 words; put a multi-word concept in double quotes, e.g. \"algorithm aversion\";\n"
        "the first query is the topic itself; the others use the closest synonyms or the established names of the\n"
        "same phenomenon used in top management / IS journals; no years, no journal names, no boolean NOT.\n"
        'Answer as JSON: {"queries": ["...", "..."]}')


def draft_prompt(items: List[Dict]) -> str:
    lines = [f"[{r['openalex_id']}] {r['title']}\n{(r.get('abstract') or '')[:DRAFT_ABSTRACT_CHARS]}" for r in items]
    return (
        "For each abstract below write two short lines, using ONLY that abstract:\n"
        "- motivation: why the authors did this study (the problem or tension they start from), at most 25 words;\n"
        "- rq: the research question the study answers, written as a question, at most 25 words.\n"
        "If the abstract does not say it, write an empty string. Do not invent findings, theories or numbers.\n"
        'Answer as JSON: {"items": [{"id": "W...", "motivation": "...", "rq": "...?"}]}\n\n' + "\n\n".join(lines))


def clean_queries(topic: str, queries: List[str]) -> List[str]:
    out: List[str] = []
    for q in [f'"{topic.strip()}"' if " " in topic.strip() else topic.strip()] + list(queries or []):
        q = " ".join(str(q).split())[:120]
        if q and q.lower() not in {x.lower() for x in out} and q.strip('"').lower() != "":
            out.append(q)
    return out[:ss.MAX_QUERIES]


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
    topic: str
    year_from: Optional[int]
    year_to: Optional[int]
    min_tier: int
    queries: List[str]
    round: int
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


# ------------------------------------------------------------------ graph
def build_graph(api_key: str, ask: Optional[Ask] = None, client: Optional[oa.Client] = None,
                checkpointer=None, abstract_fetch: Callable[[str], str] = ss.crossref_abstract):
    """The compiled Scout graph. `ask` = LLM call (None = no LLM); `client` = OpenAlex client (tests pass a fake)."""

    def _client() -> oa.Client:
        return client or oa.Client(api_key)

    def plan_queries(state: ScoutState):
        topic = state["topic"]
        if state.get("queries"):
            qs = clean_queries(topic, state["queries"])
            return {"queries": qs, "log": [_ev("plan_queries", "sc_queries_user", n=len(qs))]}
        if ask is None:
            qs = clean_queries(topic, [])
            return {"queries": qs, "log": [_ev("plan_queries", "sc_queries_fallback", n=len(qs))]}
        try:
            plan = ask(plan_prompt(topic), QueryPlan)
            qs = clean_queries(topic, plan.queries)
            ev = _ev("plan_queries", "sc_queries_llm", n=len(qs))
        except Exception as e:  # noqa: BLE001 - any LLM problem: search the topic itself
            qs = clean_queries(topic, [])
            ev = _ev("plan_queries", "sc_queries_fallback", n=len(qs), err=str(e)[:120])
        store.update_run(state["run_id"], queries=qs)
        return {"queries": qs, "log": [ev]}

    def search_openalex(state: ScoutState):
        c = _client()
        out = ss.search(api_key, state["queries"], state.get("year_from"), state.get("year_to"), client=c,
                        abstracts=False)
        rows = out["rows"]
        kept = ss.filter_tier(rows, state.get("min_tier", 0))
        shown = [_slim(dict(r, origin="search")) for r in kept[:SHOW_N]]
        counts = dict(out["counts"], after_tier=len(kept), shown=len(shown), calls=out.get("calls", 0),
                      cost_usd=out.get("cost_usd", 0.0), seconds=out.get("seconds"), from_cache=out.get("from_cache"))
        store.update_run(state["run_id"], n_returned=counts["returned"], n_unique=counts["unique"],
                         n_after_tier=counts["after_tier"], n_shown=counts["shown"], calls=counts["calls"],
                         cost_usd=counts["cost_usd"])
        return {"shown": shown, "counts": counts, "round": 1,
                "log": [_ev("search_openalex", "sc_search_done", returned=counts["returned"], unique=counts["unique"],
                            after_tier=counts["after_tier"], shown=counts["shown"], seconds=counts["seconds"],
                            cost=counts["cost_usd"], cache=bool(counts["from_cache"]))]}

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
        return {"shown": shown, "log": logs}

    def human_review(state: ScoutState):
        # pure node: everything above this line runs again on resume, so nothing else is done here
        answer = interrupt({"kind": "review", "round": state.get("round", 1),
                            "ids": [r["openalex_id"] for r in state.get("shown") or []]})
        keep = {k: (v or {}) for k, v in ((answer or {}).get("keep") or {}).items()}
        shown_ids = {r["openalex_id"] for r in state.get("shown") or []}
        keep = {k: v for k, v in keep.items() if k in shown_ids}
        decisions = dict(state.get("decisions") or {})
        decisions.update(keep)
        kept_rows = list(state.get("kept_rows") or []) + [r for r in state.get("shown") or [] if r["openalex_id"] in keep]
        want = bool((answer or {}).get("snowball")) and state.get("round", 1) == 1 and bool(kept_rows)
        return {"decisions": decisions, "kept_rows": kept_rows, "want_snowball": want,
                "log": [_ev("human_review", "sc_review_done", round=state.get("round", 1), kept=len(keep),
                            shown=len(shown_ids))]}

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

    def after_review(state: ScoutState) -> str:
        return "snowball" if state.get("want_snowball") else "persist_library"

    g = StateGraph(ScoutState)
    for name, fn in (("plan_queries", plan_queries), ("search_openalex", search_openalex),
                     ("score_and_draft", score_and_draft), ("human_review", human_review), ("snowball", snowball),
                     ("persist_library", persist_library)):
        g.add_node(name, fn)
    g.add_edge(START, "plan_queries")
    g.add_edge("plan_queries", "search_openalex")
    g.add_edge("search_openalex", "score_and_draft")
    g.add_edge("score_and_draft", "human_review")
    g.add_conditional_edges("human_review", after_review, ["snowball", "persist_library"])
    g.add_edge("snowball", "score_and_draft")
    g.add_edge("persist_library", END)
    return g.compile(checkpointer=checkpointer)


def draft_more(rows: List[Dict], ask: Ask, limit: int = SHOW_N) -> Dict[str, Dict]:
    """{item_id: {motivation, rq}} for rows with an abstract and no draft yet (one LLM call)."""
    todo = [r for r in rows if r.get("abstract") and not r.get("motivation")][:limit]
    if not todo:
        return {}
    return check_drafts(ask(draft_prompt(todo), Drafts), {r["openalex_id"] for r in todo})


NODES = ("plan_queries", "search_openalex", "score_and_draft", "human_review", "snowball", "persist_library")


# ------------------------------------------------------------------ running it
def open_checkpointer(path: Optional[str] = None) -> SqliteSaver:
    path = path or str(Path(db.DB_PATH).with_name(CHECKPOINT_NAME))
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def config(thread_id: str) -> Dict:
    return {"configurable": {"thread_id": thread_id}}


def new_run(topic: str, year_from: Optional[int], year_to: Optional[int], min_tier: int) -> Dict:
    run_id = "R" + uuid.uuid4().hex[:10]
    thread_id = "scout-" + run_id
    store.start_run(run_id, thread_id, topic.strip(), year_from, year_to, min_tier)
    return {"run_id": run_id, "thread_id": thread_id,
            "input": {"run_id": run_id, "topic": topic.strip(), "year_from": year_from, "year_to": year_to,
                      "min_tier": min_tier, "round": 0, "log": []}}


def stream(graph, payload, thread_id: str, on_node: Optional[Callable[[str, Dict], None]] = None) -> Dict:
    """Run until the next interrupt or the end. on_node(node, update) is called after every node (live log).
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


TOPIC_RE = re.compile(r"\S")


def topic_ok(topic: str) -> bool:
    return bool(topic and TOPIC_RE.search(topic) and len(topic.strip()) >= 3)
