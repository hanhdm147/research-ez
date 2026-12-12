"""Screen 4: inspect, refine, and export a project evidence matrix."""

from dataclasses import asdict

import pandas as pd
import streamlit as st

from core import framing, library_storage, matrix_export, matrix_tools, reader_matrix_store
from ui.v2.common import column_label, empty_state, go, lang, page_header, t
from ui.v2.i18n import EN, VI, ZH
from ui.v2.i18n_studio import STUDIO_TEXT

ISSUES = ("empty", "unreferenced", "variants", "flagged")
FORMATS = ("xlsx", "csv", "prompt", "markdown", "bib", "ris", "json")
# M-05 / M-06: one dialog per run, kept as (kind, scope) so it reopens on the same table only.
DIALOG_KEY = "ms_dialog"
EDIT, EXPORT = "edit", "export"
TOAST_KEY = "ms_toast"
FILTER_DEFAULTS = {"status": "all", "starred": False, "sort": "newest"}
# M-04: the grid takes the height left under the filter row at 1366x768; short tables stay short.
GRID_HEIGHT = 520
GRID_ROW = 35
GRID_HEAD = 38
# Batch 3: a long Edit tools preview scrolls inside its own table (about 6 rows) so Apply stays in view at 1366x768.
PREVIEW_HEIGHT = GRID_HEAD + GRID_ROW * 6


def _select(target, label, labels, state_key, **kwargs):
    """A selectbox with translated options. The browser keeps the shown text of a widget, so the widget key
    carries the language and the choice is kept beside it."""
    options = list(labels)
    current = st.session_state.get(state_key)
    choice = target.selectbox(label, options, index=options.index(current) if current in options else 0,
                              format_func=labels.get, key=f"{state_key}_{lang()}", **kwargs)
    st.session_state[state_key] = choice
    return choice


def _choice(widget, label, labels, state_key, default=None):
    """pills / segmented control with translated options: same language rule as `_select`."""
    current = st.session_state.get(state_key, default)
    choice = widget(label, list(labels), default=current if current in labels else default,
                    format_func=labels.get, key=f"{state_key}_{lang()}")
    st.session_state[state_key] = choice
    return choice


def _choices(label, labels, state_key):
    """M-02: multi-select pills with translated options, same language rule as `_select`."""
    current = [value for value in st.session_state.get(state_key) or [] if value in labels]
    choice = st.pills(label, list(labels), selection_mode="multi", default=current, format_func=labels.get,
                      key=f"{state_key}_{lang()}", label_visibility="collapsed")
    st.session_state[state_key] = list(choice or [])
    return st.session_state[state_key]


def _radio(label, labels, state_key, default, **kwargs):
    """M-06: st.radio with translated options, same language rule as `_select`."""
    options = list(labels)
    current = st.session_state.get(state_key, default)
    choice = st.radio(label, options, index=options.index(current) if current in options else 0,
                      format_func=labels.get, key=f"{state_key}_{lang()}", **kwargs)
    st.session_state[state_key] = choice
    return choice


def _count_text(name, count, **values):
    """Batch 2 fix: English uses the singular when the count is 1 ("1 case variant"); only keys with a `_one`
    text. Batch 3: the same for every Matrix Studio count ("1 cell", "1 change", "1 paper"). `count` picks the
    form and is the {n} of the text unless `values` gives another {n} (the row count picks the form by its
    {total}); a second count {m} of 1 uses a `_m_one` text. VI and zh-TW keep the same words."""
    values.setdefault("n", count)
    key = name + ("_one" if count == 1 else "") + ("_m_one" if values.get("m") == 1 else "")
    return t(key if key in STUDIO_TEXT[EN] else name, **values)


def _current(state_key, default):
    """The value a language-keyed widget will have in this run, read before the widget is drawn."""
    widget_key = f"{state_key}_{lang()}"
    if widget_key in st.session_state:
        return st.session_state[widget_key]
    return st.session_state.get(state_key, default)


