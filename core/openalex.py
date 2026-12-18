"""OpenAlex client for step 1b: find more papers from one DOI (citation snowballing).

From a seed paper (usually a review) we follow both citation directions:
  - backward : the works the seed cites      (seed.referenced_works)
  - forward  : the works that cite the seed  (filter=cites:<seed id>)
No AI is used here: only API calls, counting and a transparent score.

API facts used (OpenAlex docs, checked 17/11/2026, https://help.openalex.org):
  - API key required, sent as ?api_key=...; free key = $1 per day budget, 30 requests/s
  - singleton (one work by ID or DOI): free; list + filter call: $0.0001 per call
  - per_page max 100; OR filter ("a|b|c") up to 100 values; select = root-level fields only
  - 403 key_not_activated; 429 over budget or too fast (retry with backoff on 429/500)
  - GET /rate-limit?api_key=... shows the daily budget and what is left
  - search (checked 03/12/2026, help.openalex.org "Search works"): ?search=... looks in title,
    abstract, full text and keywords; Boolean AND / OR / NOT in upper case, "double quotes" for a
    phrase; results come sorted by relevance_score
Each response's meta.cost_usd (when present) is added up so the app can show the cost.
"""

import math
import re
import time
from datetime import date
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import requests

BASE = "https://api.openalex.org"
SELECT = ("id,doi,title,display_name,publication_year,cited_by_count,type,primary_location,"
          "best_oa_location,open_access,abstract_inverted_index,authorships")
SEED_SELECT = SELECT + ",referenced_works"
SNOWBALL_SELECT = SELECT + ",topics,keywords"
IDS_PER_CALL = 50          # OR filter allows up to 100 values; 50 keeps URLs short
PER_PAGE = 100
DEFAULT_MAX_FORWARD = 500
DEFAULT_WEIGHTS = (0.5, 0.3, 0.2)   # relevance, influence, recency
RETRY_STATUS = (429, 500, 502, 503, 504)


