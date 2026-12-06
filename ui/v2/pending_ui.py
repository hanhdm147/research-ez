"""UI of the pending-features batch (2026-12-04, spec docs/specs/pending-features.md), called from the Scout
screens, Settings and the sidebar. Layout changed after the design review of 2026-12-05 (dialogs instead of
expanders / one mixed popover):

  reading_line()          sidebar: "You read 3/20 · AI read 3" + thin progress bar (FB-64; streak cut 05/12)
  prisma_box()            Screen 3: compact PRISMA 2020 diagram + Expand (large dialog) + .svg download (FB-71)
  export_buttons(row)     Screen 3: "Other files" popover (.bib, Markdown .zip, FB-65) + Meeting (.ics, FB-67) and
                          Send to Zotero (FB-68) buttons that open dialogs
  scout_buttons(row)      Screen 1: "Import from Zotero" (FB-72) and "Chat history" (FB-100, only once a run
                          exists; it also holds "Check new", FB-66) on the Run Scout row, each a right-side drawer
  show_dialog(page)       draws the open dialog of this page (one per script run, Streamlit rule)
  track_page(url_path)    forgets an open dialog when the user moves to another page
  zotero_settings_box()   Settings: Zotero user id + key (FB-68)

A dialog stays open through full reruns because its name is kept in st.session_state[DIALOG_KEY] and the page
calls it again on every run; dismissing it (X, Esc, click outside) clears the name (on_dismiss callback).
"""

from __future__ import annotations

import os
from datetime import date, datetime, time as dtime, timedelta
from typing import Dict, List

import streamlit as st

from core import bg_jobs
from core import scout_prisma
from core import scout_store as store
from core import screening
from ui.v2 import bg_ui
from ui.v2.common import t

NEW_JOB_KEY = "pf_new_job"
NEW_RESULT_KEY = "pf_new_result"
ZI_KEY = "pf_zi"                # {"mode", "state", "cols"} after "Connect to Zotero"
ZI_ROWS_KEY = "pf_zi_rows"
ZP_CONFIRM_KEY = "pf_zp_confirm"
DIALOG_KEY = "pf_dialog"        # name of the open dialog, see DIALOGS
LAST_PAGE_KEY = "pf_dialog_page"
ICS_MINUTES = (30, 45, 60, 90)


# ------------------------------------------------------------------ dialogs (design review 05/12)
def open_dialog(name: str) -> None:
    st.session_state[DIALOG_KEY] = name


def close_dialog(*_args) -> None:
    st.session_state.pop(DIALOG_KEY, None)


def track_page(url_path: str) -> None:
    """Called by APP_v2.py on every run: a dialog left open on one screen must not pop up on another."""
    if st.session_state.get(LAST_PAGE_KEY) != url_path:
        st.session_state[LAST_PAGE_KEY] = url_path
        close_dialog()


def show_dialog(page: str) -> None:
    name = st.session_state.get(DIALOG_KEY)
    spec = DIALOGS.get(name or "")
    if not spec or spec["page"] != page:
        return
    st.dialog(t(spec["title"]), width=spec["width"], position=spec["position"], icon=spec["icon"],
              on_dismiss=close_dialog)(spec["body"])()


def _close_and_rerun() -> None:
    close_dialog()
    st.rerun()


# ------------------------------------------------------------------ FB-64 sidebar line
def reading_line() -> None:
    try:
        p = store.reading_progress()
    except Exception:  # noqa: BLE001 - the sidebar must never break a page
        return
    if not p["n_total"]:
        return
    with st.container(key="sc_sidebar_reading", gap="xxsmall"):
        st.caption(t("pf_read_line", read=p["n_read"], total=p["n_total"], ai=p["n_ai"]), help=t("pf_read_help"))
        st.progress(min(1.0, p["n_read"] / p["n_total"]))


# ------------------------------------------------------------------ FB-71 PRISMA 2020
def prisma_labels() -> Dict[str, str]:
    keys = list(screening.LABELS) + ["src_zotero", "src_manual"]
    return {k: t("pf_pr_" + k) for k in keys}


def prisma_svg() -> str:
    """The full diagram for the advisor packet ('' when there is nothing to draw or it does not add up)."""
    if not [r for r in store.list_runs() if r.get("status") == "done"] and not store.list_shortlist():
        return ""
    return scout_prisma.diagram(prisma_labels()) or ""


