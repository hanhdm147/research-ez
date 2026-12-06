"""Research EZ Scout tables: search runs (the Search & Screening Log), the shortlist (kept papers with
the user's curiosity note), reader fields (Motivation / RQ / hypotheses / limitations / future research,
each with a PDF page and a quote check) and Gap Framing cards. No UI text.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional

import core.db as db

READER_FIELDS = ("motivation", "rq", "method", "hypothesis", "limitation", "future")
GAP_FIELDS = ("limitation", "future")
RESULTS = ("supported", "not_supported", "partial", "unclear")
VERIFY = ("verified", "page_fixed", "repaired", "likely", "paraphrased", "edited")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def ensure_tables(conn=None) -> None:
    own = conn is None
    conn = conn or db.get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS scout_runs (
        run_id TEXT PRIMARY KEY, thread_id TEXT, topic TEXT, queries TEXT, year_from INTEGER, year_to INTEGER,
        min_tier INTEGER, n_returned INTEGER, n_unique INTEGER, n_after_tier INTEGER, n_shown INTEGER,
        n_kept INTEGER, n_snow_found INTEGER, n_snow_shown INTEGER, n_snow_kept INTEGER, calls INTEGER,
        cost_usd REAL, llm_used TEXT, log TEXT, status TEXT, created_at TEXT, finished_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist (
        item_id TEXT PRIMARY KEY, run_id TEXT, origin TEXT, doi TEXT, title TEXT, authors TEXT,
        first_author TEXT, year INTEGER, journal TEXT, volume TEXT, issue TEXT, pages TEXT,
        tier INTEGER, tier_badges TEXT, badges TEXT, cited_by_count INTEGER, score REAL, abstract TEXT,
        abstract_source TEXT, motivation_draft TEXT, rq_draft TEXT, why_keep TEXT, curiosity TEXT,
        oa_pdf_url TEXT, citekey TEXT, starred INTEGER DEFAULT 0, removed INTEGER DEFAULT 0,
        read_at TEXT, read_model TEXT, read_pages TEXT, added_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS reader_fields (
        item_id TEXT NOT NULL, field TEXT NOT NULL, idx INTEGER NOT NULL, text TEXT, label TEXT, result TEXT,
        page INTEGER, quote TEXT, verify TEXT, verified_page INTEGER, edited INTEGER DEFAULT 0,
        PRIMARY KEY (item_id, field, idx))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS framing_cards (
        card_id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, quotes TEXT, known TEXT, known_source TEXT,
        rq_scope TEXT, contribution TEXT, created_at TEXT, updated_at TEXT)""")
    conn.execute("CREATE TABLE IF NOT EXISTS scout_prefs (key TEXT PRIMARY KEY, value TEXT)")
    # one-line drafts made after the review opened ("Draft the next 15", UX review 04/12)
    conn.execute("CREATE TABLE IF NOT EXISTS scout_drafts (run_id TEXT, item_id TEXT, motivation TEXT, rq TEXT, "
                 "PRIMARY KEY (run_id, item_id))")
    # cache of AI reads (04/12 stability review): one row per (pdf_sha256, prompt_version, model_id);
    # a paper read before is loaded from here, the AI is asked again only on an explicit "Re-extract"
    conn.execute("""CREATE TABLE IF NOT EXISTS reader_cache (
        pdf_sha256 TEXT NOT NULL, prompt_version TEXT NOT NULL, model_id TEXT NOT NULL, fields TEXT,
        pages_sent TEXT, created_at TEXT, PRIMARY KEY (pdf_sha256, prompt_version, model_id))""")
    # FB-64 reading streak: one row per (paper, status, day) when a paper is marked Skimmed / Read
    conn.execute("CREATE TABLE IF NOT EXISTS read_log (item_id TEXT NOT NULL, status TEXT NOT NULL, day TEXT NOT NULL, "
                 "PRIMARY KEY (item_id, status, day))")
    have_rf = {r[1] for r in conn.execute("PRAGMA table_info(reader_fields)")}
    for col in ("x", "y", "model_id"):      # hypothesis X / Y (lookup), the model that wrote the field
        if col not in have_rf:
            conn.execute(f"ALTER TABLE reader_fields ADD COLUMN {col} TEXT")
    have_runs = {r[1] for r in conn.execute("PRAGMA table_info(scout_runs)")}
    if "idea" not in have_runs:   # FB-95: the user's idea
        conn.execute("ALTER TABLE scout_runs ADD COLUMN idea TEXT")
    if "anchor" not in have_runs:  # FB-97 / FB-100: the run's subject, the keywords of its history name
        conn.execute("ALTER TABLE scout_runs ADD COLUMN anchor TEXT")
    # FB-108 / UX-3: Motivation + Abstract translated from English (one row per paper and UI language)
    conn.execute("CREATE TABLE IF NOT EXISTS scout_translations (item_id TEXT NOT NULL, lang TEXT NOT NULL, "
                 "motivation TEXT, rq TEXT, abstract TEXT, created_at TEXT, PRIMARY KEY (item_id, lang))")
    have_tr = {r[1] for r in conn.execute("PRAGMA table_info(scout_translations)")}
    if "abstract" not in have_tr:   # safe migration for DBs created before UX-3
        conn.execute("ALTER TABLE scout_translations ADD COLUMN abstract TEXT")
    # UX-3 (Item 8): papers explicitly discarded during review / history review (per run)
    conn.execute("CREATE TABLE IF NOT EXISTS scout_discarded (run_id TEXT NOT NULL, item_id TEXT NOT NULL, "
                 "created_at TEXT, PRIMARY KEY (run_id, item_id))")
    have = {r[1] for r in conn.execute("PRAGMA table_info(shortlist)")}
    for col, typ in (("read_status", "TEXT"), ("note", "TEXT")):   # reader: Unread / Skimmed / Read + margin note
        if col not in have:
            conn.execute(f"ALTER TABLE shortlist ADD COLUMN {col} {typ}")
    conn.commit()
    if own:
        conn.close()


