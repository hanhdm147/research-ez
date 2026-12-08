import pytest

from test_scout import _app, tmp_db  # noqa: F401
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_workspace_routes(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    assert not at.exception
    routes = {"scout_idea": "idea", "scout_field": "field",
              "scout_history": "history", "scout_locked": "locked"}
    assert {b.key for b in at.button if b.key and b.key.startswith("sc_hub_open_")} == {
        f"sc_hub_open_{route}" for route in routes}
    markdown = [link.proto.label for link in at.sidebar.get("page_link")]
    strings = V2_TEXT[language]
    keys = ("sc_hub_idea", "sc_hub_field_search", "nav_scout_history", "sc_hub_locked")
    assert markdown[1:5] == [strings[key] for key in keys]
    assert strings["nav_scout_zotero"] not in markdown
    for route, view in routes.items():
        at.button(key=f"sc_hub_open_{route}").click().run()
        assert not at.exception
        at.button(key=f"sc_hub_back_{view}").click().run()
        assert not at.exception
