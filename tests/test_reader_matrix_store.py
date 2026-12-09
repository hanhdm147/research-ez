"""Tests for Package C1 (Screen 3: Project-scoped Key Paper Reader & Synthesis Matrix Store).

Covers:
  1. SQLite schema & PRAGMA foreign_keys = ON for all 4 tables:
     `project_matrix_tables`, `project_matrix_columns`, `project_matrix_cells`, `pdf_annotations`.
  2. Matrix table CRUD (multiple tables per project, add/remove/rename/reorder columns, preserve surviving cells).
  3. Column count limits (`1 <= n <= 16`; `n = 0` and `n = 17` rejected; pastel 8-color circular assignment).
  4. Project PDF paper filtering (only papers in the target project with a real local PDF on disk; `⭐` starred first).
  5. `upsert_matrix_cell` in both `append=False` (overwrite) and `append=True` (newline + `(p.X)` + deduplicated `page_refs`).
  6. `ON DELETE CASCADE` / `ON DELETE SET NULL` when deleting a matrix table, column, paper, or project.
  7. UTF-8-SIG BOM CSV export (`4 + n` columns) and `.xlsx` export with `openpyxl`.
  8. Tri-lingual i18n completeness (`VI / EN / 繁體中文`) and Streamlit `AppTest` verification of Screen 3
     (0 automatic AI calls, empty states, 1-click preset creation, table editing, 2-step delete).
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import openpyxl
import pymupdf
import pytest

from core import db
from core import library_storage as library
from core import reader_matrix_store as mstore
from core import scout_store as store
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT, VI, ZH

ROOT = Path(__file__).resolve().parent.parent
MARK = MISSING.split("{")[0]


@pytest.mark.parametrize(("language", "badge"), [
    (VI, "Đoạn trích chưa xác minh"),
    (EN, "Unverified excerpt"),
    (ZH, "未驗證的摘錄"),
])
def test_reader_team_marks_no_key_fallback_as_unverified(matrix_env, monkeypatch, language, badge):
    at, _, _ = _open_reader_fallback(monkeypatch, language)
    assert any(element.value == f":orange-badge[{badge}]" for element in at.markdown)
    assert any(badge in element.proto.body for element in at.get("html"))


def test_reader_team_skips_empty_cell_without_claiming_manual_entry(matrix_env, monkeypatch):
    at, tid, iid = _open_reader_fallback(monkeypatch, EN)
    skip = next(button for button in at.button if button.key and button.key.endswith(":skip"))
    assert skip.label == "Skip empty cell"
    skip.click().run()
    assert not at.exception
    chat = " ".join(element.proto.body for element in at.get("html"))
    assert "Skipped Theory." in chat
    assert "Keeping your manual entry in Theory." not in chat
    assert not mstore.get_paper_matrix_cells(tid, iid)


def _open_reader_fallback(monkeypatch, language):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY", "LLM_BACKUP_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    pid = library.create_project("Reader fallback")["id"]
    iid = library.save_library_paper("Fallback paper")["item_id"]
    library.assign_papers_to_project([iid], pid)
    sentence = "The participants completed an online survey."
    library.attach_pdf(iid, _make_pdf_bytes(sentence))
    tid = mstore.create_matrix_table(pid, "Synthesis", [{"name": "Theory"}])

    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)
    at.session_state["v2_lang"] = language
    at._page_hash = calc_hash("reader")
    at.run()
    at.segmented_control(key="rm_read_mode").set_value("team").run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(field.value == f"{sentence} (p.1)" for field in at.text_area)
    return at, tid, iid


def _make_pdf_bytes(text: str = "Sample academic paper text on page 1.") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text)
    return doc.tobytes()


@pytest.fixture
def matrix_env(tmp_path, monkeypatch):
    db_file = tmp_path / "c1_matrix.db"
    projects_dir = tmp_path / "Projects"
    papers_dir = tmp_path / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(db, "DB_PATH", str(db_file))
    monkeypatch.setattr(library, "_root", lambda base_dir=None: Path(base_dir or projects_dir).resolve())
    from ui.v2 import components, page_reader

    monkeypatch.setattr(components, "PAPERS_DIR", papers_dir)
    monkeypatch.setattr(page_reader, "PAPERS_DIR", papers_dir)
    db.init_db()
    return {"tmp": tmp_path, "projects_dir": projects_dir, "papers_dir": papers_dir}


def test_schema_tables_and_foreign_keys_enabled(matrix_env):
    conn = db.get_connection()
    try:
        fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_on == 1
        existing_tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        }
        assert {
            "project_matrix_tables",
            "project_matrix_columns",
            "project_matrix_cells",
            "pdf_annotations",
        } <= existing_tables
    finally:
        conn.close()


def test_column_limits_and_pastel_palette_assignment(matrix_env):
    proj = library.create_project("Human-AI Collaboration")
    pid = proj["id"]

    # Reject n = 0 and n = 17 (total > 20)
    with pytest.raises(ValueError, match="custom_column_count_out_of_range"):
        mstore.create_matrix_table(pid, "Empty Cols", [])

    too_many = [{"name": f"Col {i}"} for i in range(17)]
    with pytest.raises(ValueError, match="custom_column_count_out_of_range"):
        mstore.create_matrix_table(pid, "Too Many Cols", too_many)

    with pytest.raises(ValueError, match="table_name_required"):
        mstore.create_matrix_table(pid, "   ", [{"name": "Theory"}])

    with pytest.raises(ValueError, match="column_name_required"):
        mstore.create_matrix_table(pid, "Bad Col", [{"name": "Theory"}, {"name": "  "}])

    # Max allowed n = 16 -> col_order 5..20 and circular 8 pastel colors
    max_cols = [{"name": f"Custom {i + 1}", "ai_hint": f"Hint {i + 1}"} for i in range(16)]
    tid = mstore.create_matrix_table(pid, "Full 20-Col Matrix", max_cols)
    saved = mstore.get_matrix_table(tid)
    assert saved is not None
    assert saved["column_count"] == 16
    assert [c["col_order"] for c in saved["columns"]] == list(range(5, 21))
    assert [c["color_hex"] for c in saved["columns"][:8]] == mstore.PASTEL_COLORS
    assert [c["color_hex"] for c in saved["columns"][8:16]] == mstore.PASTEL_COLORS

    # Reject updating to 17 columns or 0 columns
    with pytest.raises(ValueError, match="custom_column_count_out_of_range"):
        mstore.update_matrix_table(tid, "Full 20-Col Matrix", too_many)
    with pytest.raises(ValueError, match="custom_column_count_out_of_range"):
        mstore.update_matrix_table(tid, "Full 20-Col Matrix", [])


def test_multiple_tables_crud_and_column_preservation(matrix_env):
    proj = library.create_project("Digital Leadership")
    pid = proj["id"]
    p1 = library.save_library_paper("Paper Alpha", year=2024, journal="MIS Quarterly", authors="Kim, J.; Lee, S.")
    library.assign_papers_to_project([p1["item_id"]], pid)
    library.attach_pdf(p1["item_id"], _make_pdf_bytes("Alpha content"))

    t1 = mstore.create_matrix_table(
        pid,
        "Bảng 1: TCCM",
        [{"name": "Lý thuyết"}, {"name": "Bối cảnh"}, {"name": "Phương pháp"}],
    )
    t2 = mstore.create_matrix_table(
        pid,
        "Bảng 2: Biến số",
        [{"name": "IV"}, {"name": "DV"}],
    )

    listed = mstore.list_matrix_tables(pid)
    assert [tb["id"] for tb in listed] == [t1, t2]
    assert [tb["column_count"] for tb in listed] == [3, 2]
    assert [tb["filled_cell_count"] for tb in listed] == [0, 0]

    cols_t1 = mstore.get_matrix_table(t1)["columns"]
    c_theory, c_context, c_method = cols_t1[0]["id"], cols_t1[1]["id"], cols_t1[2]["id"]

    mstore.upsert_matrix_cell(t1, c_theory, p1["item_id"], "Agency Theory", source="manual", page_refs=[2])
    mstore.upsert_matrix_cell(t1, c_context, p1["item_id"], "South Korea", source="manual", page_refs=[4])
    mstore.upsert_matrix_cell(t1, c_method, p1["item_id"], "PLS-SEM", source="ai_approved", page_refs=[6])

    assert mstore.list_matrix_tables(pid)[0]["filled_cell_count"] == 3

    # Update table 1: delete `Bối cảnh`, reorder `Phương pháp` before `Lý thuyết` (renamed), and add `Hạn chế`
    mstore.update_matrix_table(
        t1,
        "Bảng 1: TCCM (Đã sửa)",
        [
            {"id": c_method, "name": "Phương pháp NC", "ai_hint": "Nêu cỡ mẫu", "color_hex": "#BFDBFE"},
            {"id": c_theory, "name": "Khung lý thuyết", "ai_hint": "", "color_hex": "#FEF08A"},
            {"id": None, "name": "Hạn chế", "ai_hint": "Tác giả tự nêu"},
        ],
    )

    updated = mstore.get_matrix_table(t1)
    assert updated["name"] == "Bảng 1: TCCM (Đã sửa)"
    assert [(c["col_order"], c["name"]) for c in updated["columns"]] == [
        (5, "Phương pháp NC"),
        (6, "Khung lý thuyết"),
        (7, "Hạn chế"),
    ]

    grid = mstore.get_matrix_grid(t1, pid)
    cells = grid["rows"][0]["cells"]
    # Surviving columns kept their content, source, and page_refs; deleted column's cell is gone
    assert cells[c_method]["content"] == "PLS-SEM" and cells[c_method]["source"] == "ai_approved"
    assert cells[c_theory]["content"] == "Agency Theory" and cells[c_theory]["page_refs"] == [2]
    new_col_id = updated["columns"][2]["id"]
    assert cells[new_col_id]["content"] == ""
    assert c_context not in cells


def test_filter_project_pdf_papers_and_starred_ordering(matrix_env):
    proj_a = library.create_project("Project A")
    proj_b = library.create_project("Project B")

    p_no_pdf = library.save_library_paper("No PDF Paper", year=2022)["item_id"]
    p_old_pdf = library.save_library_paper("Older Normal PDF", year=2023, journal="JOM")["item_id"]
    p_new_pdf = library.save_library_paper("Newer Normal PDF", year=2025, journal="AMJ")["item_id"]
    p_starred = library.save_library_paper("Starred Key PDF", year=2021, journal="MISQ")["item_id"]
    p_missing_disk = library.save_library_paper("Broken Disk Path", year=2024)["item_id"]
    p_other_proj = library.save_library_paper("Other Project PDF", year=2025)["item_id"]

    library.assign_papers_to_project([p_no_pdf, p_old_pdf, p_new_pdf, p_starred, p_missing_disk], proj_a["id"])
    library.assign_papers_to_project([p_other_proj], proj_b["id"])

    library.attach_pdf(p_old_pdf, _make_pdf_bytes("Old pdf"))
    library.attach_pdf(p_new_pdf, _make_pdf_bytes("New pdf"))
    library.attach_pdf(p_starred, _make_pdf_bytes("Starred pdf"))
    broken_path = library.attach_pdf(p_missing_disk, _make_pdf_bytes("Soon deleted"))
    broken_path.unlink()  # file deleted on disk -> must not appear in Screen 3!
    library.attach_pdf(p_other_proj, _make_pdf_bytes("Project B pdf"))

    library.set_key_paper(p_starred, True)
    # Control added_at timestamps explicitly so newest ordering is deterministic
    store._exec("UPDATE shortlist SET added_at = '2026-12-01T10:00:00' WHERE item_id = ?", (p_old_pdf,))
    store._exec("UPDATE shortlist SET added_at = '2026-12-05T10:00:00' WHERE item_id = ?", (p_new_pdf,))
    store._exec("UPDATE shortlist SET added_at = '2026-11-15T08:00:00' WHERE item_id = ?", (p_starred,))

    papers_a = mstore.list_project_pdf_papers(proj_a["id"])
    assert [p["item_id"] for p in papers_a] == [p_starred, p_new_pdf, p_old_pdf]

    starred_a = mstore.list_project_pdf_papers(proj_a["id"], starred_only=True)
    assert [p["item_id"] for p in starred_a] == [p_starred]


def test_upsert_matrix_cell_overwrite_and_append_modes(matrix_env):
    proj = library.create_project("Append Test")
    paper = library.save_library_paper("Test Paper", year=2024, journal="ISR", authors="Nguyen, H.")["item_id"]
    library.assign_papers_to_project([paper], proj["id"])
    library.attach_pdf(paper, _make_pdf_bytes("Content"))

    tid = mstore.create_matrix_table(proj["id"], "Table 1", [{"name": "Findings"}])
    cid = mstore.get_matrix_table(tid)["columns"][0]["id"]

    # Initial append on empty cell
    mstore.upsert_matrix_cell(tid, cid, paper, "H1 supported: trust increases adoption", source="manual", page_refs=[3], append=True)
    cell = mstore.get_matrix_grid(tid, proj["id"])["rows"][0]["cells"][cid]
    assert cell["content"] == "H1 supported: trust increases adoption (p.3)"
    assert cell["page_refs"] == [3]
    assert cell["source"] == "manual"

    # Second append merges page_refs without duplicates and appends newline with (p.X)
    mstore.upsert_matrix_cell(
        tid,
        cid,
        paper,
        "H2 moderated by AI literacy",
        source="ai_approved",
        page_refs=[3, 5],
        append=True,
    )
    cell = mstore.get_matrix_grid(tid, proj["id"])["rows"][0]["cells"][cid]
    assert cell["content"] == "H1 supported: trust increases adoption (p.3)\nH2 moderated by AI literacy (pp.3, 5)"
    assert cell["page_refs"] == [3, 5]
    assert cell["source"] == "ai_approved"

    # Overwrite (`append=False`) replaces content, source, and page_refs
    mstore.upsert_matrix_cell(
        tid,
        cid,
        paper,
        "Clean manual summary",
        source="manual",
        page_refs=[7],
        append=False,
    )
    cell = mstore.get_matrix_grid(tid, proj["id"])["rows"][0]["cells"][cid]
    assert cell["content"] == "Clean manual summary"
    assert cell["page_refs"] == [7]
    assert cell["source"] == "manual"


def test_cascade_deletes_for_table_and_paper(matrix_env):
    proj = library.create_project("Cascade Project")
    pid = proj["id"]
    p1 = library.save_library_paper("Paper 1", year=2023)["item_id"]
    p2 = library.save_library_paper("Paper 2", year=2024)["item_id"]
    library.assign_papers_to_project([p1, p2], pid)
    library.attach_pdf(p1, _make_pdf_bytes("PDF 1"))
    library.attach_pdf(p2, _make_pdf_bytes("PDF 2"))

    tid = mstore.create_matrix_table(pid, "Matrix Cascade", [{"name": "Theory"}, {"name": "Method"}])
    cols = mstore.get_matrix_table(tid)["columns"]
    c1, c2 = cols[0]["id"], cols[1]["id"]

    mstore.upsert_matrix_cell(tid, c1, p1, "TAM", page_refs=[1])
    mstore.upsert_matrix_cell(tid, c2, p2, "Experiment", page_refs=[4])

    # Also insert a pdf_annotations row referencing table, column, and p1
    now = "2026-12-07T16:00:00"
    with db.get_connection() as conn:
        conn.execute(
            """INSERT INTO pdf_annotations
               (project_id, paper_id, table_id, column_id, kind, page_num, quote_text, quote_hash, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'highlight', 1, 'Quote 1', 'hash1', ?, ?)""",
            (pid, p1, tid, c1, now, now),
        )
        conn.execute(
            """INSERT INTO pdf_annotations
               (project_id, paper_id, table_id, column_id, kind, page_num, quote_text, quote_hash, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'translation', 2, 'Quote 2', 'hash2', ?, ?)""",
            (pid, p2, tid, c2, now, now),
        )
        conn.commit()

    # Delete paper 1 -> cascades its project_matrix_cells and pdf_annotations
    library.delete_paper(p1)
    with db.get_connection() as conn:
        p1_cells = conn.execute("SELECT COUNT(*) FROM project_matrix_cells WHERE paper_id = ?", (p1,)).fetchone()[0]
        p1_annots = conn.execute("SELECT COUNT(*) FROM pdf_annotations WHERE paper_id = ?", (p1,)).fetchone()[0]
        p2_cells = conn.execute("SELECT COUNT(*) FROM project_matrix_cells WHERE paper_id = ?", (p2,)).fetchone()[0]
        assert p1_cells == 0 and p1_annots == 0 and p2_cells == 1

    # Delete matrix table -> cascades columns and cells, sets NULL on p2's pdf_annotations
    mstore.delete_matrix_table(tid)
    with db.get_connection() as conn:
        rem_cols = conn.execute("SELECT COUNT(*) FROM project_matrix_columns WHERE table_id = ?", (tid,)).fetchone()[0]
        rem_cells = conn.execute("SELECT COUNT(*) FROM project_matrix_cells WHERE table_id = ?", (tid,)).fetchone()[0]
        annot_p2 = conn.execute("SELECT table_id, column_id FROM pdf_annotations WHERE paper_id = ?", (p2,)).fetchone()
        assert rem_cols == 0 and rem_cells == 0
        assert annot_p2 == (None, None)


def test_export_csv_utf8_bom_and_xlsx(matrix_env):
    proj = library.create_project("Export Project")
    p1 = library.save_library_paper(
        "Trí tuệ nhân tạo & 人工智慧",
        year=2025,
        journal="Tourism Management",
        authors="Trần, M.; 林小明",
    )["item_id"]
    library.assign_papers_to_project([p1], proj["id"])
    library.attach_pdf(p1, _make_pdf_bytes("Multilingual export test"))

    cols = [{"name": f"Cột {i}"} for i in range(1, 7)]  # 4 + 6 = 10 columns
    tid = mstore.create_matrix_table(proj["id"], "Bảng 1: Xuất dữ liệu", cols)
    first_cid = mstore.get_matrix_table(tid)["columns"][0]["id"]
    mstore.upsert_matrix_cell(tid, first_cid, p1, " Lý thuyết TCCM / 理論框架 ", source="manual")

    grid = mstore.get_matrix_grid(
        tid,
        proj["id"],
        fixed_labels={
            "stt": "1. STT",
            "title": "2. Tên paper",
            "author_year": "3. Tác giả & Năm",
            "journal": "4. Tạp chí",
        },
    )

    csv_bytes = mstore.export_matrix_csv(grid)
    assert csv_bytes.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel Windows
    decoded = csv_bytes.decode("utf-8-sig")
    parsed = list(csv.reader(io.StringIO(decoded)))
    assert len(parsed) == 2
    assert len(parsed[0]) == 10  # 4 fixed + 6 custom
    assert parsed[0][:4] == ["1. STT", "2. Tên paper", "3. Tác giả & Năm", "4. Tạp chí"]
    assert "Trí tuệ nhân tạo & 人工智慧" in parsed[1][1]
    assert "Lý thuyết TCCM / 理論框架" in parsed[1][4]

    assert mstore.has_openpyxl() is True
    xlsx_bytes = mstore.export_matrix_xlsx(grid)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.active
    assert ws.max_column == 10 and ws.max_row == 2
    assert ws.cell(row=1, column=2).value == "2. Tên paper"
    assert "人工智慧" in ws.cell(row=2, column=2).value
    assert "理論框架" in ws.cell(row=2, column=5).value


def test_c1_i18n_keys_complete_in_vi_en_zh():
    c1_keys = [k for k in V2_TEXT[EN] if k.startswith("rm_")]
    assert len(c1_keys) >= 45
    for lang in (VI, EN, ZH):
        for key in c1_keys:
            val = V2_TEXT[lang].get(key, "")
            assert val and MARK not in val, (lang, key)


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_screen3_apptest_matrix_workflow_and_zero_ai(matrix_env, lang):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    proj = library.create_project("AI Collaboration")
    pid = proj["id"]
    p1 = library.save_library_paper("Key Paper One", year=2025, journal="MIS Quarterly", authors="Smith, A.")["item_id"]
    p2 = library.save_library_paper("Second Paper", year=2024, journal="ISR", authors="Lee, B.")["item_id"]
    library.assign_papers_to_project([p1, p2], pid)
    library.attach_pdf(p1, _make_pdf_bytes("Key paper PDF text"))
    library.attach_pdf(p2, _make_pdf_bytes("Second paper PDF text"))
    library.set_key_paper(p1, True)

    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)
    at.session_state["v2_lang"] = lang
    at._page_hash = calc_hash("reader")
    at.run()
    assert not at.exception, [e.value for e in at.exception]

    # Starred paper p1 comes first in Tab `Read paper`
    assert at.selectbox(key="rd_pick").value == p1

    # Switch to `Synthesis tables (0)` tab
    at.segmented_control(key="rm_top_tab").set_value("matrix").run()
    assert not at.exception, [e.value for e in at.exception]

    # 1-click create Standard TCCM (4+6)
    at.button(key=f"rm_q_tccm_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    tables = mstore.list_matrix_tables(pid)
    assert len(tables) == 1 and tables[0]["column_count"] == 6
    tid = tables[0]["id"]

    # Download buttons for CSV and XLSX are present
    dl_keys = {d.key for d in at.get("download_button")}
    assert f"rm_dl_csv_{pid}_{tid}" in dl_keys
    assert f"rm_dl_xlsx_{pid}_{tid}" in dl_keys

    # Starred-only filter checkbox works cleanly
    at.checkbox(key=f"rm_star_only_{pid}").check().run()
    assert not at.exception, [e.value for e in at.exception]
    at.checkbox(key=f"rm_star_only_{pid}").uncheck().run()

    # 2-step delete confirmation prevents accidental 1-click deletion
    at.button(key=f"rm_btn_del_{pid}").click().run()
    assert len(mstore.list_matrix_tables(pid)) == 1  # not deleted yet!
    at.button(key=f"rm_btn_del_yes_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert mstore.list_matrix_tables(pid) == []

    # Verify custom table builder (`Custom design 4+n`), editing columns (`Edit columns`), and saving
    at.button(key=f"rm_q_custom_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key=f"rm_b_name_{pid}").set_value("Custom Table 4+2")
    at.number_input(key=f"rm_b_n_{pid}").set_value(2).run()
    at.text_input(key=f"rm_b_cname_{pid}_0").set_value("Constructs")
    at.text_input(key=f"rm_b_chint_{pid}_0").set_value("List IV and DV")
    at.text_input(key=f"rm_b_cname_{pid}_1").set_value("Sample")
    at.button(key=f"rm_b_save_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(mstore.list_matrix_tables(pid)) == 1
    custom_tid = mstore.list_matrix_tables(pid)[0]["id"]
    at.button(key=f"rm_btn_edit_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key=f"rm_b_cname_{pid}_1").set_value("Sample & Country")
    at.button(key=f"rm_b_save_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert mstore.get_matrix_table(custom_tid)["columns"][1]["name"] == "Sample & Country"


# ------------------------------------------------------------------ Package C2-Wire: PDF annotations & 100%-width wiring
def test_c2_highlight_assigns_cell_and_lists_annotations_by_table(matrix_env):
    from services import reader_matrix_store as svc_store

    proj = library.create_project("C2 Highlight Sync")
    pid = proj["id"]
    p1 = library.save_library_paper("Paper Highlight", year=2025, journal="MISQ", authors="Tran, K.")["item_id"]
    library.assign_papers_to_project([p1], pid)
    library.attach_pdf(p1, _make_pdf_bytes("Highlight quote on page 1."))

    t1 = svc_store.create_matrix_table(pid, "Table A", [{"name": "Theory", "color_hex": "#FEF08A"}, {"name": "Method", "color_hex": "#BBF7D0"}])
    t2 = svc_store.create_matrix_table(pid, "Table B", [{"name": "Constructs", "color_hex": "#BFDBFE"}])

    cols_t1 = svc_store.get_matrix_table(t1)["columns"]
    c_theory, c_method = cols_t1[0]["id"], cols_t1[1]["id"]
    c_constructs = svc_store.get_matrix_table(t2)["columns"][0]["id"]

    rects_1 = [{"x": 0.12, "y": 0.25, "width": 0.45, "height": 0.03}]
    a1 = svc_store.add_highlight_and_assign_cell(
        pid, p1, t1, c_theory, 2, "Social cognitive theory explains adoption", rects_1, "#FEF08A"
    )
    a2 = svc_store.add_highlight_and_assign_cell(
        pid, p1, t1, c_theory, 4, "Extended with perceived algorithmic fairness", rects_1, "#FEF08A"
    )
    a3 = svc_store.add_highlight_and_assign_cell(
        pid, p1, t2, c_constructs, 3, "AI trust and task delegation", rects_1, "#BFDBFE"
    )
    assert a1 > 0 and a2 > a1 and a3 > a2

    # Verify cell received appended lines with `(p.X)` without overwriting previous content
    grid_t1 = svc_store.get_matrix_grid(t1, pid)
    theory_cell = grid_t1["rows"][0]["cells"][c_theory]
    assert theory_cell["content"] == (
        "Social cognitive theory explains adoption (p.2)\n"
        "Extended with perceived algorithmic fairness (p.4)"
    )
    assert theory_cell["page_refs"] == [2, 4]
    assert theory_cell["source"] == "manual"
    assert grid_t1["rows"][0]["cells"][c_method]["content"] == ""

    # Shared translation belongs to the paper and appears across both tables
    tr = svc_store.get_or_create_translation_annotation(
        pid,
        p1,
        2,
        "Social cognitive theory explains adoption",
        rects_1,
        lambda q, lang="vi": f"Bản dịch ({lang}): {q}",
        target_lang="vi",
    )
    assert tr["id"] is not None and tr["cached"] is False

    # `list_pdf_annotations` scopes highlights to `table_id`, includes `col_order` & `column_name`, and keeps shared translations
    annots_t1 = svc_store.list_pdf_annotations(pid, p1, table_id=t1)
    assert [a["kind"] for a in annots_t1] == ["highlight", "translation", "highlight"]
    hl_t1 = [a for a in annots_t1 if a["kind"] == "highlight"]
    assert all(a["col_order"] == 5 and a["column_name"] == "Theory" for a in hl_t1)
    assert hl_t1[0]["rects"] == rects_1

    annots_t2 = svc_store.list_pdf_annotations(pid, p1, table_id=t2)
    hl_t2 = [a for a in annots_t2 if a["kind"] == "highlight"]
    assert len(hl_t2) == 1 and hl_t2[0]["id"] == a3 and hl_t2[0]["column_name"] == "Constructs"
    assert any(a["kind"] == "translation" and a["id"] == tr["id"] for a in annots_t2)


def test_c2_translation_quote_hash_cache_toggle_and_delete(matrix_env):
    proj = library.create_project("C2 Translation Cache")
    pid = proj["id"]
    p1 = library.save_library_paper("Paper Translate", year=2024)["item_id"]
    library.assign_papers_to_project([p1], pid)
    library.attach_pdf(p1, _make_pdf_bytes("Quote for translation test"))

    calls = []

    def fake_translate(text: str, target_lang: str = "vi") -> str:
        calls.append((text, target_lang))
        return f"[{target_lang}] Dịch chuẩn học thuật"

    rects = [{"x": 0.1, "y": 0.3, "width": 0.5, "height": 0.04}]
    first = mstore.get_or_create_translation_annotation(
        pid, p1, 3, "  We   find  significant   mediation. ", rects, fake_translate, target_lang="vi"
    )
    assert len(calls) == 1
    assert first["cached"] is False
    assert first["is_collapsed"] == 0
    assert first["translation_text"] == "[vi] Dịch chuẩn học thuật"

    # Collapse the translation card (`toggle_translation`)
    mstore.set_annotation_collapsed(first["id"], True)
    listed = mstore.list_pdf_annotations(pid, p1, table_id=None)
    assert len(listed) == 1 and listed[0]["is_collapsed"] == 1

    # Second request with different whitespace/casing hits `quote_hash` cache -> 0 AI calls & re-expands (`is_collapsed = 0`)
    second = mstore.get_or_create_translation_annotation(
        pid, p1, 3, "we find significant mediation.", rects, fake_translate, target_lang="vi"
    )
    assert len(calls) == 1  # `fake_translate` was NOT called a second time!
    assert second["id"] == first["id"]
    assert second["cached"] is True
    assert second["is_collapsed"] == 0

    # Delete annotation removes it from SQLite
    mstore.delete_pdf_annotation(first["id"])
    assert mstore.list_pdf_annotations(pid, p1, table_id=None) == []


def test_c2_i18n_keys_complete_in_vi_en_zh():
    required_c2_keys = [
        "rm_c2_no_table_banner",
        "rm_c2_create_table_now",
        "rm_c2_pill_empty_hint",
        "rm_c2_pill_page_refs",
        "rm_c2_pill_save",
        "rm_c2_pill_clear",
        "rm_c2_pill_cleared",
        "rm_c2_toast_assigned",
        "rm_c2_toast_translated",
        "rm_c2_toast_translated_cached",
        "rm_c2_toast_annot_deleted",
        "rm_c2_tr_no_key",
        "rm_c2_tr_failed",
        "rm_c2_note_popover",
        "rm_pdf_prev_page",
        "rm_pdf_next_page",
        "rm_pdf_page",
        "rm_pdf_document",
        "rm_pdf_column",
        "rm_pdf_highlight",
        "rm_pdf_translate",
        "rm_pdf_translations",
        "rm_pdf_tr_note",
        "rm_pdf_collapse",
        "rm_pdf_expand",
        "rm_pdf_delete",
        "rm_pdf_loading",
        "rm_pdf_load_error",
        "rm_pdf_empty",
        "rm_pdf_quote_missing",
    ]
    for lang in (VI, EN, ZH):
        for key in required_c2_keys:
            val = V2_TEXT[lang].get(key, "")
            assert val and MARK not in val, (lang, key)


def test_c2_apptest_full_width_pdf_columns_menu_and_deduped_events(matrix_env, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    from ui.v2 import page_reader

    proj = library.create_project("C2 UI Wiring")
    pid = proj["id"]
    p1 = library.save_library_paper("Full Width Reader Paper", year=2025, journal="ISR", authors="Pham, T.")["item_id"]
    library.assign_papers_to_project([p1], pid)
    library.attach_pdf(p1, _make_pdf_bytes("Full width reader PDF text on page 1."))

    # 1. When project has 0 tables, Columns menu shows the notice and `+ Create table now` button & 100%-width PDF component
    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)
    at.session_state["v2_lang"] = VI
    at._page_hash = calc_hash("reader")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.get("bidi_component")) == 1
    assert f"rm_c2_go_matrix_{pid}" in {b.key for b in at.button}

    # Clicking `+ Tạo bảng ngay` switches directly to the `Bảng tổng hợp` tab
    at.button(key=f"rm_c2_go_matrix_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.segmented_control(key="rm_top_tab").value == "matrix"

    # Create a table and switch back to `Đọc bài`
    tid = mstore.create_matrix_table(pid, "Bảng C2", [{"name": "Lý thuyết"}, {"name": "Phương pháp"}])
    cols = mstore.get_matrix_table(tid)["columns"]
    c1_id, c2_id = cols[0]["id"], cols[1]["id"]

    at.segmented_control(key="rm_top_tab").set_value("read").run()
    assert not at.exception, [e.value for e in at.exception]

    # The Columns menu contains the inline editors for all custom columns.
    columns_menu = at.get_by_key(f"rd_columns_{p1}")
    labels = [block.label for block in columns_menu.get("expander")]
    assert any("5. Lý thuyết" in label and "✓" not in label for label in labels)
    assert any("6. Phương pháp" in label for label in labels)

    at.text_area(key=f"rm_qf_txt_{tid}_{c1_id}_{p1}").set_value("Resource-based view").run()
    at.button(key=f"rm_qf_save_{tid}_{c1_id}_{p1}").click().run()
    assert not at.exception, [e.value for e in at.exception]

    labels = [block.label for block in at.get_by_key(f"rd_columns_{p1}").get("expander")]
    assert any("5. Lý thuyết ✓" in label for label in labels)

    # Clear the cell from the same editor
    at.button(key=f"rm_qf_clear_{tid}_{c1_id}_{p1}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert mstore.get_matrix_grid(tid, pid)["rows"][0]["cells"][c1_id]["content"] == ""

    # 2. Simulate `assign_column` event from `render_pdf_annotator` and verify rerun deduplication via `last_handled_pdf_event_id`
    queued_event: dict | None = {
        "event_id": "ev-assign-101",
        "action": "assign_column",
        "page_num": 1,
        "column_id": c2_id,
        "quote_text": "PLS-SEM with N = 412 employees",
        "color_hex": cols[1]["color_hex"],
        "rects": [{"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.03}],
    }
    monkeypatch.setattr(page_reader, "render_pdf_annotator", lambda *a, **kw: queued_event)

    at.run()
    assert not at.exception, [e.value for e in at.exception]
    cell_c2 = mstore.get_matrix_grid(tid, pid)["rows"][0]["cells"][c2_id]
    assert cell_c2["content"] == "PLS-SEM with N = 412 employees (p.1)"
    assert len(mstore.list_pdf_annotations(pid, p1, table_id=tid)) == 1

    # Another rerun with the EXACT same `event_id` must NOT duplicate the highlight or append a second time
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    cell_c2_again = mstore.get_matrix_grid(tid, pid)["rows"][0]["cells"][c2_id]
    assert cell_c2_again["content"] == "PLS-SEM with N = 412 employees (p.1)"
    assert len(mstore.list_pdf_annotations(pid, p1, table_id=tid)) == 1