def _rows(sql: str, params: Iterable = ()) -> List[Dict]:
    ensure_tables()
    conn = db.get_connection()
    conn.row_factory = lambda c, r: {d[0]: v for d, v in zip(c.description, r)}
    out = conn.execute(sql, tuple(params)).fetchall()
    conn.close()
    return out


def _exec(sql: str, params: Iterable = ()) -> None:
    ensure_tables()
    conn = db.get_connection()
    conn.execute(sql, tuple(params))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------ runs (Search & Screening Log)
def start_run(run_id: str, thread_id: str, topic: str, year_from, year_to, min_tier: int, idea: str = "") -> None:
    _exec("INSERT OR REPLACE INTO scout_runs (run_id, thread_id, topic, year_from, year_to, min_tier, status, "
          "created_at, log, idea) VALUES (?, ?, ?, ?, ?, ?, 'running', ?, '[]', ?)",
          (run_id, thread_id, topic, year_from, year_to, min_tier, _now(), idea or topic))


def update_run(run_id: str, **fields) -> None:
    if not fields:
        return
    for k in ("queries", "log"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k], ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in fields)
    _exec(f"UPDATE scout_runs SET {sets} WHERE run_id = ?", list(fields.values()) + [run_id])


def get_run(run_id: str) -> Optional[Dict]:
    rows = _rows("SELECT * FROM scout_runs WHERE run_id = ?", (run_id,))
    return _decode_run(rows[0]) if rows else None


def list_runs() -> List[Dict]:
    return [_decode_run(r) for r in _rows("SELECT * FROM scout_runs ORDER BY created_at DESC")]


def _decode_run(r: Dict) -> Dict:
    for k in ("queries", "log"):
        try:
            r[k] = json.loads(r.get(k) or "[]")
        except ValueError:
            r[k] = []
    return r


def screening_log() -> Dict:
    """Totals over every finished run, for the compact PRISMA-style summary."""
    runs = [r for r in list_runs() if r.get("status") == "done"]
    keys = ("n_returned", "n_unique", "n_after_tier", "n_shown", "n_kept", "n_snow_found", "n_snow_shown",
            "n_snow_kept")
    tot = {k: sum(int(r.get(k) or 0) for r in runs) for k in keys}
    items = list_shortlist()
    tot["n_shortlist"] = len(items)
    tot["n_with_pdf"] = sum(1 for i in items if i.get("citekey"))
    tot["n_read"] = sum(1 for i in items if i.get("read_at"))
    tot["n_key"] = sum(1 for i in items if i.get("starred"))
    tot["runs"] = runs
    return tot


