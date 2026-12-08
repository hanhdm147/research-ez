import hashlib
import os
import sqlite3

import pytest

from core import db, library_storage as library, scout_store


PDF = b"%PDF-1.7\nfixture\n%%EOF"


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "library.db"))
    return tmp_path / "Projects"


def test_migration_preserves_legacy_shortlist(projects):
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("""CREATE TABLE shortlist (
            item_id TEXT PRIMARY KEY, title TEXT, origin TEXT, removed INTEGER DEFAULT 0,
            read_status TEXT)""")
        conn.execute("INSERT INTO shortlist VALUES ('old', 'Old paper', 'snowball', 0, 'skimmed')")
    scout_store.ensure_tables()
    scout_store.ensure_tables()
    with sqlite3.connect(db.DB_PATH) as conn:
        assert conn.execute(
            "SELECT project_id, pdf_path, pdf_sha256, read_status, source_type FROM shortlist"
        ).fetchone() == (None, None, None, "skimmed", "snowball")
        conn.execute("INSERT INTO shortlist (item_id, title) VALUES ('new', 'New')")
        assert conn.execute(
            "SELECT project_id, read_status, source_type FROM shortlist WHERE item_id = 'new'"
        ).fetchone() == (None, "unread", "scout")
    assert not projects.exists()


def test_project_crud_preserves_files(projects):
    first = library.create_project('CON', base_dir=projects)
    second = library.create_project('CON?', base_dir=projects)
    assert first["folder_name"] == "_CON"
    assert first["folder_name"].casefold() != second["folder_name"].casefold()
    assert (projects / first["folder_name"]).is_dir()
    with pytest.raises(library.LibraryError, match="project_name_exists"):
        library.create_project("CON", base_dir=projects)
    paper = library.save_library_paper("Paper")
    library.assign_papers_to_project([paper["item_id"]], first["id"], base_dir=projects)
    path = library.attach_pdf(paper["item_id"], PDF, base_dir=projects)
    renamed = library.rename_project(first["id"], "Renamed")
    assert renamed["folder_name"] == first["folder_name"]
    library.delete_project(first["id"])
    assert library.list_projects() == [second]
    assert library.list_library_papers(inbox_only=True)[0]["pdf_path"] == str(path)
    assert path.read_bytes() == PDF


def test_pdf_naming():
    assert library.pdf_filename(2025, "MIS Quarterly", 'A Windows: file?') == "2025_MISQ_A_Windows__file.pdf"
    name = library.pdf_filename(2026, "A B C D E F G H I", "Long title " * 30)
    assert name.startswith("2026_ABCDEFGH_")
    assert len(name.removeprefix("2026_ABCDEFGH_").removesuffix(".pdf")) <= 55
    assert library.pdf_filename(None, "", "") == "nd_NA_Paper.pdf"


def test_duplicate_doi_title_and_scout_keep(projects):
    first = {"openalex_id": "W1", "title": "An AI study", "doi": "10.1234/xyz", "year": 2020}
    second = dict(first, openalex_id="W2", doi="https://doi.org/10.1234/XYZ", title="Another label")
    assert scout_store.save_kept("run", [first, second], {"W1": {}, "W2": {}}) == 1
    paper, = library.list_library_papers(inbox_only=True)
    assert (paper["item_id"], paper["source_type"], paper["read_status"]) == ("W1", "scout", "unread")
    with pytest.raises(library.LibraryError, match="An AI study"):
        library.save_library_paper("Different title", doi="DOI:10.1234/XYZ")
    with pytest.raises(library.LibraryError, match="duplicate_paper"):
        library.save_library_paper("AN AI: study.", year=2020)
    project = library.create_project("Research", base_dir=projects)
    library.assign_papers_to_project(["W1"], project["id"], base_dir=projects)
    assert scout_store.save_kept("rerun", [first], {"W1": {}}) == 1
    assert library.list_library_papers(project_id=project["id"])[0]["item_id"] == "W1"
    with sqlite3.connect(db.DB_PATH) as conn:
        conn.execute("INSERT INTO shortlist (item_id, title, doi, year) VALUES ('legacy', ?, ?, ?)",
                     (first["title"], first["doi"], first["year"]))
    with pytest.raises(library.LibraryError, match="duplicate_paper"):
        library.assign_papers_to_project(["legacy"], project["id"], base_dir=projects)


