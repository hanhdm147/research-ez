"""Shared toolbars and button hierarchy on the three workspace locales."""

import pytest

from test_matrix_tools import matrix_db  # noqa: F401
from test_scout import _all_text, _app, scout_review, tmp_db  # noqa: F401
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_scout_toolbar_and_connection_actions(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    for route in ("scout_idea", "scout_field", "scout_history"):
        at.sidebar.button(key=f"sb_go_{route}").click().run()
        assert not at.exception
        assert at.get_by_key(f"b7_header_{route}").button(key=f"b7_back_{route}")
        assert len([popover for popover in at.get("popover") if popover.proto.popover.label == "?"]) == 1
    at.button(key="b7_back_scout_history").click().run()
    assert at.get_by_key("b7_header_scout")
    at.sidebar.button(key="sb_go_scout_locked").click().run()
    for connection in ("ai", "openalex", "tavily", "sjr"):
        button = at.button(key=f"sc_locked_settings_page_{connection}")
        assert button.proto.type == "secondary"
        assert button.proto.icon == ":material/settings:"


def test_scout_dashboard_back_does_not_show_first_use_copy_after_a_search(scout_review):
    at = scout_review
    at.session_state["sc_chat"] = None
    at.run()
    at.button(key="b7_back_scout_idea").click().run()
    assert not at.exception
    assert at.get_by_key("b7_header_scout")
    assert V2_TEXT[EN]["b5_empty"] not in _all_text(at)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_library_and_matrix_toolbars(matrix_db, language):
    project, table, _ = matrix_db
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    at.button(key="stepper_scout_library").click().run()
    at.sidebar.button(key="sb_go_ls_snowball").click().run()
    assert not at.exception
    assert at.get_by_key("b7_toolbar_library").selectbox(key="ls_project_pick")
    assert not any((selector.key or "").startswith("ls_sb_project_") for selector in at.selectbox)
    assert all(node.key != "ls_sb_help" for node in at.get("popover"))

    at.button(key="stepper_matrix_studio").click().run()
    at.selectbox(key="ms_project").select(project).run()
    assert not at.exception
    toolbar = at.get_by_key("b7_toolbar_matrix")
    assert toolbar.button(key="ms_edit_tools").proto.type == "secondary"
    assert toolbar.button(key="ms_export").proto.type == "primary"
    styles = [node.proto.body for node in at.get("html") if "--rez-check-bg:" in node.proto.body]
    assert len(styles) == 1
    assert f"st-key-ms_matrix_{table}_health_" in styles[0]
    assert "--rez-pill-warn-bg" in styles[0]
    assert "button:nth-of-type(1)" in styles[0]
    assert "button:nth-of-type(4)" not in styles[0]
