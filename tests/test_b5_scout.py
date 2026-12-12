'''Batch 5 Scout acceptance on a temporary database.'''

import pytest

from test_scout import _all_text, _app, _confirm_search, _goto, tmp_db, scout_review  # noqa: F401
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_scout_first_use_and_modes(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    labels = V2_TEXT[language]
    assert not at.exception
    assert labels["b5_empty"] in _all_text(at)
    assert {button.key for button in at.button if (button.key or "").startswith("sc_hub_open_")} == {
        "sc_hub_open_scout_idea", "sc_hub_open_scout_field"}
    at.button(key="sc_hub_open_scout_idea").click().run()
    assert at.session_state["b5_scout_mode"] == "scout_idea"
    modes = next(group for group in at.get("button_group") if group.key == "b5_scout_mode")
    modes.set_value("scout_field").run()
    assert not at.exception
    assert at.session_state["_nav_current_page"] == "scout_field"
    assert at.get_by_key("sb_child_scout_field_active")
    at.sidebar.button(key="sb_go_scout_history").click().run()
    assert not at.exception
    assert at.session_state["b5_scout_mode"] == "scout_history"


@pytest.mark.parametrize("language", LANG_NAMES)
def test_shortlist_filters_picked_and_save(scout_review, language):
    at = scout_review
    at.session_state["v2_lang"] = language
    at.session_state["sc_chat"] = None
    at.run()
    labels = V2_TEXT[language]
    thread = at.session_state["sc_thread"]
    save_key = f"sc_save_{thread}_1"
    assert not at.exception
    assert at.button(key=save_key).disabled
    assert at.button(key=save_key).label == labels["b5_save"].format(n=0, arrow="")
    assert labels["b5_picked"] in _all_text(at)
    assert at.toggle(key=f"sc_f_pdf_{thread}_1").label == labels["b5_pdf"]
    at.text_input(key=f"sc_f_title_{thread}_1").set_value("nonexistent-title").run()
    assert not any((button.key or "").startswith("sc_open_") for button in at.button)
    at.text_input(key=f"sc_f_title_{thread}_1").set_value("").run()
    iid = at.session_state["sc_values"]["shown"][0]["openalex_id"]
    at.button(key=f"sc_open_{iid}").click().run()
    at.button(key="sc_pop_keep").click().run()
    assert "✓ " + labels["sc_keep_btn"] in _all_text(at)
    assert at.button(key=save_key).label == labels["b5_save_one"]
    at.button(key=save_key).click().run()
    assert not at.exception
    assert labels["b5_saved_one"] in _all_text(at)
    assert not any(badge.value == f":green-badge[{labels['b5_start']}]" for badge in at.sidebar.markdown)
    at.button(key="sc_go_library_after_save").click().run()
    assert not at.exception
    assert at.session_state["ls_scope"] == "inbox"
    assert at.button(key=f"ls_title_{iid}")


@pytest.mark.parametrize("language", LANG_NAMES)
def test_idea_criteria_asked_again_in_a_new_conversation(scout_review, language):
    at = scout_review
    at.session_state["v2_lang"] = language
    at.session_state["sc_chat"] = None
    at.run()
    at.button(key="sc_new_search").click().run()
    assert not at.exception
    assert "b5_idea_criteria" not in at.session_state
    at.slider(key="sc_years").set_value((2018, 2024))
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    _confirm_search(at)
    assert at.session_state["b5_idea_criteria"][:2] == (2018, 2024)
    assert at.session_state["sc_values"]["year_from"] == 2018


def test_edit_queries_stays_available_without_results(scout_review):
    at = scout_review
    at.session_state["sc_chat"] = None
    state = at.session_state["sc_values"]
    at.session_state["sc_values"] = {**state, "shown": []}
    at.run()
    assert not at.exception
    assert not at.button(key="sc_edit_queries").disabled
    assert at.button(key=f"sc_save_{at.session_state['sc_thread']}_1").disabled
