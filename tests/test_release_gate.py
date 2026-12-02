"""Tests for the stratified answer keys, the schema validator and the release gate
(eval/schema_validator.py, eval/stratified_keys.py, eval/release_gate.py).

Run from the project root:
    python -m pytest tests/test_release_gate.py -q
No AI call, no real database, no PDF: made-up answer keys and model outputs with known answers.

Made-up data: 4 stratified keys, 60 gold rows
  SA, SB  survey_sem (16 rows each): 4 X x 4 Y; rows 1-2 are indirect paths via Role Clarity,
          rows 1-10 come from one long table spanning pages 12-13, rows 15-16 are in the appendix
  EA, EB  experiment (14 rows each): 4 X x 3 Y + 2 moderation rows (Study 2), row 12 in the appendix
Model outputs (pred_*):
  v1             12 errors: 2 mediations as direct, 3 appendix misses, 1 long-table miss,
                 4 flipped signs, 2 other misses; 1 invented extra row per paper
  v2_better      fixes 10 of the 12, and drops EA::G01 (a core hypothesis) -> 10 wins, 1 regression
  v3_paraphrased v1 with every 4th row's names written with other words
"""

import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import reliable_keys as rk  # noqa: E402
import reliable_match as rm  # noqa: E402
import release_gate as rg  # noqa: E402
import run_reliable_eval as rre  # noqa: E402
import schema_validator as sv  # noqa: E402
import stratified_keys as sk  # noqa: E402

EXAMPLES = ROOT / "eval" / "answer_keys" / "_examples"

SURVEY_X = ["Work Monitoring Software", "Perceived Usefulness", "Trust in AI", "Perceived Risk"]
SURVEY_Y = ["Task Performance", "Behavioral Intention", "Continuance Usage", "Job Satisfaction"]
EXP_X = ["AI Advice Transparency", "Explanation Provided", "Human Oversight", "Time Pressure"]
EXP_Y = ["Algorithmic Trust", "Decision Accuracy", "Response Time"]
ALIASES = {
    "Work Monitoring Software": (["electronic monitoring", "work monitoring"], ["self-monitoring", "peer monitoring"]),
    "Task Performance": (["job performance", "work performance"], ["firm performance", "contextual performance"]),
    "Role Clarity": (["task clarity"], ["role ambiguity", "role conflict"]),
    "Trust in AI": (["AI trust"], ["distrust in AI"]),
    "Algorithmic Trust": (["trust in AI", "advice utilization"], ["distrust in AI", "human trust"]),
    "Failure Severity": (["error severity"], ["failure frequency"]),
    "AI Advice Transparency": (["explanation transparency"], ["AI accuracy"]),
}
PARAPHRASE = {"Work Monitoring Software": "Electronic work monitoring", "Perceived Usefulness": "PU",
              "Trust in AI": "Trust toward AI", "Perceived Risk": "Risk perceptions",
              "Task Performance": "Job performance", "Behavioral Intention": "Behavioural intentions",
              "Continuance Usage": "Continuance use", "Job Satisfaction": "Satisfaction with the job",
              "AI Advice Transparency": "Transparency of AI advice", "Explanation Provided": "Explanations provided",
              "Human Oversight": "Oversight by humans", "Time Pressure": "Time pressure condition",
              "Algorithmic Trust": "Trust in algorithms", "Decision Accuracy": "Accuracy of decisions",
              "Response Time": "Response times"}


# ============================================================ made-up keys
def anchor(ck, gid):
    return f"{ck} reports that path {gid} was statistically significant in the focal model"