def prisma_box() -> None:
    with st.expander(t("pf_prisma_title"), icon=":material/account_tree:", key="pf_prisma_exp"):
        counts = scout_prisma.counts_from_log()
        if not counts["databases"]["identified"] and not counts["other"]["identified"]:
            st.caption(t("pf_prisma_empty"))
            return
        svg = scout_prisma.diagram(prisma_labels(), counts, compact=True)
        if svg is None:
            st.warning(t("pf_prisma_bad"))
            return
        st.caption(t("pf_prisma_help"))
        # st.image takes an SVG string (st.html strips <svg>, found in the browser walk 04/12)
        st.image(svg, width="stretch", alt=t("pf_prisma_alt"))
        row = st.container(horizontal=True, key="pf_prisma_row")
        row.button(t("pf_prisma_expand"), key="pf_prisma_expand", icon=":material/open_in_full:",
                   on_click=open_dialog, args=("prisma",))
        full = scout_prisma.diagram(prisma_labels(), counts) or svg
        row.download_button(t("pf_prisma_dl"), full.encode("utf-8"), file_name="prisma_2020.svg",
                            mime="image/svg+xml", key="pf_prisma_dl", icon=":material/download:")


def _prisma_dialog() -> None:
    svg = scout_prisma.diagram(prisma_labels())
    if svg is None:
        st.warning(t("pf_prisma_bad"))
        return
    st.image(svg, width="stretch", alt=t("pf_prisma_alt"))


# ------------------------------------------------------------------ Screen 3 export bar
def _labels() -> Dict[str, str]:
    from core import framing

    return {k: t("lr_col_" + k) for k in framing.DEFAULT_LABELS}


def _zotero_creds():
    return os.getenv("ZOTERO_USER_ID", "").strip(), os.getenv("ZOTERO_API_KEY", "").strip()


def _zp_send(user: str, key: str) -> None:
    from core import zotero_push as zp
    labels = {"title": t("pf_zp_note_title"), "curiosity": t("lr_col_curiosity"), "rq": t("rd_f_rq"),
              "motivation": t("rd_f_motivation"), "limitation": t("rd_f_limitation"), "future": t("rd_f_future")}
    st.session_state.pop(ZP_CONFIRM_KEY, None)
    try:
        res = zp.push(user, key, labels=labels)
        st.session_state["pf_zp_result"] = ("ok", res)
    except zp.ZoteroPushError as e:
        st.session_state["pf_zp_result"] = ("err", {"code": e.code, "status": e.status})


def _zp_ask() -> None:
    st.session_state[ZP_CONFIRM_KEY] = True
    st.session_state.pop("pf_zp_result", None)


def _zp_cancel() -> None:
    st.session_state.pop(ZP_CONFIRM_KEY, None)


def _zotero_push_dialog() -> None:
    from core import zotero_push as zp
    res = st.session_state.get("pf_zp_result")
    if res:
        kind, data = res
        if kind == "ok":
            st.success(t("pf_zp_done", sent=data["sent"], failed=data["failed"]))
        else:
            st.error(t("pf_zp_err_" + data["code"], status=data.get("status") or "?"))
    user, key = _zotero_creds()
    if not (user and key):
        st.caption(t("pf_zp_no_key"))
        return
    todo = zp.to_push()
    if not todo:
        st.caption(t("pf_zp_none"))
        return
    if not st.session_state.get(ZP_CONFIRM_KEY):
        st.button(t("pf_zp_send", n=len(todo)), key="pf_zp_send", icon=":material/upload:", on_click=_zp_ask)
        return
    st.warning(t("pf_zp_confirm", n=len(todo)))
    row = st.container(horizontal=True)
    row.button(t("pf_zp_yes"), key="pf_zp_yes", type="primary", on_click=_zp_send, args=(user, key))
    row.button(t("pf_zp_cancel"), key="pf_zp_cancel", on_click=_zp_cancel)


