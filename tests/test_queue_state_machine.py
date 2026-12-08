# tests/test_queue_state_machine.py
"""Background extraction queue: two-level state machine, OpenRouter error groups, quotas.

No network and no real time: a mock OpenRouter (tests/mock_openrouter.py), a simulated
clock, a temporary queue_state.db and a temporary fake research DB. 10 fake papers x 5 chunks.
Model ids below are FAKE placeholders ("vendor/model-a:free"), not real OpenRouter ids.
"""

import json
import os
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from core import queue_errors as qe  # noqa: E402
from core import queue_store as qs  # noqa: E402
from core.queue_config import ModelSpec, QueueConfigError, build_config, load_config  # noqa: E402
from core.queue_worker import (PAUSED_AUTH, PAUSED_DAILY, PAUSED_USER, IDLE, PidLock, QueueWorker,  # noqa: E402
                               make_openrouter_caller, next_daily_reset)
from mock_openrouter import (FakeClock, MockOpenRouter, SimulatedCrash, bad_json, daily_429, http,  # noqa: E402
                             rpm_429, upstream_429)

A, B = "vendor/model-a:free", "vendor/model-b:free"
ROUTER = "openrouter/free"
START = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc).timestamp()
N_PAPERS, N_CHUNKS = 10, 5


# ---------------------------------------------------------------- fixtures

def make_config(funded=False, models=(A, B), **overrides):
    import yaml
    raw = yaml.safe_load((ROOT / "config" / "queue_limits.yaml").read_text(encoding="utf-8"))
    if funded:
        raw["openrouter_account"]["active_profile"] = "free_funded_1000_rpd"
    for k, v in overrides.items():
        raw[k] = v
    return build_config(raw, sidebar_models=list(models))


class Env:
    def __init__(self, tmp_path, funded=False, n_papers=N_PAPERS, models=(A, B)):
        self.tmp = tmp_path
        self.clock = FakeClock(START)
        self.conn = qs.connect(tmp_path / "queue_state.db")
        self.research_path = tmp_path / "research_gap.db"
        r = sqlite3.connect(self.research_path)
        r.execute("CREATE TABLE relationships (citekey TEXT, chunk_seq INTEGER, raw TEXT)")
        r.commit()
        r.close()
        self.cfg = make_config(funded, models)
        self.mock = MockOpenRouter(self.clock)
        self.commits = []
        self.auditor_calls = []
        self.audit_specs = {}   # citekey -> specs returned by the auditor
        self.jobs = {}
        for i in range(1, n_papers + 1):
            ck = f"Paper{i:02d}"
            pdf = tmp_path / f"{ck}.pdf"
            pdf.write_bytes(b"%PDF-1.4 fake " + ck.encode())
            jid = qs.ingest_paper(self.conn, ck, str(pdf), self.clock.now())
            qs.enqueue_paper(self.conn, jid, self.chunker, self.clock.now(), self.cfg.non_recoverable)
            self.jobs[ck] = jid

    @staticmethod
    def chunker(job):
        return [{"kind": "BODY_TEXT", "payload": f"{job['citekey']} chunk {i}", "est_tokens": 3000}
                for i in range(N_CHUNKS)] + [{"kind": "REFERENCES", "payload": "refs", "low_signal": True}]

    def committer(self, job, outputs):
        """One transaction into the fake research DB (all rows or none)."""
        self.commits.append((job["citekey"], job["mode"], len(outputs), json.loads(job["warning_flags"])))
        con = sqlite3.connect(self.research_path)
        with con:
            for o in outputs:
                con.execute("INSERT INTO relationships VALUES (?, ?, ?)", (job["citekey"], o["seq"], o["raw_output_json"]))
        con.close()
        return {"audit_warning_count": len(json.loads(job["warning_flags"]))}

    def auditor(self, job, outputs):
        self.auditor_calls.append(job["citekey"])
        return self.audit_specs.get(job["citekey"], [])

    def worker(self, worker_id="w1"):
        return QueueWorker(self.conn, self.cfg, self.mock, self.committer, self.auditor,
                           clock=self.clock, rng=__import__("random").Random(7), worker_id=worker_id)

    def research_rows(self, citekey):
        con = sqlite3.connect(self.research_path)
        n = con.execute("SELECT COUNT(*) FROM relationships WHERE citekey = ?", (citekey,)).fetchone()[0]
        con.close()
        return n

    def job(self, ck):
        return qs.get_job(self.conn, self.jobs[ck])

    def chunks(self, ck):
        return qs.chunks(self.conn, self.jobs[ck])


