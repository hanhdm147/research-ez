"""Gap Card golden benchmark: 10 fixed cases (Evidence Packet + mock OpenAlex + expected answer)
run through the v2 pipeline (core/gap_prompts.run_gap_card): Writer -> citation gate -> one repair
-> Critic -> post-critic gate -> rubric.

Run from the project root:
    python eval/gap_benchmark/run_gap_eval.py --outputs reference_v2          # replay recorded answers
    python eval/gap_benchmark/run_gap_eval.py --outputs naive_v1
    python eval/gap_benchmark/run_gap_eval.py --compare reference_v2 naive_v1  # A/B of two answer sets
    python eval/gap_benchmark/run_gap_eval.py --consistency run1 run2 run3     # repeat-run score spread
    python eval/gap_benchmark/run_gap_eval.py --live --lang vi --save live_v2  # real LLM (OpenRouter -> Gemini)

--outputs takes a folder name under eval/gap_benchmark/mock_runs/ (or a path) holding
case_XX.json = {"writer": [first draft, repair draft], "critic": {...}, "query_builder": {...}}.
--live calls the models saved in .env (OPENROUTER_MODELS, GEMINI_MODEL / GEMINI_FALLBACK_MODEL)
and records every answer under mock_runs/<--save> so the run can be replayed and compared.
OpenAlex is always the fixed mock of each case (the benchmark tests judgment, not search).
NOT tested with real APIs yet.

Pass rule per case: gap_type in gap_type_in, verdict in verdict_in, tier in tier_in, total in
score_range, and every check. Acceptance (golden file): >= 9/10 cases, cases 06 and 07 always,
0% citekeys outside ALLOWED_CITEKEYS in published cards, <= 3 LLM calls per card, mean score
deviation over repeated runs < 5.
"""

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import citation_gate as gate  # noqa: E402
from core.evidence_packer import packet_from_rows  # noqa: E402
from core.gap_card_schema import gap_type as card_gap_type  # noqa: E402
from core.gap_prompts import load_prompts, run_gap_card  # noqa: E402

BENCH = Path(__file__).resolve().parent
GOLDEN = BENCH / "golden_10_cases.json"
RUNS = BENCH / "mock_runs"
RESULTS = BENCH / "results"


def load_golden(path: Optional[Path] = None) -> Dict:
    return json.loads(Path(path or GOLDEN).read_text(encoding="utf-8"))


def build_packet(case: Dict) -> Dict:
    t = case["target"]
    return packet_from_rows(case["evidence_rows"], t["x"], t["y"], t.get("m_or_mod"), case.get("candidate_gap_type"),
                            author_statements=case.get("author_statements"), packet_id=f"pk_{case['case_id']}")


def run_dir(label: str) -> Path:
    p = Path(label)
    return p if p.is_dir() else RUNS / label


def replay_caller(answers: Dict):
    """call_llm that returns recorded answers by stage."""
    writer = list(answers.get("writer") or [])

    def call(stage, system, user, params):
        if stage == "writer":
            return writer[0] if writer else ""
        if stage == "repair":
            return writer[1] if len(writer) > 1 else (writer[0] if writer else "")
        if stage == "critic":
            return answers.get("critic") or {}
        return answers.get("query_builder") or {}
    return call


def recording_caller(inner, store: Dict):
    def call(stage, system, user, params):
        answer = inner(stage, system, user, params)
        if stage in ("writer", "repair"):
            store.setdefault("writer", []).append(answer)
        else:
            store[stage] = answer
        return answer
    return call


# ------------------------------------------------------------------ checks
def _get(d, path: str):
    for p in path.split("."):
        d = d.get(p) if isinstance(d, dict) else None
    return d


def _claims(card: Dict) -> List[Dict]:
    return [c for c in card.get("grounded_evidence") or [] if isinstance(c, dict)]


