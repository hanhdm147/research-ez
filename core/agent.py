"""Step 6b-1: LangGraph agent that turns the gaps of core/gaps.py into reviewed Gap Cards.

    START -> router -> query -> fill -> write_card -> citation_check -> critic -> fill ...
    router   -> clarify (interrupt, at most once) -> router   neither X nor Y found in the question
    router   -> END                                           only gap types 4 / 6 / 7 asked for
    fill     -> approval (interrupt)                          TOP_K cards ready, or no gap left
    critic   -> write_card                                    "may already be done": rewritten once, narrower
    approval -> save -> fill                                  approve / edit
    approval -> reject -> fill                                the next gap takes the free place

Golden rule: the LLM never creates a relationship or a citation. It reads the question (router) and
writes title, description and research question (write_card). Gaps, types, X, Y and citations are
copied from core/gaps.py by Python. Nothing is saved without a reviewer decision.

A node that calls interrupt() runs again from its start when resumed, so clarify and approval do
nothing else: no LLM call, no write. The state holds plain dicts / lists / strings only, because the
SQLite checkpointer stores it (a pending review survives an app restart).
No UI text here: codes and numbers only, ui/classic_tools.py translates them.
"""

import re
import sqlite3
from pathlib import Path
from typing import Callable, Dict, List, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

import core.db as db
from core.gaps import MVP_TYPES, find_gaps, load_inputs
from core.gaps_small import pair_lookup
from core.llm import LLMUnavailable
from core.normalize import norm_text
from core.schema import GapCardText, RouterAnswer

CHECKPOINT_NAME = "agent_checkpoints.db"   # own file next to research_gap.db (git-ignored)
TOP_K = 3                  # Gap Cards per question (proposal: top-3)
MAX_RETRIES = 2            # write_card is asked again at most 2 times
MAX_SKIPPED = 3            # stop after this many gaps that could not be written (saves free calls)
UNSUPPORTED_TYPES = (7,)               # Guidebook types without a finder function (type 4: FB-13)
NOVELTY_NOT_CHECKED = "not_checked"    # no critic, or the critic could not decide (core/novelty.py)
NOVELTY_DONE = "maybe_done"            # sends the card back to write_card, once per gap
TEXT_FIELDS = ("title", "description", "research_question")
DECISIONS = ("approve", "edit", "reject")
STRENGTH_RANK = {"high": 0, "medium": 1, "low": 2}
RECURSION_LIMIT = 200
PROVENANCE_LOCK = True     # FB-14: one card per (X, Y) and the pair / "untested" checks (tests may turn it off)
GENERIC = {"gap", "gaps", "research", "study", "studies", "paper", "papers", "effect", "effects", "what",
           "which", "the", "are", "there", "about", "and", "for", "how", "does", "any", "with", "from",
           "that", "still"}
NOT_AUTHORS = {"in", "since", "by", "after", "before", "until", "from"}


class State(TypedDict, total=False):
    question: str
    allow_ask: bool
    asked: bool
    route: dict            # {types, x, y, keywords, unsupported}
    queue: List[dict]      # ranked gaps not yet written
    gap: Optional[dict]    # gap being written
    draft: Optional[dict]  # its text
    attempts: int
    problem: str
    revised: bool          # this gap was already sent back by the critic
    fallback: Optional[dict]  # the card before the rewrite, kept if the rewrite fails
    cards: List[dict]
    skipped: List[dict]
    stop_fill: bool
    decision: dict
    saved: List[str]
    outcome: str           # "", not_found, unsupported_type, llm_unavailable


def _no_status(code: str, params: dict) -> None:
    pass


# ------------------------------------------------------------------ pure helpers (no LLM)
def find_nodes(text: str, nodes: List[str]) -> List[str]:
    """Construct names that appear in the text, in order of appearance."""
    t, hits = norm_text(text), []
    for n in nodes:
        m = re.search(r"(?<!\w)" + re.escape(norm_text(n)) + r"(?!\w)", t) if norm_text(n) else None
        if m:
            hits.append((m.start(), n))
    return [n for _, n in sorted(hits)]


