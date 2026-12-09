"""Phase 4c (docs/archive/ui_spark_sync.md): the Reader notice (rest of FB-134). FB-148 is on another branch."""

from __future__ import annotations

import pytest

from test_scout import _all_text, _app, _fill_shortlist, _goto, tmp_db  # noqa: F401
from test_ux_review_0412 import _pdf_item
from ui.v2.i18n import LANG_NAMES, MISSING, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_no_table_notice_takes_no_extra_row_and_can_be_dismissed(tmp_db, monkeypatch, language):
    _fill_shortlist()
    _pdf_item(tmp_db, monkeypatch, ("W1",))
    at = _app()
    at.session_state["v2_lang"] = language
    _goto(at, "reader")
    at.segmented_control(key="rm_read_mode").set_value("team").run()
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[language]["rm_manual_no_table"] not in [i.value for i in at.info]    # no box pushing the PDF down
    assert V2_TEXT[language]["rm_manual_no_table"] in _all_text(at)                     # said in the toolbar row
    next(b for b in at.button if (b.key or "").startswith("rm_notable_close_")).click().run()
    assert V2_TEXT[language]["rm_manual_no_table"] not in _all_text(at)
    assert V2_TEXT[language]["rm_c2_no_table_banner"] in _all_text(at)                  # the short line and the button stay
    assert MISSING.split("{")[0] not in _all_text(at)