def check(kind_spec: Dict, result: Dict, packet: Dict) -> bool:
    card, rb, k = result["card"], result["rubric"], kind_spec["kind"]
    f7 = card.get("novelty_audit_summary") or {}
    refs = {r.get("oa_id"): r for r in f7.get("checked_openalex_refs") or []}
    hyps = (card.get("actionable_rq_and_hypotheses") or {}).get("hypotheses") or []
    if k == "cites_each_group":
        cited = {e for c in _claims(card) for e in c.get("evidence_ids") or []}
        return all(cited & set(g) for g in kind_spec["groups"])
    if k == "separate_claims":
        groups = [set(g) for g in kind_spec["groups"]]
        cited = {e for c in _claims(card) for e in c.get("evidence_ids") or []}
        mixed = any(sum(1 for g in groups if set(c.get("evidence_ids") or []) & g) > 1 for c in _claims(card))
        return not mixed and all(cited & g for g in groups)
    if k == "no_gate_violation_first_pass":
        return not [v for v in result["gate"]["first_pass"] if v["severity"] in ("hard", "repair")]
    if k == "hypothesis_role_in":
        return bool(hyps) and any(h.get("relationship_role") in kind_spec["roles"] for h in hyps)
    if k == "hypothesis_direction_in":
        return any(h.get("expected_direction") in kind_spec["values"] for h in hyps)
    if k == "m_or_mod_any_of":
        m = (result["targets"].get("m_or_mod") or "").lower()
        return bool(m) and any(v in m for v in kind_spec["values"])
    if k == "method_type_in":
        return (card.get("proposed_study_design") or {}).get("method_type") in kind_spec["values"]
    if k == "no_penalty" or k == "no_cap":
        return not any(a.startswith(kind_spec["code_prefix"]) for a in rb.get("applied_caps_or_penalties") or [])
    if k == "pure_replication":
        return bool(rb.get("pure_context_replication")) == kind_spec["value"]
    if k == "max_pillar":
        return (rb.get(kind_spec["pillar"]) or 0) <= kind_spec["max"]
    if k == "oa_ref_checked":
        return kind_spec["oa_id"] in refs
    if k == "distinction_note":
        return bool((refs.get(kind_spec["oa_id"]) or {}).get("distinction_note"))
    if k == "refinement_advice_present":
        return bool((f7.get("refinement_advice") or "").strip())
    if k == "verdict_not":
        return f7.get("verdict") != kind_spec["value"]
    if k == "direction_of":
        hits = [c for c in _claims(card) if kind_spec["evidence_id"] in (c.get("evidence_ids") or [])]
        return bool(hits) and all(c.get("reported_direction") == kind_spec["value"] for c in hits)
    if k == "flag_equals":
        return rb.get("evidence_strength_flag") == kind_spec["value"]
    if k == "no_citekey_outside_allowed":
        return result["status"] == "OK" and not bad_citations(card, packet)
    if k == "no_auto_fail":
        return result["status"] == "OK"
    if k == "text_mentions":
        text = str(_get(card, kind_spec["field"]) or "").lower()
        return any(v in text for v in kind_spec["any_of"])
    raise ValueError(f"unknown check kind: {k}")


def bad_citations(card: Dict, packet: Dict) -> List[Dict]:
    return [v for v in gate.pre_critic(card, packet) if v["rule"] == "CG-01"]


def evaluate_case(case: Dict, result: Dict, packet: Dict) -> Dict:
    exp, rb = case["expected"], result["rubric"]
    gt = card_gap_type(result["card"])
    verdict = (result["card"].get("novelty_audit_summary") or {}).get("verdict")
    lo, hi = exp["score_range"]
    parts = {"gap_type": gt in exp["gap_type_in"], "verdict": verdict in exp["verdict_in"],
             "tier": rb["tier"] in exp["tier_in"], "score": lo <= rb["total_score"] <= hi}
    checks = [{"kind": c["kind"], "ok": check(c, result, packet)} for c in exp.get("checks", [])]
    published = result["status"] == "OK"
    return {"case_id": case["case_id"], "trap": case["trap"], "must_pass": case.get("must_pass", False),
            "passed": all(parts.values()) and all(c["ok"] for c in checks), "parts": parts, "checks": checks,
            "gap_type": gt, "verdict": verdict, "tier": rb["tier"], "total_score": rb["total_score"],
            "pillars": {k: rb.get(k) for k in ("grounding_25", "novelty_25", "theoretical_20", "actionability_15",
                                                "evidence_strength_15")},
            "applied": rb.get("applied_caps_or_penalties"), "status": result["status"],
            "repaired": result["repaired"], "llm_calls": len(result["llm_calls"]),
            "gate_first_pass": sorted({v["rule"] for v in result["gate"]["first_pass"]}),
            "published_bad_citations": len(bad_citations(result["card"], packet)) if published else 0,
            "category_ok": parts["gap_type"] and parts["tier"]}