def _ics_dialog() -> None:
    from core import framing

    st.caption(t("pf_ics_help"))
    c1, c2 = st.columns(2)
    day = c1.date_input(t("pf_ics_date"), value=date.today() + timedelta(days=7), key="pf_ics_date")
    at = c2.time_input(t("pf_ics_time"), value=dtime(9, 0), key="pf_ics_time", step=900)
    if st.session_state.get("pf_ics_len") not in ICS_MINUTES:
        st.session_state["pf_ics_len"] = 60
    minutes = st.segmented_control(t("pf_ics_len"), ICS_MINUTES, key="pf_ics_len",
                                   format_func=lambda n: t("pf_ics_min", n=n)) or 60
    title = st.text_input(t("pf_ics_title_field"), value=t("pf_ics_default_title"), key="pf_ics_name")
    ics = framing.to_ics(datetime.combine(day, at), minutes, title, _labels())
    st.download_button(t("pf_ics_dl"), ics.encode("utf-8"), file_name="advisor_meeting.ics", mime="text/calendar",
                       key="pf_ics_dl", icon=":material/event:", type="primary", width="stretch")


def export_buttons(row, bib: bytes) -> None:
    """Drawn in the export row of Screen 3, after Excel and the advisor packet."""
    from core import framing

    with row.popover(t("pf_other_files"), help=t("pf_other_files_help"), icon=":material/folder_zip:",
                     key="pf_other_files"):
        st.download_button(t("lr_dl_bib"), bib, file_name="shortlist.bib", mime="application/x-bibtex",
                           key="lr_dl_bib", width="stretch")
        st.download_button(t("pf_md_dl"), framing.to_markdown_zip(_labels()), file_name="research_ez_notes.zip",
                           mime="application/zip", key="pf_md_dl", help=t("pf_md_help"), icon=":material/description:",
                           width="stretch")
    row.button(t("pf_ics_btn"), key="pf_ics_btn", icon=":material/event:", on_click=open_dialog, args=("ics",))
    row.button(t("pf_zp_btn"), key="pf_zp_btn", icon=":material/north_east:", on_click=open_dialog,
               args=("zotero_push",))


# ------------------------------------------------------------------ FB-66 new papers since a saved search
def _openalex_key() -> str:
    from ui.v2.page_scout import _openalex_key as key
    return key()


def _client():
    from core import openalex as oa
    return oa.Client(_openalex_key())


def ss_run_day(run: Dict) -> date:
    from core import scout_search as ss
    return ss.run_since(run) or date.today()


def _start_check(run: Dict, since: date = None) -> None:
    from core import scout_search as ss
    client = _client()
    exclude = store.known_ids()

    def work(job):
        job.step(0, "")
        out = ss.new_since(client, run, exclude=exclude, since=since,
                           on_status=lambda code, params=None: job.log(code, **(params or {})))
        job.step(1, "")
        return {"run_id": run["run_id"], **out}

    st.session_state.pop(NEW_RESULT_KEY, None)
    st.session_state[NEW_JOB_KEY] = bg_jobs.start("newcheck", run["run_id"], 1, work)


def _save_new(result: Dict, picked: List[int]) -> int:
    run = store.get_run(result["run_id"]) or {}
    rows = [result["rows"][i] for i in picked if i < len(result["rows"])]
    counts = result.get("counts") or {}
    rid = f"new_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    store.start_run(rid, "", run.get("topic") or "", run.get("year_from"), run.get("year_to"), run.get("min_tier") or 0)
    n = store.save_kept(rid, rows, {r["openalex_id"]: {} for r in rows})
    store.update_run(rid, queries=run.get("queries") or [], n_returned=counts.get("returned", 0),
                     n_unique=counts.get("unique", 0), n_after_tier=counts.get("after_tier", 0),
                     n_shown=counts.get("shown", 0), n_kept=n, calls=result.get("calls", 0),
                     cost_usd=result.get("cost_usd", 0.0), status="done", finished_at=store._now())
    return n


def _row_table(rows: List[Dict], status: bool = False):
    import pandas as pd
    data = []
    for r in rows:
        d = {}
        if status:
            d[t("pf_zi_col_status")] = t("pf_zi_status_" + (r.get("status") or "new"))
        tier = r.get("tier_tier") or 0
        d.update({t("pf_col_tier"): f"T{tier}" if tier else "—", t("pf_col_year"): r.get("year") or 0,
                  t("pf_col_title"): r.get("title") or "?", t("pf_col_journal"): r.get("journal") or ""})
        data.append(d)
    return pd.DataFrame(data)


def _saved_runs() -> List[Dict]:
    return [r for r in store.list_runs() if r.get("status") == "done" and r.get("topic")
            and not str(r.get("run_id")).startswith(("new_", "zotero"))]


