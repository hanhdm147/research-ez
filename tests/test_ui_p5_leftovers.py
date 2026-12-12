"""Regression coverage for the remaining Spark UI work."""

from html import escape
import pytest

from core.scout_search import MAX_QUERIES
from test_scout import _app, _fill_shortlist, _goto, tmp_db  # noqa: F401
from test_ux_p4b import _final, _picker
from test_ux_review_0412 import _pdf_item
from ui.v2.i18n import LANG_NAMES, VI, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_keyword_group_shows_root_once_and_advertises_limit(tmp_db, monkeypatch, language):
    at, thread, _ = _picker(monkeypatch, language)
    labels = [at.checkbox(key=f"sc_query_{thread}_{i}").label for i in range(3)]
    assert all("quiet quitting" not in label.lower() for label in labels)
    assert labels[1] == "+ young employees"
    assert sum("quiet quitting" in caption.value.lower() for caption in at.caption) == 1
    assert str(MAX_QUERIES) in _final(at, thread).label
    at.checkbox(key=f"sc_query_{thread}_1").check().run()
    assert '"quiet quitting" "young employees"' in _final(at, thread).value.splitlines()
    _final(at, thread).set_value("\n".join(f"query {i}" for i in range(MAX_QUERIES))).run()
    assert not at.button(key="sc_kw_confirm").disabled
    _final(at, thread).set_value("\n".join(f"query {i}" for i in range(MAX_QUERIES + 1))).run()
    assert at.button(key="sc_kw_confirm").disabled

def test_groups_bare_and_quoted_suggestions_by_their_own_phrase():
    from ui.v2.page_scout import _query_groups

    queries = ['quiet quitting burnout', '"algorithm aversion" "expert users"',
               'QUIET QUITTING turnover', '"algorithm aversion" "healthcare"']
    assert _query_groups(queries, "") == {
        "quiet quitting": [(0, queries[0], "burnout"), (2, queries[2], "turnover")],
        "algorithm aversion": [(1, queries[1], "expert users"), (3, queries[3], "healthcare")],
    }


def test_reader_places_paper_in_header_and_columns_in_toolbar(tmp_db, monkeypatch):
    _fill_shortlist()
    from core import reader_matrix_store as matrix, scout_store as store

    _pdf_item(tmp_db, monkeypatch, ("W1",))
    matrix.create_matrix_table(store.get_item("W1")["project_id"], "Note table", [{"name": "Theory"}])
    at = _app()
    _goto(at, "reader")
    assert not at.exception
    assert any(block.key == "rd_head_top" and any(w.key == "rd_pick" for w in block.selectbox)
               for block in at.get("flex_container"))
    assert any(block.key == "rd_head_bottom" and any(
        (pop.key or "").startswith("rd_columns_") for pop in block.get("popover"))
        for block in at.get("flex_container"))


