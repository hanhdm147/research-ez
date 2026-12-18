# core/queue_worker.py
"""Background extraction worker: leases one chunk at a time from queue_state.db, calls a
free OpenRouter model, checkpoints the answer, and commits a paper to the research database
only when all its chunks are done.

Everything that touches the outside world is injected, so tests run with a mock OpenRouter
and a simulated clock:
- clock:      object with now() -> epoch seconds and sleep(seconds)
- caller:     (ModelSpec, chunk dict) -> ModelResponse        (make_openrouter_caller for real)
- committer:  (job dict, list of chunk outputs) -> dict | None  writes research_gap.db in ONE
              transaction (+ effect_classifier post-check); returns {"audit_warning_count": n}
- auditor:    (job dict, list of chunk outputs) -> list of targeted-retry chunk specs
              (table_auditor; each spec needs a 'table_ref'; at most one retry per table)

Wiring into ui/classic_tools.py, the real chunker (pdf_sectioner / table_extractor / chunk_filter), the
real committer and table_auditor are local follow-ups.
"""

import json
import os
import random
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core import queue_errors as qe
from core import queue_store as qs
from core.queue_config import ModelSpec, QueueConfig

Caller = Callable[[ModelSpec, Dict[str, Any]], qe.ModelResponse]
Committer = Callable[[Dict[str, Any], List[Dict[str, Any]]], Optional[Dict[str, Any]]]
Auditor = Callable[[Dict[str, Any], List[Dict[str, Any]]], List[Dict[str, Any]]]

RUNNING, IDLE, OFFLINE = "RUNNING", "IDLE", "OFFLINE"
PAUSED_USER, PAUSED_DAILY, PAUSED_AUTH = "PAUSED_USER", "PAUSED_DAILY_QUOTA", "PAUSED_AUTH_BILLING"
CALL_ERRORS = (OSError, TimeoutError, ValueError, ConnectionError)


class RealClock:
    def now(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


def next_daily_reset(now: float, hour: int = 0, minute: int = 0) -> float:
    """Next HH:MM UTC strictly after `now`."""
    dt = datetime.fromtimestamp(now, tz=timezone.utc)
    reset = dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if reset <= dt:
        reset += timedelta(days=1)
    return reset.timestamp()


def utc_day_start(now: float, hour: int = 0, minute: int = 0) -> float:
    return next_daily_reset(now, hour, minute) - 86400


# ---------------------------------------------------------------- Windows helpers

class PidLock:
    """Refuse to start a second worker process. Stale locks (dead PID) are taken over.
    Windows: liveness check with OpenProcess/GetExitCodeProcess (os.kill(pid, 0) would
    terminate the process on Windows). Not testable on the Linux cloud runner."""

    def __init__(self, path):
        self.path = Path(path)
        self.held = False

    @staticmethod
    def _alive(pid: int) -> bool:
        if pid <= 0:
            return False
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
            k32.CloseHandle(h)
            return bool(ok) and code.value == 259     # STILL_ACTIVE
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.held = True
                return
            except FileExistsError:
                try:
                    pid = int(self.path.read_text(encoding="utf-8").strip() or 0)
                except (OSError, ValueError):
                    pid = 0
                if self._alive(pid) and pid != os.getpid():
                    raise RuntimeError(f"another worker is running (PID {pid})")
                self.path.unlink(missing_ok=True)
        raise RuntimeError("could not take the worker lock")

    def release(self) -> None:
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False


class SleepGuard:
    """Keep Windows awake only while RUNNING (SetThreadExecutionState); no-op elsewhere."""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __init__(self, enabled: bool = True):
        self.enabled = enabled and sys.platform == "win32"
        self.active = False

    def hold(self) -> None:
        if self.enabled and not self.active:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED)
        self.active = True

    def release(self) -> None:
        if self.enabled and self.active:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
        self.active = False


# ---------------------------------------------------------------- worker

def _default_auditor(job, outputs):
    return []


