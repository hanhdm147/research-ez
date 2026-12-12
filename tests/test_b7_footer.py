"""Batch 5 removed the workflow footer from the main entry points."""

import pytest

from test_scout import _app, tmp_db  # noqa: F401
from ui.v2.i18n import LANG_NAMES


@pytest.mark.parametrize("language", LANG_NAMES)
def test_scout_library_and_reader_have_no_next_step_footer(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    for destination in ("scout_library", "reader"):
        assert not at.exception
        assert all(button.key != "next_step_btn" for button in at.button)
        at.button(key=f"stepper_{destination}").click().run()
    assert not at.exception
    assert all(button.key != "next_step_btn" for button in at.button)
