from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from core import db, library_storage as storage, scout_store
from ui.v2 import page_scout_library as library_page
from ui.v2.i18n import LANG_NAMES, V2_TEXT
from ui.v2.i18n_scout import EN

ROOT = Path(__file__).resolve().parents[1]
PDF = b"%PDF-1.7\nlibrary UI fixture\n%%EOF"


@pytest.fixture
def library_ui(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "library.db"))
    projects = tmp_path / "Projects"
    monkeypatch.setattr(storage, "_root", lambda base_dir: projects)
    return projects


def _open(language=EN, page="scout-library"):
    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=30)
    at.session_state["v2_lang"] = language
    at._page_hash = calc_hash(page)
    at.run()
    assert not at.exception
    return at


def _seed_picker(at, scope):
    return next(widget for widget in at.multiselect if widget.key.startswith(f"ls_sb_seeds_{scope}_"))


def _rows(at):
    return {widget.key.removeprefix("ls_pick_") for widget in at.checkbox
            if widget.key.startswith("ls_pick_")}


def _kpis(at, expected, language=EN):
    for key, value in zip(("project_count", "inbox_count", "missing_pdf_count", "ready_to_read_count"), expected):
        label = V2_TEXT[language][f"ls_{key}"]
        assert at.button(key=f"ls_kpi_{key}").label == f"**{value}** · {label}"


@pytest.mark.parametrize("language", LANG_NAMES)
def test_library_page_and_kpis_in_three_languages(library_ui, language):
    at = _open(language)
    labels = V2_TEXT[language]
    _kpis(at, (0, 0, 0, 0), language)
    links = [button.label for button in at.sidebar.button if button.key.startswith(("sb_step_", "sb_go_"))]
    expected = ("nav_scout", "nav_scout_library", "ls_nav_projects", "ls_nav_unsorted", "ls_nav_snowball",
                "nav_reader", "nav_matrix_studio", "nav_settings")
    assert links == [labels[key] for key in expected]
    assert [links[i][:2] for i in (0, 1, 5, 6)] == ["1.", "2.", "3.", "4."]
    assert any(button.key == "ls_project_save_new_card" for button in at.button)
    assert sum(button.key == "ls_project_save_new" for button in at.button) == 1
    assert labels["ls_no_projects"] in [caption.value for caption in at.caption]
    assert not at.tabs
    at.button(key="ls_kpi_project_count").click().run()
    for key in ("ls_pdf", "ls_read", "ls_source", "ls_rank", "ls_order"):
        field = at.selectbox(key=key)
        assert field.proto.label_visibility.value == (2 if key == "ls_pdf" else 0)
        assert field.options[0] == labels[f"{key}_option"].format(
            value=labels["ls_newest" if key == "ls_order" else "ls_all"])
    assert labels["ls_source_option"].format(value=labels["ls_scout"]) in at.selectbox(key="ls_source").options
    assert at.text_input(key="ls_search").proto.label_visibility.value == 2
    assert [tab.label for tab in at.tabs] == [labels["ls_documents"], labels["ls_snowball_tab"]]
    assert labels["ls_empty"] in [caption.value for caption in at.caption]
    assert not library_ui.exists()


@pytest.mark.parametrize(("authors", "expected"), [
    (None, ""), ("", ""), ("Giulia Romeo", "Romeo"),
    ("Giulia Romeo, Luca Conti", "Romeo & Conti"),
    ("Giulia Romeo, Luca Conti, Maria Ricci", "Romeo et al."),
    ("Romeo, Giulia; Conti, Luca", "Romeo & Conti"),
])
def test_short_author_names(authors, expected, monkeypatch):
    monkeypatch.setattr(library_page, "t", lambda key, **params: V2_TEXT[EN][key].format(**params))
    assert library_page._short_authors(authors) == expected


