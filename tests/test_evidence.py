"""Tests for core/evidence.py: the X -> Y evidence card. No AI; made-up data with known answers.

Run from the project root:
    python -m pytest tests/test_evidence.py -q

Made-up data (approved; quote VERIFIED unless noted; country from paper_info.country_or_context):
  A_2018 (United States)  Explanation -> Trust (survey)            positive, OLS, main
  A_2018                  Explanation -> Trust (survey)            not significant, robustness
  A_2018                  Error rate (Accuracy, polarity -1) -> Trust   negative -> + after the flip
  B_2019 (US adults)      Explanation -> Trust (trust game)        not significant, ANOVA, PAGE_FIXED
  B_2019                  Trust -> Effort                          positive
  C_2022 (Vietnam)        Trust -> Reliance                        positive
  C_2022                  Reliance -> Trust                        positive (reverse direction)
  D_2023 (no context)     Explanation -> Trust (survey)            positive
  D_2023                  Explanation -> Trust, MEDIATION via Understanding, negative
  D_2023                  Explanation -> Trust moderated by Experience
  E_2024 (Taiwan)         Trust -> Reliance                        negative
  E_2024                  Explanation -> Trust                     negative, UNVERIFIED (left out)
  E_2024                  Explanation -> Trust                     negative, never verified (left out)
  E_2024                  Explanation -> Trust                     positive, NOT approved (never loaded)
Expected:
  Transparency -> Trust: direct 4 tests / 3 papers (+2, ns 2), votes A +, B ns, D + -> positive_and_null,
      several_papers; mediation kept apart (G1); moderator Experience; 2 rows excluded as unverified;
      with include_unverified -> conflicting
  Trust -> Reliance: conflicting, two_papers, reverse 1 test; Accuracy -> Trust: positive, single_paper, flipped
  chains: Transparency -> Reliance via Trust (sign None: mixed legs); Accuracy -> Effort via Trust (+)
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import evidence as ev  # noqa: E402
from core import gap_map as gm  # noqa: E402
from core import graph as gr  # noqa: E402
from core.normalize import var_key  # noqa: E402

YEARS = {"A_2018": 2018, "B_2019": 2019, "C_2022": 2022, "D_2023": 2023, "E_2024": 2024}
CONTEXTS = {"A_2018": "United States", "B_2019": "online sample of US adults (Prolific)",
            "C_2022": "Vietnam, retail", "E_2024": "Taiwan"}
INFO = {"A_2018": {"main_method": "OLS regression", "sample_size": "412 workers"},
        "B_2019": {"main_method": "Online experiment", "sample_size": "300 adults"}}


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None, mediator=None, estimator="OLS",
        main="main", status="VERIFIED", approved=1, relation_type="causal"):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": mediator,
            "estimator": estimator, "is_main_or_robustness": main, "relation_type": relation_type,
            "page": 4 + row, "quote": f"quote {citekey} {row}", "verify_status": status,
            "verified_page": (10 + row) if status == "PAGE_FIXED" else None,
            "approved": approved, "hypothesis_id": "NA"}


EXPL = ("Explanation provided", "explanation shown")
TRUST_S = ("Trust in algorithm", "survey scale")
TRUST_G = ("Trust in algorithm", "behavioural trust game")
REL_ = ("Algorithm reliance", "advice taking")
ERR = ("Error rate", "% wrong")
EFFORT = ("Effort", "minutes")
RELS = [
    rel("A_2018", 1, *EXPL, *TRUST_S, "linear_positive"),
    rel("A_2018", 2, *EXPL, *TRUST_S, "not_significant", main="robustness"),
    rel("A_2018", 3, *ERR, *TRUST_G, "linear_negative"),
    rel("B_2019", 1, *EXPL, *TRUST_G, "not_significant", estimator="ANOVA", status="PAGE_FIXED"),
    rel("B_2019", 2, *TRUST_G, *EFFORT, "linear_positive"),
    rel("C_2022", 1, *TRUST_G, *REL_, "linear_positive", relation_type="associational"),
    rel("C_2022", 2, *REL_, *TRUST_G, "linear_positive"),
    rel("D_2023", 1, *EXPL, *TRUST_S, "linear_positive"),
    rel("D_2023", 2, *EXPL, *TRUST_S, "linear_negative", role="mediation", mediator="Understanding"),
    rel("D_2023", 3, *EXPL, *TRUST_S, "linear_positive", role="moderation", moderator="Experience (years)"),
    rel("E_2024", 1, *TRUST_S, *REL_, "linear_negative"),
    rel("E_2024", 2, *EXPL, *TRUST_S, "linear_negative", status="UNVERIFIED"),
    rel("E_2024", 3, *EXPL, *TRUST_S, "linear_negative", status=None),
    rel("E_2024", 4, *EXPL, *TRUST_S, "linear_positive", approved=0),
]


def var(name, measure, construct, polarity=1):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": "confirmed"}


VARS = [var(*EXPL, "Transparency"), var(*TRUST_S, "Trust"), var(*TRUST_G, "Trust"), var(*REL_, "Reliance"),
        var(*ERR, "Accuracy", -1), var(*EFFORT, "Effort"), var("Experience", "years", "Experience"),
        var("Understanding", "", "Understanding")]
VMAP = {v["var_key"]: v for v in VARS}


def _tests():
    tests, skipped = gr.build_tests([r for r in RELS if r["approved"] == 1], VMAP, YEARS)
    assert not skipped
    return tests


def card(x, y, **kw):
    return ev.build_card(_tests(), x, y, CONTEXTS, INFO, **kw)


def test_direct_section_counts_votes_and_verdict():
    c = card("Transparency", "Trust")
    d = c["direct"]
    assert d["n_tests"] == 4 and d["papers"] == ["A_2018", "B_2019", "D_2023"]
    assert d["counts"] == {"pos": 2, "neg": 0, "ns": 2, "nonlinear": 0}
    # A's robustness row does not change its vote: one paper = one vote, main rows decide
    assert {p["citekey"]: p["vote"] for p in d["by_paper"]} == {"A_2018": "pos", "B_2019": "ns", "D_2023": "pos"}
    assert d["paper_votes"] == {"pos": 2, "neg": 0, "ns": 1, "nonlinear": 0, "mixed": 0}
    assert d["verdict"] == "positive_and_null" and d["strength"] == "several_papers"
    assert d["n_main"] == 3 and d["n_robustness"] == 1
    assert d["counts_main"] == {"pos": 2, "neg": 0, "ns": 1, "nonlinear": 0}
    assert d["years"] == {"first": 2018, "last": 2023}


def test_mediation_kept_apart_from_direct_g1():
    c = card("Transparency", "Trust")
    assert c["direct"]["counts"]["neg"] == 0                       # the negative mediation row is not direct
    assert c["mediated"]["n_tests"] == 1 and c["mediated"]["counts"]["neg"] == 1
    assert c["mediated"]["by_mediator"][0]["mediator"] == "Understanding"
    # since the v5 batch (FB-01) the gap map counts direct rows only, like the card
    cells, _, _ = gm.build_cells([t for t in _tests() if ev._is_trusted(t)])
    assert cells[("Transparency", "Trust")]["neg"] == 0


def test_moderation_and_reverse():
    c = card("Transparency", "Trust")
    assert c["moderation"]["n_tests"] == 1
    assert c["moderation"]["by_moderator"][0]["moderator"] == "Experience"
    t = card("Trust", "Reliance")
    assert t["direct"]["verdict"] == "conflicting" and t["direct"]["strength"] == "two_papers"
    assert t["reverse"]["n_tests"] == 1 and t["reverse"]["papers"] == ["C_2022"]


def test_unverified_rows_left_out_by_default():
    c = card("Transparency", "Trust")
    excluded = {(e["citekey"], e["row_no"]) for e in c["quality"]["excluded"]}
    assert excluded == {("E_2024", 2), ("E_2024", 3)}
    assert all(q["verify_status"] in ("VERIFIED", "PAGE_FIXED") for q in c["quotes"])
    assert "E_2024" not in c["direct"]["papers"]
    assert c["quality"]["status_counts"] == {"NONE": 1, "PAGE_FIXED": 1, "UNVERIFIED": 1, "VERIFIED": 5}
    loose = card("Transparency", "Trust", include_unverified=True)
    assert loose["direct"]["verdict"] == "conflicting" and loose["direct"]["n_papers"] == 4
    assert not loose["quality"]["excluded"]


def test_quotes_have_citekey_page_and_sign():
    c = card("Transparency", "Trust")
    assert [q["role"] for q in c["quotes"]] == ["direct"] * 4 + ["mediation", "moderation"]
    b = next(q for q in c["quotes"] if q["citekey"] == "B_2019")
    assert b["page"] == 11 and b["sign"] == "0"                     # PAGE_FIXED -> verified page
    assert all(q["citekey"] and q["page"] and q["quote"] for q in c["quotes"])
    assert len(card("Transparency", "Trust", max_quotes=2)["quotes"]) == 2


def test_contexts_methods_measures():
    c = card("Transparency", "Trust")
    assert c["contexts"]["countries"] == [{"country": "United States", "n_papers": 2, "papers": ["A_2018", "B_2019"]}]
    assert c["contexts"]["n_unknown"] == 1                          # D_2023 has no context
    assert c["methods"]["estimators"] == [{"value": "OLS", "n": 4}, {"value": "ANOVA", "n": 1}]
    assert c["methods"]["main_methods"][0] == {"citekey": "A_2018", "main_method": "OLS regression",
                                               "sample_size": "412 workers"}
    assert {m["value"] for m in c["measures"]["y"]} == {"survey scale", "behavioural trust game"}
    by_paper = {p["citekey"]: p for p in c["direct"]["by_paper"]}
    assert by_paper["B_2019"]["main_method"] == "Online experiment" and by_paper["B_2019"]["country"] == "United States"


def test_polarity_flip_and_chains():
    a = card("Accuracy", "Trust")
    assert a["direct"]["verdict"] == "positive" and a["direct"]["strength"] == "single_paper"
    assert a["direct"]["n_flipped"] == 1
    t = card("Transparency", "Reliance")
    assert t["direct"]["verdict"] == "no_direct_evidence"
    assert t["chains"] == [{"via": "Trust", "n_xz": 4, "n_zy": 2, "path_sign": None,
                            "papers": ["A_2018", "B_2019", "C_2022", "D_2023", "E_2024"]}]
    e = card("Accuracy", "Effort")
    assert e["chains"][0]["via"] == "Trust" and e["chains"][0]["path_sign"] == "+"


def test_empty_pair_and_events():
    empty = card("Effort", "Accuracy")
    assert empty["n_tests_total"] == 0 and empty["direct"]["verdict"] == "no_direct_evidence"
    assert ev.card_events(empty) == [("evcard_title", {"x": "Effort", "y": "Accuracy"}), ("evcard_no_evidence", {})]
    for x, y in ev.pairs_with_evidence(_tests()) + [("Transparency", "Reliance")]:
        for code, params in ev.card_events(card(x, y)):
            assert code in ev.EVENT_CODES and set(params) == set(ev.EVENT_CODES[code]), code
            if code == "evcard_verdict":
                assert params["verdict"] in ev.VERDICTS
    codes = [c for c, _ in ev.card_events(card("Transparency", "Trust"))]
    for needed in ("evcard_mediated", "evcard_moderators", "evcard_unverified_excluded", "evcard_robustness"):
        assert needed in codes


def test_all_cards_order_json_and_determinism():
    pairs = ev.pairs_with_evidence(_tests())
    assert pairs[0] == ("Transparency", "Trust")                    # most papers first
    assert ("Transparency", "Reliance") not in pairs
    cards = ev.build_all_cards(_tests(), CONTEXTS, INFO)
    assert [(c["x"], c["y"]) for c in cards] == pairs
    text = json.dumps(cards, sort_keys=True)                          # JSON-ready: no sets
    assert text == json.dumps(ev.build_all_cards(_tests(), CONTEXTS, INFO), sort_keys=True)


def test_family_level():
    fam = {"trust": {"family": "Attitude", "polarity": 1}, "reliance": {"family": "Behaviour", "polarity": 1}}
    tests, _ = gr.build_tests([r for r in RELS if r["approved"] == 1], VMAP, YEARS, fam)
    c = ev.build_card(tests, "Attitude", "Behaviour", CONTEXTS)
    assert c["direct"]["verdict"] == "conflicting" and c["direct"]["n_papers"] == 2


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "evidence.db"))
    db.init_db()
    conn = db.get_connection()
    for key, year in dict(YEARS, Z_2025=2025).items():
        info = {"paper_info": {"title": key, "year": year, "country_or_context": CONTEXTS.get(key, ""),
                               **INFO.get(key, {})}, "tested_relationships": []}
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, extraction_json) VALUES (?, ?, ?, ?)",
                     (key, key + ".pdf", year, json.dumps(info) if key != "Z_2025" else "not json"))
    for r in RELS:
        cols = list(r)
        conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [r[c] for c in cols])
    conn.commit()
    conn.close()
    db.save_variables([dict(v, source="user") for v in VARS])
    return db.DB_PATH


def test_cards_from_db(temp_db):
    contexts, info = ev.load_paper_meta()
    assert contexts == CONTEXTS                                      # bad extraction_json is skipped
    assert info["A_2018"]["main_method"] == "OLS regression" and "Z_2025" not in info
    tests, skipped = ev.load_tests()
    assert not skipped and len(tests) == len(_tests())
    in_db = ev.card_in_db("Transparency", "Trust")
    assert in_db == card("Transparency", "Trust")
    assert [(c["x"], c["y"]) for c in ev.all_cards_in_db()] == ev.pairs_with_evidence(_tests())
