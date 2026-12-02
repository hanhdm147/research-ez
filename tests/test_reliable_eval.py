"""Tests for the reliable evaluation harness (eval/run_reliable_eval.py and eval/reliable_*.py).

Run from the project root:
    python -m pytest tests/test_reliable_eval.py -q
No AI call, no real database: made-up answer keys and model outputs with known answers.

Made-up data: 4 papers, 60 gold rows (15 each)
  S1, S2  survey_sem  : 5 IVs x 3 DVs; S1 has 2 mediation rows (via Attitude)
  E1, E2  experiment  : 5 IVs x 3 DVs; E1 has 9 rows from one long table ("Table 2") and
                        3 rows from an online appendix ("Table B1"); E2 has 3 moderation rows
Model outputs:
  v1  survey papers: all rows, 1 wrong sign each, 1 invented extra row in S1;
      experiment papers: E1 misses 1 appendix + 2 long-table rows, E2 misses 3 rows
  v2  = v1 on survey papers; on experiment papers it fixes 5 of the 6 misses but gets one
      old-right row wrong (wrong sign) -> exactly 1 regression, 5 fixes, change only in "experiment"
  v3  = v1 with 20% of the rows written with other words (PU, WOM, "AI trust", ...)
"""

import itertools
import json
import random
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import reliable_keys as rk  # noqa: E402
import reliable_match as rm  # noqa: E402
import reliable_metrics as mt  # noqa: E402
import run_reliable_eval as rre  # noqa: E402

CFG = rm.MatchConfig()

SURVEY_IV = ["Perceived usefulness", "Perceived ease of use", "Trust in AI", "Perceived risk", "Social influence"]
SURVEY_DV = ["Behavioral intention", "Continuance usage", "Word of mouth"]
EXP_IV = ["Algorithmic advice (treatment)", "Explanation provided", "Human oversight", "Time pressure",
          "Task complexity"]
EXP_DV = ["Advice taking", "Decision accuracy", "Response time"]
PARAPHRASE = {"Perceived usefulness": "PU", "Word of mouth": "WOM", "Trust in AI": "Perceived trust in AI",
              "Behavioral intention": "Behavioural intentions", "Social influence": "SI",
              "Continuance usage": "Continuance use", "Perceived ease of use": "PEOU",
              "Perceived risk": "Risk perceptions", "Algorithmic advice (treatment)": "Algorithm advice",
              "Advice taking": "Advice utilization", "Decision accuracy": "Accuracy of decisions",
              "Response time": "Response times", "Explanation provided": "Explanations provided",
              "Human oversight": "Oversight by humans", "Time pressure": "Time pressure condition",
              "Task complexity": "Complexity of the task"}


# ============================================================ made-up data
def quote_of(ck, gid):
    return f"In {ck} the estimate for row {gid} was statistically significant in the main model"


def make_keys():
    keys = {}
    for ck, ptype, ivs, dvs in (("S1", "survey_sem", SURVEY_IV, SURVEY_DV), ("S2", "survey_sem", SURVEY_IV, SURVEY_DV),
                                ("E1", "experiment", EXP_IV, EXP_DV), ("E2", "experiment", EXP_IV, EXP_DV)):
        rels = []
        for n, (iv, dv) in enumerate(itertools.product(ivs, dvs), start=1):
            r = {"gold_id": f"{ck}-{n:02d}", "priority": "core", "iv": iv, "dv": dv, "moderator": None,
                 "mediator": None, "structural_role": "direct",
                 "functional_form": "linear_positive" if n % 3 else "linear_negative",
                 "relation_type": "causal", "is_main_or_robustness": "main", "page": 10 + n % 4,
                 "quote": quote_of(ck, f"{ck}-{n:02d}"), "evidence": f"OLS (Table {1 + n % 3})",
                 "study": "Study 1", "effect_size": 0.2}   # extra fields from newer keys must be ignored
            if ck == "S1" and n in (1, 4):
                r.update(structural_role="mediation", mediator="Attitude")
            if ck == "E1":
                r["evidence"] = "OLS (Table 2)" if n <= 9 else ("OLS (Table B1, Online Appendix)" if n >= 13 else "Figure 3")
            if ck == "E2" and n in (13, 14, 15):
                r.update(structural_role="moderation", moderator="Expertise (years)")
            rels.append(r)
        data = {"citekey": ck, "status": "reviewed", "paper_type": ptype, "relationships": rels}
        keys[ck] = data
    return keys


