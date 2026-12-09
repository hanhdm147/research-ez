"""Build and maintain thematic maps over project matrix tables."""

import json
import re
from collections import Counter

from core import reader_matrix_store as matrix
from core import scout_store as store

ROLES = ("char1", "char2", "lens", "subcluster", "cluster", "theory")
UNASSIGNED = "(unassigned)"
_HINTS = (
    "Identify the primary characteristic relevant to the study.",
    "Identify a second characteristic relevant to the study.",
    "Identify the analytical lens, such as Variable, Method, or Context.",
    "Identify the narrow theme addressed by the paper.",
    "Identify the broader theme addressed by the paper.",
    "List the theories used by the paper.",
)


def create_thematic_table(project_id, names):
    columns = [{"name": names[role], "ai_hint": hint} for role, hint in zip(ROLES, _HINTS)]
    table_id = matrix.create_matrix_table(project_id, names.get("table", "Thematic map"), columns)
    set_roles(table_id, dict(zip(ROLES, (c["id"] for c in matrix.get_matrix_table(table_id)["columns"]))))
    return table_id


def get_roles(table_id):
    return json.loads(store.get_pref(f"lr_roles_{table_id}", "{}"))


def set_roles(table_id, roles):
    table = matrix.get_matrix_table(table_id)
    valid = {c["id"] for c in table["columns"]} if table else set()
    store.set_pref(f"lr_roles_{table_id}", json.dumps({
        role: column for role, column in roles.items() if role in ROLES and column in valid
    }))


def map_rows(table_id, project_id):
    roles = get_roles(table_id)
    grid = matrix.get_matrix_grid(table_id, project_id)
    rows = []
    for paper in grid["rows"]:
        citation = paper["author_year"]
        author = citation.removesuffix(f" ({paper['year']})")
        rows.append({
            "item_id": paper["paper_id"], "citation": citation, "author": author,
            "year": paper["year"], "starred": bool(paper["starred"]),
            **{role: paper["cells"].get(roles.get(role), {}).get("content", "") for role in ROLES},
        })
    return rows


def taxonomy(rows):
    groups = {}
    for row in rows:
        cluster = row["cluster"].strip() or UNASSIGNED
        subcluster = row["subcluster"].strip() or UNASSIGNED
        groups.setdefault(cluster, {}).setdefault(subcluster, []).append(row["item_id"])
    return groups


def _table_rows(table_id):
    return map_rows(table_id, matrix.get_matrix_table(table_id)["project_id"])


def _write(table_id, column_id, item_id, content):
    cell = matrix.get_paper_matrix_cells(table_id, item_id).get(column_id, {})
    matrix.upsert_matrix_cell(table_id, column_id, item_id, content, source="manual",
                              page_refs=cell.get("page_refs"))


def set_subcluster(table_id, item_id, name):
    column = get_roles(table_id).get("subcluster")
    if column is None:
        return
    name = name.strip()
    existing = (row["subcluster"].strip() for row in _table_rows(table_id))
    name = next((value for value in existing if value.casefold() == name.casefold()), name)
    _write(table_id, column, item_id, name)


def assign_cluster(table_id, subcluster, cluster):
    column = get_roles(table_id).get("cluster")
    if column is None or not subcluster.strip():
        return
    for row in _table_rows(table_id):
        if row["subcluster"].strip().casefold() == subcluster.strip().casefold():
            _write(table_id, column, row["item_id"], cluster.strip())


def health(rows):
    clusters = Counter(row["cluster"].strip().casefold() for row in rows if row["cluster"].strip())
    names = [row["subcluster"].strip() for row in rows if row["subcluster"].strip()]
    subs = Counter(name.casefold() for name in names)
    spelling = {name.casefold(): name for name in reversed(names)}
    lenses = [row["lens"].strip().casefold() for row in rows if row["lens"].strip()]
    big = [spelling[key] for key, count in subs.items() if count >= 5 and 4 * count > len(names)]
    unassigned = sum(not (row["cluster"].strip() and row["subcluster"].strip()) for row in rows)
    conditions = {
        "few_clusters": sum(clusters.values()) >= 10 and len(clusters) < 4,
        "many_clusters": len(clusters) > 8,
        "big_subcluster": big,
        "variable_only": len(lenses) >= 5 and 5 * lenses.count("variable") > 4 * len(lenses),
        "unassigned": unassigned,
    }
    return {"n_clusters": len(clusters), "n_subclusters": len(subs), "n_unassigned": unassigned,
            "big_subclusters": big, "codes": [code for code, active in conditions.items() if active]}


