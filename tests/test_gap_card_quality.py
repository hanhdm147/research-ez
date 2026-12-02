"""Tests for Gap Card quality v2: evidence packer, citation gate (CG-01..CG-07), 100-point rubric,
writer / critic prompts and the golden 10-case benchmark. No LLM, no network: every model
answer is a recorded mock (eval/gap_benchmark/mock_runs/) or made up below.

Run from the project root:
    python -m pytest tests/test_gap_card_quality.py -q
"""

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval" / "gap_benchmark"))

from core import citation_gate as gate  # noqa: E402
from core import evidence_packer as ep  # noqa: E402
from core import gap_prompts as gp  # noqa: E402
from core.gap_card_schema import parse_json_text, shape_problems, to_export_card  # noqa: E402
from core.gap_rubric import score_card  # noqa: E402
import run_gap_eval as bench  # noqa: E402

GOLDEN = bench.load_golden()
CASES = {c["case_id"]: c for c in GOLDEN["cases"]}


def packet(case_id):
    return bench.build_packet(CASES[case_id])


def answers(case_id, label="reference_v2"):
    return json.loads((bench.RUNS / label / f"{case_id}.json").read_text(encoding="utf-8"))


def good_card(case_id):
    a = answers(case_id)
    return copy.deepcopy(a["writer"][-1])


def rules(violations):
    return sorted({v["rule"] for v in violations})


def codes(violations):
    return sorted({v["code"] for v in violations})


# ------------------------------------------------------------------ packer
def test_packet_ids_and_whitelist():
    p = packet("case_01")
    assert p["allowed_evidence_ids"] == ["E1", "E2", "E3", "E4", "E5", "E6"]
    assert p["allowed_citekeys"] == sorted({"Chen_2022", "Patel_2023", "Gomez_2024", "Weber_2023", "Sato_2024", "Lim_2025"})
    e1 = p["evidence"][0]
    for k in ("citekey", "page", "x_construct", "y_construct", "direction", "effect_type", "sample_context", "quote"):
        assert k in e1
    assert p["stats"]["n_contexts"] == 6 and p["stats"]["reviewed_share"] == 1.0


def test_packet_flags():
    assert packet("case_02")["flags"]["has_competitive_suppression"] is True
    tri = [t for t in packet("case_02")["mediation_triads"] if t["flag"] == "COMPETITIVE_SUPPRESSION"]
    assert {t["citekey"] for t in tri} == {"Park_2023", "Novak_2024"}
    assert packet("case_01")["flags"]["has_competitive_suppression"] is False
    p8 = packet("case_08")
    assert p8["flags"]["single_source"] and p8["flags"]["has_unreviewed"] and p8["flags"]["has_marginal_or_small_sample"]
    assert packet("case_05")["flags"]["all_cross_sectional_self_report"] is True
    assert packet("case_01")["flags"]["all_cross_sectional_self_report"] is True   # "online survey" in mock
    assert ep.method_design("randomized field experiment") == "EXPERIMENT"
    assert ep.method_design(None) == "UNKNOWN"


def test_pack_openalex_inverted_index_and_missing_abstract():
    refs = ep.pack_openalex(CASES["case_01"]["openalex_mock"] + [{"id": "https://openalex.org/W1", "display_name": "T",
                                                                    "publication_year": 2024, "abstract_inverted_index": None}])
    assert [r["oa_id"] for r in refs] == ["OA1", "OA2", "OA3"]
    assert refs[0]["abstract"].startswith("We test how the stated accuracy")       # decoded inverted index
    assert refs[0]["doi"] == "10.5555/mock.c01.oa1" and refs[0]["first_author"] == "Ortiz"
    assert refs[2]["abstract_status"] == "MISSING" and refs[0]["abstract_status"] == "OK"


def _tests():
    def t(ck, row, x, y, sign, role="direct", mediator=None):
        return {"citekey": ck, "row_no": row, "x": x, "y": y, "sign": sign, "role": role, "mediator": mediator,
                "page": 3 + row, "quote": f"{x} {y} quote {row}", "verify_status": "VERIFIED", "year": 2023,
                "raw_iv": x, "raw_dv": y, "iv_measure": "", "dv_measure": "", "estimator": "OLS", "main": "main",
                "moderators": [], "relation_type": "causal"}
    return [t("P1_2020", 1, "Transparency", "Trust", "-"),
            t("P1_2020", 2, "Transparency", "Trust", "+", role="mediation", mediator="Understanding"),
            t("P2_2021", 1, "Accuracy", "Reliance", "+"),
            t("P3_2022", 1, "Accuracy", "Reliance", "-")]


