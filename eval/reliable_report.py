"""Reliable evaluation, part 3: Markdown reports (one run, or a paired comparison A -> B)."""

from typing import Dict, List, Optional

from reliable_metrics import ERROR_LABELS, METRICS_BOOT, error_counts, gold_only_metrics, verdict

NAMES = {"recall": "Recall (core)", "precision": "Precision", "f1": "F1",
         "partial_credit": "Partial credit", "full_recall": "Full-credit recall",
         "sign_acc": "Sign accuracy (matched)", "role_acc": "Effect-type accuracy (matched)",
         "grounding": "Grounding (quote on stated page)"}


def pct(x: Optional[float]) -> str:
    return "-" if x is None else f"{100 * x:.0f}%"


def pp(x: Optional[float]) -> str:
    return "-" if x is None else f"{100 * x:+.1f} pp"


def ci_txt(ci) -> str:
    if not ci or ci[0] is None:
        return "-"
    return f"{100 * ci[0]:.0f}–{100 * ci[1]:.0f}%"


def table(header: List[str], rows: List[List]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return "\n".join(out)


def run_section(run: dict) -> str:
    """Report for one evaluated run (dict made by run_reliable_eval.evaluate_label)."""
    m, ci, lo, strict = run["metrics"], run["ci"], run["lopo"], run["strict_metrics"]
    papers = run["papers"]
    s = [f"## Run `{run['label']}`", "",
         f"Papers with an answer key: {', '.join(p['citekey'] for p in papers) or '-'}  ",
         f"Prompt version(s): {', '.join(run['prompt_versions']) or '?'} · model(s): {', '.join(run['models']) or '?'}  ",
         f"Bootstrap: {run['settings']['n_boot']} draws, seed {run['settings']['seed']} · "
         f"name threshold {run['settings']['name_min']} · embedding: {run['settings']['embed_model'] or 'off'}", ""]
    rows = []
    for k in ("recall", "precision", "f1", "partial_credit", "full_recall", "sign_acc", "role_acc", "grounding"):
        rng = lo["range"].get(k) if lo["range"] else None
        rows.append([NAMES[k], pct(m[k]), ci_txt(ci.get(k)) if k in METRICS_BOOT else "",
                     ci_txt(rng) if rng else ""])
    s += [table(["Metric", "Value", "95% CI (row bootstrap)", "Leave-one-paper-out range"], rows), ""]
    if m["grounding_checked"] == 0:
        s += ["_Grounding not checked: no page text available (needs research_gap.db with the papers' pages)._", ""]
    s += [f"Strict (exact names) vs fuzzy: F1 {pct(strict['f1'])} vs {pct(m['f1'])}; "
          f"recall {pct(strict['recall'])} vs {pct(m['recall'])}.", ""]
    if lo.get("most_influential"):
        s += [f"Most influential paper (largest F1 change when left out): `{lo['most_influential']}`. "
              "The row bootstrap treats rows as independent, so it is optimistic; trust the "
              "leave-one-paper-out range when the two disagree.", ""]

    s += ["### Per paper", "", table(
        ["Paper", "Type", "Core found", "Recall", "Precision", "F1", "Partial", "Model rows"],
        [[p["citekey"], p["paper_type"], f"{p['m']['core_found']}/{p['m']['core']}", pct(p["m"]["recall"]),
          pct(p["m"]["precision"]), pct(p["m"]["f1"]), pct(p["m"]["partial_credit"]), p["n_pred"]]
         for p in papers]), ""]

    s += ["### By paper type", "", table(
        ["Paper type", "Papers", "Recall", "Precision", "F1", "Partial"],
        [[t, v["papers"], pct(v["recall"]), pct(v["precision"]), pct(v["f1"]), pct(v["partial_credit"])]
         for t, v in run["by_type"].items()]), ""]

    gold = [g for p in papers for g in p["gold"]]
    groups = {"section": "Section", "role": "Structural role"}
    for field, title in groups.items():
        vals = sorted({str(g[field]) for g in gold if g["priority"] == "core"})
        rows = []
        for v in vals:
            gm = gold_only_metrics([g for g in gold if str(g[field]) == v])
            rows.append([v, f"{gm['core_found']}/{gm['core']}", pct(gm["recall"]), pct(gm["partial_credit"])])
        s += [f"### By {title.lower()} (core rows)", "", table([title, "Found", "Recall", "Partial"], rows), ""]

    counts = error_counts(papers)
    s += ["### Error taxonomy", ""]
    s += [table(["Error", "Count"], [[ERROR_LABELS.get(k, k), v] for k, v in counts.items()]) if counts
          else "No errors.", ""]
    border = [g for g in gold if g["found"] and g["borderline"]]
    if border:
        s += ["### Borderline matches (please check by eye)", "",
              f"Matched, but the weakest name score is below {run['settings']['name_min']} + "
              f"{run['settings']['band']}: a too-loose threshold would inflate the score here.", "",
              table(["Paper", "Gold", "Gold relationship", "Model relationship", "Weakest name score"],
                    [[g["citekey"], g["gold_id"], g["gold_text"], g["pred_text"], g["min_name"]] for g in border]), ""]
    missed = [g for g in gold if g["priority"] == "core" and not g["found"]]
    if missed:
        s += ["### Missed core rows", "", table(
            ["Paper", "Gold", "Relationship", "Why (taxonomy)"],
            [[g["citekey"], g["gold_id"], g["gold_text"], ", ".join(g["errors"])] for g in missed]), ""]
    return "\n".join(s)


def compare_section(label_a: str, label_b: str, cmp: dict) -> str:
    s = [f"## Comparison `{label_a}` (A) → `{label_b}` (B)", "",
         f"Papers in both runs: {', '.join(cmp['papers']) or '-'}. Differences are B − A, "
         "with a paired bootstrap 95% CI (same gold rows drawn for A and B).", ""]
    rows = []
    for k in METRICS_BOOT:
        d = cmp["boot"][k]
        rows.append([NAMES[k], pct(cmp["a"][k]), pct(cmp["b"][k]), pp(d["diff"]),
                     "-" if d["lo"] is None else f"{100 * d['lo']:+.1f} … {100 * d['hi']:+.1f}",
                     "-" if d["p_better"] is None else f"{100 * d['p_better']:.0f}%", verdict(d)])
    s += [table(["Metric", "A", "B", "B − A", "95% CI", "P(B > A)", "Verdict"], rows), ""]
    t = cmp["tests"]
    s += ["McNemar exact test on core rows (discordant pairs only):", "",
          table(["Outcome", "A right, B wrong", "A wrong, B right", "p-value"],
                [["found", t["found"]["a_only"], t["found"]["b_only"], f"{t['found']['p_value']:.3f}"],
                 ["full credit", t["full"]["a_only"], t["full"]["b_only"], f"{t['full']['p_value']:.3f}"]]), ""]
    if cmp["by_type"]:
        rows = []
        for ty, v in cmp["by_type"].items():
            d = v["boot"]["f1"]
            rows.append([ty, v["papers"], pct(v["a"]["f1"]), pct(v["b"]["f1"]), pp(d["diff"]),
                         "-" if d["lo"] is None else f"{100 * d['lo']:+.1f} … {100 * d['hi']:+.1f}"])
        s += ["### Where the change happened (F1 by paper type)", "",
              table(["Paper type", "Papers", "F1 A", "F1 B", "B − A", "95% CI"], rows), ""]
    s += ["### 🔴 Regressions (A fully right, B not)", ""]
    s += [_diff_table(cmp["regressions"]) if cmp["regressions"] else "None.", ""]
    s += ["### 🟢 Fixes (A not fully right, B fully right)", ""]
    s += [_diff_table(cmp["fixes"]) if cmp["fixes"] else "None.", ""]
    return "\n".join(s)


def _diff_table(items: List[Dict]) -> str:
    return table(["Paper", "Gold", "Gold relationship", "A", "B"],
                 [[it["a"]["citekey"], it["a"]["gold_id"], it["a"]["gold_text"],
                   _state(it["a"]), _state(it["b"])] for it in items])


def _state(g: dict) -> str:
    if g["full"]:
        return "right"
    if not g["found"]:
        return "missed (" + ", ".join(g["errors"]) + ")" if g["errors"] else "missed"
    return ", ".join(g["errors"]) or "partly right"