# ------------------------------------------------------------------ preferences (local DB, git-ignored)
def get_pref(key: str, default: str = "") -> str:
    rows = _rows("SELECT value FROM scout_prefs WHERE key = ?", (key,))
    return rows[0]["value"] if rows else default


def set_pref(key: str, value: str) -> None:
    _exec("INSERT OR REPLACE INTO scout_prefs VALUES (?, ?)", (key, value or ""))


# ------------------------------------------------------------------ shortlist
SHORT_COLS = ("item_id", "run_id", "origin", "doi", "title", "authors", "first_author", "year", "journal", "volume",
              "issue", "pages", "tier", "tier_badges", "badges", "cited_by_count", "score", "abstract",
              "abstract_source", "motivation_draft", "rq_draft", "why_keep", "curiosity", "oa_pdf_url", "added_at")


def save_drafts(run_id: str, drafts: Dict[str, Dict]) -> None:
    """{item_id: {motivation, rq}} drafted after the review opened."""
    ensure_tables()
    conn = db.get_connection()
    for iid, d in drafts.items():
        conn.execute("INSERT OR REPLACE INTO scout_drafts (run_id, item_id, motivation, rq) VALUES (?, ?, ?, ?)",
                     (run_id, iid, d.get("motivation") or "", d.get("rq") or ""))
    conn.commit()
    conn.close()


def get_drafts(run_id: str) -> Dict[str, Dict]:
    ensure_tables()
    conn = db.get_connection()
    rows = conn.execute("SELECT item_id, motivation, rq FROM scout_drafts WHERE run_id = ?", (run_id,)).fetchall()
    conn.close()
    return {r[0]: {"motivation": r[1], "rq": r[2]} for r in rows}


def with_drafts(run_id: str, rows: List[Dict]) -> List[Dict]:
    """Rows with the later drafts filled in where the row has none."""
    extra = get_drafts(run_id)
    out = []
    for r in rows:
        d = extra.get(r.get("openalex_id")) or {}
        out.append(dict(r, motivation=r.get("motivation") or d.get("motivation") or "",
                        rq=r.get("rq") or d.get("rq") or ""))
    return out


def save_kept(run_id: str, rows: List[Dict], decisions: Dict[str, Dict]) -> int:
    """Insert or update the kept rows (decisions: {item_id: {curiosity, why_keep}}); a paper kept
    again later keeps the user's earlier note unless a new one is given."""
    ensure_tables()
    conn = db.get_connection()
    n = 0
    for r in rows:
        iid = r.get("openalex_id")
        if iid not in decisions:
            continue
        d = decisions[iid] or {}
        vals = {"item_id": iid, "run_id": run_id, "origin": r.get("origin") or "search", "doi": r.get("doi") or "",
                "title": r.get("title") or "", "authors": r.get("authors") or "",
                "first_author": r.get("first_author") or "", "year": r.get("year"), "journal": r.get("journal") or "",
                "volume": r.get("volume") or "", "issue": r.get("issue") or "", "pages": r.get("pages") or "",
                "tier": r.get("tier_tier", 0), "tier_badges": json.dumps(r.get("tier_signals") or []),
                "badges": json.dumps(r.get("badges") or []), "cited_by_count": r.get("cited_by_count") or 0,
                "score": r.get("score"), "abstract": r.get("abstract") or "",
                "abstract_source": r.get("abstract_source") or "", "motivation_draft": r.get("motivation") or "",
                "rq_draft": r.get("rq") or "", "why_keep": (d.get("why_keep") or "").strip(),
                "curiosity": (d.get("curiosity") or "").strip(), "oa_pdf_url": r.get("oa_pdf_url") or "",
                "added_at": _now()}
        old = conn.execute("SELECT curiosity, why_keep FROM shortlist WHERE item_id = ?", (iid,)).fetchone()
        if old:
            vals["curiosity"] = vals["curiosity"] or old[0] or ""
            vals["why_keep"] = vals["why_keep"] or old[1] or ""
            sets = ", ".join(f"{k} = ?" for k in SHORT_COLS if k not in ("item_id", "added_at"))
            conn.execute(f"UPDATE shortlist SET {sets}, removed = 0 WHERE item_id = ?",
                         [vals[k] for k in SHORT_COLS if k not in ("item_id", "added_at")] + [iid])
        else:
            conn.execute(f"INSERT INTO shortlist ({', '.join(SHORT_COLS)}) VALUES ({', '.join('?' * len(SHORT_COLS))})",
                         [vals[k] for k in SHORT_COLS])
        n += 1
    conn.commit()
    conn.close()
    return n