def _more_filters_count(scope):
    """M-07: how many of the filters in "More filters" are not at their default."""
    values = {"status": _current(f"{scope}_status", FILTER_DEFAULTS["status"]),
              "starred": st.session_state.get(f"{scope}_starred", FILTER_DEFAULTS["starred"]),
              "sort": _current(f"{scope}_sort", FILTER_DEFAULTS["sort"])}
    return sum(1 for key, value in values.items() if value != FILTER_DEFAULTS[key])


def _clear_filters(scope):
    """M-09: reset the chips, search and "More filters" before their widgets are drawn."""
    if not st.session_state.pop(f"{scope}_clear", False):
        return
    st.session_state[f"{scope}_health"] = []
    st.session_state[f"{scope}_status"] = FILTER_DEFAULTS["status"]
    st.session_state[f"{scope}_sort"] = FILTER_DEFAULTS["sort"]
    st.session_state[f"{scope}_search"] = ""
    st.session_state[f"{scope}_starred"] = FILTER_DEFAULTS["starred"]
    for code in (VI, EN, ZH):
        for name in ("health", "status", "sort"):
            st.session_state.pop(f"{scope}_{name}_{code}", None)


def _row_issues(issues):
    """Issue counts per paper: {item_id: {issue: n}}."""
    counts = {}
    for key, coords in issues.items():
        for paper, _ in coords:
            counts.setdefault(paper, {}).setdefault(key, 0)
            counts[paper][key] += 1
    return counts


def _check_text(counts):
    """M-03: the problems of one row in words, or a tick when it is clean."""
    parts = [_count_text(f"ms_check_{key}", counts[key]) for key in ISSUES if counts.get(key)]
    return f"⚠ {' · '.join(parts)}" if parts else t("ms_check_ok")


def _filters(rows, issues, scope):
    """M-02 / M-07: one filter row: check chips with counts, search, "More filters" popover, row count."""
    _clear_filters(scope)
    with st.container(horizontal=True, key="ms_filter_row", vertical_alignment="center", gap="small"):
        st.markdown(t("ms_checks"), width="content")
        chips = {key: _count_text(f"ms_chip_{key}", len(issues[key])) for key in ISSUES if key in issues}
        warning_pills = [index for index, key in enumerate(chips, 1) if issues[key]]
        if warning_pills:
            # Keep the widget's selection state when the counts change.
            selector = f'[class*="st-key-{scope}_health_"]'
            rules = ", ".join(f"{selector} button:nth-of-type({index})" for index in warning_pills)
            st.html(f"<style>{rules} {{ --rez-check-bg: var(--rez-pill-warn-bg); "
                    "--rez-check-border: var(--rez-pill-warn-border); "
                    "--rez-check-text: var(--rez-pill-warn-text); }</style>")
        selected = _choices(t("ms_checks"), chips, f"{scope}_health")
        search = st.text_input(t("ms_search"), key=f"{scope}_search", placeholder=t("ms_search"),
                               label_visibility="collapsed", width=240).strip().casefold()
        active = _more_filters_count(scope)
        more = t("ms_more_filters_n", n=active) if active else t("ms_more_filters")
        with st.popover(more, key=f"{scope}_more_filters"):
            statuses = {key: t(f"ms_{key}") for key in ("all", "unread", "reading", "read")}
            status = _select(st, t("ms_status"), statuses, f"{scope}_status")
            starred = st.toggle(t("ms_key_papers"), key=f"{scope}_starred")
            sorts = {key: t(f"ms_{key}") for key in ("newest", "title", "year", "journal")}
            sort = _select(st, t("ms_sort"), sorts, f"{scope}_sort")
        count = st.empty()
    affected = ({paper for key in selected for paper, _ in issues.get(key, ())}
                if selected else None)
    filtered = []
    for row in rows:
        if affected is not None and row["item_id"] not in affected:
            continue
        if (starred and not row["starred"]) or (status != "all" and status != row["read_status"]):
            continue
        texts = [row.get(key) or "" for key in ("title", "authors", "journal", "doi", "citekey")]
        texts.extend(cell["content"] for cell in row["cells"].values())
        if not search or any(search in value.casefold() for value in texts):
            filtered.append(row)
    count.caption(_count_text("ms_row_count", len(rows), n=len(filtered), total=len(rows)))
    if sort == "year":
        return sorted(filtered, key=lambda row: row["year"] or 0, reverse=True)
    if sort != "newest":
        return sorted(filtered, key=lambda row: (row[sort] or "").casefold())
    return filtered


