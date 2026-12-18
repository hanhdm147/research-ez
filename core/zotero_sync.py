"""Import a Zotero collection into Research EZ and keep it in sync, without ever deleting data.

Storage (the main database schema is never changed):
  * main database (core.db.DB_PATH)  new papers are written ONLY through the existing functions
    core.ingest.ingest_pdf + core.db.save_paper_meta / update_paper_info / rename_paper, exactly like
    a manual upload. Nothing is ever deleted there by this module.
  * queue_state.db (next to the main database, WAL, busy_timeout 5000 ms) holds the sync tables
    of the contract (docs/zotero_import.md):
      zotero_sync_runs   one row per sync of one collection
      zotero_sync_map    one row per Zotero item (UNIQUE zotero_library_id + zotero_item_key), so an
                         item in several collections is ONE paper; active_collection_keys_json lists
                         the collections that still contain it
      citekey_renames    write-ahead intent of a multi-database citekey rename (crash-safe, resumable)
    paper_jobs / chunk_tasks (the future background queue) do not exist yet: job_id stays NULL and
    the extraction stage is read from the main database (pages, extracted_at, relationships).

Flow: plan_sync() reads Zotero + both databases and decides what to do (no writes; use it for the
preview dialog), apply_sync() writes the plan. sync_collection() = both. Fuzzy (tier 3) matches are
applied only with a user decision: decisions={item_key: "merge" | "new" | "skip"}; without one the
item waits as FUZZY_PENDING_CONFIRM.

Rules kept from the contract:
  * removed from a collection -> collection key dropped from active_collection_keys_json; when no
    tracked collection is left: UNLINKED_FROM_COLLECTION (or ZOTERO_TRASHED). Never deleted.
  * metadata changed in Zotero (fingerprint / DOI differ from the last sync) -> title, authors,
    year, journal, DOI updated in the main DB (DOI only if no other paper owns it).
  * citekey drift (the Zotero citekey changed since the last sync):
      - paper imported by this module and NOT extracted yet -> renamed automatically (SYNCED)
      - paper already extracted, or the new key is taken -> DRIFT_NEEDS_DECISION +
        pending_zotero_citekey; the UI offers keep_local_citekey() or rename_citekey_everywhere()
      - papers that existed before Zotero was connected (matched by DOI / hash / fuzzy) keep their
        Research EZ citekey: PINNED_LOCAL when the keys differ (protects eval/gold answer keys)
  * PDFs: primary vs supplement by file name / title / Zotero tag (core.zotero_models); a new
    primary PDF for a NO_PDF_ATTACHED paper imports it; a changed primary on an extracted paper
    only sets PRIMARY_PDF_CHANGED (no API call, old results kept); a new supplement on an extracted
    paper sets SUPPLEMENT_ADDED with extracted_flag = false; a file missing on disk sets
    FILE_MISSING_ON_DISK and keeps everything.
Processing code only emits event codes + numbers (ui/classic_tools.py translates them).
"""

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

import core.db as db
from core.ingest import ingest_pdf
from core.paper_id import make_citekey
from core.zotero_dedup import Match, PaperIndex
from core.zotero_local_api import (DEFAULT_BASE_URL, FORBIDDEN, OFFLINE, READY_BBT, ZoteroLocalClient)
from core.zotero_models import ZoteroItem, normalize_doi, normalize_title
from core.zotero_snapshot import ZoteroSnapshot

StatusFn = Callable[[str, dict], None]

MODE_API_BBT, MODE_API, MODE_SNAPSHOT = "LOCAL_API_BBT", "LOCAL_API_NO_BBT", "SQLITE_SHADOW_COPY"
PDF_FLAGS = ("OK", "NO_PDF_ATTACHED", "AMBIGUOUS_PRIMARY", "PRIMARY_PDF_CHANGED", "SUPPLEMENT_ADDED",
             "FILE_MISSING_ON_DISK")
STICKY_FLAGS = ("PRIMARY_PDF_CHANGED",)     # stay until clear_pdf_flag() (after a re-extract)