def citation_skeleton(rows, tax, cap_per_subcluster=0, view="char1"):
    by_id = {row["item_id"]: row for row in rows}
    order = lambda name: (name == UNASSIGNED, name.casefold(), name)
    lines = []
    for cluster in sorted(tax, key=order):
        subs = tax[cluster]
        count = sum(map(len, subs.values()))
        noun = "paper" if count == 1 else "papers"
        lines.extend((f"## {cluster} ({count} {noun})", ""))
        for sub in sorted(subs, key=order):
            papers = sorted((by_id[item_id] for item_id in subs[sub]), key=lambda row: (
                not row["starred"], row["author"].casefold(), row["year"] or 0, row["item_id"]
            ))
            lines.append(f"### {sub} ({len(papers)})")
            for row in papers[:cap_per_subcluster or None]:
                if row[view].strip():
                    lines.append(f"- {row[view].strip()} ({row['author']}, {row['year'] or '?'})")
            lines.append("")
    return "\n".join(lines)


def slug(name):
    return re.sub(r"[\W_]+", "_", name.casefold()).strip("_")


def _alphanumeric(text):
    return "".join(char for char in text.casefold() if char.isalnum())


def same_content(before, after):
    return _alphanumeric(before) == _alphanumeric(after)


def _format_cell(text, role):
    rules = []
    cleaned = " ".join(text.split())
    if cleaned != text:
        rules.append("whitespace")
    if role == "theory":
        separated = "; ".join(part.strip() for part in re.split(r";|\r?\n|[ \t]+\|[ \t]+", text)
                              if part.strip())
        separated = " ".join(separated.split())
        if separated != cleaned:
            rules.append("separators")
        cleaned = separated
    trimmed = re.sub(r"[.!?,;:]+$", "", cleaned).rstrip()
    if trimmed != cleaned:
        rules.append("punctuation")
    return trimmed, rules


def _label_key(text):
    return re.sub(r"[\s-]+", "", text.casefold()).removesuffix("s")


def cleanup_plan(table_id, project_id):
    rows = map_rows(table_id, project_id)
    plan = []
    for role, column in get_roles(table_id).items():
        formatted = [(row, *_format_cell(row[role], role)) for row in rows]
        spellings = {}
        if role in ("cluster", "subcluster"):
            for label, _ in Counter(after for _, after, _ in formatted if after).most_common():
                spellings.setdefault(_label_key(label), label)
        for row, after, rules in formatted:
            before = row[role]
            canonical = spellings.get(_label_key(after), after)
            if canonical != after:
                rules.append("unify")
                after = canonical
            if after != before and ("unify" in rules or same_content(before, after)):
                plan.append({"item_id": row["item_id"], "column_id": column, "role": role,
                             "before": before, "after": after, "rules": rules})
    return plan


def apply_cleanup(table_id, plan):
    applied = []
    for entry in plan:
        item_id, column = entry["item_id"], entry["column_id"]
        cell = matrix.get_paper_matrix_cells(table_id, item_id).get(column, {})
        if cell.get("content", "") == entry["before"]:
            _write(table_id, column, item_id, entry["after"])
            applied.append(entry)
    if applied:
        store.set_pref(f"lr_undo_{table_id}", json.dumps(applied))
    return len(applied)


def undo_cleanup(table_id):
    key = f"lr_undo_{table_id}"
    plan = json.loads(store.get_pref(key, "[]"))
    count = 0
    valid = {c["id"] for c in matrix.get_matrix_table(table_id)["columns"]}
    for entry in plan:
        item_id, column = entry["item_id"], entry["column_id"]
        cell = matrix.get_paper_matrix_cells(table_id, item_id).get(column, {})
        if column in valid and cell.get("content") == entry["after"]:
            _write(table_id, column, item_id, entry["before"])
            count += 1
    store.set_pref(key, "[]")
    return count