def _open_dialog(kind, scope):
    """M-05 / M-06: one dialog per run. Opening one replaces the other, so they are never drawn together."""
    st.session_state[DIALOG_KEY] = (kind, scope)
    st.session_state.pop(f"{scope}_pending", None)


def _close_dialog():
    """Close button, Apply and the dialog's own X (on_dismiss): forget the dialog and its preview."""
    opened = st.session_state.pop(DIALOG_KEY, None)
    if opened:
        st.session_state.pop(f"{opened[1]}_pending", None)


def _show_dialog(title_key, body, *args):
    st.dialog(t(title_key), width="large", on_dismiss=_close_dialog)(body)(*args)


def _edit_dialog(rows, columns, table_id, scope, total):
    """M-05: Find & replace and Harmonize values in one dialog. Apply stays disabled until Preview ran on the
    current inputs, and its label gives the number of cells. Apply closes the dialog; a toast confirms it."""
    # after an Apply the picked values no longer exist: empty both harmonize inputs
    for key, empty in st.session_state.pop(f"{scope}_reset", []):
        st.session_state[key] = empty
    if len(rows) < total:
        st.caption(t("ms_edit_scope", n=len(rows), total=total))
    names = {col["id"]: col["name"] for col in columns}
    papers = {row["item_id"]: row["title"] for row in rows}
    methods = {key: t(f"ms_{key}") for key in ("replace", "harmonize")}
    method = _choice(st.segmented_control, t("ms_tool"), methods, f"{scope}_method", "replace") or "replace"
    if method == "harmonize":
        column = st.selectbox(t("ms_column"), list(names), format_func=names.get, key=f"{scope}_harm_column")
        counts = matrix_tools.value_counts(rows, column)
        selected = st.multiselect(t("ms_select_values"), sorted(counts, key=str.casefold),
                                  format_func=lambda value: f"{value} ({counts[value]})",
                                  placeholder=t("ms_choose"), key=f"{scope}_harm_values_{column}")
        standard = st.text_input(t("ms_standard"), key=f"{scope}_standard")
        changes = matrix_tools.preview_harmonize(rows, column, selected, standard)
    else:
        replace_columns = {"all": t("ms_all"), **names}
        column = _select(st, t("ms_column"), replace_columns, f"{scope}_replace_column")
        left, right = st.columns(2)
        find = left.text_input(t("ms_find"), key=f"{scope}_find")
        replacement = right.text_input(t("ms_replacement"), key=f"{scope}_replacement")
        match_case = left.checkbox(t("ms_match_case"), key=f"{scope}_case")
        normalize = right.checkbox(t("ms_normalize"), key=f"{scope}_normalize")
        changes = matrix_tools.preview_replace(
            rows, None if column == "all" else column, find, replacement,
            match_case=match_case, normalize=normalize,
        )
    preview_key = f"{scope}_pending"
    with st.container(horizontal=True, horizontal_alignment="right", key=f"{scope}_edit_actions"):
        if st.button(t("ms_preview"), key=f"{scope}_preview"):
            st.session_state[preview_key] = [asdict(change) for change in changes]
    # Apply is ready only while the shown preview matches the current inputs
    ready = st.session_state.get(preview_key) == [asdict(change) for change in changes]
    # Batch 3: Cancel and Apply sit right under Preview, above the preview table, so a long preview never
    # pushes Apply below the fold; the table itself is capped at PREVIEW_HEIGHT.
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="ms_edit_footer"):
        st.caption(t("ms_undo_hint"))
        if st.button(t("ms_cancel"), key="ms_edit_cancel", type="tertiary"):
            _close_dialog()
            st.rerun()
        can_apply = ready and bool(changes)
        label = _count_text("ms_apply_n", len(changes)) if can_apply else t("ms_apply")
        if st.button(label, type="primary", key=f"{scope}_apply", disabled=not can_apply):
            try:
                matrix_tools.apply_changes(table_id, changes)
            except ValueError:
                st.warning(t("ms_conflict"))
            else:
                if method == "harmonize":
                    st.session_state[f"{scope}_reset"] = [(f"{scope}_harm_values_{column}", []),
                                                          (f"{scope}_standard", "")]
                changed = ", ".join(dict.fromkeys(names[change.column_id] for change in changes))
                st.session_state[TOAST_KEY] = _count_text("ms_applied", len(changes), column=changed)
                _close_dialog()
                st.rerun()
    if ready:
        if changes:
            st.markdown(f"**{_count_text('ms_will_change', len(changes))}**")
            _show_preview(changes, papers, names, scope)
        else:
            st.info(t("ms_no_changes"))