def test_bulk_move_hash_kpis_and_trash(projects, tmp_path):
    first = library.create_project("First", base_dir=projects)
    second = library.create_project("Second", base_dir=projects)
    one = library.save_library_paper("First paper", year=2024, journal="Tourism Management")["item_id"]
    two = library.save_library_paper("Second paper", source_type="snowball")["item_id"]
    library.save_library_paper("Inbox")
    assert library.assign_papers_to_project([one, two, two], first["id"], base_dir=projects) == 2
    upload = tmp_path / "upload.pdf"
    upload.write_bytes(PDF)
    original = library.attach_pdf(one, upload, base_dir=projects)
    assert original.name == "2024_TM_First_paper.pdf"
    assert upload.exists()
    with pytest.raises(library.LibraryError) as error:
        library.attach_pdf(two, PDF, base_dir=projects)
    assert (error.value.code, error.value.detail) == ("duplicate_pdf", "First paper")
    assert library.assign_papers_to_project([one], second["id"], base_dir=projects) == 1
    saved, = library.list_library_papers(project_id=second["id"], pdf_filter="has_pdf")
    moved = projects / second["folder_name"] / original.name
    assert saved["pdf_path"] == str(moved)
    assert saved["pdf_sha256"] == hashlib.sha256(PDF).hexdigest()
    assert moved.read_bytes() == PDF and not original.exists()
    assert library.get_library_kpis() == {
        "project_count": 2, "inbox_count": 1, "missing_pdf_count": 2, "ready_to_read_count": 1,
    }
    library.set_read_status(one, "read")
    assert library.get_library_kpis()["ready_to_read_count"] == 0
    trash = projects / "_Trash"
    trash.mkdir()
    (trash / moved.name).write_bytes(b"previous")
    scout_store.add_user_field(one, "rq", "Question", 1)
    library.delete_paper(one, base_dir=projects)
    assert (trash / moved.name).read_bytes() == b"previous"
    assert [path.read_bytes() for path in trash.glob(f"{moved.stem}_*.pdf")] == [PDF]
    assert not moved.exists()
    assert scout_store.get_item(one) is None
    assert scout_store.reader_fields(one) == []


def test_move_rolls_back_and_open_handles_missing_files(projects, monkeypatch):
    first = library.create_project("First", base_dir=projects)
    second = library.create_project("Second", base_dir=projects)
    ids = [library.save_library_paper(title)["item_id"] for title in ("First paper", "Second paper")]
    library.assign_papers_to_project(ids, first["id"], base_dir=projects)
    existing = library.attach_pdf(ids[0], PDF, base_dir=projects)
    missing = library.attach_pdf(ids[1], PDF + b"second", base_dir=projects)
    missing.unlink()
    with pytest.raises(library.LibraryError, match="pdf_not_found"):
        library.assign_papers_to_project(ids, second["id"], base_dir=projects)
    assert existing.is_file()
    assert list((projects / second["folder_name"]).iterdir()) == []
    assert len(library.list_library_papers(project_id=first["id"])) == 2
    assert library.get_library_kpis()["missing_pdf_count"] == 1
    opened = []
    monkeypatch.setattr(os, "startfile", opened.append, raising=False)
    library.open_pdf(ids[0], base_dir=projects)
    library.open_project_folder(first["id"], base_dir=projects)
    assert opened == [str(existing), str(existing.parent)]
    with pytest.raises(library.LibraryError, match="local_path_not_found"):
        library.open_pdf(ids[1], base_dir=projects)
    assert library.attach_pdf(ids[1], PDF + b"second", base_dir=projects) == missing


def test_filters_and_legacy_reader_status(projects):
    scout_store.save_kept("run", [
        {"openalex_id": "W1", "title": "Tourism work", "year": 2023, "tier_signals": ["SJR Q1"]},
        {"openalex_id": "W2", "title": "Tourism research", "year": 2025, "tier_signals": ["Q1 (est.)"]},
        {"openalex_id": "W3", "title": "Other work", "year": 2026, "tier_signals": ["SJR Q2"]},
    ], dict.fromkeys(("W1", "W2", "W3")))
    for item_id in ("W1", "W2"):
        scout_store.set_item(item_id, read_status="skimmed")
    result = library.list_library_papers(inbox_only=True, search="tOuRiSm", pdf_filter="missing_pdf",
                                         read_status="reading", source_type="scout", quartile="Q1", sort_by="year")
    assert [row["item_id"] for row in result] == ["W2", "W1"]
    assert scout_store.get_item("W1")["read_status"] == "skimmed"
    library.set_read_status("W3", "reading")
    assert scout_store.get_item("W3")["read_status"] == "skimmed"
    assert library.list_library_papers(read_status="reading", search="Other")[0]["item_id"] == "W3"


def test_project_note_stats_and_pdf_replacement(projects):
    project = library.create_project("Thesis", base_dir=projects)
    empty = library.create_project("Empty", base_dir=projects)
    paper = library.save_library_paper("A useful paper")
    iid = paper["item_id"]
    assert paper["project_note"] == ""
    library.update_project_paper(iid, project["id"], starred=True, status="skimmed",
                                 note="  Keep for methodology.  ", base_dir=projects)
    scout_store.ensure_tables()
    assert scout_store.get_item(iid)["project_note"] == "Keep for methodology."
    assert scout_store.get_item(iid)["read_status"] == "skimmed"
    original = library.attach_pdf(iid, PDF, base_dir=projects)
    with pytest.raises(library.LibraryError, match="duplicate_pdf"):
        library.attach_pdf(iid, PDF, base_dir=projects, replace=True)
    replacement = library.attach_pdf(iid, PDF + b"replace", base_dir=projects, replace=True)
    assert replacement == original
    assert replacement.read_bytes() == PDF + b"replace"
    assert next((projects / "_Trash").glob("*.pdf")).read_bytes() == PDF

    scout_store.set_item(iid, read_status="read")
    stats = library.get_project_stats()
    assert stats[project["id"]] == dict(total_papers=1, pdf_count=1, key_paper_count=1, read_count=1)
    assert stats[empty["id"]] == dict(total_papers=0, pdf_count=0, key_paper_count=0, read_count=0)