def _word_keywords(text: str) -> List[str]:
    return [w for w in re.findall(r"[^\W\d_]{3,}", (text or "").lower()) if w not in GENERIC]


def clean_route(answer: Optional[RouterAnswer], question: str, nodes: List[str]) -> dict:
    """Router answer -> route. Names outside the graph are dropped; when none is left, the names
    written in the question itself are used. answer=None (no LLM) = names and words only."""
    types = [int(t) for t in dict.fromkeys(answer.gap_types if answer else [])]
    by_norm = {norm_text(n): n for n in nodes}
    x = by_norm.get(norm_text(answer.x or "")) if answer else None
    y = by_norm.get(norm_text(answer.y or "")) if answer else None
    if not x and not y:
        found = find_nodes(question, nodes) + [None, None]
        x, y = found[0], found[1]
    words = answer.keywords if answer and answer.keywords else _word_keywords(question)
    return {"types": [t for t in types if t in MVP_TYPES], "x": x, "y": y,
            "keywords": list(dict.fromkeys(w.strip().lower() for w in words if w and w.strip())),
            "unsupported": [t for t in types if t in UNSUPPORTED_TYPES]}


def gap_nodes(gap: dict) -> set:
    """Every construct a gap is about."""
    p = gap.get("params") or {}
    return {n for n in [gap.get("x"), gap.get("y"), p.get("moderator"), *(p.get("mentioned") or []),
                        *(p.get("covered_outcomes") or []), *(p.get("missing_outcomes") or []),
                        *(p.get("theory") and [p["theory"]] or [])] if n}


def _keyword_hits(gap: dict, keywords: List[str]) -> int:
    theory = (gap.get("params") or {}).get("theory") or ""        # type 6 single_theory
    text = " ".join(sorted(gap_nodes(gap)) + [theory] + [e.get("quote") or "" for e in gap["evidence"]])
    words = set(re.findall(r"\w+", norm_text(text)))
    hits = 0
    for k in keywords:
        parts = set(re.findall(r"\w+", norm_text(k)))
        hits += bool(parts) and parts <= words
    return int(hits)


def rank_gaps(gaps: List[dict], route: dict) -> List[dict]:
    """Gaps that fit the route, best first. A gap fits when X or Y is one of its constructs, or a
    keyword appears in its constructs or quotes (type 8 gaps often have no X / Y). With no X, Y and
    keyword at all, every gap of the asked types fits."""
    wanted = {n for n in (route.get("x"), route.get("y")) if n}
    keywords = route.get("keywords") or []
    rows = []
    for g in gaps:
        if route.get("types") and g["type"] not in route["types"]:
            continue
        nodes, words = len(wanted & gap_nodes(g)), _keyword_hits(g, keywords)
        if (wanted or keywords) and not nodes and not words:
            continue
        rows.append(((-nodes, -words, STRENGTH_RANK.get(g.get("strength"), 3), -g.get("n_papers", 0),
                      -g.get("score", 0), g["gap_id"]), g))
    return [g for _, g in sorted(rows, key=lambda r: r[0])]


def citations_of(gap: dict) -> List[dict]:
    """Citations copied from the gap's evidence: citekey, page and quote all present, quotes that
    failed the page check left out, duplicates removed."""
    out, seen = [], set()
    for e in gap.get("evidence") or []:
        if e.get("role") == "paper_meta" and e.get("citekey"):   # FB-13 paper-level gap: a coded value, no page
            key = (e["citekey"], None, (e.get("quote") or "").strip())
            if key not in seen:
                seen.add(key)
                out.append({"citekey": key[0], "page": None, "quote": key[2], "kind": "paper_meta"})
            continue
        key = (e.get("citekey"), e.get("page"), (e.get("quote") or "").strip())
        if not all(key) or key in seen or e.get("verify_status") == "UNVERIFIED":
            continue
        seen.add(key)
        out.append({"citekey": key[0], "page": key[1], "quote": key[2]})
    return out


