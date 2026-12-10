"""FB-164: Reader focus state and PDF navigation wiring."""

import json

from streamlit.util import calc_hash
from test_reader_matrix_store import matrix_env  # noqa: F401
from test_ui_spark_3c import _reader


def _has_focus_strips(at):
    return any('id="reader-focus-top"' in element.proto.body for element in at.get("html"))


def _pdf_payload(at):
    [component] = at.get("bidi_component")
    return json.loads(component.proto.json)


def test_reader_focus_defaults_on_with_outline_open(matrix_env):
    at, iid = _reader()
    assert at.toggle(key="reader_focus_pin").value
    assert _has_focus_strips(at)
    assert at.toggle(key=f"rd_pdf_panel_{iid}").proto.disabled
    payload = _pdf_payload(at)
    assert payload["panel_open"] and payload["panel_tab"] == "outline"


def test_focus_off_and_other_pages_restore_normal_layout(matrix_env):
    at, iid = _reader()
    at.toggle(key="reader_focus_pin").set_value(False).run()
    assert not at.exception
    assert not _has_focus_strips(at)
    assert not _pdf_payload(at)["panel_open"]

    at._page_hash = calc_hash("settings")
    at.run()
    assert not at.exception
    assert not _has_focus_strips(at)

    at._page_hash = calc_hash("reader")
    at.run()
    assert not at.exception
    assert not at.toggle(key="reader_focus_pin").value
    assert not _has_focus_strips(at)

    panel_key = f"rd_pdf_panel_{iid}"
    assert not at.toggle(key=panel_key).proto.disabled
    at.toggle(key=panel_key).set_value(True).run()
    at.toggle(key="reader_focus_pin").set_value(True).run()
    assert _has_focus_strips(at) and _pdf_payload(at)["panel_open"]

    at._page_hash = calc_hash("settings")
    at.run()
    assert not at.exception
    assert not _has_focus_strips(at)
