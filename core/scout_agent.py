"""Research EZ Scout: the agent team (LangGraph, supervisor pattern) with human approval. No UI text.

FB-95 / FB-96 (Hân 2026-12-05, spec docs/specs/archive/scout-chat.md): the user writes an idea in plain words; four
named agents work on it and the UI shows their work as a chat.

    START -> intake (Alvin) -> confirm_keywords (You: HITL #1) -> coordinator (Alvin)
                                    --route()--> trend_finder (MiMi)     --+
                                    ^            search_openalex (Leo)   --+  every worker returns
                                    |            score_and_draft (Bella) --+  to the coordinator
                                    +------------human_review (You: HITL #2, interrupt()) --+
                                                 snowball (Leo) ----------------------------+
                                                 persist_library (Alvin) -> END

- route() is plain Python over the state (never the LLM): trend -> search -> (one broadened search when
  fewer than MIN_FOUND papers pass the tier filter) -> rank -> review -> snowball round or save.
- The LLM makes 2 calls per run: intake (idea -> title, phenomenon, concepts, queries) and the batched
  one-line Motivation + RQ drafts. Search, trends, tiers, ranking, snowball overlap and saving are Python.
- confirm_keywords (Section 12, HITL #1) is a pure interrupt() node right after intake: the student picks 1 or 2
  of the five English `keyword_options`; Command(resume={"keywords": [...]}) rebuilds the queries with
  scout_relevance.build_anchored_queries (1 keyword = the anchor, 2 = a pair anchor "k1 + k2"). It is skipped
  when the caller gives `queries`, when the intake has no options (no LLM) or when the graph is built with
  confirm_keywords=False (the default; the Scout page turns it on).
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
import json
import re
import sqlite3
import uuid
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Callable, Dict, List, Optional, Sequence, TypedDict

from pydantic import BaseModel, Field

import core.db as db
from core import journal_tiers as jt
from core import llm_errors, llm_speed_guard as speed
from core import openalex as oa
from core import scout_relevance as sr
from core import scout_field as radar
from core import scout_search as ss
from core import scout_store as store
from core import scout_trends as tr

if TYPE_CHECKING:
    from langgraph.checkpoint.sqlite import SqliteSaver

CHECKPOINT_NAME = "scout_checkpoints.db"
SHOW_N = 25            # papers shown for review in round 1
SNOW_SHOW_N = 15       # papers shown in the snowball round
DRAFT_FIRST = 10       # Motivation drafts made before the review opens; the rest on request (UX review 04/12)
DRAFT_ABSTRACT_CHARS = 1400
MAX_WORDS = 70
MIN_FOUND = 5          # fewer papers after the tier filter -> Leo broadens the queries once
MAX_KEYWORDS = sr.MAX_KEYWORDS      # HITL #1: the student picks at least 1 and at most 2 keywords
IDEA_MIN_WORDS, IDEA_MAX_WORDS = 3, 200
IDEA_MAX_CHARS = 2000  # UX-3: character limit (2000 chars); 200-word cap removed
Ask = Callable[[str, type], BaseModel]   # ask(prompt, schema) -> parsed answer; raises on failure
Fetch = Callable[..., object]

# who works in which node (the UI maps these ids to names, avatars and roles)
AGENT_OF = {"intake": "alvin", "confirm_keywords": "user", "coordinator": "alvin", "trend_finder": "mimi", "search_openalex": "leo",
            "snowball": "leo", "score_and_draft": "bella", "human_review": "user", "persist_library": "alvin",
            "plan_queries": "alvin"}
NODES = ("intake", "confirm_keywords", "coordinator", "trend_finder", "search_openalex", "score_and_draft", "human_review",
         "snowball", "persist_library")


# ------------------------------------------------------------------ LLM schemas and prompts
class IdeaPlan(BaseModel):
    anchor: str = ""                 # FB-97: the student's subject, 1-4 words (default: an older answer shape)
    synonyms: List[str] = Field(default_factory=list)
    facets: List[str] = Field(default_factory=list)
    title: str = ""
    phenomenon: str = ""
    concepts: List[str] = Field(default_factory=list)
    queries: List[str] = Field(default_factory=list)
    acronym_interpretations: Dict[str, str] = Field(default_factory=dict)
    keyword_options: List[str] = Field(default_factory=list)   # Section 12: 5 English keywords to choose from


class QueryPlan(BaseModel):          # kept for callers of the older graph
    queries: List[str] = Field(default_factory=list)


class DraftItem(BaseModel):
    id: str
    motivation: str = ""


class Drafts(BaseModel):
    items: List[DraftItem] = Field(default_factory=list)


def intake_prompt(idea: str) -> str:
    """FB-97: faithful to the student's subject (no invented technology / IS angle, request words ignored)."""
    return ("Expand uppercase abbreviations in acronym_interpretations using context. For OIA with "
            "scholarships or international students, use Office of International Affairs. Translate local "
            "phenomena into academic English such as scholarship disbursement delay and international "
            "student mental health. Never transliterate individual Vietnamese syllables.\n" + (
        "You coordinate a literature-search team for a PhD student in business, management, marketing, "
        "tourism, HR, operations or information systems.\n"
        "The student described an idea in their own words (Vietnamese, English or Chinese):\n"
        f"<<<{idea}>>>\n\n"
        "RULES:\n"
        "1. Stay strictly faithful to the student's subject. NEVER invent a technology, AI or IS angle "
        "that the student did not mention.\n"
        "2. Ignore requests about the search itself (e.g. 'new research directions', 'suggest 10 papers', "
        "'top journals', 'keywords').\n"
        "3. If the student describes a behaviour without naming it (e.g. workers doing the bare minimum without "
        "quitting), name that exact phenomenon (e.g. 'quiet quitting').\n\n"
        "Answer in ENGLISH as JSON with eight fields:\n"
        "- anchor: the core subject of the idea in 1 to 3 English words, staying with the student's subject "
        "(e.g. 'spiritual tourism', 'product return', 'quiet quitting'). It must be an established phrase that "
        "often appears in journal article titles. NEVER join two concepts into one anchor: when the idea combines "
        "two (e.g. AI agents + travel planning, AI-generated videos + addiction), the anchor is the main "
        "phenomenon the student wants to explain and the other concept goes into facets;\n"
        "- synonyms: 0 to 4 close academic equivalents of the anchor used in journals, each 1 to 3 words "
        "(e.g. ['religious tourism', 'pilgrimage', 'faith-based tourism']); equivalents ONLY, not separate topics;\n"
        "- facets: 0 to 3 specific aspects, mechanisms or contexts the student ACTUALLY mentioned "
        "(e.g. ['AI agent', 'delegation', 'spiritual tourism']; [] if none);\n"
        "- title: a short research topic of at most 8 words matching the idea;\n"
        "- phenomenon: one sentence naming the real-world phenomenon or problem in the idea;\n"
        "- concepts: 2 to 4 academic terms for the idea; the FIRST item must be the anchor;\n"
        "- queries: 3 to 5 OpenAlex search queries (at most 8 words each); EVERY query must contain the anchor "
        "or one synonym (in double quotes if multi-word); no years, no journal names, no boolean NOT.\n"
        "- keyword_options: exactly 5 distinct English keywords the student can choose from, each 1 to 3 words; "
        "cover BOTH the context (setting, population, industry, place) and the concepts (phenomenon, construct) "
        "of the idea; the anchor is one of them; no request words, no invented angles.\n"
        "Do not invent numbers or findings.\n"
        'Answer as JSON: {"anchor": "...", "synonyms": ["..."], "facets": ["..."], '
        '"title": "...", "phenomenon": "...", "concepts": ["..."], "queries": ["..."], '
        '"keyword_options": ["..."], "acronym_interpretations": {"ACRONYM": "full name"}}'))


