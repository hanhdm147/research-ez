"""Progress cards for the background AI jobs of Research EZ Scout (core/bg_jobs.py).

UX review 04/12 (issue 1): the Scout run, the "Draft the next 15" call and the Key Paper Reader run in a
thread; the page stays usable. A card polls the jobs table every 1.5 s (a fragment with run_every):
progress bar, elapsed time, what is being done now, the last log lines and a Cancel button. When the
job ends, the whole page is drawn once more (st.rerun) so the result appears.
"""

from __future__ import annotations

from typing import Dict, Optional

import streamlit as st

from core import bg_jobs
from ui.v2.common import go, t

POLL_SECONDS = 1.5
# job kind -> page that shows the result
JOB_PAGE = {"scout": "scout", "draft": "scout", "read": "reader", "newcheck": "scout"}


def _fmt(secs: int) -> str:
    m, s = divmod(int(secs or 0), 60)
    return f"{m}:{s:02d}"


def log_line(ev: Dict) -> str:
    params = ev.get("params") or {}
    if ev.get("code") == "node":
        return f"**{t('sc_node_' + params.get('node', ''))}**"
    try:
        return t("ev_" + ev["code"], **params)
    except Exception:  # noqa: BLE001 - an unknown code must not break the card
        return ev.get("code", "")


def current_text(job: Dict) -> str:
    cur = job.get("current") or ""
    if job.get("kind") == "scout" and cur:
        return t("sc_next_running", step=t("sc_node_" + cur))
    return cur


def _seen_key(job_id: str) -> str:
    return f"bgjob_seen_{job_id}"


def monitor(job_id: str, key: str, quiet: bool = False) -> Optional[Dict]:
    """Draw the progress card of a job; returns the job row (None when unknown).
    Polls while the job runs; when it ends, reruns the page once so the result is drawn.
    quiet: poll without drawing, when something else already shows this job (FB-146: the chat popup)."""
    job = bg_jobs.get(job_id)
    if job is None:
        return None
    running = job["status"] == "running"

    def card():
        j = bg_jobs.get(job_id) or job
        if j["status"] != "running":
            if not st.session_state.get(_seen_key(job_id)):
                st.session_state[_seen_key(job_id)] = True
                st.rerun(scope="app")
            return
        if quiet:
            return
        with st.container(border=True, key=f"bg_card_{key}"):
            total = max(1, int(j.get("total") or 1))
            done = min(int(j.get("done") or 0), total)
            st.progress(done / total, text=t("bg_progress", kind=t("bg_kind_" + j["kind"]), done=done, total=total,
                                             time=_fmt(j.get("elapsed"))))
            now = current_text(j)
            if now:
                st.caption(now if now.startswith("⏳") else "⏳ " + now)
            lines = [log_line(ev) for ev in (j.get("log") or [])[-4:]]
            if lines:
                st.caption("  \n".join(lines))
            row = st.container(horizontal=True, vertical_alignment="center")
            if j.get("cancel"):
                row.caption(t("bg_cancelling"))
            else:
                row.button(t("bg_cancel"), key=f"bg_cancel_{key}", on_click=bg_jobs.cancel, args=(job_id,),
                           help=t("bg_cancel_help"))
            row.caption(t("bg_leave_ok"))

    st.fragment(card, run_every=POLL_SECONDS if running else None)()
    return bg_jobs.get(job_id)


def result_note(job: Dict) -> None:
    """One line about how a finished job ended (failed / cancelled / interrupted)."""
    status = job.get("status")
    if status == "failed":
        st.error(t("bg_failed", err=job.get("error") or "?"))
    elif status in ("cancelled", "interrupted"):
        st.warning(t("bg_" + status, done=job.get("done") or 0, total=job.get("total") or 0))


def sidebar() -> None:
    """Show compact links to running jobs and remove the slot when they finish."""
    if not bg_jobs.running():
        return

    @st.fragment(run_every=3)
    def cards():
        jobs = bg_jobs.running()
        if not jobs:
            st.rerun(scope="app")
        with st.container(key="sb_jobs_slot", gap=None):
            for job in jobs:
                label = t("bg_sidebar", kind=t("bg_kind_" + job["kind"]), done=job.get("done") or 0,
                          total=job.get("total") or 0, time=_fmt(job.get("elapsed")))
                page = JOB_PAGE.get(job["kind"])
                if page:
                    if st.button(label, key=f"bg_side_{job['job_id']}", type="tertiary", width="stretch",
                                 icon=":material/progress_activity:", help=t("bg_open")):
                        go(page)
                else:
                    st.caption(label)

    cards()
