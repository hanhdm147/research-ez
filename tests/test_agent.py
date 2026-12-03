"""Tests for step 6b-1 (core/agent.py): LangGraph agent with a fake LLM, a temporary DB and
made-up gaps. No network.

Run from the project root:
    python -m pytest tests/test_agent.py -q
"""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.agent as ag  # noqa: E402
import core.db as db  # noqa: E402
from core.llm import LLMUnavailable  # noqa: E402
from core.schema import GapCardText, RouterAnswer  # noqa: E402

TRUST, RELY, TRANSP = "Trust", "Reliance", "Transparency"


def make_gap(n, gtype=1, x=TRANSP, y=TRUST, quote="Results differ on page five.", strength="high", **params):
    return {"gap_id": f"{gtype}:gap{n}", "type": gtype, "type_code": "code", "reason_code": "reason", "x": x,
            "y": y, "params": params, "strength": strength, "n_tests": 2, "n_papers": 2, "score": 10.0 - n,
            "evidence": [{"citekey": "Kim_2023", "page": 5, "quote": quote, "verify_status": "VERIFIED"},
                         {"citekey": "Kim_2023", "page": 5, "quote": quote, "verify_status": "VERIFIED"},
                         {"citekey": "Liu_2026", "page": 7, "quote": "Bad quote", "verify_status": "UNVERIFIED"}]}


DATA = {"tests": [{"x": TRANSP, "y": TRUST}, {"x": TRUST, "y": RELY}], "contexts": {}, "pages": [],
        "paper_years": {}, "approved_citekeys": []}


class FakeLLM:
    """Answers the router with `route`; writes cards from `cards` (last one repeats)."""

    def __init__(self, route=None, cards=None, fail=()):
        self.route = route or RouterAnswer(x=TRANSP, y=TRUST)
        self.cards = list(cards or [GapCardText(title="T", description="D", research_question="Q?")])
        self.fail = set(fail)
        self.prompts = []

    def __call__(self, prompt, schema):
        kind = "router" if schema is RouterAnswer else "card"
        self.prompts.append((kind, prompt))
        if kind in self.fail:
            raise LLMUnavailable("down")
        if kind == "router":
            return self.route
        return self.cards.pop(0) if len(self.cards) > 1 else self.cards[0]

    def n(self, kind):
        return sum(1 for k, _ in self.prompts if k == kind)


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    return tmp_path


def agent(monkeypatch, llm, gaps, saver=None, lock=False, **kwargs):
    monkeypatch.setattr(ag, "find_gaps", lambda *a, **k: gaps)
    monkeypatch.setattr(ag, "PROVENANCE_LOCK", lock)   # the made-up gaps share one pair; lock tested apart
    return ag.build_agent(llm, saver or ag.open_checkpointer(), inputs=lambda: DATA, **kwargs)


def ok(gid, **extra):
    return {"decision": "approve", "gap_id": gid, **extra}


# ------------------------------------------------------------------ 1. at most 3 cards, one by one
def test_top3_reviewed_one_by_one(temp_db, monkeypatch):
    llm = FakeLLM()
    g = agent(monkeypatch, llm, [make_gap(i) for i in range(1, 6)])
    r = ag.start(g, "Transparency and trust?", "t")
    assert [c["gap_id"] for c in r["cards"]] == ["1:gap1", "1:gap2", "1:gap3"]
    assert llm.n("card") == 3 and db.list_approved_gaps() == []
    for i in (1, 2, 3):
        assert r["pending"]["card"]["gap_id"] == f"1:gap{i}"
        r = ag.resume(g, "t", ok(f"1:gap{i}"))
    assert r["pending"] is None and len(r["cards"]) == 3
    assert [a["gap_id"] for a in db.list_approved_gaps()] == ["1:gap1", "1:gap2", "1:gap3"]


def test_no_gap_says_not_found(temp_db, monkeypatch):
    llm = FakeLLM()
    r = ag.start(agent(monkeypatch, llm, []), "Transparency?", "t")
    assert r["outcome"] == "not_found" and r["cards"] == [] and llm.n("card") == 0


