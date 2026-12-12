import pytest

from test_scout import _app, tmp_db  # noqa: F401
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_workspace_routes(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    assert not at.exception
    routes = ("scout_idea", "scout_field", "scout_history", "scout_locked")
    assert {b.key for b in at.button if b.key and b.key.startswith("sc_hub_open_")} == {
        f"sc_hub_open_{route}" for route in routes[:2]}
    strings = V2_TEXT[language]
    keys = ("b5_idea", "b5_field", "nav_scout_history", "sc_nav_locked")
    children = [b.label for b in at.sidebar.button if b.key.startswith("sb_go_")]
    assert children == [strings[key] for key in keys]
    assert strings["nav_scout_zotero"] not in children
    for route in routes:
        at.sidebar.button(key=f"sb_go_{route}").click().run()
        assert not at.exception
        assert at.session_state["_nav_current_page"] == route