def plan_prompt(topic: str) -> str:   # older graph; kept for reference and old tests
    return intake_prompt(topic)


def draft_prompt(items: List[Dict], language: str = "English") -> str:
    lines = [f"[{r['openalex_id']}] {r['title']}\n{(r.get('abstract') or '')[:DRAFT_ABSTRACT_CHARS]}" for r in items]
    return (
        "For each paper, write its Motivation using only the abstract below. Use 2–3 complete sentences "
        "and aim for 45–70 words. Explain the context or problem, the research gap, and the study objective. "
        f"Write the Motivation in {language}. "
        "Omit details the abstract does not support. Return an empty string if there is no evidence of motivation.\n"
        'Answer as JSON: {"items": [{"id": "W...", "motivation": "..."}]}\n\n' + "\n\n".join(lines))


class Translation(BaseModel):
    motivation: str = ""
    abstract: str = ""


TRANSLATE_TO = {"vi": "Vietnamese", "zh-TW": "Traditional Chinese (Taiwan)"}


def translate_prompt(motivation: str, abstract: str, lang_code: str) -> str:
    """FB-108 / UX-3: translate both Motivation and Abstract into the UI language (vi or zh-TW) in one call."""
    return (
        f"Translate into {TRANSLATE_TO[lang_code]}. Preserve all sentences and technical terms. Leave empty fields empty.\n"
        f"motivation: <<<{motivation or ''}>>>\nabstract: <<<{(abstract or '')[:4500]}>>>\n"
        'Answer as JSON: {"motivation": "...", "abstract": "..."}')


def translate_drafts(motivation: str, abstract: str, lang_code: str, ask: Ask) -> Dict[str, str]:
    """One LLM call translating both Motivation and Abstract; raises on failure."""
    if lang_code not in TRANSLATE_TO:
        return {"motivation": motivation or "", "abstract": abstract or ""}
    ans = ask(translate_prompt(motivation, abstract, lang_code), Translation)
    return {"motivation": " ".join((ans.motivation or "").split())[:1000],
            "abstract": " ".join((ans.abstract or "").split())[:5000]}


def _quote(term: str) -> str:
    return sr.quote_term(term)


