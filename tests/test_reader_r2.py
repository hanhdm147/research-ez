"""Batch R2: PDF right-click menu events and the cleanup applied on assign."""

import sqlite3

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import db, scout_store
from core import reader_matrix_store as mstore
from ui.v2.i18n import LANG_NAMES, V2_TEXT

RECTS = [{"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.03}]


def _open(monkeypatch):
    from ui.v2 import page_reader

    at, iid = _reader()
    pid = at.selectbox(key="rm_project_select").value
    [table] = mstore.list_matrix_tables(pid)
    tid = table["id"]
    [first] = mstore.get_matrix_table(tid)["columns"]
    mstore.update_matrix_table(tid, "Table 1", [{"id": first["id"], "name": "Theory"}, {"name": "Sample"}])
    cols = [c["id"] for c in mstore.get_matrix_table(tid)["columns"]]
    queue, sent = [], {}

    def annotator(*args, **kwargs):
        sent.update(kwargs)
        return queue.pop(0) if queue else None

    monkeypatch.setattr(page_reader, "render_pdf_annotator", annotator)

    def send(action, **event):
        queue.append({"event_id": f"{action}-{len(sent)}-{event}", "action": action, "page_num": 1,
                      "rects": RECTS, **event})
        at.run()
        assert not at.exception, [e.value for e in at.exception]

    return at, send, sent, pid, tid, iid, cols


def test_assign_cleans_text_keeps_page_note_and_sticky_column(matrix_env, monkeypatch):
    at, send, sent, pid, tid, iid, (first, second) = _open(monkeypatch)
    send("assign_column", column_id=second, quote_text="perfec-\ntionism at\nwork", page_num=3)
    cell = mstore.get_paper_matrix_cells(tid, iid)[second]
    assert cell == {"content": "perfectionism at work (p.3)", "source": "manual", "page_refs": [3]}
    assert at.selectbox(key=f"rm_active_col_{tid}").value == second
    assert sent["viewer_settings"]["active_column_id"] == second
    send("assign_column", column_id=second, quote_text="burnout", page_num=3, note="check scale")
    assert mstore.get_paper_matrix_cells(tid, iid)[second]["content"] == (
        "perfectionism at work • burnout — check scale (p.3)")


@pytest.mark.parametrize(("action", "mark"), [("highlight_only", "plain"), ("key_quote", "key")])
def test_marks_never_create_a_cell(matrix_env, monkeypatch, action, mark):
    at, send, sent, pid, tid, iid, _ = _open(monkeypatch)
    send(action, quote_text="A sentence to remember")
    assert not mstore.get_paper_matrix_cells(tid, iid)
    [annotation] = mstore.list_pdf_annotations(pid, iid, table_id=tid)
    assert annotation["mark"] == mark and annotation["table_id"] is None
    assert mstore.list_pdf_annotations(pid, iid)[0]["mark"] == mark      # shown without a table too


def test_unlink_removes_the_highlight_and_its_cell_text(matrix_env, monkeypatch):
    at, send, sent, pid, tid, iid, (first, _) = _open(monkeypatch)
    send("assign_column", column_id=first, quote_text="Keep me", page_num=2)
    send("assign_column", column_id=first, quote_text="Drop me", page_num=4)
    drop = next(a for a in mstore.list_pdf_annotations(pid, iid, table_id=tid) if a["quote_text"] == "Drop me")
    send("unlink", annotation_id=drop["id"])
    cell = mstore.get_paper_matrix_cells(tid, iid)[first]
    assert cell["content"] == "Keep me (p.2)" and cell["page_refs"] == [2]
    assert [a["quote_text"] for a in mstore.list_pdf_annotations(pid, iid, table_id=tid)] == ["Keep me"]


def test_citation_and_translate_target_reach_the_component(matrix_env, monkeypatch):
    at, send, sent, *_ = _open(monkeypatch)
    at.run()
    assert set(sent["viewer_settings"]["cite"]) == {"author", "year", "title"}
    assert sent["viewer_settings"]["translate_to"] == "en"


@pytest.mark.parametrize("language", LANG_NAMES)
def test_menu_labels_in_every_language(language):
    from ui.v2.page_reader import PDF_MENU_LABELS

    for name in PDF_MENU_LABELS:
        assert V2_TEXT[language]["rm_pdf_" + name].strip(), (language, name)


def test_old_database_gets_the_mark_column(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB_PATH", str(path))
    db.init_db()
    scout_store.ensure_tables()
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE pdf_annotations DROP COLUMN mark")
    conn.commit()
    conn.close()
    scout_store.ensure_tables()
    conn = sqlite3.connect(path)
    assert "mark" in {row[1] for row in conn.execute("PRAGMA table_info(pdf_annotations)")}
    conn.close()


def test_component_menu_has_no_devtools_shortcut_and_ten_commands():
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "components/pdf_annotator/frontend/reader.js").read_text("utf-8")
    assert '"Alt+C"' in js and '"Alt+Shift+C"' in js and "Ctrl+Shift+C" not in js
    for label in ("menu_assign_last", "menu_assign_to", "menu_note", "menu_highlight_only", "menu_key_quote",
                  "menu_copy_cite", "menu_copy_prompt", "menu_translate", "menu_scholar", "menu_remove"):
        assert "labels." + label in js
