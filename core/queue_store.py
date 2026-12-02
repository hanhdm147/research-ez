# core/queue_store.py
"""queue_state.db: tables and paper-level transitions of the background extraction queue.

Kept in its own SQLite file (separate from research_gap.db and from the Zotero sidecar), so
the worker can checkpoint every chunk without touching the research database. The research
database only receives data at the EXTRACTING -> EXTRACTED step, through an injected
`committer` (see core/queue_worker.py).

paper_jobs.status (6 operational states):
    INGESTED -> QUEUED -> EXTRACTING -> EXTRACTED
                                     -> FAILED        (recoverable, retry by hand)
    INGESTED/QUEUED/EXTRACTING       -> DEAD_LETTER   (non-recoverable)
    FAILED/DEAD_LETTER -> QUEUED     (retry_failed_job)
    EXTRACTED -> QUEUED              (supplement_only / full_reextract)
REVIEWED / NORMALIZED are not stored here: they are derived from the research database.

chunk_tasks.status: SKIPPED_LOW_SIGNAL, PENDING, LEASED, RETRY_WAIT, DONE, FAILED.
worker_runtime.state: OFFLINE, IDLE, RUNNING, PAUSED_USER, PAUSED_DAILY_QUOTA, PAUSED_AUTH_BILLING.

All functions take `now` (epoch seconds) so tests can drive a simulated clock.
"""

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

# paper_jobs states
INGESTED, QUEUED, EXTRACTING, EXTRACTED, FAILED, DEAD_LETTER = (
    "INGESTED", "QUEUED", "EXTRACTING", "EXTRACTED", "FAILED", "DEAD_LETTER")
# chunk_tasks states
SKIPPED, PENDING, LEASED, RETRY_WAIT, DONE, CHUNK_FAILED = (
    "SKIPPED_LOW_SIGNAL", "PENDING", "LEASED", "RETRY_WAIT", "DONE", "FAILED")
OPEN_CHUNK_STATES = (PENDING, LEASED, RETRY_WAIT)
# pdf_sync_flag values that block queueing
NO_PDF_ATTACHED, FILE_MISSING_ON_DISK = "NO_PDF_ATTACHED", "FILE_MISSING_ON_DISK"
# job modes
MODE_FULL, MODE_SUPPLEMENT, MODE_REEXTRACT = "FULL", "SUPPLEMENT_ONLY", "FULL_REEXTRACT"

SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_jobs (
    job_id INTEGER PRIMARY KEY AUTOINCREMENT,
    citekey TEXT NOT NULL UNIQUE,
    pdf_path TEXT,
    file_sha256 TEXT,
    pdf_sync_flag TEXT,
    status TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'FULL',
    batch INTEGER NOT NULL DEFAULT 1,
    total_chunks INTEGER NOT NULL DEFAULT 0,
    completed_chunks INTEGER NOT NULL DEFAULT 0,
    failed_chunks INTEGER NOT NULL DEFAULT 0,
    audited INTEGER NOT NULL DEFAULT 0,
    audit_warning_count INTEGER NOT NULL DEFAULT 0,
    warning_flags TEXT NOT NULL DEFAULT '[]',
    last_error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS chunk_tasks (
    chunk_id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES paper_jobs(job_id),
    batch INTEGER NOT NULL DEFAULT 1,
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    est_tokens INTEGER NOT NULL DEFAULT 0,
    table_ref TEXT,
    status TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    throttle_retries INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 4,
    is_targeted_retry INTEGER NOT NULL DEFAULT 0,
    next_retry_at REAL,
    lease_owner TEXT,
    lease_expires_at REAL,
    error_code TEXT,
    last_error TEXT,
    raw_output_json TEXT,
    served_model TEXT,
    excluded_models TEXT NOT NULL DEFAULT '[]',
    json_fail_model TEXT,
    json_fail_count INTEGER NOT NULL DEFAULT 0,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunk_status ON chunk_tasks(status, archived, next_retry_at);
CREATE INDEX IF NOT EXISTS idx_chunk_job ON chunk_tasks(job_id, archived);
CREATE TABLE IF NOT EXISTS table_audits (
    job_id INTEGER NOT NULL,
    table_ref TEXT NOT NULL,
    targeted_retry_used INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_id, table_ref)
);
CREATE TABLE IF NOT EXISTS worker_runtime (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    state TEXT NOT NULL DEFAULT 'OFFLINE',
    control_signal TEXT,
    worker_id TEXT,
    heartbeat_at REAL,
    resume_after_at REAL,
    global_wait_until REAL,
    last_error TEXT,
    updated_at REAL
);
CREATE TABLE IF NOT EXISTS model_cooldowns (
    model_id TEXT PRIMARY KEY,
    until REAL NOT NULL,
    reason TEXT,
    strikes INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS api_quota_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    model_id TEXT,
    status INTEGER,
    chunk_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_ledger_at ON api_quota_ledger(at);
"""


class QueueTransitionError(RuntimeError):
    """A transition was asked whose guard is not met."""


class DuplicateCitekey(QueueTransitionError):
    pass


class ChunkingError(Exception):
    """Raised by a chunker; `code` decides DEAD_LETTER (non-recoverable) or FAILED."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


# chunk spec produced by a chunker: {"kind", "payload", "est_tokens"?, "table_ref"?, "low_signal"?}
Chunker = Callable[[Dict[str, Any]], List[Dict[str, Any]]]


def connect(path, busy_timeout_ms: int = 5000) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=busy_timeout_ms / 1000.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    init_queue_db(conn)
    return conn


def init_queue_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO worker_runtime (id, state) VALUES (1, 'OFFLINE')")


class _Tx:
    """BEGIN IMMEDIATE ... COMMIT / ROLLBACK (the connection is in autocommit mode)."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def __enter__(self):
        self.conn.execute("BEGIN IMMEDIATE")
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        self.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        return False


def tx(conn: sqlite3.Connection) -> _Tx:
    return _Tx(conn)


def file_sha256(path) -> Optional[str]:
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def get_job(conn, job_id: int) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM paper_jobs WHERE job_id = ?", (job_id,)).fetchone()
    if row is None:
        raise QueueTransitionError(f"job {job_id} does not exist")
    return dict(row)


def chunks(conn, job_id: int, include_archived: bool = False) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM chunk_tasks WHERE job_id = ?" + ("" if include_archived else " AND archived = 0")
    return [dict(r) for r in conn.execute(sql + " ORDER BY chunk_id", (job_id,))]


def runtime(conn) -> Dict[str, Any]:
    return dict(conn.execute("SELECT * FROM worker_runtime WHERE id = 1").fetchone())


def set_runtime(conn, now: float, **fields) -> None:
    fields["updated_at"] = now
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE worker_runtime SET {cols} WHERE id = 1", tuple(fields.values()))


def recount(conn, job_id: int, now: float) -> None:
    conn.execute(
        """UPDATE paper_jobs SET
             total_chunks = (SELECT COUNT(*) FROM chunk_tasks WHERE job_id = :j AND archived = 0
                             AND status != 'SKIPPED_LOW_SIGNAL'),
             completed_chunks = (SELECT COUNT(*) FROM chunk_tasks WHERE job_id = :j AND archived = 0
                                 AND status = 'DONE'),
             failed_chunks = (SELECT COUNT(*) FROM chunk_tasks WHERE job_id = :j AND archived = 0
                              AND status = 'FAILED' AND is_targeted_retry = 0),
             updated_at = :now
           WHERE job_id = :j""", {"j": job_id, "now": now})


def _set_job(conn, job_id: int, now: float, **fields) -> None:
    fields["updated_at"] = now
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE paper_jobs SET {cols} WHERE job_id = ?", (*fields.values(), job_id))


def insert_chunks(conn, job_id: int, specs: Iterable[Dict[str, Any]], now: float, batch: int,
                  max_attempts: int = 4, start_seq: int = 0) -> int:
    n = 0
    for i, s in enumerate(specs):
        payload = str(s.get("payload") or "")
        if not payload.strip():
            continue
        status = SKIPPED if s.get("low_signal") else PENDING
        conn.execute(
            """INSERT INTO chunk_tasks (job_id, batch, seq, kind, payload, payload_hash, est_tokens,
                   table_ref, status, max_attempts, is_targeted_retry, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (job_id, batch, start_seq + i, s.get("kind", "BODY_TEXT"), payload,
             hashlib.sha256(payload.encode("utf-8")).hexdigest(),
             int(s.get("est_tokens") or len(payload) // 4), s.get("table_ref"), status,
             int(s.get("max_attempts", max_attempts)), int(bool(s.get("is_targeted_retry"))), now, now))
        n += 1
    return n


# ---------------------------------------------------------------- paper transitions

def ingest_paper(conn, citekey: str, pdf_path: Optional[str], now: float,
                 pdf_sync_flag: Optional[str] = None) -> int:
    """(new) -> INGESTED. No API call. A missing PDF needs pdf_sync_flag=NO_PDF_ATTACHED."""
    if conn.execute("SELECT 1 FROM paper_jobs WHERE citekey = ?", (citekey,)).fetchone():
        raise DuplicateCitekey(f"citekey '{citekey}' is already in the queue")
    sha = file_sha256(pdf_path) if pdf_path else None
    if sha is None and pdf_sync_flag != NO_PDF_ATTACHED:
        raise QueueTransitionError("no readable PDF: pass pdf_sync_flag='NO_PDF_ATTACHED'")
    cur = conn.execute(
        """INSERT INTO paper_jobs (citekey, pdf_path, file_sha256, pdf_sync_flag, status,
               created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (citekey, pdf_path, sha, pdf_sync_flag, INGESTED, now, now))
    return int(cur.lastrowid)


def dead_letter(conn, job_id: int, code: str, now: float, detail: str = "") -> None:
    job = get_job(conn, job_id)
    if job["status"] not in (INGESTED, QUEUED, EXTRACTING):
        raise QueueTransitionError(f"cannot dead-letter a job in {job['status']}")
    _set_job(conn, job_id, now, status=DEAD_LETTER, last_error=f"{code}: {detail}" if detail else code)


def _chunk_job(conn, job: Dict[str, Any], chunker: Chunker, now: float, batch: int,
               non_recoverable: Iterable[str], max_attempts: int) -> None:
    """Run the local chunker and create chunk_tasks; errors -> DEAD_LETTER / exception."""
    if not job["pdf_path"] or not Path(job["pdf_path"]).is_file():
        _set_job(conn, job["job_id"], now, status=DEAD_LETTER, last_error=FILE_MISSING_ON_DISK)
        return
    try:
        specs = chunker(job)
    except ChunkingError as e:
        if e.code in set(non_recoverable):
            _set_job(conn, job["job_id"], now, status=DEAD_LETTER, last_error=str(e))
            return
        raise QueueTransitionError(f"chunking failed: {e}") from e
    with tx(conn):
        start = conn.execute("SELECT COALESCE(MAX(seq) + 1, 0) FROM chunk_tasks WHERE job_id = ?",
                             (job["job_id"],)).fetchone()[0]
        insert_chunks(conn, job["job_id"], specs, now, batch, max_attempts, start)
        _set_job(conn, job["job_id"], now, status=QUEUED, batch=batch, audited=0, last_error=None)
        recount(conn, job["job_id"], now)


def enqueue_paper(conn, job_id: int, chunker: Chunker, now: float,
                  non_recoverable: Iterable[str] = (), max_attempts: int = 4) -> None:
    """INGESTED -> QUEUED: run pdf_sectioner/table_extractor/chunk_filter (the chunker) locally."""
    job = get_job(conn, job_id)
    if job["status"] != INGESTED:
        raise QueueTransitionError(f"enqueue needs INGESTED, job is {job['status']}")
    if job["pdf_sync_flag"] in (NO_PDF_ATTACHED, FILE_MISSING_ON_DISK):
        raise QueueTransitionError(f"cannot queue: {job['pdf_sync_flag']}")
    _set_job(conn, job_id, now, mode=MODE_FULL)
    _chunk_job(conn, job, chunker, now, job["batch"], non_recoverable, max_attempts)


def retry_failed_job(conn, job_id: int, now: float, chunker: Optional[Chunker] = None,
                     non_recoverable: Iterable[str] = (), max_attempts: int = 4) -> None:
    """FAILED / DEAD_LETTER -> QUEUED. FAILED chunks go back to PENDING with attempt_count 0;
    DONE chunks are kept (no API call is repeated). A job without chunks is chunked again."""
    job = get_job(conn, job_id)
    if job["status"] not in (FAILED, DEAD_LETTER):
        raise QueueTransitionError(f"retry needs FAILED or DEAD_LETTER, job is {job['status']}")
    if not job["pdf_path"] or not Path(job["pdf_path"]).is_file():
        raise QueueTransitionError(FILE_MISSING_ON_DISK)
    if not chunks(conn, job_id):
        if chunker is None:
            raise QueueTransitionError("job has no chunks: pass a chunker")
        _chunk_job(conn, job, chunker, now, job["batch"], non_recoverable, max_attempts)
        return
    with tx(conn):
        conn.execute(
            """UPDATE chunk_tasks SET status = 'PENDING', attempt_count = 0, throttle_retries = 0,
                   next_retry_at = NULL, error_code = NULL, excluded_models = '[]',
                   json_fail_model = NULL, json_fail_count = 0, updated_at = ?
               WHERE job_id = ? AND archived = 0 AND status = 'FAILED'""", (now, job_id))
        _set_job(conn, job_id, now, status=QUEUED, audited=0, last_error=None)
        recount(conn, job_id, now)


def supplement_only(conn, job_id: int, appendix_specs: List[Dict[str, Any]], now: float,
                    max_attempts: int = 4) -> int:
    """EXTRACTED -> QUEUED (SUPPLEMENT_ONLY): keep every DONE body chunk, add appendix chunks only."""
    job = get_job(conn, job_id)
    if job["status"] != EXTRACTED:
        raise QueueTransitionError(f"supplement needs EXTRACTED, job is {job['status']}")
    if not appendix_specs:
        raise QueueTransitionError("no new appendix file to extract")
    batch = job["batch"] + 1
    with tx(conn):
        start = conn.execute("SELECT COALESCE(MAX(seq) + 1, 0) FROM chunk_tasks WHERE job_id = ?",
                             (job_id,)).fetchone()[0]
        specs = [dict(s, kind=s.get("kind") or "APPENDIX_TEXT") for s in appendix_specs]
        n = insert_chunks(conn, job_id, specs, now, batch, max_attempts, start)
        _set_job(conn, job_id, now, status=QUEUED, mode=MODE_SUPPLEMENT, batch=batch, audited=0)
        recount(conn, job_id, now)
    return n


def full_reextract(conn, job_id: int, chunker: Chunker, now: float,
                   non_recoverable: Iterable[str] = (), max_attempts: int = 4) -> None:
    """EXTRACTED -> QUEUED (FULL_REEXTRACT): archive old chunks, chunk the PDF again.
    Restoring manual labels by relation_fingerprint is done by the committer (local follow-up)."""
    job = get_job(conn, job_id)
    if job["status"] != EXTRACTED:
        raise QueueTransitionError(f"re-extract needs EXTRACTED, job is {job['status']}")
    if conn.execute("SELECT 1 FROM chunk_tasks WHERE job_id = ? AND status = 'LEASED' AND archived = 0",
                    (job_id,)).fetchone():
        raise QueueTransitionError("a worker holds a lease on this job")
    with tx(conn):
        conn.execute("UPDATE chunk_tasks SET archived = 1, updated_at = ? WHERE job_id = ? AND archived = 0",
                     (now, job_id))
        conn.execute("DELETE FROM table_audits WHERE job_id = ?", (job_id,))
        _set_job(conn, job_id, now, mode=MODE_REEXTRACT, file_sha256=file_sha256(job["pdf_path"]) or job["file_sha256"])
    job = get_job(conn, job_id)
    _chunk_job(conn, job, chunker, now, job["batch"] + 1, non_recoverable, max_attempts)


# ---------------------------------------------------------------- control (written by the UI)

def send_control(conn, signal: str, now: float) -> None:
    """The UI only writes a signal (PAUSE / STOP); the worker applies it between chunks."""
    if signal not in ("PAUSE", "STOP"):
        raise ValueError(signal)
    set_runtime(conn, now, control_signal=signal)


def resume(conn, now: float) -> None:
    """User presses RESUME (after PAUSED_USER or PAUSED_AUTH_BILLING)."""
    set_runtime(conn, now, state="RUNNING", control_signal=None, last_error=None)


def warning_flags(job: Dict[str, Any]) -> List[str]:
    try:
        return list(json.loads(job.get("warning_flags") or "[]"))
    except json.JSONDecodeError:
        return []
