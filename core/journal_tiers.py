"""Journal tiers for Research EZ Scout: a pluggable lookup, highest tier wins. No UI text.

Search is broad (any journal); the tier only sorts, badges and filters (minimum tier). Signals,
checked on 2026-12-04 against the live OpenAlex API (a work's primary_location.source carries
`listed_in`, `is_core`, `is_in_doaj`, `issn`; /sources adds `summary_stats.2yr_mean_citedness`):

  Tier 1  elite business / IS lists: FT50 (2026 revision), UTD24, AIS Senior Scholars' basket.
          From OpenAlex listed_in ("ft50", "utd24") and the curated names of core/journal_rank.py.
  Tier 2  field-leading: Norwegian register level 2 ("norway-2"), ABDC A* / A ("abdc-a-star",
          "abdc-a"), an official SJR Q1 (only from a SCImago CSV the user puts in data/sjr/, never
          committed), or "Q1 (est.)": an ESTIMATE from OpenAlex, see estimate_quartile().
  Tier 3  vetted peer-reviewed: Norwegian level 1, ABDC B / C, CWTS core ("is_core"), DOAJ,
          official SJR Q2, "Q2 (est.)".

Quartile estimate (not SJR): the journal's 2-year mean citedness is ranked among the CWTS core
journals of the OpenAlex subfield of its main topic (two /sources count calls, $0.0001 each, cached
for 30 days in the source_cache table). Shown as "Q1 (est.)" and explained as an estimate.
  0       unranked: not in the loaded lists. NOT "low quality" (new journal, unmatched name, ...).

Licences: OpenAlex data is CC0. The ABDC / Norwegian levels are read live from OpenAlex's
listed_in; no ABDC, SJR or Web of Science list is bundled in the repository. SSCI / ESCI lists are
licensed by Clarivate and are not used. SCImago's legal notice requires written permission to
reproduce or distribute its content, so an SJR file is only read locally from data/sjr/*.csv
(git-ignored, no upload button) and copied into the local database (git-ignored).
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import core.db as db
from core.journal_rank import AIS_BASKET, FT50, UTD24, _names, norm

TIER_WEIGHT = {1: 1.0, 2: 0.67, 3: 0.33, 0: 0.0}
MIN_TIER_CHOICES = (1, 2, 3, 0)   # filter: Tier 1 only, Tier 2+, Tier 3+, all (0)
DEFAULT_MIN_TIER = 2
BASKET_FILE = Path("data/journal_ranks.json")   # built once by scripts/build_journal_ranks.py
SJR_DIR = Path("data/sjr")                      # optional official SCImago CSV, local only (git-ignored)
ESTIMATE_DAYS = 30
ESTIMATE_THREADS = 16   # free key: 30 requests per second

_FT50, _UTD24, _AIS = set(_names(FT50)), set(_names(UTD24)), set(_names(AIS_BASKET))

# listed_in code -> (tier, badge). Badges are names of lists (the same in every language).
LISTED_IN = {
    "ft50": (1, "FT50"), "utd24": (1, "UTD24"),
    "norway-2": (2, "NO-2"), "abdc-a-star": (2, "ABDC A*"), "abdc-a": (2, "ABDC A"),
    "norway-1": (3, "NO-1"), "abdc-b": (3, "ABDC B"), "abdc-c": (3, "ABDC C"), "cwts-core": (3, "Core"),
}
USER_LIST_TIER = {("sjr", "Q1"): (2, "SJR Q1"), ("sjr", "Q2"): (3, "SJR Q2")}
EST_TIER = {"Q1": (2, "Q1 (est.)"), "Q2": (3, "Q2 (est.)")}


# ------------------------------------------------------------------ tables
def ensure_tables(conn=None) -> None:
    own = conn is None
    conn = conn or db.get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS source_cache (
        source_id TEXT PRIMARY KEY, display_name TEXT, issn TEXT, listed_in TEXT, is_core INTEGER,
        is_in_doaj INTEGER, mean_citedness REAL, fetched_at TEXT)""")
    have = {r[1] for r in conn.execute("PRAGMA table_info(source_cache)")}
    for col, typ in (("subfield_id", "TEXT"), ("subfield", "TEXT"), ("q_est", "TEXT"), ("pct_est", "REAL"),
                     ("est_at", "TEXT")):
        if col not in have:
            conn.execute(f"ALTER TABLE source_cache ADD COLUMN {col} {typ}")
    conn.execute("""CREATE TABLE IF NOT EXISTS subfield_counts (
        subfield_id TEXT PRIMARY KEY, n INTEGER, fetched_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS sjr_files (name TEXT PRIMARY KEY, mtime REAL, n INTEGER)""")
    if "year" not in {r[1] for r in conn.execute("PRAGMA table_info(sjr_files)")}:
        conn.execute("ALTER TABLE sjr_files ADD COLUMN year INTEGER")
    conn.execute("""CREATE TABLE IF NOT EXISTS journal_lists (
        issn TEXT NOT NULL, list TEXT NOT NULL, value TEXT, title TEXT,
        PRIMARY KEY (issn, list))""")
    conn.commit()
    if own:
        conn.close()


