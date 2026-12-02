"""Background-job monitor of the new interface (sidebar + Home).

A job of the classic code (APP.py) is a thread + queue kept in st.session_state["job"] with a
"kind": "analysis" (AI extraction of one paper), "norm" (AI construct suggestions), "fam"
(construct families) or "agent" (gap-finding agent). The screen that owns the job follows it
(APP.py's follow_* functions, which also save the result and clear the job). Every other screen
only shows this small monitor, refreshed every few seconds by a fragment, with a button to the
owning screen. When the thread has finished, the owner must be opened once to save the result.
"""

from __future__ import annotations

import time
from typing import Dict, Optional, Tuple

import streamlit as st

from ui.v2.common import PENDING_KEY, t

# job kind -> (page, {view key: view}) of the screen that follows it
JOB_OWNER: Dict[str, Tuple[str, Dict[str, str]]] = {
    "analysis": ("library", {"v2_lib_view": "analyze"}),
    "norm": ("normalize", {"v2_norm_view": "table"}),
    "fam": ("normalize", {"v2_norm_view": "table"}),
    "agent": ("gaps", {"v2_gapwork_view": "chat"}),
}
REFRESH_SECONDS = 3


def current_job() -> Optional[dict]:
    job = st.session_state.get("job")
    return job if isinstance(job, dict) else None


def job_state(job: dict) -> Dict:
    """{kind, citekey, elapsed (seconds), finished (thread ended, result not saved yet)}."""
    kind = job.get("kind", "analysis")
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
    # a fragment cannot switch pages itself: ask APP_v2.py (pending navigation) and rerun the app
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