def list_shortlist(include_removed: bool = False) -> List[Dict]:
    sql = "SELECT * FROM shortlist" + ("" if include_removed else " WHERE removed = 0")
    out = _rows(sql + " ORDER BY starred DESC, tier = 0, tier, score DESC")
    for r in out:
        for k in ("tier_badges", "badges", "read_pages"):
            try:
                r[k] = json.loads(r.get(k) or "[]")
            except ValueError:
                r[k] = []
    return out


def get_item(item_id: str) -> Optional[Dict]:
    return next((r for r in list_shortlist(True) if r["item_id"] == item_id), None)


def set_item(item_id: str, **fields) -> None:
    allowed = {"curiosity", "why_keep", "starred", "removed", "citekey", "read_at", "read_model", "read_pages",
               "read_status", "note"}
    fields = {k: (json.dumps(v) if k == "read_pages" and not isinstance(v, str) else v)
              for k, v in fields.items() if k in allowed}
    if fields:
        _exec(f"UPDATE shortlist SET {', '.join(f'{k} = ?' for k in fields)} WHERE item_id = ?",
              list(fields.values()) + [item_id])
    if fields.get("read_status") in STREAK_STATUSES:
        log_read(item_id, fields["read_status"])


# ------------------------------------------------------------------ reading progress (FB-64)
STREAK_STATUSES = ("skimmed", "read")


def log_read(item_id: str, status: str, day: Optional[date] = None) -> None:
    _exec("INSERT OR IGNORE INTO read_log (item_id, status, day) VALUES (?, ?, ?)",
          (item_id, status, (day or date.today()).isoformat()))


def streak_days(days: Iterable[str], today: Optional[date] = None) -> int:
    """Consecutive days with at least one Skimmed / Read mark, ending today, or yesterday when nothing
    was marked yet today (the streak does not drop before the first read of the day)."""
    have = set(days)
    cur = today or date.today()
    if cur.isoformat() not in have:
        cur -= timedelta(days=1)
    n = 0
    while cur.isoformat() in have:
        n += 1
        cur -= timedelta(days=1)
    return n


def reading_progress(today: Optional[date] = None) -> Dict[str, int]:
    """{n_total, n_read (status Read), n_skimmed, n_ai (reader fields extracted, = screening_log n_read),
    streak_days} over the current shortlist. The UI shows no streak since 05/12; read_log is kept as history."""
    items = list_shortlist()
    days = [r["day"] for r in _rows("SELECT DISTINCT day FROM read_log")]
    return {"n_total": len(items), "n_read": sum(1 for i in items if i.get("read_status") == "read"),
            "n_skimmed": sum(1 for i in items if i.get("read_status") == "skimmed"),
            "n_ai": sum(1 for i in items if i.get("read_at")),
            "streak_days": streak_days(days, today)}


def known_ids() -> set:
    return {r["item_id"] for r in _rows("SELECT item_id FROM shortlist")}


def make_citekey(item: Dict, taken: Iterable[str]) -> str:
    base = re.sub(r"[^A-Za-z]", "", (item.get("first_author") or "Paper").split()[-1]) or "Paper"
    base = f"{base[:1].upper()}{base[1:]}_{item.get('year') or 'nd'}"
    taken = set(taken)
    key, n = base, 1
    while key in taken:
        key = f"{base}{chr(ord('a') + n)}"
        n += 1
    return key