# ------------------------------------------------------------------ 2. router
def test_clarify_is_asked_once(temp_db, monkeypatch):
    llm = FakeLLM(route=RouterAnswer(keywords=["differ"]))
    g = agent(monkeypatch, llm, [make_gap(1)])
    r = ag.start(g, "What is missing?", "t")
    assert r["pending"]["kind"] == "clarify" and llm.n("card") == 0
    r = ag.resume(g, "t", {"text": "anything"})
    assert r["pending"]["kind"] == "approval" and llm.n("router") == 2


def test_evaluation_mode_never_asks(temp_db, monkeypatch):
    llm = FakeLLM(route=RouterAnswer(keywords=["differ"]))
    r = ag.start(agent(monkeypatch, llm, [make_gap(1)]), "What is missing?", "t", allow_ask=False)
    assert r["pending"]["kind"] == "approval"


@pytest.mark.parametrize("gap_type", [7])        # type 6 has a finder since batch 2, type 4 since FB-13
def test_unsupported_types_are_reported(temp_db, monkeypatch, gap_type):
    llm = FakeLLM(route=RouterAnswer(gap_types=[gap_type], x=TRUST))
    r = ag.start(agent(monkeypatch, llm, [make_gap(1)]), "q", "t")
    assert r["outcome"] == "unsupported_type" and r["route"]["unsupported"] == [gap_type]
    assert llm.n("card") == 0 and r["pending"] is None


def test_supported_type_next_to_unsupported_still_runs(temp_db, monkeypatch):
    llm = FakeLLM(route=RouterAnswer(gap_types=[1, 7], x=TRUST))
    r = ag.start(agent(monkeypatch, llm, [make_gap(1), make_gap(2, gtype=8)]), "q", "t")
    assert [c["gap_type"] for c in r["cards"]] == [1] and r["route"]["unsupported"] == [7]


def test_invented_constructs_are_dropped():
    route = ag.clean_route(RouterAnswer(x="Invented", y="Other"), "does trust change reliance?", [TRUST, RELY])
    assert (route["x"], route["y"]) == (TRUST, RELY)
    assert ag.clean_route(None, "nothing known", [TRUST])["x"] is None


def test_unlinked_author_statement_is_found_by_keyword():
    gap = make_gap(1, gtype=8, x=None, y=None, quote="Future research could study gig workers.")
    other = make_gap(2, gtype=8, x=None, y=None, quote="One limitation is the lab setting.")
    assert ag.rank_gaps([other, gap], {"x": None, "y": None, "keywords": ["gig workers"]}) == [gap]


def test_moderator_gap_without_y_matches_by_params():
    gap = make_gap(1, gtype=2, y=None, moderator="Experience", covered_outcomes=[TRUST], missing_outcomes=[RELY])
    assert ag.rank_gaps([gap], {"x": RELY, "y": None, "keywords": []}) == [gap]


def test_router_works_without_llm(temp_db, monkeypatch):
    llm = FakeLLM(fail={"router"})
    r = ag.start(agent(monkeypatch, llm, [make_gap(1)]), "Does Transparency change Trust?", "t")
    assert (r["route"]["x"], r["route"]["y"]) == (TRANSP, TRUST)
    assert r["pending"]["kind"] == "approval"


# ------------------------------------------------------------------ 3. approve / edit / reject
def test_edit_changes_text_only(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1)])
    card = ag.start(g, "q", "t")["pending"]["card"]
    r = ag.resume(g, "t", {"decision": "edit", "gap_id": card["gap_id"],
                           "card": {"title": "New title", "citations": [], "gap_type": 8}})
    saved = db.list_approved_gaps()
    assert r["pending"] is None and len(saved) == 1
    assert saved[0]["title"] == "New title" and saved[0]["status"] == "edited"
    assert saved[0]["gap_type"] == 1 and saved[0]["card"]["citations"] == card["citations"]