@pytest.mark.parametrize(("code", "tone"), [
    ("project_count", "neutral"), ("inbox_count", "warning"),
    ("missing_pdf_count", "warning"), ("ready_to_read_count", "ready"),
])
def test_kpi_tone(code, tone):
    assert library_page._kpi_tone(code, 0) == "neutral"
    assert library_page._kpi_tone(code, 1) == tone


def test_library_b2_strings_preserve_localized_characters():
    expected = {
        "ls_rank_option": ("Hạng: {value}", "Rank: {value}", "分區：{value}"),
        "ls_star_heading": ("⭐ Chính", "⭐ Key", "⭐ 核心"),
        "ls_scout": ("B1: Tìm và chọn bài", "B1: Find and select papers", "B1: 尋找與選擇論文"),
        "ls_manual": ("Tải lên", "Upload", "上傳"),
    }
    for key, values in expected.items():
        assert tuple(V2_TEXT[locale][key] for locale in LANG_NAMES) == values
    for locale in LANG_NAMES:
        for key in (*expected, "ls_order", "ls_q34", "ls_unranked", "ls_sjr",
                    "ls_author_et_al", "ls_read_ready_help", "ls_no_projects"):
            assert V2_TEXT[locale][key]
            assert not {"?", "\ufffd"}.intersection(V2_TEXT[locale][key])


def test_document_rank_filter_and_sort_are_independent(library_ui):
    project = storage.create_project("Rank")
    rows = [
        ("W1", "SJR Q1", 2022), ("W2", "SJR Q1", 2024), ("W3", "SJR Q2", 2025),
        ("W4", "SJR Q3", 2026), ("W5", "SJR Q4", 2022), ("W6", "", 2026),
    ]
    scout_store.save_kept("run", [
        {"openalex_id": iid, "title": f"Paper {iid}", "year": year, "tier_signals": [rank],
         "authors": "Giulia Romeo, Luca Conti, Maria Ricci", "cited_by_count": 1840}
        for iid, rank, year in rows
    ], dict.fromkeys(iid for iid, _, _ in rows))
    storage.assign_papers_to_project([iid for iid, _, _ in rows], project["id"])
    at = _open()
    assert sum(button.key == "ls_project_save_new" for button in at.button) == 1
    assert all(button.key != "ls_project_save_new_card" for button in at.button)
    at.button(key=f"ls_open_project_{project['id']}").click().run()

    def displayed():
        return [widget.key.removeprefix("ls_pick_") for widget in at.checkbox
                if widget.key.startswith("ls_pick_")]

    assert len(at.selectbox(key="ls_order").options) == 4
    assert len(at.selectbox(key="ls_rank").options) == 5
    for key in ("ls_rank", "ls_order"):
        proto = at.selectbox(key=key).proto
        assert not proto.accept_new_options
        assert proto.DESCRIPTOR.fields_by_name["filter_mode"].enum_type.values_by_number[
            proto.filter_mode].name == "FILTER_MODE_NONE"
    at.selectbox(key="ls_rank").select("Q1").run()
    at.selectbox(key="ls_order").select("year").run()
    assert displayed() == ["W2", "W1"]
    assert any("Romeo et al." in el.proto.body and "1,840 citations" in el.proto.body
               and '>SJR Q1</span>' in el.proto.body and "B1: Find and select papers" in el.proto.body
               for el in at.get("html"))
    for option, ids in (("Q2", ["W3"]), ("q34", ["W4", "W5"]), ("unranked", ["W6"])):
        at.selectbox(key="ls_rank").select(option).run()
        assert displayed() == ids
        assert at.selectbox(key="ls_order").value == "year"
    at.selectbox(key="ls_rank").select("all").run()
    at.selectbox(key="ls_order").select("sjr").run()
    assert set(displayed()[:2]) == {"W1", "W2"}
    assert displayed()[2:] == ["W3", "W4", "W5", "W6"]
    assert not at.exception


