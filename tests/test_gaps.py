"""Tests for step 6a (core/gaps.py): deterministic gap finders. No AI; made-up data with known answers.

Run from the project root:
    python -m pytest tests/test_gaps.py -q

Made-up data (all approved unless noted; contexts from paper_info.country_or_context):
  A_2018 (US)       Transparency -> Trust (survey)          positive, OLS
  A_2018 (US)       Error rate (% wrong, Accuracy pol. -1) -> Trust (trust game)  negative -> + after flip
  B_2019 (US)       Transparency -> Trust (survey)          not significant, ANOVA
  C_2022 (Vietnam)  Trust (trust game) -> Reliance (advice taking)  positive
  D_2023 (US)       Transparency -> Trust (survey)          positive, OLS
  D_2023 (US)       Transparency -> Trust moderated by Experience (moderation row, not counted)
  E_2024 (Taiwan)   Trust (survey) -> Reliance (advice taking)      positive
  E_2024            Trust (survey) -> Reliance (advice taking)      negative, NOT approved (ignored)
Expected:
  type 1  Transparency -> Trust is mixed (+2, ns 1), explained by the estimator, moderator Experience
  type 2  bridges Transparency -> Reliance and Accuracy -> Reliance (via Trust); the second implies "+"
  type 3  Transparency -> Trust: single context (US, share 1.0); Accuracy -> Trust: no data after 2020
  type 5  Transparency -> Trust: Trust only by survey although a trust game is used elsewhere (alt.)
  type 8  "future research ... transparency ... reliance" (A_2018) open; "limitation ... trust" (B_2019)
          possibly addressed by later papers; "One limitation is the lab setting" unlinked;
          the References section is ignored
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
CONTEXTS = {"A_2018": "United States", "B_2019": "united states", "C_2022": "Vietnam",
            "D_2023": "United States", "E_2024": "Taiwan"}


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None, estimator="OLS", approved=1):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": None,
            "estimator": estimator, "is_main_or_robustness": "main", "relation_type": "causal",
            "page": 4 + row, "quote": f"quote {citekey} {row}", "verify_status": "VERIFIED",
            "approved": approved, "hypothesis_id": "NA"}


EXPL = ("Explanation provided", "explanation shown")
TRUST_S = ("Trust in algorithm", "survey scale")
TRUST_G = ("Trust in algorithm", "behavioural trust game")
REL_ = ("Algorithm reliance", "advice taking")
RELS = [
    rel("A_2018", 1, *EXPL, *TRUST_S, "linear_positive"),
    rel("A_2018", 2, "Error rate", "% wrong", *TRUST_G, "linear_negative"),
    rel("B_2019", 1, *EXPL, *TRUST_S, "not_significant", estimator="ANOVA"),
    rel("C_2022", 1, *TRUST_G, *REL_, "linear_positive"),
    rel("D_2023", 1, *EXPL, *TRUST_S, "linear_positive"),
    rel("D_2023", 2, *EXPL, *TRUST_S, "linear_positive", role="moderation", moderator="Experience (years)"),
    rel("E_2024", 1, *TRUST_S, *REL_, "linear_positive"),
    rel("E_2024", 2, *TRUST_S, *REL_, "linear_negative", approved=0),
]


def var(name, measure, construct, polarity=1):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": "confirmed"}


VARS = [var(*EXPL, "Transparency"), var(*TRUST_S, "Trust"), var(*TRUST_G, "Trust"),
        var(*REL_, "Reliance"), var("Error rate", "% wrong", "Accuracy", -1),
        var("Experience", "years", "Experience")]
VMAP = {v["var_key"]: v for v in VARS}

PAGES = [
    {"citekey": "A_2018", "page_number": 9, "text": "We find that transparency increases trust. Future research "
     "should examine whether transparency affects reliance on algorithms. The sample was small."},
    {"citekey": "B_2019", "page_number": 5, "text": "A limitation of this study is that trust was measured "
     "only by a survey. Results are robust."},
    {"citekey": "B_2019", "page_number": 6, "text": "One limitation is the lab setting."},
    {"citekey": "B_2019", "page_number": 7, "text": "References\nSmith (2020). Future research on trust. J."},
]


def approved_tests():
    tests, skipped = gr.build_tests([r for r in RELS if r["approved"] == 1], VMAP, YEARS)
    assert not skipped
    return tests


def by_reason(gaps, gtype, reason):
    return {(g["x"], g["y"]): g for g in gaps if g["type"] == gtype and g["reason"] == reason}


def assert_evidence_complete(gaps):
    for g in gaps:
        assert g["evidence"], g["id"]
        for e in g["evidence"]:
            assert e["citekey"] and e["page"] and e["quote"], (g["id"], e)


# ------------------------------------------------------------------ type 1
def test_conflicting_evidence():
    gaps = gp.find_conflicting_evidence(approved_tests(), CONTEXTS)
    assert [(g["x"], g["y"]) for g in gaps] == [("Transparency", "Trust")]
    g = gaps[0]
    d = g["details"]
    assert (g["type"], g["type_code"], g["reason"]) == (1, "conflicting_evidence", "mixed_results")
    assert (d["n_tests"], d["pos"], d["ns"], d["neg"]) == (3, 2, 1, 0)
    assert d["papers"] == ["A_2018", "B_2019", "D_2023"]
    assert d["moderators_tested"] == ["Experience"]
    assert d["explained_by"] == [{"factor": "estimator", "groups": {"anova": "0", "ols": "+"}}]
    assert len(g["evidence"]) == 3          # the moderation row is not evidence for X -> Y
    assert (d["n_mediation"], d["mixed_without_mediation"]) == (0, True)
    assert_evidence_complete(gaps)


def test_conflict_only_through_mediation_is_flagged():
    """Direct rows agree (+); only a mediation row (maybe an indirect effect) disagrees."""
    tests = [t("X", "Y", "P1"), t("X", "Y", "P2"), dict(t("X", "Y", "P3", sign="0"), role="mediation")]
    gaps = gp.find_conflicting_evidence(tests)
    assert len(gaps) == 1                    # same rule as the gap map's mixed cell
    d = gaps[0]["details"]
    assert (d["n_mediation"], d["mixed_without_mediation"]) == (1, False)
    robust = gp.find_conflicting_evidence([t("X", "Y", "P1"), t("X", "Y", "P2", sign="-")])[0]
    assert (robust["score"], gaps[0]["score"]) == (3.0, 3.0)   # 2 tests + 1 (robust) vs 3 tests + 0


def test_unapproved_row_is_ignored():
    """The not-approved negative row would make Trust -> Reliance mixed if it were used."""
    tests, _ = gr.build_tests(RELS, VMAP, YEARS)       # build_tests itself does not filter
    assert ("Trust", "Reliance") in {(g["x"], g["y"]) for g in gp.find_conflicting_evidence(tests)}
    assert ("Trust", "Reliance") not in {(g["x"], g["y"]) for g in gp.find_conflicting_evidence(approved_tests())}


# ------------------------------------------------------------------ type 2
def test_knowledge_void_bridge():
    gaps = gp.find_knowledge_voids(approved_tests())
    bridges = by_reason(gaps, 2, "bridge")
    assert set(bridges) == {("Transparency", "Reliance"), ("Accuracy", "Reliance")}
    acc = bridges[("Accuracy", "Reliance")]["details"]
    assert acc["bridges"] == [{"via": "Trust", "n_xz": 1, "n_zy": 2, "path_sign": "+"}]
    assert acc["implied_sign"] == "+"
    assert bridges[("Transparency", "Reliance")]["details"]["implied_sign"] is None   # T -> Trust is mixed
    assert not by_reason(gaps, 2, "common_untested")  # all common pairs are tested or bridged
    assert_evidence_complete(gaps)


def t(x, y, citekey, sign="+", row=1):
    return {"citekey": citekey, "row_no": row, "x": x, "y": y, "sign": sign, "role": "direct",
            "page": 3, "quote": f"q {citekey} {row}", "moderators": [], "iv_measure": "m", "dv_measure": "m"}


def test_knowledge_void_common_untested():
    tests = [t("X1", "Y1", "P1", row=1), t("X1", "Y1", "P2", row=1),
             t("X2", "Y2", "P1", row=2), t("X2", "Y2", "P2", row=2)]
    gaps = gp.find_knowledge_voids(tests, common_min_tests=2)
    assert set(by_reason(gaps, 2, "common_untested")) == {("X1", "Y2"), ("X2", "Y1")}
    assert not by_reason(gaps, 2, "bridge")
    assert gp.find_knowledge_voids(tests, common_min_tests=3) == []
    assert_evidence_complete(gaps)


# ------------------------------------------------------------------ type 3
def test_context_gaps():
    gaps = gp.find_context_gaps(approved_tests(), CONTEXTS)
    single = by_reason(gaps, 3, "single_context")
    assert set(single) == {("Transparency", "Trust")}      # Trust -> Reliance: Vietnam + Taiwan
    d = single[("Transparency", "Trust")]["details"]
    assert (d["context"], d["share"], d["n_known"], d["n_unknown"]) == ("United States", 1.0, 3, 0)
    old = by_reason(gaps, 3, "no_recent_data")
    assert set(old) == {("Accuracy", "Trust")}
    assert old[("Accuracy", "Trust")]["details"]["latest_year"] == 2018
    assert_evidence_complete(gaps)


def test_context_threshold_and_unknown():
    tests = approved_tests()
    ctx = dict(CONTEXTS, B_2019="Germany")               # 2 of 3 US = 0.67 <= 0.75
    assert not by_reason(gp.find_context_gaps(tests, ctx), 3, "single_context")
    assert not by_reason(gp.find_context_gaps(tests, None), 3, "single_context")   # no contexts known


# ------------------------------------------------------------------ type 5
def test_measurement_gaps():
    gaps = gp.find_measurement_gaps(approved_tests())
    alt = {(g["x"], g["y"], g["details"]["side"]): g for g in gaps if g["reason"] == "alternative_measures"}
    single = {(g["x"], g["y"], g["details"]["side"]) for g in gaps if g["reason"] == "single_measure"}
    assert set(alt) == {("Transparency", "Trust", "y"), ("Accuracy", "Trust", "y")}
    d = alt[("Transparency", "Trust", "y")]["details"]
    assert d["measure_used"] == "survey scale"
    assert [a["measure"] for a in d["alternatives"]] == ["behavioural trust game"]
    assert d["alternatives"][0]["citekey"] in ("A_2018", "C_2022")
    # Trust -> Reliance (x side) uses two measures already: no gap there
    assert single == {("Transparency", "Trust", "x"), ("Trust", "Reliance", "y")}
    assert_evidence_complete(gaps)


# ------------------------------------------------------------------ type 8
def test_author_statements_skip_references():
    found = gp.author_statements(PAGES)
    assert [(s["citekey"], s["page"]) for s in found] == [("A_2018", 9), ("B_2019", 5), ("B_2019", 6)]
    assert found[0]["quote"].startswith("Future research should examine")


def test_author_stated_gaps():
    gaps = gp.find_author_stated_gaps(PAGES, approved_tests(), YEARS)
    by_paper = {(g["evidence"][0]["citekey"], g["evidence"][0]["page"]): g for g in gaps}
    a = by_paper[("A_2018", 9)]
    assert a["reason"] == "open" and a["details"]["mentioned"] == ["Reliance", "Transparency"]
    b = by_paper[("B_2019", 5)]
    assert b["reason"] == "possibly_addressed" and b["details"]["mentioned"] == ["Trust"]
    assert b["details"]["later_papers"] == ["C_2022", "D_2023", "E_2024"]
    assert by_paper[("B_2019", 6)]["reason"] == "unlinked"
    assert all(g["evidence"][0]["role"] == "author_statement" for g in gaps)
    assert_evidence_complete(gaps)


# ------------------------------------------------------------------ together + database
def test_find_gaps_sorted_and_deterministic():
    tests = approved_tests()
    gaps = gp.find_gaps(tests, CONTEXTS, PAGES, YEARS)
    assert gaps == gp.find_gaps(tests, CONTEXTS, PAGES, YEARS)
    assert [g["type"] for g in gaps] == sorted(g["type"] for g in gaps)
    assert {g["type"] for g in gaps} == {1, 2, 3, 5, 8}
    assert len({g["id"] for g in gaps}) == len(gaps)
    assert json.dumps(gaps)                                 # plain data, ready for the agent / a file
    assert {g["type"] for g in gp.find_gaps(tests, CONTEXTS)} == {1, 2, 3, 5}   # no pages -> no type 8
    assert {g["type"] for g in gp.find_gaps(tests, CONTEXTS, PAGES, YEARS, types=[1])} == {1}
    cell = gp.gaps_for_pair(gaps, "Transparency", "Trust")
    assert {g["type"] for g in cell} == {1, 3, 5}
    assert gp.summary(gaps)["1:mixed_results"] == 1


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
    for key, year in YEARS.items():
        info = {"paper_info": {"title": key, "year": year, "country_or_context": CONTEXTS[key]},
                "tested_relationships": []}
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, extraction_json) VALUES (?, ?, ?, ?)",
                     (key, key + ".pdf", year, json.dumps(info)))
    conn.execute("INSERT INTO papers (citekey, pdf_filename, year, extraction_json) VALUES ('Z_2025', 'z.pdf', "
                 "2025, 'not json')")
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
    assert len(data["tests"]) == 7 and not data["skipped"]  # the unapproved row is not loaded
    assert data["paper_years"]["E_2024"] == 2024 and len(data["pages"]) == 4
    from_db = gp.find_gaps_in_db()
    assert from_db == gp.find_gaps(approved_tests(), CONTEXTS, PAGES, dict(YEARS, Z_2025=2025))
    assert {g["type"] for g in gp.find_gaps_in_db(types=[1, 2])} == {1, 2}