def clean_queries(topic: str, queries: List[str], *, synonyms: Sequence[str] = (),
                  facets: Sequence[str] = ()) -> List[str]:
    """Queries for OpenAlex. With a topic (the anchor) every query holds the anchor or a synonym (FB-97);
    without one (queries given by a caller) they are only cleaned and deduplicated."""
    if not (topic and topic.strip()):
        out: List[str] = []
        for q in list(queries or []):
            q = " ".join(str(q).split())[:120]
            if q and q.strip('"').strip() and q.lower() not in {x.lower() for x in out}:
                out.append(q)
        return out[:ss.MAX_QUERIES]
    return sr.build_anchored_queries(topic, synonyms=synonyms, facets=facets, llm_queries=queries,
                                     max_queries=ss.MAX_QUERIES)


def broaden_queries(concepts: List[str], used: List[str], *, anchor: str = "", synonyms: Sequence[str] = (),
                    facets: Sequence[str] = ()) -> List[str]:
    """Wider queries for Leo's second try; they keep the anchor or a synonym (FB-97)."""
    eff_anchor = sr.clean_term(anchor) or (sr.clean_term(concepts[0]) if concepts else "")
    return sr.build_broadened_queries(eff_anchor, synonyms=synonyms, facets=facets, used=used,
                                      max_queries=ss.MAX_QUERIES)


_CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")


def idea_words(idea: str) -> int:
    """Words of an idea: space-separated words; Chinese / Japanese text counts 2 characters as one word."""
    text = idea or ""
    cjk = len(_CJK.findall(text))
    rest = _CJK.sub(" ", text)
    return len(rest.split()) + (cjk + 1) // 2


def idea_chars(idea: str) -> int:
    """Character count of an idea (UX-3: 0 / 2000 limit)."""
    return len(idea or "")


def idea_ok(idea: str) -> bool:
    return idea_words(idea) >= IDEA_MIN_WORDS and idea_chars((idea or "").strip()) <= IDEA_MAX_CHARS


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
            out[it.id] = {"motivation": _short(it.motivation)}
    return out


# ------------------------------------------------------------------ state
class ScoutState(TypedDict, total=False):
    run_id: str
    mode: str
    field_criteria: Dict
    retry_queries: List[str]
    field_topics: List[str]
    field_topics_by_field: Dict[str, List[str]]
    field_estimated: bool
    idea: str
    topic: str                   # Alvin's short title (the run's name in lists, PRISMA, exports)
    phenomenon: str
    anchor: str                  # FB-97: the student's subject; every query holds it or a synonym
    synonyms: List[str]
    facets: List[str]
    concepts: List[str]
    year_from: Optional[int]
    year_to: Optional[int]
    min_tier: int
    queries: List[str]
    keyword_options: List[str]   # HITL #1: the five English keywords offered
    queries_given: bool          # the user's own queries came back for editing: tick them all
    keywords: List[str]          # HITL #1: the 1-2 keywords the student picked
    acronym_interpretations: Dict[str, str]
    needs_user_query_review: bool
    exact_queries: bool
    keywords_done: bool
    trend: Dict
    trend_done: bool
    fast_discovery: bool
    search_first: bool
    searches: int
    broaden: bool
    round: int
    ranked_round: int
    reviewed_round: int
    next: str
    shown: List[Dict]            # rows of the current review round
    counts: Dict
    decisions: Dict[str, Dict]   # item_id -> {curiosity, why_keep}
    discarded_ids: List[str]     # UX-3: papers discarded during review (persisted on Save)
    kept_rows: List[Dict]
    want_snowball: bool
    log: Annotated[List[Dict], operator.add]


def _ev(node: str, code: str, **params) -> Dict:
    return {"node": node, "code": code, "params": params}


def _slim(r: Dict) -> Dict:
    keep = ("openalex_id", "doi", "title", "authors", "first_author", "year", "journal", "volume", "issue", "pages",
            "cited_by_count", "work_type", "abstract", "abstract_source", "oa_pdf_url", "oa_url", "tier_tier",
            "tier_badge", "tier_signals", "badges", "score", "relevance", "cite_velocity", "recency", "origin",
            "radar_metric", "radar_topics", "matched_field", "publication_date", "sjr", "topics", "concepts",
            "s2_tldr", "abstract_excerpt", "cited_by_picks", "cites_picks", "linked_seeds", "motivation", "rq", "topic_match", "matched_terms", "on_topic")
    out = {k: r.get(k) for k in keep if k in r}
    out["q_est"] = (r.get("source") or {}).get("q_est")
    return out


def _anchor(state: ScoutState) -> str:
    """The run's anchor (older runs: concepts[0], else the title)."""
    if state.get("search_first") and state.get("anchor") == "":
        return ""
    return state.get("anchor") or (state.get("concepts") or [state.get("topic") or ""])[0]