def pred_of(g, **change):
    p = {k: g.get(k) for k in ("iv", "dv", "moderator", "mediator", "structural_role", "functional_form", "page")}
    p["quote"] = g["quote"]
    p.update(change)
    return p


def flip(form):
    return "linear_negative" if form == "linear_positive" else "linear_positive"


def make_preds(keys):
    v1, v2, v3 = {}, {}, {}
    drop_v1 = {"E1": {"E1-01", "E1-02", "E1-13"}, "E2": {"E2-04", "E2-05", "E2-06"}}
    restore_v2 = {"E1-01", "E1-02", "E1-13", "E2-04", "E2-05"}           # 5 fixes, E2-06 stays missed
    for ck, key in keys.items():
        r1, r2, r3 = [], [], []
        for i, g in enumerate(key["relationships"]):
            gid = g["gold_id"]
            wrong = ck in ("S1", "S2") and gid.endswith("-07")
            p = pred_of(g, functional_form=flip(g["functional_form"]) if wrong else g["functional_form"])
            if gid not in drop_v1.get(ck, set()):
                r1.append(p)
                para = dict(p)
                if i % 5 == 0:
                    para["iv"] = PARAPHRASE.get(p["iv"], p["iv"])
                    para["dv"] = PARAPHRASE.get(p["dv"], p["dv"])
                r3.append(para)
            if ck.startswith("S"):
                r2.append(p)
            elif gid == "E2-10":                                           # the 1 regression in v2
                r2.append(dict(p, functional_form=flip(p["functional_form"])))
            elif gid not in drop_v1[ck] or gid in restore_v2:
                r2.append(p)
        if ck == "S1":
            extra = {"iv": "Firm size", "dv": "Stock return", "moderator": None, "mediator": None,
                     "structural_role": "direct", "functional_form": "linear_positive", "page": 3,
                     "quote": "An invented sentence that is nowhere in the paper at all, really"}
            r1.append(extra)
            r2.append(extra)
            r3.append(extra)
        v1[ck] = {"rels": r1, "run_info": {"prompt_version": "v1", "model": "fake"}}
        v2[ck] = {"rels": r2, "run_info": {"prompt_version": "v2", "model": "fake"}}
        v3[ck] = {"rels": r3, "run_info": {"prompt_version": "v1", "model": "fake"}}
    return v1, v2, v3


KEYS_RAW = make_keys()
KEYS = {ck: rk.normalize_key(d) for ck, d in KEYS_RAW.items()}
V1, V2, V3 = make_preds(KEYS_RAW)


def run(preds, n_boot=300, seed=0, pages=None, cfg=CFG):
    return rre.evaluate_label("x", KEYS, preds, pages or {}, cfg, n_boot=n_boot, seed=seed)


# ============================================================ matcher
def test_hungarian_matches_brute_force():
    rng = random.Random(1)
    for _ in range(60):
        n, m = rng.randint(1, 5), rng.randint(1, 5)
        w = [[rng.choice([0.0, rng.uniform(70, 100)]) for _ in range(m)] for _ in range(n)]
        got = sum(w[i][j] for i, j in rm.hungarian_max(w))
        best = 0.0
        for perm in itertools.permutations(range(max(n, m)), n):
            best = max(best, sum(w[i][j] for i, j in enumerate(perm) if j < m))
        assert abs(got - best) < 1e-6
        assert len({j for _, j in rm.hungarian_max(w)}) == len(rm.hungarian_max(w))   # one-to-one


