import pytest

from core import db, library_storage, matrix_tools as tools, reader_matrix_store as store


@pytest.fixture
def matrix_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "matrix.db")
    db.init_db()
    library_storage.create_project("First project", base_dir=tmp_path)
    project = library_storage.create_project("Matrix project", base_dir=tmp_path)["id"]
    table = store.create_matrix_table(project, "Evidence", [{"name": "Theory"}, {"name": "Method"}])
    columns = store.get_matrix_table(table)["columns"]
    with db.get_connection() as conn:
        conn.executemany(
            """INSERT INTO shortlist (item_id, title, authors, first_author, year, citekey, project_id, starred)
               VALUES (?, ?, 'Nguyen, H.', 'Nguyen', 2024, ?, ?, ?)""",
            [("a", "Giá trị nghiên cứu", "Nguyen2024", project, 1),
             ("b", "Comparison paper", "Nguyen2024b", project, 0)],
        )
        conn.executemany(
            """INSERT INTO project_matrix_cells
               (table_id, column_id, paper_id, content, page_refs, updated_at)
               VALUES (?, ?, ?, ?, ?, 'original')""",
            [(table, columns[0]["id"], "a", "Trust", "[3]"),
             (table, columns[0]["id"], "b", "trust", "[]"),
             (table, columns[1]["id"], "a", "Inter-\nview  study", "[5, 7]")],
        )
    return project, table, [column["id"] for column in columns]


def test_health_preview_apply_and_persistent_one_step_undo(matrix_db):
    project, table, (theory, method) = matrix_db
    _, rows, flags = tools.load_matrix(project, table)
    assert not flags
    assert tools.health(rows, [theory, method], flags) == {
        "empty": {("b", method)}, "unreferenced": {("b", theory)},
        "variants": {("a", theory), ("b", theory)},
    }
    assert tools.value_counts(rows, theory) == {"Trust": 1, "trust": 1}
    changes = tools.preview_replace(rows, None, "interview study", "Survey", normalize=True)
    assert [(c.paper_id, c.before, c.after) for c in changes] == [("a", "Inter-\nview  study", "Survey")]
    assert not tools.preview_replace(rows, method, "interview study", "Survey", match_case=True, normalize=True)
    tools.apply_changes(table, changes)
    assert tools.can_undo(table)
    _, updated, _ = tools.load_matrix(project, table)
    paper = next(row for row in updated if row["item_id"] == "a")
    assert paper["cells"][method]["content"] == "Survey"
    assert paper["cells"][method]["page_refs"] == [5, 7]
    assert tools.undo_changes(table)
    assert not tools.undo_changes(table)
    _, restored, _ = tools.load_matrix(project, table)
    paper = next(row for row in restored if row["item_id"] == "a")
    assert paper["cells"][method]["content"] == changes[0].before


def test_harmonize_stale_preview_is_atomic(matrix_db):
    project, table, (theory, _) = matrix_db
    _, rows, _ = tools.load_matrix(project, table)
    changes = tools.preview_harmonize(rows, theory, ["Trust", "trust"], "Trust theory")
    assert len(changes) == 2
    with db.get_connection() as conn:
        conn.execute("UPDATE project_matrix_cells SET content = 'Edited' WHERE id = ?", (changes[-1].cell_id,))
    with pytest.raises(ValueError, match="matrix_conflict"):
        tools.apply_changes(table, changes)
    assert not tools.can_undo(table)
    with db.get_connection() as conn:
        assert conn.execute("SELECT content FROM project_matrix_cells WHERE id = ?",
                            (changes[0].cell_id,)).fetchone()[0] == changes[0].before


def test_values_are_compared_without_page_markers():
    rows = [{"item_id": item, "cells": {1: {"id": n, "content": content, "page_refs": [n]}}}
            for n, (item, content) in enumerate((("a", "Trust (p.1)"), ("b", "trust (p.2)")), 1)]
    assert tools.value_counts(rows, 1) == {"Trust": 1, "trust": 1}
    assert len(tools.health(rows, [1])["variants"]) == 2
    changes = tools.preview_harmonize(rows, 1, ["Trust", "trust"], "Trust theory")
    assert [change.after for change in changes] == ["Trust theory (p.1)", "Trust theory (p.2)"]


def test_papers_without_a_citekey_get_a_readable_one():
    rows = [{"item_id": "9f2", "citekey": "", "authors": "Logg, J.; Moore, D.", "first_author": "", "year": 2019},
            {"item_id": "a01", "citekey": None, "authors": "Logg, J.", "first_author": "", "year": 2019}]
    tools._fill_citekeys(rows)
    assert [row["citekey"] for row in rows] == ["Logg_2019", "Logg_2019_2"]


def _cells(content, refs):
    return [{"item_id": "a", "cells": {1: {"id": 1, "content": content, "page_refs": refs}}}]


def test_harmonize_changes_only_the_matching_quote_and_keeps_notes():
    rows = _cells("Survey — my note (p.4)\nExperiment (p.7)\nPanel • Survey (p.9)", [4, 7, 9])
    assert tools.value_counts(rows, 1) == {"Survey": 1, "Experiment": 1, "Panel": 1}
    [change] = tools.preview_harmonize(rows, 1, ["Survey"], "Questionnaire")
    assert change.after == "Questionnaire — my note (p.4)\nExperiment (p.7)\nPanel • Questionnaire (p.9)"
    assert change.after_refs == (4, 7, 9)


def test_normalized_replace_keeps_the_other_entries():
    rows = _cells("Quote  A (p.3)\nQuote  B (p.5)", [3, 5])
    [change] = tools.preview_replace(rows, 1, "Quote A", "Quote A1", normalize=True)
    assert change.after == "Quote A1 (p.3)\nQuote  B (p.5)"


def test_replacing_a_page_marker_updates_page_refs_and_undo_restores_them(matrix_db):
    project, table, (theory, _) = matrix_db
    with db.get_connection() as conn:
        conn.execute("UPDATE project_matrix_cells SET content = 'Trust (p.3)' WHERE paper_id = 'a' "
                     "AND column_id = ?", (theory,))

    def refs():
        _, rows, _ = tools.load_matrix(project, table)
        return next(row for row in rows if row["item_id"] == "a")["cells"][theory]["page_refs"]

    _, rows, _ = tools.load_matrix(project, table)
    tools.apply_changes(table, tools.preview_replace(rows, theory, " (p.3)", ""))
    assert refs() == []
    tools.undo_changes(table)
    assert refs() == [3]
