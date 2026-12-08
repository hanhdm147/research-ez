import pytest

from test_scout import _app, tmp_db  # noqa: F401
from ui.v2 import page_scout
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("missing", ["all", "ai", "openalex", "tavily", "sjr"])
def test_locked_without_keys(tmp_db, monkeypatch, missing):
    monkeypatch.setattr(page_scout.speed, "discover_configured_candidates",
                        lambda: [] if missing in ("all", "ai") else [("provider", "model")])
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "" if missing in ("all", "openalex") else "test")
    monkeypatch.setattr(page_scout, "_tavily_key", lambda: "" if missing in ("all", "tavily") else "test")
    monkeypatch.setattr(page_scout.jt, "sjr_status", lambda: None if missing in ("all", "sjr") else {"rows": 1})
    at = _app().run()
    at.button(key="sc_hub_open_scout_locked").click().run()
    assert not at.exception
    for key in ("ai", "openalex", "tavily", "sjr"):
        assert at.button(key=f"sc_locked_settings_{key}")
    assert at.table
    at.button(key="sc_hub_back_locked").click().run()
    at.button(key="sc_hub_open_scout_idea").click().run()
    assert not at.exception
    assert not at.button(key="sc_run").disabled
    if missing != "openalex":
        at.button(key="sc_local_notice_open").click().run()
        assert not at.exception
        assert at.button(key="sc_hub_back_locked")


def test_milestone_strings_are_translated():
    keys = {key for key in V2_TEXT[LANG_NAMES[0]] if key.startswith(
        ("sc_hub_", "sc_connection_", "sc_fallback_", "sc_field_", "sc_query_"))}
    assert keys
    for language in LANG_NAMES:
        for key in keys:
            value = V2_TEXT[language][key]
            assert value and "\ufffd" not in value and "??" not in value