def survey_key(ck):
    rels = []
    for n, (x, y) in enumerate([(x, y) for x in SURVEY_X for y in SURVEY_Y], start=1):
        gid = f"G{n:02d}"
        appendix = n >= 15
        long_row = n <= 10
        pages = [22 + n % 2] if appendix else ([12, 13] if long_row else [14])
        r = {"gold_id": gid, "x_canonical": x, "y_canonical": y, "m_or_mod_canonical": None,
             "relationship_role": "DIRECT", "effect_type": "DIRECT",
             "direction": "NEGATIVE" if n % 3 == 0 else "POSITIVE",
             "source_section": "APPENDIX" if appendix else "MAIN",
             "table_id": "Appendix B1" if appendix else ("Table 4" if long_row else "Table 5"),
             "is_long_table_row": long_row, "page_numbers": pages, "grounding_anchors": [anchor(ck, gid)],
             "importance_tier": "ROBUSTNESS_APPENDIX" if appendix else ("CORE_HYPOTHESIS" if n <= 12 else "SECONDARY_PATH"),
             "design_specific": {"hypothesis_label": f"H{n}", "mediation_triad_group": None,
                                 "is_competitive_suppression": False,
                                 "stat_anchor": {"beta": -0.2 if n % 3 == 0 else 0.2, "p_band": "lt_0.01",
                                                 "ci_excludes_zero": True}}}
        if n in (1, 2):
            r.update(m_or_mod_canonical="Role Clarity", relationship_role="MEDIATION", effect_type="INDIRECT")
            r["design_specific"]["mediation_triad_group"] = "T1"
        rels.append(r)
    return wrap(ck, "survey_sem", rels, appendix_start=21)


def experiment_key(ck):
    rels = []
    pairs = [(x, y, None) for x in EXP_X for y in EXP_Y]
    pairs += [("AI Advice Transparency", "Algorithmic Trust", "Failure Severity"),
              ("Explanation Provided", "Algorithmic Trust", "Failure Severity")]
    for n, (x, y, mod) in enumerate(pairs, start=1):
        gid = f"G{n:02d}"
        appendix = n == 12
        r = {"gold_id": gid, "x_canonical": x, "y_canonical": y, "m_or_mod_canonical": mod,
             "relationship_role": "MODERATION" if mod else "MAIN_EFFECT", "effect_type": "DIRECT",
             "direction": "NEGATIVE" if n % 4 == 0 else "POSITIVE",
             "source_section": "APPENDIX" if appendix else "MAIN", "table_id": "Table S1" if appendix else "Table 2",
             "is_long_table_row": False, "page_numbers": [19] if appendix else [8 + n % 3],
             "grounding_anchors": [anchor(ck, gid)],
             "importance_tier": "ROBUSTNESS_APPENDIX" if appendix else "CORE_HYPOTHESIS",
             "design_specific": {"study_number": "Study 2" if mod else "Study 1",
                                 "manipulation_x": f"{x} (high vs. low)", "baseline_condition": f"low {x}",
                                 "contrast_type": "INTERACTION_2WAY" if mod else "MAIN_EFFECT",
                                 "stat_anchor": {"f_or_t_value": "F=9.1", "p_band": "lt_0.01"}}}
        rels.append(r)
    return wrap(ck, "experiment", rels, appendix_start=18)


def wrap(ck, ptype, rels, appendix_start):
    used = {r[f] for r in rels for f in ("x_canonical", "y_canonical", "m_or_mod_canonical") if r[f]}
    aliases = {n: {"accepted_aliases": list(ALIASES.get(n, ([], []))[0]),
                   "forbidden_confusions": list(ALIASES.get(n, ([], []))[1])} for n in sorted(used)}
    app = [r["gold_id"] for r in rels if r["source_section"] == "APPENDIX"]
    lng = [r["gold_id"] for r in rels if r["is_long_table_row"]]
    slices = [{"slice_id": "appendix_only", "keep_pages": sorted({p for r in rels if r["gold_id"] in app
                                                                  for p in r["page_numbers"]}),
               "expected_gold_ids": app}]
    if lng:
        slices.append({"slice_id": "long_table_only", "keep_pages": [12, 13], "expected_gold_ids": lng})
    return {"schema_version": "1.0",
            "paper_metadata": {"citekey": ck, "paper_type": ptype, "sub_method": "PLS_SEM" if ptype == "survey_sem" else "LAB",
                               "has_appendix": True, "appendix_start_page": appendix_start, "table_density": "HIGH",
                               "include_controls_policy": False, "annotator_notes": "made-up", "last_verified_at": "2026-12-02"},
            "construct_aliases": aliases, "expected_relations": rels, "perturbation_slices": slices}


RAW = {"SA": survey_key("SA"), "SB": survey_key("SB"), "EA": experiment_key("EA"), "EB": experiment_key("EB")}
KEYS = {ck: rk.normalize_key(sk.to_internal(d)) for ck, d in RAW.items()}