UNTESTED_CLAIM = re.compile(
    r"\b(has|have) not (yet )?been (tested|examined|studied|investigated|explored)|\buntested\b|"
    r"\bno (prior |previous |existing )?(study|studies|research) (has|have)|\bnever (been )?(tested|examined|studied)|"
    r"\bremains? (unexplored|unexamined|untested)", re.IGNORECASE)


def _names_pair(text: str, name: Optional[str]) -> bool:
    """True when the text names the construct (every content word of 4+ letters, or the whole name)."""
    if not name:
        return True
    t = norm_text(text)
    n = norm_text(name)
    if n in t:
        return True
    words = [w for w in re.findall(r"[a-z]{4,}", n) if w not in GENERIC]
    return bool(words) and all(w[:5] in t for w in words)


def check_draft(draft: Optional[dict], citations: List[dict], gap: Optional[dict] = None) -> str:
    """'' when the text is usable, else a code. A paper named in the text ("Kim_2023" or
    "Kim et al. (2023)") must be one of the cited papers.
    FB-14 provenance lock (with `gap`): the title + research question must name the card's X and Y
    ('pair_missing'), and a claim that the pair was "not tested" is refused when the library holds
    any direct, mediated or moderated row for it ('contradicts_library')."""
    if not draft or any(not (draft.get(f) or "").strip() for f in TEXT_FIELDS):
        return "empty_field"
    text = " ".join(draft[f] for f in TEXT_FIELDS)
    if gap is not None and gap.get("x") and gap.get("y"):
        head = f"{draft['title']} {draft['research_question']}"
        if not (_names_pair(head, gap["x"]) and _names_pair(head, gap["y"])):
            return "pair_missing"
        counts = ((gap.get("pack") or {}).get("counts") or {})
        if UNTESTED_CLAIM.search(text) and (counts.get("direct") or counts.get("mediated") or counts.get("moderated")):
            return "contradicts_library"
    known = {c["citekey"].lower() for c in citations}
    named = re.findall(r"\b([A-Z][\w-]*?)_(\d{4})", text)
    named += [(n, y) for n, y in re.findall(
        r"\b([A-Z][\w-]+)(?:\s+et al\.?|\s+(?:and|&)\s+[A-Z][\w-]+)?,?\s*\(?((?:19|20)\d{2})\b", text)
        if n.lower() not in NOT_AUTHORS and "_" not in n]
    return "unknown_paper" if any(not any(k.startswith(f"{n}_{y}".lower()) for k in known)
                                  for n, y in named) else ""


def dedupe_pairs(queue: List[dict], tests: Optional[List[dict]] = None) -> List[dict]:
    """FB-14: one card per (X, Y) per question. The first (best-ranked) gap of a pair stays; the
    reason codes of the others go to its 'also' list and their evidence is merged. Gaps without both
    X and Y are kept as they are. With `tests`, each pair gap carries its evidence pack (FB-15)."""
    from core.gaps_small import evidence_pack
    out, by = [], {}
    for g in queue:
        key = (g.get("x"), g.get("y"))
        if not (key[0] and key[1]):
            out.append(g)
            continue
        if key in by:
            first = by[key]
            first.setdefault("also", [])
            code = f"{g['type']}:{g['reason_code']}"
            if code not in first["also"]:
                first["also"].append(code)
            seen = {(e.get("citekey"), e.get("page"), e.get("quote")) for e in first["evidence"]}
            first["evidence"] = first["evidence"] + [e for e in g["evidence"]
                                                     if (e.get("citekey"), e.get("page"), e.get("quote")) not in seen]
            continue
        g = dict(g)
        if tests is not None and not g.get("pack"):
            g["pack"] = evidence_pack(tests, key[0], key[1])
        by[key] = g
        out.append(g)
    return out