def assert_no_repeat_calls(env):
    """0% repeated calls of a chunk that already succeeded."""
    assert all(n == 1 for n in env.mock.successes_per_chunk().values())


# ---------------------------------------------------------------- config

def test_shipped_yaml_is_valid_and_has_no_hardcoded_model_ids():
    cfg = load_config(sidebar_models=[A])
    assert cfg.profile_name == "free_unfunded_50_rpd"
    assert (cfg.rpm_hard_limit, cfg.rpd_hard_limit) == (20, 50)
    assert [m.id for m in cfg.chain] == [A, ROUTER]   # sidebar models + Free Models Router


def test_scenario2_strict_free_only_guard_refuses_paid_model():
    with pytest.raises(QueueConfigError, match="strict_free_only_guard"):
        make_config(models=(A, "vendor/paid-model"))
    import yaml
    raw = yaml.safe_load((ROOT / "config" / "queue_limits.yaml").read_text(encoding="utf-8"))
    raw["model_routing"]["primary_chain"] = [{"id": "vendor/paid-model", "min_context_tokens": 1000}]
    with pytest.raises(QueueConfigError):
        build_config(raw, sidebar_models=[])


def test_config_rejects_soft_cap_above_hard_limit_and_empty_chain():
    import yaml
    raw = yaml.safe_load((ROOT / "config" / "queue_limits.yaml").read_text(encoding="utf-8"))
    raw["openrouter_account"]["profiles"]["free_unfunded_50_rpd"]["rpd_soft_cap"] = 60
    with pytest.raises(QueueConfigError):
        build_config(raw, sidebar_models=[A])
    raw = yaml.safe_load((ROOT / "config" / "queue_limits.yaml").read_text(encoding="utf-8"))
    raw["model_routing"]["last_resort_auto_router"]["enabled"] = False
    with pytest.raises(QueueConfigError, match="no model"):
        build_config(raw, sidebar_models=[])


# ---------------------------------------------------------------- 429 classification

def test_429_classification_is_100_percent_on_mock_responses():
    now = START + 30
    cases = [
        (rpm_429(now), qe.RPM_429), (daily_429(now, 50), qe.DAILY_429), (daily_429(now, 1000), qe.DAILY_429),
        (upstream_429("ProvX"), qe.UPSTREAM_429),
        (qe.ModelResponse(429, {}, {"error": {"code": 429, "message": "busy"}}), qe.UPSTREAM_429),
        (qe.ModelResponse(429, {"x-openrouter-error-origin": "client"},
                          {"error": {"code": 429, "message": "free-models-per-day exceeded"}}), qe.DAILY_429),
        (qe.ModelResponse(429, {"x-openrouter-error-origin": "client"},
                          {"error": {"code": 429, "message": "free-models-per-min exceeded"}}), qe.RPM_429),
        (http(402, "Insufficient credits"), qe.BILLING_402), (http(401, "No auth"), qe.AUTH_401),
        (http(402, "busy", {"limit_source": "openrouter_in_flight_budget"}), qe.IN_FLIGHT_402),
        (http(403, "region"), qe.MODEL_GONE), (http(404, "No endpoints found"), qe.MODEL_GONE),
        (http(403, "flagged", {"reasons": ["x"], "flagged_input": "..."}), qe.MODERATION),
        (http(502), qe.TRANSIENT), (http(503), qe.TRANSIENT), (http(408), qe.TRANSIENT),
        (qe.ModelResponse(0), qe.TRANSIENT), (bad_json(), qe.JSON_ERROR),
        (http(400, "This endpoint's maximum context length is 8192 tokens"), qe.CONTEXT_LIMIT),
    ]
    cfg = make_config()
    got = [qe.classify(r, now, 20, (50, 1000), cfg.hints).group for r, _ in cases]
    assert got == [want for _, want in cases]


