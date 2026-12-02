"""Release gate: compare two extraction runs (prompt A = baseline, prompt B = candidate) on the
answer keys and decide SHIP or REJECT, with a fixed 6-block Markdown report.

Built on the reliable harness (reliable_match / reliable_metrics / run_reliable_eval, unchanged).
What this file adds:
  * reads BOTH answer-key formats: old eval/gold/*.json and stratified eval/answer_keys/*.yaml|json
    (checked by schema_validator.py before any scoring);
  * forbidden_confusions per construct: a model name that matches a forbidden term (for example
    "distrust in AI" for "Algorithmic Trust") can never be paired with that gold row, whatever its
    fuzzy or embedding score;
  * grounding against the key: the model's page must be one of the gold page_numbers, and the quote
    must be found on the PDF page (core/verify.py, needs research_gap.db) or, without page text,
    contain one of the grounding_anchors;
  * strata by paper type, MAIN / APPENDIX, long-table rows and importance tier;
  * the automatic release gate (SHIP only when all 4 rules pass) and a 6-block report:
      1 snapshot + gate · 2 global metrics (strict vs fuzzy, CI, LOPO, paired p) · 3 strata ·
      4 error taxonomy delta · 5 row-level diff (wins vs regressions) · 6 borderline fuzzy audit.
No AI call and no API cost. The same inputs and seed give exactly the same report.

    python eval/release_gate.py --compare v3 live                 # labels: 'live' or eval/output/<name>
    python eval/release_gate.py --compare eval/runs/<A>.json live # A from a saved release run
    python eval/release_gate.py --compare v3 v4 --slice appendix_only   # only that perturbation slice
Options: --papers Kim_2023,...  --boot 1000  --seed 42  --name-min 75  --band 10  --no-save
         --max-core-regressions 2  --min-grounding 0.90  --max-cost-increase 0.20  --p-max 0.05
Exit code: 0 = SHIP, 1 = REJECT (handy for overnight scripts). Report: eval/reports/<time>_gate_<A>_vs_<B>.md
"""

import argparse
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EVAL_DIR))

from rapidfuzz import fuzz  # noqa: E402

import run_reliable_eval as rre  # noqa: E402
from core.verify import verify_quote  # noqa: E402
from reliable_match import MatchConfig, basic_norm, hungarian_max, load_embedder, name_sim, pair_detail  # noqa: E402
from reliable_metrics import (ERROR_LABELS, bootstrap_ci, compare_runs, error_counts, lopo,  # noqa: E402
                              mcnemar_exact, metrics, paper_outcomes)
from reliable_report import ci_txt, pct, pp, table  # noqa: E402
from stratified_keys import ANSWER_KEYS_DIR, load_all_keys, restrict_to_slice  # noqa: E402

RELEASE_FORMAT = 1
ANCHOR_MIN = 85            # rapidfuzz partial_ratio for "the quote contains this grounding anchor"
FORBIDDEN_HARD = 90        # a model name this close to a forbidden term is always blocked
ROLE_FIELDS = (("iv", "iv"), ("dv", "dv"), ("moderator", "moderator"), ("mediator", "mediator"))

# error codes of reliable_metrics -> taxonomy codes of the comparison report (block 4)
TAXONOMY = {
    "missed_long_table": "MISSING_LONG_TABLE_ROW",
    "missed_appendix": "MISSED_APPENDIX",
    "mediation_as_direct": "MEDIATION_MERGED_TO_DIRECT",
    "direct_as_mediation": "EFFECT_TYPE_MISMATCH",
    "effect_type_mismatch": "EFFECT_TYPE_MISMATCH",
    "wrong_sign": "FLIPPED_DIRECTION",
    "name_below_threshold": "VARIABLE_NAME_DRIFT",
    "quote_not_found": "BAD_GROUNDING_OR_PAGE",
    "page_shift": "BAD_GROUNDING_OR_PAGE",
    "wrong_page": "BAD_GROUNDING_OR_PAGE",
    "extra_row": "EXTRA_HALLUCINATED_RELATION",
    "swapped_iv_dv": "SWAPPED_X_Y",
    "missed_other": "MISSED_OTHER",
}
TAXONOMY_TEXT = {
    "MISSING_LONG_TABLE_ROW": "Row of a long table missed",
    "MISSED_APPENDIX": "Result after the References / in the appendix missed",
    "MEDIATION_MERGED_TO_DIRECT": "Indirect (mediation) path extracted as direct",
    "EFFECT_TYPE_MISMATCH": "Other wrong effect type (direct / indirect / total)",
    "FLIPPED_DIRECTION": "Sign flipped or n.s. reported as significant (or the reverse)",
    "VARIABLE_NAME_DRIFT": "Variable name too far from the key (below the fuzzy threshold)",
    "BAD_GROUNDING_OR_PAGE": "Wrong PDF page, or quote not in the paper",
    "EXTRA_HALLUCINATED_RELATION": "Extra relationship not in the key (e.g. cited from the literature review)",
    "SWAPPED_X_Y": "X and Y swapped",
    "MISSED_OTHER": "Missed (other reason)",
}
ERROR_LABELS.setdefault("wrong_page", "Model page is not one of the key's page_numbers")