def make_card(gap: dict, draft: dict) -> dict:
    """A Gap Card (Guidebook 8.2; same field names as the eval run files)."""
    return {"gap_id": gap["gap_id"], "gap_type": gap["type"], "type_code": gap["type_code"],
            "reason_code": gap["reason_code"], "x": gap.get("x"), "y": gap.get("y"),
            "strength": gap.get("strength"), **{f: draft[f].strip() for f in TEXT_FIELDS},
            "citations": citations_of(gap), "novelty_label": NOVELTY_NOT_CHECKED,
            "related_papers": [], "novelty": {}, "search_queries": list(draft.get("search_queries") or []),
            "params": gap.get("params") or {}, "status": "pending",
            "evidence_pack": gap.get("pack"), "also": list(gap.get("also") or [])}


# ------------------------------------------------------------------ prompts
def router_prompt(question: str, nodes: List[str]) -> str:
    return ("You route a research-gap question to Python functions. Do not answer the question.\n"
            "Gap types: 1 conflicting evidence, 2 knowledge void (thin evidence, missing mechanism, moderator), "
            "3 context / population, 4 methodological (design, cross-sectional, intention only), 5 measurement, 6 theoretical, "
            "7 practice vs. research, 8 author-stated (limitations, future research).\n"
            "gap_types: only the types the question clearly asks for; empty list = any type.\n"
            "x, y: cause and effect, copied EXACTLY from the construct list, or null.\n"
            "keywords: up to 6 English content words or short phrases from the question.\n\n"
            "Constructs:\n" + "\n".join(f"- {n}" for n in nodes) + f"\n\nQuestion: {question}\n\n"
            'Return JSON: {"gap_types": [], "x": null, "y": null, "keywords": []}')


def card_prompt(gap: dict, citations: List[dict], question: str, problem: str = "",
                done: Optional[List[dict]] = None) -> str:
    facts = [f"Gap type: {gap['type']} ({gap['type_code']}), rule: {gap['reason_code']}",
             f"X: {gap.get('x') or '-'}", f"Y: {gap.get('y') or '-'}", f"Details: {gap.get('params')}",
             f"Tests: {gap.get('n_tests')}, papers: {gap.get('n_papers')}, strength: {gap.get('strength')}"]
    pack = gap.get("pack") or {}
    if pack:
        c = pack.get("counts") or {}
        facts.append(f"Library rows on X -> Y: direct {c.get('direct', 0)}, mediated {c.get('mediated', 0)} "
                     f"(via {', '.join(sorted({i.get('mediator') or '?' for i in pack.get('mediated') or []})) or '-'}), "
                     f"moderated {c.get('moderated', 0)} "
                     f"(by {', '.join(sorted({m for i in pack.get('moderated') or [] for m in i.get('moderators') or []})) or '-'})")
    if gap.get("also"):
        facts.append(f"Other rules that found the same pair: {', '.join(gap['also'])}")
    quotes = [f"[{c['citekey']}, p. {c['page']}] {c['quote']}" for c in citations]
    fix = (f"Your previous answer was refused ({problem}). Fill every field and name only papers "
           "listed below.\n" if problem else "")
    if done:
        fix += ("These outside papers may already have studied the gap; narrow it (for example the context, "
                "measure or moderator in the facts), but do not name them:\n"
                + "\n".join(f"- {p.get('title')} ({p.get('year')})" for p in done) + "\n")
    return ("Write up ONE research gap that a Python program computed from a set of papers. Rules:\n"
            "- Use only the facts and quotes below. Never add a relationship, result or paper.\n"
            "- The program read only this set of papers: never claim that nobody has studied it.\n"
            "- The title and the research question must name X and Y as given (when given).\n"
            "- If the library has direct, mediated or moderated rows on X -> Y, never write that the link "
            "is untested.\n"
            "- English. title: at most 15 words. description: 2-4 sentences, what is known and what is "
            "missing. research_question: one sentence. search_queries: 2-3 plain literature searches of 3-6 "
            f"words each, to check whether someone already studied this gap.\n{fix}\nUser question: {question}\n\nFacts:\n"
            + "\n".join(facts) + "\n\nQuotes:\n" + "\n".join(quotes)
            + '\n\nReturn JSON: {"title": "", "description": "", "research_question": "", "search_queries": [""]}')


