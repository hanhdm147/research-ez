"""Reliable evaluation, part 2: per-row outcomes, partial credit, bootstrap CI, leave-one-paper-out,
paired comparison of two runs, and the error taxonomy.

No AI call. Every random step uses random.Random(seed), so the same seed gives exactly the same
numbers and confidence intervals.

Per gold row (core rows count for recall; optional rows are never "missed"):
  found      : a model row is matched to it (fuzzy, one-to-one, see reliable_match.py)
  sign_ok    : same functional_form (+ / - / n.s. / nonlinear)
  role_ok    : same structural_role, and same effect_type when both sides give one
  grounded   : the model quote is found on the model's page (core/verify.py says VERIFIED);
               None when the paper's page text is not available (then it is left out)
  partial    : 0 if not found, else the mean of [1, sign_ok, role_ok, grounded (if known)]
  full       : found and every known component correct
Metrics (micro-averaged over papers):
  recall = core found / core rows; precision = matched model rows / model rows (rows matched to an
  optional gold row count as correct, as in run_eval.py); F1; partial_credit = mean partial over core
  rows; full_recall = share of core rows fully correct; sign_acc / role_acc / grounding over matches.
"""

import math
import random
from typing import Dict, Iterable, List, Optional, Sequence

LONG_TABLE_ROWS = 8          # a gold table with at least this many rows counts as a "long table"
METRICS_BOOT = ("recall", "precision", "f1", "partial_credit", "full_recall")

ERROR_LABELS = {
    "missed_long_table": "Missed row of a long table",
    "missed_appendix": "Missed appendix result",
    "name_below_threshold": "Variable name too different (below the fuzzy threshold)",
    "swapped_iv_dv": "X and Y swapped",
    "missed_other": "Missed (other)",
    "wrong_sign": "Wrong sign / functional form",
    "mediation_as_direct": "Mediation (indirect) extracted as direct",
    "direct_as_mediation": "Direct extracted as mediation",
    "effect_type_mismatch": "Wrong effect type (direct / indirect / total)",
    "quote_not_found": "Quote not found in the paper (possibly invented)",
    "page_shift": "Quote found on another page (wrong page)",
    "extra_row": "Extra row (not in the answer key)",
}


