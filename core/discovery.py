"""Paper discovery without a DOI: keyword search, multi-seed snowballing, open-access PDF download.

Builds on core/openalex.py (step 1b) and reuses its Client, candidate rows and score.
Three entry points:
  - search_keywords() : OpenAlex works search (keyword/boolean or semantic) with year / OA filters
  - multi_seed()      : several seed papers (DOI, OpenAlex ID or just a title) -> references and
                        citing works of every seed, ranked by how many seeds each work connects to
  - download_pdf()    : one-click open-access PDF, checked to be a real, complete PDF file
discover() runs keyword search and multi-seed together and merges the rows.
No AI and no UI text here: progress goes out as event codes via emit(on_status, "dsc_*", ...).

API facts used (help.openalex.org, checked 02/12/2026):
  - /api/searching: `search=` covers title, abstract, fulltext, keywords; boolean AND / OR / NOT
    (uppercase), "double quotes" for phrases; `search.title` scoped search; results carry
    relevance_score and are sorted by it by default. URL at most 8,190 bytes.
  - /api/semantic-search: `search.semantic=`; only one search parameter per request; filters and
    select work; max 50 results per query; 1 request/s; input truncated after 2,000 characters.
  - /api/filtering: `is_oa:true`; numeric filters use < and > (publication_year:>2014).
  - /access/fulltext: `has_content.pdf` field/filter; PDF at
    https://content.openalex.org/works/{id}.pdf?api_key=KEY, metered; "about 1 in 100" files may be
    damaged -> check %%EOF. PDFs keep their original copyright.
  - /access/example-costs (per 1,000 calls): singleton free, list+filter $0.10, search $1,
    semantic $1, content download $10 (= $0.01 per PDF). Free key: $1 per day.
  - Citing works use the `cites:` filter exactly like core/openalex.fetch_citing (already in use).
"""

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import requests
from rapidfuzz import fuzz

from core import openalex as oa

StatusFn = Optional[Callable[[str, dict], None]]

LIST_SELECT = oa.SELECT + ",has_content"
SEARCH_SELECT = LIST_SELECT + ",relevance_score"   # relevance_score only exists on search calls
SEED_SELECT = oa.SEED_SELECT + ",has_content"
SEMANTIC_MAX = 50              # docs: max 50 results per semantic query
SEMANTIC_MAX_CHARS = 2000      # docs: longer input is truncated
MAX_SEARCH_RESULTS = 1000      # app cap: 10 search pages = $0.01
TITLE_MATCH_MIN = 90           # rapidfuzz token_sort_ratio needed to accept a seed found by title
CONTENT_BASE = "https://content.openalex.org/works"
PDF_MAX_BYTES = 80 * 1024 * 1024
USER_AGENT = "ResearchEZ/1.0 (local literature review tool)"


def emit(on_status: StatusFn, code: str, **params) -> None:
    """Send an event code + numbers to the UI (ui/classic_tools.py translates `code`)."""
    if on_status:
        on_status(code, params)


# ============================================================ queries
def build_query(concepts: Sequence[Sequence[str]]) -> str:
    """[['algorithm aversion', 'algorithm appreciation'], ['trust']] ->
    '("algorithm aversion" OR "algorithm appreciation") AND trust'.
    Inside a group: synonyms (OR). Between groups: AND. Multi-word terms are quoted as phrases."""
    parts = []
    for group in concepts:
        terms = []
        for t in group:
            t = re.sub(r'["()]', " ", t or "")
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                terms.append(f'"{t}"' if " " in t or "-" in t else t)
        terms = list(dict.fromkeys(terms))
        if terms:
            parts.append(terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")")
    return " AND ".join(parts)


def parse_concepts(text: str) -> List[List[str]]:
    """One concept per line, synonyms separated by ';' or ','.
    'algorithm aversion; algorithm appreciation\\ntrust' -> [['algorithm aversion', 'algorithm appreciation'], ['trust']]"""
    out = []
    for line in (text or "").splitlines():
        terms = [t.strip() for t in re.split(r"[;,]", line) if t.strip()]
        if terms:
            out.append(terms)
    return out


def build_filter(year_from: Optional[int] = None, year_to: Optional[int] = None,
                 oa_only: bool = False, pdf_only: bool = False,
                 work_types: Optional[Iterable[str]] = None) -> str:
    """OpenAlex filter string; empty when nothing is set."""
    parts = []
    if year_from:
        parts.append(f"publication_year:>{int(year_from) - 1}")
    if year_to:
        parts.append(f"publication_year:<{int(year_to) + 1}")
    if oa_only:
        parts.append("is_oa:true")
    if pdf_only:
        parts.append("has_content.pdf:true")
    types = [t.strip() for t in (work_types or []) if t and t.strip()]
    if types:
        parts.append("type:" + "|".join(types))
    return ",".join(parts)