@pytest.mark.parametrize("language", LANG_NAMES)
def test_library_dashboard_actions_and_unsorted_row(library_ui, language):
    first = storage.create_project("First")
    second = storage.create_project("Second")
    iid = storage.save_library_paper("Waiting paper")["item_id"]
    at = _open(language)
    labels = V2_TEXT[language]

    def primary_actions():
        return [b.key for b in at.button if b.proto.type == "primary"
                and b.key not in ("next_step_btn", "stepper_scout_library")]

    assert primary_actions() == ["ls_classify_now"]
    at.button(key="ls_classify_now").click().run()
    assert at.button(key=f"ls_details_{iid}").label == labels["ls_move_to_project"]
    assert [b.key for b in at.button if b.key in ("next_step_btn", "ls_read_ready")] == ["next_step_btn"]
    at.button(key=f"ls_details_{iid}").click().run()
    assert at.selectbox(key=f"ls_edit_project_{iid}").value is None
    storage.assign_papers_to_project([iid], second["id"])
    at.button(key="ls_back_projects").click().run()
    assert primary_actions() == [f"ls_open_project_{first['id']}"]


def test_library_help_filters_and_add_menu(library_ui):
    project = storage.create_project("Reading")
    iid = storage.save_library_paper("Uploaded paper")["item_id"]
    storage.assign_papers_to_project([iid], project["id"])
    at = _open()

    header = at.get_by_key("page_head_tools")
    assert header.get_by_key("help_page_scout_library").proto.popover.label == "?"
    assert header.button(key="stepper_scout_library")
    add = at.get_by_key("ls_add_papers")
    assert add.proto.popover.label == "Add papers"
    assert [b.label for b in add.button] == ["Upload PDF", "Import from Zotero"]
    at.button(key="ls_add_upload_pdf").click().run()
    at.file_uploader(key=f"ls_file_{iid}_new").upload("article.pdf", PDF, "application/pdf").run()
    assert storage.list_library_papers(project_id=project["id"])[0]["has_pdf"]

    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert {f.key for f in at.get_by_key("ls_more_filters").selectbox} == {
        "ls_read", "ls_source", "ls_rank", "ls_order",
    }
    at.button(key="pf_zi_btn").click().run()
    assert not at.exception
    assert at.button(key="pf_zi_connect").label == V2_TEXT[EN]["pf_zi_connect"]

    scout = _open(page="scout")
    assert not any(b.key == "pf_zi_btn" for b in scout.button)


def test_library_i18n_create_project_assign_unsorted_and_move_between_projects(library_ui):
    first = storage.save_library_paper("First paper")["item_id"]
    second = storage.save_library_paper("Second paper")["item_id"]
    at = _open()
    _kpis(at, (0, 2, 2, 0))
    at.text_input(key="ls_project_name_new").set_value("Dissertation")
    at.button(key="ls_project_save_new").click().run()
    project, = storage.list_projects()
    assert project["name"] == "Dissertation"
    assert (library_ui / project["folder_name"]).is_dir()
    _kpis(at, (1, 2, 2, 0))

    assert "2 unsorted papers" in " ".join(element.value for element in at.markdown)
    at.button(key="ls_classify_now").click().run()
    assert at.session_state["ls_scope"] == "inbox"
    at.checkbox(key=f"ls_pick_{first}").check().run()
    assert not at.checkbox(key=f"ls_pick_{second}").value
    at.checkbox(key="ls_select_all").check().run()
    assert all(at.checkbox(key=f"ls_pick_{pid}").value for pid in (first, second))
    at.button(key="ls_clear_selection").click().run()
    assert not any(at.checkbox(key=f"ls_pick_{pid}").value for pid in (first, second))
    at.checkbox(key="ls_select_all").check().run()
    at.selectbox(key="ls_destination").select(project["id"]).run()
    at.button(key="ls_assign").click().run()
    assert not at.exception
    assert _rows(at) == set()
    assert {p["item_id"] for p in storage.list_library_papers(project["id"])} == {first, second}
    at.button(key="ls_back_projects").click().run()
    _kpis(at, (1, 0, 2, 0))

    other = storage.create_project("Reading list")
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert _rows(at) == {first, second}
    at.checkbox(key=f"ls_pick_{first}").check().run()
    at.selectbox(key="ls_destination").select(other["id"]).run()
    at.button(key="ls_assign").click().run()
    assert _rows(at) == {second}
    assert storage.list_library_papers(other["id"])[0]["item_id"] == first


