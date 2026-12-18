# core/screening.py
"""Shortlist item 8: screen candidate papers and draw the PRISMA 2020 flow diagram from the data.

The user decides, for every record found by a search, whether it goes on to the next stage,
and every exclusion carries a recorded reason. The PRISMA 2020 counts are then computed from
those decisions (never typed by hand), and the flow diagram is drawn from the counts.

Stages (PRISMA 2020 flow diagram for new systematic reviews that searched databases,
registers and other sources; Page et al., BMJ 2021;372:n71):

    Identification   records found by a search ("database" / "register" column) or by other
                     methods such as citation searching ("other" column); duplicates and
                     records removed for other reasons leave before screening
    Screening        title/abstract screening ("title_abstract")  -> records excluded
                     retrieval of the full text ("retrieval")      -> reports not retrieved
                     full-text eligibility ("full_text")           -> reports excluded, by reason
    Included         studies included in review / reports of included studies

Records from other methods skip "Records screened" in the official diagram: they go straight
to "Reports sought for retrieval". A title/abstract decision on such a record is still allowed
(useful for a long snowballing list); an excluded one is counted as "not sought".

Storage: three NEW tables (screening_records, screening_decisions); no existing table or column
is changed. Each public function creates them if needed, so ui/classic_tools.py needs no init change.
Decisions are never overwritten: a new decision is a new row and the latest one per
(record, stage) counts, so the full history stays as an audit trail.

No UI text here: progress goes out as emit codes, errors as ScreeningError(code, **params),
and the diagram's words come from LABELS (English, the official PRISMA wording) or from a
labels dict that ui/classic_tools.py passes in the user's language (see ui/screening_text.py).
"""

import csv
import io
import re
import sqlite3
import unicodedata
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from core import db
from core.openalex import normalize_doi, short_id

StatusFn = Optional[Callable[[str, dict], None]]

SOURCE_TYPES = ("database", "register", "other")
STAGES = ("title_abstract", "retrieval", "full_text")
DECISIONS = {
    "title_abstract": ("include", "exclude", "maybe"),
    "retrieval": ("retrieved", "not_retrieved"),
    "full_text": ("include", "exclude", "maybe"),
}
# Exclusion reasons (codes; ui/classic_tools.py shows them as reason_<code>). "other" needs a free-text reason.
EXCLUDE_REASONS = ("off_topic", "not_empirical", "wrong_population", "wrong_design", "wrong_outcome",
                   "wrong_publication_type", "language", "duplicate_publication", "other")
NOT_RETRIEVED_REASONS = ("paywall", "not_found", "other")
REMOVED_REASONS = ("automation", "other")   # "Records marked as ineligible by automation tools" / "other reasons"

# Source names used by import_candidates(); any other text is allowed in add_records().
SOURCE_OPENALEX = "openalex"
SOURCE_CITATIONS = "citation_searching"
CITATION_DIRECTIONS = {"backward", "forward", "both"}

# Event codes sent with emit() (ui/classic_tools.py translates "ev_<code>").
EVENT_CODES = {
    "screen_imported": ("added", "duplicates", "skipped", "no_id"),
    "screen_decided": ("record_id", "stage", "decision"),
    "screen_auto_retrieved": ("n",),
}
# Error codes of ScreeningError (ui/classic_tools.py translates "err_<code>").
ERROR_CODES = ("screen_unknown_record", "screen_bad_stage", "screen_bad_decision", "screen_reason_required",
               "screen_reason_unknown", "screen_reason_text_required", "screen_order", "screen_inactive",
               "screen_bad_source_type", "screen_bad_removed_reason", "screen_self_duplicate")


class ScreeningError(ValueError):
    """A refused action. `code` is one of ERROR_CODES; `params` fill the translated message."""

    def __init__(self, code: str, **params):
        super().__init__(f"{code} {params}" if params else code)
        self.code = code
        self.params = params


def _emit(on_status: StatusFn, code: str, **params) -> None:
    if on_status:
        on_status(code, params)


