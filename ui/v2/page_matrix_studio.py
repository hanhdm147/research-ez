"""Screen 4: inspect, refine, and export a project evidence matrix."""

from dataclasses import asdict

import pandas as pd
import streamlit as st

from core import framing, library_storage, matrix_export, matrix_tools, reader_matrix_store
from ui.v2.common import lang, page_header, t


def _select(target, label, labels, state_key):
    """A selectbox with translated options. The browser keeps the shown text of a widget, so the widget key
    carries the language and the choice is kept beside it."""
    options = list(labels)
    current = st.session_state.get(state_key)
    choice = target.selectbox(label, options, index=options.index(current) if current in options else 0,
                              format_func=labels.get, key=f"{state_key}_{lang()}")
    st.session_state[state_key] = choice
    return choice


def _choice(widget, label, labels, state_key, default=None):
    """pills / segmented control with translated options: same language rule as `_select`."""
    current = st.session_state.get(state_key, default)
    choice = widget(label, list(labels), default=current if current in labels else default,
                    format_func=labels.get, key=f"{state_key}_{lang()}")
    st.session_state[state_key] = choice
    return choice


def _filters(rows, issues, scope):
    with st.container(horizontal=True, key=f"{scope}_filters"):
        chips = {key: f"{t(f'ms_{key}')} · {len(issues[key])}" for key in issues}
        issue = _choice(st.pills, t("ms_health"), chips, f"{scope}_health")
    with st.container(horizontal=True, key=f"{scope}_search_filters", vertical_alignment="bottom"):
        search = st.text_input(t("ms_search"), key=f"{scope}_search").strip().casefold()
        starred = st.checkbox(t("ms_key_papers"), key=f"{scope}_starred")
        statuses = {key: t(f"ms_{key}") for key in ("all", "unread", "reading", "read")}
        status = _select(st, t("ms_status"), statuses, f"{scope}_status")
        sorts = {key: t(f"ms_{key}") for key in ("newest", "title", "year", "journal")}
        sort = _select(st, t("ms_sort"), sorts, f"{scope}_sort")
    affected = {paper for paper, _ in issues[issue]} if issue else None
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
    if sort == "year":
        return sorted(filtered, key=lambda row: row["year"] or 0, reverse=True)
    if sort != "newest":
        return sorted(filtered, key=lambda row: (row[sort] or "").casefold())
    return filtered


def _edit_tools(rows, columns, table_id, scope, total):
    if not columns:
        return
    # after an Apply the picked values no longer exist: empty both harmonize inputs
    for key, empty in st.session_state.pop(f"{scope}_reset", []):
        st.session_state[key] = empty
    with st.expander(t("ms_tools")):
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
        with st.container(horizontal=True, key=f"{scope}_edit_actions"):
            if st.button(t("ms_preview"), key=f"{scope}_preview"):
                st.session_state[preview_key] = [asdict(change) for change in changes]
            undo = st.button(t("ms_undo"), key=f"{scope}_undo", disabled=not matrix_tools.can_undo(table_id))
        st.caption(t("ms_undo_hint"))
        preview = st.session_state.get(preview_key)
        if preview == [asdict(change) for change in changes]:
            if changes:
                _show_preview(changes, papers, names, scope)
            else:
                st.info(t("ms_no_changes"))
        apply = bool(changes) and preview == [asdict(change) for change in changes] and st.button(
            t("ms_apply"), type="primary", key=f"{scope}_apply",
        )
        if apply or undo:
            try:
                if undo:
                    matrix_tools.undo_changes(table_id)
                else:
                    matrix_tools.apply_changes(table_id, changes)
            except ValueError:
                st.warning(t("ms_conflict"))
            else:
                st.session_state.pop(preview_key, None)
                if apply and method == "harmonize":
                    st.session_state[f"{scope}_reset"] = [(f"{scope}_harm_values_{column}", []),
                                                          (f"{scope}_standard", "")]
                st.rerun()