def test_pdf_filters_status_and_deletion(library_ui):
    project = storage.create_project("PDF test")
    ready = storage.save_library_paper("Ready paper")["item_id"]
    missing = storage.save_library_paper("Missing paper")["item_id"]
    storage.assign_papers_to_project([ready, missing], project["id"])
    path = storage.attach_pdf(ready, PDF)
    at = _open()
    _kpis(at, (1, 0, 1, 1))

    at.button(key="ls_kpi_missing_pdf_count").click().run()
    assert _rows(at) == {missing}
    at.selectbox(key="ls_pdf").select("all").run()
    assert _rows(at) == {ready, missing}
    at.selectbox(key="ls_pdf").select("has_pdf").run()
    assert _rows(at) == {ready}
    at.selectbox(key="ls_read").select("skimmed").run()
    assert _rows(at) == set()

    at.button(key="ls_back_projects").click().run()
    at.button(key="ls_kpi_ready_to_read_count").click().run()
    assert _rows(at) == {ready}
    at._page_hash = calc_hash("settings")
    at.run()
    at._page_hash = calc_hash("scout-library")
    at.run()
    assert at.selectbox(key="ls_pdf").value == "has_pdf"
    assert _rows(at) == {ready}
    at.button(key=f"ls_details_{ready}").click().run()
    at.segmented_control(key=f"ls_edit_status_{ready}").set_value("skimmed")
    at.button(key=f"ls_save_note_{ready}").click().run()
    assert storage.list_library_papers(read_status="skimmed")[0]["item_id"] == ready
    at.segmented_control(key=f"ls_edit_status_{ready}").set_value("read")
    at.button(key=f"ls_save_note_{ready}").click().run()
    assert _rows(at) == set()
    at.session_state["ls_detail_id"] = None
    at.selectbox(key="ls_read").select("read").run()
    assert _rows(at) == {ready}

    at.button(key=f"ls_confirm_paper_{ready}").click().run()
    assert not at.exception
    assert _rows(at) == set()
    assert [p["item_id"] for p in storage.list_library_papers()] == [missing]
    assert not path.exists()
    assert (library_ui / "_Trash" / path.name).read_bytes() == PDF
    at.button(key="ls_back_projects").click().run()
    _kpis(at, (1, 0, 1, 0))


def test_upload_duplicate_missing_file_and_project_deletion(library_ui):
    project = storage.create_project("PDF project")
    first = storage.save_library_paper("First PDF", year=2025)["item_id"]
    second = storage.save_library_paper("Second PDF")["item_id"]
    storage.assign_papers_to_project([first, second], project["id"])
    at = _open()
    at.button(key=f"ls_open_project_{project['id']}").click().run()

    at.button(key=f"ls_details_{first}").click().run()
    at.file_uploader(key=f"ls_file_{first}_new").upload("original.pdf", PDF, "application/pdf").run()
    path = next(library_ui.rglob("*.pdf"))
    assert path.name == "2025_NA_First_PDF.pdf"
    assert path.name in [caption.value for caption in at.caption]

    at.button(key=f"ls_details_{second}").click().run()
    at.file_uploader(key=f"ls_file_{second}_new").upload("copy.pdf", PDF, "application/pdf").run()
    assert any("SHA-256" in warning.value for warning in at.warning)
    path.unlink()
    at.button(key=f"ls_details_{first}").click().run()
    assert any(caption.value == "PDF file missing." for caption in at.caption)
    uploader, = at.file_uploader
    uploader.upload("replacement.pdf", PDF, "application/pdf").run()
    assert path.is_file()
    at.session_state["ls_detail_id"] = None
    at.run()

    at.text_input(key=f"ls_project_name_{project['id']}").set_value("Renamed")
    at.button(key=f"ls_project_save_{project['id']}").click().run()
    assert storage.list_projects()[0]["folder_name"] == project["folder_name"]
    at.button(key=f"ls_confirm_project_{project['id']}").click().run()
    assert not at.exception
    assert at.session_state["ls_scope"] == "inbox"
    assert path.is_file()
    assert {p["item_id"] for p in storage.list_library_papers(inbox_only=True)} == {first, second}
    at.button(key="ls_back_projects").click().run()
    _kpis(at, (0, 2, 1, 1))


