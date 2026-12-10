"""Projects and papers in the Scout shortlist."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter
from datetime import date
from hashlib import sha256
from html import escape
from math import cos, sin, tau
from pathlib import Path

import altair as alt
import streamlit as st

from core import library_snowball, library_topic_map, openalex
from core import library_storage as storage
from ui.v2 import page_reader, pending_ui, style_v2, theme_tokens
from ui.v2.common import WORKFLOW, go, help_tip, lang, stepper, t
from ui.v2.i18n import translate
from ui.v2.page_scout import _md_escape

STATUSES = page_reader.STATUS
FILTERS = {"ls_search": "", "ls_pdf": "all", "ls_read": "all", "ls_source": "all", "ls_rank": "all", "ls_order": "newest"}
ROW = [0.36, 0.64, 0.52, 5.75, 2.1, 0.48]
RANKS = {"all": None, "Q1": {1}, "Q2": {2}, "q34": {3, 4}, "unranked": {5}}
ORDERS = ("newest", "year", "citations", "sjr")
MAP_LEGEND = (("seed", "forest"), ("overlap", "warnRail"), ("related", "caption"))     # theme token names
OPERATION_ERRORS = (storage.LibraryError, OSError, sqlite3.Error)


def _error(exc):
    if isinstance(exc, storage.LibraryError):
        return t(f"ls_error_{exc.code}", detail=exc.detail)
    return t("ls_error_operation")


def _action(operation, *args, message=None, **kwargs):
    try:
        result = operation(*args, **kwargs)
    except OPERATION_ERRORS as exc:
        st.warning(_error(exc))
        return
    if message:
        st.session_state["ls_notice"] = message(result)
        st.rerun()


def _project_form(*, base_dir=None, placement="header"):
    suffix = "" if placement == "header" else f"_{placement}"
    with st.popover(t("ls_create"), key=f"ls_project_new{suffix}", icon=":material/add:", width="stretch"):
        with st.form(f"ls_project_form_new{suffix}", clear_on_submit=True, border=False):
            name = st.text_input(t("ls_project_name"), key=f"ls_project_name_new{suffix}")
            submitted = st.form_submit_button(t("ls_save"), key=f"ls_project_save_new{suffix}")
        if submitted:
            _action(storage.create_project, name, base_dir=base_dir, message=lambda _: t("ls_created"))


def _step():
    return WORKFLOW.index("scout_library") + 1


def _add_papers():
    with st.popover(t("ls_add_papers"), key="ls_add_papers", icon=":material/add:"):
        st.button(t("ls_add_upload_pdf"), key="ls_add_upload_pdf", icon=":material/upload_file:",
                  width="stretch", on_click=pending_ui.open_dialog, args=("library_upload",))
        pending_ui.zotero_import_button()


def _header(base_dir):
    with st.container(key="page_head"):
        left, right = st.columns([0.28, 0.72], vertical_alignment="center")
        crumb = "Research EZ · " + t("step_badge", n=_step(), total=len(WORKFLOW))
        title = re.sub(r"^\d+\.\s*", "", t("nav_scout_library"))
        left.html(f'<p class="rez-crumb">{escape(crumb)}</p><h1 class="rez-title">{escape(title)}</h1>')
        with right, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                                 gap="xsmall", key="page_head_tools", wrap=False):
            stepper(_step())
            with st.container(width="content"):
                _project_form(base_dir=base_dir)
            _add_papers()
            help_tip("ls_help", "page_scout_library")


def _quick_filter(mode):
    st.session_state.update(FILTERS, ls_key_only=False)
    st.session_state.pop("ls_tabs", None)
    _close_snowball_paper()
    st.session_state["ls_quick"] = mode
    st.session_state["ls_scope"] = "inbox" if mode == "inbox_count" else "all"
    if mode == "missing_pdf_count":
        st.session_state["ls_pdf"] = "missing_pdf"
    elif mode == "ready_to_read_count":
        st.session_state["ls_pdf"] = "has_pdf"


def _clear_quick_marker():
    st.session_state["ls_quick"] = None


def _kpi_tone(code, value):
    if value > 0:
        if code in ("inbox_count", "missing_pdf_count"):
            return "warning"
        if code == "ready_to_read_count":
            return "ready"
    return "neutral"


def _kpis(kpis):
    for col, (code, value) in zip(st.columns(4, gap="small"), kpis.items()):
        active = st.session_state.get("ls_quick") == code
        label = t(f"ls_{code}")
        tone = _kpi_tone(code, value)
        tile = col.container(key=f"ls_kpi_tone_{tone}_{code}", gap=None)
        tile.button(f"**{value}** · {label}", key=f"ls_kpi_{code}", width="stretch",
                   type="primary" if active else "secondary", on_click=_quick_filter,
                   args=(None if active or code == "project_count" else code,),
                   help=t("ls_clear_quick") if active or code == "project_count" else label,
                   icon=":material/filter_alt_off:" if active else None)


def _set_scope(scope):
    _clear_quick_marker()
    st.session_state["ls_scope"] = scope
    st.session_state.pop("ls_tabs", None)
    st.session_state.pop(f"ls_sb_project_{scope}", None)
    _close_snowball_paper()
    _close_paper()


def _delete_project(project_id):
    storage.delete_project(project_id)
    if st.session_state.get("ls_scope") == project_id:
        _set_scope("inbox")


def _project_actions(project, base_dir):
    pid = project["id"]
    with st.popover(t("ls_project_actions"), key=f"ls_project_actions_{pid}", icon=":material/more_horiz:"):
        if st.button(t("ls_open_folder"), key=f"ls_open_folder_{pid}", width="stretch"):
            _action(storage.open_project_folder, pid, base_dir=base_dir)
        with st.form(f"ls_project_rename_{pid}", border=False):
            st.caption(t("ls_rename_help"))
            name = st.text_input(t("ls_project_name"), value=project["name"], key=f"ls_project_name_{pid}")
            rename = st.form_submit_button(t("ls_rename"), key=f"ls_project_save_{pid}")
        if rename:
            _action(storage.rename_project, pid, name, message=lambda _: t("ls_renamed"))
        st.caption(t("ls_delete_project_help"))
        if st.button(t("ls_confirm_delete"), key=f"ls_confirm_project_{pid}", help=t("ls_delete_project")):
            _action(_delete_project, pid, message=lambda _: t("ls_project_deleted"))


def _dashboard(projects, base_dir, inbox_count, scout_inbox_count):
    if inbox_count:
        with st.container(horizontal=True, border=True, vertical_alignment="center", key="ls_inbox_banner"):
            st.markdown(t("ls_inbox_banner", count=inbox_count, scout_count=scout_inbox_count))
            st.button(t("ls_classify_now"), key="ls_classify_now", type="primary",
                      on_click=_set_scope, args=("inbox",))
    stats = storage.get_project_stats()
    if not projects:
        with st.container(border=True, gap="xsmall", key="ls_dashboard_empty"):
            st.caption(t("ls_no_projects"))
            with st.container(width="content"):
                _project_form(base_dir=base_dir, placement="card")
        return
    cards = list(projects.values())
    featured = None if inbox_count else cards[0]["id"]
    for start in range(0, len(cards), 3):
        for col, project in zip(st.columns(3, gap="small"), cards[start:start + 3]):
            with col, st.container(border=True, gap="xsmall", height="stretch"):
                pid = project["id"]
                st.text(project["name"], width="stretch")
                if counts := stats.get(pid):
                    st.caption(t("ls_project_stats", **counts))
                with st.container(horizontal=True, gap="xsmall", vertical_alignment="center"):
                    st.button(t("ls_open_project"), key=f"ls_open_project_{pid}",
                              type="primary" if pid == featured else "secondary",
                              on_click=_set_scope, args=(pid,))
                    _project_actions(project, base_dir)


def _workspace_nav(scope, projects, base_dir):
    with st.container(horizontal=True, vertical_alignment="center", gap="xsmall", key="ls_workspace_nav"):
        st.button(t("ls_back_projects"), key="ls_back_projects", on_click=_set_scope, args=("dashboard",))
        if scope in projects:
            name = escape(projects[scope]["name"])
            st.html(f'<strong class="rez-ls-project-name" title="{name}">{name}</strong>', width="content")
            _project_actions(projects[scope], base_dir)
        else:
            st.text(t("ls_inbox_count" if scope == "inbox" else "ls_all_papers"), width="content")
        _add_papers()


def _filters():
    with st.container(key="ls_filter_tray"):
        search, pdf, stars, more = st.columns([3.8, 2.2, 1.5, 1.8], gap="xsmall",
                                              vertical_alignment="center", wrap=False)
    term = search.text_input(t("ls_search"), placeholder=t("ls_search_hint"), key="ls_search",
                             label_visibility="collapsed")
    pdf_filter = _filter_picker(pdf, "ls_pdf", ("all", "has_pdf", "missing_pdf"), compact=True)
    key_only = stars.checkbox(t("ls_key_only"), key="ls_key_only")
    advanced_keys = ("ls_read", "ls_source", "ls_rank", "ls_order")
    active = sum(st.session_state.get(key, FILTERS[key]) != FILTERS[key] for key in advanced_keys)
    label = t("ls_more_filters_active", n=active) if active else t("ls_more_filters")
    with more.popover(label, key="ls_more_filters", icon=":material/tune:"):
        read = _filter_picker(st, "ls_read", ("all", *STATUSES))
        source = _filter_picker(st, "ls_source", ("all", "scout", "snowball", "manual"))
        rank = _filter_picker(st, "ls_rank", tuple(RANKS))
        order = _filter_picker(st, "ls_order", ORDERS)
        if active:
            st.button(t("ls_clear_more_filters"), key="ls_clear_more_filters", type="tertiary",
                      on_click=_reset_advanced_filters, args=(advanced_keys,))
    return term, pdf_filter, read, source, rank, order, key_only


def _reset_advanced_filters(keys):
    st.session_state.update({key: FILTERS[key] for key in keys})
    _clear_quick_marker()


def _filter_picker(container, key, options, *, compact=False):
    labels = {value: t(f"{key}_option", value=_option_label(value)) for value in options}
    value = container.selectbox(t(key), options, key=key, format_func=labels.__getitem__,
                                label_visibility="collapsed" if compact else "visible",
                                accept_new_options=False,
                                filter_mode=None if key in ("ls_rank", "ls_order") else "fuzzy",
                                on_change=_clear_quick_marker if key in ("ls_pdf", "ls_read") else None)
    return None if value == "all" else value


def _option_label(value):
    return t(f"rd_st_{value}" if value in STATUSES else f"ls_{value}")



def _check_rows(ids, checked):
    for paper_id in ids:
        st.session_state[f"ls_pick_{paper_id}"] = checked


def _assign(ids, project_id, base_dir):
    count = storage.assign_papers_to_project(ids, project_id, base_dir=base_dir)
    st.session_state["ls_assigned_ids"] = ids
    return count


def _select_all(ids):
    _check_rows(ids, st.session_state["ls_select_all"])


def _prepare_snowball(scope, selected):
    st.session_state["ls_snowball_request"] = (scope, selected)


def _bulk_bar(selected, projects, scope, base_dir):
    count = len(selected)
    if not count:
        return
    targets = [pid for pid in projects if pid != scope]
    if st.session_state.get("ls_destination") not in targets:
        st.session_state.pop("ls_destination", None)
    with st.container(horizontal=True, gap="small", vertical_alignment="center", key="ls_bulk"):
        st.caption(t("ls_selected_count", count=count))
        destination = st.selectbox(t("ls_destination"), targets, index=None, disabled=not targets,
                                   placeholder=t("ls_destination"), key="ls_destination", width=200,
                                   label_visibility="collapsed", format_func=lambda pid: projects[pid]["name"])
        if st.button(t("ls_assign"), key="ls_assign", disabled=destination is None):
            _action(_assign, selected, destination, base_dir, message=lambda n: t("ls_assigned", count=n))
        st.button(t("ls_clear_selection"), key="ls_clear_selection",
                  on_click=_check_rows, args=(selected, False))
        if scope in projects:
            st.button(t("ls_sb_transfer", count=count), key="ls_sb_transfer", disabled=count > 5,
                      help=t("ls_sb_seed_limit") if count > 5 else None,
                      on_click=_prepare_snowball, args=(scope, selected))


def _open_reader(paper):
    _close_paper()
    st.session_state["rd_current"] = paper["item_id"]
    st.session_state["rd_library_project"] = paper["project_id"]
    go("reader")


def _open_paper(paper_id):
    st.session_state["ls_detail_id"] = paper_id


def _close_paper():
    st.session_state.pop("ls_detail_id", None)
    st.session_state.pop("ls_dialog_notice", None)


def _short_authors(authors):
    # OpenAlex stores display names separated by commas. Also accept
    # semicolon-delimited lists, including surname-first names.
    authors = authors or ""
    separator = ";" if ";" in authors else ","
    names = [name.strip() for name in authors.split(separator) if name.strip()]
    surnames = [name.split(",")[0].strip() if "," in name else name.split()[-1] for name in names]
    if len(surnames) >= 3:
        return t("ls_author_et_al", author=surnames[0])
    return " & ".join(surnames)


def _rank_number(paper):
    match = re.search(r"\bQ([1-4])\b", _quartile(paper))
    return int(match[1]) if match else 5


def _paper_row(paper, scope, base_dir):
    paper_id = paper["item_id"]
    select, star, year, details, pdf, delete = st.columns(ROW, gap="xsmall", vertical_alignment="center")
    select.checkbox(t("ls_pick_paper", title=paper["title"]), key=f"ls_pick_{paper_id}",
                    label_visibility="collapsed")
    starred = bool(paper["starred"])
    if star.button("⭐" if starred else "☆", key=f"ls_star_{paper_id}", type="tertiary", width="stretch", help=t("rd_star")):
        _action(storage.set_key_paper, paper_id, not starred, message=lambda _: t("ls_paper_updated"))
    year.text(str(paper["year"] or "—"))
    with details, st.container(gap=None):
        st.button(paper["title"], key=f"ls_title_{paper_id}", type="tertiary", width="stretch",
                  help=_md_escape(paper["title"]), on_click=_open_paper, args=(paper_id,))
        status = "skimmed" if paper["read_status"] == "reading" else paper["read_status"]
        metadata = [escape(text) for text in (_short_authors(paper["authors"]), paper["journal"]) if text]
        if quartile := _quartile(paper):
            metadata.append(f'<span class="rez-ls-rank">{escape(quartile)}</span>')
        metadata.extend(escape(text) for text in
                        (_citations(paper), _option_label(status), _option_label(paper["source_type"])))
        st.html('<div class="rez-ls-metadata">' + " · ".join(metadata) + "</div>")
        if note := paper["project_note"]:
            short = " ".join(note.split())
            st.caption(short if len(short) <= 90 else f"{short[:89]}…")
    with pdf, st.container(horizontal=True, gap="xsmall", vertical_alignment="center"):
        if scope == "inbox":
            st.button(t("ls_move_to_project"), key=f"ls_details_{paper_id}",
                      on_click=_open_paper, args=(paper_id,))
        elif paper["has_pdf"]:
            if st.button(t("ls_read_screen3"), key=f"ls_reader_{paper_id}", type="primary"):
                _open_reader(paper)
            st.button(t("ls_details"), key=f"ls_details_{paper_id}", type="tertiary",
                      on_click=_open_paper, args=(paper_id,))
        else:
            st.button(t("ls_get_pdf_note"), key=f"ls_details_{paper_id}",
                      on_click=_open_paper, args=(paper_id,))
    with delete, st.popover("", key=f"ls_delete_{paper_id}", icon=":material/delete:",
                            help=t("ls_delete_paper"), width="stretch"):
        st.caption(t("ls_delete_paper_help"))
        if st.button(t("ls_confirm_delete"), key=f"ls_confirm_paper_{paper_id}"):
            _action(storage.delete_paper, paper_id, base_dir=base_dir, message=lambda _: t("ls_paper_deleted"))


def _save_attachment(paper, pdf, base_dir):
    _action(storage.attach_pdf, paper["item_id"], pdf, base_dir=base_dir, replace=paper["has_pdf"],
            message=lambda saved: t("ls_pdf_saved", filename=saved.name))


def _dialog_pdf(paper, base_dir):
    iid = paper["item_id"]
    project_id = paper["project_id"]
    has_pdf = paper["has_pdf"]
    if has_pdf:
        st.caption(Path(paper["pdf_path"]).name)
        row = st.container(horizontal=True, gap="xsmall")
        if row.button(t("ls_open_local_pdf"), key=f"ls_open_pdf_{iid}"):
            with row:
                _action(storage.open_pdf, iid, base_dir=base_dir)
        if row.button(t("ls_read_screen3_now"), key=f"ls_dialog_reader_{iid}", type="primary"):
            _open_reader(paper)
    else:
        if paper["pdf_path"]:
            st.caption(t("ls_pdf_disappeared"))
        if paper.get("oa_pdf_url") and st.button(t("rd_fetch_oa"), key=f"ls_fetch_oa_{iid}",
                                                 disabled=project_id is None, type="primary"):
            with st.spinner(t("rd_fetch_oa")):
                data, error = page_reader.download_oa(paper)
            if error:
                st.warning(t("rd_blocked"))
                st.caption(t("rd_blocked_help", error=error))
            else:
                _save_attachment(paper, data, base_dir)
        page_reader.pdf_browser_links(st.container(horizontal=True, gap="xsmall"), paper)
    if project_id is None:
        st.info(t("ls_pdf_needs_project"))
        return
    _attachment_uploader(paper, base_dir, t("ls_replace_pdf" if has_pdf else "rd_drop_pdf"))


def _attachment_uploader(paper, base_dir, label):
    iid = paper["item_id"]
    upload = st.file_uploader(label, type=["pdf"],
                              key=f"ls_file_{iid}_{paper['pdf_sha256'] or 'new'}")
    if upload is not None:
        upload_key = f"ls_last_upload_{iid}"
        if st.session_state.get(upload_key) != upload.file_id:
            st.session_state[upload_key] = upload.file_id
            _save_attachment(paper, upload.getvalue(), base_dir)


def _upload_dialog(library, scope, base_dir):
    @st.dialog(t("ls_add_upload_pdf"), on_dismiss=pending_ui.close_dialog)
    def show():
        papers = {p["item_id"]: p for p in library if p["project_id"] is not None
                  and (not isinstance(scope, int) or p["project_id"] == scope)}
        if not papers:
            st.info(t("ls_upload_needs_paper"))
            return
        iid = st.selectbox(t("ls_paper"), list(papers), key="ls_upload_paper",
                           format_func=lambda value: papers[value]["title"])
        paper = papers[iid]
        label = t("ls_replace_pdf" if paper["has_pdf"] else "ls_add_upload_pdf")
        _attachment_uploader(paper, base_dir, label)

    show()


def _paper_dialog(paper, projects, base_dir):
    @st.dialog(t("ls_detail_title"), width="medium", on_dismiss=_close_paper)
    def show():
        with st.container(gap="xsmall", key="ls_dialog_body"):
            details()

    def details():
        iid = paper["item_id"]
        pid = paper["project_id"]
        st.text(paper["title"], width="stretch")
        if notice := st.session_state.pop("ls_dialog_notice", None):
            st.success(notice)
        with st.form(f"ls_edit_{iid}", border=False):
            st.markdown(f"**{t('ls_classify_note')}**")
            project_col, star_col, status_col = st.columns([1.4, 0.8, 1.7], gap="small", vertical_alignment="bottom")
            project_ids = [None, *projects]
            project = project_col.selectbox(t("ls_scope"), project_ids, index=project_ids.index(pid),
                                            key=f"ls_edit_project_{iid}",
                                            format_func=lambda value: projects[value]["name"] if value else t("ls_inbox_count"))
            starred = star_col.toggle(t("rd_star"), value=bool(paper["starred"]), key=f"ls_edit_star_{iid}")
            status_labels = {value: _option_label(value) for value in STATUSES}
            status = status_col.segmented_control(t("rd_status_label"), STATUSES,
                                                  default="skimmed" if paper["read_status"] == "reading" else paper["read_status"],
                                                  key=f"ls_edit_status_{iid}", format_func=status_labels.__getitem__,
                                                  required=True)
            note, save = st.columns([3, 1], vertical_alignment="bottom", gap="small")
            text = note.text_area(t("ls_project_note"), value=paper["project_note"] or "", height=68,
                                  max_chars=500, key=f"ls_edit_note_{iid}")
            submitted = save.form_submit_button(t("ls_save_note"), key=f"ls_save_note_{iid}", type="primary")
        if submitted:
            try:
                storage.update_project_paper(iid, project, starred=starred,
                                             status=status, note=text, base_dir=base_dir)
            except OPERATION_ERRORS as exc:
                st.warning(_error(exc))
            else:
                st.session_state["ls_dialog_notice"] = t("ls_paper_updated")
                st.rerun()
        st.markdown(f"**{t('ls_pdf_management')}**")
        _dialog_pdf(paper, base_dir)
        if not paper["has_pdf"] and st.button(t("ls_snowball_fallback"), key=f"ls_fallback_snowball_{iid}"):
            _close_paper()
            _prepare_snowball(pid if pid in projects else "inbox", [iid])
            st.rerun()

    show()



def _short_seed(paper):
    authors = paper.get("authors") or ""
    first = authors.split(",")[0].split()
    name = first[-1] if first else " ".join(paper["title"].split()[:3])
    return f"{name[:24]} ({paper.get('year') or '—'})"


def _links(paper, active_seed_count, *, short=False):
    return t("ls_sb_link_short" if short else "ls_map_overlap_ratio",
             count=paper.get("overlap_count", 0), seeds=active_seed_count)


def _similarity(score):
    return t("ls_sb_similarity", pct=f"{score['similarity_pct']}%")


def _citations(paper):
    return t("sc_cites", n=f"{paper.get('cited_by_count') or 0:,}")


def _citation_map(seeds, candidates, scores, run_key):
    positions, anchors, boundaries = library_topic_map.sector_radar(seeds, candidates, scores)
    colours = theme_tokens.tokens(style_v2.active_theme())
    papers, points, edges = {}, [], []
    zone_labels = {zone: t(f"ls_map_ring_{index}") for index, zone in enumerate(library_topic_map.ZONES)}
    for paper in candidates:
        iid = paper["id"]
        key = repr(iid)
        papers[key] = paper
        x, y = positions[iid]
        score = scores[iid]
        core = score["matched_seed_count"] >= 2
        points.append(dict(paper_id=key, x=x, y=y, year=str(paper.get("year") or "—"),
                           title=paper["title"][:77] + "…" if len(paper["title"]) > 80 else paper["title"],
                           similarity=f"{score['similarity_pct']}%", zone=zone_labels[score["zone"]],
                           size=76 if core else 55,
                           color=colours[MAP_LEGEND[1 if core else 2][1]]))
        for seed_id in score["matched_seed_ids"]:
            sx, sy = anchors[seed_id]
            edges.append(dict(paper_id=key, x=x, y=y, sx=sx, sy=sy))

    rings = [dict(ring=r, step=i, x=r * cos(tau * i / 72), y=r * sin(tau * i / 72))
             for r in library_topic_map.RINGS for i in range(73)]
    scale = alt.Scale(domain=[-1.22, 1.22], nice=False, zero=False)
    x = alt.X("x:Q", scale=scale, axis=None)
    y = alt.Y("y:Q", scale=scale, axis=None)
    ring_marks = alt.Chart(alt.Data(values=rings)).mark_line(
        color=colours["borderColor"], opacity=0.65, strokeWidth=1
    ).encode(x=x, y=y, detail="ring:N", order="step:Q")
    dividers = alt.Chart(alt.Data(values=[dict(x=0, y=0, sx=sx, sy=sy) for sx, sy in boundaries])).mark_rule(
        color=colours["borderColor"], strokeDash=[3, 4], strokeWidth=1
    ).encode(x=x, y=y, x2="sx:Q", y2="sy:Q")
    preset = st.session_state.get("ls_sb_map_preset")
    initial = [{"paper_id": repr(preset[1])}] if preset and preset[0] == run_key and repr(preset[1]) in papers else []
    selected = alt.selection_point(name="paper", fields=["paper_id"], toggle=False, empty=False, clear=False,
                                   **({"value": initial} if initial else {}))
    links = alt.Chart(alt.Data(values=edges)).transform_filter(selected).mark_rule(
        color=colours["warnRail"], opacity=0.85, strokeWidth=1.5
    ).encode(x=x, y=y, x2="sx:Q", y2="sy:Q")
    dots = alt.Chart(alt.Data(values=points)).mark_circle(opacity=1, cursor="pointer").encode(
        x=x, y=y, color=alt.Color("color:N", scale=None, legend=None),
        size=alt.Size("size:Q", scale=None, legend=None),
        stroke=alt.condition(selected, alt.value(colours["textColor"]), alt.value(colours["card"])),
        strokeWidth=alt.condition(selected, alt.value(2.5), alt.value(1.2)),
        tooltip=[alt.Tooltip("year:N", title=t("ls_sb_year_short")),
                 alt.Tooltip("similarity:N", title=t("ls_sb_topic")),
                 alt.Tooltip("title:N", title=t("ls_sb_title")),
                 alt.Tooltip("zone:N", title=t("ls_map_zone"))],
    ).add_params(selected)
    center_label = t("ls_map_center") if len(seeds) > 1 else library_topic_map.seed_label(seeds[0])
    center = alt.Chart(alt.Data(values=[dict(x=0, y=0, label=center_label)])).encode(x=x, y=y)
    anchor = center.mark_circle(size=45, color=colours[MAP_LEGEND[0][1]], opacity=1)
    center_text = center.mark_text(dy=10, baseline="top", color=colours["caption"], fontSize=11).encode(text="label:N")
    layers = [ring_marks, dividers, links, dots, anchor, center_text]
    if len(seeds) > 1:
        labels = [dict(x=anchors[seed["item_id"]][0], y=anchors[seed["item_id"]][1],
                       label=library_topic_map.seed_label(seed)) for seed in seeds]
        layers.append(alt.Chart(alt.Data(values=labels)).mark_text(
            fontSize=11, fontWeight="bold", color=colours["caption"], limit=100,
            align=alt.ExprRef(expr="datum.x < -0.4 ? 'left' : datum.x > 0.4 ? 'right' : 'center'"),
        ).encode(x=x, y=y, text="label:N"))
    chart = alt.layer(*layers).properties(width=400, height=400, padding=0).configure_view(stroke=None)
    version = st.session_state.get("ls_sb_chart_version", 0)
    with st.container(horizontal_alignment="center"):
        event = st.altair_chart(chart, key=f"ls_map_{run_key!r}_{version}", width="content", height=400,
                               on_select="rerun", selection_mode="paper", alt=t("ls_map_alt", count=len(points)))
    selection = event.selection.get("paper", []) or initial
    return papers.get(selection[0]["paper_id"]) if selection else None


def _relation(paper):
    return t("ls_sb_both" if len(paper["directions"]) == 2 else f"ls_sb_{paper['directions'][0]}")


def _quartile(paper):
    signals = paper.get("tier_signals") or paper.get("tier_badges") or []
    if isinstance(signals, str):
        try:
            signals = json.loads(signals) if signals.startswith("[") else signals.split(" · ")
        except json.JSONDecodeError:
            signals = signals.split(" · ")
    quartiles = [signal for signal in signals if isinstance(signal, str) and re.search(r"\bQ[1-4]\b", signal)]
    return next((signal for signal in quartiles if signal.startswith("SJR ")), next(iter(quartiles), ""))


def _close_snowball_paper():
    st.session_state.pop("ls_sb_detail", None)


def _save_citation(paper, scope, discarded):
    try:
        kept = storage.keep_snowball_papers([paper], scope)
    except OPERATION_ERRORS as exc:
        st.session_state["ls_sb_error"] = _error(exc)
        return False
    discarded.discard((scope, paper["id"]))
    if kept:
        st.session_state["ls_notice"] = t("ls_sb_kept", count=kept)
    return True


def _discard_citation(iid, scope, discarded):
    key = (scope, iid)
    if key in discarded:
        discarded.remove(key)
    else:
        discarded.add(key)


def _citation_actions(bar, paper, scope, saved, discarded, key, *, compact=False):
    iid = paper["id"]
    existing = iid in saved
    dropped = (scope, iid) in discarded
    bar.button(t("ls_sb_saved_short" if existing else "ls_sb_save_short" if compact else "ls_sb_save"),
               key=f"ls_sb_save_{key}", disabled=existing or scope is None,
               on_click=_save_citation, args=(paper, scope, discarded), type="tertiary" if compact else "secondary")
    bar.button(t("ls_sb_restore" if dropped else "sc_discard_btn"), key=f"ls_sb_discard_{key}",
               disabled=existing, on_click=_discard_citation, args=(iid, scope, discarded),
               type="tertiary" if compact else "secondary")


def _citation_metadata(paper):
    return _md_escape(" · ".join(filter(None, (paper.get("authors"), paper.get("journal"), _quartile(paper)))))


def _citation_badges(paper, score, active_seed_count):
    badges = [_similarity(score), _links(paper, active_seed_count), _citations(paper)]
    if library_snowball.has_open_access(paper):
        badges.append(t("ls_sb_oa_badge"))
    if paper.get("directions"):
        badges.append(_relation(paper))
    return badges


def _snowball_paper_dialog(paper, score, active_seed_count, scope, saved, discarded, project_papers):
    @st.dialog(t("sc_pop_title"), width="large", on_dismiss=_close_snowball_paper)
    def details():
        iid = paper["id"]
        existing = iid in saved
        dropped = (scope, iid) in discarded
        st.markdown(f"**{_md_escape(paper['title'])}**")
        st.caption(f"{paper.get('year') or '—'} · {_citation_metadata(paper)}")
        with st.container(horizontal=True, gap="xsmall"):
            for badge in _citation_badges(paper, score, active_seed_count):
                st.badge(badge)
        _score_breakdown(score)
        st.caption(t("ls_sb_original_abstract"))
        with st.container(height=155, key="ls_sb_abstract", border=True):
            st.markdown(_md_escape(paper.get("abstract") or t("ls_sb_no_abstract")))
        with st.container(horizontal=True, gap="small"):
            if doi := openalex.normalize_doi(paper.get("doi")):
                st.link_button(t("ls_sb_doi"), f"https://doi.org/{doi}", key="ls_sb_doi")
            oa_url = paper.get("oa_pdf_url") or paper.get("oa_url") or ""
            if oa_url.startswith(("https://", "http://")):
                st.link_button(t("ls_sb_open_access"), oa_url, key="ls_sb_oa_link")
        owned = next((p for p in project_papers if p["source_type"] == "snowball"
                      and not p["pdf_path"] and not p["starred"] and p["read_status"] == "unread"
                      and not p["note"] and not p["project_note"]), None)
        bar = st.container(horizontal=True, vertical_alignment="center")
        if existing and owned:
            if bar.button(t("ls_sb_unkeep"), key="ls_sb_unkeep"):
                try:
                    storage.undo_snowball_save(owned["item_id"], scope)
                except OPERATION_ERRORS as exc:
                    st.warning(_error(exc))
                    return
                _close_snowball_paper()
                st.rerun()
        elif existing:
            bar.badge(t("ls_sb_saved_short"))
        elif bar.button(t("ls_sb_save"), key="ls_sb_save", type="primary", disabled=scope is None):
            if _save_citation(paper, scope, discarded):
                _close_snowball_paper()
                st.rerun()
            st.warning(st.session_state.pop("ls_sb_error"))
        if bar.button(t("ls_sb_restore" if dropped else "sc_discard_btn"), key="ls_sb_discard", disabled=existing):
            _discard_citation(iid, scope, discarded)
            _close_snowball_paper()
            st.rerun()
        if bar.button(t("sc_close_btn"), key="ls_sb_close"):
            _close_snowball_paper()
            st.rerun()

    details()


def _clear_map_selection():
    st.session_state.pop("ls_sb_map_preset", None)
    st.session_state["ls_sb_chart_version"] = st.session_state.get("ls_sb_chart_version", 0) + 1


def _pick_map_paper(run_key, iid):
    _clear_map_selection()
    st.session_state["ls_sb_map_preset"] = (run_key, iid)


def _score_breakdown(score):
    links = _md_escape(", ".join(score["matched_seed_labels"]) or "—")
    st.caption(t("ls_map_breakdown", text=score["text_pct"], topic=score["topic_pct"],
                 link=score["link_pct"], count=score["matched_seed_count"],
                 seeds=score["total_seed_count"], names=links))
    if score["used_no_abstract_fallback"]:
        st.caption(t("ls_map_fallback"))


def _selected_citation(paper, score, scope, saved, discarded, run_key):
    iid = paper["id"]
    st.markdown(f"**{_md_escape(paper['title'])}**")
    st.caption(f"{paper.get('year') or '—'} · {_citation_metadata(paper)} · {_citations(paper)}")
    st.badge(_similarity(score))
    _score_breakdown(score)
    bar = st.container(horizontal=True, gap="xsmall")
    with bar:
        if st.button(t("ls_sb_details"), key="ls_sb_map_details", type="tertiary"):
            st.session_state["ls_sb_detail"] = (run_key, iid)
        if doi := openalex.normalize_doi(paper.get("doi")):
            st.link_button(t("ls_sb_doi"), f"https://doi.org/{doi}", key="ls_sb_map_doi")
        _citation_actions(bar, paper, scope, saved, discarded, "map")
        st.button(t("ls_sb_close_card"), key="ls_sb_map_close", type="tertiary",
                  on_click=_clear_map_selection, help=t("sc_close_btn"))


def _map_overview(candidates, scores, run_key):
    counts = Counter(scores[paper["id"]]["zone"] for paper in candidates)
    st.caption(t("ls_map_zone_counts", **{zone: counts[zone] for zone in library_topic_map.ZONES}))
    st.markdown(f"**{t('ls_map_top_papers')}**")
    for index, paper in enumerate(candidates[:3]):
        score = scores[paper["id"]]["similarity_pct"]
        title = paper["title"]
        short = title[:86] + "…" if len(title) > 89 else title
        st.button(f"{score}% · {_md_escape(short)}", key=f"ls_map_pick_{index}", type="tertiary",
                  width="stretch", help=title, on_click=_pick_map_paper, args=(run_key, paper["id"]))


SNOW_ROW = [1.35, 0.48, 3.25, 1.45, 0.9, 1.35]
PAGE_SIZE = 20


def _set_snowball_page(page):
    st.session_state["ls_sb_page"] = page


def _snowball_results(run, run_key, library, project_id, selected_seeds):
    rows = run["rows"]
    active_seed_count = len(selected_seeds)
    seeds = run.get("seeds", selected_seeds)
    if "composite_scores" not in run:
        run["composite_scores"] = library_topic_map.topic_scores(seeds, rows)
    scores = run["composite_scores"]
    project_papers = [p for p in library if p["project_id"] == project_id] if project_id is not None else []
    saved = storage.snowball_saved_ids(rows, library)
    discarded = st.session_state.setdefault("ls_sb_discarded_projects", set())
    if error := st.session_state.pop("ls_sb_error", None):
        st.warning(error)
    st.caption(t("ls_sb_summary", total=f"{len(rows):,}",
                 overlap=f"{sum(r['overlap_count'] >= 2 for r in rows):,}", saved=f"{len(saved):,}"))
    if rows:
        candidates = library_topic_map.map_candidates(rows, scores)
        show_map = st.toggle(t("ls_map_toggle", count=1 + len(candidates)),
                             value=True, key="ls_map_toggle")
        if show_map:
            left, right = st.columns([1.15, 0.95], gap="medium")
            with left:
                picked = _citation_map(seeds, candidates, scores, run_key)
                tones = theme_tokens.tokens(style_v2.active_theme())
                legend = "".join(
                    f'<span><b style="color:{tones[color]}">●</b> {escape(t(f"ls_map_{group}"))}</span>'
                    for group, color in MAP_LEGEND
                )
                st.html(f'<div class="rez-ls-map-legend">{legend}</div>', width="content")
                st.caption(t("ls_map_hint", shown=len(candidates), total=f"{len(rows):,}"))
            with right, st.container(border=True, gap="xsmall", key="ls_sb_map_card"):
                if picked:
                    _selected_citation(picked, scores[picked["id"]], project_id, saved, discarded, run_key)
                else:
                    _map_overview(candidates, scores, run_key)
    else:
        st.caption(t("ls_map_no_edges"))
    filters = st.columns([1.15, 1.65, 1.1, 1.12, 1.65], gap="xsmall", vertical_alignment="center")
    oa_only = filters[0].checkbox(t("ls_sb_oa_only"), key="ls_sb_oa_only")
    core_only = filters[1].checkbox(t("ls_sb_overlap_only"), key="ls_sb_overlap_only")
    recent_only = filters[2].checkbox(t("ls_sb_recent_only"), key="ls_sb_recent_only")
    hide_saved = filters[3].checkbox(t("ls_sb_hide_saved"), key="ls_sb_hide_saved")
    order_labels = {option: t(f"ls_sb_sort_{option}") for option in ("relevance", "citations", "year")}
    order = filters[4].selectbox(t("ls_sb_sort"), list(order_labels), format_func=order_labels.__getitem__,
                                 key="ls_sb_order", label_visibility="collapsed")
    visible = library_snowball.filter_candidates(rows, saved, current_year=date.today().year,
                                                 oa_only=oa_only, core_only=core_only, recent_only=recent_only,
                                                 hide_saved=hide_saved)
    relevance = lambda p: (p["overlap_count"] >= 2, scores[p["id"]]["similarity_pct"], p["cited_by_count"])
    sort_keys = {"relevance": relevance,
                 "citations": lambda p: (p["cited_by_count"], *relevance(p)),
                 "year": lambda p: (p.get("year") or 0, *relevance(p))}
    visible.sort(key=sort_keys[order], reverse=True)
    filters_key = (run_key, project_id, oa_only, core_only, recent_only, hide_saved, order)
    if st.session_state.get("ls_sb_page_filters") != filters_key:
        st.session_state["ls_sb_page_filters"] = filters_key
        _set_snowball_page(0)
    if not visible:
        st.caption(t("ls_empty"))
    else:
        pages = (len(visible) + PAGE_SIZE - 1) // PAGE_SIZE
        page = min(st.session_state.get("ls_sb_page", 0), pages - 1)
        start = page * PAGE_SIZE
        end = min(start + PAGE_SIZE, len(visible))
        headers = ("ls_sb_links", "ls_sb_year_short", "ls_sb_title", "ls_sb_journal",
                   "ls_sb_rank_cites", "ls_sb_actions")
        for col, label in zip(st.columns(SNOW_ROW, gap="small"), headers):
            col.caption(t(label))
        with st.container(height=260, key=f"ls_sb_rows_{page}", gap=None, border=True):
            for paper in visible[start:end]:
                iid = paper["id"]
                row_id = sha256(repr(iid).encode("utf-8")).hexdigest()[:20]
                state = "keep" if iid in saved else "dis" if (project_id, iid) in discarded else "new"
                prefix = {"keep": "✓ ", "dis": "× "}.get(state, "")
                with st.container(key=f"sc_row_ls_{row_id}_st{state}", gap=None):
                    link, year, title, journal, rank, actions = st.columns(
                        SNOW_ROW, gap="small", vertical_alignment="center")
                    link.caption(_links(paper, active_seed_count, short=True) + " · " + _relation(paper))
                    year.markdown(str(paper.get("year") or "—"))
                    label = prefix + _md_escape(paper["title"])
                    if library_snowball.has_open_access(paper):
                        label += f" :green-badge[{t('ls_sb_oa_badge')}]"
                    label += f" :gray-badge[{scores[iid]['similarity_pct']}%]"
                    if state == "dis":
                        label += f" :gray-badge[{t('ls_sb_discarded_short')}]"
                    if title.button(label, key=f"ls_sb_open_{row_id}", type="tertiary", width="stretch"):
                        st.session_state["ls_sb_detail"] = (run_key, iid)
                    journal.markdown(_md_escape(paper.get("journal") or "—"))
                    rank.markdown(" · ".join(filter(None, (_quartile(paper), f"{paper['cited_by_count']:,}"))))
                    with actions:
                        bar = st.container(horizontal=True, gap="xsmall", vertical_alignment="center")
                        _citation_actions(bar, paper, project_id, saved, discarded, row_id, compact=True)
        count, controls = st.columns([2, 2], vertical_alignment="center")
        count.caption(t("ls_sb_page_count", first=f"{start + 1:,}", last=f"{end:,}", total=f"{len(visible):,}"))
        with controls, st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="right",
                                    gap="xsmall"):
            st.button(t("ls_sb_prev"), key="ls_sb_prev", disabled=page == 0,
                      on_click=_set_snowball_page, args=(page - 1,))
            st.caption(t("ls_sb_page_number", page=f"{page + 1:,}", pages=f"{pages:,}"))
            st.button(t("ls_sb_next"), key="ls_sb_next", disabled=page == pages - 1,
                      on_click=_set_snowball_page, args=(page + 1,))
    if pending_ui.DIALOG_KEY in st.session_state:
        return
    if detail := st.session_state.get("ls_sb_detail"):
        if detail[0] == run_key and not st.session_state.get("ls_detail_id"):
            paper = next((p for p in rows if p["id"] == detail[1]), None)
            if paper is not None:
                matches = [p for p in project_papers if storage.snowball_saved_ids([paper], [p])]
                _snowball_paper_dialog(paper, scores[paper["id"]], active_seed_count,
                                       project_id, saved, discarded, matches)
                return
        _close_snowball_paper()


def _sync_seed_options(seed_key, picker_key):
    st.session_state[seed_key] = st.session_state[picker_key]


def _snowball_tab(scope, projects, library):
    target = scope if scope in projects else None
    if target is None:
        project_labels = {pid: entry["name"] for pid, entry in projects.items()}
        target_key = f"ls_sb_project_{scope}"
        if st.session_state.get(target_key) not in projects:
            st.session_state[target_key] = None
        target = st.selectbox(t("ls_sb_project"), list(projects), index=None, format_func=project_labels.__getitem__,
                              placeholder=t("ls_sb_project"), key=target_key, persist_state="page")
    picks, direction, action, help_col = st.columns(
        [6, 1.7, 1.4, 0.55], gap="xsmall", vertical_alignment="bottom")
    inbox_seed = st.session_state.get("ls_sb_inbox_seed") if scope == "inbox" else None
    seed_scope = target or ("inbox" if inbox_seed else None)
    seeds = {p["item_id"]: p for p in library if seed_scope is not None
             and p["project_id"] == (None if seed_scope == "inbox" else seed_scope)}
    seed_key = f"ls_sb_seeds_{seed_scope}"
    chosen = [seed for seed in st.session_state.get(seed_key, []) if seed in seeds]
    short_labels = {sid: _short_seed(p) for sid, p in seeds.items()}
    counts = Counter(short_labels.values())
    duplicates = Counter()
    seed_labels = {}
    for sid, paper in seeds.items():
        label = short_labels[sid]
        if counts[label] > 1:
            label += f" · {paper['title'][:7]}…"
            duplicates[label] += 1
            if duplicates[label] > 1:
                label += f" {duplicates[label]}"
        # Native search uses the option label. Keep full metadata on unselected
        # options, and shorten the same stable option IDs after selection.
        if sid not in chosen:
            label += " · " + " · ".join(filter(None, (paper["title"], paper.get("authors"))))
        seed_labels[sid] = label
    # The widget uses display labels on the wire. Remount with the selected
    # IDs as defaults so the browser cannot retain their previous long labels.
    revision = sha256(repr(chosen).encode()).hexdigest()[:12]
    picker_key = f"{seed_key}_{revision}"
    seed_ids = picks.multiselect(t("ls_sb_seeds"), list(seeds), key=picker_key, default=chosen,
                                 max_selections=5, format_func=seed_labels.__getitem__, select_all=False,
                                 placeholder=t("ph_choose"),
                                 wrap=False, on_change=_sync_seed_options, args=(seed_key, picker_key))
    mode_labels = {d: t(f"ls_sb_mode_{d}") for d in library_snowball.DIRECTIONS}
    mode = direction.selectbox(t("ls_sb_direction"), list(mode_labels), index=2,
                               format_func=mode_labels.__getitem__, key="ls_sb_mode")
    with help_col.popover(t("ls_sb_help"), key="ls_sb_help"):
        for line in ("seed", "core", "formula", "zones", "map"):
            st.markdown(t(f"ls_sb_help_{line}"))
    run_key = (seed_scope, tuple(sorted(seed_ids)), mode)
    cache = st.session_state.setdefault("ls_snowball_cache", {})
    search_clicked = action.button(t("ls_sb_run"), key="ls_sb_run", type="primary", width="stretch",
                     disabled=not seed_ids)
    if search_clicked:
        _set_snowball_page(0)
        _clear_map_selection()
        _close_snowball_paper()
    if search_clicked and run_key not in cache:
        try:
            with st.spinner(t("ls_sb_running")):
                cache[run_key] = library_snowball.run(os.getenv("OPENALEX_API_KEY", ""),
                                                      [seeds[sid] for sid in run_key[1]], mode)
        except (openalex.OpenAlexError, ValueError) as exc:
            error = getattr(exc, "code", None)
            st.warning(t("ls_sb_no_key" if error == "no_key" else "ls_sb_api_error"))
    if run_key in cache:
        run = cache[run_key]
        if run["skipped"]:
            st.warning(t("ls_sb_skipped", names=" · ".join(run["skipped"])))
        _snowball_results(run, run_key, library, target, [seeds[sid] for sid in run_key[1]])
    elif not seeds:
        st.info(t("ls_sb_empty_project" if target else "ls_sb_inbox" if scope == "inbox"
                  else "ls_sb_select_project"))
    else:
        st.caption(t("ls_map_waiting"))


def render(*, base_dir=None):
    tab_target = st.session_state.pop("ls_tab_target", None)
    if st.session_state.get("ls_order") in ("Q1", "Q2"):
        st.session_state["ls_rank"] = st.session_state["ls_order"]
        st.session_state["ls_order"] = "newest"
    if request := st.session_state.pop("ls_snowball_request", None):
        scope, seeds = request
        st.session_state["ls_scope"] = scope
        st.session_state[f"ls_sb_project_{scope}"] = scope if scope != "inbox" else None
        if scope == "inbox":
            st.session_state["ls_sb_inbox_seed"] = seeds[0]
        st.session_state[f"ls_sb_seeds_{scope}"] = seeds
        st.session_state["ls_tabs"] = t("ls_snowball_tab")
    if (mode := st.session_state.get("ls_quick")) and "ls_pdf" not in st.session_state:
        _quick_filter(mode)
    locale = lang()
    previous_locale = st.session_state.get("ls_rendered_locale")
    if previous_locale != locale:
        if previous_locale and st.session_state.get("ls_tabs") == translate(previous_locale, "ls_snowball_tab"):
            st.session_state["ls_tabs"] = t("ls_snowball_tab")
        for key in ("ls_pdf", "ls_read", "ls_source", "ls_rank", "ls_order", "ls_destination", "ls_sb_mode",
                    "ls_sb_order"):
            if key in st.session_state:
                st.session_state[key] = st.session_state[key]
        st.session_state["ls_rendered_locale"] = locale
    projects = {project["id"]: project for project in storage.list_projects()}
    if tab_target in ("documents", "snowball"):
        st.session_state["ls_tabs"] = t("ls_snowball_tab" if tab_target == "snowball" else "ls_documents")
        if tab_target == "snowball" and st.session_state.get("ls_scope", "dashboard") not in (
            "all", "inbox", *projects
        ):
            st.session_state["ls_scope"] = next(iter(projects), "all")
    library = storage.list_library_papers()
    scope = st.session_state.get("ls_scope", "dashboard")
    if scope not in ("dashboard", "all", "inbox", *projects):
        scope = "dashboard"
    if notice := st.session_state.pop("ls_notice", None):
        st.toast(notice)
    if scope != "dashboard":
        with st.container(horizontal=True, vertical_alignment="center", gap="xsmall", wrap=False):
            stepper(_step())
            help_tip("ls_help", "page_scout_library")
    if scope == "dashboard":
        _header(base_dir)
        kpis = storage.get_library_kpis()
        _kpis(kpis)
        scout_inbox_count = sum(paper["project_id"] is None and paper["source_type"] == "scout" for paper in library)
        _dashboard(projects, base_dir, kpis["inbox_count"], scout_inbox_count)
        _show_add_dialog(library, scope, base_dir)
        return

    with st.container(key="ls_workspace", gap="xsmall"):
        _workspace_nav(scope, projects, base_dir)
        documents, snowball = st.tabs([t("ls_documents"), t("ls_snowball_tab")], key="ls_tabs", on_change="rerun")
        with documents, st.container(gap="xsmall", key="ls_documents_body"):
            _documents(scope, projects, base_dir)
        with snowball, st.container(gap=None):
            _snowball_tab(scope, projects, library)
    if _show_add_dialog(library, scope, base_dir):
        return
    if paper_id := st.session_state.get("ls_detail_id"):
        if paper := next((entry for entry in library if entry["item_id"] == paper_id), None):
            _paper_dialog(paper, projects, base_dir)
        else:
            _close_paper()


def _show_add_dialog(library, scope, base_dir):
    dialog = st.session_state.get(pending_ui.DIALOG_KEY)
    if dialog == "zotero_import":
        pending_ui.show_dialog("scout_library")
    elif dialog == "library_upload":
        _upload_dialog(library, scope, base_dir)
    else:
        return False
    return True


def _documents(scope, projects, base_dir):
    term, pdf, read, source, rank, order, key_only = _filters()
    papers = storage.list_library_papers(
        project_id=scope if scope in projects else None, inbox_only=scope == "inbox",
        search=term, pdf_filter=pdf, read_status=read, source_type=source,
        sort_by="newest" if order == "sjr" else order,
    )
    if rank:
        papers = [paper for paper in papers if _rank_number(paper) in RANKS[rank]]
    if order == "sjr":
        papers.sort(key=_rank_number)
    if st.session_state.get("ls_quick") == "ready_to_read_count":
        papers = [paper for paper in papers if paper["read_status"] != "read"]
    if key_only:
        papers = [paper for paper in papers if paper["starred"]]
    if cleared := st.session_state.pop("ls_assigned_ids", None):
        _check_rows(cleared, False)
    if papers:
        ids = [paper["item_id"] for paper in papers]
        selected = [pid for pid in ids if st.session_state.get(f"ls_pick_{pid}")]
        _bulk_bar(selected, projects, scope, base_dir)
        headings = st.columns(ROW, gap="xsmall", vertical_alignment="center")
        st.session_state["ls_select_all"] = len(selected) == len(ids)
        headings[0].checkbox(t("ls_select_all"), key="ls_select_all", label_visibility="collapsed",
                             help=t("ls_select_all"), on_change=_select_all, args=(ids,))
        headings[1].html(f'<div class="rez-ls-star-heading">{escape(t("ls_star_heading"))}</div>')
        for col, key in zip(headings[2:5], ("ls_paper_year", "ls_paper", "ls_pdf")):
            col.caption(t(key))
        with st.container(height=340, key="ls_papers", gap="xsmall"):
            for paper in papers:
                _paper_row(paper, scope, base_dir)
    else:
        st.caption(t("ls_empty"))