# ============================================================ outcomes of one paper
def paper_outcomes(citekey: str, key: dict, pred_rels: List[dict], m: dict, cfg,
                   quote_status: Optional[List[Optional[str]]] = None) -> dict:
    """Turn one match result (reliable_match.match_paper) into per-row outcome dicts."""
    gold = key["relationships"]
    paper_type = key.get("paper_type", "unknown")
    table_rows: Dict[str, int] = {}
    for g in gold:
        if g.get("table_id"):
            table_rows[g["table_id"]] = table_rows.get(g["table_id"], 0) + 1
    by_gold = {gi: (pi, sc, low) for pi, gi, sc, low in m["pairs"]}
    swapped_gold = {gi: pi for pi, gi in m["swapped"]}
    near_min = max(cfg.name_min - 20, 0)
    gold_out = []
    for gi, g in enumerate(gold):
        o = {"citekey": citekey, "gold_id": g.get("gold_id", f"row{gi + 1}"), "priority": g.get("priority"),
             "role": g.get("structural_role"), "effect_type": g.get("effect_type"),
             "section": g.get("section", "main"), "table_id": g.get("table_id"), "paper_type": paper_type,
             "gold_text": rel_text(g), "gold_form": g.get("functional_form"), "found": False,
             "pred_row": None, "pred_text": None, "score": None, "min_name": None,
             "sign_ok": None, "role_ok": None, "grounded": None, "quote_status": None,
             "partial": 0.0, "full": False, "errors": [], "borderline": False}
        if gi in by_gold:
            pi, sc, low = by_gold[gi]
            p = pred_rels[pi]
            qs = quote_status[pi] if quote_status else None
            sign_ok = p.get("functional_form") == g.get("functional_form")
            role_ok = p.get("structural_role") == g.get("structural_role")
            if role_ok and g.get("effect_type") and p.get("effect_type"):
                role_ok = p["effect_type"] == g["effect_type"]
            grounded = None if qs is None else qs == "VERIFIED"
            parts = [1.0, float(sign_ok), float(role_ok)] + ([] if grounded is None else [float(grounded)])
            o.update(found=True, pred_row=pi + 1, pred_text=rel_text(p), pred_form=p.get("functional_form"),
                     score=round(sc, 1), min_name=round(low, 1), sign_ok=sign_ok, role_ok=role_ok,
                     grounded=grounded, quote_status=qs, partial=sum(parts) / len(parts),
                     full=all(x == 1.0 for x in parts),
                     borderline=low < cfg.name_min + cfg.borderline_band)
            if not sign_ok:
                o["errors"].append("wrong_sign")
            if not role_ok:
                gr, pr = g.get("structural_role"), p.get("structural_role")
                if pr == "direct" and (gr == "mediation" or g.get("effect_type") == "indirect"):
                    o["errors"].append("mediation_as_direct")
                elif gr == "direct" and pr == "mediation":
                    o["errors"].append("direct_as_mediation")
                else:
                    o["errors"].append("effect_type_mismatch")
            if qs == "UNVERIFIED":
                o["errors"].append("quote_not_found")
            elif qs == "PAGE_FIXED":
                o["errors"].append("page_shift")
        elif g.get("priority") == "core":
            if gi in swapped_gold:
                o["errors"].append("swapped_iv_dv")
                o["pred_row"] = swapped_gold[gi] + 1
            elif o["section"] == "appendix":
                o["errors"].append("missed_appendix")
            elif o["table_id"] and table_rows.get(o["table_id"], 0) >= LONG_TABLE_ROWS:
                o["errors"].append("missed_long_table")
            elif m["near"].get(gi, 0.0) >= near_min:
                o["errors"].append("name_below_threshold")
            else:
                o["errors"].append("missed_other")
        gold_out.append(o)
    matched_to = {pi: gold[gi].get("priority") for pi, gi, *_ in m["pairs"]}
    swapped_p = {pi for pi, _ in m["swapped"]}
    pred_out = []
    for pi, p in enumerate(pred_rels):
        o = {"citekey": citekey, "row": pi + 1, "pred_text": rel_text(p), "matched": pi in matched_to,
             "to_priority": matched_to.get(pi), "errors": []}
        if pi in swapped_p:
            o["errors"].append("swapped_iv_dv")
        elif pi not in matched_to:
            o["errors"].append("extra_row")
        pred_out.append(o)
    return {"citekey": citekey, "paper_type": paper_type, "n_pred": len(pred_rels),
            "gold": gold_out, "pred": pred_out}


def rel_text(r: dict) -> str:
    extra = ""
    if r.get("moderator"):
        extra = f" [mod: {r['moderator']}]"
    elif r.get("mediator"):
        extra = f" [via: {r['mediator']}]"
    return f"{r.get('iv')} -> {r.get('dv')}{extra}"