def _undo(table_id, scope):
    """M-01: Undo sits in the toolbar; it restores the latest Apply (same core call as before)."""
    try:
        matrix_tools.undo_changes(table_id)
    except ValueError:
        st.warning(t("ms_conflict"))
    else:
        st.session_state.pop(f"{scope}_pending", None)
        st.rerun()


def _show_preview(changes, papers, names, scope):
    records = [(papers[c.paper_id], names[c.column_id], c.before, c.after) for c in changes]
    st.dataframe(pd.DataFrame(records, columns=[t(f"ms_{key}") for key in ("title", "column", "before", "after")]),
                 hide_index=True, height=min(PREVIEW_HEIGHT, GRID_HEAD + GRID_ROW * len(records)),
                 key=f"{scope}_diff", alt=t("ms_preview"))


def _export_labels():
    keys = ("title", "authors", "year", "journal", "doi", "citekey", "page_refs",
            "sheet_matrix", "sheet_meta", "prompt_title", "prompt_project", "prompt_table", "prompt_rule")
    return {key: t(f"ms_{key}") for key in keys}


def _chosen_columns(columns, scope):
    """The export columns also decide the checks and the grid. The Export dialog is not drawn on every run,
    so the choice is kept beside the widget key; the widget value, when there is one, is the newest."""
    ids = [column["id"] for column in columns]
    stored = st.session_state.get(f"{scope}_export_columns", st.session_state.get(f"{scope}_columns_kept"))
    selected = [cid for cid in stored if cid in ids] if stored is not None else ids
    return [column for column in columns if column["id"] in selected]


def _export_settings(columns, scope):
    """M-06: Columns to export (full width) and page references, drawn in the Export dialog.
    Returns the chosen column ids and the page mode."""
    names = {column["id"]: column["name"] for column in columns}
    kept = [column["id"] for column in _chosen_columns(columns, scope)]
    selected = st.multiselect(t("ms_columns"), list(names), default=kept,
                              format_func=names.get, placeholder=t("ms_choose"), key=f"{scope}_export_columns")
    st.session_state[f"{scope}_columns_kept"] = selected
    modes = {key: t(f"ms_{key}") for key in ("inline", "separate", "hidden")}
    mode = _select(st, t("ms_page_refs_mode"), modes, f"{scope}_page_mode")
    return selected, mode