def apply_keywords(state: ScoutState, picked: Sequence[str]) -> Dict:
    """HITL #1: the anchor, synonyms, facets, concepts and queries of a run after the student picked 1 or 2
    keywords. One keyword = the anchor; two = the pair anchor "k1 + k2" (every query holds both)."""
    old_anchor = _anchor(state)
    syns, facets = list(state.get("synonyms") or []), list(state.get("facets") or [])
    picked = list(picked)[:MAX_KEYWORDS]
    low = lambda x: sr.clean_term(x).lower()  # noqa: E731
    if len(picked) == 2:
        anchor = sr.pair_anchor(picked[0], picked[1])
        synonyms = []
        facets = sr.dedupe_terms(facets, exclude=picked, limit=3)
    else:
        anchor = picked[0]
        if low(anchor) == low(old_anchor):
            synonyms, facets = sr.dedupe_terms(syns, exclude=[anchor], limit=4), sr.dedupe_terms(facets, exclude=[anchor], limit=3)
        elif any(low(anchor) == low(x) for x in syns):
            synonyms = sr.dedupe_terms([old_anchor, *syns], exclude=[anchor], limit=4)
            facets = sr.dedupe_terms(facets, exclude=[anchor, *synonyms], limit=3)
        else:    # a context word: the old subject stays as a facet so it still counts in the topic match
            synonyms = []
            facets = sr.dedupe_terms([old_anchor, *facets], exclude=[anchor], limit=3)
    queries = clean_queries(anchor, state.get("queries") or [], synonyms=synonyms, facets=facets)
    concepts = sr.dedupe_terms([*picked, *(state.get("concepts") or [])], limit=4)
    return {"anchor": anchor, "synonyms": synonyms, "facets": facets, "concepts": concepts or [anchor],
            "queries": queries, "keywords": picked, "keywords_done": True}