def test_optimal_beats_greedy():
    """Greedy would give gold 'Trust' to the first model row; the optimum finds both pairs."""
    gold = [{"gold_id": "G1", "iv": "Trust in system", "dv": "Reliance", "structural_role": "direct"},
            {"gold_id": "G2", "iv": "Trust", "dv": "Reliance", "structural_role": "direct"}]
    pred = [{"iv": "Trust", "dv": "Reliance", "structural_role": "direct"},
            {"iv": "System trust", "dv": "Reliance", "structural_role": "direct"}]
    m = rm.match_paper([rk.normalize_key({"relationships": [g]})["relationships"][0] for g in gold], pred, CFG)
    assert {(pi, gi) for pi, gi, *_ in m["pairs"]} == {(0, 1), (1, 0)}


SYNONYMS = [("PU", "Perceived usefulness"), ("Perceived trust in AI", "AI trust"),
            ("Behavioural intentions", "Behavioral intention"), ("eWOM", "Electronic word of mouth"),
            ("Algorithmic advice", "Algorithm advice"), ("Intention to use", "Usage intention"),
            ("Trust in artificial intelligence", "Trust in AI"), ("PEOU", "Perceived ease of use")]
CONFUSABLE = [("Trust in AI", "Distrust in AI"), ("User satisfaction", "Employee satisfaction"),
              ("High workload", "Low workload"), ("Algorithm aversion", "Algorithm appreciation"),
              ("Customer loyalty", "Employee loyalty"), ("Use of AI", "Non-use of AI"),
              ("Positive affect", "Negative affect"), ("Human advice", "Algorithm advice"),
              ("Perceived accuracy", "Perceived inaccuracy"), ("Manager trust", "Worker trust"),
              ("Decision confidence", "Lack of decision confidence"), ("Acceptance of advice", "Rejection of advice"),
              ("Physician reliance", "Patient reliance"), ("Task success", "Task failure"),
              ("Data-rich algorithm ranking", "Data-poor algorithm ranking"), ("Consumer adoption", "Supplier adoption"),
              ("Expert performance", "Novice performance"), ("Increase in errors", "Decrease in errors"),
              ("Student engagement", "Teacher engagement"), ("Usage before training", "Usage after training")]


def test_synonyms_match():
    for a, b in SYNONYMS:
        assert rm.name_sim(a, b, [], CFG) >= CFG.name_min, (a, b, rm.name_sim(a, b, [], CFG))


def test_false_positive_rate_on_confusable_pairs_below_5_percent():
    fp = [(a, b) for a, b in CONFUSABLE if rm.name_sim(a, b, [], CFG) >= CFG.name_min]
    assert len(fp) / len(CONFUSABLE) < 0.05, fp
    # and the plain lexical score alone would accept most of them (the guards do the work)
    raw = rm.MatchConfig(use_guards=False)
    assert sum(rm.name_sim(a, b, [], raw) >= 70 for a, b in CONFUSABLE) >= len(CONFUSABLE) // 2


def test_strict_mode_needs_equal_names():
    s = rm.MatchConfig(strict=True)
    assert rm.name_sim("Trust (7-point scale)", "trust", [], s) == 100
    assert rm.name_sim("PU", "Perceived usefulness", [], s) == 0


def test_optional_embedder_is_used_but_guards_still_win():
    fake = lambda a, b: 0.95   # noqa: E731 - a stand-in for a local embedding model
    cfg = rm.MatchConfig(embedder=fake)
    assert rm.name_sim("Reliance on advice", "Advice adherence", [], cfg) >= 90
    assert rm.name_sim("Trust in AI", "Distrust in AI", [], cfg) == 0