def new_check_monitor() -> None:
    """Screen 1, outside the drawer: follows a running check; when it ends the page reruns and the drawer
    (still open by name) shows the result."""
    jid = st.session_state.get(NEW_JOB_KEY)
    if not jid:
        return
    job = bg_ui.monitor(jid, "newcheck")
    if job and job["status"] == "running":
        return
    st.session_state.pop(NEW_JOB_KEY, None)
    if job:
        bg_ui.result_note(job)
        if job["status"] == "done":
            st.session_state[NEW_RESULT_KEY] = job.get("result") or {}


def _new_since_body(in_dialog: bool = True) -> None:
    runs = _saved_runs()
    if not runs:
        st.caption(t("pf_prisma_empty"))
        return
    st.caption(t("pf_new_help"))
    labels = {r["run_id"]: t("pf_new_run", topic=r["topic"], date=(r.get("created_at") or "")[:10]) for r in runs}
    rid = st.selectbox(t("pf_new_pick"), list(labels), format_func=labels.get, key="pf_new_pick")
    run = next(r for r in runs if r["run_id"] == rid)
    # browser walk 04/12: a search made today gives "since today"; the user may move the day back
    if st.session_state.get("pf_new_since_for") != rid:
        st.session_state["pf_new_since_for"] = rid
        st.session_state["pf_new_since"] = ss_run_day(run)
    since = st.date_input(t("pf_new_since"), key="pf_new_since", max_value=date.today())
    if st.session_state.get(NEW_JOB_KEY):
        st.info(t("pf_new_running"))
        return
    ready = bool(_openalex_key())
    if not ready:
        st.caption(t("sc_no_openalex"))
    if st.button(t("pf_new_check"), key="pf_new_check", disabled=not ready, icon=":material/refresh:"):
        _start_check(run, since)
        st.rerun()      # full rerun: the job card appears on the page
    result = st.session_state.get(NEW_RESULT_KEY)
    if not result or result.get("run_id") != rid:
        return
    rows = result.get("rows") or []
    since = (result.get("counts") or {}).get("since") or ""
    if not rows:
        st.info(t("pf_new_none", since=since))
        return
    st.caption(t("pf_new_found_n", n=len(rows), since=since))
    st.dataframe(_row_table(rows), key="pf_new_table", on_select="rerun", selection_mode="multi-row",
                 hide_index=True, width="stretch")
    picked = list(((st.session_state.get("pf_new_table") or {}).get("selection") or {}).get("rows") or [])
    if st.button(t("pf_new_save", n=len(picked)), key="pf_new_save", type="primary", disabled=not picked):
        n = _save_new(result, picked)
        st.session_state.pop(NEW_RESULT_KEY, None)
        st.toast(t("pf_new_saved", n=n))
        if in_dialog:
            _close_and_rerun()
        else:
            st.rerun()


def _new_since_dialog() -> None:
    _new_since_body(in_dialog=True)


# ------------------------------------------------------------------ FB-72 Zotero import
def _zi_connect() -> None:
    from core import scout_zotero as sz
    reader, mode, state = sz.open_source()
    info = {"mode": mode, "state": state, "cols": []}
    try:
        if reader is not None:
            info["cols"] = sz.collections(reader)
    except Exception as e:  # noqa: BLE001 - shown in the box, never breaks the page
        info["error"] = str(e)[:200]
    finally:
        sz.close_source(reader)
    st.session_state[ZI_KEY] = info
    st.session_state.pop(ZI_ROWS_KEY, None)


def _zi_preview(collection_key: str) -> None:
    from core import scout_zotero as sz
    reader, mode, _state = sz.open_source()
    try:
        if reader is None:
            st.session_state[ZI_KEY] = {"mode": mode, "state": _state, "cols": []}
            return
        rows = sz.preview(reader, collection_key)
    except Exception as e:  # noqa: BLE001
        st.session_state[ZI_KEY]["error"] = str(e)[:200]
        return
    finally:
        sz.close_source(reader)
    matched = 0
    if _openalex_key() and any(r.get("doi") for r in rows):
        try:
            matched = sz.enrich(rows, _client())
        except Exception:  # noqa: BLE001 - OpenAlex is a bonus: the Zotero data is enough
            matched = 0
    st.session_state[ZI_ROWS_KEY] = {"collection": collection_key, "rows": rows, "matched": matched}