# ============================================================ tables
def ensure_tables(conn: Optional[sqlite3.Connection] = None) -> None:
    """Create the screening tables if they do not exist yet. Existing tables are not touched."""
    own = conn is None
    conn = conn or db.get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS screening_records (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                match_key     TEXT NOT NULL,
                openalex_id   TEXT,
                doi           TEXT,
                title         TEXT,
                year          INTEGER,
                journal       TEXT,
                abstract      TEXT,
                source_type   TEXT NOT NULL,
                source_name   TEXT NOT NULL,
                query         TEXT NOT NULL DEFAULT '',
                duplicate_of  INTEGER,
                removed_reason TEXT,
                removed_note  TEXT,
                study_id      TEXT,
                identified_at TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE (source_name, query, match_key)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS screening_decisions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id   INTEGER NOT NULL REFERENCES screening_records(id) ON DELETE CASCADE,
                stage       TEXT NOT NULL,
                decision    TEXT NOT NULL,
                reason_code TEXT,
                reason_text TEXT,
                reviewer    TEXT,
                decided_at  TEXT DEFAULT (datetime('now', 'localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_screening_decisions_record "
                     "ON screening_decisions (record_id, stage)")
        conn.commit()
    finally:
        if own:
            conn.close()


def _connect() -> sqlite3.Connection:
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    ensure_tables(conn)
    return conn


# ============================================================ identification
def normalize_title(title: Optional[str]) -> str:
    """'The Effect of AI-Advice: A Study.' -> 'the effect of ai advice a study'."""
    t = re.sub(r"[^\w]+", " ", (title or "").lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip()


MIN_TITLE_MATCH = 30   # a title shorter than this (normalized) is never matched on its own


def _keys(row: Dict) -> Tuple[Optional[str], Optional[str], str, Optional[int]]:
    doi = normalize_doi(row.get("doi") or "")
    oa = short_id(row.get("openalex_id")) if row.get("openalex_id") else None
    year = row.get("year")
    try:
        year = int(year) if year not in (None, "") else None
    except (TypeError, ValueError):
        year = None
    return doi, oa, normalize_title(row.get("title")), year


def _match_key(doi, oa, title_norm, year) -> Optional[str]:
    if doi:
        return f"doi:{doi}"
    if oa:
        return f"openalex:{oa}"
    if title_norm:
        return f"title:{title_norm}|{year or ''}"
    return None


def _find_matches(conn, doi, oa, title_norm, year) -> List[sqlite3.Row]:
    """Earlier records that are the same work: same DOI, same OpenAlex ID, or same title
    (and same year when both years are known). Oldest first."""
    found = {}
    if doi:
        for r in conn.execute("SELECT * FROM screening_records WHERE doi = ?", (doi,)):
            found[r["id"]] = r
    if oa:
        for r in conn.execute("SELECT * FROM screening_records WHERE openalex_id = ?", (oa,)):
            found[r["id"]] = r
    if len(title_norm) >= MIN_TITLE_MATCH:
        for r in conn.execute("SELECT * FROM screening_records WHERE title IS NOT NULL"):
            if r["id"] in found or normalize_title(r["title"]) != title_norm:
                continue
            if year and r["year"] and int(r["year"]) != year:
                continue
            # two different DOIs are two different works, even with the same title
            if doi and r["doi"] and r["doi"] != doi:
                continue
            found[r["id"]] = r
    return [found[k] for k in sorted(found)]


def add_records(rows: Iterable[Dict], source_type: str, source_name: str, query: str = "",
                on_status: StatusFn = None) -> Dict[str, int]:
    """Record what one search returned (PRISMA "Records identified from ...").

    rows: dicts with any of openalex_id, doi, title, year, journal, abstract (the shape of
    core.openalex.to_candidate, db.list_candidates and the keyword-search results).
    source_type: "database", "register" or "other"; source_name: e.g. "openalex",
    "citation_searching", "Scopus"; query: the search string or seed DOI.

    Every row is kept, so the identified count is honest; a row that is the same work as an
    earlier record from another search is stored with duplicate_of set (PRISMA "Duplicate
    records removed"). Running the same search again adds nothing (counted as skipped).
    Returns {"added", "duplicates", "skipped", "no_id"}; "added" includes the duplicates.
    """
    if source_type not in SOURCE_TYPES:
        raise ScreeningError("screen_bad_source_type", source_type=source_type)
    source_name = (source_name or "").strip() or "unknown"
    query = (query or "").strip()
    out = {"added": 0, "duplicates": 0, "skipped": 0, "no_id": 0}
    conn = _connect()
    try:
        for row in rows:
            doi, oa, title_norm, year = _keys(row)
            key = _match_key(doi, oa, title_norm, year)
            if key is None:
                out["no_id"] += 1
                continue
            matches = _find_matches(conn, doi, oa, title_norm, year)
            if any(m["source_name"] == source_name and m["query"] == query for m in matches):
                out["skipped"] += 1          # this search was already recorded
                continue
            original = next((m for m in matches if m["duplicate_of"] is None), None)
            dup_of = original["id"] if original is not None else (matches[0]["id"] if matches else None)
            conn.execute(
                "INSERT INTO screening_records (match_key, openalex_id, doi, title, year, journal, abstract, "
                "source_type, source_name, query, duplicate_of) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, oa, doi, row.get("title") or None, year, row.get("journal") or None,
                 row.get("abstract") or None, source_type, source_name, query, dup_of))
            out["added"] += 1
            if dup_of is not None:
                out["duplicates"] += 1
        conn.commit()
    finally:
        conn.close()
    _emit(on_status, "screen_imported", **out)
    return out


def import_candidates(rows: Optional[List[Dict]] = None, on_status: StatusFn = None) -> Dict[str, int]:
    """Bring the reading list (candidates table, or rows given) into screening.

    A row whose direction is backward / forward / both came from citation snowballing
    (PRISMA "other methods: citation searching", query = its seed DOI). Any other row
    (for example a keyword search, direction "keyword" or empty) counts as a database search
    in OpenAlex, query = row["query"] if present.
    """
    rows = db.list_candidates() if rows is None else rows
    groups: Dict[Tuple[str, str, str], List[Dict]] = {}
    for r in rows:
        if (r.get("direction") or "").lower() in CITATION_DIRECTIONS:
            k = ("other", SOURCE_CITATIONS, r.get("seed_doi") or r.get("query") or "")
        else:
            k = ("database", r.get("source_name") or SOURCE_OPENALEX, r.get("query") or r.get("seed_doi") or "")
        groups.setdefault(k, []).append(r)
    total = {"added": 0, "duplicates": 0, "skipped": 0, "no_id": 0}
    for (stype, sname, query), group in groups.items():
        part = add_records(group, stype, sname, query)
        for k in total:
            total[k] += part[k]
    _emit(on_status, "screen_imported", **total)
    return total


def _record(conn, record_id: int) -> sqlite3.Row:
    r = conn.execute("SELECT * FROM screening_records WHERE id = ?", (record_id,)).fetchone()
    if r is None:
        raise ScreeningError("screen_unknown_record", record_id=record_id)
    return r


def mark_removed(record_id: int, reason: str, note: str = "") -> None:
    """Remove a record before screening: reason "automation" (marked ineligible by an
    automation tool) or "other". reason=None puts it back."""
    if reason is not None and reason not in REMOVED_REASONS:
        raise ScreeningError("screen_bad_removed_reason", reason=reason)
    conn = _connect()
    try:
        _record(conn, record_id)
        conn.execute("UPDATE screening_records SET removed_reason = ?, removed_note = ? WHERE id = ?",
                     (reason, (note or None) if reason else None, record_id))
        conn.commit()
    finally:
        conn.close()


def mark_duplicate(record_id: int, duplicate_of: Optional[int]) -> None:
    """Mark a duplicate that the automatic match missed (or None to undo)."""
    if duplicate_of == record_id:
        raise ScreeningError("screen_self_duplicate", record_id=record_id)
    conn = _connect()
    try:
        _record(conn, record_id)
        if duplicate_of is not None:
            _record(conn, duplicate_of)
        conn.execute("UPDATE screening_records SET duplicate_of = ? WHERE id = ?", (duplicate_of, record_id))
        conn.commit()
    finally:
        conn.close()


def set_study(record_id: int, study_id: Optional[str]) -> None:
    """Link several reports (e.g. a conference paper and its journal version) to one study,
    so "Studies included" can be smaller than "Reports of included studies"."""
    conn = _connect()
    try:
        _record(conn, record_id)
        conn.execute("UPDATE screening_records SET study_id = ? WHERE id = ?",
                     ((study_id or "").strip() or None, record_id))
        conn.commit()
    finally:
        conn.close()


# ============================================================ decisions
def _latest(conn, record_id: int) -> Dict[str, sqlite3.Row]:
    out = {}
    for d in conn.execute("SELECT * FROM screening_decisions WHERE record_id = ? ORDER BY id", (record_id,)):
        out[d["stage"]] = d
    return out


def _status(rec, latest: Dict) -> str:
    """Where a record is now, following the chain of stages (a later decision only counts
    while every earlier stage lets the record through)."""
    if rec["duplicate_of"] is not None:
        return "duplicate"
    if rec["removed_reason"] == "automation":
        return "removed_automation"
    if rec["removed_reason"]:
        return "removed_other"
    ta = latest.get("title_abstract")
    ta = ta["decision"] if ta is not None else None
    ret = latest.get("retrieval")
    ret = ret["decision"] if ret is not None else None
    if rec["source_type"] == "other":
        if ta == "exclude":
            return "not_sought"
        if ta != "include" and ret is None:
            return "awaiting_title_abstract"
    else:
        if ta == "exclude":
            return "excluded_title_abstract"
        if ta != "include":
            return "awaiting_title_abstract"
    if ret is None:
        return "awaiting_retrieval"
    if ret == "not_retrieved":
        return "not_retrieved"
    ft = latest.get("full_text")
    ft = ft["decision"] if ft is not None else None
    if ft == "exclude":
        return "excluded_full_text"
    if ft == "include":
        return "included"
    return "awaiting_full_text"


def decide(record_id: int, stage: str, decision: str, reason_code: Optional[str] = None,
           reason_text: str = "", reviewer: str = "", on_status: StatusFn = None) -> str:
    """Record one decision and return the record's new status.

    Rules: an exclusion (title/abstract or full text) needs a reason code from EXCLUDE_REASONS;
    reason "other" needs reason_text. "not_retrieved" takes an optional reason from
    NOT_RETRIEVED_REASONS. A stage can only be decided once the earlier stages let the record
    through (database records: title/abstract include before retrieval; every record: retrieved
    before full text). Duplicates and removed records cannot be screened.
    """
    if stage not in STAGES:
        raise ScreeningError("screen_bad_stage", stage=stage)
    if decision not in DECISIONS[stage]:
        raise ScreeningError("screen_bad_decision", stage=stage, decision=decision)
    reason_code = (reason_code or "").strip() or None
    reason_text = (reason_text or "").strip()
    if decision == "exclude":
        if not reason_code:
            raise ScreeningError("screen_reason_required", stage=stage)
        if reason_code not in EXCLUDE_REASONS:
            raise ScreeningError("screen_reason_unknown", reason=reason_code)
    elif decision == "not_retrieved":
        if reason_code and reason_code not in NOT_RETRIEVED_REASONS:
            raise ScreeningError("screen_reason_unknown", reason=reason_code)
    elif reason_code not in (None, "in_library"):
        reason_code = None                     # include / maybe / retrieved carry no reason code
    if reason_code == "other" and not reason_text:
        raise ScreeningError("screen_reason_text_required", stage=stage)

    conn = _connect()
    try:
        rec = _record(conn, record_id)
        status = _status(rec, _latest(conn, record_id))
        if status in ("duplicate", "removed_automation", "removed_other"):
            raise ScreeningError("screen_inactive", record_id=record_id, status=status)
        if stage == "retrieval" and status in ("awaiting_title_abstract", "excluded_title_abstract", "not_sought"):
            if rec["source_type"] != "other" or status == "not_sought":
                raise ScreeningError("screen_order", record_id=record_id, stage=stage, status=status)
        if stage == "full_text" and status not in ("awaiting_full_text", "excluded_full_text", "included"):
            raise ScreeningError("screen_order", record_id=record_id, stage=stage, status=status)
        conn.execute("INSERT INTO screening_decisions (record_id, stage, decision, reason_code, reason_text, "
                     "reviewer) VALUES (?, ?, ?, ?, ?, ?)",
                     (record_id, stage, decision, reason_code, reason_text or None, (reviewer or "").strip() or None))
        conn.commit()
        new_status = _status(rec, _latest(conn, record_id))
    finally:
        conn.close()
    _emit(on_status, "screen_decided", record_id=record_id, stage=stage, decision=decision)
    return new_status


def sync_retrieval_from_library(reviewer: str = "auto", on_status: StatusFn = None) -> int:
    """Records waiting for retrieval whose DOI is already in the library (the PDF was uploaded)
    are marked "retrieved" (reason_code "in_library"). Returns how many were marked."""
    lib = db.library_dois()
    marked = 0
    for r in list_records():
        if r["status"] == "awaiting_retrieval" and r["doi"] and r["doi"].lower() in lib:
            decide(r["id"], "retrieval", "retrieved", reason_code="in_library", reviewer=reviewer)
            marked += 1
    _emit(on_status, "screen_auto_retrieved", n=marked)
    return marked


# ============================================================ reading
QUEUE_STATUS = {
    "title_abstract": "awaiting_title_abstract",
    "retrieval": "awaiting_retrieval",
    "full_text": "awaiting_full_text",
}


def list_records(status: Optional[str] = None) -> List[Dict]:
    """Every record with its status and latest decision per stage (keys ta_*, retrieval_*,
    ft_* for decision / reason_code / reason_text), plus in_library. Oldest first."""
    conn = _connect()
    try:
        recs = list(conn.execute("SELECT * FROM screening_records ORDER BY id"))
        decs: Dict[int, Dict[str, sqlite3.Row]] = {}
        for d in conn.execute("SELECT * FROM screening_decisions ORDER BY id"):
            decs.setdefault(d["record_id"], {})[d["stage"]] = d
        lib = db.library_dois(conn)
    finally:
        conn.close()
    out = []
    for rec in recs:
        latest = decs.get(rec["id"], {})
        row = dict(rec)
        row["status"] = _status(rec, latest)
        row["in_library"] = bool(rec["doi"]) and rec["doi"].lower() in lib
        for stage, prefix in (("title_abstract", "ta"), ("retrieval", "retrieval"), ("full_text", "ft")):
            d = latest.get(stage)
            row[f"{prefix}_decision"] = d["decision"] if d is not None else None
            row[f"{prefix}_reason_code"] = d["reason_code"] if d is not None else None
            row[f"{prefix}_reason_text"] = d["reason_text"] if d is not None else None
        if status is None or row["status"] == status:
            out.append(row)
    return out


def queue(stage: str) -> List[Dict]:
    """Records waiting for a decision at this stage."""
    if stage not in QUEUE_STATUS:
        raise ScreeningError("screen_bad_stage", stage=stage)
    return list_records(QUEUE_STATUS[stage])


def decision_history(record_id: Optional[int] = None) -> List[Dict]:
    """All decisions (the audit trail), oldest first, with the record's title."""
    conn = _connect()
    try:
        sql = ("SELECT d.*, r.title, r.doi, r.source_type, r.source_name FROM screening_decisions d "
               "JOIN screening_records r ON r.id = d.record_id")
        args: tuple = ()
        if record_id is not None:
            sql += " WHERE d.record_id = ?"
            args = (record_id,)
        return [dict(r) for r in conn.execute(sql + " ORDER BY d.id", args)]
    finally:
        conn.close()


EXPORT_COLUMNS = ["id", "status", "source_type", "source_name", "query", "duplicate_of", "removed_reason",
                  "title", "year", "journal", "doi", "openalex_id", "study_id",
                  "ta_decision", "ta_reason_code", "ta_reason_text",
                  "retrieval_decision", "retrieval_reason_code",
                  "ft_decision", "ft_reason_code", "ft_reason_text"]


def export_csv() -> str:
    """One row per record with its status and latest decisions (for the appendix of a review)."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
    w.writeheader()
    for r in list_records():
        w.writerow(r)
    return buf.getvalue()


# ============================================================ PRISMA 2020 counts
def _column() -> Dict:
    return {"identified": 0, "by_source": {}, "registers": 0, "removed_duplicates": 0,
            "removed_automation": 0, "removed_other": 0,
            "screened": 0, "excluded": 0, "excluded_by_reason": {},
            "not_sought": 0, "sought": 0, "not_retrieved": 0, "not_retrieved_by_reason": {},
            "assessed": 0, "reports_excluded": {}, "included": 0,
            "awaiting_title_abstract": 0, "awaiting_retrieval": 0, "awaiting_full_text": 0}


def prisma_counts() -> Dict:
    """PRISMA 2020 numbers computed from the records and decisions.

    {"databases": {...}, "other": {...}, "included": {"studies", "reports"}, "pending": n}
    Each column: identified (by_source, registers), removed_duplicates / _automation / _other,
    screened, excluded (+ by reason), sought, not_retrieved, assessed, reports_excluded
    {reason: n}, included, and the records still waiting at each stage. The "other" column
    also has not_sought (excluded after an optional title/abstract look) and screened = 0.
    """
    cols = {"databases": _column(), "other": _column()}
    study_keys = set()
    reports = 0
    for r in list_records():
        c = cols["other" if r["source_type"] == "other" else "databases"]
        s = r["status"]
        c["identified"] += 1
        if r["source_type"] == "register":
            c["registers"] += 1
        else:
            c["by_source"][r["source_name"]] = c["by_source"].get(r["source_name"], 0) + 1
        if s == "duplicate":
            c["removed_duplicates"] += 1
            continue
        if s == "removed_automation":
            c["removed_automation"] += 1
            continue
        if s == "removed_other":
            c["removed_other"] += 1
            continue
        if s == "awaiting_title_abstract":
            c["awaiting_title_abstract"] += 1
            continue
        if s == "not_sought":
            c["not_sought"] += 1
            continue
        if r["source_type"] != "other":
            c["screened"] += 1
            if s == "excluded_title_abstract":
                c["excluded"] += 1
                why = r["ta_reason_code"] or "unspecified"
                c["excluded_by_reason"][why] = c["excluded_by_reason"].get(why, 0) + 1
                continue
        c["sought"] += 1
        if s == "awaiting_retrieval":
            c["awaiting_retrieval"] += 1
            continue
        if s == "not_retrieved":
            c["not_retrieved"] += 1
            why = r["retrieval_reason_code"] or "unspecified"
            c["not_retrieved_by_reason"][why] = c["not_retrieved_by_reason"].get(why, 0) + 1
            continue
        c["assessed"] += 1
        if s == "awaiting_full_text":
            c["awaiting_full_text"] += 1
        elif s == "excluded_full_text":
            why = r["ft_reason_code"] or "unspecified"
            c["reports_excluded"][why] = c["reports_excluded"].get(why, 0) + 1
        elif s == "included":
            c["included"] += 1
            reports += 1
            study_keys.add(r["study_id"] or f"record:{r['id']}")
    pending = sum(c[k] for c in cols.values()
                  for k in ("awaiting_title_abstract", "awaiting_retrieval", "awaiting_full_text"))
    return {"databases": cols["databases"], "other": cols["other"],
            "included": {"studies": len(study_keys), "reports": reports}, "pending": pending}


def check_counts(counts: Dict) -> List[str]:
    """Arithmetic checks of the flow (each box = the boxes it splits into). Returns the names
    of the checks that fail; [] means the diagram adds up."""
    bad = []
    for name in ("databases", "other"):
        c = counts[name]
        removed = c["removed_duplicates"] + c["removed_automation"] + c["removed_other"]
        if c["identified"] != removed + c["screened"] + c["awaiting_title_abstract"] + c["not_sought"] + (
                c["sought"] if name == "other" else 0):
            bad.append(f"{name}.identified")
        if name == "databases" and c["screened"] != c["excluded"] + c["sought"]:
            bad.append(f"{name}.screened")
        if c["sought"] != c["not_retrieved"] + c["assessed"] + c["awaiting_retrieval"]:
            bad.append(f"{name}.sought")
        if c["assessed"] != sum(c["reports_excluded"].values()) + c["included"] + c["awaiting_full_text"]:
            bad.append(f"{name}.assessed")
    inc = counts["included"]
    if inc["reports"] != counts["databases"]["included"] + counts["other"]["included"]:
        bad.append("included.reports")
    if inc["studies"] > inc["reports"]:
        bad.append("included.studies")
    return bad


# ============================================================ PRISMA 2020 flow diagram
# Official wording of the PRISMA 2020 template ("new systematic reviews which included searches
# of databases, registers and other sources"). ui/classic_tools.py passes translated labels with the same keys.
LABELS = {
    "title": "PRISMA 2020 flow diagram",
    "col_databases": "Identification of studies via databases and registers",
    "col_other": "Identification of studies via other methods",
    "stage_identification": "Identification",
    "stage_screening": "Screening",
    "stage_included": "Included",
    "identified_from": "Records identified from:",
    "databases": "Databases",
    "registers": "Registers",
    "removed_before": "Records removed before screening:",
    "removed_duplicates": "Duplicate records removed",
    "removed_automation": "Records marked as ineligible by automation tools",
    "removed_other": "Records removed for other reasons",
    "records_screened": "Records screened",
    "records_excluded": "Records excluded",
    "sought": "Reports sought for retrieval",
    "not_retrieved": "Reports not retrieved",
    "assessed": "Reports assessed for eligibility",
    "reports_excluded": "Reports excluded:",
    "studies_included": "Studies included in review",
    "reports_included": "Reports of included studies",
    "not_sought": "Not sought after title/abstract screening",
    "pending": "Screening not finished: {n} records still wait for a decision",
    "n": "(n = {n})",
    "src_openalex": "OpenAlex",
    "src_citation_searching": "Citation searching",
    "reason_off_topic": "Off topic",
    "reason_not_empirical": "Not an empirical study",
    "reason_wrong_population": "Wrong population or context",
    "reason_wrong_design": "Wrong study design",
    "reason_wrong_outcome": "Wrong outcome",
    "reason_wrong_publication_type": "Wrong publication type",
    "reason_language": "Language",
    "reason_duplicate_publication": "Duplicate publication",
    "reason_other": "Other reason",
    "reason_unspecified": "No reason recorded",
    "source": "From: Page MJ, et al. The PRISMA 2020 statement. BMJ 2021;372:n71",
}


def _lab(labels: Optional[Dict], key: str) -> str:
    if labels and key in labels:
        return labels[key]
    return LABELS.get(key, key)


def _n(labels, n) -> str:
    return _lab(labels, "n").format(n=n)


def _src(labels, name: str) -> str:
    return _lab(labels, f"src_{name}") if (labels and f"src_{name}" in labels) or f"src_{name}" in LABELS else name


def _reason(labels, code: str) -> str:
    key = f"reason_{code}"
    return _lab(labels, key) if (labels and key in labels) or key in LABELS else code


def diagram_boxes(counts: Dict, labels: Optional[Dict] = None, compact: bool = False) -> Dict[str, List[str]]:
    """The text lines of every box, by box id. Shared by the SVG and the Mermaid output.
    Boxes of the "other methods" column appear only when that column has records.
    compact (on-screen version): lines whose count is 0 and that the template allows to omit (registers,
    removed for other reasons) are left out, so the boxes stay short at small widths."""
    db_c, ot = counts["databases"], counts["other"]
    lines_id = [_lab(labels, "identified_from")]
    by_src = db_c["by_source"]
    if by_src:
        lines_id.append(f"{_lab(labels, 'databases')} {_n(labels, sum(by_src.values()))}")
        lines_id += [f"  {_src(labels, k)} {_n(labels, v)}" for k, v in sorted(by_src.items())]
    else:
        lines_id.append(f"{_lab(labels, 'databases')} {_n(labels, 0)}")
    if db_c["registers"] or not compact:
        lines_id.append(f"{_lab(labels, 'registers')} {_n(labels, db_c['registers'])}")

    def reasons(d: Dict) -> List[str]:
        return [f"  {_reason(labels, k)} {_n(labels, v)}" for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))]

    boxes = {
        "db_identified": lines_id,
        "db_removed": [_lab(labels, "removed_before"),
                       f"{_lab(labels, 'removed_duplicates')} {_n(labels, db_c['removed_duplicates'])}",
                       f"{_lab(labels, 'removed_automation')} {_n(labels, db_c['removed_automation'])}"]
                      + ([f"{_lab(labels, 'removed_other')} {_n(labels, db_c['removed_other'])}"]
                         if db_c["removed_other"] or not compact else []),
        "db_screened": [f"{_lab(labels, 'records_screened')} {_n(labels, db_c['screened'])}"],
        "db_excluded": [f"{_lab(labels, 'records_excluded')} {_n(labels, db_c['excluded'])}"],
        "db_sought": [f"{_lab(labels, 'sought')} {_n(labels, db_c['sought'])}"],
        "db_not_retrieved": [f"{_lab(labels, 'not_retrieved')} {_n(labels, db_c['not_retrieved'])}"],
        "db_assessed": [f"{_lab(labels, 'assessed')} {_n(labels, db_c['assessed'])}"],
        "db_reports_excluded": [_lab(labels, "reports_excluded")] + (reasons(db_c["reports_excluded"])
                                                                      or [f"  {_n(labels, 0)}"]),
        "included": [f"{_lab(labels, 'studies_included')} {_n(labels, counts['included']['studies'])}",
                     f"{_lab(labels, 'reports_included')} {_n(labels, counts['included']['reports'])}"],
    }
    if ot["identified"]:
        ot_id = [_lab(labels, "identified_from")] + [
            f"{_src(labels, k)} {_n(labels, v)}" for k, v in sorted(ot["by_source"].items())]
        if ot["registers"]:
            ot_id.append(f"{_lab(labels, 'registers')} {_n(labels, ot['registers'])}")
        # Not boxes of the official template; shown inside the identification box only when used.
        if ot["removed_duplicates"]:
            ot_id.append(f"{_lab(labels, 'removed_duplicates')} {_n(labels, ot['removed_duplicates'])}")
        if ot["removed_automation"] + ot["removed_other"]:
            ot_id.append(f"{_lab(labels, 'removed_other')} "
                         f"{_n(labels, ot['removed_automation'] + ot['removed_other'])}")
        if ot["not_sought"]:
            ot_id.append(f"{_lab(labels, 'not_sought')} {_n(labels, ot['not_sought'])}")
        boxes.update({
            "ot_identified": ot_id,
            "ot_sought": [f"{_lab(labels, 'sought')} {_n(labels, ot['sought'])}"],
            "ot_not_retrieved": [f"{_lab(labels, 'not_retrieved')} {_n(labels, ot['not_retrieved'])}"],
            "ot_assessed": [f"{_lab(labels, 'assessed')} {_n(labels, ot['assessed'])}"],
            "ot_reports_excluded": [_lab(labels, "reports_excluded")] + (reasons(ot["reports_excluded"])
                                                                          or [f"  {_n(labels, 0)}"]),
        })
    return boxes


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def _width(text: str) -> int:
    """Display width in "average Latin characters": a CJK character counts as two."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _wrap(line: str, width: int) -> List[str]:
    """Wrap one line to about `width` characters, keeping its leading indent on every piece."""
    indent = len(line) - len(line.lstrip(" "))
    # "(n = 12)" is one word, so a count is never split from its brackets
    # CJK text has no spaces: every CJK character is its own word (joined without a space)
    words, out, cur = re.findall(r"\([^()]*\d+\)|[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]|[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+", line.strip()), [], ""
    for w in words:
        joiner = "" if cur and _width(cur[-1]) == 2 and _width(w[0]) == 2 else " "
        if cur and _width(cur) + len(joiner) + _width(w) > width - indent:
            out.append(" " * indent + cur)
            cur = w
        else:
            cur = f"{cur}{joiner}{w}" if cur else w
    out.append(" " * indent + cur)
    return out


def prisma_svg(counts: Dict, labels: Optional[Dict] = None, compact: bool = False) -> str:
    """The PRISMA 2020 flow diagram as a standalone SVG (no extra library; Streamlit can show it
    with st.image or st.markdown, and it opens in any browser or Word).
    compact: same template, narrower boxes and gaps (about 990 px wide instead of 1230 with both columns), so the
    12 px text stays near 11 px when the app scales it to a 1366 px laptop screen. Exports use the full version.
    Without "other methods" records only the databases column is drawn (the template's database-only variant)."""
    boxes = diagram_boxes(counts, labels, compact=compact)
    has_other = "ot_identified" in boxes
    W_MAIN, W_SIDE, GAP, BAND, PAD = (200, 200, 22, 28, 8) if compact else (250, 250, 40, 34, 20)
    LINE, CH = 16, 6.6                       # line height and average character width (12 px font)
    x_band = PAD
    x_db = x_band + BAND + GAP / 2
    x_db_side = x_db + W_MAIN + GAP
    x_ot = x_db_side + W_SIDE + GAP * 1.5
    x_ot_side = x_ot + W_MAIN + GAP
    width = (x_ot_side + W_SIDE if has_other else x_db_side + W_SIDE) + PAD

    def wrapped(box_id: str, w: int) -> List[str]:
        out = []
        for line in boxes.get(box_id, []):
            out += _wrap(line, int((w - 16) / CH))
        return out

    # rows of the layout: (stage, [(box_id, x, width)])
    rows = [
        ("identification", [("db_identified", x_db, W_MAIN), ("db_removed", x_db_side, W_SIDE),
                            ("ot_identified", x_ot, W_MAIN)]),
        ("screening", [("db_screened", x_db, W_MAIN), ("db_excluded", x_db_side, W_SIDE)]),
        ("screening", [("db_sought", x_db, W_MAIN), ("db_not_retrieved", x_db_side, W_SIDE),
                       ("ot_sought", x_ot, W_MAIN), ("ot_not_retrieved", x_ot_side, W_SIDE)]),
        ("screening", [("db_assessed", x_db, W_MAIN), ("db_reports_excluded", x_db_side, W_SIDE),
                       ("ot_assessed", x_ot, W_MAIN), ("ot_reports_excluded", x_ot_side, W_SIDE)]),
        ("included", [("included", x_db, W_MAIN)]),
    ]
    title_h = 30
    header_h = 30
    y = PAD + title_h + header_h + 12
    placed: Dict[str, Tuple[float, float, float, float, List[str]]] = {}
    stage_span: Dict[str, List[float]] = {}
    for stage, items in rows:
        items = [it for it in items if it[0] in boxes]
        texts = {bid: wrapped(bid, w) for bid, _, w in items}
        h = max(len(t) for t in texts.values()) * LINE + 16
        if stage == "included":   # room for the rotated stage name of a one-row band
            h = max(h, len(_lab(labels, "stage_included")) * 7.5 + 16)
        for bid, x, w in items:
            placed[bid] = (x, y, w, h, texts[bid])
        span = stage_span.setdefault(stage, [y, y + h])
        span[1] = y + h
        y += h + 28
    height = y + (40 if counts.get("pending") else 18) + PAD

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
           f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="Arial, Helvetica, sans-serif" font-size="12">',
           '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto">'
           '<path d="M0,0 L10,4 L0,8 z" fill="#333"/></marker></defs>',
           f'<rect width="100%" height="100%" fill="#ffffff"/>',
           f'<text x="{width / 2:.0f}" y="{PAD + 18}" text-anchor="middle" font-size="16" font-weight="bold" '
           f'fill="#111">{_esc(_lab(labels, "title"))}</text>']
    # column headers
    hy = PAD + title_h
    out.append(f'<rect x="{x_db}" y="{hy}" width="{x_db_side + W_SIDE - x_db}" height="{header_h - 4}" rx="6" '
               f'fill="#f6c443" stroke="#333"/>')
    out.append(f'<text x="{(x_db + x_db_side + W_SIDE) / 2:.0f}" y="{hy + 18}" text-anchor="middle" '
               f'font-weight="bold" fill="#111">{_esc(_lab(labels, "col_databases"))}</text>')
    if has_other:
        out.append(f'<rect x="{x_ot}" y="{hy}" width="{x_ot_side + W_SIDE - x_ot}" height="{header_h - 4}" '
                   f'rx="6" fill="#d9d9d9" stroke="#333"/>')
        out.append(f'<text x="{(x_ot + x_ot_side + W_SIDE) / 2:.0f}" y="{hy + 18}" text-anchor="middle" '
                   f'font-weight="bold" fill="#111">{_esc(_lab(labels, "col_other"))}</text>')
    # stage bands
    for stage, (y0, y1) in stage_span.items():
        cx, cy = x_band + BAND / 2, (y0 + y1) / 2
        out.append(f'<rect x="{x_band}" y="{y0}" width="{BAND}" height="{y1 - y0}" rx="6" fill="#a9c8ea" '
                   f'stroke="#333"/>')
        out.append(f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="middle" font-weight="bold" '
                   f'fill="#111" transform="rotate(-90 {cx} {cy})">{_esc(_lab(labels, "stage_" + stage))}</text>')
    # boxes
    for bid, (x, by, w, h, lines) in placed.items():
        out.append(f'<rect x="{x}" y="{by}" width="{w}" height="{h}" fill="#ffffff" stroke="#333"/>')
        for i, line in enumerate(lines):
            indent = len(line) - len(line.lstrip(" "))
            out.append(f'<text x="{x + 8 + indent * 4}" y="{by + 8 + LINE * (i + 1) - 4}" fill="#111" '
                       f'xml:space="preserve">{_esc(line.strip())}</text>')

    def arrow(x1, y1, x2, y2):
        out.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#333" '
                   f'stroke-width="1.3" marker-end="url(#arrow)"/>')

    def down(a, b):
        xa, ya, wa, ha, _ = placed[a]
        xb, yb, wb, _, _ = placed[b]
        arrow(xa + wa / 2, ya + ha, xb + wb / 2, yb)

    def right(a, b):
        xa, ya, wa, ha, _ = placed[a]
        xb, yb, _, hb, _ = placed[b]
        yy = min(ya + ha, yb + hb) / 2 + max(ya, yb) / 2
        arrow(xa + wa, yy, xb, yy)

    for a, b in (("db_identified", "db_screened"), ("db_screened", "db_sought"), ("db_sought", "db_assessed"),
                 ("db_assessed", "included")):
        down(a, b)
    for a, b in (("db_identified", "db_removed"), ("db_screened", "db_excluded"),
                 ("db_sought", "db_not_retrieved"), ("db_assessed", "db_reports_excluded")):
        right(a, b)
    if has_other:
        down("ot_identified", "ot_sought")
        down("ot_sought", "ot_assessed")
        right("ot_sought", "ot_not_retrieved")
        right("ot_assessed", "ot_reports_excluded")
        xa, ya, wa, ha, _ = placed["ot_assessed"]
        xi, yi, wi, hi, _ = placed["included"]
        out.append(f'<polyline points="{xa + wa / 2:.0f},{ya + ha:.0f} {xa + wa / 2:.0f},{yi + hi / 2:.0f} '
                   f'{xi + wi:.0f},{yi + hi / 2:.0f}" fill="none" stroke="#333" stroke-width="1.3" '
                   f'marker-end="url(#arrow)"/>')
    fy = height - PAD - 4
    if counts.get("pending"):
        out.append(f'<text x="{x_db}" y="{fy - 18}" fill="#b00020" font-style="italic">'
                   f'{_esc(_lab(labels, "pending").format(n=counts["pending"]))}</text>')
    out.append(f'<text x="{x_db}" y="{fy}" fill="#555" font-size="10">{_esc(_lab(labels, "source"))}</text>')
    out.append("</svg>")
    return "\n".join(out)


def prisma_mermaid(counts: Dict, labels: Optional[Dict] = None) -> str:
    """The same flow as a Mermaid flowchart (for the Markdown export / Obsidian / GitHub)."""
    boxes = diagram_boxes(counts, labels)

    def node(bid: str) -> str:
        text = "<br/>".join(_esc(line.strip()).replace("[", "(").replace("]", ")") for line in boxes[bid])
        return f'    {bid}["{text}"]'

    lines = ["flowchart TD"] + [node(b) for b in boxes]
    edges = [("db_identified", "db_removed"), ("db_identified", "db_screened"), ("db_screened", "db_excluded"),
             ("db_screened", "db_sought"), ("db_sought", "db_not_retrieved"), ("db_sought", "db_assessed"),
             ("db_assessed", "db_reports_excluded"), ("db_assessed", "included")]
    if "ot_identified" in boxes:
        edges += [("ot_identified", "ot_sought"), ("ot_sought", "ot_not_retrieved"), ("ot_sought", "ot_assessed"),
                  ("ot_assessed", "ot_reports_excluded"), ("ot_assessed", "included")]
    lines += [f"    {a} --> {b}" for a, b in edges]
    return "\n".join(lines) + "\n"
