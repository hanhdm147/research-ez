"""Matrix diagnostics, edit previews, and transactional single-step undo."""

from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
import re
import sqlite3

from core import db, library_storage, lit_export, paper_id, scout_store
from core.pdf_text_clean import (NOTE_SEPARATOR, PAGE_MARKER, SEPARATOR, page_markers,
                                 strip_page_markers)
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
    _fill_citekeys(rows)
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


def _fill_citekeys(rows):
    """Papers without a citekey get a readable Surname_Year one (not stored)."""
    taken = {row["citekey"] for row in rows if row.get("citekey")}
    for row in sorted(rows, key=lambda r: r["item_id"]):
        if not row.get("citekey"):
            authors = lit_export.split_authors(row.get("authors"), row.get("first_author"))
            surname = authors[0].split(",")[0] if authors else ""
            row["citekey"] = paper_id.make_citekey(surname or "Paper", row.get("year"), taken)
            taken.add(row["citekey"])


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
            value = strip_page_markers(cell.get("content", ""))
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


def _entries(value):
    """Cell entries: a line ending with a page marker closes one, other line breaks are PDF wrapping."""
    entries, lines = [], []
    for line in value.split("\n"):
        lines.append(line)
        if re.search(PAGE_MARKER + r"\s*$", line):
            entries.append("\n".join(lines))
            lines = []
    if lines:
        entries.append("\n".join(lines))
    return entries


def _values(content):
    """The values inside one cell: one per quote, without its note and page marker."""
    return {value for line in content.split("\n") for part in line.split(SEPARATOR)
            if (value := strip_page_markers(part.partition(NOTE_SEPARATOR)[0]))}


def value_counts(rows, column):
    """How many cells of one column hold each value (quotes counted separately, notes ignored)."""
    return Counter(value for row in rows if (cell := row["cells"].get(column))
                   for value in _values(cell["content"]))


@dataclass(frozen=True)
class Change:
    cell_id: int
    paper_id: str
    column_id: int
    before: str
    after: str
    before_refs: tuple | None = None
    after_refs: tuple | None = None


def _synced_refs(before, after, refs):
    """Pages named in the new text, plus stored pages the old text never named."""
    named = page_markers(after)
    old_named = page_markers(before)
    return tuple(named + [page for page in refs if page not in old_named and page not in named])


def _preview(rows, column, transform):
    changes = []
    for row in rows:
        for cid, cell in row["cells"].items():
            if column is None or cid == column:
                before = cell["content"]
                after = transform(before)
                if before != after:
                    refs = tuple(cell.get("page_refs") or ())
                    changes.append(Change(cell["id"], row["item_id"], cid, before, after,
                                          refs, _synced_refs(before, after, refs)))
    return changes


def preview_replace(rows, column, find, replacement, *, match_case=False, normalize=False):
    if normalize:
        find = normalize_text(find)
    if not find:
        return []
    pattern = re.compile(re.escape(find), 0 if match_case else re.IGNORECASE)

    def replace(value):
        if not normalize:
            return pattern.sub(lambda _: replacement, value)
        entries = _entries(value)
        changed = False
        for index, entry in enumerate(entries):
            candidate = normalize_text(entry)
            if pattern.search(candidate):
                entries[index] = pattern.sub(lambda _: replacement, candidate)
                changed = True
        return "\n".join(entries) if changed else value

    return _preview(rows, column, replace)


def preview_harmonize(rows, column, selected, standard):
    selected = set(selected)
    standard = standard.strip()
    if not standard:
        return []

    def merge(value):
        lines = value.split("\n")
        for index, line in enumerate(lines):
            parts, changed = [], False
            for part in line.split(SEPARATOR):
                head, separator, note = part.partition(NOTE_SEPARATOR)
                if strip_page_markers(head) in selected:
                    part = standard + "".join(re.findall(PAGE_MARKER, head)) + separator + note
                    changed = True
                    # two quotes of one line merged into the same value: keep one, with the page marker
                    if parts and strip_page_markers(parts[-1]) == standard == strip_page_markers(part):
                        part = max(parts.pop(), part, key=len)
                parts.append(part)
            if changed:
                lines[index] = SEPARATOR.join(parts)
        return "\n".join(lines)

    return _preview(rows, column, merge)


def _write_changes(conn, table_id, changes, *, undo=False):
    for change in changes:
        before, after = (change.after, change.before) if undo else (change.before, change.after)
        refs = change.before_refs if undo else change.after_refs
        updated = conn.execute(
            """UPDATE project_matrix_cells SET content = ?, page_refs = COALESCE(?, page_refs),
               updated_at = CURRENT_TIMESTAMP
               WHERE id = ? AND table_id = ? AND paper_id = ? AND column_id = ? AND content = ?
               AND EXISTS (SELECT 1 FROM shortlist s JOIN project_matrix_tables t
                           ON t.project_id = s.project_id
                           WHERE s.item_id = project_matrix_cells.paper_id AND s.removed = 0
                           AND t.id = project_matrix_cells.table_id)""",
            (after, None if refs is None else json.dumps(list(refs)), change.cell_id, table_id,
             change.paper_id, change.column_id, before),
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
