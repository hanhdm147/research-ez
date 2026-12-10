"""Regression coverage for the remaining Spark UI work."""

import pytest

from core.scout_search import MAX_QUERIES
from test_scout import _app, _fill_shortlist, _goto, tmp_db  # noqa: F401
from test_ux_p4b import _final, _picker
from test_ux_review_0412 import _pdf_item
from ui.v2.i18n import LANG_NAMES, V2_TEXT


@pytest.mark.parametrize("language", LANG_NAMES)
def test_keyword_group_shows_root_once_and_advertises_limit(tmp_db, monkeypatch, language):
    at, thread, _ = _picker(monkeypatch, language)
    labels = [at.checkbox(key=f"sc_query_{thread}_{i}").label for i in range(3)]
    assert all("quiet quitting" not in label.lower() for label in labels)
    assert labels[1] == "young employees"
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
