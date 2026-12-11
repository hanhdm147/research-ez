"""Batch R3: reading map data passed to the viewer, empty-column pick and the section suggestion."""

import json

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import library_storage as library
from core import reader_matrix_store as mstore
from ui.v2.i18n import LANG_NAMES, V2_TEXT


def _payload(at):
    [component] = at.get("bidi_component")
    return json.loads(component.proto.json)


def _pdf(toc=True):
    import pymupdf

    with pymupdf.open() as doc:
        for heading in ("Introduction", "Method and sample", "Results", "Limitations"):
            doc.new_page().insert_text((72, 120), heading)
        if toc:
            doc.set_toc([[1, "Introduction", 1], [1, "Method and sample", 2], [1, "Results", 3],
                         [1, "Limitations", 4]])
        return doc.tobytes()


def _open(toc=True, **state):
    at, iid = _reader(_pdf(toc), **state)
    [project] = library.list_projects()
    pid = project["id"]
    [table] = mstore.list_matrix_tables(pid)
    tid = table["id"]
    [first] = mstore.get_matrix_table(tid)["columns"]
    mstore.update_matrix_table(tid, "Table 1", [{"id": first["id"], "name": "Theory"}, {"name": "Sample"},
                                                {"name": "Limitations"}])
    cols = [c["id"] for c in mstore.get_matrix_table(tid)["columns"]]
    at.run()
    return at, iid, pid, tid, cols


@pytest.mark.parametrize("language", LANG_NAMES)
def test_coverage_counts_and_empty_columns(matrix_env, language):
    at, iid, pid, tid, (theory, sample, limits) = _open(v2_lang=language)
    mstore.add_highlight_and_assign_cell(pid, iid, tid, sample, 2, "N = 412", [])
    mstore.upsert_matrix_cell(tid, limits, iid, "N/A")
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    data = _payload(at)
    reading_map = data["reading_map"]
    assert (reading_map["done"], reading_map["total"], reading_map["excerpts"]) == (2, 3, 1)   # N/A counts as done
    assert reading_map["empty_columns"] == [theory]
    assert [s["column_ids"] for s in reading_map["sections"]] == [[], [sample], [], []]
    assert reading_map["summary"] == V2_TEXT[language]["rm_map_summary"].format(done=2, total=3, excerpts=1)
    assert data["labels"]["notes_tab"] == V2_TEXT[language]["rm_map_notes"].format(n=1)
    assert data["labels"]["outline"] == V2_TEXT[language]["rm_map_tab"]


def test_pdf_without_outline_is_grouped_by_pages(matrix_env):
    at, *_ = _open(toc=False)
    data = _payload(at)
    assert data["outline"] == []
    assert [(s["title"], s["page"], s["end"]) for s in data["reading_map"]["sections"]] == [
        (f"p.{n}–{n}", n, n) for n in range(1, 5)]


def test_picking_an_empty_column_in_the_panel_selects_it(matrix_env):
    at, iid, pid, tid, (_, sample, _) = _open()
    at.session_state[f"rm_pdf_annotator_{pid}_{iid}"] = {"picked_column": {"column_id": sample, "event_id": "p1"}}
    at.run()
    assert not at.exception
    assert at.selectbox(key=f"rm_active_col_{tid}").value == sample


@pytest.mark.parametrize("language", LANG_NAMES)
def test_suggestion_follows_the_section_and_never_switches_alone(matrix_env, language):
    at, iid, pid, tid, (theory, sample, limits) = _open(v2_lang=language)
    def press():                                                # the click the component reports
        hint = _payload(at)["suggestion"]
        at.session_state[f"rm_pdf_annotator_{pid}_{iid}"] = {
            "picked_column": {"column_id": hint["column_id"], "event_id": f"s{hint['column_id']}"}}
        at.run()
        assert not at.exception

    assert _payload(at)["suggestion"] is None                            # page 1: Introduction
    at.number_input(key=f"rd_pg_{iid}").set_value(2).run()
    hint = _payload(at)["suggestion"]
    assert hint["column_id"] == sample and hint["label"] == V2_TEXT[language]["rm_suggest"].format(col="Sample")
    assert at.selectbox(key=f"rm_active_col_{tid}").value == theory      # nothing changed by itself
    press()
    assert at.selectbox(key=f"rm_active_col_{tid}").value == sample
    assert _payload(at)["suggestion"] is None                            # already on that column
    at.number_input(key=f"rd_pg_{iid}").set_value(4).run()
    press()
    assert at.selectbox(key=f"rm_active_col_{tid}").value == limits


def test_panel_is_narrow_enough():
    from pathlib import Path

    css = (Path(__file__).resolve().parents[1] / "components/pdf_annotator/frontend/reader.css").read_text("utf-8")
    assert "flex: 0 0 232px;" in css   # batch 4 R-06: the rail is 232 px (was 224 px)
