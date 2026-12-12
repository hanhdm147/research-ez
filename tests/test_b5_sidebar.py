'''Batch 5 workflow navigation on a fresh database.'''

import pytest

from test_app_v2 import _app, _sidebar_children, _texts, empty_db  # noqa: F401
from ui.v2.common import NAV_KEYS, WORKFLOW
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_sidebar_follows_open_page_and_has_no_footer(empty_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    labels = V2_TEXT[language]
    assert any(badge.value == f":green-badge[{labels['b5_start']}]" for badge in at.sidebar.markdown)
    expected_children = (
        {"sb_go_scout_idea", "sb_go_scout_field", "sb_go_scout_history", "sb_go_scout_locked"},
        {"sb_go_ls_projects", "sb_go_ls_unsorted", "sb_go_ls_snowball"},
        {"sb_go_rd_read", "sb_go_rd_matrix"},
        set(),
    )
    for page, children in zip(WORKFLOW, expected_children):
        at.sidebar.button(key=f"sb_step_{page}").click().run()
        assert not at.exception
        assert _sidebar_children(at) == children
        assert at.sidebar.button(key=f"sb_step_{page}").label == labels[NAV_KEYS[page]]
        assert "next_step_btn" not in {button.key for button in at.button}
        assert labels[NAV_KEYS[page]].split(". ", 1)[1] in _texts(at)
        assert all(phrase not in _texts(at) for phrase in ("Section 3", "Mục 3"))
