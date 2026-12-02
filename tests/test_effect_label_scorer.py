"""Tests for eval/score_effect_classifier.py with self-contained fake labels (no database)."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import score_effect_classifier as sc  # noqa: E402


def lab(ck, row, expected, quote, role="direct", mediator=None):
    return {"citekey": ck, "row_no": row, "expected": expected,
            "row": {"iv": "X", "dv": "Y", "mediator": mediator, "structural_role": role,
                    "functional_form": "linear_positive", "page": 3, "quote": quote}}


LABELS = [
    lab("A", 1, "DIRECT", "The direct effect of X on Y was positive."),
    lab("A", 2, "INDIRECT", "The indirect effect via M was positive.", "mediation", "M (scale)"),
    lab("B", 1, "TOTAL", "The total effect was significant."),
    lab("C", 1, "UNSPECIFIED", "X increased Y."),
    lab("D", 1, "DIRECT", "X increased Y."),          # deliberately wrong key: classifier says UNSPECIFIED
]


def test_score_counts_and_misses(tmp_path):
    path = tmp_path / "labels.json"
    path.write_text(json.dumps({"labels": LABELS}), encoding="utf-8")
    labels = sc.load_labels(str(path))
    result = sc.score(labels, sc.rows_for(labels, None))
    assert (result["n"], result["correct"], result["accuracy"]) == (5, 4, 0.8)
    assert not result["meets_target"]
    assert result["misses"] == [{"citekey": "D", "row_no": 1, "expected": "DIRECT", "predicted": "UNSPECIFIED",
                                 "reason_code": "plain_effect", "cues": [], "quote": "X increased Y."}]
    assert result["per_class"]["DIRECT"] == {"precision": 1.0, "recall": 0.5, "n": 2}
    out = tmp_path / "out.json"
    assert sc.main([str(path), "--json", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["accuracy"] == 0.8


def test_template_is_valid_and_bad_labels_rejected(tmp_path):
    labels = sc.load_labels(str(ROOT / "eval" / "effect_labels" / "labels_template.json"))
    assert len(labels) == 2
    with pytest.raises(ValueError):
        sc.rows_for(labels, None)                     # a label without "row" needs --db
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"labels": [{"citekey": "A", "row_no": 1, "expected": "CAUSAL"}]}), encoding="utf-8")
    with pytest.raises(ValueError):
        sc.load_labels(str(bad))