@dataclass
class GateRules:
    p_max: float = 0.05                 # rule 1: paired bootstrap p for F1, or McNemar p on full-credit rows
    stratum_drop_max: float = 0.03      # rule 1 alternative: no other paper-type stratum loses > 3 F1 points
    max_core_regressions: int = 2       # rule 2: regressions among CORE_HYPOTHESIS rows
    min_grounding: float = 0.90         # rule 3: grounding validity of B
    max_cost_increase: float = 0.20     # rule 4: mean API calls per paper, B vs A
    lopo_warn_width: float = 0.15       # warning only: LOPO range of B's F1 wider than 15 points


# ============================================================ matching with forbidden_confusions
def forbidden_hit(pred_name: Optional[str], forbidden: List[str], gold: Optional[str], aliases: List[str],
                  cfg: MatchConfig) -> Optional[str]:
    """The forbidden term a model name matches, or None. A name is blocked when it is very close to a
    forbidden term (>= 90) or closer to the forbidden term than to the gold name and its aliases."""
    if not pred_name or not forbidden:
        return None
    if cfg.embedder is not None:      # forbidden terms are explicit strings: compare them lexically only,
        cfg = replace(cfg, embedder=None)   # so a generous embedding score cannot block a correct name
    best_gold = None
    for term in forbidden:
        s = name_sim(pred_name, term, [], cfg)
        if s >= FORBIDDEN_HARD:
            return term
        if s >= cfg.name_min:
            if best_gold is None:
                best_gold = name_sim(pred_name, gold, aliases, cfg)
            if s > best_gold:
                return term
    return None


def guarded_pair(pred: dict, gold: dict, cfg: MatchConfig, swapped: bool = False) -> Tuple[float, float, Optional[tuple]]:
    """pair_detail() with the key's forbidden_confusions applied first. Returns (score, min_name, block)."""
    forb = gold.get("forbidden") or {}
    if any(forb.values()):
        p_iv, p_dv = (pred.get("dv"), pred.get("iv")) if swapped else (pred.get("iv"), pred.get("dv"))
        names = {"iv": p_iv, "dv": p_dv, "moderator": pred.get("moderator"), "mediator": pred.get("mediator")}
        for field, gfield in ROLE_FIELDS:
            hit = forbidden_hit(names[field], forb.get(gfield) or [], gold.get(gfield),
                                gold.get(f"{gfield}_aliases") or [], cfg)
            if hit:
                return 0.0, 0.0, (field, names[field], hit)
    score, low = pair_detail(pred, gold, cfg, swapped=swapped)
    return score, low, None


def match_paper_guarded(gold_rels: List[dict], pred_rels: List[dict], cfg: MatchConfig) -> dict:
    """Same result shape as reliable_match.match_paper, plus 'blocked': forbidden pairs that were refused."""
    w = [[0.0] * len(gold_rels) for _ in pred_rels]
    low = [[0.0] * len(gold_rels) for _ in pred_rels]
    blocked = []
    for pi, p in enumerate(pred_rels):
        for gi, g in enumerate(gold_rels):
            w[pi][gi], low[pi][gi], blk = guarded_pair(p, g, cfg)
            if blk:
                blocked.append({"pred_row": pi + 1, "gold_id": g.get("gold_id"), "field": blk[0],
                                "pred_name": blk[1], "forbidden": blk[2]})
    pairs = [(pi, gi, w[pi][gi], low[pi][gi]) for pi, gi in hungarian_max(w)]
    used_p = {pi for pi, *_ in pairs}
    used_g = {gi for _, gi, *_ in pairs}
    left_p = [pi for pi in range(len(pred_rels)) if pi not in used_p]
    left_g = [gi for gi in range(len(gold_rels)) if gi not in used_g]
    sw = [[guarded_pair(pred_rels[pi], gold_rels[gi], cfg, swapped=True)[0] for gi in left_g] for pi in left_p]
    swapped = [(left_p[a], left_g[b]) for a, b in hungarian_max(sw)] if left_p and left_g else []
    used_p |= {pi for pi, _ in swapped}
    used_g |= {gi for _, gi in swapped}
    missed = [gi for gi in range(len(gold_rels)) if gi not in used_g]
    extra = [pi for pi in range(len(pred_rels)) if pi not in used_p]
    near = {gi: max((low[pi][gi] for pi in extra), default=0.0) for gi in missed}
    return {"pairs": sorted(pairs, key=lambda x: x[1]), "swapped": swapped, "extra": extra,
            "missed": missed, "near": near, "blocked": blocked}