def test_selection_toolbar_and_snowball_transfer(library_ui):
    project = storage.create_project("Snowball project")
    ids = [storage.save_library_paper(f"Paper {n}")["item_id"] for n in range(6)]
    storage.assign_papers_to_project(ids, project["id"])
    at = _open()

    inbox = storage.save_library_paper("Inbox paper")["item_id"]
    at.run()
    for button_key in ("ls_kpi_project_count", "ls_classify_now"):
        at.button(key=button_key).click().run()
        assert not [button for button in at.button if button.key and button.key.startswith("ls_open_folder_")]
        assert not any(widget.key == f"ls_project_name_{project['id']}" for widget in at.text_input)
        assert not any(button.key == f"ls_confirm_project_{project['id']}" for button in at.button)
        at.checkbox(key=f"ls_pick_{inbox}").check().run()
        assert not any(button.key == "ls_sb_transfer" for button in at.button)
        at.button(key="ls_back_projects").click().run()

    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert not any(button.key == "ls_assign" for button in at.button)
    at.checkbox(key="ls_select_all").check().run()
    transfer = at.button(key="ls_sb_transfer")
    assert transfer.proto.disabled
    assert transfer.proto.help == "Select up to 5 seed papers."
    at.checkbox(key=f"ls_pick_{ids[-1]}").uncheck().run()
    assert not at.checkbox(key="ls_select_all").value
    at.button(key="ls_sb_transfer").click().run()
    assert not at.exception
    assert set(_seed_picker(at, project['id']).value) == set(ids[:5])
    assert at.session_state["ls_tabs"] == V2_TEXT[EN]["ls_snowball_tab"]
    at.button(key="ls_clear_selection").click().run()
    assert not any(button.key == "ls_assign" for button in at.button)


def _pdf_bytes(text):
    import pymupdf

    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), text)
        return pdf.tobytes()