# ============================================================ answer keys
def test_existing_gold_files_still_valid_and_metadata_merged():
    keys = rk.load_keys()
    assert {"Kim_2023", "Knight_2026"} <= set(keys)
    for ck in ("Kim_2023", "Knight_2026"):
        raw = json.loads((rk.GOLD_DIR / f"{ck}.json").read_text(encoding="utf-8"))
        errors, _ = rk.validate_key(raw)
        assert errors == []
        assert keys[ck]["paper_type"] in rk.PAPER_TYPES
        assert len(keys[ck]["relationships"]) == len(raw["relationships"])


def test_new_and_unknown_fields():
    k = KEYS["E1"]["relationships"]
    assert k[0]["table_id"] == "Table 2" and k[0]["section"] == "main"
    assert k[12]["table_id"] == "Table B1" and k[12]["section"] == "appendix"
    assert k[0]["study"] == "Study 1" and k[0]["effect_size"] == 0.2      # kept, not used
    assert KEYS["S1"]["relationships"][0]["effect_type"] == "indirect"
    errors, _ = rk.validate_key({"citekey": "X", "paper_type": "poem", "relationships": [
        {"gold_id": "A", "priority": "core", "iv": "a", "dv": "b", "structural_role": "direct",
         "functional_form": "linear_positive", "effect_type": "sideways", "page": 1}]})
    assert any("paper_type" in e for e in errors) and any("effect_type" in e for e in errors)


# ============================================================ metrics
def test_v1_numbers_and_taxonomy():
    r = run(V1)
    m = r["metrics"]
    assert m["core"] == 60 and m["core_found"] == 54
    assert m["pred"] == 55 and m["pred_matched"] == 54
    assert abs(m["recall"] - 0.9) < 1e-9
    errs = mt.error_counts(r["papers"])
    assert errs["missed_appendix"] == 1
    assert errs["missed_long_table"] == 2
    assert errs["missed_other"] == 3
    assert errs["wrong_sign"] == 2
    assert errs["extra_row"] == 1
    assert r["metrics"]["grounding_checked"] == 0      # no page text -> grounding left out, not 0
    assert r["by_type"]["survey_sem"]["recall"] == 1.0


def test_paraphrase_robustness_fuzzy_vs_strict():
    fuzzy1, fuzzy3 = run(V1)["metrics"], run(V3)["metrics"]
    strict1, strict3 = run(V1)["strict_metrics"], run(V3)["strict_metrics"]
    assert abs(fuzzy1["recall"] - fuzzy3["recall"]) < 0.02          # < 2 points
    assert strict1["recall"] - strict3["recall"] >= 0.15            # exact match drops 15+ points


def test_mediation_extracted_as_direct_is_tagged():
    preds = json.loads(json.dumps(V1))
    for p in preds["S1"]["rels"]:
        if p.get("mediator") == "Attitude":
            p["structural_role"], p["mediator"] = "direct", None
    r = run(preds)
    assert mt.error_counts(r["papers"])["mediation_as_direct"] == 2
    s1 = next(p for p in r["papers"] if p["citekey"] == "S1")
    row = next(g for g in s1["gold"] if g["gold_id"] == "S1-01")
    assert row["found"] and row["role_ok"] is False and abs(row["partial"] - 2 / 3) < 1e-9


def test_grounding_with_page_text():
    pages = {"S2": {n: "Filler text of a page without any result in it. " * 3 for n in range(1, 20)}}
    pages["S2"][18] = pages["S2"][19] = ""        # two empty pages (figures) must not "verify" anything
    for g in KEYS["S2"]["relationships"]:
        pages["S2"][g["page"]] += " " + g["quote"] + "."
    preds = json.loads(json.dumps(V1))
    rels = preds["S2"]["rels"]
    rels[0]["page"] = rels[0]["page"] + 5                 # right quote, wrong page
    rels[1]["quote"] = "A sentence the model made up that does not appear on any page of the paper"
    r = run(preds, pages=pages)
    s2 = next(p for p in r["papers"] if p["citekey"] == "S2")
    assert "page_shift" in s2["gold"][0]["errors"]
    assert "quote_not_found" in s2["gold"][1]["errors"]
    assert s2["m"]["grounding_checked"] == 15
    assert abs(s2["m"]["grounding"] - 13 / 15) < 1e-9