# ------------------------------------------------------------------ reader fields
def cache_get(sha: str, prompt_version: str) -> Optional[Dict]:
    """The newest cached read of a PDF for a prompt version: {fields, pages_sent, model_id} or None."""
    if not sha:
        return None
    rows = _rows("SELECT * FROM reader_cache WHERE pdf_sha256 = ? AND prompt_version = ? ORDER BY created_at DESC",
                 (sha, prompt_version))
    if not rows:
        return None
    r = rows[0]
    return {"fields": json.loads(r["fields"] or "[]"), "pages_sent": json.loads(r["pages_sent"] or "[]"),
            "model_id": r["model_id"], "created_at": r["created_at"]}


def cache_put(sha: str, prompt_version: str, model_id: str, fields: List[Dict], pages_sent: List[int]) -> None:
    if not sha:
        return
    _exec("INSERT OR REPLACE INTO reader_cache VALUES (?, ?, ?, ?, ?, ?)",
          (sha, prompt_version, model_id or "?", json.dumps(fields, ensure_ascii=False), json.dumps(pages_sent),
           _now()))


def save_reader(item_id: str, fields: List[Dict], model_id: str = "") -> int:
    """Replace the AI-read fields of one paper (rows the user edited are kept)."""
    ensure_tables()
    conn = db.get_connection()
    edited = {(r[0], r[1]) for r in conn.execute("SELECT field, idx FROM reader_fields WHERE item_id = ? AND edited = 1",
                                                 (item_id,))}
    conn.execute("DELETE FROM reader_fields WHERE item_id = ? AND edited = 0", (item_id,))
    counters: Dict[str, int] = {}
    n = 0
    for f in fields:
        field = f["field"]
        idx = counters.get(field, 0)
        while (field, idx) in edited:
            idx += 1
        counters[field] = idx + 1
        conn.execute("INSERT OR REPLACE INTO reader_fields (item_id, field, idx, text, label, result, page, quote, "
                     "verify, verified_page, edited, x, y, model_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)",
                     (item_id, field, idx, f.get("text") or "", f.get("label") or "", f.get("result") or "",
                      f.get("page"), f.get("quote") or "", f.get("verify") or "paraphrased", f.get("verified_page"),
                      f.get("x") or "", f.get("y") or "", f.get("model_id") or model_id or ""))
        n += 1
    conn.commit()
    conn.close()
    return n


def reader_fields(item_id: Optional[str] = None, fields: Optional[Iterable[str]] = None) -> List[Dict]:
    sql, params = "SELECT * FROM reader_fields", []
    where = []
    if item_id:
        where.append("item_id = ?")
        params.append(item_id)
    if fields:
        fields = list(fields)
        where.append(f"field IN ({','.join('?' * len(fields))})")
        params += fields
    if where:
        sql += " WHERE " + " AND ".join(where)
    return _rows(sql + " ORDER BY item_id, field, idx", params)


def edit_field(item_id: str, field: str, idx: int, text: str, result: Optional[str] = None) -> None:
    sets, params = "text = ?, edited = 1", [text]
    if result is not None:
        sets += ", result = ?"
        params.append(result)
    _exec(f"UPDATE reader_fields SET {sets} WHERE item_id = ? AND field = ? AND idx = ?",
          params + [item_id, field, idx])


def add_user_field(item_id: str, field: str, text: str, page: Optional[int], quote: str = "") -> None:
    """A sentence the user picked or pasted on a page: kept as edited (survives a new AI read),
    verify = "verified" when it comes from the page text, else "paraphrased"."""
    ensure_tables()
    conn = db.get_connection()
    idx = conn.execute("SELECT COALESCE(MAX(idx), -1) + 1 FROM reader_fields WHERE item_id = ? AND field = ?",
                       (item_id, field)).fetchone()[0]
    conn.execute("INSERT INTO reader_fields (item_id, field, idx, text, label, result, page, quote, verify, "
                 "verified_page, edited) VALUES (?, ?, ?, ?, '', ?, ?, ?, ?, ?, 1)",
                 (item_id, field, idx, text, "unclear" if field == "hypothesis" else "", page, quote,
                  "verified" if quote else "paraphrased", page if quote else None))
    conn.commit()
    conn.close()


def ref(f: Dict) -> str:
    return f"{f['item_id']}|{f['field']}|{f['idx']}"


