"""Compare the effect-type classifiers v1 (core/effect_classifier.py) and v2
(core/effect_classifier_v2.py + config/effect_patterns.yaml) on the same hand-labelled rows.

Uses the label file of eval/score_effect_classifier.py (eval/effect_labels/labels.json, written by
the user; see eval/effect_labels/README.md). Prints the accuracy of both versions, the rows that
one version gets right and the other wrong, and how many rows each sends to review.

Target: v2 accuracy >= 0.90 and not below v1. Run it after every edit of config/effect_patterns.yaml.

Run (Windows PowerShell, from the project folder with .venv active):
    python eval/compare_effect_classifiers.py eval/effect_labels/labels.json --db research_gap.db
    python eval/compare_effect_classifiers.py eval/effect_labels/labels.json --rules my_rules.yaml --json cmp.json
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.effect_classifier import classify_rows  # noqa: E402
from core.effect_classifier_v2 import classify_rows_v2  # noqa: E402
from core.effect_rules import load_rules  # noqa: E402
from eval.score_effect_classifier import TARGET, load_labels, rows_for  # noqa: E402


def _acc(labels: List[Dict], pred: Dict) -> Dict:
    found = [lab for lab in labels if (lab["citekey"], lab["row_no"]) in pred]
    correct = sum(pred[(lab["citekey"], lab["row_no"])]["effect_type"] == lab["expected"] for lab in found)
    n_review = sum(bool(pred[(lab["citekey"], lab["row_no"])].get("needs_review")) for lab in found)
    return {"n": len(found), "correct": correct, "accuracy": round(correct / len(found), 3) if found else None,
            "needs_review": n_review}


def compare(labels: List[Dict], rows: List[Dict], rules_path: Optional[str] = None) -> Dict:
    """{v1, v2 (n, correct, accuracy, needs_review), rules_version, v2_meets_target, not_worse,
    fixed [...], broken [...], still_wrong [...]}."""
    rules = load_rules(rules_path)
    p1 = {(p["citekey"], p["row_no"]): p for p in classify_rows(rows)}
    p2 = {(p["citekey"], p["row_no"]): p for p in classify_rows_v2(rows, rules)}
    fixed, broken, still = [], [], []
    for lab in labels:
        k = (lab["citekey"], lab["row_no"])
        if k not in p1 or k not in p2:
            continue
        a, b = p1[k]["effect_type"], p2[k]["effect_type"]
        item = {"citekey": k[0], "row_no": k[1], "expected": lab["expected"], "v1": a, "v2": b,
                "v2_reason": p2[k]["reason_code"], "v2_decision": p2[k]["decision"], "quote": p2[k].get("quote")}
        if a != lab["expected"] and b == lab["expected"]:
            fixed.append(item)
        elif a == lab["expected"] and b != lab["expected"]:
            broken.append(item)
        elif b != lab["expected"]:
            still.append(item)
    r1, r2 = _acc(labels, p1), _acc(labels, p2)
    return {"v1": r1, "v2": r2, "rules_version": rules["classifier_version"], "target": TARGET,
            "v2_meets_target": bool(r2["accuracy"] is not None and r2["accuracy"] >= TARGET),
            "not_worse": (r2["correct"] >= r1["correct"]), "fixed": fixed, "broken": broken, "still_wrong": still}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("labels")
    ap.add_argument("--db", help="main database (read-only), for labels without 'row'")
    ap.add_argument("--rules", help="rules file (default config/effect_patterns.yaml)")
    ap.add_argument("--json", help="write the full result to this file")
    args = ap.parse_args(argv)
    labels = load_labels(args.labels)
    res = compare(labels, rows_for(labels, args.db), args.rules)
    for v in ("v1", "v2"):
        r = res[v]
        print(f"{v}: {r['correct']}/{r['n']} correct, accuracy {r['accuracy']}, needs_review {r['needs_review']}")
    print(f"rules {res['rules_version']}: v2 {'meets' if res['v2_meets_target'] else 'is BELOW'} target {TARGET}; "
          f"{'not worse than v1' if res['not_worse'] else 'WORSE than v1'}")
    for name in ("fixed", "broken", "still_wrong"):
        for m in res[name]:
            print(f"  {name.upper():<11} {m['citekey']} row {m['row_no']}: expected {m['expected']}, "
                  f"v1 {m['v1']}, v2 {m['v2']} ({m['v2_reason']})")
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