# ============================================================ made-up model outputs
def pred_of(ck, g, **change):
    p = {"iv": g["iv"], "dv": g["dv"], "moderator": g.get("moderator"), "mediator": g.get("mediator"),
         "structural_role": g["structural_role"], "functional_form": g["functional_form"],
         "effect_type": g.get("effect_type"), "page": g["page_numbers"][0],
         "quote": f"As Table X shows, {anchor(ck, g['gold_id'])}."}
    p.update(change)
    return p


def flip(form):
    return "linear_negative" if form == "linear_positive" else "linear_positive"


# (citekey, gold_id) -> fault in v1
V1_FAULTS = {("SA", "G01"): "as_direct", ("SA", "G02"): "as_direct", ("SA", "G15"): "drop", ("SA", "G16"): "drop",
             ("SA", "G09"): "drop", ("SB", "G15"): "drop", ("SB", "G06"): "flip", ("EA", "G13"): "flip",
             ("EA", "G03"): "drop", ("EA", "G10"): "flip", ("EB", "G07"): "drop", ("EB", "G05"): "flip"}
V2_STILL_WRONG = {("SB", "G06"), ("EB", "G05")}
V2_REGRESSION = ("EA", "G01")


def apply_fault(ck, g, fault):
    if fault == "drop":
        return None
    if fault == "flip":
        return pred_of(ck, g, functional_form=flip(g["functional_form"]))
    if fault == "as_direct":
        return pred_of(ck, g, structural_role="direct", mediator=None, effect_type="direct")
    return pred_of(ck, g)


def extra_row(ck):
    return {"iv": "Firm size", "dv": "Stock return", "moderator": None, "mediator": None, "structural_role": "direct",
            "functional_form": "linear_positive", "page": 3,
            "quote": "Prior studies found that firm size raises stock returns (Smith 2010)."}


def make_preds(api_calls=(6.5, 7.2)):
    v1, v2, v3 = {}, {}, {}
    for ck, key in KEYS.items():
        r1, r2, r3 = [], [], []
        for i, g in enumerate(key["relationships"]):
            k = (ck, g["gold_id"])
            p1 = apply_fault(ck, g, V1_FAULTS.get(k))
            if p1:
                r1.append(p1)
                p3 = dict(p1)
                if i % 4 == 0:
                    p3["iv"] = PARAPHRASE.get(p1["iv"], p1["iv"])
                    p3["dv"] = PARAPHRASE.get(p1["dv"], p1["dv"])
                r3.append(p3)
            if k == V2_REGRESSION:
                continue
            p2 = apply_fault(ck, g, V1_FAULTS.get(k)) if k in V2_STILL_WRONG else pred_of(ck, g)
            r2.append(p2)
        for r in (r1, r2, r3):
            r.append(extra_row(ck))
        v1[ck] = {"rels": r1, "run_info": {"prompt_version": "v1", "model": "fake", "api_calls": api_calls[0]}}
        v2[ck] = {"rels": r2, "run_info": {"prompt_version": "v2", "model": "fake", "api_calls": api_calls[1],
                                           "prompt_sha256": "b703a"}}
        v3[ck] = {"rels": r3, "run_info": {"prompt_version": "v1", "model": "fake", "api_calls": api_calls[0]}}
    return v1, v2, v3


V1, V2, V3 = make_preds()
CFG = rm.MatchConfig(name_min=75, borderline_band=10)


def run(preds, label="x", n_boot=1000, seed=42, cfg=CFG, keys=None):
    return rg.evaluate_release(label, keys or KEYS, preds, {}, cfg, n_boot=n_boot, seed=seed)


def compare(pa, pb, n_boot=1000, seed=42, rules=None):
    a, b = run(pa, "A", n_boot, seed), run(pb, "B", n_boot, seed)
    cmp = rg.compare_release(a, b, rules or rg.GateRules(), n_boot, seed)
    return a, b, cmp


# ============================================================ schema validator
def test_examples_from_the_spec_are_valid():
    for path in sorted(EXAMPLES.glob("*.yaml")):
        errors, warnings = sv.validate_file(path)
        assert errors == [], (path.name, errors)