class OpenAlexError(Exception):
    """A problem the user should see (bad key, budget used up, DOI not found, ...).
    `code` is a short machine code that ui/classic_tools.py translates."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


# ============================================================ small helpers
def normalize_doi(text: str) -> Optional[str]:
    """'https://doi.org/10.1002/SMJ.3569 ' -> '10.1002/smj.3569'; None if it is not a DOI."""
    t = (text or "").strip()
    t = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", t, flags=re.I)
    t = re.sub(r"^doi:\s*", "", t, flags=re.I)
    t = t.strip().rstrip(".").lower()
    return t if re.match(r"^10\.\d{4,9}/\S+$", t) else None


def short_id(openalex_id: Optional[str]) -> Optional[str]:
    """'https://openalex.org/W123' -> 'W123'."""
    if not openalex_id:
        return None
    return openalex_id.rstrip("/").split("/")[-1]


def abstract_text(inverted: Optional[Dict[str, List[int]]]) -> str:
    """Rebuild the abstract from abstract_inverted_index ({word: [positions]})."""
    if not inverted:
        return ""
    slots: Dict[int, str] = {}
    for word, positions in inverted.items():
        for pos in positions or []:
            slots[pos] = word
    return " ".join(slots[i] for i in sorted(slots))


# ============================================================ HTTP client
class Client:
    """Thin wrapper: adds the key, retries 429/5xx, counts calls and cost."""

    def __init__(self, api_key: str, session: Optional[requests.Session] = None, timeout: int = 30,
                 sleep: Callable[[float], None] = time.sleep, *, attempts: int = 4, allow_keyless: bool = False):
        if not api_key and not allow_keyless:
            raise OpenAlexError("no_key")
        self.api_key = api_key
        self.session = session or requests.Session()
        self.timeout = timeout
        self.sleep = sleep
        self.attempts = attempts
        self.calls = 0
        self.cost_usd = 0.0

    def get(self, path: str, params: Optional[dict] = None) -> Optional[dict]:
        """JSON of GET BASE+path, or None for 404. Raises OpenAlexError for other problems."""
        params = dict(params or {})
        if self.api_key:
            params["api_key"] = self.api_key
        delay = 1.0
        for attempt in range(self.attempts):
            try:
                r = self.session.get(BASE + path, params=params, timeout=self.timeout)
            except requests.RequestException as e:
                if attempt == self.attempts - 1:
                    raise OpenAlexError("network", str(e)[:200])
                self.sleep(delay)
                delay *= 2
                continue
            self.calls += 1
            if r.status_code == 200:
                data = r.json()
                cost = (data.get("meta") or {}).get("cost_usd") if isinstance(data, dict) else None
                if isinstance(cost, (int, float)):
                    self.cost_usd += cost
                return data
            if r.status_code == 404:
                return None
            if r.status_code == 400 and "select" in params:
                params.pop("select")  # a field name was refused: ask again without select
                continue
            if r.status_code in (401, 403):
                raise OpenAlexError("bad_key", r.text[:200])
            if r.status_code in RETRY_STATUS and attempt + 1 < self.attempts:
                self.sleep(delay)
                delay *= 2
                continue
            if r.status_code == 429:
                raise OpenAlexError("budget", r.text[:200])
            raise OpenAlexError("http", f"{r.status_code} {r.text[:200]}")
        raise OpenAlexError("http", "too many retries")


def check_key(api_key: str, session: Optional[requests.Session] = None) -> Tuple[bool, str]:
    """(True, 'remaining $x of $y today') if the key works. Uses /rate-limit (no cost)."""
    try:
        budget = get_budget(api_key, session=session)
    except OpenAlexError as e:
        return False, e.code
    if budget is None:
        return False, "no rate-limit info"
    return True, budget_text(budget)


def get_budget(api_key: str, session: Optional[requests.Session] = None) -> Optional[dict]:
    """{'daily_budget_usd': 1.0, 'daily_remaining_usd': 0.95, ...} or None."""
    data = Client(api_key, session=session).get("/rate-limit")
    if not data:
        return None
    info = data.get("rate_limit", data)
    return info if isinstance(info, dict) else None


def budget_text(budget: dict) -> str:
    rem, total = budget.get("daily_remaining_usd"), budget.get("daily_budget_usd")
    if isinstance(rem, (int, float)) and isinstance(total, (int, float)):
        return f"${rem:.4f} / ${total:.2f}"
    return "?"


# ============================================================ fetching
def get_work(client: Client, doi_or_id: str, select: str = SEED_SELECT) -> Optional[dict]:
    """One work by DOI or OpenAlex ID (singleton: free). None if not found."""
    doi = normalize_doi(doi_or_id)
    key = f"https://doi.org/{doi}" if doi else short_id(doi_or_id.strip())
    return client.get(f"/works/{key}", {"select": select})


def fetch_by_ids(client: Client, ids: Iterable[str], select: str = SELECT) -> List[dict]:
    """Works for a list of OpenAlex IDs, IDS_PER_CALL per list call."""
    ids = [short_id(i) for i in ids if i]
    out: List[dict] = []
    for start in range(0, len(ids), IDS_PER_CALL):
        chunk = ids[start:start + IDS_PER_CALL]
        data = client.get("/works", {"filter": "openalex:" + "|".join(chunk),
                                     "per_page": PER_PAGE, "select": select}) or {}
        out.extend(data.get("results") or [])
    return out


def fetch_citing(client: Client, work_id: str, limit: int = DEFAULT_MAX_FORWARD,
                 select: str = SELECT) -> Tuple[List[dict], int]:
    """Works that cite `work_id`, most cited first, at most `limit`. Returns (works, total count)."""
    out: List[dict] = []
    total = 0
    page = 1
    while len(out) < limit:
        data = client.get("/works", {"filter": f"cites:{short_id(work_id)}", "per_page": PER_PAGE,
                                     "page": page, "sort": "cited_by_count:desc", "select": select}) or {}
        results = data.get("results") or []
        total = (data.get("meta") or {}).get("count", total) or total
        out.extend(results)
        if len(results) < PER_PAGE or page * PER_PAGE >= 10000:  # last page (basic paging stops at 10,000)
            break
        page += 1
    return out[:limit], total


def search_works(client: Client, query: str, limit: int = 10, known_dois: Iterable[str] = (),
                 select: str = SELECT) -> List[dict]:
    """Candidates for one search query (most relevant first, one list call), works whose DOI is
    already in the library left out. Used by the research-model builder for paths without papers."""
    known = {normalize_doi(d) for d in known_dois if d}
    data = client.get("/works", {"search": query, "per_page": min(max(limit, 1), PER_PAGE),
                                 "select": select}) or {}
    out = []
    for w in data.get("results") or []:
        c = to_candidate(w, "search")
        if not c["doi"] or c["doi"] not in known:
            out.append(c)
    return out[:limit]


# ============================================================ candidates and score
def to_candidate(work: dict, direction: str) -> dict:
    """Flatten one OpenAlex work into the row shown in the app."""
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    best = work.get("best_oa_location") or {}
    oa = work.get("open_access") or {}
    return {
        "openalex_id": short_id(work.get("id")),
        "doi": normalize_doi(work.get("doi") or ""),
        "title": work.get("title") or work.get("display_name") or "",
        "year": work.get("publication_year"),
        "journal": source.get("display_name") or "",
        "cited_by_count": work.get("cited_by_count") or 0,
        "work_type": work.get("type") or "",
        "abstract": abstract_text(work.get("abstract_inverted_index")),
        **{key: work[key] for key in ("concepts", "topics", "keywords") if work.get(key)},
        "oa_pdf_url": best.get("pdf_url") or "",
        "oa_url": oa.get("oa_url") or best.get("landing_page_url") or "",
        "is_oa": bool(oa.get("is_oa")),
        "direction": direction,
        "authors": ", ".join(name for authorship in work.get("authorships") or []
                             if (name := (authorship.get("author") or {}).get("display_name"))),
        "source": source,
        # FB-33: journal ranking (ABDC from OpenAlex listed_in + the curated list of core/journal_rank.py)
        "issn_l": source.get("issn_l") or "",
        "rank": _rank(source.get("display_name"), source.get("listed_in")),
    }


def _rank(journal, listed_in) -> dict:
    from core.journal_rank import rank
    return rank(journal, listed_in)


def parse_keywords(text: str) -> List[str]:
    """'algorithm aversion; human-AI collaboration' -> ['algorithm aversion', 'human-ai collaboration']."""
    return [k.strip().lower() for k in re.split(r"[,;\n]", text or "") if k.strip()]


def keyword_hits(text: str, keywords: List[str]) -> Tuple[float, List[str]]:
    """Relevance in [0, 1]: each keyword counts 1 if the phrase appears, 0.5 if all its words
    appear separately, else 0; the result is the average over the keywords."""
    t = " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()) + " "
    total, found = 0.0, []
    for kw in keywords:
        k = re.sub(r"[^a-z0-9]+", " ", kw).strip()
        if not k:
            continue
        if f" {k} " in t:
            total += 1
            found.append(kw)
        elif all(f" {w} " in t for w in k.split()):
            total += 0.5
            found.append(kw + " (~)")
    return (total / len(keywords) if keywords else 0.0), found


def score_candidates(cands: List[dict], keywords: List[str],
                     weights: Tuple[float, float, float] = DEFAULT_WEIGHTS) -> List[dict]:
    """Add relevance / influence / recency (0-1) and score (0-100) to each row, in place.
    Without keywords the relevance weight is shared by the other two parts."""
    if not cands:
        return cands
    max_cites = max(c["cited_by_count"] or 0 for c in cands)
    years = [c["year"] for c in cands if isinstance(c.get("year"), int)]
    y_min, y_max = (min(years), max(years)) if years else (None, None)
    w_rel, w_inf, w_rec = weights
    if not keywords:
        w_inf, w_rec, w_rel = w_inf / (w_inf + w_rec), w_rec / (w_inf + w_rec), 0.0
    for c in cands:
        rel, found = keyword_hits(f"{c['title']} {c['abstract']}", keywords)
        inf = math.log1p(c["cited_by_count"] or 0) / math.log1p(max_cites) if max_cites else 0.0
        if isinstance(c.get("year"), int) and y_max is not None:
            rec = 1.0 if y_max == y_min else (c["year"] - y_min) / (y_max - y_min)
        else:
            rec = 0.0
        c.update(relevance=round(rel, 3), influence=round(inf, 3), recency=round(rec, 3),
                 matched=", ".join(found), score=round(100 * (w_rel * rel + w_inf * inf + w_rec * rec), 1))
    cands.sort(key=lambda c: (-c["score"], -(c["cited_by_count"] or 0)))
    return cands


def snowball(api_key: str, doi: str, backward: bool = True, forward: bool = True,
             max_forward: int = DEFAULT_MAX_FORWARD, keywords: Optional[List[str]] = None,
             client: Optional[Client] = None) -> dict:
    """Whole 1b run. Returns {seed, candidates, refs_total, citing_total, calls, cost_usd}."""
    client = client or Client(api_key)
    seed = get_work(client, doi, select=SNOWBALL_SELECT + ",referenced_works")
    if not seed:
        raise OpenAlexError("not_found", doi)
    seed_id = short_id(seed.get("id"))
    rows: Dict[str, dict] = {}
    refs = seed.get("referenced_works") or []
    if backward and refs:
        for w in fetch_by_ids(client, refs, select=SNOWBALL_SELECT):
            c = to_candidate(w, "backward")
            rows[c["openalex_id"]] = c
    citing_total = 0
    if forward:
        citing, citing_total = fetch_citing(client, seed_id, limit=max_forward, select=SNOWBALL_SELECT)
        for w in citing:
            c = to_candidate(w, "forward")
            if c["openalex_id"] in rows:
                rows[c["openalex_id"]]["direction"] = "both"
            else:
                rows[c["openalex_id"]] = c
    rows.pop(seed_id, None)
    cands = score_candidates(list(rows.values()), keywords or [])
    return {"seed": to_candidate(seed, "seed"), "candidates": cands, "refs_total": len(refs),
            "citing_total": citing_total, "calls": client.calls, "cost_usd": client.cost_usd,
            "run_date": date.today().isoformat()}