def route(state: ScoutState) -> str:
    """The coordinator's rule: which node works next (pure function of the state)."""
    if not state.get("searches") and state.get("search_first"):
        return "search_openalex"
    if not state.get("trend_done"):
        return "trend_finder"
    if not state.get("searches"):
        return "search_openalex"
    rnd = state.get("round") or 1
    if (not state.get("exact_queries") and rnd == 1 and state.get("searches") == 1 and not state.get("ranked_round")
            and (state.get("counts") or {}).get("after_tier", 0) < MIN_FOUND
            and broaden_queries(state.get("concepts") or [], state.get("queries") or [], anchor=_anchor(state),
                                synonyms=state.get("synonyms") or [], facets=state.get("facets") or [])):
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
                news_fetch: Optional[Fetch] = None, web_fetch: Optional[Fetch] = None,
                ask_fast: Optional[Ask] = None, confirm_keywords: bool = True,
                speed_models=None, on_stage_change=None, tavily_key="", draft_language="English"):
    """The compiled agent graph. `ask` = LLM call (None = no LLM); `client` = OpenAlex client (tests pass a fake).
    news_fetch(term) / web_fetch(term): optional trend sources (None = skipped; the page passes
    scout_trends.news_trend and, with a Tavily key, a web_facts partial).
    HITL #1 is required before any search. The confirm_keywords argument is retained for callers."""

    from langgraph.graph import END, START, StateGraph
    from langgraph.types import interrupt

    def _client() -> oa.Client:
        if client is not None:
            return client
        if speed_models is not None:
            return oa.Client(api_key, timeout=8, attempts=2, allow_keyless=True)
        return oa.Client(api_key, allow_keyless=True)

    def intake(state: ScoutState):
        idea = (state.get("idea") or state.get("topic") or "").strip()
        if state.get("mode") == "field_radar":
            given = state.get("field_criteria")
            criteria = radar.Criteria.model_validate(given) if given is not None else radar.parse_criteria(
                idea, radar.field_options(jt.radar_catalog()))
            if given is None and speed_models is not None:
                prompt = ("Parse this request for academic journal papers into scan criteria. Write field names "
                          "in academic English. Only set keywords if the request specifies a narrower subject. "
                          "Modes are newest_top, most_cited, rising. Tier 0 means all tiers.\n" + idea)
                criteria, _ = speed.call_with_speed_guard(
                    **speed_models(prompt, radar.Criteria), fallback_fn=lambda: criteria,
                    tier_timeout_sec=20, backup_timeout_sec=15, on_stage_change=on_stage_change,
                    reset_if_all_cooling=False)
            return {"idea": idea, "field_criteria": criteria.model_dump(),
                    "log": [_ev("intake", "sc_field_planned")]}
        logs = [_ev("intake", "sc_idea_received", words=idea_words(idea))]
        fb = fallback_title(idea)
        anchor, synonyms, facets = fb, [], []
        title, phenomenon, concepts, queries = fb, "", [], []
        fast_discovery = False
        interpretations = {word: "" for word in speed.search_acronyms(idea)}
        seeds = speed.build_seed_queries_from_input(idea)
        if "OIA" in interpretations and "Office of International Affairs" in seeds:
            interpretations["OIA"] = "Office of International Affairs"
        ready = speed_models is not None and speed.is_ready_search_query(idea)
        retry_queries = list(state.get("queries") or [])
        queries_given, plan = bool(retry_queries), None
        if retry_queries or ready:
            concepts = [fb]
            queries = retry_queries or [idea]
            if ready and not state.get("queries"):
                anchor = "" if re.search(r"\b(?:AND|OR)\b", idea) else sr.clean_term(idea)
                concepts = [anchor] if anchor else []
            logs.append(_ev("intake", "sc_query_ready" if ready else "sc_queries_user", n=len(queries)))
        elif speed_models is not None or ask is not None:
            try:
                if speed_models is not None:
                    result, meta = speed.call_with_speed_guard(
                        **speed_models(intake_prompt(idea), IdeaPlan),
                        fallback_fn=lambda: seeds,
                        tier_timeout_sec=20, backup_timeout_sec=15,
                        on_stage_change=on_stage_change, reset_if_all_cooling=False,
                    )
                    fast_discovery = meta["tier"] == "dynamic_fallback"
                    if fast_discovery:
                        concepts = list(result)
                        queries = list(result)
                        anchor = concepts[0] if concepts else fb
                        logs.append(_ev("intake", "sc_dynamic_concepts", concepts=" · ".join(concepts[:6]),
                                        n=len(queries), papers=0))
                    else:
                        plan = result
                else:
                    plan = ask(intake_prompt(idea), IdeaPlan)
                if plan is not None:
                    interpretations.update(plan.acronym_interpretations)
                    norm = sr.normalize_plan(plan.anchor, plan.synonyms, plan.facets, plan.concepts, plan.title, fb)
                    anchor, synonyms, facets = str(norm["anchor"]), list(norm["synonyms"]), list(norm["facets"])
                    concepts, title = list(norm["concepts"]), str(norm["title"])
                    phenomenon = " ".join((plan.phenomenon or "").split())[:300]
                    queries = clean_queries(anchor, plan.queries, synonyms=synonyms, facets=facets)
                    logs.append(_ev("intake", "sc_intake_done", title=title, anchor=anchor, concepts="; ".join(concepts),
                                    n_concepts=len(concepts), n_queries=len(queries)))
                    store.update_run(state["run_id"], llm_used="yes")
            except Exception as e:  # noqa: BLE001 - any LLM problem: work on the raw idea
                logs.append(_ev("intake", "sc_intake_fallback", err=str(e)[:120],
                                llm_code=llm_errors.classify_error(e)))
        else:
            logs.append(_ev("intake", "sc_intake_fallback", err=""))
        queries = speed.sanitize_search_queries(queries) or speed.sanitize_search_queries(seeds)
        if plan is None and not queries_given and len(queries) < 2 and not speed.is_ready_search_query(idea):
            queries = speed.sanitize_search_queries([*queries, *speed.sentence_queries(idea)])[:ss.MAX_QUERIES]
        options = queries
        store.update_run(state["run_id"], topic=title, queries=queries, anchor=anchor)
        logs.append(_ev("intake", "sc_keywords_ask", n=len(options), options=" · ".join(options)))
        return {"idea": idea, "topic": title, "anchor": anchor, "synonyms": synonyms, "facets": facets,
                "phenomenon": phenomenon, "concepts": concepts or [anchor], "queries": queries,
                "fast_discovery": fast_discovery, "search_first": ready or fast_discovery,
                "keyword_options": options, "acronym_interpretations": interpretations,
                "retry_queries": [query for query in retry_queries if query not in options],
                "queries_given": queries_given,
                "needs_user_query_review": fast_discovery or (speed_models is None and ask is None) or bool(interpretations) or len(queries) < 2,
                "log": logs}

    def keywords_node(state: ScoutState):
        if state.get("mode") == "field_radar":
            answer = interrupt({"kind": "keywords", "field_criteria": state["field_criteria"]})
            criteria = radar.Criteria.model_validate(answer["criteria"])
            y0, y1 = radar.year_range(criteria, date.today().year)
            title = criteria.journal or ", ".join(criteria.fields) or state["idea"]
            store.update_run(state["run_id"], topic=title, year_from=y0, year_to=y1, min_tier=criteria.min_tier,
                             queries=[criteria.keywords] if criteria.keywords else [])
            return {"field_criteria": criteria.model_dump(), "topic": title, "year_from": y0, "year_to": y1,
                    "min_tier": criteria.min_tier, "keywords_done": True, "exact_queries": True, "search_first": True,
                    "trend_done": True, "log": [_ev("confirm_keywords", "sc_field_confirmed")]}
        options = list(state.get("keyword_options") or [])
        interpretations = state.get("acronym_interpretations") or {}
        answer = interrupt({"kind": "keywords", "options": options, "min": 1, "anchor": state.get("anchor"),
                            "acronym_interpretations": interpretations,
                            "given": bool(state.get("queries_given")),
                            "custom_queries": state.get("retry_queries") or []})
        confirmed = dict(interpretations, **(answer.get("interpretations") or {}))
        picked = list(answer.get("keywords") or [])
        for acronym, meaning in confirmed.items():
            if meaning.strip():
                picked = [re.sub(r"\b" + re.escape(acronym) + r"\b", lambda _: meaning.strip(), q)
                          for q in picked]
        queries = list(dict.fromkeys(q.strip() for q in picked if q.strip()))
        if not 1 <= len(queries) <= ss.MAX_QUERIES:
            raise ValueError("Invalid number of confirmed search queries")
        anchor = sr.clean_term(queries[0])
        store.update_run(state["run_id"], queries=queries, anchor=anchor)
        return {"queries": queries, "keywords": queries, "anchor": anchor, "synonyms": [], "facets": [],
                "concepts": [anchor], "keywords_done": True, "exact_queries": True, "search_first": True,
                "log": [_ev("confirm_keywords", "sc_keywords_chosen", keywords=" · ".join(queries),
                            n=len(queries), n_queries=len(queries))]}

    def coordinator(state: ScoutState):
        nxt = route(state)
        rnd = state.get("round") or 1
        if nxt == "trend_finder":
            ev = _ev("coordinator", "sc_hand_off", to="mimi", term=_anchor(state))
        elif nxt == "search_openalex" and state.get("searches"):
            ev = _ev("coordinator", "sc_hand_off_broaden", to="leo", n=(state.get("counts") or {}).get("after_tier", 0),
                     min_found=MIN_FOUND)
        elif nxt == "search_openalex" and state.get("mode") == "field_radar":
            criteria = radar.Criteria.model_validate(state["field_criteria"])
            journals = radar.matching_journals(criteria, jt.radar_catalog()) if (criteria.fields or criteria.journal) else []
            ev = _ev("coordinator", "sc_field_start", journals=len(journals),
                     fields=" · ".join(criteria.fields) or criteria.journal, mode=criteria.scan_mode)
        elif nxt == "search_openalex":
            ev = _ev("coordinator", "sc_hand_off", to="mimi" if state.get("search_first") else "leo",
                     term=_anchor(state), search=bool(state.get("search_first")),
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
        eligible = speed.sanitize_search_queries(state.get("queries") or [], min_words=3, expanded=True)
        if not eligible or not (state.get("counts") or {}).get("returned"):
            return {"trend": {}, "trend_done": True, "log": []}
        term = eligible[0].replace('"', "")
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
        if news_fetch is not None:    # FB-104 (05/12): GDELT is no longer passed by the page (often no answer)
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
                # FB-105: the sources travel with the event so the chat can show them as links
                logs.append(_ev("trend_finder", "sc_trend_web", n=len(facts),
                                titles=" · ".join(f["title"][:60] for f in facts),
                                links=[{"title": f["title"][:90] + ("…" if len(f["title"]) > 90 else ""),
                                       "url": f["url"]} for f in facts]))
            except Exception as e:  # noqa: BLE001
                logs.append(_ev("trend_finder", "sc_trend_web_skip", err=str(e)[:120]))
        return {"trend": trend, "trend_done": True, "log": logs}

    def search_openalex(state: ScoutState):
        if not state.get("keywords_done"):
            raise ValueError("Search queries must be confirmed before calling OpenAlex")
        c = _client()
        logs = []
        queries = list(state.get("queries") or [])
        if state.get("broaden"):
            queries = broaden_queries(state.get("concepts") or [], queries, anchor=_anchor(state),
                                      synonyms=state.get("synonyms") or [], facets=state.get("facets") or [])
            logs.append(_ev("search_openalex", "sc_search_broaden", n=len(queries)))
            store.update_run(state["run_id"], queries=list(state.get("queries") or []) + queries)
        if state.get("mode") == "field_radar":
            out = radar.scan(c, radar.Criteria.model_validate(state["field_criteria"]))
        else:
            out = ss.search(api_key, queries, state.get("year_from"), state.get("year_to"), client=c, abstracts=False,
                            anchor=_anchor(state), synonyms=state.get("synonyms") or [], facets=state.get("facets") or [],
                            semantic_scholar=bool(api_key) and speed_models is not None and client is None)
        rows = out["rows"]
        kept = ss.filter_tier(rows, int(state.get("min_tier") or 0))
        on_topic = sum(1 for r in kept if r.get("on_topic", True))
        field_scan = state.get("mode") == "field_radar"
        shown = [_slim(dict(r, origin="search")) for r in (kept if field_scan else kept[:SHOW_N])]
        counts = dict(out["counts"], after_tier=len(kept), on_topic=on_topic, shown=len(shown), calls=out.get("calls", 0),
                      cost_usd=out.get("cost_usd", 0.0), seconds=out.get("seconds"), from_cache=out.get("from_cache"))
        store.update_run(state["run_id"], n_returned=counts["returned"], n_unique=counts["unique"],
                         n_after_tier=counts["after_tier"], n_shown=counts["shown"], calls=counts["calls"],
                         cost_usd=counts["cost_usd"])
        enough = counts["after_tier"] >= MIN_FOUND
        again = (not enough and not state.get("exact_queries") and not state.get("broaden")
                 and bool(broaden_queries(state.get("concepts") or [], queries, anchor=_anchor(state),
                                          synonyms=state.get("synonyms") or [], facets=state.get("facets") or [])))
        logs.append(_ev("search_openalex", "sc_search_done", returned=counts["returned"], unique=counts["unique"],
                        after_tier=counts["after_tier"], on_topic=on_topic, shown=counts["shown"],
                        seconds=counts["seconds"],
                        cost=counts["cost_usd"], cache=bool(counts["from_cache"]),
                        min_found=MIN_FOUND, enough=enough, again=again, broad=bool(state.get("broaden")),
                        search_agent="mimi" if state.get("search_first") else "leo"))
        on_shown = sum(1 for r in shown if r.get("on_topic", True))
        if shown and on_shown < len(shown):      # FB-97: say it when fewer papers match the subject than are shown
            logs.append(_ev("search_openalex", "sc_topic_low", on_topic=on_shown, shown=len(shown),
                            anchor=_anchor(state)))
        upd = {"shown": shown, "counts": counts, "round": 1, "searches": (state.get("searches") or 0) + 1,
               "broaden": False, "log": logs}
        if state.get("mode") == "field_radar":
            upd.update(field_topics=out["topics"], field_topics_by_field=out["topics_by_field"],
                       field_estimated=out["estimated"])
        if state.get("broaden"):
            upd["queries"] = list(state.get("queries") or []) + queries
        return upd

    def score_and_draft(state: ScoutState):
        shown = [dict(r) for r in state.get("shown") or []]
        field_scan = state.get("mode") == "field_radar"
        if field_scan:
            from concurrent.futures import wait
            from core import abstract_enricher

            pending = {future: row for row in shown[:3]
                       if (future := abstract_enricher.submit(row, tavily_key, abstract_fetch))}
            completed, _ = wait(pending, timeout=4)
            for future in completed:
                if not future.exception():
                    pending[future].update(future.result())
            found = sum(bool(pending[future].get("abstract")) for future in completed)
        else:
            found = ss.fill_abstracts(shown, limit=SHOW_N, fetch=abstract_fetch)
        for r in shown:
            if not r.get("abstract") and "no_abstract" not in (r.get("badges") or []):
                r["badges"] = list(r.get("badges") or []) + ["no_abstract"]
            elif r.get("abstract") and "no_abstract" in (r.get("badges") or []):
                r["badges"] = [b for b in r["badges"] if b != "no_abstract"]
        logs = [_ev("score_and_draft", "sc_abstracts_filled", found=found)]
        updates = {}
        if field_scan:
            per_field = dict(state.get("field_topics_by_field") or {})
            ai = ask_fast or ask
            if ai is not None and any(per_field.values()):
                try:
                    result = ai("Summarize up to three themes per field using only these OpenAlex topics. "
                                "Keep each field key exactly. Write themes in " + draft_language + ".\n"
                                + json.dumps(per_field, ensure_ascii=False), radar.TopicSummary)
                    per_field = {field: [topic for topic in result.topics.get(field, []) if topic.strip()][:3] or topics
                                 if topics else [] for field, topics in per_field.items()}
                except Exception:
                    pass
            updates["field_topics_by_field"] = per_field
            logs.append(_ev("score_and_draft", "sc_field_topics", topics=" · ".join(
                f"{field}: {', '.join(topics)}" if field else ", ".join(topics)
                for field, topics in per_field.items() if topics) or "—"))
        todo = [r for r in shown if r.get("abstract") and not r.get("motivation")][:DRAFT_FIRST]
        draft_ask = None if state.get("fast_discovery") and not field_scan else ask_fast or ask
        if todo and draft_ask is not None:
            try:
                drafts = check_drafts(draft_ask(draft_prompt(todo, draft_language if field_scan else "English"), Drafts), {r["openalex_id"] for r in todo})
                for r in shown:
                    r.update(drafts.get(r["openalex_id"], {}))
                logs.append(_ev("score_and_draft", "sc_drafts_done", n=len(drafts), of=len(todo)))
                store.update_run(state["run_id"], llm_used="yes")
            except Exception as e:  # noqa: BLE001 - drafts are optional: the review still works
                logs.append(_ev("score_and_draft", "sc_drafts_failed", err=str(e)[:120],
                                llm_code=llm_errors.classify_error(e)))
        elif todo:
            logs.append(_ev("score_and_draft", "sc_drafts_skipped", n=len(todo)))
        tiers = [r.get("tier_tier") or 0 for r in shown]
        logs.append(_ev("score_and_draft", "sc_rank_done", n=len(shown), t1=tiers.count(1), t2=tiers.count(2),
                        t3=tiers.count(3), top=(shown[0].get("title") or "")[:90] if shown else ""))
        return dict(updates, shown=shown, ranked_round=state.get("round") or 1, log=logs)

    def human_review(state: ScoutState):
        # pure node: everything above this line runs again on resume, so nothing else is done here
        rnd = state.get("round", 1) or 1
        answer = interrupt({"kind": "review", "round": rnd, "ids": [r["openalex_id"] for r in state.get("shown") or []]})
        keep = {k: (v or {}) for k, v in ((answer or {}).get("keep") or {}).items()}
        shown_ids = {r["openalex_id"] for r in state.get("shown") or []}
        keep = {k: v for k, v in keep.items() if k in shown_ids}
        disc_in = [iid for iid in ((answer or {}).get("discard") or []) if iid in shown_ids and iid not in keep]
        discarded_ids = sorted(set(state.get("discarded_ids") or []) | set(disc_in))
        decisions = dict(state.get("decisions") or {})
        decisions.update(keep)
        kept_rows = list(state.get("kept_rows") or []) + [r for r in state.get("shown") or [] if r["openalex_id"] in keep]
        want = bool((answer or {}).get("snowball")) and rnd == 1 and bool(kept_rows)
        # every earlier stage counts as done (also for a review left pending by the older graph)
        return {"decisions": decisions, "discarded_ids": discarded_ids, "kept_rows": kept_rows, "want_snowball": want,
                "round": rnd, "reviewed_round": rnd, "ranked_round": max(rnd, state.get("ranked_round") or 0),
                "trend_done": True, "searches": max(1, state.get("searches") or 0),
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
        linked = ss.filter_tier(linked, int(state.get("min_tier") or 0))
        linked.sort(key=lambda r: (-(max(r.get("cited_by_picks") or 0, r.get("cites_picks") or 0)), -r["score"]))
        shown = [_slim(r) for r in linked[:SNOW_SHOW_N]]
        store.update_run(state["run_id"], n_snow_found=len(rows), n_snow_shown=len(shown))
        return {"shown": shown, "round": 2,
                "log": [_ev("snowball", "sc_snowball_done", seeds=len(seeds), found=len(rows), linked=len(linked),
                            shown=len(shown))]}

    def persist_library(state: ScoutState):
        decisions = state.get("decisions") or {}
        rows = state.get("kept_rows") or []
        rows = store.with_drafts(state["run_id"], rows)   # drafts made after opening the review
        n = store.save_kept(state["run_id"], rows, decisions)
        disc = [iid for iid in (state.get("discarded_ids") or []) if iid not in decisions]
        if disc:
            store.save_discarded(state["run_id"], disc)
        n_search = sum(1 for r in rows if r.get("origin") != "snowball")
        store.update_run(state["run_id"], n_kept=n_search, n_snow_kept=len(rows) - n_search, status="done",
                         finished_at=store._now())
        return {"log": [_ev("persist_library", "sc_saved", n=n)]}

    g = StateGraph(ScoutState)
    for name, fn in (("intake", intake), ("confirm_keywords", keywords_node), ("coordinator", coordinator), ("trend_finder", trend_finder),
                     ("search_openalex", search_openalex), ("score_and_draft", score_and_draft),
                     ("human_review", human_review), ("snowball", snowball), ("persist_library", persist_library)):
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_edge("intake", "confirm_keywords")
    g.add_edge("confirm_keywords", "coordinator")
    workers = ["trend_finder", "search_openalex", "score_and_draft", "human_review", "snowball", "persist_library"]
    g.add_conditional_edges("coordinator", lambda s: s.get("next") or route(s), workers)
    for w in workers[:-1]:
        g.add_edge(w, "coordinator")
    g.add_edge("persist_library", END)
    return g.compile(checkpointer=checkpointer)


def draft_more(rows: List[Dict], ask: Ask, limit: int = SHOW_N, language: str = "English") -> Dict[str, Dict]:
    """{item_id: {motivation}} for rows with an abstract and no draft yet (one LLM call)."""
    todo = [r for r in rows if r.get("abstract") and not r.get("motivation")][:limit]
    if not todo:
        return {}
    return check_drafts(ask(draft_prompt(todo, language), Drafts), {r["openalex_id"] for r in todo})


# ------------------------------------------------------------------ running it
def open_checkpointer(path: Optional[str] = None) -> SqliteSaver:
    path = path or str(Path(db.DB_PATH).with_name(CHECKPOINT_NAME))
    from langgraph.checkpoint.sqlite import SqliteSaver

    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def config(thread_id: str) -> Dict:
    return {"configurable": {"thread_id": thread_id}}


def new_run(idea: str, year_from: Optional[int], year_to: Optional[int], min_tier: int,
            *, mode: str = "idea", field_criteria=None) -> Dict:
    """A new run for an idea (plain words) or a short topic. The run's title starts as the idea's first words;
    Alvin replaces it with his short English title in the intake node."""
    idea = (idea or "").strip()
    run_id = "R" + uuid.uuid4().hex[:10]
    thread_id = "scout-" + run_id
    store.start_run(run_id, thread_id, fallback_title(idea, 12) or idea, year_from, year_to, min_tier, idea=idea)
    if mode == "field_radar":
        store.update_run(run_id, mode=mode)
    return {"run_id": run_id, "thread_id": thread_id,
            "input": {"run_id": run_id, "mode": mode, "field_criteria": field_criteria, "idea": idea, "topic": idea, "year_from": year_from, "year_to": year_to,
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


def resume(graph, thread_id: str, keep: Dict[str, Dict], snowball: bool = False, on_node=None,
           discard: Optional[Sequence[str]] = None) -> Dict:
    from langgraph.types import Command

    return stream(graph, Command(resume={"keep": keep, "snowball": bool(snowball),
                                         "discard": list(discard or [])}), thread_id, on_node)


def resume_keywords(graph, thread_id: str, keywords: Sequence[str], on_node=None, interpretations=None) -> Dict:
    """HITL #1: the student's 1-2 keywords; the run goes on with MiMi, Leo, Bella up to the review."""
    from langgraph.types import Command

    return stream(graph, Command(resume={"keywords": list(keywords or []), "interpretations": interpretations or {}}), thread_id, on_node)


def resume_field(graph, thread_id: str, criteria: Dict, on_node=None) -> Dict:
    from langgraph.types import Command

    return stream(graph, Command(resume={"criteria": criteria}), thread_id, on_node)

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
