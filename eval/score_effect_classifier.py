"""Score the effect-type classifier (core/effect_classifier.py) against hand-labelled rows.

Target from the plan: >= 90% accuracy on ~30 labelled quotes from the loaded papers, before any
manual override. The label file is written by the user (see eval/effect_labels/README.md):

  {"labels": [
     {"citekey": "Knight_2026", "row_no": 3, "expected": "DIRECT", "note": "Table 4, c'"},
     {"citekey": "Toy_2024", "row_no": 1, "expected": "INDIRECT",
      "row": {"iv": "...", "dv": "...", "mediator": "...", "structural_role": "mediation",
              "quote": "...", "page": 7}}
  ]}

A label either points at a relationship of the main database (citekey + row_no, read-only) or
carries its own "row" (self-contained, used by the tests). Every row of a labelled paper is
classified together, so the paper structure (mediation context) is the same as in the app.
expected: DIRECT | INDIRECT | TOTAL | UNSPECIFIED | MODERATION.

Run (Windows PowerShell, from the project folder with .venv active):
    python eval/score_effect_classifier.py eval/effect_labels/labels.json
    python eval/score_effect_classifier.py eval/effect_labels/labels.json --db research_gap.db --json out.json
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.effect_classifier import CLASSIFIER_VERSION, EFFECT_TYPES, classify_rows  # noqa: E402

TARGET = 0.90


def load_labels(path: str) -> List[Dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    labels = data["labels"] if isinstance(data, dict) else data
    for i, lab in enumerate(labels):
        exp = (lab.get("expected") or "").upper()
        if exp not in EFFECT_TYPES:
            raise ValueError(f"label {i}: expected must be one of {EFFECT_TYPES}, got {lab.get('expected')!r}")
        if not lab.get("citekey") or lab.get("row_no") is None:
            raise ValueError(f"label {i}: citekey and row_no are required")
        lab["expected"] = exp
    return labels


def rows_for(labels: List[Dict], main_db_path: Optional[str]) -> List[Dict]:
    """Every row of each labelled paper: self-contained rows + (with a DB) the DB rows."""
    rows: Dict[tuple, Dict] = {}
    for lab in labels:
        if lab.get("row"):
            rows[(lab["citekey"], lab["row_no"])] = {**lab["row"], "citekey": lab["citekey"], "row_no": lab["row_no"]}
    need_db = sorted({lab["citekey"] for lab in labels if not lab.get("row")})
    if need_db:
        if not main_db_path:
            raise ValueError("labels without 'row' need --db (main database, opened read-only)")
        from core.effect_store import read_relationships
        for r in read_relationships(main_db_path, citekeys=need_db):
            rows.setdefault((r["citekey"], r["row_no"]), r)
    return list(rows.values())


def score(labels: List[Dict], rows: List[Dict]) -> Dict:
    """{n, correct, accuracy, meets_target, per_class {type: precision, recall, n}, confusion,
    misses [...], missing [...]} (missing = labels whose row was not found)."""
    pred = {(p["citekey"], p["row_no"]): p for p in classify_rows(rows)}
    confusion: Dict[str, Counter] = defaultdict(Counter)
    misses, missing = [], []
    for lab in labels:
        p = pred.get((lab["citekey"], lab["row_no"]))
        if p is None:
            missing.append({"citekey": lab["citekey"], "row_no": lab["row_no"]})
            continue
        confusion[lab["expected"]][p["effect_type"]] += 1
        if p["effect_type"] != lab["expected"]:
            misses.append({"citekey": lab["citekey"], "row_no": lab["row_no"], "expected": lab["expected"],
                           "predicted": p["effect_type"], "reason_code": p["reason_code"], "cues": p["cues"],
                           "quote": p.get("quote")})
    n = sum(sum(c.values()) for c in confusion.values())
    correct = sum(confusion[t][t] for t in confusion)
    per_class = {}
    for t in EFFECT_TYPES:
        tp = confusion[t][t]
        pred_n = sum(confusion[e][t] for e in confusion)
        true_n = sum(confusion[t].values())
        if pred_n or true_n:
            per_class[t] = {"precision": round(tp / pred_n, 3) if pred_n else None,
                            "recall": round(tp / true_n, 3) if true_n else None, "n": true_n}
    acc = correct / n if n else None
    return {"classifier_version": CLASSIFIER_VERSION, "n": n, "correct": correct,
            "accuracy": round(acc, 3) if acc is not None else None,
            "meets_target": bool(acc is not None and acc >= TARGET), "target": TARGET, "per_class": per_class,
            "confusion": {e: dict(c) for e, c in confusion.items()}, "misses": misses, "missing": missing}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("labels")
    ap.add_argument("--db", help="main database (read-only), for labels without 'row'")
    ap.add_argument("--json", help="write the full result to this file")
    args = ap.parse_args(argv)
    labels = load_labels(args.labels)
    result = score(labels, rows_for(labels, args.db))
    print(f"classifier {result['classifier_version']}: {result['correct']}/{result['n']} correct, "
          f"accuracy {result['accuracy']} (target {TARGET}) -> {'OK' if result['meets_target'] else 'BELOW TARGET'}")
    for t, m in result["per_class"].items():
        print(f"  {t:<12} n={m['n']:<3} precision={m['precision']} recall={m['recall']}")
    for m in result["misses"]:
        print(f"  MISS {m['citekey']} row {m['row_no']}: expected {m['expected']}, got {m['predicted']} "
              f"({m['reason_code']})")
    for m in result["missing"]:
        print(f"  NOT FOUND {m['citekey']} row {m['row_no']}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