def _show_preview(changes, papers, names, scope):
    records = [(papers[c.paper_id], names[c.column_id], c.before, c.after) for c in changes]
    st.dataframe(pd.DataFrame(records, columns=[t(f"ms_{key}") for key in ("title", "column", "before", "after")]),
                 hide_index=True, key=f"{scope}_diff", alt=t("ms_preview"))


def _export_labels():
    keys = ("title", "authors", "year", "journal", "doi", "citekey", "page_refs",
            "sheet_matrix", "sheet_meta", "prompt_title", "prompt_project", "prompt_table", "prompt_rule")
    return {key: t(f"ms_{key}") for key in keys}


def _download_bar(rows, columns, mode, project_name, table_name):
    filename = framing.safe_name(table_name, fallback="matrix")
    labels = _export_labels()
    with st.container(horizontal=True, key="ms_export_bar", vertical_alignment="center"):
        st.download_button(t("ms_xlsx"), matrix_export.to_xlsx(rows, columns, mode, labels=labels),
                           f"{filename}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           key="ms_download_xlsx", type="primary", on_click="ignore")
        with st.popover(t("ms_other"), key="ms_other_formats"):
            prompt = matrix_export.to_prompt(rows, columns, project_name, table_name, labels=labels)
            exports = (
                ("csv", "csv", "text/csv", matrix_export.to_csv(rows, columns, mode, labels=labels)),
                ("prompt", "md", "text/markdown", prompt),
                ("markdown", "md", "text/markdown", matrix_export.to_markdown(rows, columns, mode, labels=labels)),
                ("bib", "bib", "application/x-bibtex", matrix_export.to_bibtex(rows, columns)),
                ("ris", "ris", "application/x-research-info-systems", matrix_export.to_ris(rows, columns)),
                ("json", "json", "application/json", matrix_export.to_json(rows, columns)),
            )
            for key, extension, mime, data in exports:
                stem = f"{filename}-prompt" if key == "prompt" else filename
                st.download_button(t(f"ms_{key}"), data, f"{stem}.{extension}", mime,
                                   key=f"ms_download_{key}", on_click="ignore")
            st.code(prompt, language="markdown")


def render():
    page_header(":material/table_view:", "nav_matrix_studio", "ms_caption", help_page="matrix_studio",
                show_kpi=False)
    projects = {project["id"]: project["name"] for project in library_storage.list_projects()}
    if not projects:
        st.info(t("ms_no_projects"))
        return
    left, right = st.columns(2)
    project = left.selectbox(t("ms_project"), list(projects), format_func=projects.get, key="ms_project")
    tables = {table["id"]: table["name"] for table in reader_matrix_store.list_matrix_tables(project)}
    if not tables:
        st.info(t("ms_no_tables"))
        return
    table = right.selectbox(t("ms_table"), list(tables), format_func=tables.get, key=f"ms_table_{project}")
    scope = f"ms_matrix_{table}"
    columns, rows, has_flags = matrix_tools.load_matrix(project, table)
    issues = matrix_tools.health(rows, [c["id"] for c in columns], has_flags)
    filtered = _filters(rows, issues, scope)
    with st.container(horizontal=True, key=f"{scope}_options", vertical_alignment="bottom"):
        names = {column["id"]: column["name"] for column in columns}
        selected = st.multiselect(t("ms_columns"), list(names), default=list(names),
                                  format_func=names.get, placeholder=t("ms_choose"), key=f"{scope}_export_columns")
        modes = {key: t(f"ms_{key}") for key in ("inline", "separate", "hidden")}
        mode = _select(st, t("ms_page_refs"), modes, f"{scope}_page_mode")
    chosen = [column for column in columns if column["id"] in selected]
    headers, records = matrix_export.matrix_records(filtered, chosen, mode, labels=_export_labels())
    if not filtered:
        st.info(t("ms_no_rows"))
    st.dataframe(pd.DataFrame(records, columns=headers), hide_index=True,
                 key=f"{scope}_grid", alt=t("ms_matrix"))
    _edit_tools(filtered, columns, table, scope, len(rows))
    _download_bar(filtered, chosen, mode, projects[project], tables[table])
