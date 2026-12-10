"""Phase 3c (docs/archive/ui_spark_sync.md): Reader look. The PDF component is checked in a real browser."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core import library_storage as library
from core import reader_matrix_store as mstore
from core import scout_store as store
from test_reader_matrix_store import _make_pdf_bytes, matrix_env  # noqa: F401
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "components" / "pdf_annotator" / "frontend"


def _reader(pdf_bytes=None, fields=None, **state):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    project = library.create_project("Chapter 2")
    paper = library.save_library_paper("Algorithm aversion", year=2021, journal="Management Science",
                                       authors="A. Smith")
    library.assign_papers_to_project([paper["item_id"]], project["id"])
    library.attach_pdf(paper["item_id"], pdf_bytes or _make_pdf_bytes())
    if fields:
        store.save_reader(paper["item_id"], fields)
    mstore.create_matrix_table(project["id"], "Table 1", [{"name": "Theory"}])
    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=30)
    at.session_state["v2_lang"] = EN
    for key, value in state.items():
        at.session_state[key] = value
    at._page_hash = calc_hash("reader")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert store.get_item(paper["item_id"])
    return at, paper["item_id"]


def test_less_used_controls_sit_in_one_menu(matrix_env):                        # FB-135
    at, iid = _reader()
    more = at.get_by_key(f"rd_more_{iid}")
    assert more.segmented_control[0].key == f"rd_status_{iid}"
    assert more.toggle[0].key == f"rd_star_{iid}"
    assert more.text_area[0].key == f"rd_note_{iid}"
    assert [b.key for b in more.button] == [f"rd_note_save_{iid}"]


def test_synthesis_table_keeps_number_before_title(matrix_env):                 # FB-149
    at, _ = _reader(rm_top_tab="matrix")
    table = at.get("dataframe")[0]
    columns = json.loads(table.proto.columns)
    assert columns["f_stt"]["pinned"] and columns["f_title"]["pinned"]
    assert list(columns).index("f_stt") < list(columns).index("f_title")


@pytest.mark.parametrize("language", LANG_NAMES)
def test_no_internal_name_and_no_missing_button_in_hints(language):             # FB-149
    text = V2_TEXT[language]
    assert "C2" not in text["rm_col_legend_caption"]
    for key in ("rd_zoom_in", "rd_zoom_out", "rd_fit_width", "rd_thumbnails", "rd_evidence_cards"):
        assert text[key] and "?" not in text[key]
    assert V2_TEXT[language]["rd_read"].split(" ", 1)[1] not in text["next_step_empty_reader"]


def test_page_buttons_are_below_the_page_too():                                 # FB-135
    html = (FRONT / "index.html").read_text(encoding="utf-8")
    js = (FRONT / "reader.js").read_text(encoding="utf-8")
    assert html.count("data-previous") == 2 and html.count("data-next") == 2
    assert html.index("data-sheet") < html.rindex("data-previous")
    assert 'querySelectorAll("[data-previous]")' in js and 'querySelectorAll("[data-next]")' in js


def test_team_dialog_has_one_close_control_and_theme_colours():                 # FB-146, FB-153
    css = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
    assert '[role="dialog"]:has(.st-key-rm_team_hide) button[aria-label="Close"]' in css
    page = (ROOT / "ui" / "v2" / "page_reader.py").read_text(encoding="utf-8")
    assert "#BFE6F2" not in page and "var(--rez-chat-canvas)" in page


def test_reader_team_headings_use_reader_duties():                              # FB-154
    page = (ROOT / "ui" / "v2" / "page_reader.py").read_text(encoding="utf-8")
    assert 'for who in ("alvin", "mimi", "leo", "bella")' in page


@pytest.fixture
def scroll_reader(matrix_env):
    import pymupdf

    with pymupdf.open() as doc:
        for page in range(1, 46):
            doc.new_page().insert_text((72, 72), f"Evidence on page {page}.")
        return _reader(doc.tobytes(), [{
            "field": "hypothesis", "idx": 0, "text": "Evidence on page 40.",
            "quote": "Evidence on page 40.", "page": 40, "verify": "verified",
        }])


def test_pdf_scroll_component_receives_all_page_sizes_and_bounded_window(scroll_reader):
    at, _ = scroll_reader
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert len(payload["page_ratios"]) == 45
    assert payload["page_radius"] == 3


def test_pdf_scroll_page_box_requests_target_page(scroll_reader):
    at, iid = scroll_reader
    at.number_input(key=f"rd_pg_{iid}").set_value(30).run()
    assert not at.exception
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["initial_page"] == at.number_input(key=f"rd_pg_{iid}").value == 30
    assert payload["focus_request"]["page_num"] == 30


def test_pdf_scroll_verified_badge_requests_page_and_quote(scroll_reader):
    at, iid = scroll_reader
    badge = at.button(key=f"rd_field_jump_{iid}_hypothesis_0")
    assert badge.label.startswith("H1") and "Verified p.40" in badge.label
    badge.click().run()
    assert not at.exception
    [component] = at.get("bidi_component")
    focus = json.loads(component.proto.json)["focus_request"]
    assert (focus["page_num"], focus["quote_text"]) == (40, "Evidence on page 40.")


def test_pdf_scroll_search_result_jumps_to_matching_page(scroll_reader):
    at, iid = scroll_reader
    at.text_input(key=f"rd_search_{iid}").set_value("Evidence on page 45.").run()
    at.button(key=f"rd_hit_{iid}_45").click().run()
    assert not at.exception
    assert at.number_input(key=f"rd_pg_{iid}").value == 45
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["focus_request"]["quote_text"] == "Evidence on page 45."


def test_pdf_toolbar_zoom_steps_and_persists_on_rerun(scroll_reader):
    at, iid = scroll_reader
    at.button(key=f"rd_zoom_in_{iid}").click().run()
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["zoom_percent"] == 110 and not payload["fit_width"]
    at.run()
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["zoom_percent"] == 110
    at.button(key=f"rd_zoom_out_{iid}").click().run()
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["zoom_percent"] == 100


def test_pdf_toolbar_fit_width_restores_manual_zoom(scroll_reader):
    at, iid = scroll_reader
    at.button(key=f"rd_zoom_in_{iid}").click().run()
    fit = f"rd_fit_width_{iid}"
    at.toggle(key=fit).set_value(True).run()
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["fit_width"]
    at.toggle(key=fit).set_value(False).run()
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["zoom_percent"] == 110 and not payload["fit_width"]


def test_pdf_thumbnail_jump_updates_page_box(scroll_reader):
    at, iid = scroll_reader
    at.toggle(key="reader_focus_pin").set_value(False).run()
    [project] = library.list_projects()
    component_key = f"rm_pdf_annotator_{project['id']}_{iid}"
    at.toggle(key=f"rd_pdf_panel_{iid}").set_value(True).run()
    at.session_state[component_key] = {"panel_tab": "thumbnails"}
    at.run()
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["panel_tab"] == "thumbnails"
    # AppTest does not execute CCv2 JavaScript. Supply the state a thumbnail click emits.
    at.session_state[component_key] = {
        "panel_tab": "thumbnails",
        "visible_page": {"page_num": 28, "event_id": "thumbnail-28"},
    }
    at.run()
    assert not at.exception
    assert at.number_input(key=f"rd_pg_{iid}").value == 28
    assert at.toggle(key=f"rd_pdf_panel_{iid}").value


def test_pdf_toolbar_settings_are_per_paper(scroll_reader):
    at, iid = scroll_reader
    at.toggle(key="reader_focus_pin").set_value(False).run()
    [project] = library.list_projects()
    other = library.save_library_paper("Other paper")["item_id"]
    library.assign_papers_to_project([other], project["id"])
    library.attach_pdf(other, _make_pdf_bytes("A different PDF."))
    at.button(key=f"rd_zoom_in_{iid}").click().run()
    at.toggle(key=f"rd_pdf_panel_{iid}").set_value(True).run()

    at.selectbox(key="rd_pick").set_value(other).run()
    assert not at.exception
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["zoom_percent"] == 100 and payload["fit_width"] and not payload["panel_open"]

    at.selectbox(key="rd_pick").set_value(iid).run()
    assert not at.exception
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["zoom_percent"] == 110 and not payload["fit_width"] and payload["panel_open"]

    at.toggle(key="reader_focus_pin").set_value(True).run()
    at.selectbox(key="rd_pick").set_value(other).run()
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["panel_open"]


@pytest.fixture
def bookmarked_reader(matrix_env):
    import pymupdf

    with pymupdf.open() as doc:
        for heading in ("Abstract", "1. Introduction", "1.1 Context", "References"):
            doc.new_page().insert_text((72, 120), heading)
        doc.set_toc([[1, "Abstract", 1], [1, "1. Introduction", 2],
                     [2, "1.1 Context", 3], [1, "References", 4]])
        return _reader(doc.tobytes())


def test_pdf_outline_is_default_and_previews_are_disabled(bookmarked_reader):
    at, iid = bookmarked_reader
    [component] = at.get("bidi_component")
    focus_payload = json.loads(component.proto.json)
    assert focus_payload["panel_open"] and focus_payload["panel_tab"] == "outline"
    at.toggle(key="reader_focus_pin").set_value(False).run()
    assert not at.toggle(key=f"rd_pdf_panel_{iid}").value  # closed by default: the PDF gets the width
    at.toggle(key=f"rd_pdf_panel_{iid}").set_value(True).run()
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["panel_open"] and payload["panel_tab"] == "outline"
    assert 'data-thumbnails role="tabpanel" hidden' in (FRONT / "index.html").read_text(encoding="utf-8")
    assert [(entry["level"], entry["title"], entry["page"]) for entry in payload["outline"]] == [
        (1, "Abstract", 1), (1, "1. Introduction", 2), (2, "1.1 Context", 3), (1, "References", 4),
    ]


def test_pdf_outline_jump_updates_page_box(bookmarked_reader):
    at, iid = bookmarked_reader
    [project] = library.list_projects()
    # Simulate the page-state event emitted by the CCv2 outline entry.
    at.session_state[f"rm_pdf_annotator_{project['id']}_{iid}"] = {
        "visible_page": {"page_num": 3, "event_id": "outline-context"},
    }
    at.run()
    assert not at.exception
    assert at.number_input(key=f"rd_pg_{iid}").value == 3
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["initial_page"] == 3 and payload["panel_tab"] == "outline"


def test_pdf_outline_reuses_saved_hypotheses(scroll_reader):
    at, _ = scroll_reader
    [component] = at.get("bidi_component")
    assert json.loads(component.proto.json)["outline"] == [
        {"level": 1, "title": "H1", "page": 40, "anchor": "Evidence on page 40."},
    ]


@pytest.mark.parametrize("language", LANG_NAMES)
def test_pdf_outline_missing_message(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    [component] = at.get("bidi_component")
    payload = json.loads(component.proto.json)
    assert payload["panel_tab"] == "outline" and not payload["outline"]
    message = payload["labels"]["no_outline"]
    assert message == V2_TEXT[language]["rd_no_outline"] and "?" not in message