# ============================================================ grounding against the key
def anchor_found(quote: Optional[str], anchors: List[str]) -> Optional[bool]:
    """Does the model quote contain (fuzzily) at least one grounding anchor? None = no anchors."""
    anchors = [a for a in anchors or [] if basic_norm(a)]
    if not anchors:
        return None
    q = basic_norm(quote)
    if not q:
        return False
    return any(fuzz.partial_ratio(basic_norm(a), q) >= ANCHOR_MIN for a in anchors)


def _refresh(o: dict) -> None:
    parts = [1.0, float(o["sign_ok"]), float(o["role_ok"])] + ([] if o["grounded"] is None else [float(o["grounded"])])
    o["partial"] = sum(parts) / len(parts)
    o["full"] = all(x == 1.0 for x in parts)


def enrich_paper(p: dict, key: dict, rels: List[dict], status: Optional[List[Optional[str]]], m: dict) -> dict:
    """Add the stratified fields to each gold outcome and apply key-based grounding."""
    gold = key["relationships"]
    for gi, o in enumerate(p["gold"]):
        g = gold[gi]
        o["importance_tier"] = g.get("importance_tier") or "CORE_HYPOTHESIS"
        o["is_long_table_row"] = g.get("is_long_table_row")
        o["study"] = g.get("study")
        o["hypothesis_id"] = g.get("hypothesis_id")
        o["gold_names"] = [x for x in (g.get("iv"), g.get("dv"), g.get("moderator") or g.get("mediator")) if x]
        if not o["found"]:
            if o["priority"] == "core" and g.get("is_long_table_row") is True and "missed_other" in o["errors"]:
                o["errors"] = ["missed_long_table" if e == "missed_other" else e for e in o["errors"]]
            if g.get("is_long_table_row") is False and "missed_long_table" in o["errors"]:
                o["errors"] = ["missed_other" if e == "missed_long_table" else e for e in o["errors"]]
            continue
        pr = rels[o["pred_row"] - 1]
        page = pr.get("_page_checked", pr.get("page"))
        o["pred_page"] = page
        pages = g.get("page_numbers") or []
        if not pages:
            continue                                  # old key: grounding as in run_reliable_eval.py
        page_ok = isinstance(page, int) and page in pages
        qs = status[o["pred_row"] - 1] if status else None
        text_ok = (qs == "VERIFIED") if qs is not None else anchor_found(pr.get("quote"), g.get("grounding_anchors"))
        o["errors"] = [e for e in o["errors"] if e not in ("quote_not_found", "page_shift")]
        if text_ok is None:
            o["grounded"] = None
        else:
            o["grounded"] = bool(page_ok and text_ok)
            if not text_ok:
                o["errors"].append("quote_not_found")
            elif not page_ok:
                o["errors"].append("wrong_page")
        _refresh(o)
    p["blocked"] = m.get("blocked", [])
    p["m"] = metrics([p])
    return p


# ============================================================ one run
def evaluate_release(label: str, keys: Dict[str, dict], preds: Dict[str, dict],
                     pages: Dict[str, Dict[int, str]], cfg: MatchConfig, n_boot: int = 1000,
                     seed: int = 42, embed_model: Optional[str] = None, slice_id: Optional[str] = None) -> dict:
    """Like run_reliable_eval.evaluate_label, with forbidden_confusions, key-based grounding and strata."""
    strict_cfg = MatchConfig(name_min=cfg.name_min, strict=True, word_lists=cfg.word_lists)
    papers, strict_papers = [], []
    for ck in sorted(ck for ck in preds if ck in keys):
        rels = [dict(r) for r in preds[ck]["rels"]]
        pg = {n: t for n, t in (pages.get(ck) or {}).items() if len((t or "").strip()) >= rre.MIN_PAGE_CHARS}
        status: Optional[List[Optional[str]]] = None
        if pg:
            status = []
            for r in rels:
                st, _, found = verify_quote(r.get("quote"), r.get("page"), pg)
                r["_page_checked"] = found if found is not None else r.get("page")
                status.append(st)
        key = keys[ck]
        m = match_paper_guarded(key["relationships"], rels, cfg)
        papers.append(enrich_paper(paper_outcomes(ck, key, rels, m, cfg, status), key, rels, status, m))
        ms = match_paper_guarded(key["relationships"], rels, strict_cfg)
        strict_papers.append(enrich_paper(paper_outcomes(ck, key, rels, ms, strict_cfg, status), key, rels, status, ms))
    infos = [preds[p["citekey"]].get("run_info") or {} for p in papers]
    calls = [i.get("api_calls") for i in infos]
    api_calls = (sum(calls) / len(calls)) if calls and all(isinstance(c, (int, float)) for c in calls) else None
    by_type = {t: metrics([p for p in papers if p["paper_type"] == t]) for t in sorted({p["paper_type"] for p in papers})}
    return {"schema": rre.RUN_SCHEMA, "release_format": RELEASE_FORMAT, "label": label, "slice": slice_id,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "prompt_versions": sorted({str(i.get("prompt_version")) for i in infos if i.get("prompt_version")}),
            "prompt_sha256": sorted({str(i.get("prompt_sha256")) for i in infos if i.get("prompt_sha256")}),
            "models": sorted({str(i.get("model")) for i in infos if i.get("model")}),
            "chunker_versions": sorted({str(i.get("chunker_version")) for i in infos if i.get("chunker_version")}),
            "api_calls_per_paper": api_calls,
            "key_formats": {p["citekey"]: keys[p["citekey"]].get("key_format") for p in papers},
            "snapshot_sha256": rre.sha({p["citekey"]: preds[p["citekey"]]["rels"] for p in papers}),
            "gold_sha256": rre.sha({p["citekey"]: keys[p["citekey"]]["relationships"] for p in papers}),
            "settings": {"n_boot": n_boot, "seed": seed, "name_min": cfg.name_min, "band": cfg.borderline_band,
                         "role_penalty": cfg.role_penalty, "embed_model": embed_model},
            "metrics": metrics(papers), "ci": bootstrap_ci(papers, n_boot, seed), "lopo": lopo(papers),
            "strict_metrics": metrics(strict_papers), "by_type": by_type, "papers": papers}