# ============================================================ candidate rows
def to_row(work: dict, source: str) -> dict:
    """oa.to_candidate() plus the fields this module adds (has_pdf_content, relevance_score, sources)."""
    row = oa.to_candidate(work, source)
    row["has_pdf_content"] = bool((work.get("has_content") or {}).get("pdf"))
    row["search_relevance"] = work.get("relevance_score")
    row["sources"] = [source]
    row["seed_hits"] = 0
    row["seeds"] = []
    return row


def merge_rows(*groups: Iterable[dict]) -> List[dict]:
    """Merge candidate lists by openalex_id; keeps every source, the union of seeds and the
    highest search relevance."""
    out: Dict[str, dict] = {}
    for group in groups:
        for r in group:
            key = r.get("openalex_id")
            if not key:
                continue
            if key not in out:
                out[key] = dict(r, sources=list(r.get("sources") or []), seeds=list(r.get("seeds") or []))
                continue
            m = out[key]
            for s in r.get("sources") or []:
                if s not in m["sources"]:
                    m["sources"].append(s)
            for s in r.get("seeds") or []:
                if s not in m["seeds"]:
                    m["seeds"].append(s)
            rel = [v for v in (m.get("search_relevance"), r.get("search_relevance")) if v is not None]
            m["search_relevance"] = max(rel) if rel else None
            m["has_pdf_content"] = m.get("has_pdf_content") or r.get("has_pdf_content")
            for f in ("oa_pdf_url", "oa_url", "abstract", "doi"):
                if not m.get(f) and r.get(f):
                    m[f] = r[f]
    for m in out.values():
        m["direction"] = "+".join(m["sources"])
        m["seed_hits"] = len(m["seeds"])
    return list(out.values())


def rank(rows: List[dict], keywords: Optional[List[str]] = None) -> List[dict]:
    """oa.score_candidates() for the 0-100 score, then works linked to more seeds first."""
    oa.score_candidates(rows, keywords or [])
    rows.sort(key=lambda r: (-(r.get("seed_hits") or 0), -r["score"], -(r.get("cited_by_count") or 0)))
    return rows


# ============================================================ keyword search
def search_keywords(client: oa.Client, query: str, semantic: bool = False,
                    year_from: Optional[int] = None, year_to: Optional[int] = None,
                    oa_only: bool = False, pdf_only: bool = False,
                    work_types: Optional[Iterable[str]] = None,
                    limit: int = 200, on_status: StatusFn = None) -> Tuple[List[dict], int]:
    """Works matching `query`, best relevance first. Returns (rows, total count reported by OpenAlex)."""
    query = (query or "").strip()
    if not query:
        raise oa.OpenAlexError("empty_query")
    params = {"select": SEARCH_SELECT}
    flt = build_filter(year_from, year_to, oa_only, pdf_only, work_types)
    if flt:
        params["filter"] = flt
    if semantic:
        params["search.semantic"] = query[:SEMANTIC_MAX_CHARS]
        limit = min(limit, SEMANTIC_MAX)
    else:
        params["search"] = query
    limit = max(1, min(limit, MAX_SEARCH_RESULTS))
    per_page = min(oa.PER_PAGE, limit)
    rows: List[dict] = []
    total, page = 0, 1
    while len(rows) < limit:
        data = client.get("/works", dict(params, per_page=per_page, page=page)) or {}
        results = data.get("results") or []
        total = (data.get("meta") or {}).get("count", total) or total
        rows.extend(to_row(w, "keyword") for w in results)
        emit(on_status, "dsc_search_page", page=page, found=len(rows), total=total)
        if semantic or len(results) < per_page:
            break
        page += 1
    return rows[:limit], total


# ============================================================ seeds
def resolve_seed(client: oa.Client, text: str) -> Optional[dict]:
    """A seed given as DOI, OpenAlex ID / URL, or title. Returns the work (with referenced_works) or None.
    DOI / ID lookups are singletons (free); a title costs one search call and must match closely."""
    t = (text or "").strip()
    if not t:
        return None
    if oa.normalize_doi(t) or re.match(r"^(https?://openalex\.org/)?W\d+$", t, flags=re.I):
        return oa.get_work(client, t, select=SEED_SELECT)
    data = client.get("/works", {"search.title": t, "per_page": 5, "select": SEED_SELECT}) or {}
    best, best_score = None, 0.0
    for w in data.get("results") or []:
        s = fuzz.token_sort_ratio(t.lower(), (w.get("title") or w.get("display_name") or "").lower())
        if s > best_score:
            best, best_score = w, s
    return best if best_score >= TITLE_MATCH_MIN else None


