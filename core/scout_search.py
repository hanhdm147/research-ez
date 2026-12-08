"""Research EZ Scout: broad OpenAlex search, journal tiers, ranking, badges, cache. No AI, no UI text.

API facts (checked 2026-12-04, help.openalex.org pricing / authentication pages and a live call):
  - free key: $1 per day; search $1 per 1,000 calls ($0.001 each, meta.cost_usd says so);
    list + filter $0.10 per 1,000; one work by id / DOI free; 30 requests per second with a free key
  - per_page max 100; OR filter up to 100 values; ?search= looks in title, abstract and full text
  - a work's primary_location.source carries listed_in (ft50, utd24, abdc-*, norway-*, cwts-core),
    is_core, is_in_doaj and issn; /sources adds summary_stats.2yr_mean_citedness

Per topic: one search call per query (at most 5) over all journals + one call restricted to the
Tier-1 basket (data/journal_ranks.json), run in parallel; then at most 2 /sources list calls for the
citedness of the journals. About $0.004-0.007 per topic.

Score (0-100), shown with its parts so it can be explained (FB-97, 2026-12-05):
    0.60 * relevance + 0.22 * tier weight + 0.18 * (0.5 * cite velocity + 0.5 * recency)
relevance = 0.80 * topic match (core/scout_relevance.py: anchor / synonyms / facets in title and abstract)
+ 0.20 * OpenAlex relevance_score, log-normalised over the whole result (not per query: the best hit of an
off-topic query must not count as 1.0). A row with no anchor / synonym hit is off-topic: relevance
0.15 * topic match + 0.05 * OpenAlex relevance, badge "off_topic", ranked after every on-topic row.
cite velocity = log(1 + cites / years since publication), min-max over the result; recency = linear in the
year range. Without an anchor (snowball, new-since) relevance = the OpenAlex part only.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import requests

from core import journal_tiers as jt
from core import openalex as oa
from core import scout_relevance as sr

StatusFn = Optional[Callable[[str, dict], None]]
SELECT = ("id,doi,title,display_name,publication_year,cited_by_count,type,primary_location,best_oa_location,"
          "open_access,abstract_inverted_index,authorships,biblio,relevance_score,topics")
WEIGHTS = (0.60, 0.22, 0.18)    # FB-97: topic first
MAX_QUERIES = 5
PER_QUERY = 100
SEMINAL_CITES = 300
RECENT_YEARS = 2            # "Recent" = published in the last 2 calendar years (2025+ in 2026)
REVIEW_RE = re.compile(r"\b(review|meta-analy|synthesis|research agenda)", re.I)
CACHE_DIR = Path("data/scout_cache")
SEMANTIC_SCHOLAR = "https://api.semanticscholar.org/graph/v1/paper/search"
CROSSREF = "https://api.crossref.org/works/"
CROSSREF_MAX = 25           # at most this many abstract look-ups per search (free API, polite)
USER_AGENT = "ResearchEZScout/1.0 (local literature review tool)"


def emit(on_status: StatusFn, code: str, **params) -> None:
    if on_status:
        on_status(code, params)


# ------------------------------------------------------------------ rows
def _authors(work: Dict) -> Tuple[str, str]:
    names = [((a.get("author") or {}).get("display_name") or "").strip() for a in work.get("authorships") or []]
    names = [n for n in names if n]
    first = names[0].split()[-1] if names else ""
    return first, "; ".join(names[:12]) + (" et al." if len(names) > 12 else "")


def to_row(work: Dict, query_index: Optional[int] = None) -> Dict:
    row = oa.to_candidate(work, "search")
    row.pop("rank", None)
    first, authors = _authors(work)
    biblio = work.get("biblio") or {}
    row.update(first_author=first, authors=authors, source=jt.source_of(work),
               relevance_raw=work.get("relevance_score"), queries=[] if query_index is None else [query_index],
               volume=biblio.get("volume") or "", issue=biblio.get("issue") or "",
               pages="-".join(p for p in (biblio.get("first_page"), biblio.get("last_page")) if p),
               abstract_source="openalex" if row.get("abstract") else "")
    return row


def merge(groups: Iterable[List[Dict]]) -> List[Dict]:
    """Dedupe by DOI, else by OpenAlex id; keep the best normalised relevance and every query hit."""
    out: Dict[str, Dict] = {}
    for group in groups:
        for r in group:
            key = r.get("doi") or r.get("openalex_id")
            if not key:
                continue
            if key not in out:
                out[key] = r
                continue
            m = out[key]
            m["relevance"] = max(m.get("relevance") or 0, r.get("relevance") or 0)
            m["queries"] = sorted(set(m.get("queries") or []) | set(r.get("queries") or []))
            for f in ("abstract", "oa_pdf_url", "oa_url"):
                if not m.get(f) and r.get(f):
                    m[f] = r[f]
    return dedupe_titles(list(out.values()))


TITLE_SAME = 95   # rapidfuzz token_sort_ratio: the same paper under two records (preprint + journal, typo)


def dedupe_titles(rows: List[Dict]) -> List[Dict]:
    """Drop near-duplicate titles (same or adjacent year): the record with a DOI and more citations stays."""
    from rapidfuzz import fuzz, utils
    keep: List[Dict] = []
    for r in sorted(rows, key=lambda r: (not r.get("doi"), -(r.get("cited_by_count") or 0))):
        title = utils.default_process(r.get("title") or "")
        twin = None
        if len(title) >= 20:
            for k in keep:
                if abs((k.get("year") or 0) - (r.get("year") or 0)) <= 1 and                         fuzz.token_sort_ratio(title, utils.default_process(k.get("title") or "")) >= TITLE_SAME:
                    twin = k
                    break
        if twin is None:
            keep.append(r)
        else:
            twin["relevance"] = max(twin.get("relevance") or 0, r.get("relevance") or 0)
            twin["queries"] = sorted(set(twin.get("queries") or []) | set(r.get("queries") or []))
    order = {id(r): i for i, r in enumerate(rows)}
    return sorted(keep, key=lambda r: order[id(r)])


# ------------------------------------------------------------------ calls
def build_filter(year_from: Optional[int], year_to: Optional[int], source_ids: Sequence[str] = (),
                 since: Optional[date] = None) -> str:
    """OpenAlex filter string. since: `from_publication_date` (works published on or after that day,
    docs.openalex.org "Filter works"; the date is the publisher's, not when OpenAlex added the work)."""
    parts = ["type:article|review", "primary_location.source.type:journal"]
    if year_from:
        parts.append(f"publication_year:>{int(year_from) - 1}")
    if year_to:
        parts.append(f"publication_year:<{int(year_to) + 1}")
    if since:
        parts.append(f"from_publication_date:{since.isoformat()}")
    if source_ids:
        parts.append("primary_location.source.id:" + "|".join(list(source_ids)[:100]))
    return ",".join(parts)


def _search(client: oa.Client, query: str, flt: str, per_page: int, qi: int) -> List[Dict]:
    data = client.get("/works", {"search": query, "filter": flt, "per_page": per_page, "select": SELECT}) or {}
    rows = [to_row(w, qi) for w in data.get("results") or []]
    best = max([r["relevance_raw"] or 0 for r in rows] or [0])
    for r in rows:
        r["relevance"] = round((r["relevance_raw"] or 0) / best, 3) if best else 0.0
    return rows


def _semantic_dois(query: str) -> list[str]:
    """Supplement Scout results with DOI matches from Semantic Scholar."""
    query = " ".join(re.sub(r'\b(?:AND|OR)\b|["()-]', " ", query).split())
    key = os.getenv("SEMANTIC_SCHOLAR_API_KEY")
    try:
        response = requests.get(SEMANTIC_SCHOLAR, params={"query": query, "limit": 10, "fields": "externalIds"},
                                headers={"x-api-key": key} if key else {}, timeout=8)
        response.raise_for_status()
        return [doi for paper in response.json().get("data", [])
                if (doi := oa.normalize_doi((paper.get("externalIds") or {}).get("DOI")))]
    except (requests.RequestException, ValueError):
        return []


def run_queries(client: oa.Client, queries: Sequence[str], year_from: Optional[int] = None,
                year_to: Optional[int] = None, per_query: int = PER_QUERY, basket: bool = True,
                on_status: StatusFn = None, since: Optional[date] = None, *,
                semantic_scholar: bool = False) -> Tuple[List[Dict], Dict]:
    """All searches in parallel. Returns (unique rows, counts {returned, unique, calls})."""
    queries = [q.strip() for q in queries if q and q.strip()][:MAX_QUERIES]
    if not queries:
        raise oa.OpenAlexError("empty_query")
    jobs = [(q, build_filter(year_from, year_to, since=since), per_query, i) for i, q in enumerate(queries)]
    ids = list(jt.basket_ids())
    if basket and ids:
        jobs.append((queries[0], build_filter(year_from, year_to, ids, since=since), 50, 0))
    with ThreadPoolExecutor(max_workers=3) as pool:
        # Interleave both sources so the first Semantic Scholar request starts
        # alongside the first OpenAlex request.
        oa_tasks, semantic_tasks = [], []
        for i, job in enumerate(jobs):
            oa_tasks.append(pool.submit(_search, client, *job))
            if semantic_scholar and i < len(queries):
                semantic_tasks.append(pool.submit(_semantic_dois, queries[i]))
        groups = [task.result() for task in oa_tasks]
        known = {row["doi"] for group in groups for row in group if row.get("doi")}
        extra = list(dict.fromkeys(doi for task in semantic_tasks for doi in task.result() if doi not in known))
    if extra:
        filters = build_filter(year_from, year_to, since=since)
        try:
            # Resolve in one batch to retain OpenAlex identifiers and journal metadata.
            data = client.get("/works", {"filter": f'{filters},doi:{"|".join(extra)}',
                                         "per_page": len(extra), "select": SELECT}) or {}
            groups.append([to_row(work) for work in data.get("results") or []])
        except oa.OpenAlexError:
            pass
    returned = sum(len(g) for g in groups)
    rows = merge(groups)
    emit(on_status, "sc_searched", queries=len(queries), returned=returned, unique=len(rows))
    return rows, {"returned": returned, "unique": len(rows)}


# ------------------------------------------------------------------ abstracts (Crossref fallback)
def _strip_jats(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"^\s*abstract\s*", "", text, flags=re.I)
    return " ".join(text.split())


def crossref_abstract(doi: str, session: Optional[requests.Session] = None, timeout: int = 5) -> str:
    """The abstract Crossref holds for a DOI ('' when none). Free API, no key, no e-mail sent."""
    if not doi:
        return ""
    try:
        r = (session or requests).get(CROSSREF + doi, timeout=timeout, headers={"User-Agent": USER_AGENT})
        if r.status_code != 200:
            return ""
        return _strip_jats((r.json().get("message") or {}).get("abstract") or "")
    except (requests.RequestException, ValueError):
        return ""


def fill_abstracts(rows: List[Dict], limit: int = CROSSREF_MAX, fetch: Callable[[str], str] = crossref_abstract,
                   on_status: StatusFn = None) -> int:
    """Crossref for the first `limit` rows without an abstract; a row still without one keeps
    abstract_source = '' (shown as 'No abstract', never dropped). Returns the number found."""
    todo = [r for r in rows if not r.get("abstract") and r.get("doi")][:limit]
    if not todo:
        return 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        found = list(pool.map(lambda r: fetch(r["doi"]), todo))
    n = 0
    for r, text in zip(todo, found):
        if text and len(text) > 80:
            r["abstract"], r["abstract_source"] = text, "crossref"
            n += 1
    emit(on_status, "sc_abstracts", found=n, tried=len(todo))
    return n


# ------------------------------------------------------------------ tiers, score, badges
def apply_tiers(rows: List[Dict], client: Optional[oa.Client] = None, estimate_top: int = 80) -> None:
    """Tier of every row. The quartile estimate (two count calls per journal the first time, then
    cached) is only asked for journals below Tier 2 without official SJR, among the `estimate_top` most relevant rows."""
    jt.load_local_sjr()
    sources = [r.get("source") or {} for r in rows]
    issns = [i for source in sources for i in (source.get("issn") or [])]
    user = jt.user_lists_for(issns, (source.get("display_name") for source in sources))
    baskets = jt.basket_ids()

    def tiers():
        for r in rows:
            r.update({"tier_" + k: v for k, v in jt.tier_of(r.get("source") or {}, user, baskets).items()})
    tiers()
    if client is not None:
        top = sorted(rows, key=lambda r: -(r.get("relevance") or 0))[:estimate_top]
        want = {(r.get("source") or {}).get("id") for r in top if r.get("tier_tier") in (0, 3)
                and not any(b.startswith("SJR ") for b in r["tier_signals"])}
        try:
            jt.enrich_sources(client, [r["source"] for r in rows if r.get("source")], want - {None, ""})
        except oa.OpenAlexError:
            pass   # the estimate is a bonus signal: without it the other signals still work
        tiers()


def is_review(row: Dict) -> bool:
    return row.get("work_type") == "review" or bool(REVIEW_RE.search(row.get("title") or ""))


def score(rows: List[Dict], year_from: Optional[int] = None, year_to: Optional[int] = None,
          today: Optional[date] = None, *, anchor: str = "", synonyms: Sequence[str] = (),
          facets: Sequence[str] = ()) -> List[Dict]:
    """Blended topic-first score in place, best first. With an anchor (or synonyms) every row gets
    topic_match, matched_terms and on_topic; off-topic rows come after all on-topic rows (FB-97)."""
    this_year = (today or date.today()).year
    vel = {id(r): math.log1p((r.get("cited_by_count") or 0) / max(1, this_year - (r.get("year") or this_year) + 1))
           for r in rows}
    v_min, v_max = (min(vel.values()), max(vel.values())) if vel else (0, 0)
    years = [r["year"] for r in rows if isinstance(r.get("year"), int)]
    y0 = year_from or (min(years) if years else this_year)
    y1 = year_to or (max(years) if years else this_year)
    raw_rels = [math.log1p(max(0.0, float(r.get("relevance_raw") or 0.0))) for r in rows]
    max_raw = max(raw_rels) if raw_rels else 0.0
    gate = bool(sr.clean_term(anchor) or any(sr.clean_term(s) for s in synonyms or ()))
    w_rel, w_tier, w_imp = WEIGHTS
    for r, log_raw in zip(rows, raw_rels):
        v = (vel[id(r)] - v_min) / (v_max - v_min) if v_max > v_min else 0.0
        rec = 1.0 if y1 <= y0 else min(1.0, max(0.0, ((r.get("year") or y0) - y0) / (y1 - y0)))
        tw = jt.TIER_WEIGHT.get(r.get("tier_tier", 0), 0.0)
        # snowball rows have no relevance_score: keep the link-based relevance set by snowball()
        oa_rel = (log_raw / max_raw) if max_raw > 0 else float(r.get("relevance") or 0.0)
        if gate:
            tm = sr.compute_topic_match(r.get("title") or "", r.get("abstract") or "", anchor, synonyms, facets)
            on_topic, topic_match, matched = bool(tm["on_topic"]), float(tm["topic_match"]), list(tm["matched_terms"])
            rel = 0.80 * topic_match + 0.20 * oa_rel if on_topic else 0.15 * topic_match + 0.05 * oa_rel
        else:
            on_topic, topic_match, matched, rel = True, round(oa_rel, 3), [], oa_rel
        r.update(relevance=round(rel, 3), topic_match=topic_match, matched_terms=matched, on_topic=on_topic,
                 cite_velocity=round(v, 3), recency=round(rec, 3),
                 score=round(100 * (w_rel * rel + w_tier * tw + w_imp * (0.5 * v + 0.5 * rec)), 1))
        badges = [] if on_topic else ["off_topic"]
        if is_review(r):
            badges.append("review")
        if (r.get("cited_by_count") or 0) > SEMINAL_CITES:
            badges.append("seminal")
        if isinstance(r.get("year"), int) and r["year"] >= this_year - RECENT_YEARS + 1:
            badges.append("recent")
        if not r.get("abstract"):
            badges.append("no_abstract")
        r["badges"] = badges
    rows.sort(key=lambda r: (not r.get("on_topic", True), -r["score"], -(r.get("cited_by_count") or 0)))
    return rows


def filter_tier(rows: List[Dict], min_tier: Optional[int]) -> List[Dict]:
    """Cumulative tier filter: 1 -> T1, 2 -> T1+T2, 3 -> T1+T2+T3, 0 -> all (including unranked)."""
    def _row_tier(r: Dict):
        val = r.get("tier_tier")
        return val if val is not None else r.get("tier", 0)
    return [r for r in rows if jt.passes(_row_tier(r), min_tier)]


# ------------------------------------------------------------------ cache (offline demo)
def cache_key(queries: Sequence[str], year_from, year_to) -> str:
    raw = json.dumps([sorted(q.strip().lower() for q in queries), year_from, year_to])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def save_cache(key: str, payload: Dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load_cache(key: str) -> Optional[Dict]:
    try:
        return json.loads((CACHE_DIR / f"{key}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ one call for the whole search
def search(api_key: str, queries: Sequence[str], year_from: Optional[int] = None, year_to: Optional[int] = None,
           client: Optional[oa.Client] = None, abstracts: bool = True, use_cache: bool = True,
           on_status: StatusFn = None, anchor: str = "", synonyms: Sequence[str] = (),
           facets: Sequence[str] = (), *, semantic_scholar: bool = False) -> Dict:
    """{rows (all, ranked), counts, calls, cost_usd, seconds, from_cache}. Rows are not tier-filtered:
    filter_tier() is applied by the caller so the user can change the minimum tier without a new call.
    When OpenAlex cannot be reached, the last cached result of the same queries is returned (scored again for
    the current anchor). anchor / synonyms / facets: the topic match of FB-97 (see score())."""
    topic = {"anchor": anchor, "synonyms": synonyms, "facets": facets}
    t0 = time.time()
    key = cache_key(queries, year_from, year_to)
    try:
        client = client or oa.Client(api_key)
        rows, counts = run_queries(client, queries, year_from, year_to, on_status=on_status,
                                   semantic_scholar=semantic_scholar)
        apply_tiers(rows, client)
        score(rows, year_from, year_to, **topic)
        if abstracts:   # off in the Scout graph: it looks up only the rows it shows (score_and_draft)
            fill_abstracts(rows, on_status=on_status)
            score(rows, year_from, year_to, **topic)   # the no_abstract badge and the topic match change
        out = {"rows": rows, "counts": counts, "calls": client.calls, "cost_usd": round(client.cost_usd, 4),
               "seconds": round(time.time() - t0, 2), "from_cache": False}
        if use_cache:
            save_cache(key, dict(out, queries=list(queries), saved=date.today().isoformat()))
        return out
    except oa.OpenAlexError as e:
        cached = load_cache(key) if use_cache else None
        if cached is None or e.code not in ("network", "http", "budget"):
            raise
        emit(on_status, "sc_from_cache", saved=cached.get("saved", "?"))
        apply_tiers(cached["rows"])
        score(cached["rows"], year_from, year_to, **topic)
        cached.update(from_cache=True, seconds=round(time.time() - t0, 2))
        return cached


# ------------------------------------------------------------------ new papers since a saved search (FB-66)
NEW_SHOW_N = 25


def run_since(run: Dict) -> Optional[date]:
    """The day a saved run was made (the "since" of a new check)."""
    try:
        return date.fromisoformat((run.get("created_at") or "")[:10])
    except ValueError:
        return None


def new_since(client: oa.Client, run: Dict, exclude: Iterable[str] = (), since: Optional[date] = None,
              on_status: StatusFn = None) -> Dict:
    """Re-run the queries of a saved search with `from_publication_date:<day of that run>` and the same
    year range and minimum tier. Returns {rows (new, ranked, at most NEW_SHOW_N), counts, calls, cost_usd};
    papers already on the shortlist (`exclude`) are dropped."""
    since = since or run_since(run)
    queries = run.get("queries") or ([run["topic"]] if run.get("topic") else [])
    rows, counts = run_queries(client, queries, run.get("year_from"), run.get("year_to"), on_status=on_status,
                               since=since)
    skip = set(exclude)
    fresh = [r for r in rows if r.get("openalex_id") not in skip]
    apply_tiers(fresh, client)
    score(fresh, run.get("year_from"), run.get("year_to"))
    kept = filter_tier(fresh, int(run.get("min_tier") or 0))
    shown = kept[:NEW_SHOW_N]
    fill_abstracts(shown, limit=NEW_SHOW_N, on_status=on_status)
    for r in shown:
        r["origin"] = "search"
    counts = dict(counts, known=len(rows) - len(fresh), after_tier=len(kept), shown=len(shown),
                  since=since.isoformat() if since else "")
    emit(on_status, "pf_new_found", n=len(shown), since=counts["since"])
    return {"rows": shown, "counts": counts, "calls": client.calls, "cost_usd": round(client.cost_usd, 4)}


# ------------------------------------------------------------------ snowball overlap
def snowball(client: oa.Client, seed_ids: Sequence[str], exclude: Iterable[str] = (), limit: int = 200,
             on_status: StatusFn = None) -> List[Dict]:
    """Works linked to the kept seeds. backward: referenced by a seed (singleton calls, free);
    forward: citing a seed (one list call per seed, first 100). Each row gets cited_by_picks (how many
    seeds cite it) and cites_picks (how many seeds it cites); the most linked come first."""
    seed_ids = [oa.short_id(s) or s for s in seed_ids if s]
    refs: Dict[str, set] = {}      # neighbour -> seeds that cite it
    citing: Dict[str, set] = {}    # neighbour -> seeds it cites
    for sid in seed_ids:
        work = oa.get_work(client, sid) or {}
        for w in work.get("referenced_works") or []:
            k = oa.short_id(w)
            refs.setdefault(k, set()).add(sid)
        data = client.get("/works", {"filter": f"cites:{sid}", "per_page": 100, "select": "id",
                                     "sort": "cited_by_count:desc"}) or {}
        for w in data.get("results") or []:
            k = oa.short_id(w.get("id"))
            citing.setdefault(k, set()).add(sid)
    skip = set(seed_ids) | {oa.short_id(x) or x for x in exclude if x}
    ids = sorted((set(refs) | set(citing)) - skip, key=lambda k: -(len(refs.get(k, ())) + len(citing.get(k, ()))))[:limit]
    rows: List[Dict] = []
    for i in range(0, len(ids), oa.IDS_PER_CALL):
        part = ids[i:i + oa.IDS_PER_CALL]
        data = client.get("/works", {"filter": "ids.openalex:" + "|".join(part), "per_page": 100,
                                     "select": SELECT.replace(",relevance_score", "")}) or {}
        rows += [to_row(w) for w in data.get("results") or []]
    for r in rows:
        k = r.get("openalex_id")
        r["cited_by_picks"], r["cites_picks"] = len(refs.get(k, ())), len(citing.get(k, ()))
        r["linked_seeds"] = sorted(refs.get(k, set()) | citing.get(k, set()))   # for the citation map
        r["relevance"] = min(1.0, (r["cited_by_picks"] + r["cites_picks"]) / max(1, len(seed_ids)))
        r["origin"] = "snowball"
    emit(on_status, "sc_snowball", seeds=len(seed_ids), linked=len(ids), fetched=len(rows))
    return rows


def citing_papers(client: oa.Client, work_id: str, min_tier: int = 2, limit: int = 10) -> List[Dict]:
    """Papers that cite `work_id` (OpenAlex cites:, the 100 most cited), kept when their journal is at least
    `min_tier` (journal lists only: no quartile estimate calls). UX review 04/12: a gap that rests on one
    paper is weak; papers that cite it are the first place to look for a second voice. One list call."""
    sid = oa.short_id(work_id) or work_id
    data = client.get("/works", {"filter": f"cites:{sid}", "per_page": 100, "sort": "cited_by_count:desc",
                                 "select": SELECT.replace(",relevance_score", "")}) or {}
    rows = [to_row(w) for w in data.get("results") or []]
    apply_tiers(rows)
    rows = filter_tier(rows, min_tier)
    rows.sort(key=lambda r: (r.get("tier_tier") or 9, -(r.get("cited_by_count") or 0)))
    return rows[:limit]


# ------------------------------------------------------------------ citation map (KG review 04/12, option 3)
MAP_MAX_NODES = 25
MAP_MAX_SEEDS = 10
MAP_MAX_TIER = 2


def citation_map(seeds: Sequence[Dict], neighbours: Sequence[Dict], max_nodes: int = MAP_MAX_NODES,
                 max_tier: int = MAP_MAX_TIER) -> Dict:
    """Nodes and edges for the small citation map shown after a snowball round. Pure Python, no calls.

    seeds: the kept papers (round 1). neighbours: snowball rows with linked_seeds. Only neighbours in a
    Tier 1..max_tier journal are drawn, the most linked first, so that seeds + neighbours <= max_nodes.
    Edges only join a seed and a neighbour (no neighbour-to-neighbour edges: the map stays readable).
    Each node: id, title, first_author, year, tier, kind ("seed" | "neighbour"), links, index
    (the neighbour's position in `neighbours`, -1 for a seed)."""
    seed_rows = [r for r in seeds if r.get("openalex_id")][:MAP_MAX_SEEDS]
    seed_ids = {oa.short_id(r["openalex_id"]) or r["openalex_id"]: r for r in seed_rows}
    picked = []
    for i, r in enumerate(neighbours):
        tier = int(r.get("tier_tier") or 0)
        links = [s for s in (r.get("linked_seeds") or []) if s in seed_ids]
        if 1 <= tier <= max_tier and links:
            picked.append((i, r, links))
    picked.sort(key=lambda x: (-len(x[2]), x[1].get("tier_tier") or 9, -(x[1].get("cited_by_count") or 0)))
    picked = picked[:max(0, max_nodes - len(seed_ids))]

    def node(r, kind, index, links):
        return {"id": oa.short_id(r["openalex_id"]) or r["openalex_id"], "title": r.get("title") or "?",
                "first_author": r.get("first_author") or "?", "year": r.get("year") or 0,
                "tier": int(r.get("tier_tier") or 0), "kind": kind, "links": links, "index": index}
    nodes = [node(r, "seed", -1, 0) for r in seed_ids.values()]
    for i, r, links in picked:
        nodes.append(node(r, "neighbour", i, len(links)))
    edges = [{"source": s, "target": nodes[len(seed_ids) + j]["id"]}
             for j, (_i, _r, links) in enumerate(picked) for s in links]
    for n in nodes[:len(seed_ids)]:
        n["links"] = sum(1 for e in edges if e["source"] == n["id"])
    return {"nodes": nodes, "edges": edges}
