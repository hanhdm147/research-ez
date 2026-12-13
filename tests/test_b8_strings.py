"""Batch 8 follow-up: the two strings Codex left for confirmation."""

import pytest

from test_scout import _app, _goto, tmp_db  # noqa: F401
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_settings_preferences_drop_the_old_scope_note(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.session_state["v2_settings_view"] = "prefs"
    _goto(at, "settings")
    assert not at.exception
    assert at.get_by_key("set_lang_box")
    assert V2_TEXT[language]["set_scope_moved"] not in [c.value for c in at.caption]


def test_saved_paper_note_names_the_library():
    assert [V2_TEXT[language]["sc_in_shortlist"] for language in LANG_NAMES] == [
        "đã có trong Thư viện", "already in Library", "已在文獻庫中"]