SCHEMA = """
CREATE TABLE IF NOT EXISTS zotero_sync_runs (
    run_id                   TEXT PRIMARY KEY,
    zotero_library_id        TEXT NOT NULL DEFAULT 'user_0',
    zotero_collection_key    TEXT NOT NULL,
    collection_name_snapshot TEXT NOT NULL,
    include_subcollections   INTEGER NOT NULL DEFAULT 1,
    connector_mode           TEXT NOT NULL,
    since_library_version    INTEGER,
    new_library_version      INTEGER,
    status                   TEXT NOT NULL,
    items_scanned            INTEGER NOT NULL DEFAULT 0,
    items_added              INTEGER NOT NULL DEFAULT 0,
    items_updated            INTEGER NOT NULL DEFAULT 0,
    items_unlinked           INTEGER NOT NULL DEFAULT 0,
    items_pending_decision   INTEGER NOT NULL DEFAULT 0,
    error_summary            TEXT,
    started_at               TEXT NOT NULL,
    finished_at              TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_library ON zotero_sync_runs (zotero_library_id);
CREATE INDEX IF NOT EXISTS ix_runs_collection ON zotero_sync_runs (zotero_collection_key);
CREATE INDEX IF NOT EXISTS ix_runs_status ON zotero_sync_runs (status);

CREATE TABLE IF NOT EXISTS zotero_sync_map (
    sync_map_id                 TEXT PRIMARY KEY,
    zotero_library_id           TEXT NOT NULL,
    zotero_item_key             TEXT NOT NULL,
    job_id                      TEXT,
    app_citekey                 TEXT UNIQUE,
    zotero_citekey              TEXT,
    citekey_source              TEXT NOT NULL,
    citekey_status              TEXT NOT NULL,
    pending_zotero_citekey      TEXT,
    doi_normalized              TEXT,
    metadata_fingerprint        TEXT NOT NULL,
    dedup_match_tier            TEXT NOT NULL,
    fuzzy_candidate_citekey     TEXT,
    fuzzy_score                 REAL,
    active_collection_keys_json TEXT NOT NULL DEFAULT '[]',
    membership_status           TEXT NOT NULL,
    primary_attachment_key      TEXT,
    primary_pdf_path            TEXT,
    primary_pdf_sha256          TEXT,
    supplement_attachments_json TEXT NOT NULL DEFAULT '[]',
    pdf_sync_flag               TEXT NOT NULL,
    zotero_item_version         INTEGER NOT NULL DEFAULT 0,
    last_sync_run_id            TEXT REFERENCES zotero_sync_runs (run_id),
    updated_at                  TEXT NOT NULL,
    UNIQUE (zotero_library_id, zotero_item_key)
);
CREATE INDEX IF NOT EXISTS ix_map_job ON zotero_sync_map (job_id);
CREATE INDEX IF NOT EXISTS ix_map_citekey_status ON zotero_sync_map (citekey_status);
CREATE INDEX IF NOT EXISTS ix_map_doi ON zotero_sync_map (doi_normalized);
CREATE INDEX IF NOT EXISTS ix_map_membership ON zotero_sync_map (membership_status);
CREATE INDEX IF NOT EXISTS ix_map_pdf_sha ON zotero_sync_map (primary_pdf_sha256);
CREATE INDEX IF NOT EXISTS ix_map_pdf_flag ON zotero_sync_map (pdf_sync_flag);
CREATE INDEX IF NOT EXISTS ix_map_run ON zotero_sync_map (last_sync_run_id);

CREATE TABLE IF NOT EXISTS citekey_renames (
    intent_id    TEXT PRIMARY KEY,
    sync_map_id  TEXT,
    old_citekey  TEXT NOT NULL,
    new_citekey  TEXT NOT NULL,
    step_done    INTEGER NOT NULL DEFAULT 1,
    status       TEXT NOT NULL,          -- OPEN / DONE
    started_at   TEXT NOT NULL,
    finished_at  TEXT
);
"""


# ====================================================================== helpers
def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _no_status(code: str, params: dict) -> None:
    pass