def _zotero_import_body(in_dialog: bool = True) -> None:
    st.caption(t("pf_zi_help"))
    st.button(t("pf_zi_connect"), key="pf_zi_connect", on_click=_zi_connect, icon=":material/link:")
    info = st.session_state.get(ZI_KEY)
    if not info:
        return
    if info.get("error"):
        st.error(t("pf_zi_error", err=info["error"]))
    if info["mode"] == "none":
        st.warning(t("pf_zi_none"))
        return
    st.caption(t("pf_zi_mode_" + info["mode"]))
    cols = info.get("cols") or []
    if not cols:
        st.caption(t("pf_zi_no_collections"))
        return
    names = dict(cols)
    ckey = st.selectbox(t("pf_zi_collection"), list(names), format_func=names.get, key="pf_zi_collection")
    st.button(t("pf_zi_preview"), key="pf_zi_preview", on_click=_zi_preview, args=(ckey,))
    prev = st.session_state.get(ZI_ROWS_KEY)
    if not prev or prev.get("collection") != ckey:
        return
    rows = prev["rows"]
    from core import scout_zotero as sz
    c = sz.describe(rows)
    st.caption(t("pf_zi_counts", new=c["new"], known=c["known"]))
    if prev.get("matched"):
        st.caption(t("pf_zi_enriched", n=prev["matched"]))
    if rows:
        st.dataframe(_row_table(rows, status=True), key="pf_zi_table", hide_index=True, width="stretch")
    if st.button(t("pf_zi_add", n=c["new"]), key="pf_zi_add", type="primary", disabled=not c["new"]):
        n = sz.import_rows(rows)
        st.session_state.pop(ZI_ROWS_KEY, None)
        st.toast(t("pf_zi_added", n=n))
        if in_dialog:
            _close_and_rerun()
        else:
            st.rerun()


def _zotero_import_dialog() -> None:
    _zotero_import_body(in_dialog=True)


def zotero_page() -> None:
    """UX-3 (item 11): full-width sidebar sub-page for Zotero import."""
    with st.container(border=True, key="pf_zi_box"):
        _zotero_import_body(in_dialog=False)


def scout_buttons(row) -> None:
    """Screen 1, right end of the Run Scout row: secondary ways to add papers (design review 05/12)."""
    row.button(t("pf_zi_title"), key="pf_zi_btn", icon=":material/add:", on_click=open_dialog,
               args=("zotero_import",))
    # FB-100 (Hân 05/12): "Check new" became "Chat history"; the new-since check moved into that drawer
    if history_runs():  # a first-time user never sees an empty history
        row.button(t("pf_hist_btn"), key="pf_hist_btn", icon=":material/history:", on_click=open_dialog,
                   args=("history",))


# ------------------------------------------------------------------ FB-100 chat history
HIST_DAYS = 30


def _is_history_run(run: Dict) -> bool:
    return bool(run.get("thread_id")) and run.get("status") in ("running", "done") and not str(
        run.get("run_id")).startswith(("new_", "zotero"))


def history_runs() -> List[Dict]:
    """Agent-team runs, newest first."""
    return [r for r in store.list_runs() if _is_history_run(r)]


def history_name(run: Dict) -> str:
    """"Lượt tìm ngày DD tháng MM năm YYYY lúc HH:MM (keywords)" in the UI language."""
    when = store.run_when(run)
    if when is None:
        return run.get("topic") or "?"
    return t("pf_hist_name", d=f"{when.day:02d}", m=f"{when.month:02d}", y=when.year, hm=when.strftime("%H:%M"),
             kw=store.run_keywords(run) or "…")


def _history_list() -> List[Dict]:
    today = date.today()
    with st.container(key="pf_hist_dates", gap=None):
        rng = st.date_input(t("pf_hist_range"), value=(today - timedelta(days=HIST_DAYS), today),
                            max_value=today, key="pf_hist_range")
    start, end = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2
                  else ((rng[0], rng[0]) if isinstance(rng, (tuple, list)) and rng else (None, None)))
    return [r for r in store.runs_between(start, end) if _is_history_run(r)]


def _history_dialog() -> None:
    st.caption(t("pf_hist_help"))
    runs = _history_list()
    if not runs:
        st.info(t("pf_hist_none"))
    else:
        _history_rows(runs, switch_to_scout=False)
    if _saved_runs():   # FB-66 kept: the new-since check now opens from here (one drawer at a time)
        if st.button(t("pf_new_btn"), key="pf_new_btn", type="tertiary", icon=":material/update:"):
            open_dialog("new_since")
            st.rerun()          # full rerun: one drawer closes, the other opens


