"""Batch 4, Screen 3 Reader (R-00, R-01, R-02, R-04, R-07, R-08) and the shared C-number label (R-02 / M-08).

Every test runs in Vietnamese, English and Traditional Chinese."""

import json

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import library_storage as library
from core import reader_matrix_store as mstore
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT, VI, ZH

LANGUAGES = pytest.mark.parametrize("language", LANG_NAMES)


def _project(at):
    return at.selectbox(key="rm_project_select").value


def _two_columns(at):
    """The Reader's table with two named columns: Theory (C1) and Sample (C2)."""
    pid = _project(at)
    [table] = mstore.list_matrix_tables(pid)
    tid = table["id"]
    first = mstore.get_matrix_table(tid)["columns"][0]["id"]
    mstore.update_matrix_table(tid, "Table 1", [{"id": first, "name": "Theory"}, {"name": "Sample"}])
    at.run()
    return pid, tid, [c["id"] for c in mstore.get_matrix_table(tid)["columns"]]


def _styles(at):
    return "".join(element.proto.body for element in at.get("html"))


def test_column_label_is_the_same_helper_in_every_language():
    from ui.v2.i18n_b4 import B4_TEXT

    for language in (VI, EN, ZH):
        assert B4_TEXT[language]["b4_col_label"].format(n=3, name="Theory") == "C3 · Theory"
    from ui.v2.common import column_number

    columns = [{"id": 7, "col_order": 6}, {"id": 5, "col_order": 5}, {"id": 9, "col_order": 7}]
    assert [column_number(c, columns) for c in columns] == [2, 1, 3]
    assert column_number({"id": 1, "col_order": 5}) == 1          # fixed columns 1..4 are never numbered


@LANGUAGES
def test_r01_r02_r04_one_header_row_and_c_numbers(matrix_env, language):
    at, iid = _reader(v2_lang=language)
    pid, tid, (theory, sample) = _two_columns(at)
    text = V2_TEXT[language]
    assert not at.exception, [e.value for e in at.exception]
    head = at.get_by_key("rd_head_top")
    # R-01: the table picker is in the header, as "Table: name", never "(4+5)"
    picker = head.selectbox(key=f"rm_read_table_pick_{pid}")
    assert picker.options == [text["b4_table_label"].format(name="Table 1")]
    assert "(4+" not in picker.options[0]
    assert at.segmented_control(key="rm_top_tab").options == [text["b4_tab_read"],
                                                              text["b4_tab_notes"].format(n=1)]
    assert head.get_by_key(f"rd_more_{iid}") is not None                   # the ... menu moved to the header
    # R-02 / R-04: "Assigning to [C1 · Theory] Assign  0/2 columns"
    column = at.selectbox(key=f"rm_active_col_{tid}")
    assert column.label == text["b4_assigning_to"]
    assert [option.split(" ", 1)[1] for option in column.options] == ["C1 · Theory", "C2 · Sample"]
    assert at.button(key=f"rm_assign_{iid}").label == text["b4_assign"]
    progress = at.get_by_key(f"rd_columns_{iid}").proto.popover.label
    assert progress == text["b4_assign_progress"].format(x=0, n=2)
    mstore.upsert_matrix_cell(tid, sample, iid, "N/A")                    # N/A counts as done
    at.run()
    assert at.get_by_key(f"rd_columns_{iid}").proto.popover.label == text["b4_assign_progress"].format(x=1, n=2)
    # the component gets the same C-number labels
    data = json.loads(at.get("bidi_component")[0].proto.json)
    assert data["labels"]["column_label"] == text["b4_col_label"]


@LANGUAGES
def test_r03_r05_r06_component_texts_come_from_python(matrix_env, language):
    """The PDF component draws C-number tags, the text pager and the rail legend from these labels only."""
    at, _ = _reader(v2_lang=language)
    text = V2_TEXT[language]
    labels = json.loads(at.get("bidi_component")[0].proto.json)["labels"]
    assert labels["column_tag"] == text["b4_col_number"]
    assert labels["prev_page_text"] == text["b4_prev_page_text"]
    assert labels["next_page_text"] == text["b4_next_page_text"]
    assert labels["page_of"] == text["b4_page_of"]
    assert labels["map_with_quotes"] == text["b4_map_with_quotes"]


def test_r03_r05_r06_component_source():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "components/pdf_annotator/frontend"
    script = (root / "reader.js").read_text(encoding="utf-8")
    css = (root / "reader.css").read_text(encoding="utf-8")
    # R-06: no "empty" word per section; sections without quotes are greyed out; 232 px rail
    assert "labels.map_empty;" not in script and "is-empty" in script
    assert "flex: 0 0 232px;" in css
    # R-03: tags are placed in the right margin, never at the highlight's own x; the × shows on hover only
    assert "translateY(-92%)" not in css and "function placeTag" in script
    assert ".rezc-pdf-col-tag .rezc-pdf-mini-btn { display: none; }" in css
    # no language is hard-coded in the script for the new texts
    for word in ("Previous page", "Next page", "Trang", "Sections with quotes", "[C"):
        assert word not in script


def test_r04_english_singular_progress(matrix_env):
    at, iid = _reader(v2_lang=EN)
    assert at.get_by_key(f"rd_columns_{iid}").proto.popover.label == "0/1 column"