# ============================================================ strata
def _acc(rows: List[dict], field: str) -> Optional[float]:
    vals = [float(r[field]) for r in rows if r["found"] and r[field] is not None]
    return sum(vals) / len(vals) if vals else None


def strata(papers: List[dict]) -> Dict[str, List[dict]]:
    """{stratum label: core gold rows}, in a fixed order (block 3)."""
    core = [g for p in papers for g in p["gold"] if g["priority"] == "core"]
    groups: Dict[str, List[dict]] = {}
    for t in sorted({g["paper_type"] for g in core}):
        groups[f"Paper type: {t}"] = [g for g in core if g["paper_type"] == t]
    for s in ("main", "appendix"):
        rows = [g for g in core if g["section"] == s]
        if rows:
            groups[f"Section: {s.upper()}"] = rows
    rows = [g for g in core if g.get("is_long_table_row")]
    if rows:
        groups["Long-table rows"] = rows
    for t in ("CORE_HYPOTHESIS", "ROBUSTNESS_APPENDIX", "SECONDARY_PATH"):
        rows = [g for g in core if g.get("importance_tier") == t]
        if rows:
            groups[f"Tier: {t}"] = rows
    return groups


def taxonomy_counts(papers: List[dict]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for code, n in error_counts(papers).items():
        t = TAXONOMY.get(code, code.upper())
        out[t] = out.get(t, 0) + n
    return out


# ============================================================ gate
def _p_one_sided(d: dict) -> Optional[float]:
    return None if d.get("p_better") is None else 1.0 - d["p_better"]


def paired_row_tests(pa: List[dict], pb: List[dict]) -> Dict[str, dict]:
    """Exact McNemar on rows matched in BOTH runs for sign, effect type and grounding."""
    ga = {(g["citekey"], g["gold_id"]): g for p in pa for g in p["gold"]}
    gb = {(g["citekey"], g["gold_id"]): g for p in pb for g in p["gold"]}
    out = {}
    for name, field in (("sign_acc", "sign_ok"), ("role_acc", "role_ok"), ("grounding", "grounded")):
        both = [k for k in ga if k in gb and ga[k]["found"] and gb[k]["found"]
                and ga[k][field] is not None and gb[k][field] is not None]
        b = sum(bool(ga[k][field]) and not gb[k][field] for k in both)
        c = sum(bool(gb[k][field]) and not ga[k][field] for k in both)
        out[name] = {"n": len(both), "a_only": b, "b_only": c, "p_value": mcnemar_exact(b, c)}
    return out


def release_gate(cmp: dict, run_a: dict, run_b: dict, rules: GateRules) -> dict:
    """SHIP only when all 4 rules pass. Every rule says its value and why it passed or failed."""
    fa, fb = cmp["a"]["f1"], cmp["b"]["f1"]
    p = _p_one_sided(cmp["boot"]["f1"])
    criteria = []
    # rule 1 ---------------------------------------------------------------
    better = fa is not None and fb is not None and fb > fa
    target, drops = [], []
    for t, v in cmp["by_type"].items():
        d = v["boot"]["f1"]
        if d["lo"] is not None and d["lo"] > 0:
            target.append(t)
        if d["diff"] is not None and d["diff"] < -rules.stratum_drop_max:
            drops.append(t)
    p_mc = cmp["tests"]["full"]["p_value"]
    sig = (p is not None and p < rules.p_max) or p_mc < rules.p_max
    strat_ok = bool(target) and not [t for t in drops if t not in target]
    ok1 = better and (sig or strat_ok)
    why = (f"F1 {pct(fa)} → {pct(fb)}; paired bootstrap p = {'-' if p is None else f'{p:.3f}'}; "
           f"McNemar on full-credit rows p = {p_mc:.3f} ({cmp['tests']['full']['b_only']} fixed vs "
           f"{cmp['tests']['full']['a_only']} regressed)"
           + (f"; clear gain in {', '.join(target)}" if target else "")
           + (f"; stratum drop > {100 * rules.stratum_drop_max:.0f} pts in {', '.join(drops)}" if drops else ""))
    criteria.append({"rule": 1, "name": f"Fuzzy F1 of B > A and (paired bootstrap or McNemar p < {rules.p_max}, "
                     "or clear gain in a paper-type "
                     f"stratum with no other stratum down > {100 * rules.stratum_drop_max:.0f} pts)",
                     "passed": ok1, "value": why})
    # rule 2 ---------------------------------------------------------------
    core_reg = [r for r in cmp["regressions"] if r["a"].get("importance_tier") == "CORE_HYPOTHESIS"]
    criteria.append({"rule": 2, "name": f"Regressions in CORE_HYPOTHESIS rows ≤ {rules.max_core_regressions}",
                     "passed": len(core_reg) <= rules.max_core_regressions,
                     "value": f"{len(core_reg)} regression(s) in CORE_HYPOTHESIS ({len(cmp['regressions'])} in all)"})
    # rule 3 ---------------------------------------------------------------
    g = cmp["b"]["grounding"]
    criteria.append({"rule": 3, "name": f"Grounding validity of B ≥ {100 * rules.min_grounding:.0f}%",
                     "passed": g is not None and g >= rules.min_grounding,
                     "value": (f"{pct(g)} ({cmp['b']['grounding_checked']} matched rows checked)" if g is not None
                               else "not measured (no page text and no grounding_anchors): cannot certify")})
    # rule 4 ---------------------------------------------------------------
    ca, cb = run_a.get("api_calls_per_paper"), run_b.get("api_calls_per_paper")
    if ca and cb is not None:
        inc = (cb - ca) / ca
        criteria.append({"rule": 4, "name": f"Mean API calls per paper up ≤ {100 * rules.max_cost_increase:.0f}%",
                         "passed": inc <= rules.max_cost_increase,
                         "value": f"{ca:.1f} → {cb:.1f} calls per paper ({100 * inc:+.1f}%)"})
    else:
        criteria.append({"rule": 4, "name": f"Mean API calls per paper up ≤ {100 * rules.max_cost_increase:.0f}%",
                         "passed": True, "value": "not recorded in run_info (api_calls): rule skipped"})
    warnings = []
    rng = (run_b.get("lopo") or {}).get("range", {}).get("f1")
    if rng and rng[0] is not None and rng[1] - rng[0] > rules.lopo_warn_width:
        warnings.append(f"Leave-one-paper-out F1 range of B is {100 * (rng[1] - rng[0]):.0f} points wide: the result "
                        f"depends on one paper; check `{run_b['lopo'].get('most_influential')}` first.")
    if cmp["b"]["core"] < 30:
        warnings.append(f"Only {cmp['b']['core']} core gold rows: small differences are noise.")
    decision = "SHIP" if all(c["passed"] for c in criteria) else "REJECT"
    return {"decision": decision, "criteria": criteria, "warnings": warnings, "rules": asdict(rules)}


def compare_release(run_a: dict, run_b: dict, rules: GateRules, n_boot: int = 1000, seed: int = 42) -> dict:
    cmp = compare_runs(run_a["papers"], run_b["papers"], n_boot, seed)
    cks = set(cmp["papers"])
    pa = [p for p in run_a["papers"] if p["citekey"] in cks]
    pb = [p for p in run_b["papers"] if p["citekey"] in cks]
    cmp["row_tests"] = paired_row_tests(pa, pb)
    cmp["pa"], cmp["pb"] = pa, pb
    cmp["gate"] = release_gate(cmp, run_a, run_b, rules)
    return cmp


# ============================================================ report (6 blocks)
def _ids(run: dict) -> str:
    return ", ".join(run.get("prompt_versions") or []) or "?"


def _p(x: Optional[float]) -> str:
    return "-" if x is None else f"{x:.3f}"


def _frac(rows: List[dict]) -> str:
    n = len(rows)
    k = sum(r["found"] for r in rows)
    return f"{pct(k / n) if n else '-'} ({k}/{n})"


def _state(g: dict) -> str:
    if g["full"]:
        return f"right (p. {g.get('pred_page', '?')})" if g.get("pred_page") else "right"
    if not g["found"]:
        return "missed"
    return ", ".join(g["errors"]) or "partly right"


def _diagnosis(a: dict, b: dict) -> str:
    src = b if not b["full"] else a
    codes = sorted({TAXONOMY.get(e, e.upper()) for e in src["errors"]})
    return ", ".join(codes) or "-"


def compare_report(run_a: dict, run_b: dict, cmp: dict) -> str:
    gate = cmp["gate"]
    a, b = cmp["a"], cmp["b"]
    sa, sb = run_a["strict_metrics"], run_b["strict_metrics"]
    settings = run_b["settings"]
    title = f"# Release gate: `{run_a['label']}` (A, baseline) → `{run_b['label']}` (B, candidate)"
    s = [title, "", f"Answer keys: {len(cmp['papers'])} paper(s) ({', '.join(cmp['papers']) or '-'}), "
         f"{b['core']} core gold rows" + (f" · perturbation slice `{run_b['slice']}`" if run_b.get("slice") else "")
         + ". No API call was made to score this report.", ""]

    # ---- block 1
    s += ["## Block 1 — Snapshot and release gate", ""]
    calls = [run_a.get("api_calls_per_paper"), run_b.get("api_calls_per_paper")]
    s += [table(["Setting", "A (baseline)", "B (candidate)", "Note"], [
        ["Run label", run_a["label"], run_b["label"], "same answer keys: " + ("yes" if run_a["gold_sha256"] == run_b["gold_sha256"] else "NO (keys changed between runs)")],
        ["Prompt version", _ids(run_a), _ids(run_b), ""],
        ["Prompt SHA-256", ", ".join(run_a.get("prompt_sha256") or []) or "not recorded",
         ", ".join(run_b.get("prompt_sha256") or []) or "not recorded", "from run_info.prompt_sha256"],
        ["Model", ", ".join(run_a.get("models") or []) or "?", ", ".join(run_b.get("models") or []) or "?", ""],
        ["Chunker", ", ".join(run_a.get("chunker_versions") or []) or "?",
         ", ".join(run_b.get("chunker_versions") or []) or "?", ""],
        ["Predictions hash", run_a["snapshot_sha256"], run_b["snapshot_sha256"], "content hash of the extracted rows"],
        ["API calls / paper", "-" if calls[0] is None else f"{calls[0]:.1f}", "-" if calls[1] is None else f"{calls[1]:.1f}",
         "from run_info.api_calls"],
        ["Scoring settings", "", "", f"seed {settings['seed']}, {settings['n_boot']} bootstrap draws, fuzzy threshold "
         f"{settings['name_min'] / 100:.2f}, audit band {settings['name_min'] / 100:.2f}–{(settings['name_min'] + settings['band']) / 100:.2f}"],
    ]), ""]
    s += [f"### Decision: **{gate['decision']}**", ""]
    s += [table(["Rule", "Requirement", "Result", "Value"],
                [[c["rule"], c["name"], "pass" if c["passed"] else "**FAIL**", c["value"]] for c in gate["criteria"]]), ""]
    for w in gate["warnings"]:
        s += [f"> ⚠️ {w}", ""]

    # ---- block 2
    s += ["## Block 2 — Global performance (strict vs fuzzy, partial credit, uncertainty)", ""]
    boot, rt, ci, lo = cmp["boot"], cmp["row_tests"], run_b["ci"], run_b["lopo"]["range"] or {}
    mc = cmp["tests"]["found"]

    def row(name, ka, kb, key, p, ci_key=None, frac=None):
        d = None if ka is None or kb is None else kb - ka
        return [name, pct(ka) + (f" ({frac[0]})" if frac else ""), pct(kb) + (f" ({frac[1]})" if frac else ""), pp(d),
                ci_txt(ci.get(ci_key)) if ci_key else "-", ci_txt(lo.get(ci_key)) if ci_key and lo.get(ci_key) else "-", p]

    s += [table(["Metric", "A", "B", "Δ (B − A)", "95% bootstrap CI (B)", "LOPO range (B)", "Paired p"], [
        row("Fuzzy F1 (main)", a["f1"], b["f1"], "f1", f"{_p(_p_one_sided(boot['f1']))} (bootstrap)", "f1"),
        row("Strict F1 (exact names)", sa["f1"], sb["f1"], "f1", "-"),
        row("Fuzzy recall (core)", a["recall"], b["recall"], "recall", f"{_p(mc['p_value'])} (McNemar)", "recall",
            (f"{a['core_found']}/{a['core']}", f"{b['core_found']}/{b['core']}")),
        row("Fuzzy precision", a["precision"], b["precision"], "precision", f"{_p(_p_one_sided(boot['precision']))} (bootstrap)",
            "precision", (f"{a['pred_matched']}/{a['pred']}", f"{b['pred_matched']}/{b['pred']}")),
        row("Partial credit", a["partial_credit"], b["partial_credit"], "partial_credit",
            f"{_p(_p_one_sided(boot['partial_credit']))} (bootstrap)", "partial_credit"),
        row("Direction accuracy (matched)", a["sign_acc"], b["sign_acc"], "sign_acc",
            f"{_p(rt['sign_acc']['p_value'])} (McNemar, n={rt['sign_acc']['n']})"),
        row("Effect-type accuracy (matched)", a["role_acc"], b["role_acc"], "role_acc",
            f"{_p(rt['role_acc']['p_value'])} (McNemar, n={rt['role_acc']['n']})"),
        row("Grounding validity (page + anchor/quote)", a["grounding"], b["grounding"], "grounding",
            f"{_p(rt['grounding']['p_value'])} (McNemar, n={rt['grounding']['n']})"),
    ]), ""]
    s += ["Paired p for F1 / precision / partial credit = share of paired bootstrap draws where B is not better "
          "(one-sided). Rows of one paper are correlated, so the bootstrap CI is optimistic: read it next to the "
          "leave-one-paper-out (LOPO) range.", ""]

    # ---- block 3
    s += ["## Block 3 — Strata (paper type, section, long tables, importance tier)", ""]
    ga, gb = strata(cmp["pa"]), strata(cmp["pb"])
    rows = []
    for name, rb in gb.items():
        ra = ga.get(name, [])
        rca = sum(r["found"] for r in ra) / len(ra) if ra else None
        rcb = sum(r["found"] for r in rb) / len(rb) if rb else None
        rows.append([name, len(rb), _frac(ra), _frac(rb), pp(None if rca is None or rcb is None else rcb - rca),
                     pct(_acc(rb, "sign_ok")), pct(_acc(rb, "role_ok")), pct(_acc(rb, "grounded"))])
    s += [table(["Stratum", "Core gold rows", "Recall A", "Recall B", "Δ recall", "Direction acc. B",
                 "Effect-type acc. B", "Grounding B"], rows), ""]

    # ---- block 4
    s += ["## Block 4 — Error taxonomy (A vs B)", ""]
    ta, tb = taxonomy_counts(cmp["pa"]), taxonomy_counts(cmp["pb"])
    codes = [c for c in TAXONOMY_TEXT if c in ta or c in tb] + sorted((set(ta) | set(tb)) - set(TAXONOMY_TEXT))
    s += [table(["Error code", "Meaning", "Count A", "Count B", "Change"],
                [[c, TAXONOMY_TEXT.get(c, c), ta.get(c, 0), tb.get(c, 0), f"{tb.get(c, 0) - ta.get(c, 0):+d}"]
                 for c in codes]) if codes else "No errors in either run.", ""]
    blocked = sum(len(p.get("blocked") or []) for p in cmp["pb"])
    s += [f"Forbidden confusions refused in B (pairs never matched because a name hit forbidden_confusions): {blocked}.", ""]

    # ---- block 5
    s += ["## Block 5 — Row-level diff (wins vs regressions)", ""]
    ka = {(g["citekey"], g["gold_id"]): g for p in cmp["pa"] for g in p["gold"] if g["priority"] == "core"}
    kb = {(g["citekey"], g["gold_id"]): g for p in cmp["pb"] for g in p["gold"] if g["priority"] == "core"}
    common = sorted(k for k in ka if k in kb)
    both = sum(ka[k]["full"] and kb[k]["full"] for k in common)
    none = sum(not ka[k]["full"] and not kb[k]["full"] for k in common)
    s += [f"2×2 on {len(common)} core gold rows (\"right\" = full credit: found, sign, effect type and grounding): "
          f"both right = {both} | fixed (A wrong → B right) = {len(cmp['fixes'])} | "
          f"regression (A right → B wrong) = {len(cmp['regressions'])} | both wrong = {none}.", ""]
    items = [("REGRESSION", it) for it in cmp["regressions"]] + [("fixed", it) for it in cmp["fixes"]]
    if items:
        s += [table(["Status", "citekey::gold_id", "Type / section / tier", "Gold relationship (X → Y)", "A", "B", "Diagnosis"],
                    [[("🔴 " if st == "REGRESSION" else "🟢 ") + st, f"{it['a']['citekey']}::{it['a']['gold_id']}",
                      f"{it['a']['paper_type']} / {it['a']['section'].upper()} / {it['a'].get('importance_tier')}",
                      it["a"]["gold_text"], _state(it["a"]), _state(it["b"]), _diagnosis(it["a"], it["b"])]
                     for st, it in items]), ""]
    else:
        s += ["No row changed status.", ""]

    # ---- block 6
    lo_t, hi_t = settings["name_min"] / 100, (settings["name_min"] + settings["band"]) / 100
    s += [f"## Block 6 — Borderline fuzzy audit ({lo_t:.2f} ≤ sim < {hi_t:.2f}, run B)", "",
          "These pairs count as fuzzy matches but are close to the threshold. Check each in ~30 seconds so a "
          "loose threshold cannot inflate F1.", ""]
    border = [g for p in cmp["pb"] for g in p["gold"] if g["found"] and g["borderline"]]
    if border:
        rows = []
        for g in border:
            sim = (g["min_name"] or 0) / 100
            hint = ("very close to the cut-off: check the quote on the page" if sim < lo_t + 0.02 else
                    "same meaning in the paper → add to accepted_aliases; different construct → add to forbidden_confusions")
            rows.append([f"{g['citekey']}::{g['gold_id']}", g["gold_text"], g["pred_text"], f"{sim:.2f}", hint])
        s += [table(["citekey::gold_id", "Answer key", "Extracted by B", "sim", "Suggested action"], rows), ""]
    else:
        s += ["No borderline matches.", ""]
    return "\n".join(s)


# ============================================================ CLI
def load_release_run(path: Path) -> dict:
    run = rre.load_run(path)
    if run.get("release_format") != RELEASE_FORMAT:
        raise SystemExit(f"{path}: not a release-gate run (made by run_reliable_eval.py?); re-score the label instead")
    return run


def main(argv: Optional[List[str]] = None) -> Tuple[str, dict]:
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Release gate: compare two runs and decide SHIP / REJECT.")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), required=True,
                    help="'live', a folder name in eval/output/, or a saved release run .json")
    ap.add_argument("--papers", default="")
    ap.add_argument("--slice", default=None, help="score only one perturbation slice (stratified keys)")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--name-min", type=float, default=75.0, help="fuzzy threshold 0-100 (default 75 = sim 0.75)")
    ap.add_argument("--band", type=float, default=10.0, help="audit band above the threshold (default 10 → 0.75–0.85)")
    ap.add_argument("--embed-model", default=None)
    ap.add_argument("--max-core-regressions", type=int, default=GateRules.max_core_regressions)
    ap.add_argument("--min-grounding", type=float, default=GateRules.min_grounding)
    ap.add_argument("--max-cost-increase", type=float, default=GateRules.max_cost_increase)
    ap.add_argument("--p-max", type=float, default=GateRules.p_max)
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--gold-dir", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--answer-dir", default=str(ANSWER_KEYS_DIR), help=argparse.SUPPRESS)
    ap.add_argument("--meta", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--output-dir", default=str(rre.OUTPUT_DIR), help=argparse.SUPPRESS)
    ap.add_argument("--db", default=str(rre.DB_PATH), help=argparse.SUPPRESS)
    ap.add_argument("--runs-dir", default=str(rre.RUNS_DIR), help=argparse.SUPPRESS)
    ap.add_argument("--reports-dir", default=str(rre.REPORTS_DIR), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    wanted = {p.strip() for p in args.papers.split(",") if p.strip()} or None
    rules = GateRules(p_max=args.p_max, max_core_regressions=args.max_core_regressions,
                      min_grounding=args.min_grounding, max_cost_increase=args.max_cost_increase)
    cfg = MatchConfig(name_min=args.name_min, borderline_band=args.band)
    if args.embed_model:
        cfg.embedder = load_embedder(args.embed_model)
    notes: List[str] = []
    keys = load_all_keys(Path(args.gold_dir) if args.gold_dir else None, Path(args.answer_dir),
                         Path(args.meta) if args.meta else None, wanted, notes)
    if args.slice:
        keys = restrict_to_slice(keys, args.slice)
        if not keys:
            raise SystemExit(f"No answer key defines the perturbation slice '{args.slice}'")
    for n in notes:
        print("note:", n)
    page_cache: Dict[str, Dict[int, str]] = {}

    def get_run(label: str) -> dict:
        if label.endswith(".json"):
            return load_release_run(Path(label))
        preds = rre.load_predictions(label, Path(args.output_dir), Path(args.db))
        if wanted:
            preds = {k: v for k, v in preds.items() if k in wanted}
        for ck in preds:
            if ck in keys and ck not in page_cache:
                page_cache[ck] = rre.load_pages(ck, Path(args.db))
        run = evaluate_release(label, keys, preds, page_cache, cfg, args.boot, args.seed, args.embed_model, args.slice)
        if not run["papers"]:
            raise SystemExit(f"Run '{label}' has no paper with an answer key")
        if not args.no_save:
            print(f"Saved run {rre.save_run(run, Path(args.runs_dir))}")
        return run

    run_a, run_b = (get_run(lb) for lb in args.compare)
    cmp = compare_release(run_a, run_b, rules, args.boot, args.seed)
    report = compare_report(run_a, run_b, cmp)
    print(report)
    if not args.no_save:
        rd = Path(args.reports_dir)
        rd.mkdir(parents=True, exist_ok=True)
        tag = "_vs_".join(Path(lb).stem for lb in args.compare)[:60]
        path = rd / f"{time.strftime('%Y%m%d_%H%M%S')}_gate_{tag}.md"
        n = 1
        while path.exists():
            n += 1
            path = rd / f"{time.strftime('%Y%m%d_%H%M%S')}_gate_{tag}_{n}.md"
        path.write_text(report, encoding="utf-8")
        print(f"\nSaved report {path}")
    return report, cmp["gate"]


if __name__ == "__main__":
    _, gate = main()
    sys.exit(0 if gate["decision"] == "SHIP" else 1)