def short_source_id(value: Optional[str]) -> str:
    return (value or "").rstrip("/").split("/")[-1]


def source_of(work_or_row: Dict) -> Dict:
    """The normalised source dict of an OpenAlex work (primary_location.source) or of a row that
    already holds one under "source"."""
    if "source" in work_or_row and isinstance(work_or_row["source"], dict):
        return work_or_row["source"]
    src = ((work_or_row.get("primary_location") or {}).get("source")) or {}
    return {"id": short_source_id(src.get("id")), "display_name": src.get("display_name") or "",
            "issn": list(src.get("issn") or []), "listed_in": list(src.get("listed_in") or []),
            "is_core": bool(src.get("is_core")), "is_in_doaj": bool(src.get("is_in_doaj")),
            "type": src.get("type") or "", "mean_citedness": None}


# ------------------------------------------------------------------ source cache (mean citedness)
def cached_sources(ids: Iterable[str]) -> Dict[str, Dict]:
    ids = [i for i in {short_source_id(i) for i in ids} if i]
    if not ids:
        return {}
    ensure_tables()
    conn = db.get_connection()
    out = {}
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        for r in conn.execute(f"SELECT source_id, display_name, issn, listed_in, is_core, is_in_doaj, mean_citedness, "
                              f"q_est, pct_est, est_at, subfield, subfield_id FROM source_cache WHERE source_id IN ({','.join('?' * len(part))})", part):
            out[r[0]] = {"id": r[0], "display_name": r[1], "issn": json.loads(r[2] or "[]"),
                         "listed_in": json.loads(r[3] or "[]"), "is_core": bool(r[4]), "is_in_doaj": bool(r[5]),
                         "mean_citedness": r[6], "q_est": r[7], "pct_est": r[8], "est_at": r[9],
                         "subfield": r[10], "subfield_id": r[11]}
    conn.close()
    return out


def save_sources(sources: Iterable[Dict]) -> int:
    ensure_tables()
    conn = db.get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    n = 0
    for s in sources:
        sid = short_source_id(s.get("id"))
        if not sid:
            continue
        stats = s.get("summary_stats") or {}
        cited = s.get("mean_citedness", stats.get("2yr_mean_citedness"))
        sub = ((s.get("topics") or [{}])[0].get("subfield") or {}) if s.get("topics") else {}
        conn.execute("INSERT INTO source_cache (source_id, display_name, issn, listed_in, is_core, is_in_doaj, "
                     "mean_citedness, fetched_at, subfield_id, subfield) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT(source_id) DO UPDATE SET display_name = excluded.display_name, issn = excluded.issn, "
                     "listed_in = excluded.listed_in, is_core = excluded.is_core, is_in_doaj = excluded.is_in_doaj, "
                     "mean_citedness = excluded.mean_citedness, fetched_at = excluded.fetched_at, "
                     "subfield_id = COALESCE(excluded.subfield_id, subfield_id), subfield = COALESCE(excluded.subfield, subfield)",
                     (sid, s.get("display_name") or "", json.dumps(list(s.get("issn") or [])),
                      json.dumps(list(s.get("listed_in") or [])), int(bool(s.get("is_core"))),
                      int(bool(s.get("is_in_doaj"))), cited, now,
                      short_source_id(sub.get("id")) or None, sub.get("display_name") or None))
        n += 1
    conn.commit()
    conn.close()
    return n


