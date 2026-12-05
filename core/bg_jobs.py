"""Background jobs of Research EZ Scout: slow LLM work runs in a thread so the page stays usable.

UX review 04/12 (issue 1): the Scout run and the Key Paper Reader blocked the whole page for 1-4 minutes.
A job is one row of the SQLite table `scout_jobs` (state, progress, log, cancel flag) and one Python
thread. The worker never touches st.session_state: it only writes to the table, and the page polls the
table (a fragment with run_every). Cancel is a flag checked between two items (a running LLM call cannot
be stopped half-way; the item after it is not started). No UI text here: the log holds event codes.

SYNC = True runs the work inline (tests: AppTest cannot wait for threads).
"""

from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from datetime import datetime
from typing import Callable, Dict, List, Optional

import core.db as db

SYNC = False
_THREADS: Dict[str, threading.Thread] = {}
_LOCK = threading.Lock()
FINAL = ("done", "failed", "cancelled", "interrupted")


def ensure_tables(conn=None) -> None:
    own = conn is None
    conn = conn or db.get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS scout_jobs (
        job_id TEXT PRIMARY KEY, kind TEXT, ref TEXT, total INTEGER DEFAULT 0, done INTEGER DEFAULT 0,
        current TEXT, status TEXT, error TEXT, log TEXT, result TEXT, cancel INTEGER DEFAULT 0,
        started_at TEXT, finished_at TEXT)""")
    if own:
        conn.commit()
        conn.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _update(job_id: str, **cols) -> None:
    if not cols:
        return
    with _LOCK:
        conn = db.get_connection()
        conn.execute(f"UPDATE scout_jobs SET {', '.join(k + ' = ?' for k in cols)} WHERE job_id = ?",
                     [*cols.values(), job_id])
        conn.commit()
        conn.close()


LOG_KEEP = 150   # events kept per job: the Scout chat of one run is about 30 (FB-96)


class Job:
    """Handle given to the work function: progress, log, cancel check."""

    def __init__(self, job_id: str, total: int):
        self.id = job_id
        self.total = total
        self._log: List[Dict] = []

    def step(self, done: int, current: str = "") -> None:
        _update(self.id, done=done, current=current[:200])

    def log(self, code: str, **params) -> None:
        self._log.append({"code": code, "params": params, "t": round(time.time(), 1)})
        _update(self.id, log=json.dumps(self._log[-LOG_KEEP:], ensure_ascii=False))

    def cancelled(self) -> bool:
        row = get(self.id)
        return bool(row and row.get("cancel"))


def _run(job_id: str, total: int, work: Callable[[Job], Optional[Dict]]) -> None:
    job = Job(job_id, total)
    try:
        result = work(job)
        status = "cancelled" if job.cancelled() else "done"
        _update(job_id, status=status, finished_at=_now(), result=json.dumps(result or {}, ensure_ascii=False,
                                                                                default=str))
    except Exception as e:  # noqa: BLE001 - a failed job is shown, never crashes the app
        _update(job_id, status="failed", error=f"{type(e).__name__}: {str(e)[:300]}", finished_at=_now())
        traceback.print_exc()
    finally:
        _THREADS.pop(job_id, None)


def start(kind: str, ref: str, total: int, work: Callable[[Job], Optional[Dict]]) -> str:
    """Start `work(job)` in a thread (inline when SYNC). Returns the job id."""
    ensure_tables()
    job_id = "J" + uuid.uuid4().hex[:10]
    conn = db.get_connection()
    conn.execute("INSERT INTO scout_jobs (job_id, kind, ref, total, done, status, log, started_at) "
                 "VALUES (?, ?, ?, ?, 0, 'running', '[]', ?)", (job_id, kind, ref, total, _now()))
    conn.commit()
    conn.close()
    if SYNC:
        _run(job_id, total, work)
    else:
        th = threading.Thread(target=_run, args=(job_id, total, work), daemon=True, name=f"scout-{kind}")
        _THREADS[job_id] = th
        th.start()
    return job_id


def _row(r) -> Dict:
    d = dict(r)
    d["log"] = json.loads(d.get("log") or "[]")
    d["result"] = json.loads(d.get("result") or "{}") if d.get("result") else {}
    if d.get("started_at"):
        end = datetime.fromisoformat(d["finished_at"]) if d.get("finished_at") else datetime.now()
        d["elapsed"] = max(0, int((end - datetime.fromisoformat(d["started_at"])).total_seconds()))
    return d


def get(job_id: str) -> Optional[Dict]:
    if not job_id:
        return None
    ensure_tables()
    conn = db.get_connection()
    conn.row_factory = __import__("sqlite3").Row
    r = conn.execute("SELECT * FROM scout_jobs WHERE job_id = ?", (job_id,)).fetchone()
    conn.close()
    if r is None:
        return None
    d = _row(r)
    if d["status"] == "running" and not SYNC and job_id not in _THREADS:
        # the app was restarted while the job ran: its thread is gone
        _update(job_id, status="interrupted", finished_at=_now())
        d["status"] = "interrupted"
    return d


def active(kind: Optional[str] = None, ref: Optional[str] = None) -> Optional[Dict]:
    """The newest running job (of a kind / for a ref), or None."""
    ensure_tables()
    conn = db.get_connection()
    sql, args = "SELECT job_id FROM scout_jobs WHERE status = 'running'", []
    if kind:
        sql, args = sql + " AND kind = ?", args + [kind]
    if ref:
        sql, args = sql + " AND ref = ?", args + [ref]
    ids = [r[0] for r in conn.execute(sql + " ORDER BY started_at DESC", args).fetchall()]
    conn.close()
    for jid in ids:
        j = get(jid)
        if j and j["status"] == "running":
            return j
    return None


def cancel(job_id: str) -> None:
    _update(job_id, cancel=1)


def running() -> List[Dict]:
    """All running jobs, newest first."""
    ensure_tables()
    conn = db.get_connection()
    ids = [r[0] for r in conn.execute("SELECT job_id FROM scout_jobs WHERE status = 'running' "
                                      "ORDER BY started_at DESC").fetchall()]
    conn.close()
    out = []
    for jid in ids:
        j = get(jid)
        if j and j["status"] == "running":
            out.append(j)
    return out
