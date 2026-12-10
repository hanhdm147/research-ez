"""Matrix diagnostics, edit previews, and transactional single-step undo."""

from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
import re
import sqlite3

from core import db, library_storage, scout_store
from core.reader_matrix_store import _parse_page_refs, get_matrix_table


@contextmanager
def _store():
    scout_store.ensure_tables()
    with closing(db.get_connection()) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS matrix_studio_undo (
            table_id INTEGER PRIMARY KEY REFERENCES project_matrix_tables(id) ON DELETE CASCADE,
            snapshot TEXT NOT NULL)""")
        yield conn


def load_matrix(project_id, table_id):
    table = get_matrix_table(table_id)
    if not table or table["project_id"] != project_id:
        raise ValueError("matrix_not_found")
    rows = library_storage.list_library_papers(project_id)
    by_id = {row["item_id"]: row for row in rows}
    for row in rows:
        row["cells"] = {}
    with _store() as conn:
        stored = conn.execute("SELECT * FROM project_matrix_cells WHERE table_id = ?", (table_id,))
        for cell in map(dict, stored):
            if cell["paper_id"] in by_id:
                cell["page_refs"] = _parse_page_refs(cell["page_refs"])
                by_id[cell["paper_id"]]["cells"][cell["column_id"]] = cell
        has_flags = any(c["name"] == "flagged" for c in conn.execute(
            "PRAGMA table_info(project_matrix_cells)"
        ))
    return table["columns"], rows, has_flags


def health(rows, column_ids, has_flags=False):
    """Return cell coordinates by issue, with duplicate groups scoped to each column."""
    issues = {key: set() for key in ("empty", "unreferenced", "variants")}
    if has_flags:
        issues["flagged"] = set()
    variants = defaultdict(lambda: defaultdict(set))
    for row in rows:
        for column in column_ids:
            cell = row["cells"].get(column, {})
            coord = (row["item_id"], column)
            value = cell.get("content", "").strip()
            if not value:
                issues["empty"].add(coord)
            else:
                if not cell.get("page_refs"):
                    issues["unreferenced"].add(coord)
                variants[column, value.casefold()][value].add(coord)
            if has_flags and cell.get("flagged"):
                issues["flagged"].add(coord)
    for values in variants.values():
        if len(values) > 1:
            issues["variants"].update(set().union(*values.values()))
    return issues


def normalize_text(value):
    value = re.sub(r"(?<=\w)-[^\S\r\n]*\r?\n\s*(?=\w)", "", value)
    return " ".join(value.split())


def value_counts(rows, column):
    return Counter(cell["content"] for row in rows
                   if (cell := row["cells"].get(column)) and cell["content"].strip())


@dataclass(frozen=True)
class Change:
    cell_id: int
    paper_id: str
    column_id: int
    before: str
    after: str


def _preview(rows, column, transform):
    changes = []
    for row in rows:
        for cid, cell in row["cells"].items():
            if column is None or cid == column:
                before = cell["content"]
                after = transform(before)
                if before != after:
                    changes.append(Change(cell["id"], row["item_id"], cid, before, after))
    return changes


def preview_replace(rows, column, find, replacement, *, match_case=False, normalize=False):
    if normalize:
        find = normalize_text(find)
    if not find:
        return []
    pattern = re.compile(re.escape(find), 0 if match_case else re.IGNORECASE)

    def replace(value):
        candidate = normalize_text(value) if normalize else value
        return pattern.sub(lambda _: replacement, candidate) if pattern.search(candidate) else value

    return _preview(rows, column, replace)


def preview_harmonize(rows, column, selected, standard):
    selected = set(selected)
    standard = standard.strip()
    if not standard:
        return []
    return _preview(rows, column, lambda value: standard if value in selected else value)


def _write_changes(conn, table_id, changes, *, undo=False):
    for change in changes:
        before, after = (change.after, change.before) if undo else (change.before, change.after)
        updated = conn.execute(
            """UPDATE project_matrix_cells SET content = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ? AND table_id = ? AND paper_id = ? AND column_id = ? AND content = ?
               AND EXISTS (SELECT 1 FROM shortlist s JOIN project_matrix_tables t
                           ON t.project_id = s.project_id
                           WHERE s.item_id = project_matrix_cells.paper_id AND s.removed = 0
                           AND t.id = project_matrix_cells.table_id)""",
            (after, change.cell_id, table_id, change.paper_id, change.column_id, before),
        )
        if updated.rowcount != 1:
            raise ValueError("matrix_conflict")


def apply_changes(table_id, changes):
    if not changes:
        return
    with _store() as conn:
        conn.execute("BEGIN IMMEDIATE")
        _write_changes(conn, table_id, changes)
        conn.execute(
            """INSERT INTO matrix_studio_undo VALUES (?, ?)
               ON CONFLICT(table_id) DO UPDATE SET snapshot = excluded.snapshot""",
            (table_id, json.dumps([asdict(change) for change in changes], ensure_ascii=False)),
        )


def can_undo(table_id):
    with _store() as conn:
        return conn.execute("SELECT 1 FROM matrix_studio_undo WHERE table_id = ?", (table_id,)).fetchone() is not None


def undo_changes(table_id):
    with _store() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT snapshot FROM matrix_studio_undo WHERE table_id = ?", (table_id,)).fetchone()
        if row:
            _write_changes(conn, table_id, [Change(**item) for item in json.loads(row["snapshot"])], undo=True)
            conn.execute("DELETE FROM matrix_studio_undo WHERE table_id = ?", (table_id,))
    return bool(row)
