"""The project matrix controls in the Lit Review thematic map tab."""

import json
from collections import Counter

import streamlit as st

from core import reader_matrix_store as matrix
from core import scout_store as store
from core import thematic_map as tm
from ui.v2.common import t


def _select(label, options, key, value, **kwargs):
    # The saved matrix is authoritative, including when the selected table changes.
    st.session_state[key] = value
    return st.selectbox(label, options, index=None, key=key, **kwargs)


def _save_roles(table_id):
    tm.set_roles(table_id, {role: st.session_state[f"lr_role_{role}"] for role in tm.ROLES})


def _save_pref(pref, widget):
    store.set_pref(pref, st.session_state[widget])


def _change_subcluster(table_id, item_id, widget):
    tm.set_subcluster(table_id, item_id, st.session_state[widget] or "")


def _change_cluster(table_id, subcluster, widget):
    tm.assign_cluster(table_id, subcluster, st.session_state[widget] or "")


def _names(values):
    return sorted({value.strip() for value in values if value.strip()}, key=str.casefold)


def render(scope, projects):
    if not projects:
        st.caption(t("s4_th_project"))
        st.session_state["lr_pin"] = None
        return None
    project = scope or st.selectbox(t("s4_th_project_pick"), list(projects), key="lr_th_project",
                                    format_func=projects.get)
    tables = {table["id"]: table["name"] for table in matrix.list_matrix_tables(project)}
    if not tables:
        st.session_state["lr_pin"] = None
        if st.button(t("s4_th_create"), key="lr_th_create"):
            names = {role: t("s4_th_" + role) for role in tm.ROLES}
            tm.create_thematic_table(project, dict(names, table=t("s4_tab_thematic")))
            st.rerun()
        return None

    table_id = st.selectbox(t("s4_th_table"), list(tables), key="lr_th_table", format_func=tables.get)
    columns = {c["id"]: c["name"] for c in matrix.get_matrix_table(table_id)["columns"]}
    roles = tm.get_roles(table_id)
    with st.expander(t("s4_th_roles"), expanded=not all(roles.get(role) in columns for role in tm.ROLES)):
        for role in tm.ROLES:
            _select(t("s4_th_" + role), list(columns), f"lr_role_{role}", roles.get(role),
                    format_func=columns.get, on_change=_save_roles, args=(table_id,))

    seed_pref = f"lr_seed_{table_id}"
    seed_key = f"lr_th_seed_{table_id}"
    seed = st.text_area(t("s4_th_seeds"), value=store.get_pref(seed_pref), key=seed_key,
                        on_change=_save_pref, args=(seed_pref, seed_key))
    rows = tm.map_rows(table_id, project)
    if not rows:
        st.caption(t("s4_th_no_pdf"))
    view = st.segmented_control(t("s4_th_view"), ("char1", "char2"), default="char1",
                                format_func=lambda role: t("s4_th_" + role), key="lr_th_view") or "char1"
    subclusters = _names([*seed.splitlines(), *(row["subcluster"] for row in rows)])
    for row in rows:
        item_id = row["item_id"]
        col, group = st.columns([2, 1], vertical_alignment="center")
        col.markdown(f"{'★ ' if row['starred'] else ''}**{row['citation']}**")
        if row[view]:
            col.text(row[view])
        widget = f"lr_th_sub_{item_id}"
        _select_in_group(group, t("s4_th_subcluster"), subclusters, widget, row["subcluster"].strip(),
                         roles.get("subcluster") not in columns, _change_subcluster, (table_id, item_id, widget))

    clusters = _names(row["cluster"] for row in rows)
    groups = {}
    for row in rows:
        sub = row["subcluster"].strip()
        if sub:
            groups.setdefault(sub.casefold(), []).append(row)
    if groups:
        st.markdown(f"#### {t('s4_th_consolidate')}")
    used_keys = set()
    for group_rows in groups.values():
        sub = group_rows[0]["subcluster"].strip()
        col, group = st.columns([2, 1], vertical_alignment="center")
        col.caption(t("s4_th_group_count", name=sub, n=len(group_rows)))
        assigned = Counter(row["cluster"].strip() for row in group_rows)
        current = next(iter(assigned)) if len(assigned) == 1 else None
        widget = f"lr_th_cluster_{tm.slug(sub)}"
        if widget in used_keys:
            widget += f"_{group_rows[0]['item_id']}"
        used_keys.add(widget)
        _select_in_group(group, t("s4_th_cluster"), clusters, widget, current,
                         roles.get("cluster") not in columns, _change_cluster, (table_id, sub, widget))

    health = tm.health(rows)
    st.caption(t("s4_th_health", **health))
    for code in health["codes"]:
        st.warning(t("s4_th_" + code, n=health["n_unassigned"], names=", ".join(health["big_subclusters"])))

    tax = tm.taxonomy(rows)
    none_label = t("s4_th_none")
    pin = st.selectbox(t("s4_th_pin"), ["", *clusters], key="lr_pin_pick",
                       format_func=lambda value: value or none_label)
    st.session_state["lr_pin"] = pin or None
    if pin:
        _gap_note(project, pin)
    _cleanup(table_id, project, rows)
    st.download_button(t("s4_th_download"), tm.citation_skeleton(rows, tax, view=view),
                       file_name="citation_skeleton.md", mime="text/markdown", key="lr_th_skeleton")
    if pin:
        return {item_id for ids in tax.get(pin, {}).values() for item_id in ids}
    return None


def _select_in_group(group, label, options, widget, value, disabled, callback, args):
    with group:
        _select(label, options, widget, value or None, disabled=disabled,
                accept_new_options=True, on_change=callback, args=args)


def _gap_note(project, cluster):
    pref = f"lr_gapnotes_{project}"
    notes = json.loads(store.get_pref(pref, "{}"))
    key = f"lr_th_gap_{project}_{cluster}"
    note = st.text_area(t("s4_th_gap_note", name=cluster), value=notes.get(cluster, ""), key=key)
    if note != notes.get(cluster, ""):
        notes[cluster] = note
        store.set_pref(pref, json.dumps(notes))
    if st.button(t("s4_th_start_card"), key="lr_th_start_card"):
        store.save_card({"title": cluster, "cluster": cluster})
        st.rerun()


def _cleanup(table_id, project, rows):
    plan = tm.cleanup_plan(table_id, project)
    undo = store.get_pref(f"lr_undo_{table_id}", "[]") != "[]"
    if not (plan or undo):
        return
    with st.expander(t("s4_th_cleanup")):
        if plan:
            citations = {row["item_id"]: row["citation"] for row in rows}
            st.dataframe([{
                t("s4_th_paper"): citations[entry["item_id"]],
                t("s4_th_column"): t("s4_th_" + entry["role"]),
                t("s4_th_before"): entry["before"],
                t("s4_th_after"): entry["after"],
            } for entry in plan], hide_index=True, alt=t("s4_th_cleanup"))
            if st.button(t("s4_th_apply"), key="lr_th_cleanup_apply"):
                tm.apply_cleanup(table_id, plan)
                st.rerun()
        if undo and st.button(t("s4_th_undo"), key="lr_th_cleanup_undo"):
            tm.undo_cleanup(table_id)
            st.rerun()
