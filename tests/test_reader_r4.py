"""Batch R4: paper warmth is saved and passed to the viewer; assign feedback respects reduced motion."""

import json
import re
from pathlib import Path

import pytest
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader

from core import reader_matrix_store as mstore
from core import scout_store as store
from ui.v2.i18n import LANG_NAMES, V2_TEXT

CSS = Path(__file__).resolve().parents[1] / "components/pdf_annotator/frontend/reader.css"


def _payload(at):
    [component] = at.get("bidi_component")
    return json.loads(component.proto.json)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_paper_tone_is_saved_and_reaches_the_viewer(matrix_env, language):
    at, _ = _reader(v2_lang=language)
    control = at.segmented_control(key="rd_paper_tone")
    assert control.label == V2_TEXT[language]["rm_tone_label"] and _payload(at)["paper_tone"] == "white"
    control.set_value("warm").run()
    assert not at.exception
    assert store.get_pref("reader_paper_tone") == "warm" and _payload(at)["paper_tone"] == "warm"


def test_a_new_session_reads_the_saved_tone(matrix_env):
    store.set_pref("reader_paper_tone", "dim")
    at, _ = _reader()
    assert _payload(at)["paper_tone"] == "dim" and at.segmented_control(key="rd_paper_tone").value == "dim"


def test_flash_is_sent_once_after_an_assign(matrix_env, monkeypatch):
    from ui.v2 import page_reader

    at, iid = _reader()
    pid = at.selectbox(key="rm_project_select").value
    [table] = mstore.list_matrix_tables(pid)
    [column] = mstore.get_matrix_table(table["id"])["columns"]
    queue, sent = [{"event_id": "e1", "action": "assign_column", "column_id": column["id"], "page_num": 1,
                    "quote_text": "Flash me"}], []

    def annotator(*args, **kwargs):
        sent.append(kwargs["viewer_settings"]["flash"])
        return queue.pop(0) if queue else None

    monkeypatch.setattr(page_reader, "render_pdf_annotator", annotator)
    at.run()
    assert not at.exception
    [annotation] = mstore.list_pdf_annotations(pid, iid, table_id=table["id"])
    assert [flash["id"] for flash in sent if flash] == [annotation["id"]]
    at.run()
    assert sent[-1] is None


def test_nothing_animates_under_reduced_motion():
    css = CSS.read_text(encoding="utf-8")
    assert all(int(ms) <= 250 for ms in re.findall(r"animation: rezc-pdf-(?:grow|badge) (\d+)ms", css))
    reduced = css[css.rindex("prefers-reduced-motion: reduce"):]
    assert "rezc-pdf-grow" in reduced and "rezc-pdf-badge-flash" in reduced and "animation: none" in reduced