class QueueWorker:
    def __init__(self, conn: sqlite3.Connection, config: QueueConfig, caller: Caller,
                 committer: Committer, auditor: Optional[Auditor] = None, clock=None,
                 rng: Optional[random.Random] = None, worker_id: Optional[str] = None,
                 sleep_guard: Optional[SleepGuard] = None):
        self.conn = conn
        self.cfg = config
        self.caller = caller
        self.committer = committer
        self.auditor = auditor or _default_auditor
        self.clock = clock or RealClock()
        self.rng = rng or random.Random()
        self.worker_id = worker_id or f"w-{uuid.uuid4().hex[:8]}"
        self.sleep_guard = sleep_guard or SleepGuard(
            bool(config.section("windows_runtime").get("prevent_system_sleep_while_running", True)))
        self.calls = 0

    # -- small helpers -------------------------------------------------------------
    def now(self) -> float:
        return self.clock.now()

    def rt(self) -> Dict[str, Any]:
        return qs.runtime(self.conn)

    def _set_state(self, state: str, **extra) -> None:
        qs.set_runtime(self.conn, self.now(), state=state, **extra)
        if state == RUNNING:
            self.sleep_guard.hold()
        else:
            self.sleep_guard.release()

    def _jitter(self, base: float, ratio: float) -> float:
        return base * (1 + self.rng.uniform(-ratio, ratio)) if ratio else base

    def _backoff(self, profile: str, n: int) -> float:
        p = self.cfg.backoff(profile)
        base = float(p.get("base_sec", p.get("fallback_base_sec", 5)))
        wait = min(base * float(p.get("multiplier", 1.0)) ** max(n - 1, 0), float(p.get("max_wait_sec", 180)))
        return max(0.0, self._jitter(wait, float(p.get("jitter_ratio", 0))))

    # -- startup / reaper -----------------------------------------------------------
    def reap_expired_leases(self) -> int:
        """LEASED chunks whose lease expired (crash / power loss) go back to PENDING, no penalty."""
        cur = self.conn.execute(
            """UPDATE chunk_tasks SET status = 'PENDING', lease_owner = NULL, lease_expires_at = NULL,
                   updated_at = ? WHERE status = 'LEASED' AND lease_expires_at < ?""",
            (self.now(), self.now()))
        return cur.rowcount

    def cleanup_ledger(self) -> None:
        days = float(self.cfg.section("windows_runtime").get("quota_ledger_retention_days", 7))
        self.conn.execute("DELETE FROM api_quota_ledger WHERE at < ?", (self.now() - days * 86400,))

    def start(self) -> None:
        self.reap_expired_leases()
        self.cleanup_ledger()
        rt = self.rt()
        if rt["state"] in (OFFLINE, IDLE):
            self._set_state(RUNNING, worker_id=self.worker_id, heartbeat_at=self.now())
        else:
            qs.set_runtime(self.conn, self.now(), worker_id=self.worker_id, heartbeat_at=self.now())

    # -- quota -----------------------------------------------------------------------
    def _ledger_count(self, since: float) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM api_quota_ledger WHERE at >= ?", (since,)).fetchone()[0]

    def _daily_resume_at(self, reset_hint: Optional[float] = None) -> float:
        now = self.now()
        nxt = next_daily_reset(now, self.cfg.daily_reset_hour, self.cfg.daily_reset_minute)
        if reset_hint and now < reset_hint <= now + 26 * 3600:
            nxt = reset_hint   # trust OpenRouter's own reset time (local clock may drift)
        lo, hi = (list(self.cfg.daily_reset_jitter) + [0, 0])[:2]
        return nxt + self.rng.uniform(float(lo), float(hi))

    def _throttle_wait(self) -> float:
        """Seconds to wait before the next call; may switch to PAUSED_DAILY_QUOTA (returns -1)."""
        now = self.now()
        rt = self.rt()
        if rt["global_wait_until"] and rt["global_wait_until"] > now:
            return rt["global_wait_until"] - now
        day_start = utc_day_start(now, self.cfg.daily_reset_hour, self.cfg.daily_reset_minute)
        if self._ledger_count(day_start) >= self.cfg.rpd_soft_cap:
            self._set_state(PAUSED_DAILY, resume_after_at=self._daily_resume_at(),
                            last_error="RPD_SOFT_CAP_REACHED")
            return -1
        recent = [r[0] for r in self.conn.execute(
            "SELECT at FROM api_quota_ledger WHERE at > ? ORDER BY at", (now - 60,))]
        if len(recent) >= self.cfg.rpm_soft_cap:
            return recent[len(recent) - self.cfg.rpm_soft_cap] + 60 - now + 0.01
        if recent and self.cfg.min_interval_sec:
            gap = recent[-1] + self.cfg.min_interval_sec - now
            if gap > 0:
                return gap
        return 0.0

    # -- leasing ---------------------------------------------------------------------
    def _has_work(self) -> Optional[float]:
        """None when nothing is open; else the time the next chunk becomes leasable."""
        row = self.conn.execute(
            """SELECT MIN(CASE WHEN c.status = 'PENDING' THEN 0 ELSE c.next_retry_at END)
               FROM chunk_tasks c JOIN paper_jobs j ON j.job_id = c.job_id
               WHERE c.archived = 0 AND j.status IN ('QUEUED', 'EXTRACTING')
                 AND c.status IN ('PENDING', 'RETRY_WAIT')""").fetchone()
        return row[0]

    def _lease(self) -> Optional[Dict[str, Any]]:
        now = self.now()
        row = self.conn.execute(
            """UPDATE chunk_tasks SET status = 'LEASED', lease_owner = ?, lease_expires_at = ?, updated_at = ?
               WHERE chunk_id = (
                 SELECT c.chunk_id FROM chunk_tasks c JOIN paper_jobs j ON j.job_id = c.job_id
                 WHERE c.archived = 0 AND j.status IN ('QUEUED', 'EXTRACTING')
                   AND (c.status = 'PENDING' OR (c.status = 'RETRY_WAIT' AND c.next_retry_at <= ?))
                 ORDER BY (j.status = 'EXTRACTING') DESC, j.job_id, c.seq LIMIT 1)
               RETURNING *""", (self.worker_id, now + self.cfg.lease_sec, now, now)).fetchone()
        if row is None:
            return None
        c = dict(row)
        c["citekey"] = self.conn.execute("SELECT citekey FROM paper_jobs WHERE job_id = ?",
                                         (c["job_id"],)).fetchone()[0]
        self.conn.execute("UPDATE paper_jobs SET status = 'EXTRACTING', updated_at = ? "
                          "WHERE job_id = ? AND status = 'QUEUED'", (now, c["job_id"]))
        return c

    def _release(self, c: Dict[str, Any], status: str, **fields) -> bool:
        """Finish a lease; returns False when the lease is no longer ours (reaped meanwhile)."""
        fields.update(status=status, lease_owner=None, lease_expires_at=None, updated_at=self.now())
        cols = ", ".join(f"{k} = ?" for k in fields)
        cur = self.conn.execute(
            f"UPDATE chunk_tasks SET {cols} WHERE chunk_id = ? AND lease_owner = ? AND status = 'LEASED'",
            (*fields.values(), c["chunk_id"], self.worker_id))
        return cur.rowcount == 1

    # -- model routing ---------------------------------------------------------------
    def _cooldowns(self) -> Dict[str, float]:
        return {r["model_id"]: r["until"] for r in self.conn.execute("SELECT * FROM model_cooldowns")}

    def _pick_model(self, c: Dict[str, Any]):
        """Returns (ModelSpec or None, wait_until or None, reason)."""
        now = self.now()
        cool = self._cooldowns()
        excluded = set(json.loads(c.get("excluded_models") or "[]"))
        too_small, cooling = 0, []
        for m in self.cfg.chain:
            if m.min_context_tokens and c["est_tokens"] > m.min_context_tokens:
                too_small += 1
                continue
            if m.id in excluded:
                continue
            if cool.get(m.id, 0) > now:
                cooling.append(cool[m.id])
                continue
            return m, None, ""
        if too_small == len(self.cfg.chain):
            return None, None, qe.CONTEXT_LIMIT
        if cooling:
            return None, min(cooling), "ALL_MODELS_COOLING"
        if excluded:   # every usable model was excluded after JSON failures: start the chain again
            self.conn.execute("UPDATE chunk_tasks SET excluded_models = '[]' WHERE chunk_id = ?", (c["chunk_id"],))
            c["excluded_models"] = "[]"
            return self._pick_model(c)
        return None, None, "NO_MODEL"

    def _cooldown(self, model_id: str, seconds: float, reason: str, escalate: bool = False) -> None:
        row = self.conn.execute("SELECT strikes FROM model_cooldowns WHERE model_id = ?", (model_id,)).fetchone()
        strikes = (row[0] if row else 0) + 1
        if escalate:
            seconds = min(seconds * 2 ** (strikes - 1), float(self.cfg.cooldowns.get("upstream_429_max_sec", 900)))
        self.conn.execute(
            """INSERT INTO model_cooldowns (model_id, until, reason, strikes) VALUES (?, ?, ?, ?)
               ON CONFLICT(model_id) DO UPDATE SET until = excluded.until, reason = excluded.reason,
                   strikes = excluded.strikes""", (model_id, self.now() + seconds, reason, strikes))

    # -- one call --------------------------------------------------------------------
    def _call(self, m: ModelSpec, c: Dict[str, Any]) -> qe.ModelResponse:
        try:
            return self.caller(m, c)
        except CALL_ERRORS as e:
            return qe.ModelResponse(status=0, body=str(e)[:200])

    def _apply(self, c: Dict[str, Any], m: ModelSpec, resp: qe.ModelResponse) -> None:
        now = self.now()
        k = qe.classify(resp, now, self.cfg.rpm_hard_limit,
                        daily_limits=tuple(sorted({self.cfg.rpd_hard_limit, 50, 1000})), hints=self.cfg.hints)
        retry = self.cfg.retry
        max_throttle = int(retry.get("max_throttle_waits_per_chunk", 12))
        g = k.group

        if g == qe.OK:
            if self._release(c, qs.DONE, raw_output_json=resp.text, served_model=resp.served_model or m.id,
                             error_code=None, last_error=None, next_retry_at=None,
                             json_fail_model=None, json_fail_count=0):
                self.conn.execute("UPDATE model_cooldowns SET strikes = 0 WHERE model_id = ?", (m.id,))
        elif g in (qe.RPM_429, qe.IN_FLIGHT_402):
            p = self.cfg.backoff("client_rpm_429")
            target = k.reset_at if (k.reset_at and p.get("honor_ratelimit_reset_header", True)) else None
            wait = (target - now) if target and target > now else float(p.get("fallback_base_sec", 15))
            wait = min(wait, float(p.get("max_wait_sec", 70)))
            lo, hi = (list(p.get("jitter_sec", [2, 5])) + [0, 0])[:2]
            until = now + wait + self.rng.uniform(float(lo), float(hi))
            qs.set_runtime(self.conn, now, global_wait_until=until)
            self._throttle_or_fail(c, until, g, k.detail, max_throttle)
        elif g == qe.DAILY_429:
            self._release(c, qs.PENDING, error_code=g, last_error=k.detail)    # no attempt_count++
            self._set_state(PAUSED_DAILY, resume_after_at=self._daily_resume_at(k.reset_at), last_error=g)
        elif g == qe.UPSTREAM_429:
            self._cooldown(m.id, float(self.cfg.cooldowns.get("upstream_429_initial_sec", 120)), g, escalate=True)
            wait = self._backoff("upstream_provider_429", 1)
            self._throttle_or_fail(c, now + wait, g, k.detail, max_throttle)
        elif g in (qe.AUTH_401, qe.BILLING_402):
            self._release(c, qs.PENDING, error_code=g, last_error=k.detail)
            self._set_state(PAUSED_AUTH, last_error=g)
        elif g == qe.MODEL_GONE:
            self._cooldown(m.id, float(self.cfg.cooldowns.get("region_403_or_not_found_404_sec", 86400)), k.detail)
            self._release(c, qs.RETRY_WAIT, next_retry_at=now, error_code=g, last_error=k.detail)
        elif g in (qe.MODERATION, qe.CONTEXT_LIMIT):
            self._release(c, qs.CHUNK_FAILED, error_code=g, last_error=k.detail)
        else:   # TRANSIENT, JSON_ERROR, BAD_REQUEST: technical attempts
            attempts = c["attempt_count"] + 1
            extra: Dict[str, Any] = {"attempt_count": attempts, "error_code": g, "last_error": k.detail}
            if g in (qe.JSON_ERROR, qe.BAD_REQUEST):
                n = c["json_fail_count"] + 1 if c.get("json_fail_model") == m.id else 1
                extra.update(json_fail_model=m.id, json_fail_count=n)
                if n >= int(self.cfg.cooldowns.get("switch_model_after_json_failures", 2)) or g == qe.BAD_REQUEST:
                    ex = set(json.loads(c.get("excluded_models") or "[]")) | {m.id}
                    extra.update(excluded_models=json.dumps(sorted(ex)), json_fail_model=None, json_fail_count=0)
            if attempts >= int(c["max_attempts"]):
                self._release(c, qs.CHUNK_FAILED, **extra)
            else:
                profile = "transient_5xx_or_network" if g == qe.TRANSIENT else "json_parse_failure"
                self._release(c, qs.RETRY_WAIT, next_retry_at=now + self._backoff(profile, attempts), **extra)
        qs.recount(self.conn, c["job_id"], now)
        self._maybe_finish_job(c["job_id"])

    def _throttle_or_fail(self, c, until: float, code: str, detail: str, max_throttle: int) -> None:
        n = c["throttle_retries"] + 1
        if n > max_throttle:
            self._release(c, qs.CHUNK_FAILED, throttle_retries=n, error_code="THROTTLE_EXHAUSTED", last_error=detail)
        else:
            self._release(c, qs.RETRY_WAIT, throttle_retries=n, next_retry_at=until, error_code=code, last_error=detail)

    # -- paper completion ------------------------------------------------------------
    def _outputs(self, job: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows = qs.chunks(self.conn, job["job_id"])
        if job["mode"] == qs.MODE_SUPPLEMENT:
            rows = [r for r in rows if r["batch"] == job["batch"]]
        return [{"chunk_id": r["chunk_id"], "seq": r["seq"], "kind": r["kind"], "table_ref": r["table_ref"],
                 "is_targeted_retry": r["is_targeted_retry"], "raw_output_json": r["raw_output_json"],
                 "served_model": r["served_model"]} for r in rows if r["status"] == qs.DONE]

    def _maybe_finish_job(self, job_id: int) -> None:
        now = self.now()
        job = qs.get_job(self.conn, job_id)
        if job["status"] not in (qs.QUEUED, qs.EXTRACTING):
            return
        rows = qs.chunks(self.conn, job_id)
        if any(r["status"] in qs.OPEN_CHUNK_STATES for r in rows):
            return
        main_failed = [r for r in rows if r["status"] == qs.CHUNK_FAILED and not r["is_targeted_retry"]]
        if main_failed:
            codes = {r["error_code"] for r in main_failed}
            dead = codes & set(self.cfg.non_recoverable)
            err = "; ".join(f"chunk {r['seq']}: {r['error_code']}" for r in main_failed)[:500]
            qs._set_job(self.conn, job_id, now, status=qs.DEAD_LETTER if dead else qs.FAILED, last_error=err)
            return
        if not job["audited"]:
            qs._set_job(self.conn, job_id, now, audited=1)
            created = 0
            for spec in self.auditor(job, self._outputs(job)) or []:
                ref = str(spec.get("table_ref") or "")
                if not ref:
                    continue
                used = self.conn.execute("SELECT targeted_retry_used FROM table_audits WHERE job_id = ? AND table_ref = ?",
                                         (job_id, ref)).fetchone()
                if used and used[0]:
                    continue   # at most ONE targeted retry per table
                with qs.tx(self.conn):
                    self.conn.execute(
                        """INSERT INTO table_audits (job_id, table_ref, targeted_retry_used) VALUES (?, ?, 1)
                           ON CONFLICT(job_id, table_ref) DO UPDATE SET targeted_retry_used = 1""", (job_id, ref))
                    start = self.conn.execute("SELECT COALESCE(MAX(seq) + 1, 0) FROM chunk_tasks WHERE job_id = ?",
                                              (job_id,)).fetchone()[0]
                    created += qs.insert_chunks(
                        self.conn, job_id,
                        [dict(spec, kind=spec.get("kind") or "TARGETED_RETRY", is_targeted_retry=1,
                              max_attempts=int(self.cfg.retry.get("max_attempts_targeted_table_retry", 1)))],
                        now, job["batch"], start_seq=start)
            if created:
                qs.recount(self.conn, job_id, now)
                return
        flags = qs.warning_flags(job)
        if any(r["status"] == qs.CHUNK_FAILED and r["is_targeted_retry"] for r in rows):
            flags = sorted(set(flags) | {"MISSING_ROWS_WARNING"})
        try:
            result = self.committer(dict(job, warning_flags=json.dumps(flags)), self._outputs(job)) or {}
        except Exception as e:   # the committer rolls back its own transaction
            qs._set_job(self.conn, job_id, now, status=qs.FAILED, last_error=f"COMMIT_FAILED: {str(e)[:300]}")
            return
        qs._set_job(self.conn, job_id, now, status=qs.EXTRACTED, warning_flags=json.dumps(flags),
                    audit_warning_count=int(result.get("audit_warning_count", job["audit_warning_count"])),
                    last_error=None)

    # -- main loop -------------------------------------------------------------------
    def run(self, max_calls: Optional[int] = None, stop_when_idle: bool = True,
            max_loops: int = 1_000_000) -> str:
        """Run until idle (or forever when stop_when_idle=False). Returns the final state."""
        self.start()
        conc = self.cfg.section("concurrency_and_lease")
        poll = float(conc.get("poll_idle_interval_sec", 3))
        paused_poll = float(conc.get("paused_quota_check_interval_sec", 60))
        for _ in range(max_loops):
            now = self.now()
            qs.set_runtime(self.conn, now, heartbeat_at=now)
            rt = self.rt()
            sig = rt["control_signal"]
            if sig in ("PAUSE", "STOP"):
                self._set_state(PAUSED_USER if sig == "PAUSE" else OFFLINE, control_signal=None)
                return self.rt()["state"]
            state = rt["state"]
            if state == PAUSED_DAILY:
                if now >= (rt["resume_after_at"] or 0):
                    self._set_state(RUNNING, resume_after_at=None, last_error=None)
                else:
                    self.clock.sleep(min(paused_poll, rt["resume_after_at"] - now))
                continue
            if state in (PAUSED_AUTH, PAUSED_USER):
                return state
            if state != RUNNING:
                self._set_state(RUNNING)
            self.reap_expired_leases()
            nxt = self._has_work()
            if nxt is None:
                if stop_when_idle:
                    self._set_state(IDLE)
                    return IDLE
                self.clock.sleep(poll)
                continue
            if nxt > now:
                self.clock.sleep(min(nxt - now, max(poll, nxt - now)))
                continue
            wait = self._throttle_wait()
            if wait < 0:
                continue
            if wait > 0:
                self.clock.sleep(wait)
                continue
            c = self._lease()
            if c is None:
                self.clock.sleep(poll)
                continue
            m, until, reason = self._pick_model(c)
            if m is None:
                if reason == qe.CONTEXT_LIMIT:
                    self._release(c, qs.CHUNK_FAILED, error_code=qe.CONTEXT_LIMIT, last_error="no model has enough context")
                    qs.recount(self.conn, c["job_id"], now)
                    self._maybe_finish_job(c["job_id"])
                elif until is not None and until - now <= 3600:
                    self._release(c, qs.RETRY_WAIT, next_retry_at=until)
                else:   # every model blocked/removed for a long time: ask the user
                    self._release(c, qs.PENDING)
                    self._set_state(PAUSED_USER, last_error="ALL_MODELS_UNAVAILABLE")
                    return PAUSED_USER
                continue
            resp = self._call(m, c)
            self.calls += 1
            if resp.status != 0:
                self.conn.execute("INSERT INTO api_quota_ledger (at, model_id, status, chunk_id) VALUES (?, ?, ?, ?)",
                                  (self.now(), m.id, resp.status, c["chunk_id"]))
            self._apply(c, m, resp)
            if max_calls is not None and self.calls >= max_calls:
                return self.rt()["state"]
        return self.rt()["state"]

    def stop(self) -> None:
        self.sleep_guard.release()


# ---------------------------------------------------------------- real OpenRouter caller

def make_openrouter_caller(api_key: str, base_url: Optional[str] = None,
                           prompt_builder: Optional[Callable[[str, str], str]] = None) -> Caller:
    """Real caller: one non-streaming chat completion per chunk, one model per call (the
    worker does its own routing, so no 'models' fallback list is sent). Not run against the
    real API in the cloud tests; tested against a local HTTP server instead."""
    import requests
    if prompt_builder is None:
        from core.extract_common import build_prompt as prompt_builder   # prompt v3.1
    if base_url is None:
        from core.openrouter_models import OPENROUTER_API as base_url

    def call(m: ModelSpec, chunk: Dict[str, Any]) -> qe.ModelResponse:
        body = {"model": m.id, "temperature": 0.0, "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
                    {"role": "user", "content": prompt_builder(chunk.get("citekey") or "", chunk["payload"])}]}
        try:
            r = requests.post(f"{base_url}/chat/completions", json=body,
                              timeout=(20, m.request_timeout_sec),
                              headers={"Authorization": f"Bearer {api_key}", "X-Title": "Research EZ"})
        except requests.RequestException as e:
            return qe.ModelResponse(status=0, body=str(e)[:200])
        try:
            data = r.json()
        except ValueError:
            data = r.text
        headers = dict(r.headers)
        if r.status_code == 200 and isinstance(data, dict) and isinstance(data.get("error"), dict):
            code = int(data["error"].get("code") or 502)
            return qe.ModelResponse(status=code if code >= 400 else 502, headers=headers, body=data)
        if r.status_code != 200:
            return qe.ModelResponse(status=r.status_code, headers=headers, body=data)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            text = ""
        return qe.ModelResponse(status=200, headers=headers, body=data, text=text,
                                served_model=str(data.get("model", m.id)) if isinstance(data, dict) else m.id)

    return call