def test_empty_edit_asks_again(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1)])
    ag.start(g, "q", "t")
    r = ag.resume(g, "t", {"decision": "edit", "gap_id": "1:gap1", "card": {"title": "  "}})
    assert r["pending"]["card"]["gap_id"] == "1:gap1" and db.list_approved_gaps() == []


def test_repeated_resume_saves_once_and_never_the_next_card(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1), make_gap(2)])
    ag.start(g, "q", "t")
    ag.resume(g, "t", ok("1:gap1"))
    r = ag.resume(g, "t", ok("1:gap1"))      # second click on the same button
    assert r["pending"]["card"]["gap_id"] == "1:gap2"
    assert [a["gap_id"] for a in db.list_approved_gaps()] == ["1:gap1"]
    ag.resume(g, "t", ok("1:gap2"))
    ag.resume(g, "t", ok("1:gap2"))          # nothing pending any more
    assert len(db.list_approved_gaps()) == 2


def test_same_gap_in_two_threads_is_stored_once(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1)])
    ag.start(g, "q", "a")
    ag.start(g, "q", "b")
    assert ag.resume(g, "a", ok("1:gap1"))["saved"] == ["1:gap1"]
    assert ag.resume(g, "b", ok("1:gap1"))["saved"] == []
    assert len(db.list_approved_gaps()) == 1


def test_reject_takes_the_next_gap_then_stops(temp_db, monkeypatch):
    llm = FakeLLM()
    g = agent(monkeypatch, llm, [make_gap(i) for i in range(1, 5)])
    ag.start(g, "q", "t")
    r = ag.resume(g, "t", {"decision": "reject", "gap_id": "1:gap1"})
    assert r["cards"][-1]["gap_id"] == "1:gap4" and llm.n("card") == 4
    for i in (2, 3, 4):
        assert r["pending"]["card"]["gap_id"] == f"1:gap{i}"
        r = ag.resume(g, "t", {"decision": "reject", "gap_id": f"1:gap{i}"})
    assert r["pending"] is None and db.list_approved_gaps() == [] and llm.n("card") == 4


def test_unknown_decision_changes_nothing(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1)])
    ag.start(g, "q", "t")
    assert ag.resume(g, "t", {"decision": "maybe", "gap_id": "1:gap1"})["pending"]["kind"] == "approval"
    assert db.list_approved_gaps() == []


def test_nothing_is_saved_before_a_decision(temp_db, monkeypatch):
    ag.start(agent(monkeypatch, FakeLLM(), [make_gap(1)]), "q", "t")
    assert db.list_approved_gaps() == []


# ------------------------------------------------------------------ 4. restart
def test_pending_review_survives_restart(temp_db, monkeypatch):
    path = str(temp_db / "ck.db")
    saver = ag.open_checkpointer(path)
    llm = FakeLLM()
    ag.start(agent(monkeypatch, llm, [make_gap(1), make_gap(2)], saver), "q", "t")
    saver.conn.close()                         # the app is closed
    llm2, saver2 = FakeLLM(), ag.open_checkpointer(path)
    g2 = agent(monkeypatch, llm2, [], saver2)  # the gaps are in the checkpoint, not recomputed
    assert ag.pending(g2, "t")["card"]["gap_id"] == "1:gap1"
    r = ag.resume(g2, "t", ok("1:gap1"))
    assert r["pending"]["card"]["gap_id"] == "1:gap2" and llm2.prompts == []
    saver2.conn.close()
    assert len(db.list_approved_gaps()) == 1


def test_checkpoints_are_kept_out_of_the_project_db(temp_db, monkeypatch):
    ag.start(agent(monkeypatch, FakeLLM(), [make_gap(1)]), "q", "t")
    assert (temp_db / ag.CHECKPOINT_NAME).exists()
    tables = {r[0] for r in sqlite3.connect(db.DB_PATH).execute("SELECT name FROM sqlite_master")}
    assert "approved_gaps" in tables and "checkpoints" not in tables


