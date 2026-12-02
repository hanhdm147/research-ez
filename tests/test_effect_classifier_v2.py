"""Tests for the effect-type classifier v2 (config/effect_patterns.yaml, core/effect_rules.py,
core/effect_classifier_v2.py). No AI, no network; made-up rows with known answers.

Run from the project root:
    python -m pytest tests/test_effect_classifier_v2.py -q

Groups:
  rules file        the YAML loads; a broken regex / missing key stops early with RulesError
  trap quotes       "total sample", "a total of", "direct comparison", "directly measured",
                    "did not mediate", "no significant indirect effect", "controlling for age" ...
                    -> never DIRECT / INDIRECT / TOTAL
  quote classes     clear quotes of each class are labelled correctly
  Zhao-Lynch-Chen   5 made-up papers, one per pattern (COMPETITIVE, COMPLEMENTARY, INDIRECT_ONLY,
                    DIRECT_ONLY, NO_EFFECT); competitive -> SUPPRESSION_MECHANISM, 0 TRUE_CONTRADICTION
  sign(a x b)       two cue-less X -> Y rows + one significant triad -> one INDIRECT + one DIRECT row
  dual mention      one quote naming direct and indirect effects -> lower confidence + needs_review
  reconciliation    manual override > agreement > strong quote > triangle > UNSPECIFIED
  gap-map policy    papers per side, suppression never a contradiction, INSUFFICIENT_DATA
  v1 regression     PR #10 scenarios give the same cell statuses with the v1-like policy
  speed, DB         500 rows timed; main database schema unchanged after analyze_db_v2()
"""

import copy
import sqlite3
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import effect_classifier_v2 as v2  # noqa: E402
from core import effect_contradictions as ecd  # noqa: E402
from core import effect_rules as er  # noqa: E402
from core import effect_store as es  # noqa: E402
from core.graph import build_tests  # noqa: E402
from core.normalize import var_key  # noqa: E402

POS, NEG, NS = "linear_positive", "linear_negative", "not_significant"


def rel(citekey, row, iv, dv, form, quote, role="direct", mediator=None, page=None):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": "", "dv": dv, "dv_measure": "",
            "functional_form": form, "structural_role": role, "mediator": mediator, "moderator": None,
            "estimator": "OLS", "is_main_or_robustness": "main", "relation_type": "causal",
            "page": page or 5 + row, "quote": quote, "verify_status": "VERIFIED", "approved": 1,
            "hypothesis_id": "NA"}