def enrich_sources(client, sources: List[Dict], estimate_ids: Optional[Iterable[str]] = None) -> int:
    """Fill mean_citedness of each source dict (in place): from the cache, else one /sources list
    call per 50 ids ($0.0001 each). Returns the number of API calls."""
    ids = [s["id"] for s in sources if s.get("id")]
    cache = cached_sources(ids)
    missing = sorted({i for i in ids if i not in cache})
    calls = 0
    for i in range(0, len(missing), 50):
        part = missing[i:i + 50]
        data = client.get("/sources", {"filter": "openalex:" + "|".join(part), "per_page": 100,
                                       "select": "id,display_name,issn,listed_in,is_core,is_in_doaj,summary_stats,topics"}) or {}
        calls += 1
        got = data.get("results") or []
        save_sources(got)
    cache = cached_sources(ids)
    want = set(cache) if estimate_ids is None else {short_source_id(i) for i in estimate_ids} & set(cache)
    calls += estimate_quartiles(client, [cache[i] for i in sorted(want)])
    cache = cached_sources(ids)
    for s in sources:
        c = cache.get(s.get("id"))
        if c is not None:
            s.update(mean_citedness=c.get("mean_citedness"), q_est=c.get("q_est"), pct_est=c.get("pct_est"),
                     subfield=c.get("subfield"))
    return calls


