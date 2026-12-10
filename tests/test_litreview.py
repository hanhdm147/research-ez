"""Step 4 note table bridge and export layout."""

from io import BytesIO

import openpyxl
import pytest

from core import framing, reader_matrix_store, scout_store as store
from step4_fixtures import add_paper, matrix_env  # noqa: F401
from test_step4_scope import _open, _text
from ui.v2.i18n import EN, VI, ZH, V2_TEXT


@pytest.mark.parametrize("lang", [VI, EN, ZH])
def test_litreview_collapsed_log_and_two_exports(matrix_env, lang):
    add_paper(None, "Paper in shortlist")
    at = _open(lang)
    log = at.expander(key="lr_log_exp")
    assert not log.proto.expanded
    assert log.proto.label == V2_TEXT[lang]["s4_log_expander"].format(kept=1, read=0)
    exports = at.get_by_key("lr_exports")
    assert [node.type for node in exports.children.values()] == ["download_button", "popover"]
    excel, menu = exports.children.values()
    assert excel.key == "lr_dl_xlsx" and excel.proto.type == "primary"
    assert menu.proto.popover.label == V2_TEXT[lang]["s4_more_exports"]
    assert {node.key for node in menu.children.values()} == {"lr_dl_bib", "pf_md_dl", "pf_ics_btn", "pf_zp_btn"}
    assert V2_TEXT[lang]["lr_no_leads"] in _text(at)


def test_litreview_matrix_table_exports_and_merges_paged_quotes(matrix_env, monkeypatch):
    from core import library_storage

    project = library_storage.create_project("Review project")["id"]
    paper = add_paper(project, "Review paper", citekey="Smith_2021")
    legacy = library_storage.create_project("Legacy project")["id"]
    legacy_paper = add_paper(legacy, "Legacy paper")
    for item in (paper, legacy_paper):
        store.save_reader(item, [{"field": "limitation", "text": "Legacy limitation", "page": 3,
                                  "quote": "Legacy limitation", "verify": "verified"}])
    table = reader_matrix_store.create_matrix_table(project, "Reading notes", [{"name": "限制 / 未來"}])
    column = reader_matrix_store.get_matrix_table(table)["columns"][0]["id"]
    reader_matrix_store.upsert_matrix_cell(table, column, paper, "A narrow sample.", page_refs=[5, 7])

    files = []
    original = framing.to_xlsx

    def capture_workbook(*args, **kwargs):
        result = original(*args, **kwargs)
        files.append(result)
        return result

    monkeypatch.setattr(framing, "to_xlsx", capture_workbook)
    at = _open(ls_scope=project)
    assert at.selectbox(key="lr_matrix_pick").value == table
    assert "A narrow sample." in at.dataframe[0].value["限制 / 未來"].tolist()
    review = openpyxl.load_workbook(BytesIO(files[-1]))["Lit review"]
    assert review["E1"].value == "限制 / 未來" and review["E2"].value == "A narrow sample."
    assert "Legacy limitation" in _text(at)
    key = f"matrix_{table}_{column}_{paper}"
    assert at.button(key=f"lr_pdf_{key}").label == "p.5"
    assert at.button(key=f"lr_pdf_{key}_1").label == "p.7"
    at.checkbox(key=f"gl_sel_{key}").check().run()
    at.button(key="lr_new_card").click().run()
    assert not at.exception
    card = store.list_cards()[0]
    cid = card["card_id"]
    assert framing.resolve_quotes(card["quotes"])[0]["page_refs"] == [5, 7]
    assert at.button(key=f"lr_cq_{cid}_0").label == "p.5"
    deep = at.expander(key=f"lr_deep_{cid}")
    assert not deep.proto.expanded and "0 filled" in deep.proto.label
    assert f"lr_rq_{cid}" not in {node.key for node in deep.get("text_area")}
    assert at.text_area(key=f"lr_rq_{cid}").value == ""
    assert at.text_input(key=f"lr_co_{cid}").value == ""

    at.selectbox(key="lr_matrix_pick").select_index(1).run()
    assert at.selectbox(key="lr_matrix_pick").value == 0
    assert "限制 / 未來" not in at.dataframe[0].value.columns
    at.selectbox(key="lr_scope_pick").select("Legacy project").run()
    assert not at.exception
    assert at.selectbox(key="lr_matrix_pick").value == 0
    assert "Legacy limitation" in _text(at)
    assert not any(box.key == f"gl_sel_{key}" for box in at.checkbox)