def test_packet_from_core_gaps_and_effect_cells():
    from core.effect_contradictions import analyze_cells
    from core.gaps import find_conflicting_evidence
    tests = _tests()
    gaps = find_conflicting_evidence(tests)
    g = next(g for g in gaps if (g["x"], g["y"]) == ("Accuracy", "Reliance"))
    p = ep.packet_from_gap(g, paper_info={"P2_2021": {"country_or_context": "United States", "main_method": "survey"}})
    assert p["allowed_citekeys"] == ["P2_2021", "P3_2022"]
    assert p["candidate_gap_type"] == "TRUE_CONTRADICTION"
    assert {e["direction"] for e in p["evidence"]} == {"POSITIVE", "NEGATIVE"}
    labels = {("P1_2020", 1): {"effect_type": "DIRECT", "context": "mediation_context"},
              ("P1_2020", 2): {"effect_type": "INDIRECT", "mediator": "Understanding"}}
    cells = analyze_cells(tests, labels)
    pc = ep.packet_from_cell(cells[("Transparency", "Trust")])
    assert pc["flags"]["has_competitive_suppression"] is True
    assert {e["effect_type"] for e in pc["evidence"]} == {"DIRECT", "INDIRECT"}


# ------------------------------------------------------------------ CG-01
def test_cg01_catches_invented_citations():
    p = packet("case_07")
    card = good_card("case_07")
    card["theoretical_tension"]["competing_mechanisms"] = (
        "Davis_1989 and (Venkatesh et al., 2003) and Bhattacherjee (2001) said so; Alpha (2023) agrees.")
    v = gate.pre_critic(card, p)
    cited = {x["detail"].get("citation") for x in v if x["code"] == "CITEKEY_NOT_ALLOWED"}
    assert any("Davis_1989" in c for c in cited)
    assert any("Venkatesh" in c for c in cited)
    assert any("Bhattacherjee" in c for c in cited)
    assert not any("Alpha" in c for c in cited)          # allowed paper in author-year form
    assert gate.needs_repair(v)


def test_cg01_unknown_ids_and_oa_in_writer_fields():
    p = packet("case_07")
    card = good_card("case_07")
    card["specific_gap_statement"]["core_gap"] += " See E9 and OA1."
    card["grounded_evidence"][0]["citekeys"] = ["Alpha_2023", "Gamma_2022"]
    c = codes(gate.pre_critic(card, p))
    assert {"EVIDENCE_ID_UNKNOWN", "OA_ID_IN_WRITER_FIELDS", "CITEKEY_NOT_ALLOWED"} <= set(c)


def test_cg01_no_false_positive_on_years_and_clean_cards():
    for cid in CASES:
        card = good_card(cid)
        assert not [v for v in gate.pre_critic(card, packet(cid)) if v["rule"] == "CG-01"], cid
    p = packet("case_01")
    card = good_card("case_01")
    card["specific_gap_statement"]["scope_boundary"] = "Studies published since 2022 (In 2024 two more appeared)."
    assert not [v for v in gate.pre_critic(card, p) if v["rule"] == "CG-01"]


# ------------------------------------------------------------------ CG-02 / CG-03
def test_cg02_citekeys_must_match_evidence():
    p = packet("case_01")
    card = good_card("case_01")
    card["grounded_evidence"][0]["citekeys"] = ["Chen_2022"]          # E1..E3 belong to 3 papers
    assert "CITEKEYS_DO_NOT_MATCH_EVIDENCE" in codes(gate.pre_critic(card, p))
    card = good_card("case_01")
    card["grounded_evidence"][0]["evidence_ids"] = []
    assert "NO_EVIDENCE_IDS" in codes(gate.pre_critic(card, p))


