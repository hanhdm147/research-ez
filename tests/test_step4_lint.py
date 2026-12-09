"""Step 4, item 3: gap linter and card fields (spec tests 17-20). LOCKED."""

from __future__ import annotations

import pytest

from core import db
from core import scout_store as store


def _lint(**kw):
    from core import gap_lint

    return {i["code"] for i in gap_lint.lint(kw)}


def test_each_code_fires_and_neutral_text_is_clean():
    assert "first_study" in _lint(contribution="This is the first study of trust.")
    assert "first_study" in _lint(contribution="Đây là nghiên cứu đầu tiên về niềm tin.")
    assert "rarely_studied" in _lint(known="Little is known about it.")
    assert "rarely_studied" in _lint(known="Chủ đề này chưa được nghiên cứu.")
    assert "simple_addition" in _lint(contribution="We add a variable to the model.")
    assert _lint(contribution="Trust differs by task type in 12 studies.", rq_scope="How does trust differ?") == set()


def test_integrates_no_reason_needs_a_reason_word_in_the_same_sentence():
    assert "integrates_no_reason" in _lint(contribution="We integrate TAM and trust theory.")
    assert "integrates_no_reason" not in _lint(contribution="We integrate TAM and trust theory because TAM ignores risk.")
    assert "integrates_no_reason" in _lint(contribution="We combine two theories. This matters because of risk.")


def test_problem_boxes_are_linted_and_fields_are_reported():
    from core import gap_lint

    found = gap_lint.lint({"problem": {"pattern": "", "assumption": "", "tension": "Rarely studied so far", "alternative": ""}})
    assert found and found[0]["code"] == "rarely_studied" and "field" in found[0]


def test_context_only_and_pillar_count_follow_the_pillars():
    assert "context_only" in _lint(pillars=["context"])
    assert "context_only" not in _lint(pillars=["context", "theory"])
    assert "pillar_count" in _lint(pillars=[])
    assert "pillar_count" in _lint(pillars=["theory"])
    assert "pillar_count" not in _lint(pillars=["theory", "context"])
    assert "pillar_count" not in _lint(pillars=["theory", "context", "method"])
    assert "pillar_count" in _lint(pillars=["theory", "context", "method", "measurement"])


@pytest.mark.parametrize("tool", ["SmartPLS", "AMOS", "Stata", "EViews", "SPSS", "NVivo", "Mplus"])
def test_software_as_method(tool):
    assert "software_as_method" in _lint(contribution=f"Our method is {tool.lower()} analysis.", pillars=["theory", "method"])
    assert "software_as_method" not in _lint(contribution=f"Our method is {tool}ish analysis.", pillars=["theory", "method"])


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "cards.db"))
    db.init_db()


def test_cards_round_trip_new_fields_and_old_cards_read_back_empty(tmp_db):
    old = store.save_card({"title": "Old", "known": "k"})
    new = store.save_card({"title": "New", "cluster": "Personal", "pillars": ["theory", "context"],
                           "problem": {"pattern": "p", "assumption": "a", "tension": "t", "alternative": "x"}})
    cards = {c["card_id"]: c for c in store.list_cards()}
    assert cards[old]["cluster"] == "" and cards[old]["pillars"] == []
    assert cards[old]["problem"] == {"pattern": "", "assumption": "", "tension": "", "alternative": ""}
    assert cards[new]["cluster"] == "Personal" and cards[new]["pillars"] == ["theory", "context"]
    assert cards[new]["problem"]["tension"] == "t"
    store.save_card({"card_id": new, "title": "New", "cluster": "Other", "pillars": [], "problem": {}})
    again = {c["card_id"]: c for c in store.list_cards()}[new]
    assert again["cluster"] == "Other" and again["pillars"] == [] and again["problem"]["pattern"] == ""