@pytest.mark.parametrize("language", LANG_NAMES)
def test_settings_privacy_visible_on_both_views(tmp_db, monkeypatch, language):
    from ui import api_settings

    monkeypatch.setattr(api_settings, "ENV_PATH", str(tmp_db / "settings.env"))
    monkeypatch.setenv("LLM_PRIMARY_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    at = _app()
    at.session_state["v2_lang"] = language
    _goto(at, "settings")
    assert not at.exception
    privacy = V2_TEXT[language]["pf_privacy"]
    assert at.get_by_key("set_privacy").caption[0].value == privacy
    card = at.get_by_key("set_main_ai")
    assert all(card.button(key=key).disabled for key in ("llm_main_check", "save_GEMINI_API_KEY", "rm_GEMINI_API_KEY"))
    at.segmented_control(key="v2_settings_view").set_value("prefs").run()
    assert not at.exception
    assert at.get_by_key("set_privacy").caption[0].value == privacy


@pytest.mark.parametrize("language", LANG_NAMES)
def test_settings_optional_blocks_default_to_collapsed(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    _goto(at, "settings")
    strings = V2_TEXT[language]
    sections = {expander.label: expander for expander in at.get("expander")}
    for section in ("sjr", "proxy", "zotero"):
        assert not sections[strings[f"set_optional_{section}"]].proto.expanded
    assert at.get_by_key("set_main_ai")
    at = _app()
    at.session_state["v2_lang"] = language
    at.session_state["v2_settings_view"] = "prefs"
    _goto(at, "settings")
    assert not at.exception
    assert at.segmented_control(key="v2_settings_view").value == "prefs"
    labels = [exp.label for exp in at.get("expander")]
    assert strings["set_optional_classic"] in labels
    classic = next(exp for exp in at.get("expander") if exp.label == strings["set_optional_classic"])
    assert not classic.proto.expanded
    assert classic.get("code")[0].value == "streamlit run APP.py"


@pytest.mark.parametrize("language", LANG_NAMES)
def test_first_use_has_one_primary_action_and_free_mode_details(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    at.run()
    assert not at.exception
    hub = at.get_by_key("sc_hub_grid")
    assert [button.key for button in hub.button if button.proto.type == "primary"] == ["sc_hub_open_scout_idea"]
    label = V2_TEXT[language]["sc_hub_locked"]
    assert at.button(key="sc_locked_settings_popover_ai")
    at.button(key="sc_local_notice_open").click().run()
    html = " ".join(item.proto.body for item in at.get("html"))
    assert f'<h1 class="rez-b7-title">{escape(label)}</h1>' in html      # B7: the title is in the header card


@pytest.mark.parametrize("language", LANG_NAMES)
def test_i18n_workflow_help_and_tier_labels(tmp_db, language):
    at = _app()
    at.session_state["v2_lang"] = language
    for number, route, help_key in (
        (1, "scout-idea", "help_page_scout"),
        (2, "scout-library", "ls_help"),
        (3, "reader", "rm_help_short"),
        (4, "litreview", "help_page_litreview"),
    ):
        _goto(at, route)
        assert not at.exception
        help_popovers = [pop for pop in at.get("popover") if (pop.key or "").startswith("help_")]
        assert any(text.value.startswith(f"**{number}. ") and text.value == V2_TEXT[language][help_key]
                   for pop in help_popovers for text in pop.markdown)

    _goto(at, "scout-field")
    tier = next(item for item in at.selectbox if item.key.endswith("_tier"))
    assert tier.options[:3] == ["Tier 1", "Tier 1–2", "Tier 1–3"]
    assert all(name in tier.proto.help for name in ("FT50", "UTD24", "AIS-11", "SJR Q1"))
    if language == VI:
        assert all(term not in value for key, value in V2_TEXT[language].items()
                   if not key.startswith("trace_") for term in ("Inbox", "Snowball", "snowball"))


@pytest.mark.parametrize("language", LANG_NAMES)
def test_style_keeps_langgraph_strip_avatars_and_inline_trace(tmp_db, monkeypatch, language):
    from ui.v2 import page_scout

    at, _, _ = _picker(monkeypatch, language)
    values = at.session_state["sc_values"]
    events = [
        {"node": "confirm_keywords", "code": "sc_keywords_ask", "params": {"n": 1, "options": "quiet quitting"}},
        {"node": "confirm_keywords", "code": "sc_keywords_chosen", "params": {"n_queries": 1}},
    ]
    monkeypatch.setattr(page_scout, "_chat_events", lambda info: (events, False, "", values))
    _goto(at, "scout-idea")
    html = "\n".join(element.proto.body for element in at.get("html"))
    assert html.count('class="rez-node rez-node-') == 5
    assert all(label in html for label in ("State · HITL #1", "Tool Node", "HITL #2 · interrupt()"))
    assert 'class="rez-node rez-node-on rez-node-hitl"' in html
    assert 'class="rez-trace">Node: confirm_keywords' in html
    assert 'class="rez-trace">Command(resume)' in html
    assert "<img" in html and "rez-ava" in html
    assert 'grid-template-columns: repeat(5, minmax(0, 1fr))' in html
    assert 'transform: translateY(-2px)' not in html
    assert 'min-width: 32px; min-height: 32px' in html or 'min-height: 32px; min-width: 32px' in html