# ---------------------------------------------------------------- scenario 1

def test_scenario1a_upstream_429_cools_model_and_switches(tmp_path):
    env = Env(tmp_path, funded=True)
    env.mock.add_rule(lambda i, m, c, t: upstream_429() if m == A else None)
    assert env.worker().run() == IDLE
    assert all(env.job(ck)["status"] == qs.EXTRACTED for ck in env.jobs)
    first_a = env.mock.calls[0]
    assert first_a["model"] == A and first_a["status"] == 429
    first_b = next(c for c in env.mock.calls if c["model"] == B)
    assert first_b["t"] - first_a["t"] <= 10
    first_chunk_done = next(c for c in env.mock.calls if c["chunk_id"] == first_a["chunk_id"] and c["status"] == 200)
    assert first_chunk_done["model"] == B                # the 429-ed chunk is finished by the next model
    a_calls = [c for c in env.mock.calls if c["model"] == A]
    assert len(a_calls) < 10          # model A is cooled down (120 s, doubling), not hammered
    assert_no_repeat_calls(env)
    for ck in env.jobs:
        assert all(c["attempt_count"] == 0 for c in env.chunks(ck))   # throttle waits are not technical attempts


def test_scenario1b_daily_429_pauses_until_utc_midnight_without_calls(tmp_path):
    env = Env(tmp_path, funded=True)
    env.mock.add_rule(lambda i, m, c, t: daily_429(t, 1000) if i == 22 else None)
    w = env.worker()
    w.run(max_calls=22)
    rt = qs.runtime(env.conn)
    assert rt["state"] == PAUSED_DAILY
    call22 = env.mock.calls[21]
    chunk22 = env.conn.execute("SELECT * FROM chunk_tasks WHERE chunk_id = ?", (call22["chunk_id"],)).fetchone()
    assert chunk22["status"] == qs.PENDING and chunk22["attempt_count"] == 0
    midnight = next_daily_reset(call22["t"])
    assert midnight + 60 <= rt["resume_after_at"] <= midnight + 180
    # models are NOT switched on a daily 429: the daily limit is shared by every ':free' model
    assert env.mock.calls[21]["model"] == A and len(env.mock.calls) == 22
    assert env.worker().run() == IDLE
    after = env.mock.calls[22:]
    assert after and after[0]["t"] >= rt["resume_after_at"]
    assert after[0]["chunk_id"] == call22["chunk_id"]
    assert all(env.job(ck)["status"] == qs.EXTRACTED for ck in env.jobs)
    assert_no_repeat_calls(env)


def test_rpd_soft_cap_pauses_unfunded_profile_at_46_calls(tmp_path):
    env = Env(tmp_path, funded=False)
    w = env.worker()
    assert w.run(max_calls=46) == "RUNNING"
    w.run(max_calls=50)          # max_calls counts calls of this worker object
    assert len(env.mock.calls) == 50          # 46 before midnight + 4 after the reset
    before = [c for c in env.mock.calls if c["t"] < next_daily_reset(START)]
    assert len(before) == 46
    times = [c["t"] for c in env.mock.calls]
    assert all(b - a >= 4.0 - 1e-9 for a, b in zip(times, times[1:]))   # min interval
    for i in range(len(times)):
        assert sum(1 for t in times if times[i] <= t < times[i] + 60) <= 15   # RPM soft cap


