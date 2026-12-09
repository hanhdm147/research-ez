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


def _reader(**state):
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    project = library.create_project("Chapter 2")
    paper = library.save_library_paper("Algorithm aversion", year=2021, journal="Management Science",
                                       authors="A. Smith")
    library.assign_papers_to_project([paper["item_id"]], project["id"])
    library.attach_pdf(paper["item_id"], _make_pdf_bytes())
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
