"""FB-165: the Reader expand button and sending the PDF only once."""

import json
import re
from pathlib import Path

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import library_storage as library
from ui.v2.i18n import LANG_NAMES, V2_TEXT
from ui.v2.style_v2 import CSS_FILE, reader_css


def _expanded_css(at):
    return any(".st-key-rd_head { display: none !important; }" in e.proto.body for e in at.get("html"))


def _pdf_payload(at):
    [component] = at.get("bidi_component")
    return json.loads(component.proto.json)


def test_reader_opens_with_sidebar_and_top_bar(matrix_env):
    at, iid = _reader()
    assert not _expanded_css(at)
    assert at.button(key="rd_expand").proto.icon == ":material/zoom_out_map:"
    assert at.button(key=f"rd_pdf_panel_{iid}_button").proto.type == "tertiary"
    assert not _pdf_payload(at)["panel_open"]


def test_expand_button_hides_and_restores_and_stays_in_session(matrix_env):
    at, _ = _reader()
    at.button(key="rd_expand").click().run()
    assert not at.exception
    assert _expanded_css(at)
    assert at.button(key="rd_expand").proto.icon == ":material/zoom_in_map:"
    at.run()
    assert _expanded_css(at)
    at.button(key="rd_expand").click().run()
    assert not _expanded_css(at)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_expand_texts_exist_in_every_language(language):
    for key in ("rd_expand", "rd_restore"):
        assert V2_TEXT[language][key] and "?" not in V2_TEXT[language][key]


def test_pdf_bytes_are_not_resent_once_the_browser_holds_them(matrix_env):
    at, iid = _reader()
    first = _pdf_payload(at)
    assert first["pdf_base64"] and first["pdf_id"]
    [project] = library.list_projects()
    key = f"rm_pdf_annotator_{project['id']}_{iid}"
    # AppTest does not execute CCv2 JavaScript. Supply the state the component reports.
    at.session_state[key] = {"pdf_cached": first["pdf_id"]}
    at.run()
    assert not at.exception
    second = _pdf_payload(at)
    assert second["pdf_base64"] == "" and second["pdf_id"] == first["pdf_id"]
    at.session_state[key] = {"pdf_cached": ""}
    at.run()
    assert _pdf_payload(at)["pdf_base64"] == first["pdf_base64"]


def test_reader_page_is_served_without_page_wide_has_rules(matrix_env):
    at, _ = _reader()
    styles = "".join(e.proto.body for e in at.get("html"))
    assert ".st-key-rd_read_workspace" in styles
    assert 'stMainBlockContainer"]:has(' not in styles
    assert not re.search(r'stLayoutWrapper"\]:has\((?!>)[^)]*rd_', styles)
    css = CSS_FILE.read_text(encoding="utf-8")
    trimmed = reader_css(css)
    assert 'stMainBlockContainer"]:has(' in css                      # other screens keep their rules
    assert trimmed.count("{") == trimmed.count("}")


@pytest.mark.parametrize("language", LANG_NAMES)
def test_reader_empty_project_create_button_and_template_cards(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    empty = library.create_project("New project")["id"]
    at.run()
    at.selectbox(key="rm_project_select").set_value(empty).run()
    assert not at.exception
    assert at.button(key="next_step_btn").proto.type == "secondary"
    create = at.button(key=f"rm_c2_go_matrix_{empty}")
    # batch 4 R-08: "+ Create note table" (the "+" is in the label, so the button has no icon)
    assert create.label == V2_TEXT[language]["b4_create_note_table"]
    assert create.proto.type == "primary"
    assert not create.proto.icon
    create.click().run()
    assert not at.exception
    assert at.segmented_control(key="rm_top_tab").value == "matrix"
    for template in ("tccm", "quant", "custom"):
        card = at.get_by_key(f"rm_template_{template}_{empty}")
        assert card.caption[0].value == V2_TEXT[language][f"rm_tpl_{template}_cols"]
        assert V2_TEXT[language][f"rm_tpl_{template}_title"] in card.markdown[0].value


def test_reader_next_step_tracks_selected_project_cells_and_read_papers(matrix_env):
    from core import reader_matrix_store as matrix, scout_store as store

    at, iid = _reader()
    original = at.selectbox(key="rm_project_select").value
    other = library.create_project("Unrelated project")["id"]
    other_paper = library.save_library_paper("Read in the other project")["item_id"]
    library.assign_papers_to_project([other_paper], other)
    store.set_item(other_paper, read_at="2026-12-10")
    at.run()
    assert at.button(key="next_step_btn").proto.type == "secondary"

    [table] = matrix.list_matrix_tables(original)
    tid = table["id"]
    [column] = matrix.get_matrix_table(tid)["columns"]
    matrix.upsert_matrix_cell(tid, column["id"], iid, "Review note")
    at.run()
    assert at.button(key="next_step_btn").proto.type == "primary"
    at.selectbox(key="rm_project_select").set_value(other).run()
    assert not at.exception
    assert at.button(key="next_step_btn").proto.type == "primary"


def test_reader_hides_empty_legacy_evidence_and_uses_theme_colors(matrix_env):
    from ui.v2 import page_reader

    at, iid = _reader()
    info = at.get_by_key(f"rd_more_{iid}")
    assert all(expander.key != f"rd_evidence_cards_{iid}" for expander in info.get("expander"))
    settings = at.get_by_key(f"rd_pdf_controls_{iid}")
    assert settings.button(key=f"rd_fit_width_{iid}_button").proto.help
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", Path(page_reader.__file__).read_text(encoding="utf-8"))
