"""Phase 4a (docs/archive/ui_spark_sync.md): Screen 1 state and errors (FB-139, FB-140, FB-144, FB-145)."""

from __future__ import annotations

import pytest

from core import bg_jobs, journal_tiers as jt, scout_agent as sa, scout_store as store
from test_scout import _all_text, _app, _goto, tmp_db  # noqa: F401
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT

ROWS = [{"openalex_id": "W1", "title": "Algorithm aversion", "year": 2020, "journal": "MIS Quarterly",
         "tier": 1, "tier_tier": 1, "badges": [], "authors": [], "abstract": "x", "type": "article"}]


def _review_values(run, field=False):
    values = {"run_id": run["run_id"], "idea": "algorithm aversion", "topic": "algorithm aversion", "log": [],
              "round": 1, "shown": ROWS, "counts": {}, "__pending__": {"kind": "review", "round": 1}, "__next__": ["x"]}
    if field:
        values["field_criteria"] = {"fields": ["Marketing"], "scan_mode": "newest_top"}
    return values


def _open(url, **state):
    at = _app()
    at.session_state["v2_lang"] = EN
    for key, value in state.items():
        at.session_state[key] = value
    _goto(at, url)
    assert not at.exception, [e.value for e in at.exception]
    return at


def _keys(at):
    return {b.key for b in at.button}


def _pending(mode="idea"):
    run = sa.new_run("algorithm aversion", None, None, 0, mode=mode)
    return run, _review_values(run, field=mode == "field_radar")


def test_save_needs_at_least_one_pick(tmp_db):                                    # FB-139
    run, values = _pending()
    at = _open("scout-idea", sc_thread=run["thread_id"], sc_values=values)
    assert at.button(key=f"sc_save_{run['thread_id']}_1").disabled
    at = _open("scout-idea", sc_thread=run["thread_id"], sc_values=values,
               **{f"sc_kept_{run['thread_id']}_1": {"W1": True}})
    assert not at.button(key=f"sc_save_{run['thread_id']}_1").disabled


def test_the_other_search_page_keeps_the_waiting_table(tmp_db):                   # FB-140
    run, values = _pending()
    at = _open("scout-idea", sc_thread=run["thread_id"], sc_values=values)
    _goto(at, "scout-field")
    assert not at.exception and "sc_field_review" in _keys(at)
    assert not any((k or "").startswith("sc_save_") for k in _keys(at))
    _goto(at, "scout-idea")
    assert f"sc_save_{run['thread_id']}_1" in _keys(at)


def test_no_second_search_while_one_runs(tmp_db, monkeypatch):                    # FB-140
    run = sa.new_run("algorithm aversion", None, None, 0)
    job = {"job_id": "job-4a", "kind": "scout", "ref": run["thread_id"], "status": "running", "current": "",
           "done": 1, "total": 5, "elapsed": 1, "cancel": False, "log": []}
    monkeypatch.setattr(bg_jobs, "active", lambda kind=None, ref=None: dict(job) if kind == "scout" else None)
    monkeypatch.setattr(bg_jobs, "get", lambda job_id: dict(job))
    at = _open("scout-field")
    assert "sc_field_review" not in _keys(at) and "sc_busy_open" in _keys(at)


@pytest.mark.parametrize("language", LANG_NAMES)
def test_failed_search_is_translated_dismissible_and_keeps_the_criteria(tmp_db, monkeypatch, language):  # FB-144
    from ui.v2 import page_scout

    monkeypatch.setattr(jt, "radar_catalog", lambda: [])

    class Down:
        calls, cost_usd = 0, 0.0

        def get(self, path, params=None):
            raise RuntimeError("OpenAlex 503 for url ...?api_key=SECRET123")

    monkeypatch.setattr(page_scout, "_graph", lambda *a: sa.build_graph(
        "", client=Down(), checkpointer=sa.open_checkpointer(), abstract_fetch=lambda _: ""))
    at = _app()
    at.session_state["v2_lang"] = language
    _goto(at, "scout-field")
    at.multiselect(key="sc_field_quick_fields").set_value(["Marketing"])
    at.button(key="sc_field_review").click().run()
    at.button(key="sc_field_confirm").click().run()
    for _ in range(4):
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[language]["sc_fail_search"] in [e.value for e in at.error]
    assert "SECRET123" not in _all_text(at) + " ".join(c.value for c in at.code)
    assert "sc_chat" not in at.session_state
    assert at.multiselect(key="sc_field_quick_fields").value == ["Marketing"]
    at.button(key="sc_fail_dismiss").click().run()
    assert not at.error
    assert MISSING.split("{")[0] not in _all_text(at)


def test_the_criteria_are_asked_once(tmp_db, monkeypatch):                        # FB-145
    from ui.v2 import page_scout

    monkeypatch.setattr(jt, "radar_catalog", lambda: [])
    monkeypatch.setattr(page_scout, "_graph", lambda *a: sa.build_graph(
        "", client=object(), checkpointer=sa.open_checkpointer(), abstract_fetch=lambda _: ""))
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "scout-field")
    at.multiselect(key="sc_field_quick_fields").set_value(["Marketing"])
    at.button(key="sc_field_review").click().run()
    for _ in range(3):
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    form = at.get_by_key("sc_chat_form")
    assert any("Marketing" in m.value for m in form.markdown)            # a summary, not the same form again
    assert [e.label for e in form.expander] == [V2_TEXT[EN]["sc_field_change"]]
    assert V2_TEXT[EN]["sc_field_banner"] in [i.value for i in at.info]
    assert V2_TEXT[EN]["sc_kw_banner"] not in [i.value for i in at.info]
    assert store.list_runs()