def _subfield_count(client, sub: str) -> Optional[int]:
    conn = db.get_connection()
    row = conn.execute("SELECT n, fetched_at FROM subfield_counts WHERE subfield_id = ?", (sub,)).fetchone()
    conn.close()
    if row and _fresh(row[1]):
        return row[0]
    data = client.get("/sources", {"filter": f"topics.subfield.id:{sub},is_core:true", "per_page": 1,
                                   "select": "id"}) or {}
    n = (data.get("meta") or {}).get("count")
    if n:
        conn = db.get_connection()
        conn.execute("INSERT OR REPLACE INTO subfield_counts VALUES (?, ?, ?)",
                     (sub, n, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        conn.close()
    return n


def _fresh(when: Optional[str]) -> bool:
    try:
        return (datetime.now() - datetime.fromisoformat(when)).days < ESTIMATE_DAYS
    except (TypeError, ValueError):
        return False


def quartile_of(pct: float) -> str:
    """pct = share of the subfield's core journals with a HIGHER citedness (0 = the best)."""
    return "Q1" if pct < 0.25 else "Q2" if pct < 0.5 else "Q3" if pct < 0.75 else "Q4"


def estimate_quartiles(client, sources: List[Dict]) -> int:
    """Quartile ESTIMATE of each core source (in the cache): its 2-year mean citedness ranked among the
    core journals of its main subfield. Returns the number of API calls. Not SJR."""
    from concurrent.futures import ThreadPoolExecutor
    todo = [s for s in sources if s.get("is_core") and s.get("subfield_id") is not None
            and isinstance(s.get("mean_citedness"), (int, float)) and not _fresh(s.get("est_at"))]
    if not todo:
        return 0
    subs = sorted({s["subfield_id"] for s in todo})
    with ThreadPoolExecutor(max_workers=ESTIMATE_THREADS) as pool:
        totals = dict(zip(subs, pool.map(lambda sub: _subfield_count(client, sub), subs)))

    def higher(s):
        data = client.get("/sources", {"filter": f"topics.subfield.id:{s['subfield_id']},is_core:true,"
                                                 f"summary_stats.2yr_mean_citedness:>{s['mean_citedness']}",
                                       "per_page": 1, "select": "id"}) or {}
        return (data.get("meta") or {}).get("count")
    with ThreadPoolExecutor(max_workers=ESTIMATE_THREADS) as pool:
        above = list(pool.map(higher, todo))
    conn = db.get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    for s, n_above in zip(todo, above):
        total = totals.get(s["subfield_id"])
        if not total or n_above is None:
            continue
        pct = min(1.0, n_above / total)
        conn.execute("UPDATE source_cache SET q_est = ?, pct_est = ?, est_at = ? WHERE source_id = ?",
                     (quartile_of(pct), round(pct, 3), now, s["id"]))
    conn.commit()
    conn.close()
    return len(subs) + len(todo)


# ------------------------------------------------------------------ user-imported lists (local only)
def _issn_key(value: str) -> str:
    v = re.sub(r"[^0-9Xx]", "", value or "").upper()
    return f"{v[:4]}-{v[4:]}" if len(v) == 8 else ""


SJR_PAGE = "https://www.scimagojr.com/journalrank.php"            # the ranking page ("Download data")
SJR_DOWNLOAD = "https://www.scimagojr.com/journalrank.php?out=xls"  # the same file the button downloads


def sjr_year(text: str, filename: str = "") -> Optional[int]:
    """Data year of a SCImago CSV: from a column such as 'Total Docs. (2024)', else from the file name
    ('scimagojr 2024.csv'). None when unknown."""
    head = (text or "")[:3000].splitlines()[0] if text else ""
    for src in (head, filename):
        m = re.search(r"(?<!\d)(199\d|20\d\d)(?!\d)", src or "")
        if m:
            return int(m.group(1))
    return None


def check_scimago_csv(text: str) -> Dict:
    """{ok, year, n_journals, error} without saving: used by the Settings uploader."""
    text = (text or "").lstrip("﻿")
    delim = ";" if text[:2000].count(";") >= text[:2000].count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    cols = {(c or "").strip().lower() for c in (reader.fieldnames or [])}
    if "issn" not in cols or not any("quartile" in c for c in cols):
        return {"ok": False, "year": None, "n_journals": 0, "error": "scimago_columns"}
    n = sum(1 for _ in reader)
    return {"ok": n > 0, "year": sjr_year(text), "n_journals": n, "error": "" if n else "scimago_empty"}


def sjr_status() -> Optional[Dict]:
    """{name, year, n} of the loaded SCImago file, or None."""
    ensure_tables()
    conn = db.get_connection()
    row = conn.execute("SELECT name, year, n FROM sjr_files ORDER BY mtime DESC LIMIT 1").fetchone()
    conn.close()
    files = sorted(SJR_DIR.glob("*.csv")) if SJR_DIR.is_dir() else []
    if not row or not files or row[0] not in {f.name for f in files}:
        return None
    return {"name": row[0], "year": row[1], "n": row[2]}


def is_outdated(year: Optional[int], today: Optional[datetime] = None) -> bool:
    """SCImago publishes year Y in about May of Y+1: older than (this year - 2) is outdated."""
    if not year:
        return False
    return year < (today or datetime.now()).year - 2


def save_sjr_file(name: str, data: bytes) -> Dict:
    """Validate and save an uploaded SCImago CSV to data/sjr/ (one file kept), then load it."""
    text = data.decode("utf-8", errors="replace")
    info = check_scimago_csv(text)
    if not info["ok"]:
        return info
    SJR_DIR.mkdir(parents=True, exist_ok=True)
    for old in SJR_DIR.glob("*.csv"):
        old.unlink()
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(name).name) or "scimagojr.csv"
    if not safe.lower().endswith(".csv"):
        safe += ".csv"
    (SJR_DIR / safe).write_bytes(data)
    load_local_sjr()
    return info


def remove_sjr_file() -> None:
    for old in (SJR_DIR.glob("*.csv") if SJR_DIR.is_dir() else []):
        old.unlink()
    ensure_tables()
    conn = db.get_connection()
    conn.execute("DELETE FROM journal_lists WHERE list = 'sjr'")
    conn.execute("DELETE FROM sjr_files")
    conn.commit()
    conn.close()


def import_scimago_csv(text: str) -> int:
    """Import a SCImago journal-rank CSV the user downloaded (scimagojr.com, ';'-separated, columns
    'Title', 'Issn' (comma-separated, no hyphen) and 'SJR Best Quartile'). Kept in the local DB only.
    Returns the number of ISSNs saved. Raises ValueError when the columns are not found."""
    text = (text or "").lstrip("﻿")
    delim = ";" if text[:2000].count(";") >= text[:2000].count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    cols = {(c or "").strip().lower(): c for c in (reader.fieldnames or [])}
    c_issn = cols.get("issn")
    c_q = next((v for k, v in cols.items() if "quartile" in k), None)
    c_title = cols.get("title")
    if not c_issn or not c_q:
        raise ValueError("scimago_columns")
    ensure_tables()
    conn = db.get_connection()
    conn.execute("DELETE FROM journal_lists WHERE list = 'sjr'")
    n = 0
    for row in reader:
        q = (row.get(c_q) or "").strip().upper()
        if q not in ("Q1", "Q2", "Q3", "Q4"):
            continue
        for raw in (row.get(c_issn) or "").split(","):
            key = _issn_key(raw)
            if key:
                conn.execute("INSERT OR REPLACE INTO journal_lists VALUES (?, 'sjr', ?, ?)",
                             (key, q, (row.get(c_title) or "")[:200] if c_title else ""))
                n += 1
    conn.commit()
    conn.close()
    return n


def load_local_sjr(folder: Optional[Path] = None) -> int:
    """Read data/sjr/*.csv (the official SCImago file the user placed there) into the local DB when a
    file is new or changed. Returns the number of ISSNs loaded now (0 = nothing new). Never uploads."""
    folder = folder or SJR_DIR
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        return 0
    ensure_tables()
    conn = db.get_connection()
    known = {r[0]: r[1] for r in conn.execute("SELECT name, mtime FROM sjr_files")}
    conn.close()
    newest = files[-1]
    if known.get(newest.name) == newest.stat().st_mtime:
        return 0
    text = newest.read_text(encoding="utf-8", errors="replace")
    try:
        n = import_scimago_csv(text)
    except ValueError:
        return 0
    conn = db.get_connection()
    conn.execute("DELETE FROM sjr_files")
    conn.execute("INSERT OR REPLACE INTO sjr_files (name, mtime, n, year) VALUES (?, ?, ?, ?)",
                 (newest.name, newest.stat().st_mtime, n, sjr_year(text, newest.name)))
    conn.commit()
    conn.close()
    return n


def user_list_counts() -> Dict[str, int]:
    ensure_tables()
    conn = db.get_connection()
    out = {r[0]: r[1] for r in conn.execute("SELECT list, COUNT(*) FROM journal_lists GROUP BY list")}
    conn.close()
    return out


def user_lists_for(issns: Iterable[str]) -> Dict[Tuple[str, str], str]:
    """{(issn, list): value} for the given ISSNs (one query)."""
    keys = [k for k in {_issn_key(i) for i in issns} if k]
    if not keys:
        return {}
    ensure_tables()
    conn = db.get_connection()
    out = {}
    for i in range(0, len(keys), 500):
        part = keys[i:i + 500]
        for issn, lst, val in conn.execute(f"SELECT issn, list, value FROM journal_lists WHERE issn IN "
                                           f"({','.join('?' * len(part))})", part):
            out[(issn, lst)] = val
    conn.close()
    return out


# ------------------------------------------------------------------ the tier
def basket_ids() -> Dict[str, List[str]]:
    """{OpenAlex source id: [list names]} from data/journal_ranks.json (empty when not built)."""
    try:
        data = json.loads(BASKET_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: Dict[str, List[str]] = {}
    for j in data.get("journals") or []:
        if j.get("source_id"):
            out.setdefault(j["source_id"], [])
            for lst in j.get("lists") or []:
                if lst not in out[j["source_id"]]:
                    out[j["source_id"]].append(lst)
    return out


def signals(source: Dict, user_lists: Optional[Dict] = None,
            baskets: Optional[Dict[str, List[str]]] = None) -> List[Tuple[int, str]]:
    """Every (tier, badge) that applies to a source, best first, without duplicates."""
    out: List[Tuple[int, str]] = []
    name = norm(source.get("display_name"))
    listed = set(source.get("listed_in") or [])
    if "ft50" in listed or name in _FT50:
        out.append((1, "FT50"))
    if "utd24" in listed or name in _UTD24:
        out.append((1, "UTD24"))
    if name in _AIS:
        out.append((1, "AIS-11"))
    for lst in (baskets or {}).get(source.get("id") or "", []):
        out.append((1, {"AIS basket": "AIS-11"}.get(lst, lst)))
    for code in sorted(listed):
        if code in LISTED_IN and LISTED_IN[code][0] > 1:
            out.append(LISTED_IN[code])
    if source.get("is_core") and "cwts-core" not in listed:
        out.append((3, "Core"))
    if source.get("is_in_doaj"):
        out.append((3, "DOAJ"))
    for issn in source.get("issn") or []:
        q = (user_lists or {}).get((_issn_key(issn), "sjr"))
        if q and ("sjr", q) in USER_LIST_TIER:
            out.append(USER_LIST_TIER[("sjr", q)])
            break
    if source.get("q_est") in EST_TIER:
        out.append(EST_TIER[source["q_est"]])
    seen, uniq = set(), []
    for tier, badge in sorted(out, key=lambda x: x[0]):
        if badge not in seen:
            seen.add(badge)
            uniq.append((tier, badge))
    return uniq


def tier_of(source: Dict, user_lists: Optional[Dict] = None,
            baskets: Optional[Dict[str, List[str]]] = None) -> Dict:
    """{"tier": 1 | 2 | 3 | 0, "badge": the winning badge or "", "signals": [badges]}. Highest tier wins."""
    sig = signals(source, user_lists, baskets)
    if not sig:
        return {"tier": 0, "badge": "", "signals": []}
    return {"tier": sig[0][0], "badge": sig[0][1], "signals": [b for _, b in sig]}


def passes(tier: int, min_tier: int) -> bool:
    """min_tier 0 = all; else tier must be 1..min_tier (unranked 0 fails)."""
    return True if not min_tier else (tier != 0 and tier <= min_tier)
