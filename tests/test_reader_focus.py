"""FB-165: the Reader expand button and sending the PDF only once."""

import json
import re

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
    assert not at.toggle(key=f"rd_pdf_panel_{iid}").value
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
