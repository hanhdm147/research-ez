"""Batch 4, Library (L-01 .. L-09): AppTests of the Library page, in the three languages.

The page is run on its own (AppTest.from_function calling page_scout_library.render()) on a fresh database,
the same way tests/test_scout_library_ui.py isolates the database and the project folders.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import db, library_storage as storage, scout_store
from ui.v2 import common  # noqa: F401 - merges the batch 4 texts into V2_TEXT
from ui.v2.i18n import LANG_NAMES, V2_TEXT
from ui.v2.i18n_b4 import B4_TEXT

PDF = b"%PDF-1.7\nlibrary UI fixture\n%%EOF"


@pytest.fixture
def library_ui(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "library.db"))
    projects = tmp_path / "Projects"
    monkeypatch.setattr(storage, "_root", lambda base_dir: projects)
    return projects


def _library_script():
    from ui.v2 import page_scout_library

    page_scout_library.render()


def _open(language):
    at = AppTest.from_function(_library_script, default_timeout=30)
    at.session_state["v2_lang"] = language
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _rows(at):
    return {widget.key.removeprefix("ls_pick_") for widget in at.checkbox if widget.key.startswith("ls_pick_")}


def _chip_labels(at):
    # st.pills draws a leading emoji ("⭐ Key papers · 1") as the option's icon
    return [" ".join(filter(None, (option.content_icon, option.content)))
            for option in at.pills(key="ls_chip").proto.options]


def _project_with_papers():
    """Four papers: one with a PDF and a star, one with a PDF, two without a PDF."""
    project = storage.create_project("Thesis")
    ids = [storage.save_library_paper(title)["item_id"] for title in ("Alpha", "Beta", "Gamma", "Delta")]
    storage.assign_papers_to_project(ids, project["id"])
    storage.attach_pdf(ids[0], PDF)
    storage.attach_pdf(ids[1], PDF + b" ")
    storage.set_key_paper(ids[0], True)
    return project, ids


@pytest.mark.parametrize("language", LANG_NAMES)
def test_l09_empty_library_state(library_ui, language):
    at = _open(language)
    b4 = B4_TEXT[language]
    card = at.get_by_key("empty_ls_library")
    assert f"### 📚 {b4['b4_lib_empty_title']}" in [m.value for m in card.markdown]
    assert V2_TEXT[language]["ls_no_projects"] in [c.value for c in card.caption]
    first = card.get_by_key("ls_project_new_card").proto.popover
    assert first.label == b4["b4_create_first_project"] and first.type == "primary"
    assert card.button(key="pf_zi_btn")                                         # L-06 Zotero in the empty state
    assert card.button(key="ls_empty_go_scout").label == b4["b4_find_step1"]
    # nothing to add papers to yet: the header has no "+ Add papers", so Zotero is offered once
    assert not any(b.key == "ls_add_upload_pdf" for b in at.button)
    assert sum(b.key == "pf_zi_btn" for b in at.button) == 1
    assert not at.tabs
    assert not library_ui.exists()


@pytest.mark.parametrize("language", LANG_NAMES)
def test_l01_one_line_header(library_ui, language):
    project, _ = _project_with_papers()
    at = _open(language)
    b4 = B4_TEXT[language]
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "rez-crumb" not in html and "rez-title" not in html                  # no eyebrow, no big title
    assert f'<h1 class="rez-b7-title">{b4["b4_lib_title"]}</h1>' in html
    assert at.get_by_key("b7_workspace_steps").button(key="stepper_scout_library")  # the pill stepper stays
    head = at.get_by_key("b7_toolbar_library")
    picker = head.selectbox(key="ls_project_pick")
    assert picker.options[0] == b4["b4_all_projects"]
    assert picker.value == "dashboard"
    switch = head.segmented_control(key="ls_tabs")
    assert [o.content for o in switch.proto.options] == [b4["b4_papers"], b4["b4_expand_citations"]]
    assert head.get_by_key("ls_project_new").proto.popover.label == b4["b4_new_project"]
    add = head.get_by_key("ls_add_papers")
    assert add.proto.popover.label == b4["b4_add_papers"]
    assert [b.key for b in add.button] == ["ls_add_upload_pdf", "pf_zi_btn"]     # L-06 Zotero in "+ Add papers"
    assert add.button(key="ls_add_upload_pdf").label == b4["b4_upload_pdfs"]

    picker.select(project["id"]).run()
    assert not at.exception
    assert at.session_state["ls_scope"] == project["id"]
    assert at.get_by_key("b7_toolbar_library").get_by_key(f"ls_project_actions_{project['id']}")
    at.segmented_control(key="ls_tabs").set_value(V2_TEXT[language]["ls_snowball_tab"]).run()
    assert not at.exception
    assert at.button(key="ls_sb_run")                                           # the old "Expand citations" tab
    assert not _rows(at)
    at.segmented_control(key="ls_tabs").set_value(V2_TEXT[language]["ls_documents"]).run()
    assert len(_rows(at)) == 4
    at.selectbox(key="ls_project_pick").select("dashboard").run()
    assert at.button(key=f"ls_open_project_{project['id']}")


@pytest.mark.parametrize("language", LANG_NAMES)
def test_l02_l03_status_chips_and_filter_row(library_ui, language):
    project, ids = _project_with_papers()
    at = _open(language)
    b4 = B4_TEXT[language]
    assert not [b for b in at.button if b.key.startswith("ls_kpi_")]           # the four KPI tiles are gone
    assert _chip_labels(at) == [b4["b4_chip_all"], b4["b4_chip_has_pdf"].format(n=2),
                                b4["b4_chip_no_pdf"].format(n=2), b4["b4_chip_key"].format(n=1),
                                b4["b4_chip_unread"].format(n=4)]
    at.pills(key="ls_chip").set_value("missing_pdf").run()                      # from the overview: every paper
    assert at.session_state["ls_scope"] == "all"
    assert _rows(at) == set(ids[2:])

    at.selectbox(key="ls_project_pick").select(project["id"]).run()
    assert not any(box.key == "ls_pdf" for box in at.selectbox)                # the "PDF: All" selectbox is gone
    tray = at.get_by_key("ls_filter_tray")
    assert tray.text_input(key="ls_search")
    assert tray.pills(key="ls_chip")
    assert {f.key for f in tray.get_by_key("ls_more_filters").selectbox} == {"ls_read", "ls_source", "ls_rank",
                                                                              "ls_order"}
    expected = {"all": set(ids), "has_pdf": set(ids[:2]), "missing_pdf": set(ids[2:]), "key": {ids[0]},
                "unread": set(ids)}
    for chip, rows in expected.items():
        at.pills(key="ls_chip").set_value(chip).run()
        assert not at.exception
        assert _rows(at) == rows
        label = _chip_labels(at)[list(expected).index(chip)]
        assert chip == "all" or label.endswith(f" · {len(rows)}")              # the count matches the rows
    at.text_input(key="ls_search").set_value("Alpha").run()
    assert _rows(at) == {ids[0]}
    assert _chip_labels(at)[1] == b4["b4_chip_has_pdf"].format(n=1)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_l04_compact_rows(library_ui, language):
    project, ids = _project_with_papers()
    at = _open(language)
    b4 = B4_TEXT[language]
    at.selectbox(key="ls_project_pick").select(project["id"]).run()
    assert at.button(key=f"ls_reader_{ids[0]}").label == b4["b4_read_arrow"]
    assert at.button(key=f"ls_get_pdf_{ids[2]}").label == b4["b4_get_pdf"]
    assert at.button(key=f"ls_details_{ids[2]}").label == b4["b4_details"]
    for iid in ids:
        row = at.get_by_key(f"ls_row_{iid}")
        assert row.button(key=f"ls_title_{iid}")
        more = row.get_by_key(f"ls_delete_{iid}").proto.popover
        assert more.icon == ":material/more_horiz:" and more.help == b4["b4_row_more"]
    pills = [h.proto.body for h in at.get("html") if "rez-ls-pdf-pill" in h.proto.body]
    assert pills.count(f'<span class="rez-ls-pdf-pill is-ok">{b4["b4_pdf_ok"]}</span>') == 2
    assert pills.count(f'<span class="rez-ls-pdf-pill is-missing">{b4["b4_pdf_missing"]}</span>') == 2
    at.button(key=f"ls_confirm_paper_{ids[3]}").click().run()                  # Delete stays behind its confirm
    assert not at.exception
    assert _rows(at) == set(ids[:3])


def _refused_paper(monkeypatch, failure):
    from core import discovery
    from ui.v2 import page_reader

    project = storage.create_project("Thesis")
    scout_store.save_kept("fixture", [
        {"openalex_id": "W43", "title": "Refused paper", "year": 2025, "journal": "MIS Quarterly",
         "doi": "10.1234/refused", "oa_pdf_url": "https://example.org/refused.pdf"},
    ], {"W43": {}})
    storage.assign_papers_to_project(["W43"], project["id"])
    monkeypatch.setattr(page_reader, "_oa_locations", lambda paper: [])
    monkeypatch.setattr(discovery, "download_pdf", failure)
    return project


def _forbidden(*args, **kwargs):
    return {"ok": False, "error": "HTTP 403"}


def _timeout(*args, **kwargs):
    raise TimeoutError("timed out")


@pytest.mark.parametrize("failure", [_forbidden, _timeout], ids=["http_403", "timeout"])
@pytest.mark.parametrize("language", LANG_NAMES)
def test_l07_free_pdf_failure_is_shown_inline(library_ui, monkeypatch, language, failure):
    project = _refused_paper(monkeypatch, failure)
    b4 = B4_TEXT[language]
    at = _open(language)
    at.selectbox(key="ls_project_pick").select(project["id"]).run()
    at.button(key="ls_title_W43").click().run()
    at.button(key="ls_fetch_oa_W43").click().run()
    assert not at.exception
    assert b4["b4_free_pdf_failed"] in [w.value for w in at.warning]
    assert at.button(key="ls_oa_retry_W43").label == b4["b4_try_again"]
    uploader, = at.file_uploader
    assert uploader.proto.label == b4["b4_upload_pdf"]
    at.button(key="ls_oa_retry_W43").click().run()                             # Try again fails the same way
    assert not at.exception
    assert [w.value for w in at.warning].count(b4["b4_free_pdf_failed"]) == 1
    assert scout_store.get_item("W43")["pdf_path"] in (None, "")
    uploader, = at.file_uploader
    uploader.upload("article.pdf", PDF, "application/pdf").run()                # the upload still works
    assert not at.exception
    assert storage.list_library_papers(project_id=project["id"])[0]["has_pdf"]


def test_style_b4_library_section_uses_tokens_only():
    css = (Path(common.__file__).resolve().parent / "style_b4.css").read_text(encoding="utf-8")
    library = css.split("/* === page: library === */", 1)[1].split("/* === page:", 1)[0]
    for selector in (".st-key-ls_head", ".st-key-ls_filter_tray", '[class*="st-key-ls_row_"]',
                     ".rez-ls-pdf-pill", ".rez-ls-title"):
        assert selector in library
    assert "#" not in library.replace("#rez", "")                               # no new hex colours