def _export_file(key, rows, columns, mode, project_name, table_name):
    """One of the seven exports: (data, file name, mime), the same files as before batch 2."""
    filename = framing.safe_name(table_name, fallback="matrix")
    labels = _export_labels()
    if key == "xlsx":
        return (matrix_export.to_xlsx(rows, columns, mode, labels=labels), f"{filename}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if key == "prompt":
        return (matrix_export.to_prompt(rows, columns, project_name, table_name, labels=labels),
                f"{filename}-prompt.md", "text/markdown")
    exports = {
        "csv": ("csv", "text/csv", lambda: matrix_export.to_csv(rows, columns, mode, labels=labels)),
        "markdown": ("md", "text/markdown", lambda: matrix_export.to_markdown(rows, columns, mode, labels=labels)),
        "bib": ("bib", "application/x-bibtex", lambda: matrix_export.to_bibtex(rows, columns)),
        "ris": ("ris", "application/x-research-info-systems", lambda: matrix_export.to_ris(rows, columns)),
        "json": ("json", "application/json", lambda: matrix_export.to_json(rows, columns)),
    }
    extension, mime, build = exports[key]
    return build(), f"{filename}.{extension}", mime


def _export_dialog(rows, filtered, columns, scope, project_name, table_name):
    """M-06: format list with captions, columns, page references, papers to export, a non-blocking warning
    for empty cells and one download button named after the format and the number of papers."""
    formats = {key: t(f"ms_fmt_{key}") for key in FORMATS}
    with st.container(key="ms_export_dialog"):
        left, right = st.columns([0.34, 0.66], gap="medium")
        with left:
            fmt = _radio(t("ms_format"), formats, f"{scope}_export_format", "xlsx",
                         captions=[t(f"ms_fmt_{key}_cap") for key in FORMATS])
        with right:
            selected, mode = _export_settings(columns, scope)
            scopes = {"all": _count_text("ms_scope_all", len(rows)),
                      "filtered": _count_text("ms_scope_filtered", len(filtered))}
            which = _radio(t("ms_export_scope"), scopes, f"{scope}_export_scope", "filtered", horizontal=True)
            export_rows = filtered if which == "filtered" else rows
            chosen = [column for column in columns if column["id"] in selected]
            issues = matrix_tools.health(export_rows, [column["id"] for column in chosen])
            empty, unreferenced = len(issues["empty"]), len(issues["unreferenced"])
            if empty:
                st.warning(_count_text("ms_export_warn_both", empty, m=unreferenced) if unreferenced
                           else _count_text("ms_export_warn_empty", empty), icon=":material/warning:")
            data, file_name, mime = _export_file(fmt, export_rows, chosen, mode, project_name, table_name)
            with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                              gap="small", key="ms_export_footer"):
                if st.button(t("ms_close"), key="ms_export_close", type="tertiary"):
                    _close_dialog()
                    st.rerun()
                st.download_button(_count_text("ms_download_n", len(export_rows), format=formats[fmt]), data, file_name,
                                   mime, key=f"ms_download_{fmt}", type="primary", icon=":material/download:",
                                   on_click="ignore")
        if fmt == "prompt":
            st.code(data, language="markdown", height=200)


def _grid(rows, chosen, mode, issues, scope, columns=None):
    """M-03 / M-04: the matrix with a read-only Check column; Check and Citation key stay on the left."""
    labels = {**_export_labels(), "check": t("ms_check")}
    headers, records = matrix_export.matrix_records(rows, chosen, mode, labels=labels)
    counts = _row_issues(issues)
    check = labels["check"]
    while check in headers:
        check += " "
    frame = pd.DataFrame(records, columns=headers)
    frame.insert(0, check, [_check_text(counts.get(row["item_id"], {})) for row in rows])
    config = {check: st.column_config.TextColumn(check, disabled=True, pinned=True),
              labels["citekey"]: st.column_config.TextColumn(labels["citekey"], pinned=True)}
    for column in chosen:   # M-08: "C1 · Theory", the same C-number as the Reader (R-02); labels only
        name = column.get("name") or ""
        if name and name in headers and name not in config:
            config[name] = st.column_config.Column(column_label(column, columns or chosen))
    height = min(GRID_HEIGHT, GRID_HEAD + GRID_ROW * len(records))
    with st.container(key="ms_grid_card"):
        st.dataframe(frame, hide_index=True, height=height, column_config=config,
                     key=f"{scope}_grid", alt=t("ms_matrix"))


def render():
    with st.container(key="ms_page"):
        with st.container(key="ms_head"):
            page_header(":material/table_view:", "nav_matrix_studio", "ms_caption", help_page="matrix_studio",
                        show_kpi=False)
        _render_body()