def test_dialog_oa_note_reader_and_snowball_handoffs(library_ui, monkeypatch):
    from core import discovery
    from ui.v2 import page_reader

    project = storage.create_project("Thesis")
    ordinary = storage.save_library_paper("Ordinary", year=2023)["item_id"]
    missing = storage.save_library_paper("Alternative seed", doi="10.1234/alternative")["item_id"]
    storage.assign_papers_to_project([ordinary, missing], project["id"])
    storage.attach_pdf(ordinary, _pdf_bytes("An ordinary paper."))
    scout_store.save_kept("fixture", [
        {"openalex_id": "W42", "title": "Key paper", "year": 2025, "journal": "MIS Quarterly",
         "doi": "10.1234/key", "oa_pdf_url": "https://example.org/open.pdf"},
    ], {"W42": {}})
    scout_store.set_pref("library_proxy", "https://proxy.example/login?url=")
    monkeypatch.setattr(page_reader, "_oa_locations", lambda paper: [])

    def fake_download(metadata, folder, *, allow_paid):
        assert metadata["oa_pdf_url"] == "https://example.org/open.pdf"
        assert allow_paid is False
        path = Path(folder) / "oa.pdf"
        path.write_bytes(_pdf_bytes("A useful method for the thesis."))
        return {"ok": True, "path": path}

    monkeypatch.setattr(discovery, "download_pdf", fake_download)
    at = _open()
    at.button(key="ls_classify_now").click().run()
    at.button(key="ls_title_W42").click().run()
    assert at.button(key="ls_fetch_oa_W42").proto.disabled
    assert any("https://proxy.example/login?url=https://doi.org/10.1234/key" == link.proto.url
               for link in at.get("link_button"))
    at.selectbox(key="ls_edit_project_W42").select(project["id"])
    at.toggle(key="ls_edit_star_W42").set_value(True)
    at.segmented_control(key="ls_edit_status_W42").set_value("skimmed")
    at.text_area(key="ls_edit_note_W42").set_value("Useful methodology")
    at.button(key="ls_save_note_W42").click().run()
    assert not at.exception
    stored = scout_store.get_item("W42")
    assert stored["project_note"] == "Useful methodology"
    assert (stored["starred"], stored["read_status"], stored["project_id"]) == (1, "skimmed", project["id"])

    at.button(key="ls_fetch_oa_W42").click().run()
    managed = Path(scout_store.get_item("W42")["pdf_path"])
    assert managed.parent == library_ui / project["folder_name"]
    assert managed.name == "2025_MISQ_Key_paper.pdf"
    assert managed.is_file()
    at.button(key="ls_dialog_reader_W42").click().run()
    assert not at.exception
    assert at.selectbox(key="rd_pick").value == "W42"
    assert at.session_state["rd_library_project"] == project["id"]
    assert at.toggle(key="rd_star_W42").value is True
    assert at.segmented_control(key="rd_status_W42").value == "skimmed"
    assert "A useful method for the thesis." in db.get_page_text("Paper_2025", 1)

    at._page_hash = calc_hash("reader")
    at.toggle(key="rd_star_W42").set_value(False).run()
    at.segmented_control(key="rd_status_W42").set_value("read").run()
    at._page_hash = calc_hash("scout-library")
    at.run()
    at.button(key="ls_back_projects").click().run()
    assert any("PDF: 2/3 · ⭐ Key: 0 · Read: 1" in c.value for c in at.caption)
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert any("Useful methodology" == c.value for c in at.caption)
    at.button(key="ls_star_W42").click().run()
    at.checkbox(key="ls_key_only").check().run()
    assert _rows(at) == {"W42"}
    at.checkbox(key="ls_key_only").uncheck().run()

    at.button(key="ls_title_W42").click().run()
    at.segmented_control(key="ls_edit_status_W42").set_value("skimmed")
    at.button(key="ls_save_note_W42").click().run()
    at.button(key=f"ls_title_{missing}").click().run()
    at.button(key=f"ls_fallback_snowball_{missing}").click().run()
    assert not at.exception
    assert not any(button.key == f"ls_save_note_{missing}" for button in at.button)
    assert at.session_state["ls_tabs"] == V2_TEXT[EN]["ls_snowball_tab"]
    assert _seed_picker(at, project['id']).value == [missing]
    at.button(key="ls_reader_W42").click().run()
    assert at.selectbox(key="rd_pick").value == "W42"


def test_inbox_dialog_can_seed_snowball_without_a_project(library_ui):
    iid = storage.save_library_paper("Inbox seed", doi="10.1000/inbox")["item_id"]
    at = _open()
    at.button(key="ls_classify_now").click().run()
    at.button(key=f"ls_details_{iid}").click().run()
    at.button(key=f"ls_fallback_snowball_{iid}").click().run()
    assert not at.exception
    assert _seed_picker(at, "inbox").value == [iid]
    assert at.session_state["ls_tabs"] == V2_TEXT[EN]["ls_snowball_tab"]