def multi_seed(client: oa.Client, seeds: Sequence[str], backward: bool = True, forward: bool = True,
               max_forward: int = 200, on_status: StatusFn = None) -> dict:
    """References (backward) and citing works (forward) of every seed, merged.
    seed_hits = how many seeds a work is linked to: a work cited by / citing several of your seeds
    is usually central to the topic. Returns {seeds, unresolved, candidates}."""
    resolved, unresolved, per_seed = [], [], []
    for i, text in enumerate(seeds, 1):
        work = resolve_seed(client, text)
        if not work:
            unresolved.append(text)
            emit(on_status, "dsc_seed_missing", n=i, total=len(seeds))
            continue
        sid = oa.short_id(work.get("id"))
        if any(r["openalex_id"] == sid for r in resolved):
            continue
        resolved.append(to_row(work, "seed"))
        rows: List[dict] = []
        refs = work.get("referenced_works") or []
        if backward and refs:
            rows += [to_row(w, "backward") for w in oa.fetch_by_ids(client, refs, select=LIST_SELECT)]
        if forward:
            citing, _ = oa.fetch_citing(client, sid, limit=max_forward,
                                        select=LIST_SELECT)
            rows += [to_row(w, "forward") for w in citing]
        for r in rows:
            r["seeds"] = [sid]
        per_seed.append(rows)
        emit(on_status, "dsc_seed_done", n=i, total=len(seeds), refs=len(refs), found=len(rows))
    merged = merge_rows(*per_seed)
    seed_ids = {r["openalex_id"] for r in resolved}
    merged = [r for r in merged if r["openalex_id"] not in seed_ids]
    return {"seeds": resolved, "unresolved": unresolved, "candidates": merged}


# ============================================================ both together
def discover(api_key: str, query: str = "", seeds: Sequence[str] = (), semantic: bool = False,
             keywords: Optional[List[str]] = None, year_from: Optional[int] = None,
             year_to: Optional[int] = None, oa_only: bool = False, search_limit: int = 200,
             max_forward: int = 200, client: Optional[oa.Client] = None,
             on_status: StatusFn = None) -> dict:
    """Keyword search and/or multi-seed in one run. Year / OA filters apply to the keyword part
    and to the final list. Returns {candidates, seeds, unresolved, search_total, calls, cost_usd, run_date}."""
    client = client or oa.Client(api_key)
    groups, seed_rows, unresolved, total = [], [], [], 0
    if (query or "").strip():
        rows, total = search_keywords(client, query, semantic=semantic, year_from=year_from, year_to=year_to,
                                      oa_only=oa_only, limit=search_limit, on_status=on_status)
        groups.append(rows)
    if seeds:
        res = multi_seed(client, seeds, max_forward=max_forward, on_status=on_status)
        groups.append(res["candidates"])
        seed_rows, unresolved = res["seeds"], res["unresolved"]
    rows = merge_rows(*groups)
    seed_ids = {r["openalex_id"] for r in seed_rows}
    rows = [r for r in rows if r["openalex_id"] not in seed_ids and _keep(r, year_from, year_to, oa_only)]
    if keywords is None:
        keywords = [t.strip('"').lower() for t in re.findall(r'"[^"]+"|[^\s()"]+', query or "")
                    if t.upper() not in ("AND", "OR", "NOT")]
    rank(rows, keywords)
    emit(on_status, "dsc_done", found=len(rows), calls=client.calls, cost=round(client.cost_usd, 4))
    return {"candidates": rows, "seeds": seed_rows, "unresolved": unresolved, "search_total": total,
            "calls": client.calls, "cost_usd": client.cost_usd, "run_date": date.today().isoformat()}


def _keep(r: dict, year_from: Optional[int], year_to: Optional[int], oa_only: bool) -> bool:
    y = r.get("year")
    if year_from and isinstance(y, int) and y < year_from:
        return False
    if year_to and isinstance(y, int) and y > year_to:
        return False
    return not (oa_only and not r.get("is_oa"))


# ============================================================ PDF download
def oa_locations(work: dict) -> List[Tuple[str, str]]:
    """Every open-access PDF link of an OpenAlex work: repositories first (arXiv, SSRN, university
    repositories rarely block scripts), then the publisher (UX review 04/12: MIS Quarterly answered 403)."""
    repo, other = [], []
    for loc in (work or {}).get("locations") or []:
        url = loc.get("pdf_url") if loc.get("is_oa") else ""
        if not url:
            continue
        kind = "repository" if ((loc.get("source") or {}).get("type") == "repository") else "publisher"
        (repo if kind == "repository" else other).append((kind, url))
    return repo + other