def test_bootstrap_reproducible_and_lopo():
    a, b = run(V1, seed=7), run(V1, seed=7)
    assert a["ci"] == b["ci"]
    lo, hi = a["ci"]["recall"]
    assert lo <= a["metrics"]["recall"] <= hi and hi - lo > 0
    rng = a["lopo"]["range"]["recall"]
    assert rng[0] < rng[1] and set(a["lopo"]["by_paper"]) == {"S1", "S2", "E1", "E2"}


def test_paired_comparison_v1_v2():
    a, b = run(V1), run(V2)
    cmp = mt.compare_runs(a["papers"], b["papers"], n_boot=500, seed=0)
    assert cmp["tests"]["full"]["b_only"] == 5 and cmp["tests"]["full"]["a_only"] == 1
    assert len(cmp["fixes"]) == 5
    assert [x["a"]["gold_id"] for x in cmp["regressions"]] == ["E2-10"]
    assert cmp["by_type"]["survey_sem"]["boot"]["f1"]["diff"] == 0
    assert cmp["by_type"]["experiment"]["boot"]["f1"]["diff"] > 0
    assert cmp["boot"]["recall"]["diff"] > 0
    assert 0 <= mt.mcnemar_exact(1, 5) <= 1 and mt.mcnemar_exact(0, 0) == 1.0
    assert abs(mt.mcnemar_exact(0, 6) - 2 / 64) < 1e-12


def test_speed_four_papers_1000_bootstrap():
    t = time.time()
    a, b = run(V1, n_boot=1000), run(V2, n_boot=1000)
    mt.compare_runs(a["papers"], b["papers"], n_boot=1000, seed=0)
    assert time.time() - t < 15


# ============================================================ command line, files, read-only DB
def _write_fixture(tmp_path):
    gold = tmp_path / "gold"
    gold.mkdir()
    for ck, d in KEYS_RAW.items():
        (gold / f"{ck}.json").write_text(json.dumps(d), encoding="utf-8")
    out = tmp_path / "output"
    for label, preds in (("v1", V1), ("v2", V2)):
        (out / label).mkdir(parents=True)
        for ck, p in preds.items():
            (out / label / f"{ck}.json").write_text(
                json.dumps({"citekey": ck, "tested_relationships": p["rels"], "run_info": p["run_info"]}),
                encoding="utf-8")
    db = tmp_path / "copy.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE pages (citekey TEXT, page_number INTEGER, text TEXT)")
    conn.execute("INSERT INTO pages VALUES ('S1', 11, ?)", (quote_of("S1", "S1-01"),))
    conn.commit()
    conn.close()
    return gold, out, db


def test_cli_compare_saves_runs_and_report(tmp_path):
    gold, out, db = _write_fixture(tmp_path)
    before = db.read_bytes()
    common = ["--gold-dir", str(gold), "--output-dir", str(out), "--db", str(db), "--boot", "200",
              "--runs-dir", str(tmp_path / "runs"), "--reports-dir", str(tmp_path / "reports")]
    report = rre.main(["--compare", "v1", "v2", *common])
    assert "Comparison `v1` (A) → `v2` (B)" in report and "E2-10" in report
    assert "survey_sem" in report and "experiment" in report
    runs = sorted((tmp_path / "runs").glob("*.json"))
    assert len(runs) == 2 and len(list((tmp_path / "reports").glob("*.md"))) == 1
    assert db.read_bytes() == before                                   # database opened read-only
    # a saved run can be compared with a new one, and saving again never overwrites
    report2 = rre.main(["--compare", str(runs[0]), "v2", *common])
    assert "E2-10" in report2
    assert len(list((tmp_path / "runs").glob("*.json"))) == 3


def test_missing_db_is_not_created(tmp_path):
    missing = tmp_path / "nope.db"
    assert rre.load_pages("S1", missing) == {}
    assert not missing.exists()
