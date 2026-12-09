"""Trend evidence for the Scout's trend finder (MiMi, FB-95). Python only, no UI text, no LLM.

Three free sources (checked 2026-12-05, docs/specs/archive/scout-chat.md section 4):
- OpenAlex: works per publication year for a search term (`/works?search=...&group_by=publication_year`,
  the search price, live call checked). Uses the existing OpenAlex client.
- GDELT DOC 2.0: news volume over the last year (`mode=timelinevol&timespan=1y`, no key; GDELT asks for at
  most one request every 5 seconds, so a run makes one call and gives up after a short timeout).
- Tavily Search (optional, `TAVILY_API_KEY`): POST https://api.tavily.com/search with a Bearer key,
  body {query, max_results, search_depth: "basic"} (1 credit), results[].title / url (docs.tavily.com).
Every function raises on any problem; the graph node turns that into a "skipped" event.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

import requests

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
TAVILY_URL = "https://api.tavily.com/search"
TAVILY_USAGE_URL = "https://api.tavily.com/usage"
USER_AGENT = "ResearchEZ/1.0 (local research workbench)"
SPAN_YEARS = 5          # growth = last full year vs the year SPAN_YEARS before it
MIN_PAPERS_RISING = 20  # below this in the last full year the topic counts as "new / small"
MIN_BASE = 10           # a growth % from fewer papers than this is meaningless (2 -> 1259 = +62850%)


def paper_trend(client, term: str, this_year: Optional[int] = None) -> Dict:
    """{term, years: {year: n}, y0, n0, y1, n1, growth_pct, total} from OpenAlex year counts.
    y1 = the last full year, y0 = SPAN_YEARS earlier. growth_pct is None when n0 < MIN_BASE."""
    this_year = this_year or date.today().year
    data = client.get("/works", {"search": term, "group_by": "publication_year"}) or {}
    years: Dict[int, int] = {}
    for g in data.get("group_by") or []:
        try:
            years[int(g.get("key"))] = int(g.get("count") or 0)
        except (TypeError, ValueError):
            continue
    y1 = this_year - 1
    y0 = y1 - SPAN_YEARS
    n0, n1 = years.get(y0, 0), years.get(y1, 0)
    growth = round(100.0 * (n1 - n0) / n0) if n0 >= MIN_BASE else None
    return {"term": term, "years": years, "y0": y0, "n0": n0, "y1": y1, "n1": n1, "growth_pct": growth,
            "total": int((data.get("meta") or {}).get("count") or sum(years.values()))}


def trend_level(trend: Dict) -> str:
    """rising / steady / falling / new: a plain rule on the OpenAlex counts (no LLM)."""
    n1, g = trend.get("n1") or 0, trend.get("growth_pct")
    if n1 < MIN_PAPERS_RISING:
        return "new"
    if g is None or g >= 30:
        return "rising"
    if g <= -30:
        return "falling"
    return "steady"


def news_trend(term: str, session: Optional[requests.Session] = None, timeout: float = 8.0) -> Dict:
    """{term, months: {YYYY-MM: mean volume}, peak, change_pct} from GDELT's news volume of the last year.
    change_pct = mean of the last 3 months vs the first 3 months (None when the first months are 0)."""
    s = session or requests.Session()
    r = s.get(GDELT_URL, params={"query": term, "mode": "timelinevol", "timespan": "1y", "format": "json"},
              headers={"User-Agent": USER_AGENT}, timeout=timeout)
    r.raise_for_status()
    data = r.json()            # a rate-limit answer is plain text: json() raises, the node skips
    points = []
    for series in data.get("timeline") or []:
        points = series.get("data") or []
        break
    months: Dict[str, List[float]] = {}
    for p in points:
        d = str(p.get("date") or "")
        if len(d) >= 6:
            months.setdefault(f"{d[:4]}-{d[4:6]}", []).append(float(p.get("value") or 0))
    if not months:
        raise ValueError("no_news_data")
    mean = {m: sum(v) / len(v) for m, v in sorted(months.items())}
    keys = list(mean)
    first = sum(mean[k] for k in keys[:3]) / min(3, len(keys))
    last = sum(mean[k] for k in keys[-3:]) / min(3, len(keys))
    change = round(100.0 * (last - first) / first) if first else None
    return {"term": term, "months": mean, "peak": max(mean, key=mean.get), "change_pct": change}


def web_facts(term: str, api_key: str, session: Optional[requests.Session] = None, n: int = 3,
              timeout: float = 15.0) -> List[Dict]:
    """[{title, url}] of the top Tavily results for "<term> statistics" (1 credit). Raises without a key."""
    if not api_key:
        raise ValueError("no_key")
    s = session or requests.Session()
    r = s.post(TAVILY_URL, json={"query": f"{term} statistics trend", "max_results": n, "search_depth": "basic"},
               headers={"Authorization": f"Bearer {api_key}"}, timeout=timeout)
    r.raise_for_status()
    out = []
    for it in (r.json() or {}).get("results") or []:
        if it.get("url"):
            out.append({"title": " ".join(str(it.get("title") or it["url"]).split())[:120], "url": it["url"]})
    return out[:n]


def _check_tavily(api_key: str, session: Optional[requests.Session] = None, timeout: float = 10.0):
    """(ok, detail) for the Settings page: GET https://api.tavily.com/usage with the Bearer key (checks the key
    and plan limits without a search, docs.tavily.com). No UI text: detail is the HTTP status or error."""
    if not api_key:
        return False, "empty key"
    s = session or requests.Session()
    try:
        r = s.get(TAVILY_USAGE_URL, headers={"Authorization": f"Bearer {api_key}"}, timeout=timeout)
    except requests.RequestException as e:
        return False, str(e)[:200]
    return r.status_code == 200, f"HTTP {r.status_code}"


def check_tavily_key(api_key: str):
    return _check_tavily(api_key)