def test_rpm_429_waits_for_reset_header_without_burning_attempts(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.mock.add_rule(lambda i, m, c, t: rpm_429(t) if i == 2 else None)
    env.worker().run()
    c2, c3 = env.mock.calls[1], env.mock.calls[2]
    reset = (c2["t"] // 60 + 1) * 60
    assert c3["t"] >= reset + 2 and c3["chunk_id"] == c2["chunk_id"] and c3["model"] == A
    ch = env.conn.execute("SELECT * FROM chunk_tasks WHERE chunk_id = ?", (c2["chunk_id"],)).fetchone()
    assert ch["attempt_count"] == 0 and ch["throttle_retries"] == 1 and ch["status"] == qs.DONE


# ---------------------------------------------------------------- scenario 3

def test_scenario3_crash_recovery_reaps_lease_and_never_recalls_done_chunks(tmp_path):
    env = Env(tmp_path, funded=True)
    crashed = []

    def crash(i, m, c, t):
        if c["payload"] == "Paper04 chunk 3" and not crashed:
            crashed.append(i)
            raise SimulatedCrash()
    env.mock.add_rule(crash)
    with pytest.raises(SimulatedCrash):
        env.worker("w1").run()
    states = [c["status"] for c in env.chunks("Paper04") if c["status"] != qs.SKIPPED]
    assert states == [qs.DONE, qs.DONE, qs.DONE, qs.LEASED, qs.PENDING]
    assert env.job("Paper04")["status"] == qs.EXTRACTING
    assert env.research_rows("Paper04") == 0          # no half-written paper
    assert env.research_rows("Paper03") == N_CHUNKS
    # restart before the lease expires: the chunk is NOT stolen
    w2 = env.worker("w2")
    assert w2.reap_expired_leases() == 0
    env.clock.advance(env.cfg.lease_sec + 1)
    assert w2.reap_expired_leases() == 1
    c4 = env.chunks("Paper04")[3]
    assert c4["status"] == qs.PENDING and c4["attempt_count"] == 0
    assert w2.run() == IDLE
    assert env.job("Paper04")["status"] == qs.EXTRACTED and env.research_rows("Paper04") == N_CHUNKS
    assert all(env.job(ck)["status"] == qs.EXTRACTED for ck in env.jobs)
    assert_no_repeat_calls(env)


# ---------------------------------------------------------------- scenario 4

def test_scenario4_failed_targeted_retry_still_commits_body_with_warning(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=5)
    env.audit_specs["Paper05"] = [{"table_ref": "Table 2", "payload": "retry missing rows of Table 2", "kind": "TABLE"}]
    env.mock.add_rule(lambda i, m, c, t: http(503) if c["payload"].startswith("retry") else None)
    assert env.worker().run() == IDLE
    job = env.job("Paper05")
    assert job["status"] == qs.EXTRACTED
    assert "MISSING_ROWS_WARNING" in json.loads(job["warning_flags"])
    retry = [c for c in env.chunks("Paper05") if c["is_targeted_retry"]]
    assert len(retry) == 1 and retry[0]["status"] == qs.CHUNK_FAILED and retry[0]["attempt_count"] == 1
    assert sum(1 for c in env.mock.calls if c["payload"].startswith("retry")) == 1   # max 1 attempt
    assert env.research_rows("Paper05") == N_CHUNKS
    used = env.conn.execute("SELECT targeted_retry_used FROM table_audits WHERE job_id = ?",
                            (env.jobs["Paper05"],)).fetchone()[0]
    assert used == 1
    assert env.auditor_calls.count("Paper05") == 1


def test_targeted_retry_is_created_at_most_once_per_table(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.audit_specs["Paper01"] = [{"table_ref": "Table 1", "payload": "retry T1"}]
    env.worker().run()
    assert env.job("Paper01")["status"] == qs.EXTRACTED
    # re-extracting the supplement must not create a second retry for the same table
    qs.supplement_only(env.conn, env.jobs["Paper01"], [{"payload": "appendix A"}], env.clock.now())
    env.worker().run()
    assert sum(1 for c in env.chunks("Paper01") if c["is_targeted_retry"]) == 1


# ---------------------------------------------------------------- scenario 5

@pytest.mark.parametrize("status", [402, 401])
def test_scenario5_402_or_401_pauses_after_exactly_one_call(tmp_path, status):
    env = Env(tmp_path, funded=True)
    env.mock.add_rule(lambda i, m, c, t: http(status, "Insufficient credits"))
    assert env.worker().run() == PAUSED_AUTH
    assert len(env.mock.calls) == 1
    ch = env.conn.execute("SELECT * FROM chunk_tasks WHERE chunk_id = ?", (env.mock.calls[0]["chunk_id"],)).fetchone()
    assert ch["status"] == qs.PENDING and ch["attempt_count"] == 0
    assert env.worker().run() == PAUSED_AUTH and len(env.mock.calls) == 1   # stays paused until RESUME
    env.mock.rules.clear()
    qs.resume(env.conn, env.clock.now())
    assert env.worker().run() == IDLE


# ---------------------------------------------------------------- scenario 6

def test_scenario6_supplement_only_calls_only_new_appendix_chunks(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.worker().run()
    before = {c["chunk_id"]: (c["status"], c["raw_output_json"]) for c in env.chunks("Paper01")}
    n_calls = len(env.mock.calls)
    qs.supplement_only(env.conn, env.jobs["Paper01"],
                       [{"kind": "APPENDIX_TEXT", "payload": "appendix text"},
                        {"kind": "APPENDIX_TABLE", "payload": "appendix table"}], env.clock.now())
    assert env.job("Paper01")["status"] == qs.QUEUED
    env.worker().run()
    assert len(env.mock.calls) - n_calls == 2
    after = {c["chunk_id"]: (c["status"], c["raw_output_json"]) for c in env.chunks("Paper01")}
    assert all(after[k] == v for k, v in before.items())
    assert env.job("Paper01")["status"] == qs.EXTRACTED and env.job("Paper01")["total_chunks"] == N_CHUNKS + 2
    assert env.commits[-1][:3] == ("Paper01", qs.MODE_SUPPLEMENT, 2)   # only the new outputs are committed


# ---------------------------------------------------------------- more transitions

def test_transient_errors_fail_job_keep_checkpoints_and_manual_retry_reuses_done_chunks(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=2)
    env.mock.add_rule(lambda i, m, c, t: http(503) if c["payload"] == "Paper01 chunk 2" else None)
    env.worker().run()
    job = env.job("Paper01")
    assert job["status"] == qs.FAILED and job["failed_chunks"] == 1 and job["completed_chunks"] == 4
    assert env.research_rows("Paper01") == 0
    assert env.job("Paper02")["status"] == qs.EXTRACTED           # the worker moved on
    failed = [c for c in env.chunks("Paper01") if c["status"] == qs.CHUNK_FAILED][0]
    assert failed["attempt_count"] == 4
    gaps = [b["t"] - a["t"] for a, b in zip(
        [c for c in env.mock.calls if c["payload"] == "Paper01 chunk 2"],
        [c for c in env.mock.calls if c["payload"] == "Paper01 chunk 2"][1:])]
    assert gaps[0] >= 6 and gaps[1] > gaps[0]                         # exponential backoff
    env.mock.rules.clear()
    n = len(env.mock.calls)
    qs.retry_failed_job(env.conn, env.jobs["Paper01"], env.clock.now())
    env.worker().run()
    assert len(env.mock.calls) - n == 1
    assert env.job("Paper01")["status"] == qs.EXTRACTED and env.research_rows("Paper01") == N_CHUNKS
    assert_no_repeat_calls(env)


def test_dead_letter_for_non_recoverable_chunking_and_missing_file(tmp_path):
    env = Env(tmp_path, n_papers=0)
    pdf = tmp_path / "Locked.pdf"
    pdf.write_bytes(b"%PDF fake")
    jid = qs.ingest_paper(env.conn, "Locked", str(pdf), env.clock.now())

    def locked(job):
        raise qs.ChunkingError("PDF_ENCRYPTED")
    qs.enqueue_paper(env.conn, jid, locked, env.clock.now(), env.cfg.non_recoverable)
    assert qs.get_job(env.conn, jid)["status"] == qs.DEAD_LETTER
    pdf2 = tmp_path / "Gone.pdf"
    pdf2.write_bytes(b"%PDF fake")
    jid2 = qs.ingest_paper(env.conn, "Gone", str(pdf2), env.clock.now())
    pdf2.unlink()
    qs.enqueue_paper(env.conn, jid2, Env.chunker, env.clock.now(), env.cfg.non_recoverable)
    assert qs.get_job(env.conn, jid2)["last_error"] == qs.FILE_MISSING_ON_DISK
    with pytest.raises(qs.QueueTransitionError):
        qs.retry_failed_job(env.conn, jid2, env.clock.now(), Env.chunker)     # file still missing
    pdf2.write_bytes(b"%PDF back")
    qs.retry_failed_job(env.conn, jid2, env.clock.now(), Env.chunker)
    assert qs.get_job(env.conn, jid2)["status"] == qs.QUEUED


def test_ingest_guards(tmp_path):
    env = Env(tmp_path, n_papers=1)
    with pytest.raises(qs.DuplicateCitekey):
        qs.ingest_paper(env.conn, "Paper01", str(tmp_path / "Paper01.pdf"), env.clock.now())
    with pytest.raises(qs.QueueTransitionError):
        qs.ingest_paper(env.conn, "NoPdf", None, env.clock.now())
    jid = qs.ingest_paper(env.conn, "NoPdf", None, env.clock.now(), pdf_sync_flag=qs.NO_PDF_ATTACHED)
    with pytest.raises(qs.QueueTransitionError, match="NO_PDF_ATTACHED"):
        qs.enqueue_paper(env.conn, jid, Env.chunker, env.clock.now())
    assert env.job("Paper01")["total_chunks"] == N_CHUNKS       # SKIPPED_LOW_SIGNAL not counted
    assert sum(c["status"] == qs.SKIPPED for c in env.chunks("Paper01")) == 1


def test_full_reextract_archives_old_chunks(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.worker().run()
    qs.full_reextract(env.conn, env.jobs["Paper01"], Env.chunker, env.clock.now(), env.cfg.non_recoverable)
    assert env.job("Paper01")["mode"] == qs.MODE_REEXTRACT
    env.worker().run()
    assert env.job("Paper01")["status"] == qs.EXTRACTED
    all_rows = qs.chunks(env.conn, env.jobs["Paper01"], include_archived=True)
    assert sum(r["archived"] for r in all_rows) == N_CHUNKS + 1
    assert len(env.mock.calls) == 2 * N_CHUNKS


def test_model_gone_404_cools_24h_and_falls_back_to_free_router(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1, models=(A, B))
    env.mock.add_rule(lambda i, m, c, t: http(404, "No endpoints found") if m in (A, B) else None)
    assert env.worker().run() == IDLE
    assert {c["model"] for c in env.mock.calls if c["status"] == 200} == {ROUTER}
    assert sum(1 for c in env.mock.calls if c["model"] in (A, B)) == 2      # each tried once, then 24 h cooldown
    until = env.conn.execute("SELECT until FROM model_cooldowns WHERE model_id = ?", (A,)).fetchone()[0]
    assert until - START >= 86400 - 60


def test_all_models_gone_pauses_for_user(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.mock.add_rule(lambda i, m, c, t: http(403, "region blocked"))
    assert env.worker().run() == PAUSED_USER
    assert qs.runtime(env.conn)["last_error"] == "ALL_MODELS_UNAVAILABLE"
    assert len(env.mock.calls) == 3


def test_two_json_failures_switch_to_next_model(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    env.mock.add_rule(lambda i, m, c, t: bad_json(m) if m == A and c["payload"] == "Paper01 chunk 0" else None)
    env.worker().run()
    calls = [c for c in env.mock.calls if c["payload"] == "Paper01 chunk 0"]
    assert [c["model"] for c in calls] == [A, A, B]
    assert env.job("Paper01")["status"] == qs.EXTRACTED


def test_context_limit_skips_small_models_and_dead_letters_when_none_fit(tmp_path):
    import yaml
    raw = yaml.safe_load((ROOT / "config" / "queue_limits.yaml").read_text(encoding="utf-8"))
    raw["openrouter_account"]["active_profile"] = "free_funded_1000_rpd"
    raw["model_routing"]["primary_chain"] = [{"id": A, "min_context_tokens": 2000},
                                             {"id": B, "min_context_tokens": 8000}]
    raw["model_routing"]["last_resort_auto_router"]["enabled"] = False
    env = Env(tmp_path, n_papers=1)
    env.cfg = build_config(raw, sidebar_models=[])
    env.worker().run()
    assert {c["model"] for c in env.mock.calls} == {B}          # A is too small for 3000 tokens
    raw["model_routing"]["primary_chain"][1]["min_context_tokens"] = 2500
    (tmp_path / "second").mkdir()
    env2 = Env(tmp_path / "second", n_papers=1)
    env2.cfg = build_config(raw, sidebar_models=[])
    env2.worker().run()
    assert env2.job("Paper01")["status"] == qs.DEAD_LETTER and not env2.mock.calls


def test_pause_signal_is_applied_between_chunks(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=1)
    w = env.worker()
    w.run(max_calls=2)
    qs.send_control(env.conn, "PAUSE", env.clock.now())
    assert env.worker().run() == PAUSED_USER and len(env.mock.calls) == 2
    qs.resume(env.conn, env.clock.now())
    assert env.worker().run() == IDLE and len(env.mock.calls) == N_CHUNKS
    assert env.job("Paper01")["status"] == qs.EXTRACTED


def test_research_db_never_has_partial_papers(tmp_path):
    env = Env(tmp_path, funded=True, n_papers=3)
    w = env.worker()
    for _ in range(3 * N_CHUNKS):
        w.run(max_calls=w.calls + 1)
        for ck in env.jobs:
            rows, status = env.research_rows(ck), env.job(ck)["status"]
            assert rows == (N_CHUNKS if status == qs.EXTRACTED else 0)


def test_reader_connection_never_sees_database_locked(tmp_path):
    env = Env(tmp_path, funded=True)
    errors, stop = [], threading.Event()

    def reader():
        con = qs.connect(tmp_path / "queue_state.db")
        while not stop.is_set():
            try:
                con.execute("SELECT status, completed_chunks, total_chunks FROM paper_jobs").fetchall()
                con.execute("SELECT * FROM worker_runtime").fetchall()
            except sqlite3.OperationalError as e:
                errors.append(str(e))
        con.close()
    t = threading.Thread(target=reader)
    t.start()
    try:
        env.worker().run()
    finally:
        stop.set()
        t.join()
    assert errors == []


# ---------------------------------------------------------------- helpers

def test_next_daily_reset_is_next_utc_midnight():
    t = datetime(2026, 12, 2, 23, 59, tzinfo=timezone.utc).timestamp()
    assert next_daily_reset(t) == datetime(2026, 12, 3, tzinfo=timezone.utc).timestamp()
    t0 = datetime(2026, 12, 3, tzinfo=timezone.utc).timestamp()
    assert next_daily_reset(t0) == t0 + 86400


def test_pid_lock_refuses_second_worker_and_takes_over_stale_lock(tmp_path):
    lock = PidLock(tmp_path / "data" / ".worker.lock")
    lock.acquire()
    other = PidLock(tmp_path / "data" / ".worker.lock")
    (tmp_path / "data" / ".worker.lock").write_text(str(os.getppid()), encoding="utf-8")  # parent process: alive on any OS (PID 1 does not exist on Windows)
    with pytest.raises(RuntimeError, match="another worker"):
        other.acquire()
    (tmp_path / "data" / ".worker.lock").write_text("999999999", encoding="utf-8")   # dead PID: stale
    other.acquire()
    assert other.held
    other.release()
    assert not (tmp_path / "data" / ".worker.lock").exists()


class _Handler(BaseHTTPRequestHandler):
    mode = "ok"

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if _Handler.mode == "rpm":
            body = json.dumps({"error": {"code": 429, "message": "Rate limit exceeded"}}).encode()
            self.send_response(429)
            self.send_header("X-RateLimit-Limit", "20")
            self.send_header("X-RateLimit-Remaining", "0")
            self.send_header("X-RateLimit-Reset", str(int((START + 60) * 1000)))
        else:
            body = json.dumps({"model": "vendor/model-a:free",
                               "choices": [{"message": {"content": '{"relationships": []}'}}]}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_real_caller_against_local_http_server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        call = make_openrouter_caller("test-key", base_url=f"http://127.0.0.1:{srv.server_port}",
                                      prompt_builder=lambda ck, text: text)
        m = ModelSpec(A, request_timeout_sec=5)
        chunk = {"chunk_id": 1, "citekey": "X", "payload": "text"}
        _Handler.mode = "ok"
        r = call(m, chunk)
        assert r.status == 200 and qe.classify(r, START, 20).group == qe.OK
        _Handler.mode = "rpm"
        r = call(m, chunk)
        k = qe.classify(r, START, 20)
        assert k.group == qe.RPM_429 and k.reset_at == START + 60
    finally:
        srv.shutdown()