def test_citation_explorer_project_filters_and_paper_actions(library_ui, monkeypatch):
    from datetime import date
    from unittest.mock import Mock

    from core import openalex
    from ui.v2 import page_scout

    no_ai = Mock(side_effect=AssertionError("The Explorer must not call the LLM"))
    monkeypatch.setattr(page_scout, "_ask_safe", no_ai)
    project = storage.create_project("Original project")
    target = storage.create_project("Target project")
    original_seed = storage.save_library_paper("Original seed", doi="10.1000/original")
    seeds = [storage.save_library_paper(f"Target seed {i}", doi=f"10.1000/target{i}") for i in (1, 2)]
    storage.assign_papers_to_project([original_seed["item_id"]], project["id"])
    seed_ids = [seed["item_id"] for seed in seeds]
    storage.assign_papers_to_project(seed_ids, target["id"])
    year = date.today().year
    core = dict(openalex_id="W400", title="Core study", doi="10.1000/core", year=year,
                cited_by_count=31, direction="backward", journal="Research", authors="Alex Lee",
                is_oa=True, oa_pdf_url="https://example.org/core.pdf", abstract="Original abstract text.")
    old = dict(core, openalex_id="W401", title="Older study", doi=None, year=year - 3)
    closed = dict(core, openalex_id="W402", title="Closed study", doi=None, is_oa=False, oa_pdf_url="")
    monkeypatch.setattr(openalex, "Client", lambda _: object())
    lookup = Mock(side_effect=[
        dict(seed=dict(core, openalex_id="W100", doi=seeds[0]["doi"]), candidates=[core, old, closed]),
        dict(seed=dict(core, openalex_id="W200", doi=seeds[1]["doi"]), candidates=[core]),
    ])
    monkeypatch.setattr(openalex, "snowball", lookup)

    def rows():
        return [b for b in at.button if b.key.startswith("ls_sb_open_")]

    at = _open()
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert not any(box.key.startswith("ls_sb_project_") for box in at.selectbox)
    assert "Original seed" in _seed_picker(at, project['id']).options[0]
    at.session_state["ls_scope"] = target["id"]
    at.run()
    picker = _seed_picker(at, target['id'])
    assert all(option.startswith("Target seed") for option in picker.options)
    picker.set_value(seed_ids).run()
    at.button(key="ls_sb_run").click().run()
    assert not at.exception
    assert lookup.call_count == 2
    assert len(rows()) == 3
    at.checkbox(key="ls_sb_oa_only").check().run()
    assert len(rows()) == 2
    at.checkbox(key="ls_sb_recent_only").check().run()
    assert len(rows()) == 1
    at.checkbox(key="ls_sb_recent_only").uncheck().run()
    at.checkbox(key="ls_sb_overlap_only").check().run()
    assert len(rows()) == 1
    row_key = rows()[0].key
    at.button(key=row_key).click().run()
    assert not at.exception
    assert any(m.value == core["abstract"] for m in at.markdown)
    at.button(key="ls_sb_discard").click().run()
    assert at.button(key=row_key).label.startswith("× Core study")
    at.button(key=row_key).click().run()
    assert at.button(key="ls_sb_discard").label == "Undo discard"
    at.button(key="ls_sb_discard").click().run()
    assert at.button(key=row_key).label.startswith("Core study")
    before = storage.get_library_kpis()
    at.button(key=row_key).click().run()
    at.button(key="ls_sb_save").click().run()
    assert not at.exception
    assert at.button(key=row_key).label.startswith("✓ Core study")
    assert storage.get_library_kpis()["missing_pdf_count"] == before["missing_pdf_count"] + 1
    saved, = storage.list_library_papers(project_id=target["id"], source_type="snowball")
    assert saved["item_id"] == "W400"
    assert saved["authors"] == "Alex Lee"
    at.button(key=row_key).click().run()
    at.button(key="ls_sb_unkeep").click().run()
    assert not at.exception
    assert at.button(key=row_key).label.startswith("Core study")
    assert storage.get_library_kpis() == before
    assert lookup.call_count == 2
    at.session_state["ls_tabs"] = V2_TEXT[EN]["ls_snowball_tab"]
    at.run()
    for language in LANG_NAMES:
        at.session_state["v2_lang"] = language
        at.run()
        assert not at.exception
        assert at.session_state["ls_tabs"] == V2_TEXT[language]["ls_snowball_tab"]
        assert at.button(key=row_key).label.startswith("Core study")
    no_ai.assert_not_called()

