"""Sidecar store for effect-type labels (DIRECT / INDIRECT / TOTAL / UNSPECIFIED).

The main database (core.db.DB_PATH, e.g. research_gap.db) is NEVER changed: it is opened
read-only (sqlite URI mode=ro) and the labels live in a separate SQLite file next to it,
<main db name>_effects.db (e.g. research_gap_effects.db; *.db is git-ignored). SQLite cannot
enforce a foreign key across two files, so the link is kept by this module with two keys:

  relation_id           relationships.id in the main database (fast key)
  relation_fingerprint  stable key that survives delete + re-extract of a paper (new ids):
                        sha256(citekey | page | iv | dv | mediator | quote), lower case, spaces
                        and edge punctuation removed, first 32 hex characters. Two identical rows
                        in one paper get ":2", ":3" ... in row_no order.

Matching on sync (reconcile): fingerprint first; otherwise the same relation_id with the same
citekey and row_no (a row edited in the review tab keeps its label and gets the new
fingerprint). A stored label that matches no current row is marked is_orphaned = 1 (hidden, kept
ORPHAN_KEEP_DAYS days, purge_orphans() deletes older ones) and comes back if the row returns.

Manual override: set_override() writes the user's label; is_manual_override = 1 means the
automatic classifier never replaces it (the automatic label is still refreshed in auto_* so the
user can compare, and clear_override() goes back to it). The review-tab button that calls these
functions needs ui/classic_tools.py and is a local follow-up (docs/effect_separation.md).

Tables (WAL journal, busy_timeout 5000 ms, synchronous NORMAL):
  relation_effects   one row per relationship (label + keys + override + orphan flag)
  mediation_triads   X -> M -> Y structures per paper with their pattern (written by
                     core.effect_contradictions.save_triads; can be rebuilt any time)
"""

import hashlib
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from core.effect_classifier import CLASSIFIER_VERSION, EFFECT_TYPES, classify_rows

ORPHAN_KEEP_DAYS = 30
MANUAL_TYPES = ("DIRECT", "INDIRECT", "TOTAL", "UNSPECIFIED")

SCHEMA = """
CREATE TABLE IF NOT EXISTS relation_effects (
    annotation_id        TEXT PRIMARY KEY,
    relation_id          INTEGER,
    relation_fingerprint TEXT NOT NULL UNIQUE,
    citekey              TEXT NOT NULL,
    row_no               INTEGER,
    effect_type          TEXT NOT NULL,
    mediator             TEXT,
    auto_effect_type     TEXT NOT NULL,
    auto_mediator        TEXT,
    source_method        TEXT NOT NULL,
    confidence_score     REAL NOT NULL,
    needs_review         INTEGER NOT NULL DEFAULT 0,
    context              TEXT,
    reason_code          TEXT,
    is_manual_override   INTEGER NOT NULL DEFAULT 0,
    override_note        TEXT,
    is_orphaned          INTEGER NOT NULL DEFAULT 0,
    classifier_version   TEXT NOT NULL,
    updated_at           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_effects_relation ON relation_effects (relation_id);
CREATE INDEX IF NOT EXISTS ix_effects_citekey ON relation_effects (citekey);
CREATE TABLE IF NOT EXISTS mediation_triads (
    triad_id          TEXT PRIMARY KEY,
    citekey           TEXT NOT NULL,
    x_construct       TEXT NOT NULL,
    m_construct       TEXT NOT NULL,
    y_construct       TEXT NOT NULL,
    indirect_source   TEXT NOT NULL,
    indirect_sign     TEXT,
    direct_sign       TEXT,
    direct_source     TEXT,
    path_a_fp         TEXT,
    path_b_fp         TEXT,
    path_c_fp         TEXT,
    mediation_pattern TEXT NOT NULL,
    detected_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_triads_citekey ON mediation_triads (citekey);
"""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def default_store_path(main_db_path: Optional[str] = None) -> str:
    """<main db stem>_effects.db next to the main database (core.db.DB_PATH by default)."""
    if main_db_path is None:
        import core.db as db
        main_db_path = db.DB_PATH
    p = Path(main_db_path)
    return str(p.with_name(p.stem + "_effects.db"))


