"""Tests for step 6a (core/gaps.py): deterministic gap finders. No AI; made-up data with known answers.

Run from the project root:
    python -m pytest tests/test_gaps.py -q

Made-up data (all approved unless noted; country from paper_info.country_or_context):
  A_2018 (United States)  Transparency -> Trust (survey)         positive, OLS
  A_2018                  Error rate (% wrong; Accuracy, polarity -1) -> Trust (trust game)  neg -> + after flip
  B_2019 (US adults)      Transparency -> Trust (survey)         not significant, ANOVA
  B_2019                  Transparency -> Effort (minutes)       positive
  C_2022 (Vietnam)        Trust (trust game) -> Reliance (advice taking)  positive
  C_2022                  Workload -> Reliance: one positive, one negative row (single-paper conflict)
  D_2023 (United States)  Transparency -> Trust (survey scale (7 point))  positive
  D_2023                  Transparency -> Trust, MEDIATION row, negative (never mixed with direct rows)
  D_2023                  Transparency -> Trust moderated by Experience (moderation row)
  D_2023                  Transparency -> Satisfaction (rating) positive
  D_2023                  "Explanation provided × Experience" (interaction term) -> Satisfaction
  E_2024 (Taiwan)         Trust (survey) -> Reliance (advice taking)  positive
  E_2024                  Trust (survey) -> Reliance  negative, NOT approved (ignored)
Expected:
  type 1  Transparency -> Trust: +2 / ns 1 from 3 papers (medium); Workload -> Reliance: low (1 paper)
  type 2  bridge Transparency -> Reliance (via Trust); Accuracy -> Reliance dropped (Accuracy in 1 paper);
          moderator_coverage: Experience tested on Trust and Satisfaction, missing on Effort
  type 3  Transparency -> Trust: all 4 tests from the United States (3 papers, high)
  type 5  Transparency -> Trust: Trust only by survey scale (2 spellings merged) though a trust game
          is used elsewhere; the interaction-term measure never counts as an alternative
  type 8  A_2018 "future research ... transparency ... reliance" not_checked; B_2019 "limitation ...
          trust" possibly addressed; "One limitation is the lab setting." unlinked; lead-in sentence,
          first pages, References and papers without approved rows are skipped
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import gaps as gp  # noqa: E402
from core import graph as gr  # noqa: E402
from core.normalize import var_key  # noqa: E402

YEARS = {"A_2018": 2018, "B_2019": 2019, "C_2022": 2022, "D_2023": 2023, "E_2024": 2024}
CONTEXTS = {"A_2018": "United States", "B_2019": "online sample of US adults (Prolific)",
            "C_2022": "Vietnam, retail", "D_2023": "United States", "E_2024": "Taiwan"}


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None, estimator="OLS", approved=1):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": None,
            "estimator": estimator, "is_main_or_robustness": "main", "relation_type": "causal",
            "page": 4 + row, "quote": f"quote {citekey} {row}", "verify_status": "VERIFIED",
            "approved": approved, "hypothesis_id": "NA"}


EXPL = ("Explanation provided", "explanation shown")
TRUST_S = ("Trust in algorithm", "survey scale")
TRUST_S7 = ("Trust in algorithm", "survey scale (7 point)")
TRUST_G = ("Trust in algorithm", "behavioural trust game")
REL_ = ("Algorithm reliance", "advice taking")
RELS = [
    rel("A_2018", 1, *EXPL, *TRUST_S, "linear_positive"),
    rel("A_2018", 2, "Error rate", "% wrong", *TRUST_G, "linear_negative"),
    rel("B_2019", 1, *EXPL, *TRUST_S, "not_significant", estimator="ANOVA"),
    rel("B_2019", 2, *EXPL, "Effort", "minutes", "linear_positive"),
    rel("C_2022", 1, *TRUST_G, *REL_, "linear_positive"),
    rel("C_2022", 2, "Workload", "hours", *REL_, "linear_positive"),
    rel("C_2022", 3, "Workload", "hours", *REL_, "linear_negative"),
    rel("D_2023", 1, *EXPL, *TRUST_S7, "linear_positive"),
    rel("D_2023", 2, *EXPL, *TRUST_S, "linear_negative", role="mediation"),
    rel("D_2023", 3, *EXPL, *TRUST_S, "linear_positive", role="moderation", moderator="Experience (years)"),
    rel("D_2023", 4, *EXPL, "Satisfaction", "rating", "linear_positive"),
    rel("D_2023", 5, "Explanation provided × Experience", "interaction term", "Satisfaction", "rating",
        "linear_positive", role="moderation"),
    rel("E_2024", 1, *TRUST_S, *REL_, "linear_positive"),
    rel("E_2024", 2, *TRUST_S, *REL_, "linear_negative", approved=0),
]


def var(name, measure, construct, polarity=1):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": "confirmed"}


VARS = [var(*EXPL, "Transparency"), var(*TRUST_S, "Trust"), var(*TRUST_S7, "Trust"), var(*TRUST_G, "Trust"),
        var(*REL_, "Reliance"), var("Error rate", "% wrong", "Accuracy", -1),
        var("Experience", "years", "Experience"), var("Effort", "minutes", "Effort"),
        var("Satisfaction", "rating", "Satisfaction"), var("Workload", "hours", "Workload")]
VMAP = {v["var_key"]: v for v in VARS}

PAGES = [
    {"citekey": "A_2018", "page_number": 9, "text": "We find that transparency increases trust. Several "
     "limitations should be noted: Future research should examine whether transparency affects reliance "
     "on algorithms. The sample was small."},
    {"citekey": "B_2019", "page_number": 5, "text": "A limitation of this study is that trust was measured "
     "only by a survey. Results are robust."},
    {"citekey": "B_2019", "page_number": 6, "text": "One limitation is the lab setting."},
    {"citekey": "B_2019", "page_number": 7, "text": "References\nSmith (2020). Future research on trust in "
     "algorithms is needed. J."},
    {"citekey": "E_2024", "page_number": 1, "text": "Future research has called for more work on trust in "
     "algorithms."},
    {"citekey": "Z_2025", "page_number": 5, "text": "Future research should study trust in algorithms more."},
]


def approved_tests():
    tests, skipped = gr.build_tests([r for r in RELS if r["approved"] == 1], VMAP, YEARS)
    assert not skipped
    return tests


def by_reason(gaps, gtype, reason):
    return {(g["x"], g["y"]): g for g in gaps if g["type"] == gtype and g["reason_code"] == reason}


def assert_evidence_complete(gaps):
    for g in gaps:
        assert g["evidence"], g["gap_id"]
        for e in g["evidence"]:
            assert e["citekey"] and e["page"] and e["quote"], (g["gap_id"], e)


def t(x, y, citekey, sign="+", row=1, ivm="m", dvm="m", role="direct", moderators=()):
    return {"citekey": citekey, "row_no": row, "x": x, "y": y, "sign": sign, "role": role,
            "page": 3, "quote": f"q {citekey} {row}", "moderators": list(moderators),
            "iv_measure": ivm, "dv_measure": dvm}


# ------------------------------------------------------------------ type 1
def test_conflicting_evidence():
    gaps = gp.find_conflicting_evidence(approved_tests(), CONTEXTS)
    by_pair = {(g["x"], g["y"]): g for g in gaps}
    assert set(by_pair) == {("Transparency", "Trust"), ("Workload", "Reliance")}
    g = by_pair[("Transparency", "Trust")]
    p = g["params"]
    assert (g["type"], g["type_code"], g["reason_code"]) == (1, "conflicting_evidence", "mixed_results")
    # direct rows only: the negative MEDIATION row of D_2023 is not mixed in
    assert (p["pos"], p["ns"], p["neg"], g["n_tests"], g["n_papers"]) == (2, 1, 0, 3, 3)
    assert g["strength"] == "medium"                       # + vs ns, not + vs -
    assert p["moderators_tested"] == ["Experience"]
    assert [f["factor"] for f in p["explained_by"]] == ["estimator", "paper"]   # all US: context does not split
    w = by_pair[("Workload", "Reliance")]
    assert (w["strength"], w["n_papers"]) == ("low", 1)    # single-paper pair kept, low strength
    assert_evidence_complete(gaps)


def test_conflict_strength_and_mediation():
    high = gp.find_conflicting_evidence([t("X", "Y", "P1"), t("X", "Y", "P2", sign="-")])[0]
    assert high["strength"] == "high"
    only_med = [t("X", "Y", "P1"), t("X", "Y", "P2"), t("X", "Y", "P3", sign="0", role="mediation")]
    assert gp.find_conflicting_evidence(only_med) == []


def test_unapproved_row_is_ignored():
    """The not-approved negative row would make Trust -> Reliance mixed if it were used."""
    tests, _ = gr.build_tests(RELS, VMAP, YEARS)       # build_tests itself does not filter
    assert ("Trust", "Reliance") in {(g["x"], g["y"]) for g in gp.find_conflicting_evidence(tests)}
    assert ("Trust", "Reliance") not in {(g["x"], g["y"]) for g in gp.find_conflicting_evidence(approved_tests())}


# ------------------------------------------------------------------ type 2
def test_knowledge_void_bridge_needs_two_papers():
    gaps = gp.find_knowledge_voids(approved_tests())
    bridges = by_reason(gaps, 2, "bridge")
    assert set(bridges) == {("Transparency", "Reliance")}   # Accuracy -> Reliance: Accuracy in 1 paper
    assert bridges[("Transparency", "Reliance")]["params"]["implied_sign"] is None   # T -> Trust is mixed
    assert not by_reason(gaps, 2, "common_untested")
    assert_evidence_complete(gaps)


def test_bridge_implied_sign():
    tests = [t("A", "B", "P1"), t("B", "C", "P2", sign="-"), t("A", "Z", "P2"), t("Z", "C", "P1")]
    g = by_reason(gp.find_knowledge_voids(tests), 2, "bridge")[("A", "C")]
    assert g["params"]["implied_sign"] is None             # via B: -, via Z: +
    g = by_reason(gp.find_knowledge_voids(tests[:2] + [t("A", "B", "P3"), t("B", "C", "P3", sign="-")]), 2, "bridge")[("A", "C")]
    assert g["params"]["implied_sign"] == "-"


def test_knowledge_void_common_untested():
    tests = [t("X1", "Y1", "P1", row=1), t("X1", "Y1", "P2", row=1),
             t("X2", "Y2", "P1", row=2), t("X2", "Y2", "P2", row=2)]
    gaps = gp.find_knowledge_voids(tests)
    assert set(by_reason(gaps, 2, "common_untested")) == {("X1", "Y2"), ("X2", "Y1")}
    one_paper = [dict(x, citekey="P1") for x in tests]
    assert not by_reason(gp.find_knowledge_voids(one_paper), 2, "common_untested")
    assert_evidence_complete(gaps)


def test_moderator_coverage():
    gaps = by_reason(gp.find_knowledge_voids(approved_tests()), 2, "moderator_coverage")
    assert set(gaps) == {("Transparency", None)}
    g = gaps[("Transparency", None)]
    p = g["params"]
    assert (p["moderator"], p["covered_outcomes"], p["missing_outcomes"]) == \
        ("Experience", ["Satisfaction", "Trust"], ["Effort"])
    assert g["strength"] == "medium" and g["gap_id"] == "2:moderator_coverage:Transparency->:Experience"
    assert_evidence_complete([g])


# ------------------------------------------------------------------ type 3
def test_parse_country():
    assert gp.parse_country("online sample of US adults (Prolific)") == "United States"
    assert gp.parse_country("Let us see") == "unknown"
    assert gp.parse_country("China and the U.S.") == "multiple"
    assert gp.parse_country(None) == "unknown"


def test_context_gaps():
    gaps = gp.find_context_gaps(approved_tests(), CONTEXTS)
    assert set(by_reason(gaps, 3, "single_context")) == {("Transparency", "Trust")}   # T -> R: 2 tests
    g = gaps[0]
    assert (g["params"]["country"], g["params"]["share"], g["n_tests"], g["strength"]) == \
        ("United States", 1.0, 3, "high")   # direct rows only (the mediation row is not counted, FB-01)
    assert_evidence_complete(gaps)


def test_context_threshold_and_unknown():
    tests = approved_tests()
    assert not gp.find_context_gaps(tests, dict(CONTEXTS, D_2023="Germany"))   # 2 of 4 = 0.5
    assert not gp.find_context_gaps(tests, dict(CONTEXTS, B_2019="lab study"))  # 3 of 4 = 0.75, not > 0.75
    assert not gp.find_context_gaps(tests, None)                               # no country known
    assert gp.find_context_gaps(tests, CONTEXTS, min_papers=4) == []


# ------------------------------------------------------------------ type 5
def test_measure_spellings():
    assert not gp.same_measure("ROA", "industry-adjusted ROA")           # different measures stay apart
    assert gp.same_measure("percentage of tasks completed", "Percentage of replenishment tasks completed")
    assert gp.same_measure("survey scale", "survey scale (7 point)")


def test_measurement_gaps():
    gaps = gp.find_measurement_gaps(approved_tests())
    assert [(g["x"], g["y"], g["params"]["side"]) for g in gaps] == [("Transparency", "Trust", "y")]
    p = gaps[0]["params"]
    assert p["measure_used"] == "survey scale"                 # "survey scale (7 point)" merged in
    assert [a["measure"] for a in p["alternatives"]] == ["behavioural trust game"]
    assert_evidence_complete(gaps)


def test_measurement_roa_vs_industry_adjusted():
    tests = [t("X", "Perf", "P1", dvm="ROA"), t("X", "Perf", "P2", dvm="roa"),
             t("Z", "Perf", "P3", dvm="industry-adjusted ROA")]
    gaps = gp.find_measurement_gaps(tests)
    assert [(g["x"], g["params"]["side"]) for g in gaps] == [("X", "y")]
    assert [a["measure"] for a in gaps[0]["params"]["alternatives"]] == ["industry-adjusted ROA"]
    assert gp.find_measurement_gaps([dict(x, citekey="P1") for x in tests]) == []   # one paper only


# ------------------------------------------------------------------ type 8
def test_author_statements_filters():
    found = gp.author_statements(PAGES, citekeys=YEARS)
    assert [(s["citekey"], s["page"]) for s in found] == [("A_2018", 9), ("B_2019", 5), ("B_2019", 6)]
    assert found[0]["quote"].startswith("Future research should examine")   # lead-in "...noted:" skipped
    assert all(len(s["statement_id"]) == 12 for s in found)


def test_author_stated_gaps():
    gaps = gp.find_author_stated_gaps(PAGES, approved_tests(), YEARS)
    by_paper = {(g["evidence"][0]["citekey"], g["evidence"][0]["page"]): g for g in gaps}
    assert set(by_paper) == {("A_2018", 9), ("B_2019", 5), ("B_2019", 6)}   # no Z_2025, no E_2024 p1
    a = by_paper[("A_2018", 9)]
    assert a["reason_code"] == "not_checked" and a["params"]["mentioned"] == ["Reliance", "Transparency"]
    assert a["strength"] == "medium"
    b = by_paper[("B_2019", 5)]
    assert b["reason_code"] == "possibly_addressed" and b["params"]["mentioned"] == ["Trust"]
    assert b["params"]["later_papers"] == ["C_2022", "D_2023", "E_2024"]
    assert by_paper[("B_2019", 6)]["reason_code"] == "unlinked"
    assert_evidence_complete(gaps)


def test_author_stated_ids_are_stable():
    tests = approved_tests()
    before = {g["evidence"][0]["quote"]: g["gap_id"] for g in gp.find_author_stated_gaps(PAGES, tests, YEARS)}
    more = [{"citekey": "A_2018", "page_number": 4, "text": "Another limitation is that we used students only."}]
    after = {g["evidence"][0]["quote"]: g["gap_id"] for g in gp.find_author_stated_gaps(more + PAGES, tests, YEARS)}
    assert len(after) == len(before) + 1
    assert all(after[q] == i for q, i in before.items())


# ------------------------------------------------------------------ together + database
def test_find_gaps_sorted_and_deterministic():
    tests = approved_tests()
    gaps = gp.find_gaps(tests, CONTEXTS, PAGES, YEARS)
    assert gaps == gp.find_gaps(tests, CONTEXTS, PAGES, YEARS)
    assert [g["type"] for g in gaps] == sorted(g["type"] for g in gaps)
    assert {g["type"] for g in gaps} == {1, 2, 3, 5, 8}
    assert len({g["gap_id"] for g in gaps}) == len(gaps)
    assert all(g["strength"] in ("high", "medium", "low") for g in gaps)
    assert json.dumps(gaps)                                 # plain data, ready for the agent / a file
    assert {g["type"] for g in gp.find_gaps(tests, CONTEXTS)} == {1, 2, 3, 5}   # no pages -> no type 8
    assert {g["type"] for g in gp.find_gaps(tests, CONTEXTS, PAGES, YEARS, types=[1])} == {1}
    assert {g["type"] for g in gp.gaps_for_pair(gaps, "Transparency", "Trust")} == {1, 3, 5}
    rep = gp.find_gaps_report(tests, CONTEXTS, PAGES, YEARS)
    assert rep["summary"]["2:moderator_coverage"] == 1
    assert {(n["type"], n["reason_code"]) for n in rep["not_evaluable"]} == {(3, "no_recent_data"),
                                                                            (8, "later_follow_up")}


def test_family_level_tests_work():
    tests, _ = gr.build_tests([r for r in RELS if r["approved"]], VMAP, YEARS,
                              families={"trust": {"family": "Trust Family", "polarity": 1},
                                        "reliance": {"family": "Trust Family", "polarity": 1}})
    gaps = gp.find_gaps(tests, CONTEXTS)
    assert all(not (g["x"] == g["y"] and g["x"]) for g in gaps)    # Trust -> Reliance became a self-loop
    assert ("Transparency", "Trust Family") in {(g["x"], g["y"]) for g in gaps if g["type"] == 1}


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "gaps.db"))
    db.init_db()
    conn = db.get_connection()
    for key, year in dict(YEARS, Z_2025=2025).items():
        info = {"paper_info": {"title": key, "year": year, "country_or_context": CONTEXTS.get(key, "")},
                "tested_relationships": []}
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, extraction_json) VALUES (?, ?, ?, ?)",
                     (key, key + ".pdf", year, json.dumps(info) if key != "Z_2025" else "not json"))
    for r in RELS:
        cols = list(r)
        conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [r[c] for c in cols])
    for p in PAGES:
        conn.execute("INSERT INTO pages (citekey, page_number, text) VALUES (?, ?, ?)",
                     (p["citekey"], p["page_number"], p["text"]))
    conn.commit()
    conn.close()
    db.save_variables([dict(v, source="user") for v in VARS])
    return db.DB_PATH


def test_load_inputs_and_find_in_db(temp_db):
    data = gp.load_inputs()
    assert data["contexts"] == CONTEXTS                    # bad extraction_json is skipped, not fatal
    assert len(data["tests"]) == 13 and not data["skipped"]  # the unapproved row is not loaded
    assert data["approved_citekeys"] == sorted(YEARS)       # Z_2025 has no approved row
    assert data["paper_years"]["E_2024"] == 2024 and len(data["pages"]) == len(PAGES)
    assert data["theories"] == {k: [] for k in [*YEARS, "Z_2025"]}   # no paper names a theory
    rep = gp.find_gaps_in_db()
    assert rep["gaps"] == gp.find_gaps(approved_tests(), CONTEXTS, PAGES, dict(YEARS, Z_2025=2025),
                                       theories=data["theories"], paper_meta=data["paper_meta"],
                                           n_library=data["n_library"])
    assert "6:atheoretical" in rep["summary"]
    assert {g["type"] for g in gp.find_gaps_in_db(types=[1, 2])["gaps"]} == {1, 2}