def test_snowball_paginates_845_results_and_supports_inline_actions(library_ui):
    from core import library_snowball

    project = storage.create_project("Pagination project")
    seed = storage.save_library_paper("Topic seed paper", doi="10.1000/seed", year=2020, authors="Ana Kim")
    seed_id = seed["item_id"]
    storage.assign_papers_to_project([seed_id], project["id"])
    at = _open()
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    _seed_picker(at, project['id']).set_value([seed_id]).run()
    assert _seed_picker(at, project['id']).options == ["Kim (2020)"]
    papers = [
        dict(openalex_id=f"W{i + 100}", doi=f"10.1000/paper{i}", title=f"Topic paper {i}",
             year=2024, cited_by_count=40558 - i, direction="backward", journal="Journal", is_oa=i < 23)
        for i in range(845)
    ]
    key = (project["id"], (seed_id,), "both")
    at.session_state["ls_snowball_cache"] = {
        key: dict(library_snowball.group_candidates([seed], [(seed_id, papers)]), skipped=[], seed_count=5)
    }

    def rows():
        assert not at.exception
        return [button for button in at.button if button.key.startswith("ls_sb_open_")]

    at.run()
    first = rows()[0]
    assert len(rows()) == 20
    assert any("Links 1/1" in c.value for c in at.caption)
    assert any("40,558" in m.value for m in at.markdown)
    assert any("Showing 1–20 / 845 papers" == c.value for c in at.caption)
    at.button(key="ls_sb_next").click().run()
    assert len(rows()) == 20
    assert any("Showing 21–40 / 845 papers" == c.value for c in at.caption)
    at.button(key="ls_sb_run").click().run()
    assert rows()[0].key == first.key
    at.button(key="ls_sb_next").click().run()
    at.checkbox(key="ls_sb_oa_only").check().run()
    assert rows()[0].key == first.key
    assert any("Showing 1–20 / 23 papers" == c.value for c in at.caption)
    at.button(key="ls_sb_next").click().run()
    assert len(rows()) == 3
    assert at.button(key="ls_sb_next").disabled
    row = rows()[0].key.removeprefix("ls_sb_open_")
    at.button(key=f"ls_sb_discard_{row}").click().run()
    assert rows()[0].label.startswith("× ")
    at.button(key=f"ls_sb_discard_{row}").click().run()
    assert not rows()[0].label.startswith("× ")
    at.button(key=f"ls_sb_save_{row}").click().run()
    assert at.button(key=f"ls_sb_save_{row}").disabled
    assert rows()[0].label.startswith("✓ ")
    assert len(storage.list_library_papers(project_id=project["id"], source_type="snowball")) == 1


@pytest.mark.parametrize("language", LANG_NAMES)
def test_refused_oa_download_warns_without_crash(library_ui, monkeypatch, language):    # FB-138
    from core import discovery
    from ui.v2 import page_reader

    project = storage.create_project("Thesis")
    scout_store.save_kept("fixture", [
        {"openalex_id": "W43", "title": "Refused paper", "year": 2025, "journal": "MIS Quarterly",
         "doi": "10.1234/refused", "oa_pdf_url": "https://example.org/refused.pdf"},
    ], {"W43": {}})
    storage.assign_papers_to_project(["W43"], project["id"])
    monkeypatch.setattr(page_reader, "_oa_locations", lambda paper: [])
    monkeypatch.setattr(discovery, "download_pdf", lambda *args, **kwargs: {"ok": False, "error": "HTTP 403"})
    at = _open(language)
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    at.button(key="ls_title_W43").click().run()
    at.button(key="ls_fetch_oa_W43").click().run()
    assert not at.exception
    labels = V2_TEXT[language]
    assert labels["rd_blocked"] in [w.value for w in at.warning]
    assert labels["rd_blocked_help"].format(error="HTTP 403") in [c.value for c in at.caption]
    assert scout_store.get_item("W43")["pdf_path"] in (None, "")
