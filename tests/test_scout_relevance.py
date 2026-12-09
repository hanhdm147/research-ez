"""FB-97 (Hân 2026-12-05): search relevance. Anchored queries, topic-match ranking and intake invariants.
Tests T1-T6 of exports/external_ai_search_relevance.md (= T1-T3 of docs/specs/archive/scout-ux-2.md), written by
Hân's external AI and adapted to the real test helpers. Offline: fake LLM and fake OpenAlex client."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import journal_tiers as jt, scout_agent as sa, scout_relevance as sr, scout_search as ss  # noqa: E402
from test_scout import FakeClient, _graph, _work, tmp_db  # noqa: E402,F401

IDEA_VI = "tôi muốn tìm hiểu về các hướng nghiên cứu mới trong du lịch tâm linh"
ANCHORED = ("spiritual tourism", "religious tourism", "pilgrimage")


class FailingRunAsk:
    """The intake answer of the failing run of 2026-12-05 (run Rfa3026b0da) plus the new anchor fields."""

    def __call__(self, prompt, schema):
        if schema is sa.IdeaPlan:
            return sa.IdeaPlan(
                anchor="spiritual tourism", synonyms=["religious tourism", "pilgrimage"], facets=[],
                title="Digital Transformation in Spiritual Tourism Research",
                phenomenon="Integration of digital technologies into spiritual tourism.",
                concepts=["technology acceptance", "sustainable tourism management", "visitor experience",
                          "digital transformation"],
                queries=['"technology acceptance"', '"spiritual tourism" "digital transformation"',
                         '"sacred sites" "technology acceptance"', '"religious tourism" "visitor experience"',
                         '"pilgrimage management" "information systems"'])
        if schema is sa.Drafts:
            return sa.Drafts(items=[])
        raise AssertionError(schema)


class OldShapeAsk:
    """An intake answer without the anchor / synonyms / facets fields (the shape before FB-97)."""

    def __init__(self, with_concepts: bool = True):
        self.with_concepts = with_concepts

    def __call__(self, prompt, schema):
        if schema is sa.IdeaPlan:
            return sa.IdeaPlan(title="Algorithm aversion", phenomenon="People avoid algorithms.",
                               concepts=["algorithm aversion", "algorithm appreciation"] if self.with_concepts else [],
                               queries=['"algorithm aversion"', '"algorithm appreciation"'])
        if schema is sa.Drafts:
            return sa.Drafts(items=[])
        raise AssertionError(schema)


@pytest.fixture
def no_quartiles(monkeypatch):
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)


def _run(idea, ask, client, *, confirm=False, selected=None):
    graph = _graph(ask, client)
    run = sa.new_run(idea, 2015, 2026, 0)
    state = sa.start(graph, run)
    assert state["__pending__"]["kind"] == "keywords"
    assert not client.log
    if confirm:
        return sa.resume_keywords(graph, run["thread_id"], selected or state["__pending__"]["options"])
    return state


def _searches(client):
    return [p for path, p in client.log if path == "/works" and "search" in p and "group_by" not in p]


def test_t1_every_openalex_query_is_anchored_basket_included(tmp_db, no_quartiles):
    client = FakeClient()
    st = _run(IDEA_VI, FailingRunAsk(), client, confirm=True)
    calls = _searches(client)
    assert calls
    for params in calls:
        q = params["search"].lower()
        assert any(term in q for term in ANCHORED), params
        assert '"technology acceptance"' not in q
    basket = [p for p in calls if "primary_location.source.id" in p.get("filter", "")]
    assert basket and basket[0]["search"] == '"spiritual tourism"'
    assert st["queries"][0] == '"spiritual tourism"'


def _abstract(text):
    return {tok: [pos] for pos, tok in enumerate(text.split())}


def test_t2_on_topic_papers_beat_cited_off_topic_tier1():
    off = [_work(i, f"Unified theory of technology acceptance study {i}", "MIS Quarterly",
                 ["ft50", "utd24", "abdc-a-star"], 2023, 1000 + i * 100, rel=500.0 + i) for i in range(1, 21)]
    specs = [(101, "Spiritual tourism experiences and wellbeing", "We examine spiritual tourism."),
             (102, "Managing visitor experience at religious heritage sites",
              "This study explores religious tourism and sacred heritage."),
             (103, "Pilgrimage motivations along ancient trails", "Pilgrims seek transformation in modern pilgrimage."),
             (104, "Faith-based tourism destination loyalty", "Faith-based tourism has grown rapidly."),
             (105, "Wellbeing among modern pilgrims in Asia", "Qualitative interviews with pilgrim visitors.")]
    on = []
    for idx, title, abstract in specs:
        w = _work(idx, title, "Tourism Management", ["norway-2"], 2019, 15, rel=15.0)
        w["abstract_inverted_index"] = _abstract(abstract)
        on.append(w)
    rows = [ss.to_row(w, 0) for w in off + on]
    for r in rows:
        r["tier_tier"] = 1 if r["journal"] == "MIS Quarterly" else 2
    ranked = ss.score(rows, 2015, 2026, anchor="spiritual tourism",
                      synonyms=["religious tourism", "pilgrimage", "faith-based tourism"])
    assert {r["openalex_id"] for r in ranked[:5]} == {f"W{i}" for i, _, _ in specs}
    for r in ranked[:5]:
        assert r["on_topic"] is True and 0 < r["topic_match"] <= 1 and r["matched_terms"]
        assert "off_topic" not in r["badges"]
    for r in ranked[5:]:
        assert r["on_topic"] is False and r["topic_match"] == 0.0 and "off_topic" in r["badges"]


def test_t3_anchor_survives_drifting_concepts_and_feeds_mimi(tmp_db, no_quartiles, monkeypatch):
    terms = []

    def fake_trend(client, term):
        terms.append(term)
        raise RuntimeError("offline")          # trends are optional: the run goes on

    monkeypatch.setattr(sa.tr, "paper_trend", fake_trend)
    st = _run(
        IDEA_VI, FailingRunAsk(), FakeClient(), confirm=True,
        selected=['"spiritual tourism"', '"spiritual tourism" "digital transformation"'],
    )
    assert st["anchor"] == "spiritual tourism" and st["concepts"][0] == "spiritual tourism"
    assert terms and terms[0] == "spiritual tourism digital transformation"
    hand_off = [e for e in st["log"] if e["code"] == "sc_hand_off" and e["params"].get("to") == "mimi"]
    assert hand_off[0]["params"]["term"] == "spiritual tourism"


def test_t4_no_llm_proposes_the_idea_for_confirmation(tmp_db, no_quartiles):
    st = _run("algorithm aversion in hiring", None, FakeClient())
    assert st["queries"] == ["algorithm aversion in hiring"]
    assert st["anchor"] == "algorithm aversion in hiring" and st["concepts"] == ["algorithm aversion in hiring"]


def test_t5_broadening_keeps_the_anchor():
    used = ['"spiritual tourism"', '"spiritual tourism" "visitor experience"', '"religious tourism"']
    wider = sa.broaden_queries(["technology acceptance", "digital transformation"], used, anchor="spiritual tourism",
                               synonyms=["religious tourism", "pilgrimage"], facets=["visitor experience"])
    assert wider
    for q in wider:
        ql = q.lower()
        assert any(t in ql for t in ANCHORED), q
        assert "technology acceptance" not in ql and ql not in {u.lower() for u in used}


@pytest.mark.parametrize("with_concepts,anchor", [(True, "algorithm aversion"), (False, "Algorithm aversion")])
def test_t6_old_answer_shape_falls_back(tmp_db, no_quartiles, with_concepts, anchor):
    st = _run("algorithm aversion in hiring", OldShapeAsk(with_concepts), FakeClient())
    assert st["anchor"] == anchor and st["concepts"][0] == anchor
    assert st["queries"][0].lower() == f'"{anchor.lower()}"'


def test_stemmer_and_phrase_window():
    """Light stemmer and the "no one-word match of a two-word anchor" rule."""
    assert sr._stem("pilgrimage") == sr._stem("pilgrims") == "pilgrim"
    assert sr.compute_topic_match("Short-form video addiction", "", "short video addiction")["on_topic"]
    assert not sr.compute_topic_match("Tourism and technology", "", "spiritual tourism")["on_topic"]
    assert sr.is_meta_term("new research directions") and not sr.is_meta_term("spiritual tourism")
    q = sr.build_anchored_queries("spiritual tourism", ["pilgrimage"], ["visitor experience"],
                                  ['"technology acceptance"', 'religious NOT pilgrimage'])
    assert q[0] == '"spiritual tourism"' and all("spiritual tourism" in x or "pilgrimage" in x for x in q)