# ------------------------------------------------------------------ graph
def _stub_critic(card: dict, gap: dict) -> dict:
    """Placeholder until step 6c (OpenAlex): the card says its novelty was not checked."""
    return {"novelty_label": NOVELTY_NOT_CHECKED, "related_papers": []}


def _pending_card(state: State) -> dict:
    return next(c for c in state["cards"] if c["status"] == "pending")


def _with_card(state: State, new: dict) -> List[dict]:
    return [new if c["gap_id"] == new["gap_id"] else c for c in state["cards"]]


def build_agent(ask: Callable[[str, type], object], checkpointer,
                inputs: Callable[[], Dict] = load_inputs,
                critic: Callable[[dict, dict], dict] = _stub_critic,
                on_status: Callable[[str, dict], None] = _no_status):
    """Compiled graph. ask(prompt, schema) -> schema object, or raises LLMUnavailable."""

    def router(state: State) -> dict:
        nodes = sorted({n for t in inputs()["tests"] for n in (t["x"], t["y"])})
        on_status("agent_router", {})
        try:
            answer = ask(router_prompt(state["question"], nodes), RouterAnswer)
        except LLMUnavailable:
            answer = None      # names and words in the question still work
        route = clean_route(answer, state["question"], nodes)
        unsupported = route["unsupported"] and not route["types"]
        return {"route": route, "outcome": "unsupported_type" if unsupported else ""}

    def after_router(state: State) -> str:
        if state["outcome"]:
            return END
        missing = not state["route"]["x"] and not state["route"]["y"]
        return "clarify" if missing and state["allow_ask"] and not state["asked"] else "query"

    def clarify(state: State) -> dict:
        answer = interrupt({"kind": "clarify", "question": state["question"]})
        text = str((answer or {}).get("text") or "").strip() if isinstance(answer, dict) else str(answer or "")
        return {"asked": True, "question": f"{state['question']}\n{text}".strip()}

    def query(state: State) -> dict:
        d = inputs()
        gaps = find_gaps(d["tests"], d["contexts"], d["pages"], d["paper_years"], MVP_TYPES,
                         d["approved_citekeys"], theories=d.get("theories"),
                         paper_meta=d.get("paper_meta"), n_library=d.get("n_library"))
        queue = rank_gaps(gaps, state["route"])
        rx, ry = state["route"].get("x"), state["route"].get("y")
        if rx and ry and not any(g.get("x") == rx and g.get("y") == ry for g in queue):
            # FB-13 / FB-15: a named pair without a gap still gets a card with its evidence pack
            look = pair_lookup(d["tests"], rx, ry)
            if look:
                queue = [look] + queue
        if PROVENANCE_LOCK:
            queue = dedupe_pairs(queue, d["tests"])
        on_status("agent_query", {"n": len(queue)})
        return {"queue": queue, "cards": [], "skipped": [], "saved": [], "stop_fill": False,
                "outcome": "" if queue else "not_found"}

    def fill(state: State) -> dict:
        kept = [c for c in state["cards"] if c["status"] != "rejected"]
        if state["queue"] and len(kept) < TOP_K and not state["stop_fill"]:
            return {"gap": state["queue"][0], "queue": state["queue"][1:], "draft": None, "attempts": 0,
                    "problem": "", "revised": False, "fallback": None}
        return {"gap": None}

    def after_fill(state: State) -> str:
        if state["gap"]:
            return "write_card"
        return "approval" if any(c["status"] == "pending" for c in state["cards"]) else END

    def write_card(state: State) -> dict:
        gap, cites = state["gap"], citations_of(state["gap"])
        if not cites:
            return {"draft": None, "problem": "no_citation"}
        n = state["attempts"] + 1
        on_status("agent_write", {"attempt": n, "gap_id": gap["gap_id"]})
        try:
            done = (state.get("fallback") or {}).get("related_papers")
            text = ask(card_prompt(gap, cites, state["question"], state["problem"], done), GapCardText)
        except LLMUnavailable:
            return {"draft": None, "problem": "llm_unavailable", "attempts": n}
        draft = {f: getattr(text, f) for f in (*TEXT_FIELDS, "search_queries")}
        return {"draft": draft, "problem": "", "attempts": n}

    def citation_check(state: State) -> dict:
        problem = state["problem"] or check_draft(state["draft"], citations_of(state["gap"]),
                                                     state["gap"] if PROVENANCE_LOCK else None)
        if not problem:
            return {"problem": "", "cards": state["cards"] + [make_card(state["gap"], state["draft"])]}
        final = problem in ("no_citation", "llm_unavailable")
        if not final and state["attempts"] <= MAX_RETRIES:
            return {"problem": problem}
        if state.get("fallback"):      # the narrower version failed: keep the first card, with its label
            return {"problem": "give_up", "cards": state["cards"] + [state["fallback"]], "fallback": None,
                    "stop_fill": problem == "llm_unavailable"}
        skipped = state["skipped"] + [{"gap_id": state["gap"]["gap_id"], "problem": problem}]
        out = {"problem": "give_up", "skipped": skipped,
               "stop_fill": problem == "llm_unavailable" or len(skipped) >= MAX_SKIPPED}
        if problem == "llm_unavailable":
            out["outcome"] = "llm_unavailable"
        return out

    def after_check(state: State) -> str:
        return {"": "critic", "give_up": "fill"}.get(state["problem"], "write_card")

    def critic_node(state: State) -> dict:
        card = {**state["cards"][-1], **critic(state["cards"][-1], state["gap"])}
        if card["novelty_label"] == NOVELTY_DONE and not state["revised"]:
            return {"cards": state["cards"][:-1], "fallback": card, "revised": True, "attempts": 0}
        return {"cards": state["cards"][:-1] + [card], "fallback": None}

    def after_critic(state: State) -> str:
        return "write_card" if state.get("fallback") else "fill"

    def approval(state: State) -> dict:
        decision = interrupt({"kind": "approval", "card": _pending_card(state)})
        return {"decision": decision if isinstance(decision, dict) else {}}

    def after_approval(state: State) -> str:
        """An invalid or outdated decision (another card's gap_id, an empty edit) asks again."""
        card, d = _pending_card(state), state["decision"]
        if d.get("decision") not in DECISIONS or d.get("gap_id") != card["gap_id"]:
            return "approval"
        edits = d.get("card") or {}
        if d["decision"] == "edit" and any(not str(edits.get(f, card[f]) or "").strip() for f in TEXT_FIELDS):
            return "approval"
        return "reject" if d["decision"] == "reject" else "save"

    def reject(state: State) -> dict:
        return {"cards": _with_card(state, {**_pending_card(state), "status": "rejected"})}

    def save(state: State) -> dict:
        edited = state["decision"]["decision"] == "edit"
        edits = (state["decision"].get("card") or {}) if edited else {}
        card = {**_pending_card(state), **{f: str(edits[f]).strip() for f in TEXT_FIELDS if f in edits},
                "status": "edited" if edited else "approved"}
        new = db.save_approved_gap(card, state["question"])
        on_status("agent_saved" if new else "agent_already_saved", {"gap_id": card["gap_id"]})
        return {"cards": _with_card(state, card),
                "saved": state["saved"] + ([card["gap_id"]] if new else [])}

    g = StateGraph(State)
    for name, fn in (("router", router), ("clarify", clarify), ("query", query), ("fill", fill),
                     ("write_card", write_card), ("citation_check", citation_check),
                     ("critic", critic_node), ("approval", approval), ("reject", reject), ("save", save)):
        g.add_node(name, fn)
    g.add_edge(START, "router")
    g.add_conditional_edges("router", after_router, ["clarify", "query", END])
    g.add_edge("clarify", "router")
    g.add_conditional_edges("query", lambda s: "fill" if s["queue"] else END, ["fill", END])
    g.add_conditional_edges("fill", after_fill, ["write_card", "approval", END])
    g.add_edge("write_card", "citation_check")
    g.add_conditional_edges("citation_check", after_check, ["critic", "fill", "write_card"])
    g.add_conditional_edges("critic", after_critic, ["write_card", "fill"])
    g.add_conditional_edges("approval", after_approval, ["approval", "reject", "save"])
    g.add_edge("reject", "fill")
    g.add_edge("save", "fill")
    return g.compile(checkpointer=checkpointer)