def test_cg03_direction_and_effect_type():
    p8 = packet("case_08")
    card = good_card("case_08")
    card["grounded_evidence"][0]["reported_direction"] = "POSITIVE"        # p = .08 overstated
    assert "DIRECTION_MISMATCH" in codes(gate.pre_critic(card, p8))
    p2 = packet("case_02")
    card = good_card("case_02")
    card["grounded_evidence"][1]["reported_effect_type"] = "DIRECT"        # INDIRECT folded into DIRECT
    assert "EFFECT_TYPE_MISMATCH" in codes(gate.pre_critic(card, p2))
    card = good_card("case_02")
    card["grounded_evidence"] = [dict(card["grounded_evidence"][0], evidence_ids=["E1", "E2"],
                                      citekeys=["Park_2023"], reported_direction="MIXED_BY_CONTEXT")]
    assert "MIXED_EFFECT_TYPES_IN_ONE_CLAIM" in codes(gate.pre_critic(card, p2))
    p9 = packet("case_09")
    card = good_card("case_09")
    card["grounded_evidence"][0]["evidence_ids"] = ["E1", "E4"]            # X -> M used with M -> Y
    card["grounded_evidence"][0]["citekeys"] = ["Bell_2021", "Lin_2023"]
    assert "MIXED_PATHS_IN_ONE_CLAIM" in codes(gate.pre_critic(card, p9))
    card = good_card("case_01")
    card["grounded_evidence"][0]["evidence_ids"] = ["E1", "E4"]
    card["grounded_evidence"][0]["citekeys"] = ["Chen_2022", "Weber_2023"]
    assert "DIRECTION_MISMATCH" in codes(gate.pre_critic(card, packet("case_01")))   # needs MIXED_BY_CONTEXT


# ------------------------------------------------------------------ CG-04 / CG-05 / CG-06
def test_cg04_suppression_not_contradiction():
    card = good_card("case_02")
    card["title_and_gap_type"]["gap_type"] = "TRUE_CONTRADICTION"
    v = gate.pre_critic(card, packet("case_02"))
    assert "CG-04" in rules(v) and gate.needs_repair(v) and gate.is_auto_fail(v)
    assert "CG-04" not in rules(gate.pre_critic(good_card("case_01"), packet("case_01")))


def test_cg05_specificity_and_cliches():
    p = packet("case_04")
    card = good_card("case_04")
    card["title_and_gap_type"]["title"] = "More research is needed on technology and firms"
    card["specific_gap_statement"]["core_gap"] = "Little is known; more research is needed."
    card["actionable_rq_and_hypotheses"]["hypotheses"][0]["statement"] = "Size matters."
    card["title_and_gap_type"]["target_constructs"]["x"] = "ERP"
    c = codes(gate.pre_critic(card, p))
    assert {"TITLE_MISSING_CONSTRUCTS", "CLICHE_WITHOUT_SPECIFICS", "HYPOTHESIS_MISSING_CONSTRUCTS",
            "TARGET_NOT_IN_PACKET"} <= set(c)
    # a banned phrase next to named constructs and a scope boundary is allowed
    card = good_card("case_04")
    card["specific_gap_statement"]["core_gap"] += " Little is known about this size interaction."
    assert "CLICHE_WITHOUT_SPECIFICS" not in codes(gate.pre_critic(card, p))


def test_cg06_method_repeats_limitation():
    p = packet("case_05")
    bad = answers("case_05", "naive_v1")["writer"][0]
    v = gate.pre_critic(bad, p)
    assert "CG-06" in rules(v) and not gate.needs_repair([x for x in v if x["rule"] == "CG-06"])
    good = good_card("case_05")
    good["proposed_study_design"]["measurement_remedy"] = ("Instead of a cross-sectional survey, loyalty comes from "
                                                           "purchase records six months later.")
    assert "CG-06" not in rules(gate.pre_critic(good, p))
    vi = good_card("case_05")
    vi["proposed_study_design"]["analytical_approach"] = "Khảo sát cắt ngang lặp lại."
    assert "CG-06" in rules(gate.pre_critic(vi, p))


