"""Fixes from the Screen 3 review: highlight removal, typed page refs, unsaved table edits."""

from pathlib import Path

from core import reader_matrix_store as mstore
from test_reader_r2 import _open, matrix_env  # noqa: F401
from ui.v2.i18n import VI


def test_badge_cross_on_a_highlight_also_removes_the_cell_text():
    script = Path("components/pdf_annotator/frontend/reader.js").read_text(encoding="utf-8")
    badge = script[script.index('"rezc-pdf-col-tag"'):script.index('"rezc-pdf-tr-card is-collapsed"')]
    assert 'action: "unlink"' in badge and "delete_annotation" not in badge


def test_typed_cell_takes_only_the_pages_it_names(matrix_env, monkeypatch):  # noqa: F811
    at, send, sent, pid, tid, iid, (first, _) = _open(monkeypatch)
    key = f"{tid}_{first}_{iid}"
    for text, refs in (("N/A", []), ("New finding (p.9)", [9]), ("Rewritten without a page", [])):
        at.text_area(key=f"rm_qf_txt_{key}").set_value(text)
        at.button(key=f"rm_qf_save_{key}").click().run()
        assert not at.exception
        assert mstore.get_paper_matrix_cells(tid, iid)[first]["page_refs"] == refs


def test_unsaved_table_edits_survive_a_new_editor(matrix_env, monkeypatch):  # noqa: F811
    at, send, sent, pid, tid, iid, (first, _) = _open(monkeypatch)
    mstore.upsert_matrix_cell(tid, first, iid, "Old (p.3)", page_refs=[3])
    at.segmented_control(key="rm_top_tab").set_value("matrix").run()
    # what is left of the editor after a language change: the draft, no widget state
    at.session_state[f"rm_draft_{tid}_0"] = {"seed": {}, "live": {(iid, first): ("Old (p.3)", "Typed (p.9)")}}
    at.session_state["v2_lang"] = VI
    at.run()
    assert not at.exception
    assert at.dataframe[0].value.iloc[0][f"c_{first}"] == "Typed (p.9)"
    at.button(key=f"rm_save_cells_{pid}_{tid}").click().run()
    cell = mstore.get_paper_matrix_cells(tid, iid)[first]
    assert cell["content"] == "Typed (p.9)" and cell["page_refs"] == [9]
