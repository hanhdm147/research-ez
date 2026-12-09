"""Phase 3d, the part outside Settings (docs/archive/ui_spark_sync.md): no English default placeholder (FB-150).

Settings belongs to another branch (fix/fb148-fb151) and is not touched here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_scout import _app, _goto, tmp_db  # noqa: F401
from ui.v2.i18n import LANG_NAMES, V2_TEXT

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("language", LANG_NAMES)
def test_field_picker_placeholder_is_translated(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    _goto(at, "scout-field")
    assert not at.exception, [e.value for e in at.exception]
    picker = at.multiselect(key="sc_field_quick_fields")
    assert picker.proto.placeholder == V2_TEXT[language]["ph_choose"]


@pytest.mark.parametrize("name", ["page_scout.py", "page_scout_library.py"])
def test_every_multiselect_of_screens_1_and_2_has_a_placeholder(name):
    source = (ROOT / "ui" / "v2" / name).read_text(encoding="utf-8")
    calls = re.findall(r"\.multiselect\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", source)
    assert calls and all("placeholder=" in call for call in calls)