def test_made_up_keys_are_valid_and_have_60_gold_rows():
    total = 0
    for ck, d in RAW.items():
        errors, _ = sv.validate_stratified(d)
        assert errors == [], (ck, errors)
        total += len(d["expected_relations"])
    assert total == 60


def test_experiment_without_baseline_or_study_is_blocked_by_name():
    d = copy.deepcopy(RAW["EA"])
    del d["expected_relations"][0]["design_specific"]["baseline_condition"]
    d["expected_relations"][1]["design_specific"]["study_number"] = ""
    errors, _ = sv.validate_stratified(d)
    assert any(e.startswith("G01:") and "baseline_condition" in e for e in errors)
    assert any(e.startswith("G02:") and "study_number" in e for e in errors)


def test_survey_duplicate_gold_id_and_bad_values_are_blocked():
    d = copy.deepcopy(RAW["SA"])
    d["expected_relations"][1]["gold_id"] = "G01"
    d["expected_relations"][2]["direction"] = "UP"
    d["expected_relations"][3]["design_specific"]["stat_anchor"]["p_band"] = None
    d["perturbation_slices"][0]["expected_gold_ids"].append("G99")
    errors, _ = sv.validate_stratified(d)
    assert any("duplicate gold_id" in e for e in errors)
    assert any(e.startswith("G03:") and "direction" in e for e in errors)
    assert any(e.startswith("G04:") and "p_band" in e for e in errors)
    assert any("G99" in e for e in errors)


def test_mediation_needs_mediator_and_triad_group():
    d = copy.deepcopy(RAW["SA"])
    d["expected_relations"][0]["m_or_mod_canonical"] = None
    d["expected_relations"][1]["design_specific"]["mediation_triad_group"] = None
    errors, _ = sv.validate_stratified(d)
    assert any(e.startswith("G01:") and "mediator" in e for e in errors)
    assert any(e.startswith("G02:") and "mediation_triad_group" in e for e in errors)


def test_invalid_key_stops_the_run_before_scoring(tmp_path):
    d = copy.deepcopy(RAW["EA"])
    del d["expected_relations"][0]["design_specific"]["baseline_condition"]
    (tmp_path / "EA.json").write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(sk.AnswerKeyError) as e:
        sk.load_all_keys(tmp_path / "no_gold", tmp_path)
    assert "EA.json" in str(e.value) and "baseline_condition" in str(e.value)


# ============================================================ formats and backward compatibility
def test_yaml_and_json_keys_load_the_same(tmp_path):
    yaml = pytest.importorskip("yaml")
    (tmp_path / "y").mkdir()
    (tmp_path / "j").mkdir()
    (tmp_path / "y" / "SA.yaml").write_text(yaml.safe_dump(RAW["SA"], sort_keys=False), encoding="utf-8")
    (tmp_path / "j" / "SA.json").write_text(json.dumps(RAW["SA"]), encoding="utf-8")
    ky = sk.load_all_keys(tmp_path / "none", tmp_path / "y")
    kj = sk.load_all_keys(tmp_path / "none", tmp_path / "j")
    assert ky == kj and len(ky["SA"]["relationships"]) == 16


def test_old_gold_keys_still_load_and_stratified_key_wins(tmp_path):
    keys = sk.load_all_keys(answer_dir=tmp_path)            # real eval/gold/*.json, no stratified key
    old = rk.load_keys()
    assert set(keys) == set(old)
    for ck in old:
        assert [r["gold_id"] for r in keys[ck]["relationships"]] == [r["gold_id"] for r in old[ck]["relationships"]]
        assert keys[ck]["key_format"] == "legacy_json"
    ck = sorted(old)[0]
    d = copy.deepcopy(RAW["SA"])
    d["paper_metadata"]["citekey"] = ck
    (tmp_path / f"{ck}.json").write_text(json.dumps(d), encoding="utf-8")
    notes = []
    keys = sk.load_all_keys(answer_dir=tmp_path, notes=notes)
    assert keys[ck]["key_format"] == "stratified_1.0" and any("used instead of" in n for n in notes)