# ------------------------------------------------------------------ running it
def open_checkpointer(path: Optional[str] = None) -> SqliteSaver:
    """SQLite checkpointer in its own file (default: next to core.db.DB_PATH). Keep the returned
    object for the life of the app; close it with .conn.close()."""
    path = path or str(Path(db.DB_PATH).with_name(CHECKPOINT_NAME))
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def has_checkpoints() -> bool:
    """False when no question was ever asked (so the UI does not create an empty file)."""
    return Path(db.DB_PATH).with_name(CHECKPOINT_NAME).exists()


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}


def pending(graph, thread_id: str) -> Optional[dict]:
    """What the run waits for: {'kind': 'clarify', ...}, {'kind': 'approval', 'card': ...} or None."""
    for task in graph.get_state(_config(thread_id)).tasks:
        for it in task.interrupts:
            return it.value
    return None


def result(graph, thread_id: str) -> dict:
    """Plain summary of a run for the UI and the evaluation."""
    s = graph.get_state(_config(thread_id)).values
    return {"question": s.get("question") or "", "pending": pending(graph, thread_id), "outcome": s.get("outcome") or "",
            "route": s.get("route") or {}, "cards": s.get("cards") or [],
            "skipped": s.get("skipped") or [], "saved": s.get("saved") or []}