def history_page() -> None:
    """UX-3 (item 11): full-width sidebar sub-page for Chat history and Check new papers."""
    new_check_monitor()
    with st.container(height=480, border=True, key="pf_hist_box"):
        st.caption(t("pf_hist_help"))
        runs = _history_list()
        if not runs:
            st.info(t("pf_hist_none"))
        else:
            _history_rows(runs, switch_to_scout=True)
    if _saved_runs():
        with st.container(border=True, key="pf_new_box"):
            st.subheader(t("pf_new_title"))
            _new_since_body(in_dialog=False)


def _history_rows(runs: List[Dict], switch_to_scout: bool = False) -> None:
    from ui.v2 import page_scout
    from ui.v2.common import go
    for r in runs:
        with st.container(border=True, key=f"pf_hist_{r['run_id']}"):
            row = st.container(horizontal=True, vertical_alignment="center")
            row.markdown(f"**{history_name(r)}**")
            row.space("stretch")
            # on the history sub-page, switch to Screen 1; inside a dialog, close it with a full rerun
            if row.button(t("pf_hist_open"), key=f"pf_hist_open_{r['run_id']}", icon=":material/table_view:"):
                page_scout.open_history(r["thread_id"])
                if switch_to_scout:
                    go("scout")
                else:
                    st.rerun()
            state = t("pf_hist_running") if r.get("status") == "running" else t("pf_hist_done")
            idea = " ".join(str(r.get("idea") or r.get("topic") or "").split())
            st.caption(f"{state} · " + t("pf_hist_counts", shown=r.get("n_shown") or 0,
                                         kept=(r.get("n_kept") or 0) + (r.get("n_snow_kept") or 0))
                       + (f" · _{idea[:110]}{'…' if len(idea) > 110 else ''}_" if idea else ""))


DIALOGS: Dict[str, Dict] = {
    "prisma": {"page": "litreview", "title": "pf_prisma_title", "width": "large", "position": "center",
               "icon": ":material/account_tree:", "body": _prisma_dialog},
    "ics": {"page": "litreview", "title": "pf_ics_title", "width": "small", "position": "center",
            "icon": ":material/event:", "body": _ics_dialog},
    "zotero_push": {"page": "litreview", "title": "pf_zp_title", "width": "small", "position": "center",
                    "icon": ":material/north_east:", "body": _zotero_push_dialog},
    "zotero_import": {"page": "scout", "title": "pf_zi_title", "width": "medium", "position": "right",
                      "icon": ":material/library_books:", "body": _zotero_import_dialog},
    "new_since": {"page": "scout", "title": "pf_new_title", "width": "medium", "position": "right",
                  "icon": ":material/update:", "body": _new_since_dialog},
    "history": {"page": "scout", "title": "pf_hist_title", "width": "medium", "position": "right",
                "icon": ":material/history:", "body": _history_dialog},
}


# ------------------------------------------------------------------ Settings: Zotero user id + key
def zotero_settings_box() -> None:
    from ui.api_settings import ENV_PATH
    with st.container(border=True, key="set_zotero_box"):
        st.markdown(f"**{t('pf_set_zot_title')}**")
        st.markdown(t("pf_set_zot_body"))
        user, key = _zotero_creds()
        if user and key:
            st.success(t("pf_set_zot_have", user=user))
        c1, c2 = st.columns(2)
        uid = c1.text_input(t("pf_set_zot_user"), value=user, key="pf_set_zot_user", placeholder="1234567")
        new_key = c2.text_input(t("pf_set_zot_key"), key="pf_set_zot_key", type="password")
        if st.button(t("pf_set_zot_save"), key="pf_set_zot_save"):
            uid = (uid or "").strip()
            new_key = (new_key or "").strip() or key
            if not uid.isdigit() or not new_key:
                st.error(t("pf_set_zot_bad"))
                return
            import dotenv
            if not os.path.exists(ENV_PATH):
                open(ENV_PATH, "a").close()
            dotenv.set_key(ENV_PATH, "ZOTERO_USER_ID", uid)
            dotenv.set_key(ENV_PATH, "ZOTERO_API_KEY", new_key)
            os.environ["ZOTERO_USER_ID"], os.environ["ZOTERO_API_KEY"] = uid, new_key
            st.session_state.pop("pf_set_zot_key", None)
            st.toast(t("pf_set_zot_saved"))
            st.rerun()