def test_converter_keeps_every_old_row(tmp_path):
    """Old key -> stratified draft -> harness format gives the same rows as the old key."""
    for path in sorted(rk.GOLD_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        old = rk.normalize_key(data, rk.load_meta().get(data["citekey"]))
        draft = sk.from_legacy(data, rk.load_meta().get(data["citekey"]))
        new = rk.normalize_key(sk.to_internal(draft))
        assert len(new["relationships"]) == len(old["relationships"])
        for a, b in zip(old["relationships"], new["relationships"]):
            for f in ("gold_id", "iv", "dv", "moderator", "mediator", "structural_role", "functional_form",
                      "page", "section", "priority"):
                assert a.get(f) == b.get(f), (path.name, a["gold_id"], f)
            assert set(a.get("iv_aliases") or []) <= set(b["iv_aliases"]) | {b["iv"]}
    path, todo = sk.convert(sorted(p.stem for p in rk.GOLD_DIR.glob("*.json"))[0], answer_dir=tmp_path)
    assert path.parent == tmp_path / "drafts"
    assert sk.load_all_keys(tmp_path / "none", tmp_path) == {}       # drafts are not loaded
    with pytest.raises(SystemExit):
        sk.convert(path.stem, answer_dir=tmp_path)                   # never overwrites


def test_release_scoring_equals_reliable_scoring_on_old_keys():
    """With an old key (no forbidden list, no page_numbers) the gate scores exactly like PR #11."""
    old = {ck: sk.enrich_legacy(k) for ck, k in rk.load_keys().items()}
    preds = {}
    for ck, k in old.items():
        rows = [{f: g.get(f) for f in ("iv", "dv", "moderator", "mediator", "structural_role", "functional_form",
                                       "page", "quote")} for i, g in enumerate(k["relationships"]) if i % 5]
        preds[ck] = {"rels": rows, "run_info": {}}
    cfg = rm.MatchConfig()
    a = rre.evaluate_label("x", old, preds, {}, cfg, n_boot=100, seed=1)
    b = rg.evaluate_release("x", old, preds, {}, cfg, n_boot=100, seed=1)
    assert a["metrics"] == b["metrics"] and a["ci"] == b["ci"]


# ============================================================ forbidden confusions
def test_forbidden_confusions_are_never_matched_even_with_a_high_embedding_score():
    loose = rm.MatchConfig(name_min=75, borderline_band=10, embedder=lambda a, b: 0.99)   # "everything is similar"
    blocked = allowed = controls = 0
    for ck, key in KEYS.items():
        for g in key["relationships"]:
            for field in ("iv", "dv", "mediator", "moderator"):
                for term in (g.get("forbidden") or {}).get(field) or []:
                    p = pred_of(ck, g, **{field: term})
                    m = rg.match_paper_guarded([g], [p], loose)
                    assert m["pairs"] == [], (ck, g["gold_id"], field, term)
                    assert m["blocked"] and m["blocked"][0]["forbidden"] in g["forbidden"][field]
                    blocked += 1
                    if "distrust" in term:                          # also stopped by the old negation guard
                        continue
                    controls += 1
                    g_open = dict(g, forbidden={})                 # control: without the list it WOULD match
                    allowed += bool(rg.match_paper_guarded([g_open], [p], loose)["pairs"])
    assert blocked >= 40 and controls >= 30 and allowed == controls
    for ck, key in KEYS.items():                                   # correct names and aliases still match
        for g in key["relationships"]:
            assert rg.match_paper_guarded([g], [pred_of(ck, g)], loose)["pairs"]
            for field in ("iv", "dv"):
                for alias in g.get(f"{field}_aliases") or []:
                    assert rg.match_paper_guarded([g], [pred_of(ck, g, **{field: alias})], loose)["pairs"], alias


def test_forbidden_pairs_do_not_enter_fuzzy_matches_in_a_full_run():
    preds = copy.deepcopy(V2)
    for ck in preds:
        for g in KEYS[ck]["relationships"]:
            for field in ("iv", "dv"):
                for term in (g.get("forbidden") or {}).get(field) or []:
                    preds[ck]["rels"].append(pred_of(ck, g, **{field: term}))
    r = run(preds)
    for p in r["papers"]:
        for g in p["gold"]:
            if g["found"]:
                assert not any(t.lower() in (g["pred_text"] or "").lower()
                               for t in ("distrust", "human trust", "firm performance", "peer monitoring",
                                         "self-monitoring", "contextual performance", "ai accuracy"))
    assert sum(len(p["blocked"]) for p in r["papers"]) > 0


def test_trust_vs_distrust_is_rejected():
    g = KEYS["EA"]["relationships"][0]
    p = pred_of("EA", g, dv="Distrust in AI")
    assert rg.match_paper_guarded([g], [p], CFG)["pairs"] == []


# ============================================================ grounding
def test_grounding_needs_right_page_and_anchor():
    r = run(V2)
    assert r["metrics"]["grounding"] == 1.0
    bad = copy.deepcopy(V2)
    bad["SA"]["rels"][0]["page"] = 40                                 # wrong page
    bad["SA"]["rels"][1]["quote"] = "Something that is not in the paper at all."
    r = run(bad)
    sa = {g["gold_id"]: g for g in r["papers"][[p["citekey"] for p in r["papers"]].index("SA")]["gold"]}
    assert sa["G01"]["grounded"] is False and "wrong_page" in sa["G01"]["errors"]
    assert sa["G02"]["grounded"] is False and "quote_not_found" in sa["G02"]["errors"]
    assert not sa["G01"]["full"]


# ============================================================ metrics, diff, gate
def test_v1_errors_land_in_the_right_taxonomy_codes():
    r = run(V1)
    t = rg.taxonomy_counts(r["papers"])
    assert t["MEDIATION_MERGED_TO_DIRECT"] == 2
    assert t["MISSED_APPENDIX"] == 3
    assert t["MISSING_LONG_TABLE_ROW"] == 1
    assert t["FLIPPED_DIRECTION"] == 4
    assert t["EXTRA_HALLUCINATED_RELATION"] == 4
    assert r["metrics"]["core"] == 60 and r["metrics"]["core_found"] == 54


def test_v1_to_v2_is_10_wins_1_regression_and_ships():
    a, b, cmp = compare(V1, V2)
    assert len(cmp["fixes"]) == 10 and len(cmp["regressions"]) == 1
    assert cmp["regressions"][0]["key"] == V2_REGRESSION
    gate = cmp["gate"]
    assert gate["decision"] == "SHIP", gate
    report = rg.compare_report(a, b, cmp)
    for n in range(1, 7):
        assert f"## Block {n} " in report
    assert "fixed (A wrong → B right) = 10" in report and "regression (A right → B wrong) = 1" in report
    assert "EA::G01" in report


def test_gate_rejects_three_more_core_regressions():
    v2 = copy.deepcopy(V2)
    for ck, gid in (("SB", "G01"), ("SB", "G02"), ("EB", "G01")):       # right in v1, now dropped
        key_rows = KEYS[ck]["relationships"]
        target = next(g for g in key_rows if g["gold_id"] == gid)
        v2[ck]["rels"] = [p for p in v2[ck]["rels"] if not (p["iv"] == target["iv"] and p["dv"] == target["dv"]
                                                            and p.get("mediator") == target.get("mediator")
                                                            and p.get("moderator") == target.get("moderator"))]
    _, _, cmp = compare(V1, v2)
    gate = cmp["gate"]
    assert gate["decision"] == "REJECT"
    assert [c["passed"] for c in gate["criteria"]][1] is False


def test_gate_rejects_grounding_below_90_percent():
    v2 = copy.deepcopy(V2)
    n = 0
    for ck in v2:
        for p in v2[ck]["rels"][:2]:
            p["quote"] = "A sentence the model made up."
            n += 1
    _, b, cmp = compare(V1, v2)
    assert cmp["b"]["grounding"] < 0.90
    assert cmp["gate"]["decision"] == "REJECT" and cmp["gate"]["criteria"][2]["passed"] is False


def test_gate_rejects_cost_increase_above_20_percent():
    _, v2_costly, _ = make_preds(api_calls=(6.5, 8.0))
    _, _, cmp = compare(V1, v2_costly)
    assert cmp["gate"]["decision"] == "REJECT" and cmp["gate"]["criteria"][3]["passed"] is False


def test_gate_rejects_when_b_is_not_better():
    _, _, cmp = compare(V2, V1)
    assert cmp["gate"]["decision"] == "REJECT" and cmp["gate"]["criteria"][0]["passed"] is False


def test_paraphrased_names_change_f1_by_less_than_2_points_and_borderline_is_listed():
    a, b, cmp = compare(V1, V3)
    assert abs(cmp["b"]["f1"] - cmp["a"]["f1"]) < 0.02
    report = rg.compare_report(a, b, cmp)
    block6 = report.split("## Block 6")[1]
    border = [g for p in b["papers"] for g in p["gold"] if g["found"] and g["min_name"] < 85]
    assert border, "the paraphrases should create some borderline pairs"
    for g in border:
        assert f"{g['citekey']}::{g['gold_id']}" in block6


def test_same_seed_gives_identical_report():
    a1, b1, c1 = compare(V1, V2, n_boot=1000, seed=42)
    a2, b2, c2 = compare(V1, V2, n_boot=1000, seed=42)
    assert rg.compare_report(a1, b1, c1) == rg.compare_report(a2, b2, c2)
    assert c1["gate"] == c2["gate"]


def test_speed_four_papers_1000_bootstrap_under_15_seconds():
    t = time.time()
    a, b, cmp = compare(V1, V2, n_boot=1000)
    rg.compare_report(a, b, cmp)
    assert time.time() - t < 15


def test_slice_scores_only_its_gold_rows():
    keys = sk.restrict_to_slice(KEYS, "appendix_only")
    assert {ck: [g["gold_id"] for g in k["relationships"]] for ck, k in keys.items()} == \
        {"SA": ["G15", "G16"], "SB": ["G15", "G16"], "EA": ["G12"], "EB": ["G12"]}
    assert set(sk.restrict_to_slice(KEYS, "long_table_only")) == {"SA", "SB"}


# ============================================================ command line
def _write_fixture(tmp_path, preds_by_label):
    ans = tmp_path / "answer_keys"
    ans.mkdir()
    for ck, d in RAW.items():
        (ans / f"{ck}.json").write_text(json.dumps(d), encoding="utf-8")
    out = tmp_path / "output"
    for label, preds in preds_by_label.items():
        (out / label).mkdir(parents=True)
        for ck, v in preds.items():
            (out / label / f"{ck}.json").write_text(json.dumps(
                {"citekey": ck, "tested_relationships": v["rels"], "run_info": v["run_info"]}), encoding="utf-8")
    (tmp_path / "gold").mkdir()
    return ["--answer-dir", str(ans), "--gold-dir", str(tmp_path / "gold"), "--output-dir", str(out),
            "--db", str(tmp_path / "missing.db"), "--runs-dir", str(tmp_path / "runs"),
            "--reports-dir", str(tmp_path / "reports"), "--boot", "200"]


def test_cli_compare_saves_runs_report_and_compares_saved_run(tmp_path):
    common = _write_fixture(tmp_path, {"v1": V1, "v2": V2})
    report, gate = rg.main(["--compare", "v1", "v2"] + common)
    assert gate["decision"] == "SHIP" and "## Block 6" in report
    runs = sorted((tmp_path / "runs").glob("*.json"))
    assert len(runs) == 2 and len(list((tmp_path / "reports").glob("*_gate_*.md"))) == 1
    assert not (tmp_path / "missing.db").exists()
    report2, gate2 = rg.main(["--compare", str(runs[0]), "v2"] + common)
    assert gate2["decision"] == "SHIP"
    _, gate3 = rg.main(["--compare", "v1", "v2", "--slice", "appendix_only", "--no-save"] + common)
    assert gate3["decision"] in ("SHIP", "REJECT")


def test_cli_exit_code_is_1_on_reject(tmp_path):
    common = _write_fixture(tmp_path, {"v1": V1, "v2": V2})
    res = subprocess.run([sys.executable, str(ROOT / "eval" / "release_gate.py"), "--compare", "v2", "v1",
                          "--no-save"] + common, capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})  # Windows console is not UTF-8
    assert res.returncode == 1, res.stderr[-2000:]
    assert "Decision: **REJECT**" in res.stdout