# ------------------------------------------------------------------ 5. citations and retries
def test_citations_equal_the_evidence(temp_db, monkeypatch):
    gap = make_gap(1)
    card = ag.start(agent(monkeypatch, FakeLLM(), [gap]), "q", "t")["cards"][0]
    assert card["citations"] == [{"citekey": "Kim_2023", "page": 5, "quote": "Results differ on page five."}]
    assert card["novelty_label"] == "not_checked" and card["related_papers"] == []
    for f in ("title", "gap_type", "description", "research_question"):
        assert card[f]


BAD = GapCardText(title="T", description="Smith et al. (2019) found it.", research_question="Q?")
GOOD = GapCardText(title="T", description="Kim et al. (2023) found it.", research_question="Q?")


def test_invented_paper_is_refused_then_rewritten(temp_db, monkeypatch):
    llm = FakeLLM(cards=[BAD, GOOD])
    r = ag.start(agent(monkeypatch, llm, [make_gap(1)]), "q", "t")
    assert len(r["cards"]) == 1 and llm.n("card") == 2
    assert "unknown_paper" in llm.prompts[-1][1]


def test_limits_are_the_agreed_ones():
    assert (ag.TOP_K, ag.MAX_RETRIES, ag.MAX_SKIPPED) == (3, 2, 3)


def test_write_card_stops_after_two_retries(temp_db, monkeypatch):
    llm = FakeLLM(cards=[BAD])
    r = ag.start(agent(monkeypatch, llm, [make_gap(1)]), "q", "t")
    assert llm.n("card") == 1 + ag.MAX_RETRIES
    assert r["cards"] == [] and r["skipped"] == [{"gap_id": "1:gap1", "problem": "unknown_paper"}]


def test_unwritable_gaps_do_not_burn_the_quota(temp_db, monkeypatch):
    llm = FakeLLM(cards=[BAD])
    r = ag.start(agent(monkeypatch, llm, [make_gap(i) for i in range(1, 20)]), "q", "t")
    assert len(r["skipped"]) == ag.MAX_SKIPPED and llm.n("card") == ag.MAX_SKIPPED * (1 + ag.MAX_RETRIES)


def test_gap_without_usable_citation_is_skipped(temp_db, monkeypatch):
    bad = make_gap(1)
    bad["evidence"] = [{"citekey": "Kim_2023", "page": None, "quote": "x"}]
    llm = FakeLLM()
    r = ag.start(agent(monkeypatch, llm, [bad, make_gap(2)]), "q", "t")
    assert r["skipped"][0]["problem"] == "no_citation"
    assert [c["gap_id"] for c in r["cards"]] == ["1:gap2"] and llm.n("card") == 1


def test_llm_down_stops_after_one_call(temp_db, monkeypatch):
    llm = FakeLLM(fail={"card"})
    r = ag.start(agent(monkeypatch, llm, [make_gap(i) for i in range(1, 5)]), "q", "t")
    assert r["outcome"] == "llm_unavailable" and llm.n("card") == 1 and r["pending"] is None


@pytest.mark.parametrize("text,code", [
    ("Evidence is mixed.", ""), ("Kim_2023 reports it.", ""), ("Kim and Lee (2023) report it.", ""),
    ("In 2023 results were mixed.", ""), ("Smith (2019) reports it.", "unknown_paper"),
    ("Doe_2020 reports it.", "unknown_paper"), ("", "empty_field")])
def test_check_draft(text, code):
    draft = {"title": "T", "description": text, "research_question": "Q?"}
    assert ag.check_draft(draft, [{"citekey": "Kim_2023", "page": 1, "quote": "q"}]) == code


# ------------------------------------------------------------------ critic hook, real finders
def test_critic_slot_can_be_replaced(temp_db, monkeypatch):
    g = agent(monkeypatch, FakeLLM(), [make_gap(1)],
              critic=lambda card, gap: {"novelty_label": "looks_new", "related_papers": [{"doi": "x"}]})
    card = ag.start(g, "q", "t")["pending"]["card"]
    assert card["novelty_label"] == "looks_new" and card["related_papers"] == [{"doi": "x"}]