# ============================================================ metrics
def _f1(p: Optional[float], r: Optional[float]) -> Optional[float]:
    if p is None or r is None:
        return None
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def _mean(xs: Sequence[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def metrics(papers: Iterable[dict]) -> dict:
    papers = list(papers)
    gold = [g for p in papers for g in p["gold"]]
    core = [g for g in gold if g["priority"] == "core"]
    preds = [x for p in papers for x in p["pred"]]
    matched = [g for g in gold if g["found"]]
    known_ground = [g["grounded"] for g in matched if g["grounded"] is not None]
    r = _mean([float(g["found"]) for g in core])
    pr = _mean([float(x["matched"]) for x in preds])
    return {"papers": len(papers), "core": len(core), "core_found": sum(g["found"] for g in core),
            "pred": len(preds), "pred_matched": sum(x["matched"] for x in preds),
            "recall": r, "precision": pr, "f1": _f1(pr, r),
            "partial_credit": _mean([g["partial"] for g in core]),
            "full_recall": _mean([float(g["full"]) for g in core]),
            "sign_acc": _mean([float(g["sign_ok"]) for g in matched]),
            "role_acc": _mean([float(g["role_ok"]) for g in matched]),
            "grounding": _mean([float(x) for x in known_ground]),
            "grounding_checked": len(known_ground)}


def gold_only_metrics(rows: List[dict]) -> dict:
    """Recall-type numbers for a group of gold rows (e.g. appendix rows), where precision has no meaning."""
    core = [g for g in rows if g["priority"] == "core"]
    return {"core": len(core), "core_found": sum(g["found"] for g in core),
            "recall": _mean([float(g["found"]) for g in core]),
            "partial_credit": _mean([g["partial"] for g in core]),
            "full_recall": _mean([float(g["full"]) for g in core])}


# ============================================================ bootstrap
def _units(p: dict) -> tuple:
    core = [g for g in p["gold"] if g["priority"] == "core"]
    return ([float(g["found"]) for g in core], [g["partial"] for g in core],
            [float(g["full"]) for g in core], [float(x["matched"]) for x in p["pred"]])


def _from_sums(found, partial, full, n_core, matched, n_pred) -> dict:
    r = found / n_core if n_core else None
    p = matched / n_pred if n_pred else None
    return {"recall": r, "precision": p, "f1": _f1(p, r),
            "partial_credit": partial / n_core if n_core else None,
            "full_recall": full / n_core if n_core else None}


def _resample(rng: random.Random, xs: list, idx: Optional[List[int]] = None) -> List[int]:
    return idx if idx is not None else [rng.randrange(len(xs)) for _ in xs]


def percentile(xs: List[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    k = (len(s) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def bootstrap_ci(papers: List[dict], n_boot: int = 1000, seed: int = 0, level: float = 0.95) -> dict:
    """95% percentile CI per metric. Rows are resampled with replacement WITHIN each paper
    (stratified), so every paper keeps its size. Rows of one paper are correlated, so this CI is
    optimistic: always read it next to the leave-one-paper-out range."""
    rng = random.Random(seed)
    units = [_units(p) for p in papers]
    draws = {k: [] for k in METRICS_BOOT}
    for _ in range(n_boot):
        found = partial = full = matched = 0.0
        n_core = n_pred = 0
        for f, pa, fu, mt in units:
            gi = _resample(rng, f)
            found += sum(f[i] for i in gi)
            partial += sum(pa[i] for i in gi)
            full += sum(fu[i] for i in gi)
            n_core += len(f)
            pj = _resample(rng, mt)
            matched += sum(mt[i] for i in pj)
            n_pred += len(mt)
        for k, v in _from_sums(found, partial, full, n_core, matched, n_pred).items():
            if v is not None:
                draws[k].append(v)
    a = (1 - level) / 2
    return {k: (percentile(v, a), percentile(v, 1 - a)) if v else (None, None) for k, v in draws.items()}


def lopo(papers: List[dict]) -> dict:
    """Leave-one-paper-out: metrics recomputed without each paper in turn.
    Returns {"by_paper": {left_out: metrics}, "range": {metric: (min, max)}, "most_influential": citekey}."""
    if len(papers) < 2:
        return {"by_paper": {}, "range": {}, "most_influential": None}
    full = metrics(papers)
    by = {p["citekey"]: metrics([q for q in papers if q is not p]) for p in papers}
    rng = {}
    for k in METRICS_BOOT:
        vals = [m[k] for m in by.values() if m[k] is not None]
        rng[k] = (min(vals), max(vals)) if vals else (None, None)
    shift = {ck: abs((m["f1"] or 0) - (full["f1"] or 0)) for ck, m in by.items()}
    return {"by_paper": by, "range": rng, "most_influential": max(shift, key=shift.get)}


# ============================================================ paired comparison (A = old, B = new)
def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar test on the discordant pairs (b: A right/B wrong, c: A wrong/B right)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def paired_bootstrap(pa: List[dict], pb: List[dict], n_boot: int = 1000, seed: int = 0,
                     level: float = 0.95) -> dict:
    """Difference B - A for each metric. Gold rows are resampled with the SAME indexes for A and B
    (paired); model rows differ between runs, so they are resampled separately.
    Returns {metric: {"diff", "lo", "hi", "p_better"}}; p_better = share of draws with B > A."""
    rng = random.Random(seed)
    ua = {p["citekey"]: _units(p) for p in pa}
    ub = {p["citekey"]: _units(p) for p in pb}
    cks = [ck for ck in ua if ck in ub]
    point_a = metrics([p for p in pa if p["citekey"] in cks])
    point_b = metrics([p for p in pb if p["citekey"] in cks])
    draws = {k: [] for k in METRICS_BOOT}
    for _ in range(n_boot):
        sums = {"A": [0.0, 0.0, 0.0, 0, 0.0, 0], "B": [0.0, 0.0, 0.0, 0, 0.0, 0]}
        for ck in cks:
            fa = ua[ck][0]
            gi = _resample(rng, fa)
            for tag, u in (("A", ua[ck]), ("B", ub[ck])):
                f, pa_, fu, mt = u
                s = sums[tag]
                s[0] += sum(f[i] for i in gi)
                s[1] += sum(pa_[i] for i in gi)
                s[2] += sum(fu[i] for i in gi)
                s[3] += len(f)
                pj = _resample(rng, mt)
                s[4] += sum(mt[i] for i in pj)
                s[5] += len(mt)
        ma, mb = _from_sums(*sums["A"]), _from_sums(*sums["B"])
        for k in METRICS_BOOT:
            if ma[k] is not None and mb[k] is not None:
                draws[k].append(mb[k] - ma[k])
    a = (1 - level) / 2
    out = {}
    for k, v in draws.items():
        diff = None if point_a[k] is None or point_b[k] is None else point_b[k] - point_a[k]
        out[k] = {"diff": diff, "lo": percentile(v, a) if v else None, "hi": percentile(v, 1 - a) if v else None,
                  "p_better": sum(x > 0 for x in v) / len(v) if v else None}
    return out


def verdict(d: dict) -> str:
    if d.get("lo") is None:
        return "n/a"
    if d["lo"] > 0:
        return "better (beyond noise)"
    if d["hi"] < 0:
        return "worse (beyond noise)"
    return "no clear difference"


def compare_runs(pa: List[dict], pb: List[dict], n_boot: int = 1000, seed: int = 0) -> dict:
    """Everything needed for the comparison report: paired bootstrap, McNemar, per paper_type,
    regression diff (A right, B wrong) and fixes (A wrong, B right). 'Right' = full credit."""
    cks = sorted({p["citekey"] for p in pa} & {p["citekey"] for p in pb})
    pa = [p for p in pa if p["citekey"] in cks]
    pb = [p for p in pb if p["citekey"] in cks]
    ga = {(g["citekey"], g["gold_id"]): g for p in pa for g in p["gold"] if g["priority"] == "core"}
    gb = {(g["citekey"], g["gold_id"]): g for p in pb for g in p["gold"] if g["priority"] == "core"}
    common = [k for k in ga if k in gb]
    tests = {}
    for name, field in (("found", "found"), ("full", "full")):
        b = sum(ga[k][field] and not gb[k][field] for k in common)
        c = sum(gb[k][field] and not ga[k][field] for k in common)
        tests[name] = {"a_only": b, "b_only": c, "p_value": mcnemar_exact(b, c)}
    regressions = [{"key": k, "a": ga[k], "b": gb[k]} for k in common if ga[k]["full"] and not gb[k]["full"]]
    fixes = [{"key": k, "a": ga[k], "b": gb[k]} for k in common if gb[k]["full"] and not ga[k]["full"]]
    by_type = {}
    for t in sorted({p["paper_type"] for p in pa}):
        sa = [p for p in pa if p["paper_type"] == t]
        sb = [p for p in pb if p["paper_type"] == t]
        by_type[t] = {"papers": len(sa), "a": metrics(sa), "b": metrics(sb),
                      "boot": paired_bootstrap(sa, sb, n_boot, seed)}
    return {"papers": cks, "boot": paired_bootstrap(pa, pb, n_boot, seed), "tests": tests,
            "regressions": regressions, "fixes": fixes, "by_type": by_type,
            "a": metrics(pa), "b": metrics(pb)}


# ============================================================ error taxonomy
def error_counts(papers: List[dict]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for p in papers:
        rows = [g for g in p["gold"] if g["priority"] == "core" or g["found"]]
        rows += [x for x in p["pred"] if x["errors"] and "swapped_iv_dv" not in x["errors"]]
        for r in rows:
            for e in r["errors"]:
                counts[e] = counts.get(e, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