def _emit(on_status: Optional[StatusFn], code: str, **params) -> None:
    (on_status or _no_status)(code, params)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:                       # read only
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def metadata_fingerprint(item: ZoteroItem) -> str:
    raw = "|".join([normalize_title(item.title), (item.first_author or "").strip().lower(),
                    str(item.year or ""), normalize_title(item.journal)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def combined_file_sha256(primary_sha: Optional[str], supplements: List[Dict]) -> Optional[str]:
    """SHA-256(primary | sorted supplement hashes): changes whenever any PDF of the paper changes.
    For the future paper_jobs.file_sha256."""
    if not primary_sha:
        return None
    parts = [primary_sha] + sorted(s["sha256"] for s in supplements if s.get("sha256"))
    return hashlib.sha256("|".join(parts).encode("ascii")).hexdigest()


def library_id_text(library: str = "users/0") -> str:
    """'users/0' -> 'user_0', 'groups/123' -> 'group_123'."""
    kind, _, num = library.strip("/").partition("/")
    return f"{kind.rstrip('s')}_{num}"


def default_queue_path(main_db_path: Optional[str] = None) -> str:
    return str(Path(main_db_path or db.DB_PATH).resolve().with_name("queue_state.db"))


def connect_queue(queue_path: Optional[str] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(queue_path or default_queue_path(), timeout=5)
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.row_factory = sqlite3.Row
    return conn


def _main_papers() -> List[Dict]:
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT citekey, doi, sha256, title, first_author, year FROM papers")]
    finally:
        conn.close()


def is_extracted(citekey: str) -> bool:
    """True when the paper has an AI extraction or any relationship row in the main database."""
    conn = db.get_connection()
    try:
        row = conn.execute("SELECT extracted_at FROM papers WHERE citekey = ?", (citekey,)).fetchone()
        n = conn.execute("SELECT COUNT(*) FROM relationships WHERE citekey = ?", (citekey,)).fetchone()[0]
        return bool((row and row[0]) or n)
    finally:
        conn.close()


def _paper_exists(citekey: Optional[str]) -> bool:
    return bool(citekey) and db.get_paper(citekey) is not None


def _valid_key(key: str) -> bool:
    return bool(key) and re.match(db.CITEKEY_RE, key) is not None


# ====================================================================== sources
class ZoteroUnavailable(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code          # zotero_forbidden / zotero_offline / zotero_no_data_dir


@contextmanager
def zotero_source(base_url: str = DEFAULT_BASE_URL, data_dir: Optional[str] = None,
                  linked_base_dir: Optional[str] = None, prefer: str = "auto",
                  snapshot_when_forbidden: bool = False, timeout: float = 5.0
                  ) -> Iterator[Tuple[object, str]]:
    """Yield (reader, connector_mode). prefer: auto | api | snapshot.
    auto = local API when Zotero answers, else the read-only shadow copy. A 403 (local API setting
    off) raises ZoteroUnavailable('zotero_forbidden') unless snapshot_when_forbidden=True (the UI's
    'use the offline copy now' button)."""
    if prefer in ("auto", "api"):
        client = ZoteroLocalClient(base_url, timeout=timeout)
        state = client.status()
        if state not in (FORBIDDEN, OFFLINE):
            yield client, (MODE_API_BBT if state == READY_BBT else MODE_API)
            return
        if prefer == "api" or (state == FORBIDDEN and not snapshot_when_forbidden):
            raise ZoteroUnavailable(state)
    try:
        snap = ZoteroSnapshot(data_dir, linked_base_dir)
        snap.__enter__()
    except FileNotFoundError:
        raise ZoteroUnavailable("zotero_no_data_dir")
    try:
        yield snap, MODE_SNAPSHOT
    finally:
        snap.__exit__(None, None, None)


# ====================================================================== plan
@dataclass
class ItemPlan:
    item: ZoteroItem
    map_row: Optional[Dict]
    match: Match
    primary: Optional[object] = None          # ZoteroAttachment
    primary_sha: Optional[str] = None
    supplements: List[Dict] = field(default_factory=list)
    ambiguous: bool = False
    missing_file: bool = False
    action: str = ""      # import / link / fuzzy / update / duplicate_in_zotero / no_pdf / file_missing


@dataclass
class SyncPlan:
    library_id: str
    collection_key: str
    collection_name: str
    include_subcollections: bool
    mode: str
    library_version: Optional[int]
    items: List[ItemPlan]
    skipped_keys: List[str]
    removed: List[Dict]                       # map rows no longer in the collection
    removed_state: Dict[str, str]             # item key -> present / trashed / gone

    def by_action(self, action: str) -> List[ItemPlan]:
        return [p for p in self.items if p.action == action]

    @property
    def fuzzy(self) -> List[ItemPlan]:
        return self.by_action("fuzzy")


def _pdf_info(item: ZoteroItem, map_row: Optional[Dict]):
    stored = json.loads(map_row["supplement_attachments_json"]) if map_row else []
    forced_supp = [s["attachment_key"] for s in stored if s.get("is_manual_override")]
    forced_primary = (map_row or {}).get("primary_attachment_key") if any(
        s.get("role_source") == "MANUAL_USER_SWAP" for s in stored) else ""
    primary, supps, ambiguous = item.split_pdfs(forced_supp, forced_primary or "")
    old = {s["attachment_key"]: s for s in stored}
    out = []
    for a in supps:
        sha = sha256_file(a.path)
        prev = old.get(a.key, {})
        out.append({
            "attachment_key": a.key, "path": a.path, "sha256": sha, "title": a.title or a.filename,
            "role_source": prev.get("role_source") or (a.supplement_source or "AUTO_FILENAME_RULE"),
            "is_manual_override": bool(prev.get("is_manual_override", False)),
            "extracted_flag": bool(prev.get("extracted_flag", False)) and prev.get("sha256") == sha,
        })
    missing = any(a.is_pdf and a.problem == "FILE_MISSING_ON_DISK" for a in item.attachments)
    return primary, (sha256_file(primary.path) if primary else None), out, ambiguous, missing


def plan_sync(source, mode: str, collection_key: str, include_subcollections: bool = True,
              queue_path: Optional[str] = None, library: str = "users/0",
              on_status: Optional[StatusFn] = None) -> SyncPlan:
    """Read Zotero and both databases; decide what each item needs. Writes nothing."""
    lib = library_id_text(library)
    collections = {c.key: c for c in source.list_collections()}
    if collection_key not in collections:
        raise KeyError(collection_key)
    items, skipped = source.collection_items(collection_key, include_subcollections)
    _emit(on_status, "zotero_items_read", n=len(items), skipped=len(skipped))
    db.init_db()
    conn = connect_queue(queue_path)
    try:
        maps = {r["zotero_item_key"]: dict(r) for r in conn.execute(
            "SELECT * FROM zotero_sync_map WHERE zotero_library_id = ?", (lib,))}
    finally:
        conn.close()
    index = PaperIndex(_main_papers())
    plans: List[ItemPlan] = []
    for n, item in enumerate(items, start=1):
        row = maps.get(item.key)
        primary, sha, supps, ambiguous, missing = _pdf_info(item, row)
        mapped_ck = row["app_citekey"] if row and _paper_exists(row["app_citekey"]) else None
        if row and row["app_citekey"] and not mapped_ck:
            m = Match("TIER1_ZOTERO_KEY", row["app_citekey"])      # reserved key, PDF not imported yet
        else:
            m = index.match(item.doi_norm, sha or "", item.zotero_citekey, item.title, item.first_author,
                            item.year, mapped_ck)
        p = ItemPlan(item, row, m, primary, sha, supps, ambiguous, missing and not primary)
        if row and row["app_citekey"]:
            p.action = "update"
        elif m.tier == "TIER3_FUZZY":
            p.action = "fuzzy"
        elif m.automatic:
            p.action = "link"
        elif primary:
            p.action = "import"
            index.add({"citekey": f"__planned_{item.key}", "doi": item.doi, "sha256": sha,
                       "title": item.title, "first_author": item.first_author, "year": item.year})
        else:
            p.action = "file_missing" if missing else "no_pdf"
        if p.action == "link" and str(m.citekey).startswith("__planned_"):
            p.action = "duplicate_in_zotero"       # two Zotero items for one paper in this run
        plans.append(p)
        _emit(on_status, "zotero_item_planned", i=n, n=len(items))
    seen = {i.key for i in items}
    removed = [r for k, r in maps.items() if k not in seen
               and collection_key in json.loads(r["active_collection_keys_json"])]
    states = {}
    for r in removed:
        try:
            states[r["zotero_item_key"]] = source.item_state(r["zotero_item_key"])
        except Exception:
            states[r["zotero_item_key"]] = "present"
    return SyncPlan(lib, collection_key, collections[collection_key].name, include_subcollections, mode,
                    getattr(source, "library_version", None), plans, skipped, removed, states)


# ====================================================================== apply
def _import_pdf(citekey: str, item: ZoteroItem, primary, sha: str, papers_dir: Path) -> None:
    """Same steps as a manual upload in ui/classic_tools.py: copy -> ingest pages -> save metadata."""
    papers_dir.mkdir(parents=True, exist_ok=True)
    dest = papers_dir / f"{citekey}.pdf"
    shutil.copyfile(primary.path, dest)            # the Zotero file is only read
    ingest_pdf(str(dest), citekey)
    db.save_paper_meta(citekey, item.first_author or "Unknown", item.year, item.title or "", item.doi_norm,
                       sha, "zotero", item.journal or "", item.authors, primary.path)


def _choose_citekey(item: ZoteroItem, taken: set) -> Tuple[str, str]:
    """(citekey, citekey_source). The Zotero/BBT key when it is valid and free, else Surname_Year."""
    zk = item.zotero_citekey
    if _valid_key(zk) and zk.lower() not in {t.lower() for t in taken}:
        return zk, item.citekey_source
    return make_citekey(item.first_author or "Unknown", item.year, taken), "APP_GENERATED"


def _taken_keys(conn) -> set:
    keys = set(db.existing_citekeys())
    keys |= {r[0] for r in conn.execute("SELECT app_citekey FROM zotero_sync_map WHERE app_citekey IS NOT NULL")}
    return keys


def _fill_empty_meta(citekey: str, item: ZoteroItem) -> None:
    """For a paper that existed before Zotero: fill only EMPTY fields, never overwrite."""
    p = db.get_paper(citekey) or {}
    doi = p.get("doi") or ""
    if not doi and item.doi_norm and not db.doi_owner(item.doi_norm, citekey):
        doi = item.doi_norm
    db.update_paper_info(citekey, p.get("title") or item.title, p.get("authors") or item.authors,
                         p.get("year") or item.year, p.get("journal") or item.journal, doi)


def _push_meta(citekey: str, item: ZoteroItem) -> bool:
    """Metadata changed in Zotero: copy title/authors/year/journal/DOI. Returns False on DOI conflict."""
    p = db.get_paper(citekey) or {}
    doi, ok = item.doi_norm or (p.get("doi") or ""), True
    if item.doi_norm and db.doi_owner(item.doi_norm, citekey):
        doi, ok = p.get("doi") or "", False
    db.update_paper_info(citekey, item.title or p.get("title") or "", item.authors or p.get("authors") or "",
                         item.year or p.get("year"), item.journal or p.get("journal") or "", doi)
    return ok


def _pdf_flag(p: ItemPlan, extracted: bool, prev_flag: Optional[str], primary_changed: bool) -> str:
    if p.missing_file or (p.map_row and p.map_row.get("primary_pdf_sha256") and not p.primary):
        return "FILE_MISSING_ON_DISK"
    if not p.primary:
        return "NO_PDF_ATTACHED"
    if primary_changed or prev_flag in STICKY_FLAGS:
        return "PRIMARY_PDF_CHANGED"
    if p.ambiguous:
        return "AMBIGUOUS_PRIMARY"
    if extracted and any(not s["extracted_flag"] for s in p.supplements):
        return "SUPPLEMENT_ADDED"
    return "OK"


def apply_sync(plan: SyncPlan, decisions: Optional[Dict[str, str]] = None, papers_dir="data/papers",
               queue_path: Optional[str] = None, on_status: Optional[StatusFn] = None) -> Dict:
    """Write the plan. Returns the run counts (+ run_id, status, lists of keys needing the user)."""
    decisions = decisions or {}
    papers_dir = Path(papers_dir)
    conn = connect_queue(queue_path)
    run_id, now = uuid.uuid4().hex, _now()
    prev = conn.execute(
        """SELECT new_library_version FROM zotero_sync_runs WHERE zotero_library_id = ? AND
           zotero_collection_key = ? AND status IN ('COMPLETED', 'PARTIAL_WITH_CONFLICTS')
           ORDER BY started_at DESC, rowid DESC LIMIT 1""", (plan.library_id, plan.collection_key)).fetchone()
    with conn:
        conn.execute(
            """INSERT INTO zotero_sync_runs (run_id, zotero_library_id, zotero_collection_key,
               collection_name_snapshot, include_subcollections, connector_mode, since_library_version,
               status, items_scanned, started_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'RUNNING', ?, ?)""",
            (run_id, plan.library_id, plan.collection_key, plan.collection_name, int(plan.include_subcollections),
             plan.mode, prev[0] if prev else None, len(plan.items), now))
    c = {"items_scanned": len(plan.items), "items_added": 0, "items_updated": 0, "items_unlinked": 0,
         "items_pending_decision": 0}
    report = {"fuzzy_pending": [], "citekey_drift": [], "auto_renamed": [], "pdf_changed": [],
              "supplement_added": [], "file_missing": [], "doi_conflict": [], "duplicate_in_zotero": [],
              "linked": [], "imported": [], "no_pdf": []}
    try:
        for n, p in enumerate(plan.items, start=1):
            _apply_item(conn, plan, p, decisions.get(p.item.key), papers_dir, run_id, c, report)
            _emit(on_status, "zotero_item_applied", i=n, n=len(plan.items))
        for r in plan.removed:
            keys = [k for k in json.loads(r["active_collection_keys_json"]) if k != plan.collection_key]
            status = r["membership_status"]
            if not keys:
                status = "ZOTERO_TRASHED" if plan.removed_state.get(r["zotero_item_key"]) == "trashed" \
                    else "UNLINKED_FROM_COLLECTION"
            with conn:
                conn.execute("""UPDATE zotero_sync_map SET active_collection_keys_json = ?, membership_status = ?,
                                last_sync_run_id = ?, updated_at = ? WHERE sync_map_id = ?""",
                             (json.dumps(keys), status, run_id, _now(), r["sync_map_id"]))
            c["items_unlinked"] += 1
        status = "PARTIAL_WITH_CONFLICTS" if c["items_pending_decision"] else "COMPLETED"
        error = None
    except Exception as e:                            # keep what was written; record the failure
        status, error = "FAILED", f"{type(e).__name__}: {e}"
    with conn:
        conn.execute(
            """UPDATE zotero_sync_runs SET status = ?, new_library_version = ?, items_added = ?, items_updated = ?,
               items_unlinked = ?, items_pending_decision = ?, error_summary = ?, finished_at = ? WHERE run_id = ?""",
            (status, plan.library_version, c["items_added"], c["items_updated"], c["items_unlinked"],
             c["items_pending_decision"], error, _now(), run_id))
    conn.close()
    _emit(on_status, "zotero_sync_done", status=status, **c)
    return {"run_id": run_id, "status": status, "error": error, **c, **report}


def _write_map(conn, plan: SyncPlan, p: ItemPlan, run_id: str, **cols) -> None:
    item, row = p.item, p.map_row
    active = json.loads(row["active_collection_keys_json"]) if row else []
    if plan.collection_key not in active:
        active.append(plan.collection_key)
    base = {
        "zotero_citekey": item.zotero_citekey or None, "doi_normalized": item.doi_norm or None,
        "metadata_fingerprint": metadata_fingerprint(item),
        "active_collection_keys_json": json.dumps(active), "membership_status": "ACTIVE",
        "primary_attachment_key": p.primary.key if p.primary else (row or {}).get("primary_attachment_key"),
        "primary_pdf_path": p.primary.path if p.primary else (row or {}).get("primary_pdf_path"),
        "primary_pdf_sha256": p.primary_sha or (row or {}).get("primary_pdf_sha256"),
        "supplement_attachments_json": json.dumps(p.supplements, ensure_ascii=False),
        "zotero_item_version": item.version, "last_sync_run_id": run_id, "updated_at": _now(),
    }
    base.update(cols)
    with conn:
        if row:
            sets = ", ".join(f"{k} = ?" for k in base)
            conn.execute(f"UPDATE zotero_sync_map SET {sets} WHERE sync_map_id = ?", (*base.values(), row["sync_map_id"]))
        else:
            base.update(sync_map_id=uuid.uuid4().hex, zotero_library_id=plan.library_id, zotero_item_key=item.key)
            base.setdefault("citekey_source", item.citekey_source)
            base.setdefault("citekey_status", "SYNCED")
            base.setdefault("dedup_match_tier", "NEW")
            base.setdefault("pdf_sync_flag", "OK")
            cols_sql = ", ".join(base)
            conn.execute(f"INSERT INTO zotero_sync_map ({cols_sql}) VALUES ({', '.join('?' * len(base))})",
                         tuple(base.values()))


def _apply_item(conn, plan: SyncPlan, p: ItemPlan, decision: Optional[str], papers_dir: Path,
                run_id: str, c: Dict, report: Dict) -> None:
    item = p.item
    action = p.action
    if action == "fuzzy":
        if decision == "merge":
            action = "link"
        elif decision == "new":
            action = "import" if p.primary else ("file_missing" if p.missing_file else "no_pdf")
        else:
            _write_map(conn, plan, p, run_id, app_citekey=None, membership_status="FUZZY_PENDING_CONFIRM",
                       fuzzy_candidate_citekey=p.match.citekey, fuzzy_score=round(p.match.score, 4),
                       pdf_sync_flag=_pdf_flag(p, False, None, False))
            c["items_pending_decision"] += 1
            report["fuzzy_pending"].append(item.key)
            return
    if action == "duplicate_in_zotero":
        report["duplicate_in_zotero"].append(item.key)
        return

    if action == "link":
        ck = p.match.citekey
        if conn.execute("SELECT 1 FROM zotero_sync_map WHERE app_citekey = ?", (ck,)).fetchone():
            report["duplicate_in_zotero"].append(item.key)     # another Zotero item already owns it
            return
        tier = "TIER3_FUZZY_CONFIRMED" if p.match.tier == "TIER3_FUZZY" else p.match.tier
        _fill_empty_meta(ck, item)
        same = (item.zotero_citekey or "").lower() == ck.lower()
        flag = _pdf_flag(p, is_extracted(ck), None, False)
        c["items_pending_decision"] += flag == "AMBIGUOUS_PRIMARY"
        _write_map(conn, plan, p, run_id, app_citekey=ck, dedup_match_tier=tier,
                   citekey_source=item.citekey_source if same else "APP_GENERATED",
                   citekey_status="SYNCED" if same or not item.zotero_citekey else "PINNED_LOCAL",
                   fuzzy_candidate_citekey=None, fuzzy_score=None, pdf_sync_flag=flag)
        report["linked"].append((item.key, ck, tier))
        return

    if action in ("import", "no_pdf", "file_missing"):
        ck, source = _choose_citekey(item, _taken_keys(conn))
        if action == "import":
            _import_pdf(ck, item, p.primary, p.primary_sha, papers_dir)
            c["items_added"] += 1
            report["imported"].append((item.key, ck))
        elif action == "no_pdf":
            report["no_pdf"].append((item.key, ck))
        else:
            report["file_missing"].append(item.key)
        flag = _pdf_flag(p, False, None, False)
        c["items_pending_decision"] += flag == "AMBIGUOUS_PRIMARY"
        _write_map(conn, plan, p, run_id, app_citekey=ck, citekey_source=source, citekey_status="SYNCED",
                   dedup_match_tier="NEW", fuzzy_candidate_citekey=None, fuzzy_score=None, pdf_sync_flag=flag)
        return

    # ---------------------------------------------------------------- update (already mapped)
    row = p.map_row
    ck = row["app_citekey"]
    changed = False
    in_main = _paper_exists(ck)
    cols: Dict = {}
    # PDF: first primary for a reserved (NO_PDF / missing) paper -> import now
    primary_changed = False
    if not in_main and p.primary:
        _import_pdf(ck, item, p.primary, p.primary_sha, papers_dir)
        in_main, changed = True, True
        c["items_added"] += 1
        report["imported"].append((item.key, ck))
    elif in_main and p.primary and row["primary_pdf_sha256"] and p.primary_sha != row["primary_pdf_sha256"]:
        changed = True
        if is_extracted(ck):
            primary_changed = True                   # keep old pages/results; ask the user
            report["pdf_changed"].append((item.key, ck))
        else:                                        # nothing depends on the old pages yet
            _import_pdf(ck, item, p.primary, p.primary_sha, papers_dir)
    extracted = in_main and is_extracted(ck)
    # metadata changed in Zotero since the last sync
    if in_main and (metadata_fingerprint(item) != row["metadata_fingerprint"]
                    or (item.doi_norm or None) != row["doi_normalized"]):
        changed = True
        if not _push_meta(ck, item):
            report["doi_conflict"].append((item.key, ck))
    # citekey drift
    new_zk = item.zotero_citekey
    if row["citekey_status"] != "PINNED_LOCAL" and new_zk and new_zk != (row["zotero_citekey"] or "") \
            and new_zk != ck:
        changed = True
        taken = {k.lower() for k in _taken_keys(conn) if k != ck}
        can_auto = (row["dedup_match_tier"] == "NEW" and not extracted and _valid_key(new_zk)
                    and new_zk.lower() not in taken)
        if can_auto:
            if in_main:
                db.rename_paper(ck, new_zk, papers_dir)
            cols.update(app_citekey=new_zk, citekey_status="SYNCED", pending_zotero_citekey=None,
                        citekey_source=item.citekey_source)
            report["auto_renamed"].append((item.key, ck, new_zk))
            ck = new_zk
        else:
            cols.update(citekey_status="DRIFT_NEEDS_DECISION", pending_zotero_citekey=new_zk)
            report["citekey_drift"].append((item.key, ck, new_zk))
    if row["citekey_status"] == "DRIFT_NEEDS_DECISION" and "citekey_status" not in cols:
        c["items_pending_decision"] += 1             # still waiting from an earlier sync
    elif cols.get("citekey_status") == "DRIFT_NEEDS_DECISION":
        c["items_pending_decision"] += 1
    old_supp = {s["attachment_key"] for s in json.loads(row["supplement_attachments_json"])}
    if any(s["attachment_key"] not in old_supp for s in p.supplements):
        changed = True
        if extracted:
            report["supplement_added"].append((item.key, ck))
    flag = _pdf_flag(p, extracted, row["pdf_sync_flag"], primary_changed)
    if flag == "FILE_MISSING_ON_DISK":
        report["file_missing"].append(item.key)
    if flag == "AMBIGUOUS_PRIMARY":
        c["items_pending_decision"] += 1
    if flag != row["pdf_sync_flag"]:
        changed = True
    if row["membership_status"] != "ACTIVE" or plan.collection_key not in json.loads(row["active_collection_keys_json"]):
        changed = changed or row["membership_status"] != "ACTIVE"
    _write_map(conn, plan, p, run_id, pdf_sync_flag=flag, **cols)
    if changed:
        c["items_updated"] += 1


def sync_collection(source, mode: str, collection_key: str, include_subcollections: bool = True,
                    decisions: Optional[Dict[str, str]] = None, papers_dir="data/papers",
                    queue_path: Optional[str] = None, on_status: Optional[StatusFn] = None) -> Dict:
    plan = plan_sync(source, mode, collection_key, include_subcollections, queue_path, on_status=on_status)
    return apply_sync(plan, decisions, papers_dir, queue_path, on_status)


# ====================================================================== user actions
def _map_row(conn, item_key: str, library_id: str = "user_0") -> Dict:
    row = conn.execute("SELECT * FROM zotero_sync_map WHERE zotero_library_id = ? AND zotero_item_key = ?",
                       (library_id, item_key)).fetchone()
    if not row:
        raise KeyError(item_key)
    return dict(row)


def keep_local_citekey(item_key: str, queue_path: Optional[str] = None, library_id: str = "user_0") -> None:
    """'Keep the old citekey' button: later syncs ignore citekey differences for this paper."""
    conn = connect_queue(queue_path)
    try:
        row = _map_row(conn, item_key, library_id)
        with conn:
            conn.execute("""UPDATE zotero_sync_map SET citekey_status = 'PINNED_LOCAL', pending_zotero_citekey = NULL,
                            updated_at = ? WHERE sync_map_id = ?""", (_now(), row["sync_map_id"]))
    finally:
        conn.close()


def rename_citekey_everywhere(item_key: str, papers_dir="data/papers", new_citekey: Optional[str] = None,
                              queue_path: Optional[str] = None, effects_path: Optional[str] = None,
                              library_id: str = "user_0") -> Dict:
    """'Rename everywhere' button (multi-database ordered rename, contract section 4):
      1 pre-check (valid, not used by another paper or map row) + write-ahead intent row
      2 main DB: papers, pages, relationships, PDF copy (core.db.rename_paper, one transaction)
      3 effect labels sidecar (<main>_effects.db): citekey moved, then effect_store.sync_from_db
        recomputes relation_fingerprint by relation_id + row_no, keeping every manual override
      4 queue_state.db: app_citekey = new, pending cleared, SYNCED; intent closed
      5 (Gap Card history snapshots do not exist yet; citekey_renames keeps the old -> new history,
        see renamed_citekeys())
    Safe to resume after a crash: resume_open_renames()."""
    conn = connect_queue(queue_path)
    try:
        row = _map_row(conn, item_key, library_id)
        old, new = row["app_citekey"], (new_citekey or row["pending_zotero_citekey"] or "").strip()
        if not _valid_key(new):
            raise ValueError("bad_id")
        if new.lower() in {k.lower() for k in _taken_keys(conn) if k != old}:
            raise ValueError("id_taken")
        intent = uuid.uuid4().hex
        with conn:
            conn.execute("""INSERT INTO citekey_renames (intent_id, sync_map_id, old_citekey, new_citekey, step_done,
                            status, started_at) VALUES (?, ?, ?, ?, 1, 'OPEN', ?)""",
                         (intent, row["sync_map_id"], old, new, _now()))
    finally:
        conn.close()
    return _finish_rename(intent, papers_dir, queue_path, effects_path)


def _finish_rename(intent_id: str, papers_dir, queue_path: Optional[str], effects_path: Optional[str]) -> Dict:
    from core import effect_store
    conn = connect_queue(queue_path)
    try:
        it = dict(conn.execute("SELECT * FROM citekey_renames WHERE intent_id = ?", (intent_id,)).fetchone())
        old, new = it["old_citekey"], it["new_citekey"]
        out = {"old": old, "new": new, "pages": 0, "relationships": 0, "effect_labels": 0, "manual_kept": 0}
        if it["step_done"] < 2:                                         # step 2: main database
            if _paper_exists(old):
                res = db.rename_paper(old, new, Path(papers_dir))
                out.update(pages=res["pages"], relationships=res["relationships"])
            with conn:
                conn.execute("UPDATE citekey_renames SET step_done = 2 WHERE intent_id = ?", (intent_id,))
        if it["step_done"] < 3:                                         # step 3: effect labels
            store = effects_path or effect_store.default_store_path()
            if Path(store).exists():
                econn = effect_store.connect(store)
                try:
                    with econn:
                        out["effect_labels"] = econn.execute(
                            "UPDATE relation_effects SET citekey = ? WHERE citekey = ?", (new, old)).rowcount
                        econn.execute("UPDATE mediation_triads SET citekey = ? WHERE citekey = ?", (new, old))
                finally:
                    econn.close()
                stats = effect_store.sync_from_db(store_path=store, citekeys=[new])
                out["manual_kept"] = stats.get("kept_manual", 0)
            with conn:
                conn.execute("UPDATE citekey_renames SET step_done = 3 WHERE intent_id = ?", (intent_id,))
        with conn:                                                      # step 4: queue_state.db
            if it["sync_map_id"]:
                conn.execute("""UPDATE zotero_sync_map SET app_citekey = ?, citekey_status = 'SYNCED',
                                pending_zotero_citekey = NULL, updated_at = ? WHERE sync_map_id = ?""",
                             (new, _now(), it["sync_map_id"]))
            conn.execute("""UPDATE citekey_renames SET step_done = 4, status = 'DONE', finished_at = ?
                            WHERE intent_id = ?""", (_now(), intent_id))
        return out
    finally:
        conn.close()


def resume_open_renames(papers_dir="data/papers", queue_path: Optional[str] = None,
                        effects_path: Optional[str] = None) -> List[Dict]:
    """Call at app start: finish every rename that was interrupted (idempotent)."""
    conn = connect_queue(queue_path)
    try:
        ids = [r[0] for r in conn.execute("SELECT intent_id FROM citekey_renames WHERE status = 'OPEN'")]
    finally:
        conn.close()
    return [_finish_rename(i, papers_dir, queue_path, effects_path) for i in ids]


def renamed_citekeys(queue_path: Optional[str] = None) -> Dict[str, str]:
    """{old citekey: new citekey} of finished renames (for notes on old Gap Cards)."""
    conn = connect_queue(queue_path)
    try:
        return {r[0]: r[1] for r in conn.execute(
            "SELECT old_citekey, new_citekey FROM citekey_renames WHERE status = 'DONE' ORDER BY started_at")}
    finally:
        conn.close()


def swap_primary(item_key: str, attachment_key: str, queue_path: Optional[str] = None,
                 library_id: str = "user_0") -> None:
    """1-click swap: make a supplement the primary PDF; the old primary becomes a supplement that
    later syncs never promote again (MANUAL_USER_SWAP). Takes effect at the next sync."""
    conn = connect_queue(queue_path)
    try:
        row = _map_row(conn, item_key, library_id)
        supps = json.loads(row["supplement_attachments_json"])
        new = next((s for s in supps if s["attachment_key"] == attachment_key), None)
        if new is None:
            raise KeyError(attachment_key)
        supps = [s for s in supps if s["attachment_key"] != attachment_key]
        if row["primary_attachment_key"]:
            supps.append({"attachment_key": row["primary_attachment_key"], "path": row["primary_pdf_path"],
                          "sha256": row["primary_pdf_sha256"], "title": "", "role_source": "MANUAL_USER_SWAP",
                          "is_manual_override": True, "extracted_flag": False})
        with conn:
            conn.execute("""UPDATE zotero_sync_map SET primary_attachment_key = ?, primary_pdf_path = ?,
                            supplement_attachments_json = ?, pdf_sync_flag = 'OK', updated_at = ?
                            WHERE sync_map_id = ?""",
                         (attachment_key, new["path"], json.dumps(supps, ensure_ascii=False), _now(),
                          row["sync_map_id"]))
    finally:
        conn.close()


def mark_supplement_extracted(item_key: str, attachment_key: str, queue_path: Optional[str] = None,
                              library_id: str = "user_0") -> None:
    conn = connect_queue(queue_path)
    try:
        row = _map_row(conn, item_key, library_id)
        supps = json.loads(row["supplement_attachments_json"])
        for s in supps:
            if s["attachment_key"] == attachment_key:
                s["extracted_flag"] = True
        flag = row["pdf_sync_flag"]
        if flag == "SUPPLEMENT_ADDED" and all(s["extracted_flag"] for s in supps):
            flag = "OK"
        with conn:
            conn.execute("""UPDATE zotero_sync_map SET supplement_attachments_json = ?, pdf_sync_flag = ?,
                            updated_at = ? WHERE sync_map_id = ?""",
                         (json.dumps(supps, ensure_ascii=False), flag, _now(), row["sync_map_id"]))
    finally:
        conn.close()


def clear_pdf_flag(item_key: str, queue_path: Optional[str] = None, library_id: str = "user_0") -> None:
    """After the user re-extracted a paper whose primary PDF changed."""
    conn = connect_queue(queue_path)
    try:
        row = _map_row(conn, item_key, library_id)
        with conn:
            conn.execute("UPDATE zotero_sync_map SET pdf_sync_flag = 'OK', updated_at = ? WHERE sync_map_id = ?",
                         (_now(), row["sync_map_id"]))
    finally:
        conn.close()


def pending_supplements(queue_path: Optional[str] = None) -> List[Dict]:
    """Supplements not extracted yet, per paper: input of the future 'extract new appendix only'
    button (the chunk queue that runs it does not exist yet)."""
    conn = connect_queue(queue_path)
    try:
        out = []
        for r in conn.execute("SELECT * FROM zotero_sync_map WHERE app_citekey IS NOT NULL"):
            todo = [s for s in json.loads(r["supplement_attachments_json"]) if not s["extracted_flag"]]
            if todo:
                out.append({"citekey": r["app_citekey"], "item_key": r["zotero_item_key"], "supplements": todo})
        return out
    finally:
        conn.close()


def collection_citekeys(collection_key: str, queue_path: Optional[str] = None) -> List[str]:
    """Citekeys of papers that are still in this Zotero collection (for a collection filter)."""
    conn = connect_queue(queue_path)
    try:
        return sorted(r["app_citekey"] for r in conn.execute(
            "SELECT app_citekey, active_collection_keys_json FROM zotero_sync_map WHERE app_citekey IS NOT NULL")
            if collection_key in json.loads(r["active_collection_keys_json"]))
    finally:
        conn.close()


def map_rows(queue_path: Optional[str] = None) -> List[Dict]:
    conn = connect_queue(queue_path)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM zotero_sync_map ORDER BY updated_at")]
    finally:
        conn.close()


def runs(queue_path: Optional[str] = None) -> List[Dict]:
    conn = connect_queue(queue_path)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM zotero_sync_runs ORDER BY started_at, rowid")]
    finally:
        conn.close()