def open_reviews(graph, limit: int = 20) -> List[dict]:
    """Questions still waiting for the reviewer, newest first (also after an app restart):
    [{'thread_id', 'question', 'kind'}]."""
    saver = graph.checkpointer
    saver.setup()
    with saver.lock:
        ids = [r[0] for r in saver.conn.execute(
            "SELECT thread_id FROM checkpoints WHERE checkpoint_ns = '' GROUP BY thread_id "
            "ORDER BY MAX(checkpoint_id) DESC LIMIT ?", (limit,))]
    out = []
    for tid in ids:
        p = pending(graph, tid)
        if p:
            q = graph.get_state(_config(tid)).values.get("question") or ""
            out.append({"thread_id": tid, "question": q.splitlines()[0] if q else "", "kind": p["kind"]})
    return out


def start(graph, question: str, thread_id: str, allow_ask: bool = True) -> dict:
    """Ask a new question. allow_ask=False (evaluation) never stops to ask for X / Y."""
    graph.invoke({"question": question, "allow_ask": allow_ask, "asked": False, "cards": [],
                  "skipped": [], "saved": [], "queue": []}, _config(thread_id))
    return result(graph, thread_id)


def resume(graph, thread_id: str, answer: dict) -> dict:
    """Answer the pending interrupt: {'text': ...} for clarify; {'decision': 'approve' | 'edit' |
    'reject', 'gap_id': ..., 'card': {...}} for approval. gap_id must be the waiting card, so a
    repeated click on an old card changes nothing. Nothing pending = nothing happens."""
    if pending(graph, thread_id) is not None:
        graph.invoke(Command(resume=answer), _config(thread_id))
    return result(graph, thread_id)