def test_real_finders_on_a_temporary_db(temp_db):
    conn = db.get_connection()
    for i, form in enumerate(("linear_positive", "linear_negative", "linear_positive"), start=1):   # >= 3 papers (FB-13)
        key = f"P{i}_2020"
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES (?, ?, 2020)", (key, key + ".pdf"))
        conn.execute("INSERT INTO relationships (citekey, row_no, iv, iv_measure, dv, dv_measure, functional_form, "
                     "structural_role, page, quote, approved, verify_status) "
                     "VALUES (?, 1, 'Transp', 'm', 'Tr', 'n', ?, 'direct', 3, ?, 1, 'VERIFIED')",
                     (key, form, f"Finding {i}."))
    conn.commit()
    conn.close()
    from core.normalize import var_key
    db.save_variables([
        {"var_key": var_key(n, m), "raw_name": n, "measure": m, "construct": c, "polarity": 1,
         "status": "confirmed", "source": "user", "ai_definition": ""}
        for n, m, c in (("Transp", "m", TRANSP), ("Tr", "n", TRUST))])
    text = GapCardText(title="Transparency and Trust", description="D.",
                       research_question="Why does Transparency affect Trust?")
    g = ag.build_agent(FakeLLM(route=RouterAnswer(x=TRANSP, y=TRUST), cards=[text]), ag.open_checkpointer())
    r = ag.start(g, "q", "t")
    card = r["pending"]["card"]
    assert card["gap_type"] == 1 and {c["citekey"] for c in card["citations"]} == {"P1_2020", "P2_2020", "P3_2020"}
    assert card["evidence_pack"]["counts"]["direct"] == 3          # FB-15: the pack rides on the card
    json.dumps(r["cards"])          # plain data only


def test_core_agent_has_no_hard_coded_model():
    text = (ROOT / "core" / "agent.py").read_text(encoding="utf-8")
    assert ":free" not in text and "gemini-" not in text


# ------------------------------------------------------------------ FB-14 provenance lock / FB-15 pack
def test_dedupe_pairs_merges_reasons_and_attaches_pack():
    tests = [{"x": TRANSP, "y": TRUST, "role": "direct", "citekey": "A_2020", "page": 3, "sign": "+", "quote": "q1"},
             {"x": TRANSP, "y": TRUST, "role": "mediation", "mediator": RELY, "citekey": "B_2021", "page": 4,
              "sign": "+", "quote": "q2"},
             {"x": TRANSP, "y": TRUST, "role": "moderation", "moderators": ["Age"], "citekey": "C_2022",
              "page": 5, "sign": "+", "quote": "q3"}]
    q = ag.dedupe_pairs([make_gap(1), make_gap(2, gtype=6), make_gap(3, x=RELY)], tests)
    assert [g["gap_id"] for g in q] == ["1:gap1", "1:gap3"]
    assert q[0]["also"] == ["6:reason"]
    assert q[0]["pack"]["counts"] == {"direct": 1, "mediated": 1, "moderated": 1, "legs": 0}


def test_check_draft_provenance_lock():
    gap = {"x": "Perceived Enjoyment", "y": "Use Intention", "pack": {"counts": {"direct": 0, "mediated": 1}}}
    good = {"title": "Perceived enjoyment and use intention in GenAI travel", "description": "D.",
            "research_question": "How does enjoyment shape use intention?"}
    assert ag.check_draft(good, [], gap) == ""
    off = dict(good, title="Trust in chatbots", research_question="Does trust matter?")
    assert ag.check_draft(off, [], gap) == "pair_missing"
    claim = dict(good, description="This link has not been tested in tourism.")
    assert ag.check_draft(claim, [], gap) == "contradicts_library"
    assert ag.check_draft(claim, [], {"x": "Perceived Enjoyment", "y": "Use Intention", "pack": {"counts": {}}}) == ""