def connect(store_path: Optional[str] = None) -> sqlite3.Connection:
    """Open (and create if needed) the sidecar store."""
    conn = sqlite3.connect(store_path or default_store_path(), timeout=5)
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def connect_main_readonly(main_db_path: Optional[str] = None) -> sqlite3.Connection:
    """Read-only connection to the main database (no write, no schema change possible)."""
    if main_db_path is None:
        import core.db as db
        main_db_path = db.DB_PATH
    uri = Path(main_db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.row_factory = sqlite3.Row
    return conn


def schema_signature(db_path: str) -> List[Tuple]:
    """sqlite_master rows + PRAGMA table_info of every table: compare before / after to prove
    that nothing changed the schema of a database."""
    conn = connect_main_readonly(db_path)
    try:
        master = [tuple(r) for r in conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name")]
        info = []
        for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"):
            info.append((name, [tuple(r) for r in conn.execute(f"PRAGMA table_info('{name}')")]))
        return master + info
    finally:
        conn.close()


# ------------------------------------------------------------------ fingerprints
_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$")


def _norm(text) -> str:
    return _EDGE_PUNCT.sub("", " ".join(str(text if text is not None else "").lower().split()))


def fingerprint(row: Dict) -> str:
    """Stable key of a relationship row (see the module notes; without the ':n' suffix)."""
    raw = "|".join(_norm(row.get(k)) for k in ("citekey", "page", "iv", "dv", "mediator", "quote"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def fingerprints(rows: Iterable[Dict]) -> List[str]:
    """Fingerprints of rows in order, with ':2', ':3' ... for repeats (in row_no order)."""
    rows = list(rows)
    order = sorted(range(len(rows)), key=lambda i: (rows[i].get("citekey") or "", rows[i].get("row_no") or 0, i))
    seen: Dict[str, int] = {}
    out: List[Optional[str]] = [None] * len(rows)
    for i in order:
        fp = fingerprint(rows[i])
        seen[fp] = seen.get(fp, 0) + 1
        out[i] = fp if seen[fp] == 1 else f"{fp}:{seen[fp]}"
    return out  # type: ignore[return-value]


# ------------------------------------------------------------------ sync
def read_relationships(main_db_path: Optional[str] = None, approved_only: bool = False,
                       citekeys: Optional[Iterable[str]] = None) -> List[Dict]:
    conn = connect_main_readonly(main_db_path)
    try:
        sql = "SELECT * FROM relationships"
        where, args = [], []
        if approved_only:
            where.append("approved = 1")
        if citekeys is not None:
            cks = list(citekeys)
            where.append(f"citekey IN ({','.join('?' * len(cks)) or 'NULL'})")
            args += cks
        if where:
            sql += " WHERE " + " AND ".join(where)
        return [dict(r) for r in conn.execute(sql + " ORDER BY citekey, row_no", args)]
    finally:
        conn.close()


def sync(rows: List[Dict], store_path: Optional[str] = None, citekeys: Optional[Iterable[str]] = None) -> Dict:
    """Classify `rows` and reconcile them with the store. Rows of other papers are untouched
    when `citekeys` is given (re-extract of one paper); otherwise every stored label that does
    not match a row becomes orphaned. Returns counts:
    {classified, inserted, updated, kept_manual, orphaned, revived}."""
    labels = classify_rows(rows)
    fps = fingerprints(rows)
    fp_set = set(fps)
    scope = set(citekeys) if citekeys is not None else None
    now = _now()
    stats = {"classified": len(labels), "inserted": 0, "updated": 0, "kept_manual": 0, "orphaned": 0, "revived": 0}
    conn = connect(store_path)
    try:
        with conn:
            stored = [dict(r) for r in conn.execute("SELECT * FROM relation_effects")]
            by_fp = {s["relation_fingerprint"]: s for s in stored}
            by_id = {s["relation_id"]: s for s in stored if s["relation_id"] is not None}
            matched = set()
            for lab, fp in zip(labels, fps):
                old = by_fp.get(fp)
                if old is None:
                    cand = by_id.get(lab["id"])
                    if cand and cand["citekey"] == lab["citekey"] and cand["row_no"] == lab["row_no"] \
                            and cand["annotation_id"] not in matched and cand["relation_fingerprint"] not in fp_set:
                        old = cand
                if old is None:
                    conn.execute(
                        "INSERT INTO relation_effects (annotation_id, relation_id, relation_fingerprint, citekey, "
                        "row_no, effect_type, mediator, auto_effect_type, auto_mediator, source_method, "
                        "confidence_score, needs_review, context, reason_code, classifier_version, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (uuid.uuid4().hex, lab["id"], fp, lab["citekey"], lab["row_no"], lab["effect_type"],
                         lab["mediator"], lab["effect_type"], lab["mediator"], lab["source_method"],
                         lab["confidence"], int(lab["needs_review"]), lab["context"], lab["reason_code"],
                         CLASSIFIER_VERSION, now))
                    stats["inserted"] += 1
                    continue
                matched.add(old["annotation_id"])
                if old["is_orphaned"]:
                    stats["revived"] += 1
                if old["is_manual_override"]:
                    conn.execute(
                        "UPDATE relation_effects SET relation_id = ?, relation_fingerprint = ?, citekey = ?, "
                        "row_no = ?, auto_effect_type = ?, auto_mediator = ?, context = ?, is_orphaned = 0, "
                        "classifier_version = ?, updated_at = ? WHERE annotation_id = ?",
                        (lab["id"], fp, lab["citekey"], lab["row_no"], lab["effect_type"], lab["mediator"],
                         lab["context"], CLASSIFIER_VERSION, now, old["annotation_id"]))
                    stats["kept_manual"] += 1
                else:
                    conn.execute(
                        "UPDATE relation_effects SET relation_id = ?, relation_fingerprint = ?, citekey = ?, "
                        "row_no = ?, effect_type = ?, mediator = ?, auto_effect_type = ?, auto_mediator = ?, "
                        "source_method = ?, confidence_score = ?, needs_review = ?, context = ?, reason_code = ?, "
                        "is_orphaned = 0, classifier_version = ?, updated_at = ? WHERE annotation_id = ?",
                        (lab["id"], fp, lab["citekey"], lab["row_no"], lab["effect_type"], lab["mediator"],
                         lab["effect_type"], lab["mediator"], lab["source_method"], lab["confidence"],
                         int(lab["needs_review"]), lab["context"], lab["reason_code"], CLASSIFIER_VERSION, now,
                         old["annotation_id"]))
                    stats["updated"] += 1
            for s in stored:
                if s["annotation_id"] in matched or s["is_orphaned"]:
                    continue
                if scope is not None and s["citekey"] not in scope:
                    continue
                conn.execute("UPDATE relation_effects SET is_orphaned = 1, updated_at = ? WHERE annotation_id = ?",
                             (now, s["annotation_id"]))
                stats["orphaned"] += 1
    finally:
        conn.close()
    return stats


def sync_from_db(main_db_path: Optional[str] = None, store_path: Optional[str] = None,
                 citekeys: Optional[Iterable[str]] = None) -> Dict:
    """Read every relationship (approved or not, so labels exist before review) from the main
    database, read-only, and sync() them. With citekeys: only those papers (after re-extract)."""
    cks = list(citekeys) if citekeys is not None else None
    rows = read_relationships(main_db_path, citekeys=cks)
    return sync(rows, store_path or default_store_path(main_db_path), cks)


# ------------------------------------------------------------------ manual override
def _find(conn, relation_id: Optional[int], fp: Optional[str]) -> Optional[sqlite3.Row]:
    if fp:
        row = conn.execute("SELECT * FROM relation_effects WHERE relation_fingerprint = ?", (fp,)).fetchone()
        if row:
            return row
    if relation_id is not None:
        return conn.execute("SELECT * FROM relation_effects WHERE relation_id = ? AND is_orphaned = 0",
                            (relation_id,)).fetchone()
    return None


def set_override(effect_type: str, relation_id: Optional[int] = None, fingerprint: Optional[str] = None,
                 mediator: Optional[str] = None, note: Optional[str] = None,
                 store_path: Optional[str] = None) -> bool:
    """User's label for one relationship (by id or fingerprint). Returns False when not found.
    INDIRECT should name the mediator; the label is never replaced by sync()."""
    effect_type = (effect_type or "").upper()
    if effect_type not in MANUAL_TYPES:
        raise ValueError(f"effect_type must be one of {MANUAL_TYPES}")
    conn = connect(store_path)
    try:
        with conn:
            row = _find(conn, relation_id, fingerprint)
            if row is None:
                return False
            conn.execute(
                "UPDATE relation_effects SET effect_type = ?, mediator = ?, source_method = 'MANUAL', "
                "confidence_score = 1.0, needs_review = 0, is_manual_override = 1, override_note = ?, "
                "updated_at = ? WHERE annotation_id = ?",
                (effect_type, mediator if effect_type == "INDIRECT" else None, note, _now(), row["annotation_id"]))
            return True
    finally:
        conn.close()


def clear_override(relation_id: Optional[int] = None, fingerprint: Optional[str] = None,
                   store_path: Optional[str] = None) -> bool:
    """Back to the automatic label (auto_effect_type / auto_mediator)."""
    conn = connect(store_path)
    try:
        with conn:
            row = _find(conn, relation_id, fingerprint)
            if row is None:
                return False
            conn.execute(
                "UPDATE relation_effects SET effect_type = auto_effect_type, mediator = auto_mediator, "
                "source_method = 'COMBINED', is_manual_override = 0, override_note = NULL, updated_at = ? "
                "WHERE annotation_id = ?", (_now(), row["annotation_id"]))
            return True
    finally:
        conn.close()


# ------------------------------------------------------------------ reading
def labels(store_path: Optional[str] = None, include_orphaned: bool = False) -> List[Dict]:
    conn = connect(store_path)
    try:
        sql = "SELECT * FROM relation_effects" + ("" if include_orphaned else " WHERE is_orphaned = 0")
        return [dict(r) for r in conn.execute(sql + " ORDER BY citekey, row_no")]
    finally:
        conn.close()


def labels_by_row(store_path: Optional[str] = None) -> Dict[Tuple[str, int], Dict]:
    """{(citekey, row_no): label} of current (not orphaned) rows: the join key of the
    construct-level tests made by core.graph.build_tests()."""
    return {(r["citekey"], r["row_no"]): r for r in labels(store_path)}


def purge_orphans(days: int = ORPHAN_KEEP_DAYS, store_path: Optional[str] = None,
                  now: Optional[datetime] = None) -> int:
    """Delete orphaned labels older than `days`. Returns the number deleted."""
    limit = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).replace(microsecond=0).isoformat()
    conn = connect(store_path)
    try:
        with conn:
            return conn.execute("DELETE FROM relation_effects WHERE is_orphaned = 1 AND updated_at < ?",
                                (limit,)).rowcount
    finally:
        conn.close()


assert set(MANUAL_TYPES) <= set(EFFECT_TYPES)