def rules_with(**policy):
    """Default rules with some gap_map_conflict_policy keys changed."""
    raw = yaml.safe_load(er.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
    raw["gap_map_conflict_policy"].update(policy)
    return er.validate_and_compile(raw)


def variables_for(rels):
    names = set()
    for r in rels:
        for k in ("iv", "dv", "mediator"):
            if r.get(k):
                names.add(r[k].split(" (")[0])
    return {var_key(n, ""): {"var_key": var_key(n, ""), "raw_name": n, "measure": "", "construct": n,
                             "polarity": 1, "status": "confirmed"} for n in names}


def cells_v2(rels, rules=None, overrides=None):
    variables = variables_for(rels)
    years = {r["citekey"]: 2020 for r in rels}
    tests, _ = build_tests(rels, variables, years)
    labels = v2.labels_for_rows_v2(rels, rules, overrides)
    return v2.analyze_cells_v2(tests, labels, variables, rules=rules)


def label_of(rels, citekey, row, rules=None, overrides=None):
    return v2.labels_for_rows_v2(rels, rules, overrides)[(citekey, row)]


# ------------------------------------------------------------------ rules file
def test_default_rules_load_and_compile():
    rules = er.load_rules()
    assert rules["classifier_version"].startswith("effects-v2")
    assert set(rules["_groups"]) == {"INDIRECT", "DIRECT", "TOTAL"}
    assert rules["_guards"]["TOTAL"] and rules["_guards"]["DIRECT"] and rules["_guards"]["INDIRECT"]


def test_broken_regex_and_missing_key_stop_early():
    raw = yaml.safe_load(er.DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
    bad = copy.deepcopy(raw)
    bad["patterns"]["DIRECT"]["strong_phrases"]["regex_list"].append(r"\bdirect (effect")
    with pytest.raises(er.RulesError, match=r"patterns\.DIRECT\.strong_phrases\.regex_list"):
        er.validate_and_compile(bad)
    bad = copy.deepcopy(raw)
    del bad["false_positive_guards"]
    with pytest.raises(er.RulesError, match="false_positive_guards"):
        er.validate_and_compile(bad)
    bad = copy.deepcopy(raw)
    bad["mediator_extraction"]["patterns"] = [r"via (\w+)"]
    with pytest.raises(er.RulesError, match="mediator"):
        er.validate_and_compile(bad)


def test_missing_rules_file(tmp_path):
    with pytest.raises(er.RulesError, match="not found"):
        er.load_rules(str(tmp_path / "nope.yaml"))


# ------------------------------------------------------------------ tier 1: traps and classes
TRAPS = [
    ("Across the total sample (N = 450), trust predicted reliance.", "ignore_total"),
    ("A total of 312 participants completed the survey and trust predicted reliance.", "ignore_total"),
    ("In total, 40% of respondents relied on the algorithm more often.", "ignore_total"),
    ("A direct comparison between Group A and Group B showed higher reliance.", "ignore_direct"),
    ("The variable was directly measured using a 5-item scale.", "ignore_direct"),
    ("Trust did not mediate the relationship between transparency and reliance.", "negated_mediation"),
    ("There was no significant indirect effect of transparency on reliance.", "negated_mediation"),
    ("Reliance was not mediated by perceived risk.", "negated_mediation"),
    ("Controlling for age and gender, accuracy increased reliance.", None),
]


@pytest.mark.parametrize("quote,guard", TRAPS)
def test_trap_quotes_are_never_labelled(quote, guard):
    q = v2.score_quote(quote)
    assert q["winner"] is None, (quote, q["scores"])
    if guard:
        assert guard in q["guards"]
    lab = label_of([rel("T_2024", 1, "Trust", "Reliance", POS, quote)], "T_2024", 1)
    assert lab["effect_type"] == "UNSPECIFIED"


CLEAR = [
    ("The indirect effect through understanding was positive (ab = 0.30, 95% CI [0.12, 0.48]).", "INDIRECT"),
    ("Perceived usefulness mediated the effect of explanation on adoption.", "INDIRECT"),
    ("The Sobel test confirmed the mediating role of trust (z = 2.41).", "INDIRECT"),
    ("Bootstrap 95% CI excluded zero (LLCI = 0.05, ULCI = 0.31).", "INDIRECT"),
    ("Explanation -> understanding -> adoption was supported (partial mediation).", "INDIRECT"),
    ("The direct effect of transparency on trust was negative (c' = -0.15, p < .05).", "DIRECT"),
    ("After controlling for the mediator, the effect of accuracy on reliance remained significant.", "DIRECT"),
    ("The residual direct path stayed positive when the mediator was included.", "DIRECT"),
    ("The total effect of explanation on adoption was significant (path c = 0.40).", "TOTAL"),
    ("The overall effect of feedback on satisfaction was positive.", "TOTAL"),
    ("Before adding the mediator, transparency predicted trust (b = 0.25).", "TOTAL"),
    ("Feedback impacts satisfaction.", None),
    ("Workload directly increased errors.", None),          # contextual cue only: too weak alone
]


@pytest.mark.parametrize("quote,expected", CLEAR)
def test_clear_quotes(quote, expected):
    assert v2.score_quote(quote)["winner"] == expected


def test_trap_and_clear_accuracy_summary():
    """All trap + clear quotes together (22 made-up quotes): 100% expected; >= 90% is the criterion."""
    cases = [(q, None) for q, _ in TRAPS] + CLEAR
    hits = sum(v2.score_quote(q)["winner"] == exp for q, exp in cases)
    assert hits / len(cases) >= 0.9 and hits == len(cases)


# ------------------------------------------------------------------ Zhao, Lynch & Chen (2010)
def zhao_paper(ck, x, m, y, direct_form, indirect_form):
    word = {POS: "positive", NEG: "negative", NS: "not significant"}
    return [
        rel(ck, 1, x, y, direct_form, f"The direct effect of {x.lower()} on {y.lower()} was {word[direct_form]}."),
        rel(ck, 2, x, y, indirect_form, f"The indirect effect via {m.lower()} was {word[indirect_form]}.",
            role="mediation", mediator=f"{m} (scale)"),
    ]


ZHAO = (zhao_paper("Z1_2020", "Transparency", "Understanding", "Trust", NEG, POS)
        + zhao_paper("Z2_2021", "Accuracy", "Confidence", "Reliance", POS, POS)
        + zhao_paper("Z3_2022", "Explanation", "Usefulness", "Adoption", NS, POS)
        + zhao_paper("Z4_2023", "Autonomy", "Motivation", "Performance", POS, NS)
        + zhao_paper("Z5_2024", "Feedback", "Clarity", "Satisfaction", NS, NS))
ZHAO_EXPECTED = {
    ("Transparency", "Trust"): ("COMPETITIVE", "SUPPRESSION_MECHANISM"),
    ("Accuracy", "Reliance"): ("COMPLEMENTARY", "CONSISTENT_MEDIATION"),
    ("Explanation", "Adoption"): ("INDIRECT_ONLY", "FULL_MEDIATION"),
    ("Autonomy", "Performance"): ("DIRECT_ONLY", "NO_MEDIATION_DIRECT_ONLY"),
    ("Feedback", "Satisfaction"): ("NO_EFFECT", "NO_EFFECT"),
}


def test_zhao_lynch_chen_five_patterns():
    cells = cells_v2(ZHAO)
    for pair, (pattern, signal) in ZHAO_EXPECTED.items():
        pats = cells[pair]["patterns"]
        assert [p["pattern"] for p in pats] == [pattern], pair
        assert pats[0]["gap_map_signal"] == signal
    assert cells[("Transparency", "Trust")]["status"] == "SUPPRESSION_MECHANISM"
    assert not any(c["status"] == "TRUE_CONTRADICTION" for c in cells.values())


# ------------------------------------------------------------------ sign(a x b) disambiguation
def triad_paper(ck, form_1, form_2, a=POS, b=POS, second_mediator=False):
    rows = [
        rel(ck, 1, "Autonomy", "Performance", form_1, "Autonomy and performance (beta = .21, p < .01)."),
        rel(ck, 2, "Autonomy", "Performance", form_2, "Autonomy and performance (beta = -.09, p < .05)."),
        rel(ck, 3, "Autonomy", "Motivation", a, "Autonomy raised motivation (a = .40)."),
        rel(ck, 4, "Motivation", "Performance", b, "Motivation raised performance (b = .35)."),
    ]
    if second_mediator:
        rows += [rel(ck, 5, "Autonomy", "Engagement", POS, "Autonomy raised engagement."),
                 rel(ck, 6, "Engagement", "Performance", POS, "Engagement raised performance.")]
    return rows


def test_opposite_signs_with_triad_split_into_indirect_and_direct():
    rels = triad_paper("D1_2024", POS, NEG)
    labs = v2.labels_for_rows_v2(rels)
    ind, dirr = labs[("D1_2024", 1)], labs[("D1_2024", 2)]
    assert (ind["effect_type"], ind["mediator"], ind["reason_code"]) == ("INDIRECT", "Motivation", "triangle_indirect")
    assert (dirr["effect_type"], dirr["reason_code"]) == ("DIRECT", "triangle_direct")
    for lab in (ind, dirr):
        assert lab["needs_review"] and lab["confidence"] == 0.80
        assert lab["source_method"] == "TRIANGLE_GRAPH" and lab["decision"] == "TRIANGLE_GRAPH_INFERENCE"
    cell = cells_v2(rels)[("Autonomy", "Performance")]
    assert cell["status"] == "SUPPRESSION_MECHANISM"
    assert any(p["pattern"] == "COMPETITIVE" for p in cell["patterns"])
    assert all(s["scope"] != "candidate" for s in cell["suppression"])


def test_negative_triad_flips_the_assignment():
    """a = +, b = - -> sign(a x b) = -: the NEGATIVE row is the indirect one."""
    labs = v2.labels_for_rows_v2(triad_paper("D2_2024", POS, NEG, b=NEG))
    assert labs[("D2_2024", 2)]["effect_type"] == "INDIRECT"
    assert labs[("D2_2024", 1)]["effect_type"] == "DIRECT"


def test_sig_and_ns_with_triad_is_full_mediation():
    rels = triad_paper("D3_2024", POS, NS)
    labs = v2.labels_for_rows_v2(rels)
    assert labs[("D3_2024", 1)]["effect_type"] == "INDIRECT" and labs[("D3_2024", 1)]["confidence"] == 0.78
    assert labs[("D3_2024", 2)]["effect_type"] == "DIRECT"
    cell = cells_v2(rels)[("Autonomy", "Performance")]
    assert [p["pattern"] for p in cell["patterns"]] == ["INDIRECT_ONLY"]
    assert cell["status"] != "TRUE_CONTRADICTION"


@pytest.mark.parametrize("rels", [
    triad_paper("D4_2024", POS, NEG, second_mediator=True),   # two mediators: which one?
    triad_paper("D5_2024", NEG, NS),                           # significant row does not match sign(a x b)
    triad_paper("D6_2024", POS, NEG, a=NS),                    # triad not significant
])
def test_no_guess_when_disambiguation_is_unsafe(rels):
    ck = rels[0]["citekey"]
    labs = v2.labels_for_rows_v2(rels)
    for row in (1, 2):
        assert labs[(ck, row)]["effect_type"] == "UNSPECIFIED"
        assert labs[(ck, row)]["needs_review"]


def test_without_triad_rows_stay_plain():
    rels = triad_paper("D7_2024", POS, NEG)[:2]
    labs = v2.labels_for_rows_v2(rels)
    assert {labs[("D7_2024", r)]["reason_code"] for r in (1, 2)} == {"plain_effect"}


# ------------------------------------------------------------------ dual mention
DUAL = "While the direct effect was negative, the indirect effect via role clarity was positive."


@pytest.mark.parametrize("form,expected", [(NEG, "DIRECT"), (POS, "INDIRECT")])
def test_dual_mention_uses_row_sign_against_triad(form, expected):
    rels = [rel("M1_2024", 1, "Formalization", "Performance", form, DUAL),
            rel("M1_2024", 2, "Formalization", "Role clarity", POS, "Formalization raised role clarity."),
            rel("M1_2024", 3, "Role clarity", "Performance", POS, "Role clarity raised performance.")]
    lab = label_of(rels, "M1_2024", 1)
    assert lab["dual_mention"] and lab["needs_review"] and lab["reason_code"] == "dual_mention"
    assert lab["effect_type"] == expected
    assert lab["confidence"] < 0.75
    if expected == "INDIRECT":
        assert lab["mediator"] == "Role clarity"


def test_dual_mention_without_triad_follows_role():
    lab = label_of([rel("M2_2024", 1, "Formalization", "Performance", NEG, DUAL)], "M2_2024", 1)
    assert lab["effect_type"] == "DIRECT" and lab["needs_review"]
    lab = label_of([rel("M2_2024", 1, "Formalization", "Performance", POS, DUAL, role="mediation",
                        mediator="Role clarity (scale)")], "M2_2024", 1)
    assert lab["effect_type"] == "INDIRECT" and lab["mediator"] == "Role clarity (scale)" and lab["needs_review"]


# ------------------------------------------------------------------ reconciliation order
def test_manual_override_wins():
    rels = zhao_paper("O1_2024", "Transparency", "Understanding", "Trust", NEG, POS)
    lab = label_of(rels, "O1_2024", 1, overrides={("O1_2024", 1): {"effect_type": "total", "mediator": None}})
    assert (lab["effect_type"], lab["decision"], lab["confidence"], lab["needs_review"]) == \
        ("TOTAL", "MANUAL_OVERRIDE", 1.0, False)


def test_quote_and_structure_agree_raises_confidence():
    rels = zhao_paper("A1_2024", "Transparency", "Understanding", "Trust", NEG, POS)
    lab = label_of(rels, "A1_2024", 1)
    q = v2.score_quote(rels[0]["quote"])
    assert lab["decision"] == "COMBINED_AGREEMENT" and lab["effect_type"] == "DIRECT"
    assert lab["confidence"] == round(min(0.98, v2.quote_confidence(q["best"], er.load_rules()) + 0.15), 2)
    assert not lab["needs_review"]
    ind = label_of(rels, "A1_2024", 2)
    assert ind["effect_type"] == "INDIRECT" and ind["confidence"] == 0.98


def test_strong_quote_against_structure_is_kept_but_flagged():
    q = "The indirect effect of accuracy on reliance was positive (ab = .20)."
    lab = label_of([rel("S1_2024", 1, "Accuracy", "Reliance", POS, q)], "S1_2024", 1)
    assert (lab["effect_type"], lab["decision"], lab["reason_code"]) == \
        ("INDIRECT", "STRONG_QUOTE_RULE", "quote_vs_structure")
    assert lab["needs_review"]


def test_weak_quote_against_structure_falls_back_to_unspecified():
    q = "The Sobel test was significant (z = 2.1)."     # INDIRECT 3.0 < strong 4.0, paper has no mediator
    lab = label_of([rel("S2_2024", 1, "Accuracy", "Reliance", POS, q)], "S2_2024", 1)
    assert (lab["effect_type"], lab["decision"]) == ("UNSPECIFIED", "FALLBACK_UNSPECIFIED") and lab["needs_review"]


def test_weak_quote_without_conflict_needs_review_below_cutoff():
    q = "After controlling for the mediator, accuracy still predicted reliance."   # DIRECT 3.0
    lab = label_of([rel("S3_2024", 1, "Accuracy", "Reliance", POS, q)], "S3_2024", 1)
    assert (lab["effect_type"], lab["decision"], lab["confidence"]) == ("DIRECT", "QUOTE_RULE", 0.7)
    assert lab["needs_review"]


def test_cue_less_row_in_mediation_paper_is_never_forced_to_direct():
    rels = [rel("C1_2024", 1, "Transparency", "Trust", POS, "Transparency predicted trust (b = .30)."),
            rel("C1_2024", 2, "Transparency", "Trust", POS, "The indirect effect via understanding was positive.",
                role="mediation", mediator="Understanding")]
    lab = label_of(rels, "C1_2024", 1)
    assert (lab["effect_type"], lab["reason_code"]) == ("UNSPECIFIED", "c_or_c_prime") and lab["needs_review"]


def test_mediator_name_found_in_quote():
    rels = [rel("E1_2024", 1, "Transparency", "Trust", POS,
                "Transparency increased trust through perceived understanding (indirect effect = .12)."),
            rel("E1_2024", 2, "Transparency", "Understanding", POS, "Transparency raised understanding."),
            rel("E1_2024", 3, "Understanding", "Trust", POS, "Understanding raised trust."),
            rel("E1_2024", 4, "Transparency", "Workload", POS, "Transparency raised workload."),
            rel("E1_2024", 5, "Workload", "Trust", NEG, "Workload lowered trust.")]
    lab = label_of(rels, "E1_2024", 1)
    assert lab["effect_type"] == "INDIRECT" and lab["mediator"] == "Understanding"


# ------------------------------------------------------------------ gap-map policy
CROSS = [rel("P2_2021", 1, "Accuracy", "Reliance", POS, "The direct effect of accuracy on reliance was positive."),
         rel("P3_2022", 1, "Accuracy", "Reliance", NEG, "The direct effect of accuracy on reliance was negative."),
         rel("P2_2021", 2, "Workload", "Errors", POS, "Workload increased errors (beta = .21)."),
         rel("P3_2022", 2, "Workload", "Errors", POS, "Workload increased errors (beta = .18).")]


def test_true_contradiction_and_papers_per_side():
    cells = cells_v2(CROSS)
    assert cells[("Accuracy", "Reliance")]["status"] == "TRUE_CONTRADICTION"
    assert cells[("Workload", "Errors")]["status"] == "CONSISTENT"
    strict = cells_v2(CROSS, rules_with(min_papers_each_side_for_true_contradiction=2))
    assert strict[("Accuracy", "Reliance")]["status"] != "TRUE_CONTRADICTION"


def test_suppression_is_never_a_contradiction_unless_policy_says_so():
    rels = ZHAO[:2]
    assert cells_v2(rels)[("Transparency", "Trust")]["status"] == "SUPPRESSION_MECHANISM"
    loose = cells_v2(rels, rules_with(treat_suppression_as_contradiction=True))
    assert loose[("Transparency", "Trust")]["status"] == "TRUE_CONTRADICTION"


def test_insufficient_data_rules():
    one = [rel("I1_2024", 1, "Feedback", "Satisfaction", POS, "Feedback impacts satisfaction.")]
    assert cells_v2(one)[("Feedback", "Satisfaction")]["status"] == "INSUFFICIENT_DATA"
    assert cells_v2(one, rules_with(min_papers_for_status=1))[("Feedback", "Satisfaction")]["status"] == "CONSISTENT"
    unrev = triad_paper("I2_2024", POS, NEG, second_mediator=True) + \
        triad_paper("I3_2024", POS, NEG, second_mediator=True)
    c = cells_v2(unrev)[("Autonomy", "Performance")]
    assert all(r["effect_type"] == "UNSPECIFIED" for r in c["rows"])
    # + / - only from unreviewed "c or c'" rows: no TRUE_CONTRADICTION; the suppression candidates stay visible
    assert c["status"] == "SUPPRESSION_MECHANISM" and c["status_v1"] == "TRUE_CONTRADICTION"
    assert c["contradictions_unreviewed"] and not c["contradictions"]
    assert {s["scope"] for s in c["suppression"]} == {"candidate"}


# ------------------------------------------------------------------ v1 regression (PR #10 scenarios)
def test_v1_scenarios_keep_their_status_with_v1_like_policy():
    from tests.test_effect_separation import CONSTRUCTS, RELS, YEARS
    variables = {var_key(n, ""): {"var_key": var_key(n, ""), "raw_name": n, "measure": "", "construct": n,
                                  "polarity": 1, "status": "confirmed"} for n in CONSTRUCTS}
    tests, _ = build_tests(RELS, variables, YEARS)
    v1_cells = ecd.analyze_cells(tests, ecd.labels_for_rows(RELS), variables)
    rules = rules_with(min_papers_for_status=1, unreviewed_only_is_insufficient=False)
    v2_cells = v2.analyze_cells_v2(tests, v2.labels_for_rows_v2(RELS, rules), variables, rules=rules)
    assert {k: c["status"] for k, c in v1_cells.items()} == {k: c["status"] for k, c in v2_cells.items()}
    v1_types = {(r["citekey"], r["row_no"]): r["effect_type"] for r in ecd.labels_for_rows(RELS).values()}
    v2_types = {k: lab["effect_type"] for k, lab in v2.labels_for_rows_v2(RELS, rules).items()}
    assert v1_types == v2_types


# ------------------------------------------------------------------ speed + real-file pipeline
def test_500_relations_speed():
    names = ["Transparency", "Accuracy", "Autonomy", "Feedback", "Workload", "Trust", "Reliance", "Performance",
             "Satisfaction", "Errors"]
    rels = []
    for p in range(50):
        ck = f"S{p:02d}_2024"
        for i in range(10):
            role = "mediation" if i % 4 == 0 else "direct"
            rels.append(rel(ck, i + 1, names[(p + i) % 5], names[5 + (p * 3 + i) % 5], POS if (p + i) % 3 else NEG,
                            "The indirect effect via motivation was positive (ab = .2)." if role == "mediation"
                            else "Across the total sample, X affected Y (beta = .2).",
                            role=role, mediator="Motivation (scale)" if role == "mediation" else None))
    assert len(rels) == 500
    v2.labels_for_rows_v2(rels[:10])   # warm-up: rules file read + regex compile
    start = time.perf_counter()
    cells = cells_v2(rels)
    elapsed = time.perf_counter() - start
    print(f"500 relations, v2 labels + cells: {elapsed * 1000:.0f} ms")
    assert cells and elapsed < 1.0, elapsed


def test_analyze_db_v2_leaves_main_db_schema_unchanged(tmp_path):
    main, store = tmp_path / "research_gap.db", tmp_path / "research_gap_effects.db"
    old = db.DB_PATH
    db.DB_PATH = str(main)
    try:
        db.init_db()
    finally:
        db.DB_PATH = old
    rels = [r for r in ZHAO if r["citekey"] != "Z4_2023"] + triad_paper("D1_2024", POS, NEG)   # Z4 shares the pair
    conn = sqlite3.connect(main)
    with conn:
        for ck in sorted({r["citekey"] for r in rels}):
            conn.execute("INSERT INTO papers (citekey, year) VALUES (?, 2024)", (ck,))
        for r in rels:
            cols = list(r)
            conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                         [r[k] for k in cols])
        for v in variables_for(rels).values():
            conn.execute("INSERT INTO variables (var_key, raw_name, measure, construct, polarity, status) "
                         "VALUES (?, ?, '', ?, 1, 'confirmed')", (v["var_key"], v["raw_name"], v["construct"]))
    conn.close()
    before = es.schema_signature(str(main))
    es.sync_from_db(str(main), str(store))               # v1 labels in the store
    rid = sqlite3.connect(main).execute(
        "SELECT id FROM relationships WHERE citekey = 'Z1_2020' AND row_no = 1").fetchone()[0]
    es.set_override("TOTAL", relation_id=rid, store_path=str(store))
    cells = v2.analyze_db_v2(str(main), str(store))
    assert es.schema_signature(str(main)) == before
    assert cells[("Autonomy", "Performance")]["status"] == "SUPPRESSION_MECHANISM"
    # the manual TOTAL label (tier 0) is used: Z1 now has total(-) vs indirect(+) -> still competitive
    z1 = [r for r in cells[("Transparency", "Trust")]["rows"] if r["row_no"] == 1][0]
    assert z1["effect_type"] == "TOTAL" and z1["source_method"] == "MANUAL"
    triads = sqlite3.connect(store).execute("SELECT citekey, mediation_pattern FROM mediation_triads").fetchall()
    assert ("D1_2024", "COMPETITIVE") in triads


# ------------------------------------------------------------------ eval: v1 vs v2 comparison
def test_compare_script_on_self_contained_labels(tmp_path):
    from eval.compare_effect_classifiers import compare, main
    from eval.score_effect_classifier import load_labels, rows_for

    def lab(ck, row, expected, r):
        keep = ("iv", "dv", "mediator", "structural_role", "functional_form", "quote", "page")
        return {"citekey": ck, "row_no": row, "expected": expected, "row": {k: r[k] for k in keep}}

    trap = rel("L1_2024", 1, "Trust", "Reliance", POS, "The total effect across the total sample was positive.")
    guard = rel("L2_2024", 1, "Trust", "Reliance", POS, "A total of 300 participants; trust predicted reliance.")
    pair = triad_paper("L3_2024", POS, NEG)
    labels = [lab("L1_2024", 1, "TOTAL", trap), lab("L2_2024", 1, "UNSPECIFIED", guard),
              lab("L3_2024", 1, "INDIRECT", pair[0]), lab("L3_2024", 2, "DIRECT", pair[1]),
              lab("L3_2024", 3, "UNSPECIFIED", pair[2]), lab("L3_2024", 4, "UNSPECIFIED", pair[3])]
    path = tmp_path / "labels.json"
    path.write_text(__import__("json").dumps({"labels": labels}), encoding="utf-8")
    loaded = load_labels(str(path))
    res = compare(loaded, rows_for(loaded, None))
    assert res["v2"]["correct"] == 6 and res["v2_meets_target"] and res["not_worse"]
    assert {(m["citekey"], m["row_no"]) for m in res["fixed"]} >= {("L3_2024", 1), ("L3_2024", 2)}
    assert not res["broken"]
    assert main([str(path), "--json", str(tmp_path / "out.json")]) == 0
