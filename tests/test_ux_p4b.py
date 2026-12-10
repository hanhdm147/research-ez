"""Phase 4b (docs/archive/ui_spark_sync.md): queries from the Idea chat (FB-136, FB-142, FB-160, FB-161)."""

from __future__ import annotations

import pytest

from core import llm_speed_guard as speed, scout_agent as sa, scout_relevance as sr
from test_scout import _all_text, _app, _goto, tmp_db  # noqa: F401
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT

SENTENCE = "I want to study why employees avoid algorithmic management in delivery platforms"
OPTIONS = ['"quiet quitting"', '"quiet quitting" "young employees"', '"work disengagement"']


def test_a_sentence_without_ai_gives_two_english_queries(tmp_db):                 # FB-142
    queries = speed.sentence_queries(SENTENCE)
    assert 2 <= len(queries) <= 3 and all(q.lower() in SENTENCE.lower() for q in queries)
    assert speed.sentence_queries("Nhân viên né tránh quản lý bằng thuật toán") == []     # nothing is made up
    graph = sa.build_graph("k", client=object(), checkpointer=sa.open_checkpointer(), abstract_fetch=lambda _: "")
    state = sa.start(graph, sa.new_run(SENTENCE, None, None, 0))
    assert len(state["__pending__"]["options"]) >= 2


def test_pair_and_wider_queries():                                                # FB-136
    assert sr.pair_query("quiet quitting", "burnout") == '"quiet quitting" burnout'
    assert sr.pair_query('"quiet quitting"', '"quiet quitting" Gen Z') == ""       # one already holds the other
    assert sr.pair_query("remote work OR telework", "trust") == ""                 # the user's Boolean query stays
    used = ['"quiet quitting" "young employees"']
    assert sr.wider_queries(used) == ['"quiet quitting"', '"young employees"']
    assert sr.wider_queries(['"algorithm aversion"']) == ["algorithm aversion"]
    assert sr.wider_queries(["trust"]) == []


def _picker(monkeypatch, language=EN, options=OPTIONS):
    from ui.v2 import page_scout

    run = sa.new_run("quiet quitting", None, None, 0)
    values = {"log": [], "idea": "quiet quitting", "__pending__": {"kind": "keywords", "options": options}}
    started = []
    monkeypatch.setattr(page_scout, "_start_job", lambda *args, **kwargs: started.append(args))
    at = _app()
    at.session_state["v2_lang"] = language
    at.session_state["sc_thread"] = run["thread_id"]
    at.session_state["sc_values"] = values
    at.session_state["sc_chat"] = {"mode": "live", "job": "", "thread": run["thread_id"], "idea": "quiet quitting",
                                   "shown": 0}
    monkeypatch.setattr(page_scout, "_chat_events", lambda info: ([], False, "", values))
    _goto(at, "scout-idea")
    assert not at.exception, [e.value for e in at.exception]
    return at, run["thread_id"], started


def _final(at, thread):
    return next(a for a in at.text_area if a.key.startswith(f"sc_query_final_{thread}"))


@pytest.mark.parametrize("language", LANG_NAMES)
def test_one_suggestion_is_ticked_and_each_says_how_it_differs(tmp_db, monkeypatch, language):   # FB-160
    at, thread, _ = _picker(monkeypatch, language)
    assert [at.checkbox(key=f"sc_query_{thread}_{i}").value for i in range(3)] == [True, False, False]
    text = _all_text(at)
    helps = [at.checkbox(key=f"sc_query_{thread}_{i}").help for i in range(3)]       # FB-169: said in tooltips
    assert V2_TEXT[language]["sc_kw_core"] in helps and V2_TEXT[language]["sc_kw_other"] in helps
    assert V2_TEXT[language]["sc_kw_adds"].format(extra="young employees") in helps
    assert MISSING.split("{")[0] not in text


def test_the_exact_queries_are_shown_and_editable(tmp_db, monkeypatch):           # FB-136
    at, thread, started = _picker(monkeypatch)
    assert _final(at, thread).value == '"quiet quitting"'
    at.checkbox(key=f"sc_query_{thread}_2").check().run()
    assert _final(at, thread).value.splitlines() == [
        '"quiet quitting"', '"work disengagement"', '"quiet quitting" "work disengagement"']   # alone and together
    _final(at, thread).set_value('"quiet quitting"\n"work disengagement"').run()
    at.button(key="sc_kw_confirm").click().run()
    assert started[0][5] == ['"quiet quitting"', '"work disengagement"']          # exactly what is on screen


def test_few_results_offer_a_wider_search(tmp_db, monkeypatch):                   # FB-136
    from ui.v2 import page_scout

    run = sa.new_run("quiet quitting", None, None, 0)
    values = {"run_id": run["run_id"], "idea": "quiet quitting", "log": [], "keywords_done": True, "__next__": ["x"],
              "queries": ['"quiet quitting" "young employees"'], "counts": {"returned": 2, "after_tier": 1},
              "round": 1, "shown": [], "__pending__": {"kind": "review", "round": 1}}
    asked = []
    monkeypatch.setattr(page_scout, "_launch", lambda *args: asked.append(args))
    at = _app()
    at.session_state["v2_lang"] = EN
    at.session_state["sc_thread"] = run["thread_id"]
    at.session_state["sc_values"] = values
    _goto(at, "scout-idea")
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="sc_wider").click().run()
    assert asked[0][4] == ['"quiet quitting"', '"young employees"']
    assert V2_TEXT[EN]["sc_wider_help"].format(n=1, min=sa.MIN_FOUND) in _all_text(at)