def pdf_sources(row: dict, api_key: str = "", allow_paid: bool = False) -> List[Tuple[str, str]]:
    """Where to try to get the PDF, in order: [(kind, url)].
    0. row["pdf_locations"]: every OA location (oa_locations: repositories before the publisher)
    1. 'oa_pdf'  : best_oa_location.pdf_url (direct link at the publisher / repository, free)
    2. 'oa_url'  : open_access.oa_url when it looks like a PDF (free)
    3. 'openalex': OpenAlex cached copy (has_content.pdf), $0.01 per file, only with allow_paid."""
    out: List[Tuple[str, str]] = list(row.get("pdf_locations") or [])
    if row.get("oa_pdf_url") and row["oa_pdf_url"] not in {u for _, u in out}:
        out.append(("oa_pdf", row["oa_pdf_url"]))
    url = row.get("oa_url") or ""
    if url and url not in {u for _, u in out} and re.search(r"\.pdf($|\?)|/pdf(/|$)", url, flags=re.I):
        out.append(("oa_url", url))
    if allow_paid and api_key and row.get("has_pdf_content") and row.get("openalex_id"):
        out.append(("openalex", f"{CONTENT_BASE}/{row['openalex_id']}.pdf?api_key={api_key}"))
    return out


def is_complete_pdf(data: bytes) -> bool:
    """Starts with %PDF-, ends with %%EOF, and the last startxref offset is inside the file."""
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        return False
    pos = data.rfind(b"startxref")
    if pos < 0:
        return True  # some linearized / stream-xref files: the %%EOF check is what the docs ask for
    m = re.match(rb"startxref\s+(\d+)", data[pos:pos + 40])
    return bool(m) and int(m.group(1)) < len(data)


def safe_filename(row: dict) -> str:
    """'W123_algorithm-aversion-people-erroneously.pdf' (ASCII, short, unique by OpenAlex ID)."""
    words = re.sub(r"[^a-z0-9]+", " ", (row.get("title") or "").lower()).split()[:5]
    stem = "-".join(words) or "paper"
    return f"{row.get('openalex_id') or 'W0'}_{stem}.pdf"


def download_pdf(row: dict, dest_dir: str, api_key: str = "", allow_paid: bool = False,
                 session: Optional[requests.Session] = None, timeout: int = 60,
                 on_status: StatusFn = None) -> dict:
    """Try each source until one gives a complete PDF; write it to dest_dir (never overwrites).
    Returns {ok, path, source, sha256, bytes, error}. error codes: no_source, not_pdf, too_big,
    http_<status>, network, exists (file already there: ok=True, nothing downloaded)."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / safe_filename(row)
    if target.exists():
        data = target.read_bytes()
        return {"ok": True, "path": str(target), "source": "exists", "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data), "error": "exists"}
    sources = pdf_sources(row, api_key, allow_paid)
    if not sources:
        emit(on_status, "dsc_pdf_none", oid=row.get("openalex_id"))
        return {"ok": False, "path": "", "source": "", "sha256": "", "bytes": 0, "error": "no_source"}
    session = session or requests.Session()
    error = "no_source"
    for kind, url in sources:
        emit(on_status, "dsc_pdf_try", source=kind)
        try:
            r = session.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT, "Accept": "application/pdf"},
                            allow_redirects=True)
        except requests.RequestException:
            error = "network"
            continue
        if r.status_code != 200:
            error = f"http_{r.status_code}"
            continue
        data = r.content or b""
        if len(data) > PDF_MAX_BYTES:
            error = "too_big"
            continue
        if not is_complete_pdf(data):
            error = "not_pdf"   # often an HTML landing / login page instead of the file
            continue
        tmp = target.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(target)
        emit(on_status, "dsc_pdf_ok", source=kind, kb=len(data) // 1024)
        return {"ok": True, "path": str(target), "source": kind, "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data), "error": ""}
    emit(on_status, "dsc_pdf_failed", error=error)
    return {"ok": False, "path": "", "source": "", "sha256": "", "bytes": 0, "error": error}


# ============================================================ measuring recall
def recall_at_k(ranked_ids: Sequence[str], gold_ids: Iterable[str], ks: Sequence[int] = (20, 50, 100, 200)) -> dict:
    """Share of gold works (e.g. the reference list of a known review) found in the top k.
    IDs are compared as short OpenAlex IDs. Returns {'gold': n, 'found_any': n, 'recall@k': x, ...}."""
    gold = {oa.short_id(g) for g in gold_ids if g}
    ranked = [oa.short_id(i) for i in ranked_ids if i]
    out = {"gold": len(gold), "found_any": len(gold & set(ranked))}
    for k in ks:
        out[f"recall@{k}"] = round(len(gold & set(ranked[:k])) / len(gold), 3) if gold else 0.0
    out["recall@all"] = round(out["found_any"] / len(gold), 3) if gold else 0.0
    return out
