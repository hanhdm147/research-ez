"""Phase 3b (docs/archive/ui_spark_sync.md): Library look. Pixel criteria are checked in a real browser."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_scout_library_ui import _open, library_ui  # noqa: F401
from ui.v2.i18n import LANG_NAMES

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "ui" / "v2" / "page_scout_library.py").read_text(encoding="utf-8")
STEPS = [f"stepper_{page}" for page in ("scout", "scout_library", "reader", "matrix_studio")]


def _keys(block):
    return [button.key for button in block.button]


@pytest.mark.parametrize("language", LANG_NAMES)
def test_library_dashboard_header_holds_the_step_bar_once(library_ui, language):      # FB-137
    at = _open(language)
    assert [k for k in _keys(at.get_by_key("page_head")) if k.startswith("stepper_")] == STEPS
    assert [k for k in _keys(at) if k.startswith("stepper_")] == STEPS


def test_library_project_view_keeps_the_step_bar_and_one_filter_row(library_ui):
    at = _open()
    at.button(key="ls_kpi_project_count").click().run()
    assert [k for k in _keys(at) if k.startswith("stepper_")] == STEPS
    tray = at.get_by_key("ls_filter_tray")
    row, = tray.children.values()
    search, pdf, stars, more = row.children.values()
    assert search.text_input[0].key == "ls_search"
    assert [s.key for s in pdf.selectbox] == ["ls_pdf"]
    assert stars.checkbox[0].key == "ls_key_only"
    filters = more.get_by_key("ls_more_filters")
    assert filters.proto.popover.label == "More filters"
    assert [s.key for s in filters.selectbox] == ["ls_read", "ls_source", "ls_rank", "ls_order"]


def test_no_hard_coded_colour_in_the_library_page():
    assert not re.findall(r"[\"']#[0-9a-fA-F]{3,8}[\"']", PAGE)
