"""Load and check config/effect_patterns.yaml (rules of core/effect_classifier_v2.py).

The rules are data, not code: Hân can tune guards, patterns, weights and thresholds in the YAML
file without editing Python. load_rules() reads the file with yaml.safe_load (PyYAML; installed
with langchain-core, which is already in requirements.txt), checks that every required key is
there and that every regular expression compiles, and returns a dict with the compiled patterns
added. A wrong file stops early with RulesError and a message that names the key or the pattern,
so a typo in the YAML never fails silently.

No UI text here (core/ rule): RulesError messages are for the developer / terminal only.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RULES_PATH = ROOT / "config" / "effect_patterns.yaml"

CLASSES = ("INDIRECT", "DIRECT", "TOTAL")
REQUIRED = {
    "classifier_version": str,
    "scoring_thresholds": dict,
    "false_positive_guards": dict,
    "patterns": dict,
    "mediator_extraction": dict,
    "triad_detection": dict,
    "reconciliation": dict,
    "gap_map_conflict_policy": dict,
}
THRESHOLD_KEYS = ("min_winning_score", "min_margin_over_runner_up", "strong_quote_score", "high_confidence_score",
                  "quote_confidence_min", "quote_confidence_max", "needs_review_confidence_cutoff")
POLICY_KEYS = ("min_papers_each_side_for_true_contradiction", "treat_suppression_as_contradiction",
               "min_papers_for_status", "unreviewed_only_is_insufficient")


class RulesError(ValueError):
    """config/effect_patterns.yaml is missing a key, has a wrong type or a broken regex."""


def _compile(pattern: str, where: str) -> "re.Pattern":
    if not isinstance(pattern, str) or not pattern.strip():
        raise RulesError(f"{where}: empty or non-text pattern {pattern!r}")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise RulesError(f"{where}: regex does not compile ({exc}): {pattern}") from exc


def _compile_list(items, where: str) -> List["re.Pattern"]:
    if not isinstance(items, list) or not items:
        raise RulesError(f"{where}: expected a non-empty list of regular expressions")
    return [_compile(p, f"{where}[{i}]") for i, p in enumerate(items)]


def validate_and_compile(raw: Dict) -> Dict:
    """Check a rules dict (already parsed) and return a copy with compiled patterns:
    rules['_guards'] = {'DIRECT': [...], 'TOTAL': [...], 'INDIRECT': [...negations]},
    rules['_groups'] = {class: [(group name, weight, [compiled])]},
    rules['_mediator_patterns'] = [compiled]."""
    if not isinstance(raw, dict):
        raise RulesError("rules file must be a mapping at the top level")
    for key, typ in REQUIRED.items():
        if key not in raw:
            raise RulesError(f"missing top-level key: {key}")
        if not isinstance(raw[key], typ):
            raise RulesError(f"{key}: expected {typ.__name__}")
    rules = dict(raw)
    th = raw["scoring_thresholds"]
    for k in THRESHOLD_KEYS:
        if not isinstance(th.get(k), (int, float)):
            raise RulesError(f"scoring_thresholds.{k}: expected a number")
    if not th["quote_confidence_min"] <= th["quote_confidence_max"] <= 1:
        raise RulesError("scoring_thresholds: need quote_confidence_min <= quote_confidence_max <= 1")
    pol = raw["gap_map_conflict_policy"]
    for k in POLICY_KEYS:
        if k not in pol:
            raise RulesError(f"gap_map_conflict_policy.{k}: missing")

    g = raw["false_positive_guards"]
    neg = g.get("negate_indirect_penalty") or {}
    if not isinstance(neg.get("weight"), (int, float)):
        raise RulesError("false_positive_guards.negate_indirect_penalty.weight: expected a number")
    rules["_guards"] = {
        "DIRECT": _compile_list(g.get("ignore_for_direct"), "false_positive_guards.ignore_for_direct"),
        "TOTAL": _compile_list(g.get("ignore_for_total"), "false_positive_guards.ignore_for_total"),
        "INDIRECT": _compile_list(neg.get("patterns"), "false_positive_guards.negate_indirect_penalty.patterns"),
    }
    dual = g.get("dual_mention_flag") or {}
    rules["_dual"] = {"enabled": bool(dual.get("enabled", True)),
                      "penalty": float(dual.get("confidence_penalty", 0.25))}

    groups: Dict[str, list] = {}
    for cls in CLASSES:
        spec = raw["patterns"].get(cls)
        if not isinstance(spec, dict) or not spec:
            raise RulesError(f"patterns.{cls}: missing or empty")
        groups[cls] = []
        for name, grp in spec.items():
            where = f"patterns.{cls}.{name}"
            if not isinstance(grp, dict) or not isinstance(grp.get("weight"), (int, float)):
                raise RulesError(f"{where}.weight: expected a number")
            groups[cls].append((name, float(grp["weight"]), _compile_list(grp.get("regex_list"), f"{where}.regex_list")))
    rules["_groups"] = groups

    med = raw["mediator_extraction"]
    rules["_mediator_patterns"] = _compile_list(med.get("patterns"), "mediator_extraction.patterns")
    for i, rx in enumerate(rules["_mediator_patterns"]):
        if "mediator" not in rx.groupindex:
            raise RulesError(f"mediator_extraction.patterns[{i}]: needs a (?P<mediator>...) group")
    return rules


def load_rules(path: Optional[str] = None) -> Dict:
    """Read, check and compile the rules file (default config/effect_patterns.yaml)."""
    return _load_cached(str(Path(path) if path else DEFAULT_RULES_PATH))


@lru_cache(maxsize=8)
def _load_cached(path: str) -> Dict:
    try:
        import yaml
    except ImportError as exc:   # pragma: no cover - PyYAML comes with langchain-core
        raise RulesError("PyYAML is not installed: run  pip install pyyaml") from exc
    p = Path(path)
    if not p.exists():
        raise RulesError(f"rules file not found: {p}")
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RulesError(f"{p.name} is not valid YAML: {exc}") from exc
    return validate_and_compile(raw)


def clear_cache() -> None:
    """Forget loaded rules (call after editing the YAML file in a running app)."""
    _load_cached.cache_clear()