@LANGUAGES
def test_r00_reader_styles_replace_the_old_top_padding(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    styles = _styles(at)
    assert "padding-top:3rem" not in styles
    assert ".st-key-rd_head {\n  top: 3.75rem !important;" in styles
    assert 'stMainBlockContainer"]:has(' not in styles
    assert "calc(100dvh - 196px)" in styles                                # R-05: viewport-sized component


@LANGUAGES
def test_r07_notes_toolbar_menus_save_count_and_c_headers(matrix_env, language):
    at, iid = _reader(v2_lang=language)
    pid, tid, (theory, sample) = _two_columns(at)
    text = V2_TEXT[language]
    at.segmented_control(key="rm_top_tab").set_value("matrix").run()
    assert not at.exception, [e.value for e in at.exception]
    bar = at.get_by_key(f"rd_bar_matrix_{pid}")
    assert bar.toggle(key=f"rm_star_only_{pid}") is not None
    assert bar.text_input(key=f"rm_search_{pid}").placeholder == text["b4_search_table"]
    menu = at.get_by_key(f"rm_table_menu_{pid}")
    assert menu.proto.popover.label == text["b4_table_menu"]
    assert {b.key for b in menu.button} >= {f"rm_btn_new_{pid}", f"rm_btn_edit_{pid}", f"rm_btn_del_{pid}"}
    export = at.get_by_key(f"rm_export_menu_{pid}")
    assert export.proto.popover.label == text["b4_export_menu"]
    downloads = {element.proto.id for element in export.get("download_button")}
    assert len(downloads) >= 1
    assert at.button(key=f"rm_go_refine_{pid}").label == text["b4_go_refine"]
    save = at.button(key=f"rm_save_cells_{pid}_{tid}")
    assert save.label == text["b4_save_changes"].format(n=0) and save.disabled
    # R-02: notes-table headers carry the same C-numbers
    columns = json.loads(at.dataframe[0].proto.columns)
    assert columns[f"c_{theory}"]["label"] == "C1 · Theory"
    assert columns[f"c_{sample}"]["label"] == "C2 · Sample"
    # one unsaved change (kept as a draft over a language change, as in test_review_s34_reader): the count
    # shows and Save is enabled
    other = next(name for name in LANG_NAMES if name != language)
    at.session_state[f"rm_draft_{tid}_0"] = {"seed": {}, "live": {(iid, theory): ("", "Trust (p.2)")}}
    at.session_state["v2_lang"] = other
    at.run()
    save = at.button(key=f"rm_save_cells_{pid}_{tid}")
    assert save.label == V2_TEXT[other]["b4_save_changes"].format(n=1) and not save.disabled
    text = V2_TEXT[other]
    # the search keeps only the matching rows
    at.text_input(key=f"rm_search_{pid}").set_value("no such paper").run()
    assert not at.exception
    assert any(text["b4_search_none"] in item.value for item in at.caption)


@LANGUAGES
def test_r08_project_without_paper(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    empty = library.create_project("Empty project")["id"]
    at.run()
    at.selectbox(key="rm_project_select").set_value(empty).run()
    assert not at.exception
    card = at.get_by_key(f"empty_b4_no_paper_{empty}")
    assert V2_TEXT[language]["b4_no_paper_title"] in card.markdown[0].value
    assert [b.proto.type for b in card.button] == ["primary"]
    assert card.button(key=f"rm_btn_go_lib_{empty}").label == V2_TEXT[language]["rm_go_library"]


@LANGUAGES
def test_r08_project_without_table_offers_the_template_dialog(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    empty = library.create_project("New project")["id"]
    at.run()
    at.selectbox(key="rm_project_select").set_value(empty).run()
    create = at.get_by_key("rd_head_top").button(key=f"rm_c2_go_matrix_{empty}")
    assert create.label == V2_TEXT[language]["b4_create_note_table"] and create.proto.type == "primary"
    create.click().run()
    assert not at.exception
    assert at.segmented_control(key="rm_top_tab").value == "matrix"
    assert at.button(key=f"rm_tpl_create_{empty}").label == V2_TEXT[language]["b4_create_table"]
    at.button(key=f"rm_tpl_create_{empty}").click().run()
    assert not at.exception
    assert len(mstore.list_matrix_tables(empty)) == 1


@LANGUAGES
def test_r08_paper_without_pdf_and_a_failed_free_pdf(matrix_env, language, monkeypatch):
    """FB-138: an HTTP 403 while fetching a free PDF is a warning in place, never a traceback."""
    from core import discovery
    from ui.v2 import page_reader

    def forbidden(*args, **kwargs):
        raise RuntimeError("HTTP Error 403: Forbidden")

    monkeypatch.setattr(discovery, "download_pdf", forbidden)
    monkeypatch.setattr(page_reader, "_oa_locations", lambda item: [])
    at, _ = _reader(v2_lang=language)
    pid = _project(at)
    other = library.save_library_paper("Paper without a PDF")["item_id"]
    library.assign_papers_to_project([other], pid)
    at.session_state["rd_current"] = other
    at.run()
    assert not at.exception
    text = V2_TEXT[language]
    card = at.get_by_key(f"empty_b4_no_pdf_{other}")
    assert text["b4_no_pdf_title"] in card.markdown[0].value
    assert [b.proto.type for b in card.button].count("primary") == 1
    assert card.button(key=f"rd_upload_pdf_{other}").label == text["b4_upload_pdf"]
    assert card.button(key=f"rd_pick_other_{other}").label == text["b4_pick_other"]
    card.button(key=f"rd_find_free_{other}").click().run()
    assert not at.exception
    assert [w.value for w in at.warning] == [text["b4_free_pdf_failed"]]
    assert at.get_by_key(f"rd_upload_{other}") is not None                 # upload offered in place
    at.button(key=f"rd_pick_other_{other}").click().run()
    assert not at.exception
    assert at.session_state["rd_current"] != other