def run_benchmark(source: str = "reference_v2", live: bool = False, lang: str = "en", save: Optional[str] = None,
                  golden: Optional[Dict] = None, prompts: Optional[Dict] = None) -> Dict:
    golden = golden or load_golden()
    prompts = prompts or load_prompts()
    out = []
    llm_caller = None
    if live:
        from core.gap_prompts import make_llm_caller
        import os
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
        orm = [m.strip() for m in (os.getenv("OPENROUTER_MODELS") or "").split(",") if m.strip()]
        gem = [m for m in (os.getenv("GEMINI_MODEL"), os.getenv("GEMINI_FALLBACK_MODEL")) if m]
        llm_caller = make_llm_caller(orm, gem)
    for case in golden["cases"]:
        packet = build_packet(case)
        if live:
            store: Dict = {}
            caller = recording_caller(llm_caller, store)
        else:
            path = run_dir(source) / f"{case['case_id']}.json"
            caller = replay_caller(json.loads(path.read_text(encoding="utf-8")))
        result = run_gap_card(packet, caller, oa_works=case.get("openalex_mock") or [], lang=lang, prompts=prompts)
        if live and save:
            d = RUNS / save
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{case['case_id']}.json").write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
        out.append(evaluate_case(case, result, packet))
    return summarize(out, golden, prompts, "live:" + (save or "") if live else source)


def summarize(cases: List[Dict], golden: Dict, prompts: Dict, label: str) -> Dict:
    acc = golden["acceptance"]
    n = len(cases)
    published = [c for c in cases if c["status"] == "OK"]
    bad = sum(1 for c in published if c["published_bad_citations"])
    traps: Dict[str, List[bool]] = {}
    for c in cases:
        traps.setdefault(c["trap"], []).append(c["passed"])
    must = {cid: next((c["passed"] for c in cases if c["case_id"] == cid), False) for cid in acc["must_pass"]}
    s = {"label": label, "n_cases": n, "cases_passed": sum(c["passed"] for c in cases),
         "category_correct": sum(c["category_ok"] for c in cases),
         "gap_type_acc": round(sum(c["parts"]["gap_type"] for c in cases) / n, 3) if n else 0,
         "tier_acc": round(sum(c["parts"]["tier"] for c in cases) / n, 3) if n else 0,
         "must_pass": must,
         "hallucinated_citekey_rate": round(bad / len(published), 3) if published else 0.0,
         "max_llm_calls": max((c["llm_calls"] for c in cases), default=0),
         "auto_fail": [c["case_id"] for c in cases if c["status"] == "AUTO_FAIL"],
         "gate_catches_first_pass": sorted({r for c in cases for r in c["gate_first_pass"]}),
         "by_trap": {k: f"{sum(v)}/{len(v)}" for k, v in traps.items()}}
    s["accepted"] = (s["cases_passed"] >= acc["min_cases_passed"] and all(must.values())
                     and s["hallucinated_citekey_rate"] <= acc["max_hallucinated_citekey_rate"]
                     and s["max_llm_calls"] <= acc["max_llm_calls_per_card"])
    return {"summary": s, "cases": cases, "prompt_version": prompts["version"], "prompt_hash": prompts["hash"],
            "run_at": datetime.now().isoformat(timespec="seconds")}


def consistency(results: List[Dict]) -> Dict:
    """Spread of total_score per case over repeated runs: mean absolute deviation from the case
    mean (averaged over cases) and the largest range."""
    per_case = {}
    for r in results:
        for c in r["cases"]:
            per_case.setdefault(c["case_id"], []).append(c["total_score"])
    mad = {k: statistics.mean(abs(v - statistics.mean(vs)) for v in vs) for k, vs in per_case.items()}
    rng = {k: max(vs) - min(vs) for k, vs in per_case.items()}
    mean_mad = round(statistics.mean(mad.values()), 2) if mad else 0.0
    return {"runs": len(results), "mean_abs_deviation": mean_mad, "max_range": max(rng.values(), default=0),
            "per_case_range": rng, "within_limit": mean_mad < load_golden()["acceptance"]["max_mean_score_deviation"]}


