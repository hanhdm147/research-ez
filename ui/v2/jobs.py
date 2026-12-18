"""Background-job monitor of the new interface (sidebar + Home).

A job of the classic code (ui/classic_tools.py) is a thread + queue kept in st.session_state["job"] with a
"kind": "analysis" (AI extraction of one paper), "norm" (AI construct suggestions), "fam"
(construct families) or "agent" (gap-finding agent). The screen that owns the job follows it
(ui/classic_tools.py's follow_* functions, which also save the result and clear the job). Every other screen
only shows this small monitor, refreshed every few seconds by a fragment, with a button to the
owning screen. When the thread has finished, the owner must be opened once to save the result.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Dict, List, Optional, Tuple

import streamlit as st

from ui.v2.common import PENDING_KEY, t

# job kind -> (page, {view key: view}) of the screen that follows it
JOB_OWNER: Dict[str, Tuple[str, Dict[str, str]]] = {
    "analysis": ("library", {"v2_lib_view": "analyze"}),
    "norm": ("normalize", {"v2_norm_view": "assign"}),
    "fam": ("normalize", {"v2_norm_view": "families"}),
    "agent": ("gaps", {"v2_gapwork_view": "chat"}),
    "model": ("model", {}),
}
REFRESH_SECONDS = 3


def current_job() -> Optional[dict]:
    job = st.session_state.get("job")
    return job if isinstance(job, dict) else None


def job_state(job: dict) -> Dict:
    """{kind, citekey, elapsed (seconds), finished (thread ended, result not saved yet)}."""
    kind = job.get("kind", "analysis")
    if kind == "agent" and str(job.get("op", "")).startswith("model"):
        kind = "model"                     # B2: the research model has its own screen
    thread = job.get("thread")
    finished = thread is not None and not thread.is_alive()
    started = job.get("started_at") or time.time()
    return {"kind": kind if kind in JOB_OWNER else "analysis", "citekey": job.get("citekey") or "",
            "elapsed": max(0, int(time.time() - started)), "finished": finished}


def fmt_seconds(secs: int) -> str:
    m, s = divmod(int(secs), 60)
    return f"{m}:{s:02d}"


def job_lines(state: Dict) -> Tuple[str, str]:
    """(title line, status line) of a job, translated."""
    title = t("job_kind_" + state["kind"], ck=state["citekey"])
    status = t("job_finished") if state["finished"] else t("job_running", time=fmt_seconds(state["elapsed"]))
    return title, status


def _goto_owner(kind: str) -> None:
    # a fragment cannot switch pages itself: ask streamlit_app.py (pending navigation) and rerun the app
    page, views = JOB_OWNER.get(kind, JOB_OWNER["analysis"])
    st.session_state[PENDING_KEY] = {"page": page, "views": dict(views)}


def _monitor_body(where: str) -> None:
    job = current_job()
    if job is None:
        if where == "home":
            st.caption(t("job_none"))
        return
    state = job_state(job)
    title, status = job_lines(state)
    with st.container(border=True, key=f"job_box_{where}"):
        st.markdown(f"**⚙️ {title}**")
        st.caption(status)
        if st.button(t("job_btn_open"), key=f"job_open_{where}", width="stretch",
                     type="primary" if state["finished"] else "secondary"):
            _goto_owner(state["kind"])
            st.rerun(scope="app")


@st.fragment(run_every=REFRESH_SECONDS)
def _live_monitor(where: str) -> None:
    _monitor_body(where)


def job_monitor(where: str = "sidebar") -> None:
    """Small job card. Refreshes itself only while a job exists (no timer when idle)."""
    if current_job() is None:
        _monitor_body(where)
    else:
        _live_monitor(where)


# ------------------------------------------------------------ AI normalization jobs (Normalize screen)
def start_norm_job(kind: str, items: List[Dict], dictionary: List[Dict]) -> None:
    """Start an AI normalization job ("norm" or "fam") in a thread, in the same format as ui/classic_tools.py
    (st.session_state["job"]), so the classic follower and follow_norm_job() both understand it."""
    from core.norm_jobs import run_norm_worker
    from ui.api_settings import current_api_settings

    api = current_api_settings()
    q = queue.Queue()
    worker = threading.Thread(target=run_norm_worker, daemon=True,
                              args=(q, kind, items, dictionary, api["openrouter_choice"], api["gemini_choice"]))
    worker.start()
    st.session_state["job"] = {"kind": kind, "thread": worker, "queue": q, "started_at": time.time(),
                               "lot": 0, "lots": 1, "lot_started": time.time(), "log": []}


def _drain(job: dict) -> Optional[Dict]:
    """Read what the worker sent so far; returns the outcome when the job has ended."""
    while True:
        try:
            msg = job["queue"].get_nowait()
        except queue.Empty:
            break
        if msg[0] == "batch":
            job["lot"], job["lots"], job["lot_started"] = msg[1], msg[2], time.time()
        elif msg[0] == "event":
            job["log"].append((msg[1], msg[2]))
        elif msg[0] == "result":
            return {"ok": True, **msg[1]}
        elif msg[0] == "error":
            return {"ok": False, "error": str(msg[1])}
    if not job["thread"].is_alive() and job["queue"].empty():
        return {"ok": False, "error": "stopped"}
    return None


@st.fragment(run_every=2)
def follow_norm_job(kind: str) -> None:
    """Progress of a running "norm" / "fam" job WITHOUT blocking the page: a fragment that reads
    the queue every 2 s. When the job ends, the outcome goes to st.session_state["v2_nm_outcome"]
    and the whole page is drawn again with the AI buttons unlocked."""
    job = current_job()
    if job is None or job.get("kind") != kind:
        return
    outcome = _drain(job)
    if outcome is not None:
        st.session_state["v2_nm_outcome"] = {"kind": kind, **outcome}
        st.session_state["job"] = None
        st.rerun(scope="app")
    lots = max(1, int(job.get("lots") or 1))
    done = max(0, int(job.get("lot") or 1) - 1)
    st.progress(min(0.95, done / lots + 0.02), text=t("nm_job_progress", lot=max(1, job.get("lot") or 1), lots=lots,
                                                       time=fmt_seconds(time.time() - job["started_at"])))
