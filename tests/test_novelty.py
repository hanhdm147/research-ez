"""Tests for step 6c (core/novelty.py and its place in core/agent.py). OpenAlex and the LLM are
faked, the DB is temporary. No network.

Run from the project root:
    python -m pytest tests/test_novelty.py -q
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.agent as ag  # noqa: E402
import core.db as db  # noqa: E402
from core import novelty as nv  # noqa: E402
from core.llm import LLMUnavailable  # noqa: E402
from core.openalex import Client, OpenAlexError  # noqa: E402
from core.schema import GapCardText, NoveltyVerdict, NoveltyVerdicts, RouterAnswer  # noqa: E402

CARD = {"gap_id": "1:g", "title": "T", "description": "D", "research_question": "Q?", "x": "Transparency",
        "y": "Trust", "search_queries": ["transparency trust algorithm"]}
GAP = {"x": "Transparency", "y": "Trust", "params": {}}


def work(i, abstract="Some abstract text", doi=None):
    inverted = {w: [k] for k, w in enumerate(abstract.split())} if abstract else None
    return {"id": f"https://openalex.org/W{i}", "doi": f"https://doi.org/{doi or f'10.1000/p{i}'}", "title": f"Paper {i}",
            "publication_year": 2024, "abstract_inverted_index": inverted}


class FakeClient:
    def __init__(self, works=(), error=None, timed_out=False):
        self.works, self.error, self.timed_out = list(works), error, timed_out
        self.params, self.cost_usd = [], 0.0

    def get(self, path, params=None):
        self.params.append((path, params))
        if self.error:
            raise self.error
        self.cost_usd += 0.001
        return {"results": self.works, "meta": {"timed_out": self.timed_out}}


def judge(*verdicts):
    """Fake LLM: verdicts by position; a list of NoveltyVerdict may be passed instead."""
    calls = []

    def ask(prompt, schema):
        calls.append(prompt)
        return NoveltyVerdicts(verdicts=[v if isinstance(v, NoveltyVerdict) else NoveltyVerdict(n=i, verdict=v)
                                         for i, v in enumerate(verdicts, start=1)])
    ask.calls = calls
    return ask


def check(client, ask=None, card=CARD, known=frozenset()):
    return nv.check_card(card, GAP, ask or judge("unrelated", "unrelated", "unrelated"), client, set(known),
                         today="2026-12-01")


# ------------------------------------------------------------------ queries and search
@pytest.mark.parametrize("raw,clean", [('"trust" AND reliance*', "trust reliance"), ("a-b/c? NOT d~2", "a b c d 2"),
                                       ("", "")])
def test_clean_query_removes_operators(raw, clean):
    assert nv.clean_query(raw) == clean


def test_queries_limits_and_fallback():
    many = {**CARD, "search_queries": ["a b", "A B", "c d", "e f", "g h", "one"]}
    assert nv.queries_for(many, GAP) == ["a b", "c d", "e f"]
    long = {**CARD, "search_queries": ["w " * 30]}
    assert len(nv.queries_for(long, GAP)[0].split()) == nv.MAX_QUERY_WORDS
    none = {**CARD, "search_queries": []}
    assert nv.queries_for(none, GAP) == ["Transparency Trust"]
    moderator = {"x": "X1", "y": None, "params": {"missing_outcomes": ["Effort"], "moderator": "Age"}}
    assert nv.queries_for(none, moderator) == ["X1 Effort Age"]
    assert nv.queries_for(none, {"x": None, "y": None, "params": {}}) == []


def test_search_parameters_and_number_of_calls():
    c = FakeClient([work(1)])
    nv.search(c, ["a b", "c d"], set())
    assert [p[1]["search"] for p in c.params] == ["a b", "c d"] and all(p[0] == "/works" for p in c.params)
    assert all(p[1]["per_page"] == nv.PER_QUERY for p in c.params)


def test_search_drops_repeats_and_library_papers():
    c = FakeClient([work(1), work(2, doi="10.1000/mine"), work(1)])
    found = nv.search(c, ["a b", "c d"], {"10.1000/mine"})["found"]
    assert [f["openalex_id"] for f in found] == ["W1"]


# ------------------------------------------------------------------ label
@pytest.mark.parametrize("verdicts,n,incomplete,label", [
    ({1: "same", 2: "similar"}, 2, False, "maybe_done"), ({1: "similar"}, 1, False, "partly_done"),
    ({1: "unrelated"}, 3, False, "looks_new"), ({1: "unrelated"}, 2, False, "not_checked"),
    ({1: "unrelated"}, 9, True, "not_checked"), ({}, 0, False, "not_checked")])
def test_label_rules(verdicts, n, incomplete, label):
    assert nv.label_of(verdicts, n, incomplete) == label


def test_looks_new_says_how_many_and_when():
    r = check(FakeClient([work(i) for i in range(1, 4)]))
    assert r["novelty_label"] == "looks_new" and r["related_papers"] == []
    assert (r["novelty"]["n_read"], r["novelty"]["n_found"], r["novelty"]["searched_on"]) == (3, 3, "2026-12-01")
    assert r["novelty"]["cost_usd"] == 0.001


def test_related_papers_come_from_openalex_same_first():
    r = check(FakeClient([work(1), work(2), work(3)]), judge("similar", "unrelated", "same"))
    assert r["novelty_label"] == "maybe_done"
    assert [(p["openalex_id"], p["verdict"]) for p in r["related_papers"]] == [("W3", "same"), ("W1", "similar")]
    assert "abstract" not in r["related_papers"][0]


def test_invented_paper_numbers_are_ignored():
    ask = judge(NoveltyVerdict(n=99, verdict="same"), NoveltyVerdict(n=0, verdict="same"),
                NoveltyVerdict(n=1, verdict="unrelated"), NoveltyVerdict(n=1, verdict="same"))
    r = check(FakeClient([work(1), work(2), work(3)]), ask)
    assert r["novelty_label"] == "not_checked" and r["novelty"]["n_read"] == 1 and r["related_papers"] == []


def test_papers_without_abstract_are_not_read():
    ask = judge("unrelated", "unrelated", "unrelated")
    r = check(FakeClient([work(1, abstract=""), work(2), work(3), work(4)]), ask)
    assert r["novelty"]["n_found"] == 4 and r["novelty"]["n_read"] == 3 and "Paper 1 " not in ask.calls[0]


def test_abstracts_are_capped():
    ask = judge()
    nv.check_card(CARD, GAP, ask, FakeClient([work(i, "word " * 900) for i in range(1, 11)]), set())
    assert len(ask.calls[0]) < 10 * (nv.MAX_ABSTRACT_CHARS + 100) + 1500


@pytest.mark.parametrize("client,ask,reason", [
    (None, None, "no_key"),
    (FakeClient(error=OpenAlexError("budget")), None, "openalex_budget"),
    (FakeClient([]), None, "no_abstract"),
    (FakeClient(error=ValueError("not JSON")), None, "openalex_answer"),
    (FakeClient([work(1), work(2)]), None, "too_few"),
    (FakeClient([work(i) for i in range(1, 5)], timed_out=True), None, "incomplete")])
def test_problems_give_not_checked_with_a_reason(client, ask, reason):
    r = check(client, ask)
    assert r["novelty_label"] == "not_checked" and r["novelty"]["reason"] == reason


def test_llm_down_gives_not_checked():
    def down(prompt, schema):
        raise LLMUnavailable("down")
    r = check(FakeClient([work(1)]), down)
    assert r["novelty_label"] == "not_checked" and r["novelty"]["reason"] == "llm_unavailable"


def test_real_client_is_used_with_the_documented_request(monkeypatch):
    seen = []

    class Session:
        def get(self, url, params=None, timeout=None):
            seen.append((url, params))

            class R:
                status_code = 200

                @staticmethod
                def json():
                    return {"results": [work(1), work(2), work(3)], "meta": {"cost_usd": 0.001}}
            return R()
    client = Client("fake", session=Session())
    r = check(client)
    assert r["novelty_label"] == "looks_new" and r["novelty"]["cost_usd"] == 0.001
    assert seen[0][0].endswith("/works") and seen[0][1]["search"] and seen[0][1]["api_key"] == "fake"


# ------------------------------------------------------------------ inside the agent
DATA = {"tests": [{"x": "Transparency", "y": "Trust"}], "contexts": {}, "pages": [], "paper_years": {},
        "approved_citekeys": []}


def gap(n):
    return {"gap_id": f"1:g{n}", "type": 1, "type_code": "c", "reason_code": "r", "x": "Transparency", "y": "Trust",
            "params": {}, "strength": "high", "n_tests": 2, "n_papers": 2, "score": 10.0 - n,
            "evidence": [{"citekey": "Kim_2023", "page": 5, "quote": "Quote.", "verify_status": "VERIFIED"}]}


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(ag, "PROVENANCE_LOCK", False)   # fake gaps share one pair; the lock is tested in test_agent.py
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    db.init_db()

    def _run(labels, cards=None, n_gaps=1):
        """labels: what the critic says, call after call (the last one repeats)."""
        monkeypatch.setattr(ag, "find_gaps", lambda *a, **k: [gap(i) for i in range(1, n_gaps + 1)])
        log = {"prompts": [], "critic": 0}
        texts = list(cards or [])

        def ask(prompt, schema):
            if schema is RouterAnswer:
                return RouterAnswer(x="Transparency", y="Trust")
            log["prompts"].append(prompt)
            item = texts.pop(0) if texts else None
            if isinstance(item, Exception):
                raise item
            return item or GapCardText(title=f"T{len(log['prompts'])}", description="D", research_question="Q?")

        def critic(card, g):
            label = labels[min(log["critic"], len(labels) - 1)]
            log["critic"] += 1
            return {"novelty_label": label, "novelty": {}, "related_papers": [{"title": "Outside", "year": 2024}]}
        g = ag.build_agent(ask, ag.open_checkpointer(), inputs=lambda: DATA, critic=critic)
        return ag.start(g, "q", "t"), log
    return _run


def test_critic_runs_before_the_reviewer(run):
    r, log = run(["looks_new"])
    assert r["pending"]["card"]["novelty_label"] == "looks_new" and log["critic"] == 1


def test_red_card_is_narrowed_once(run):
    r, log = run(["maybe_done", "partly_done"])
    assert len(log["prompts"]) == 2 and "Outside (2024)" in log["prompts"][1] and log["critic"] == 2
    assert [(c["title"], c["novelty_label"]) for c in r["cards"]] == [("T2", "partly_done")]


def test_still_red_card_is_shown_not_looped(run):
    r, log = run(["maybe_done"])
    assert log["critic"] == 2 and len(r["cards"]) == 1
    assert r["pending"]["card"]["novelty_label"] == "maybe_done"


def test_each_gap_gets_its_own_rewrite(run):
    r, log = run(["maybe_done"], n_gaps=3)
    assert log["critic"] == 6 and len(r["cards"]) == 3


@pytest.mark.parametrize("bad", [LLMUnavailable("down"),
                                 GapCardText(title="T", description="Smith (2019) did.", research_question="Q?")])
def test_failed_rewrite_keeps_the_first_card(run, bad):
    first = GapCardText(title="First", description="D", research_question="Q?")
    r, _ = run(["maybe_done"], cards=[first] + [bad] * 5)
    assert [(c["title"], c["novelty_label"]) for c in r["cards"]] == [("First", "maybe_done")]
    assert r["pending"]["card"]["title"] == "First" and r["skipped"] == []


@pytest.mark.parametrize("label", ["looks_new", "partly_done", "not_checked"])
def test_other_labels_are_not_rewritten(run, label):
    r, log = run([label])
    assert len(log["prompts"]) == 1 and r["cards"][0]["novelty_label"] == label


def test_label_and_related_papers_are_saved(run, monkeypatch):
    r, _ = run(["partly_done"])
    card = r["pending"]["card"]
    assert db.save_approved_gap({**card, "status": "approved"}, "q")
    saved = db.list_approved_gaps()[0]
    assert saved["novelty_label"] == "partly_done" and saved["card"]["related_papers"][0]["title"] == "Outside"


def test_make_critic_without_key():
    c = nv.make_critic(judge(), None, set)
    assert c(CARD, GAP)["novelty"]["reason"] == "no_key"