def _render_body():
    projects = {project["id"]: project["name"] for project in library_storage.list_projects()}
    if not projects:
        st.info(t("ms_no_projects"))
        return
    toast = st.session_state.pop(TOAST_KEY, None)
    if toast:
        st.toast(toast, icon=":material/check_circle:")
    # M-01: one toolbar row: Project, Table on the left; Edit tools, Undo and Export… at the right end.
    toolbar = st.container(horizontal=True, key="ms_toolbar", vertical_alignment="center", gap="small")
    with toolbar:
        project = st.selectbox(t("ms_project"), list(projects), format_func=projects.get, key="ms_project",
                               label_visibility="collapsed", width=240)
        tables = {table["id"]: table["name"] for table in reader_matrix_store.list_matrix_tables(project)}
        table = (st.selectbox(t("ms_table"), list(tables), format_func=tables.get, key=f"ms_table_{project}",
                              label_visibility="collapsed", width=220) if tables else None)
        actions = st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                               gap="small", key="ms_toolbar_actions")
    if not tables:
        _close_dialog()
        with actions:
            st.button(t("ms_tools"), key="ms_edit_tools", icon=":material/edit:", disabled=True)
            st.button(t("ms_export_btn"), key="ms_export", type="primary", disabled=True)
        empty_state("🗂️", "ms_empty_no_table", "ms_empty_no_table_body",
                    [("ms_create_table", lambda: go("reader"), "ms_empty_create_table")])
        return
    scope = f"ms_matrix_{table}"
    if st.session_state.get(DIALOG_KEY, (None, scope))[1] != scope:
        _close_dialog()   # a dialog of another table never reopens here
    columns, rows, has_flags = matrix_tools.load_matrix(project, table)
    with actions:
        edit_slot = st.empty()
        undo = st.button(t("ms_undo"), key=f"{scope}_undo", icon=":material/undo:", help=t("ms_undo_hint"),
                         disabled=not matrix_tools.can_undo(table))
        export_slot = st.empty()
    if undo:
        _undo(table, scope)
    # Edit tools and Export… are drawn once the rows are known (M-09 disables them while no row is shown), but
    # the export column choice already decides the checks and the grid: read it from the session state first.
    chosen = _chosen_columns(columns, scope)
    mode = _current(f"{scope}_page_mode", "inline")
    if not rows:
        _close_dialog()
        edit_slot.button(t("ms_tools"), key="ms_edit_tools", icon=":material/edit:", disabled=True)
        export_slot.button(t("ms_export_btn"), key="ms_export", type="primary", disabled=True)
        empty_state("📄", "ms_empty_no_papers", "ms_empty_no_papers_body",
                    [("ms_open_reader", lambda: go("reader"), "ms_empty_open_reader"),
                     ("ms_open_library", lambda: go("scout_library"), "ms_empty_open_library")])
        return
    issues = matrix_tools.health(rows, [column["id"] for column in chosen], has_flags)
    filtered = _filters(rows, issues, scope)
    # as before batch 2, Edit tools are not offered for a table without columns
    if edit_slot.button(t("ms_tools"), key="ms_edit_tools", icon=":material/edit:",
                        disabled=not (filtered and columns)):
        _open_dialog(EDIT, scope)
    if export_slot.button(t("ms_export_btn"), key="ms_export", type="primary", disabled=not filtered):
        _open_dialog(EXPORT, scope)
    if not filtered:
        # M-09: no empty grid; Export… and Edit tools are disabled while no row is shown.
        _close_dialog()
        empty_state("🔎", "ms_empty_no_match", "ms_empty_no_match_body",
                    [("ms_clear_filters", lambda: _request_clear(scope), "ms_empty_clear_filters")])
        return
    _grid(filtered, chosen, mode, issues, scope, columns)
    # Layer 5 (LAYOUT_CONTRACT): at most one dialog per run, never both.
    opened = st.session_state.get(DIALOG_KEY)
    if opened == (EDIT, scope) and columns:
        _show_dialog("ms_tools", _edit_dialog, filtered, columns, table, scope, len(rows))
    elif opened == (EXPORT, scope):
        _show_dialog("ms_export_title", _export_dialog, rows, filtered, columns, scope, projects[project],
                     tables[table])


def _request_clear(scope):
    st.session_state[f"{scope}_clear"] = True
    st.rerun()