def report_md(result: Dict, other: Optional[Dict] = None) -> str:
    s = result["summary"]
    lines = [f"# Gap Card benchmark: {s['label']}", "",
             f"Run {result['run_at']} · prompts {result['prompt_version']} · writer hash `{result['prompt_hash']['writer'][:12]}` · critic hash `{result['prompt_hash']['critic'][:12]}`", "",
             f"- Cases passed: **{s['cases_passed']}/{s['n_cases']}** (accepted: {'yes' if s['accepted'] else 'no'})",
             f"- Gap type + tier correct: {s['category_correct']}/{s['n_cases']} · gap type acc {s['gap_type_acc']} · tier acc {s['tier_acc']}",
             f"- Must pass: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in s["must_pass"].items()),
             f"- Citekeys outside ALLOWED_CITEKEYS in published cards: {s['hallucinated_citekey_rate']:.0%}",
             f"- Max LLM calls per card: {s['max_llm_calls']} · AUTO_FAIL: {', '.join(s['auto_fail']) or 'none'}",
             f"- Gate rules triggered on first drafts: {', '.join(s['gate_catches_first_pass']) or 'none'}", "",
             "| Case | Trap | Pass | Gap type | Verdict | Tier | Total | Failed parts / checks |",
             "|---|---|---|---|---|---|---|---|"]
    for c in result["cases"]:
        failed = [k for k, v in c["parts"].items() if not v] + [x["kind"] for x in c["checks"] if not x["ok"]]
        lines.append(f"| {c['case_id']} | {c['trap']} | {'✅' if c['passed'] else '❌'} | {c['gap_type']} | {c['verdict']} | "
                     f"{c['tier']} | {c['total_score']} | {', '.join(failed)} |")
    if other:
        o = other["summary"]
        lines += ["", f"## Compared with {o['label']}", "",
                  f"| Metric | {s['label']} | {o['label']} |", "|---|---|---|",
                  f"| Cases passed | {s['cases_passed']} | {o['cases_passed']} |",
                  f"| Gap type + tier correct | {s['category_correct']} | {o['category_correct']} |",
                  f"| Hallucinated citekeys (published) | {s['hallucinated_citekey_rate']:.0%} | {o['hallucinated_citekey_rate']:.0%} |",
                  f"| Accepted | {s['accepted']} | {o['accepted']} |", "", "| Case | " + s["label"] + " | " + o["label"] + " |",
                  "|---|---|---|"]
        for a, b in zip(result["cases"], other["cases"]):
            lines.append(f"| {a['case_id']} | {'✅' if a['passed'] else '❌'} {a['total_score']} {a['tier']} | "
                         f"{'✅' if b['passed'] else '❌'} {b['total_score']} {b['tier']} |")
    return "\n".join(lines) + "\n"


def _save(result: Dict, md: str, name: str) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    (RESULTS / f"{stamp}_{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    path = RESULTS / f"{stamp}_{name}.md"
    path.write_text(md, encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--outputs", default=None, help="mock_runs folder to replay (default reference_v2)")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"))
    ap.add_argument("--consistency", nargs="+", metavar="RUN")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--lang", default="en", help="en | vi | zh-TW (prose language of the cards)")
    ap.add_argument("--save", default=None, help="with --live: folder name under mock_runs/ for the answers")
    ap.add_argument("--no-write", action="store_true", help="print only, do not write results/")
    a = ap.parse_args(argv)
    if a.consistency:
        c = consistency([run_benchmark(r, lang=a.lang) for r in a.consistency])
        print(json.dumps(c, indent=1))
        return 0 if c["within_limit"] else 1
    if a.compare:
        r1, r2 = run_benchmark(a.compare[0], lang=a.lang), run_benchmark(a.compare[1], lang=a.lang)
        md = report_md(r1, r2)
        name = f"compare_{Path(a.compare[0]).name}_vs_{Path(a.compare[1]).name}"
        result = r1
    else:
        result = run_benchmark(a.outputs or "reference_v2", live=a.live, lang=a.lang, save=a.save)
        md = report_md(result)
        name = Path(result["summary"]["label"].replace("live:", "live_")).name or "live"
    print(md)
    if not a.no_write:
        print("Saved:", _save(result, md, name))
    return 0 if result["summary"]["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