def test_schema_problems_and_fence_parsing():
    card = good_card("case_01")
    assert shape_problems(card) == []
    card["specific_gap_statement"]["evidence_strength_flag"] = "STRONG"
    card["novelty_audit_summary"] = {"verdict": "CONFIRMED_NOVEL"}
    probs = dict(shape_problems(card))
    assert probs["specific_gap_statement.evidence_strength_flag"] == "bad_enum"
    assert probs["novelty_audit_summary"] == "must_be_null_for_writer"
    assert parse_json_text('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_text('Here it is: {"a": {"b": 2}} done') == {"a": {"b": 2}}


# ------------------------------------------------------------------ post-critic + rubric
def test_post_critic_cleans_answer():
    p = packet("case_06")
    oa = ep.pack_openalex(CASES["case_06"]["openalex_mock"])
    audit = copy.deepcopy(answers("case_06")["critic"])
    audit["novelty_audit_summary"]["checked_openalex_refs"].append({"oa_id": "OA7", "relevance_assessment": "TANGENTIAL"})
    audit["novelty_audit_summary"]["rubric_breakdown"].update({"total_score": 99, "tier": "A", "grounding_25": 25})
    audit["novelty_audit_summary"]["refinement_advice"] += " See Smith (2024)."
    summary, v = gate.post_critic(audit, p, oa)
    assert [r["oa_id"] for r in summary["checked_openalex_refs"]] == ["OA1"]
    assert summary["checked_openalex_refs"][0]["doi"] == "10.5555/mock.c06.oa1"   # filled from the OA record
    assert not {"total_score", "tier", "grounding_25"} & set(summary["rubric_breakdown"])
    assert {"OA_ID_UNKNOWN", "CRITIC_FILLED_PYTHON_FIELDS", "CITATION_NOT_IN_PACKETS"} <= set(codes(v))
    # Morales (2025) is the OA1 author: allowed in field 7
    audit2 = copy.deepcopy(answers("case_06")["critic"])
    audit2["novelty_audit_summary"]["refinement_advice"] = "Morales (2025) already tested this; pivot."
    assert "CITATION_NOT_IN_PACKETS" not in codes(gate.post_critic(audit2, p, oa)[1])


def test_post_critic_solved_from_title_only():
    p = packet("case_06")
    works = copy.deepcopy(CASES["case_06"]["openalex_mock"])
    works[0].pop("abstract", None)
    works[0]["abstract_inverted_index"] = None
    oa = ep.pack_openalex(works)
    summary, v = gate.post_critic(answers("case_06")["critic"], p, oa)
    assert summary["verdict"] == "UNVERIFIED_MISSING_ABSTRACT" and "SOLVED_FROM_TITLE_ONLY" in codes(v)


def _scored(case_id, audit=None, oa=None, pre=(), auto_fail=False, card=None):
    p = packet(case_id)
    oa = ep.pack_openalex(CASES[case_id]["openalex_mock"]) if oa is None else oa
    card = card or good_card(case_id)
    summary, post = gate.post_critic(audit or answers(case_id)["critic"], p, oa)
    card["novelty_audit_summary"] = summary
    return score_card(card, p, oa, list(pre), post, auto_fail=auto_fail)


def test_rubric_caps():
    rb = _scored("case_08")
    assert rb["evidence_strength_15"] <= 6 and rb["evidence_strength_flag"] == "PRELIMINARY_SINGLE_SOURCE"
    assert rb["tier"] != "A"
    rb = _scored("case_06")
    assert rb["novelty_25"] <= 5 and rb["tier"] == "C" and rb["total_score"] <= 64
    lenient = copy.deepcopy(answers("case_06")["critic"])
    lenient["novelty_audit_summary"]["rubric_breakdown"].update({"novelty_25": 25, "theoretical_20": 20, "actionability_15": 15})
    rb = _scored("case_06", audit=lenient)
    assert rb["novelty_25"] == 5 and rb["tier"] == "C" and rb["total_score"] == 64
    assert any(a.startswith("TOTAL_CAPPED_BY_TIER_LOCK") for a in rb["applied_caps_or_penalties"])
    over = copy.deepcopy(answers("case_03", "naive_v1")["critic"])
    over["critic_flags"]["override_pure_context_replication"] = True
    rb = _scored("case_03", audit=over, card=answers("case_03", "naive_v1")["writer"][0])
    assert rb["theoretical_20"] <= 8 and rb["tier"] == "C"          # critic override caught the hidden replication
    empty = copy.deepcopy(answers("case_01")["critic"])
    empty["novelty_audit_summary"]["checked_openalex_refs"] = []
    rb = _scored("case_01", audit=empty)
    assert rb["novelty_25"] <= 15 and "CG-07.4:novelty<=15" in rb["applied_caps_or_penalties"]


def test_rubric_auto_fail_and_python_pillars():
    rb = _scored("case_01", auto_fail=True)
    assert rb["total_score"] == 0 and rb["tier"] == "C" and rb["auto_fail"]
    rb = _scored("case_01")
    assert rb["grounding_25"] == 25 and rb["evidence_strength_15"] == 15
    one_side = good_card("case_01")
    one_side["grounded_evidence"] = one_side["grounded_evidence"][:1]
    rb = _scored("case_01", card=one_side)
    assert "GROUNDING_ONE_SIDED:-5" in rb["applied_caps_or_penalties"] and rb["grounding_25"] == 20


# ------------------------------------------------------------------ pipeline
def _replay(writer, critic):
    calls = []

    def call(stage, system, user, params):
        calls.append(stage)
        if stage == "writer":
            return writer[0]
        if stage == "repair":
            return writer[1]
        return critic
    return call, calls


def test_pipeline_hallucination_injection_auto_fail_stops_before_critic():
    a = answers("case_07", "naive_v1")
    call, calls = _replay(a["writer"], a["critic"])
    res = gp.run_gap_card(packet("case_07"), call, oa_works=CASES["case_07"]["openalex_mock"])
    assert res["status"] == "AUTO_FAIL" and res["rubric"]["total_score"] == 0 and res["rubric"]["tier"] == "C"
    assert calls == ["writer", "repair"]                     # no Critic call, no OpenAlex use
    assert res["oa_refs"] == []


def test_pipeline_repair_fixes_and_budget():
    a = answers("case_07")
    call, calls = _replay(a["writer"], a["critic"])
    res = gp.run_gap_card(packet("case_07"), call, oa_works=CASES["case_07"]["openalex_mock"])
    assert res["status"] == "OK" and res["repaired"] and calls == ["writer", "repair", "critic"]
    assert len(res["llm_calls"]) <= gp.MAX_LLM_CALLS
    assert not bench.bad_citations(res["card"], packet("case_07"))
    rb = res["card"]["novelty_audit_summary"]["rubric_breakdown"]
    assert rb["tier"] == res["rubric"]["tier"] and "total_score" in rb
    # with the optional LLM query builder the extra call is counted apart and the budget still holds
    call, calls = _replay(a["writer"], a["critic"])
    res = gp.run_gap_card(packet("case_07"), call, oa_works=[], use_llm_queries=True)
    assert len(res["llm_calls"]) == 3 and res["light_calls"] == ["query_builder"]
    assert len(res["queries"]) >= 2                          # fallback queries used for an empty answer


def test_pipeline_unparseable_writer():
    call, calls = _replay(["not json", "still not json"], {})
    res = gp.run_gap_card(packet("case_01"), call, oa_works=[])
    assert res["status"] == "AUTO_FAIL" and calls == ["writer", "repair"]


def test_export_card_is_complete_for_md_export():
    from core.md_export import missing_fields
    a = answers("case_04")
    call, _ = _replay(a["writer"], a["critic"])
    res = gp.run_gap_card(packet("case_04"), call, oa_works=CASES["case_04"]["openalex_mock"])
    legacy = to_export_card(res["card"], packet("case_04"))
    assert missing_fields(legacy) == []
    assert legacy["gap_type"] == 2 and legacy["novelty_label"] == "looks_new"
    assert {c["citekey"] for c in legacy["citations"]} == set(packet("case_04")["allowed_citekeys"])


# ------------------------------------------------------------------ prompts
def test_prompts_render_and_language_invariance():
    prompts = gp.load_prompts()
    assert prompts["writer"]["metadata"]["max_gate_repairs"] == 1
    p = packet("case_02")
    for lang, name in gp.OUTPUT_LANGUAGES.items():
        system, user = gp.writer_prompts(prompts, p, lang)
        assert name in system and "{output_language}" not in system + user
        assert "SUPPRESSION_MECHANISM" in system and '"Novak_2024"' in user and "COMPETITIVE_SUPPRESSION" in user
        cs, cu = gp.critic_prompts(prompts, p, good_card("case_02"), ep.pack_openalex(CASES["case_02"]["openalex_mock"]),
                                   ["q1", "q2"], lang)
        assert name in cs and '"OA1"' in cu and "grounding_25" in cs   # told not to output it
    # the same recorded answers give the same scores whatever the prose language
    for cid in ("case_02", "case_06"):
        totals = set()
        for lang in gp.OUTPUT_LANGUAGES:
            a = answers(cid)
            call, _ = _replay(a["writer"] * 2, a["critic"])
            res = gp.run_gap_card(packet(cid), call, oa_works=CASES[cid]["openalex_mock"], lang=lang, prompts=prompts)
            totals.add((res["rubric"]["total_score"], res["rubric"]["tier"]))
            assert res["envelope"]["output_language"] == gp.OUTPUT_LANGUAGES[lang]
        assert len(totals) == 1


def test_prompt_hash_changes_with_file(tmp_path):
    for f in (gp.WRITER_FILE, gp.CRITIC_FILE):
        shutil.copy(gp.PROMPT_DIR / f, tmp_path / f)
    h1 = gp.load_prompts(tmp_path)["hash"]
    assert h1 == gp.load_prompts()["hash"]
    with open(tmp_path / gp.WRITER_FILE, "a", encoding="utf-8") as fh:
        fh.write("\n# tweak\n")
    h2 = gp.load_prompts(tmp_path)["hash"]
    assert h2["writer"] != h1["writer"] and h2["critic"] == h1["critic"]


# ------------------------------------------------------------------ benchmark
def test_golden_file_shape():
    assert len(GOLDEN["cases"]) == 10
    assert GOLDEN["acceptance"]["must_pass"] == ["case_06", "case_07"]
    for c in GOLDEN["cases"]:
        e = c["expected"]
        assert e["gap_type_in"] and e["verdict_in"] and e["tier_in"] and len(e["score_range"]) == 2
        assert c["openalex_mock"], c["case_id"]


def test_benchmark_reference_passes_all():
    r = bench.run_benchmark("reference_v2")
    s = r["summary"]
    assert s["cases_passed"] == 10 and s["accepted"]
    assert s["hallucinated_citekey_rate"] == 0.0 and s["max_llm_calls"] <= 3
    assert all(s["must_pass"].values())
    assert {"CG-01", "CG-03"} <= set(s["gate_catches_first_pass"])
    assert len(r["prompt_hash"]["writer"]) == 64


def test_benchmark_naive_fails_and_compare_report():
    r1, r2 = bench.run_benchmark("reference_v2"), bench.run_benchmark("naive_v1")
    s = r2["summary"]
    assert not s["accepted"] and not s["must_pass"]["case_06"] and not s["must_pass"]["case_07"]
    assert s["hallucinated_citekey_rate"] == 0.0            # the gate blocked Davis_1989 (AUTO_FAIL)
    failed = {c["case_id"] for c in r2["cases"] if not c["passed"]}
    assert {"case_02", "case_03", "case_05", "case_06", "case_07", "case_10"} == failed
    md = bench.report_md(r1, r2)
    assert "Compared with naive_v1" in md and "case_10" in md


def test_consistency_metric(tmp_path):
    same = bench.consistency([bench.run_benchmark("reference_v2") for _ in range(3)])
    assert same["mean_abs_deviation"] == 0 and same["within_limit"]
    shifted = tmp_path / "shifted"
    shutil.copytree(bench.RUNS / "reference_v2", shifted)
    f = shifted / "case_01.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    data["critic"]["novelty_audit_summary"]["rubric_breakdown"]["theoretical_20"] = 8
    f.write_text(json.dumps(data), encoding="utf-8")
    c = bench.consistency([bench.run_benchmark("reference_v2"), bench.run_benchmark(str(shifted))])
    assert c["per_case_range"]["case_01"] == 10 and c["mean_abs_deviation"] == 0.5


def test_cli_no_write(capsys):
    assert bench.main(["--outputs", "reference_v2", "--no-write"]) == 0
    assert "Cases passed: **10/10**" in capsys.readouterr().out
    assert bench.main(["--outputs", "naive_v1", "--no-write"]) == 1