# ------------------------------------------------------------------ gap framing cards
def save_card(card: Dict) -> int:
    ensure_tables()
    conn = db.get_connection()
    vals = (card.get("title") or "", json.dumps(card.get("quotes") or []), card.get("known") or "",
            card.get("known_source") or "", card.get("rq_scope") or "", card.get("contribution") or "")
    if card.get("card_id"):
        conn.execute("UPDATE framing_cards SET title = ?, quotes = ?, known = ?, known_source = ?, rq_scope = ?, "
                     "contribution = ?, updated_at = ? WHERE card_id = ?", vals + (_now(), card["card_id"]))
        cid = card["card_id"]
    else:
        cur = conn.execute("INSERT INTO framing_cards (title, quotes, known, known_source, rq_scope, contribution, "
                           "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", vals + (_now(), _now()))
        cid = cur.lastrowid
    conn.commit()
    conn.close()
    return cid


def list_cards() -> List[Dict]:
    out = _rows("SELECT * FROM framing_cards ORDER BY card_id")
    for c in out:
        try:
            c["quotes"] = json.loads(c.get("quotes") or "[]")
        except ValueError:
            c["quotes"] = []
    return out


def delete_card(card_id: int) -> None:
    _exec("DELETE FROM framing_cards WHERE card_id = ?", (card_id,))


# ------------------------------------------------------------------ chat history (FB-100)
def run_keywords(run: Dict, n: int = 2) -> str:
    """1-2 keywords of a run for its history name (Hân 05/12): the anchor (FB-97), else the first words of the
    title. Never more than 4 words."""
    anchor = " ".join(str(run.get("anchor") or "").split())
    if anchor:
        return " ".join(anchor.split()[:4])
    return " ".join(str(run.get("topic") or "").split()[:n])


def run_when(run: Dict) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(run.get("created_at") or "")[:19])
    except ValueError:
        return None


def runs_between(start: Optional[date], end: Optional[date]) -> List[Dict]:
    """Runs made between two days (both included), newest first. None = no limit on that side."""
    out = []
    for r in list_runs():
        when = run_when(r)
        if when is None:
            continue
        if (start and when.date() < start) or (end and when.date() > end):
            continue
        out.append(r)
    return out


# ------------------------------------------------------------------ translations (FB-108 / UX-3)
def get_translation(item_id: str, lang: str) -> Optional[Dict]:
    ensure_tables()
    rows = _rows("SELECT motivation, rq, abstract FROM scout_translations WHERE item_id = ? AND lang = ?", (item_id, lang))
    return rows[0] if rows else None


def save_translation(item_id: str, lang: str, motivation: str, abstract: str = "", rq: str = "") -> None:
    ensure_tables()
    _exec("INSERT OR REPLACE INTO scout_translations (item_id, lang, motivation, rq, abstract, created_at) "
          "VALUES (?, ?, ?, ?, ?, ?)",
          (item_id, lang, motivation or "", rq or "", abstract or "", _now()))


# ------------------------------------------------------------------ discarded papers per run (UX-3, Item 8)
def list_discarded(run_id: str) -> set:
    if not run_id:
        return set()
    return {r["item_id"] for r in _rows("SELECT item_id FROM scout_discarded WHERE run_id = ?", (run_id,))}


def set_discarded(run_id: str, item_id: str, discarded: bool) -> None:
    if not run_id or not item_id:
        return
    if discarded:
        _exec("INSERT OR REPLACE INTO scout_discarded (run_id, item_id, created_at) VALUES (?, ?, ?)",
              (run_id, item_id, _now()))
    else:
        _exec("DELETE FROM scout_discarded WHERE run_id = ? AND item_id = ?", (run_id, item_id))


def save_discarded(run_id: str, item_ids: Iterable[str]) -> int:
    """Persist a set of discarded paper IDs for a run (used on Save from pending review)."""
    if not run_id:
        return 0
    ensure_tables()
    conn = db.get_connection()
    n = 0
    now = _now()
    for iid in item_ids or ():
        if iid:
            conn.execute("INSERT OR REPLACE INTO scout_discarded (run_id, item_id, created_at) VALUES (?, ?, ?)",
                         (run_id, iid, now))
            n += 1
    conn.commit()
    conn.close()
    return n
