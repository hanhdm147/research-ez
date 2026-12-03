"""Deterministic self-check of one extraction (prompt v5). No LLM, no UI text.

The AI writes the paper's hypothesis list (blueprint) BEFORE the result rows. This module compares
the two and cleans what Python can decide on its own:

  label_fixed       a row label that is not in the blueprint (or names another test there), while
                    exactly one unused blueprint hypothesis has the same role, X, Y (and
                    moderator / mediator): the row takes
                    the paper's label (stops "H8a / H10a" drift when the paper says H7a / H8a);
  target_filled     a moderation row without target_hypothesis gets it from its blueprint entry,
                    or from the labelled direct row with the same X -> Y;
  duplicate_dropped an unlabelled ("NA") main direct row that repeats the X -> Y of a labelled
                    direct row of the same study and conditions (e.g. a ranking of predictors
                    written as extra rows) is removed;
  omnibus_quote     the same quote on rows about different tests: quote_type = "omnibus_summary";
  missing_label     blueprint hypotheses that no row reports (flag only);
  categorical_fixed (v5.1) a moderation row whose moderator is a set of groups (generation, country,
                    gender, customer type, multi-group analysis) but carries a linear sign: the sign
                    becomes "group_difference" (a group comparison has no direction of its own);
  mediation_label_cleared (v5.1) a mediation row that carries the label of a direct hypothesis
                    (the same label is on a direct row or a direct blueprint entry) gets "NA";
  parse_dropped     (v5.1) answer rows the parser could not read (count only, FB-11: never silent).

Every change is listed in the returned checks (code + numbers + labels), saved with the extraction.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from core.schema import PaperExtraction, TestedRelationship

NAME_MATCH = 85
_NA = {"", "NA", "N/A", "NONE"}

# Words that mark a moderator made of groups (multi-group analysis), not a continuous score.
CATEGORICAL_WORDS = re.compile(
    r"\b(generation|gen ?[xyz]|millennial|country|countries|nation|national|culture|cultural|"
    r"individualis\w*|collectivis\w*|gender|sex|male|female|customer type|user type|users? vs|"
    r"group|groups|multi-?group|mga|segment|cohort|region|vs\.?|versus|type of)\b", re.IGNORECASE)


def is_categorical(moderator: Optional[str]) -> bool:
    """True when the moderator names groups (e.g. 'Generation (Gen Z vs. Gen X)', 'Country')."""
    return bool(moderator and CATEGORICAL_WORDS.search(moderator))


def _name(text: Optional[str]) -> str:
    """'Personal innovativeness (5-point Likert)' -> 'personal innovativeness'."""
    t = re.sub(r"\s*\([^()]*\)\s*$", "", (text or "").strip()).strip() or (text or "")
    return " ".join(t.lower().split())


def same_name(a: Optional[str], b: Optional[str]) -> bool:
    a, b = _name(a), _name(b)
    if not a and not b:
        return True
    if not a or not b:
        return False
    return a == b or fuzz.token_set_ratio(a, b) >= NAME_MATCH


def _label(text: Optional[str]) -> str:
    t = (text or "").strip()
    return "" if t.upper() in _NA else t


def _same_test(row: TestedRelationship, plan) -> bool:
    if row.structural_role != plan.structural_role:
        return False
    if not (same_name(row.iv, plan.iv) and same_name(row.dv, plan.dv)):
        return False
    if row.structural_role == "moderation":
        return same_name(row.moderator, plan.moderator)
    if row.structural_role == "mediation":
        return same_name(row.mediator, plan.mediator)
    return True


def self_check(result: PaperExtraction, parse_dropped: int = 0) -> Tuple[PaperExtraction, List[Dict]]:
    """(cleaned extraction, checks). Works on a copy; an extraction without a blueprint is only
    checked for duplicates and shared quotes."""
    rows = [r.model_copy() for r in result.tested_relationships]
    plan = list(result.hypotheses or [])
    plan_labels = {_label(h.hypothesis_id).lower(): h for h in plan if _label(h.hypothesis_id)}
    checks: List[Dict] = []
    if parse_dropped:
        checks.append({"code": "parse_dropped", "n": parse_dropped})

    # 0. (v5.1) a mediation row must not carry the label of a direct hypothesis
    direct_labels = {_label(r.hypothesis_id).lower() for r in rows
                     if r.structural_role == "direct" and _label(r.hypothesis_id)}
    direct_labels |= {k for k, h in plan_labels.items() if h.structural_role == "direct"}
    cleared = []
    for r in rows:
        lab = _label(r.hypothesis_id)
        if r.structural_role == "mediation" and lab and lab.lower() in direct_labels:
            h = plan_labels.get(lab.lower())
            if h is not None and h.structural_role == "mediation":
                continue  # the blueprint itself calls it a mediation: keep
            cleared.append(lab)
            r.hypothesis_id = "NA"
    if cleared:
        checks.append({"code": "mediation_label_cleared", "n": len(cleared), "labels": cleared})

    # 0b. (v5.1) categorical moderators never carry a linear sign
    cat = []
    for r in rows:
        if (r.structural_role == "moderation" and r.functional_form in ("linear_positive", "linear_negative")
                and is_categorical(r.moderator)):
            cat.append(f"{r.hypothesis_id}: {_name(r.moderator)}")
            r.functional_form = "group_difference"
    if cat:
        checks.append({"code": "categorical_fixed", "n": len(cat), "rows": cat})

    # 1. labels: a row label that is not in the blueprint -> the one matching unused blueprint label
    #    (also a label that IS in the blueprint but names another test there)
    def correct(r: TestedRelationship) -> bool:
        h = plan_labels.get(_label(r.hypothesis_id).lower())
        return h is not None and _same_test(r, h)

    used = {_label(r.hypothesis_id).lower() for r in rows if correct(r)}
    fixed = []
    for r in rows:
        lab = _label(r.hypothesis_id)
        if not plan_labels or correct(r):
            continue
        cands = [h for key, h in plan_labels.items() if key not in used and _same_test(r, h)]
        if len(cands) == 1:
            new = _label(cands[0].hypothesis_id)
            fixed.append(f"{lab or 'NA'}->{new}")
            r.hypothesis_id = new
            used.add(new.lower())
    if fixed:
        checks.append({"code": "label_fixed", "n": len(fixed), "labels": fixed})

    # 2. moderation rows: target_hypothesis
    direct_label = {(_name(r.iv), _name(r.dv)): _label(r.hypothesis_id) for r in rows
                    if r.structural_role == "direct" and _label(r.hypothesis_id)}
    filled = 0
    for r in rows:
        if r.structural_role != "moderation" or _label(r.target_hypothesis):
            continue
        h = plan_labels.get(_label(r.hypothesis_id).lower())
        target = _label(h.target_hypothesis) if h else ""
        if not target:
            target = next((lab for (x, y), lab in direct_label.items()
                           if same_name(x, r.iv) and same_name(y, r.dv)), "")
        if target:
            r.target_hypothesis = target
            filled += 1
    if filled:
        checks.append({"code": "target_filled", "n": filled})

    # 3. unlabelled main direct rows that repeat a labelled direct row
    labelled = [r for r in rows if r.structural_role == "direct" and _label(r.hypothesis_id)]
    kept, dropped = [], []
    for r in rows:
        if (r.structural_role == "direct" and not _label(r.hypothesis_id)
                and r.is_main_or_robustness == "main"
                and any(same_name(r.iv, o.iv) and same_name(r.dv, o.dv)
                        and _name(r.study_id) == _name(o.study_id)
                        and _name(r.conditions) == _name(o.conditions) for o in labelled)):
            dropped.append(f"{r.iv} -> {r.dv}")
            continue
        kept.append(r)
    if dropped:
        checks.append({"code": "duplicate_dropped", "n": len(dropped), "rows": dropped})
    rows = kept

    # 4. one quote used for different tests
    by_quote: Dict[str, List[TestedRelationship]] = {}
    for r in rows:
        by_quote.setdefault(" ".join(r.quote.lower().split()), []).append(r)
    omnibus = 0
    for group in by_quote.values():
        tests = {(_name(r.iv), _name(r.dv), _name(r.moderator), _name(r.mediator)) for r in group}
        if len(group) >= 2 and len(tests) >= 2:
            for r in group:
                if r.quote_type != "omnibus_summary":
                    r.quote_type = "omnibus_summary"
                    omnibus += 1
    if omnibus:
        checks.append({"code": "omnibus_quote", "n": omnibus,
                       "no_table": sum(1 for r in rows if r.quote_type == "omnibus_summary" and not r.table_ref)})

    # 5. blueprint hypotheses without a row
    reported = {_label(r.hypothesis_id).lower() for r in rows}
    missing = [_label(h.hypothesis_id) for key, h in plan_labels.items() if key not in reported]
    if missing:
        checks.append({"code": "missing_label", "n": len(missing), "labels": missing})

    return result.model_copy(update={"tested_relationships": rows}), checks


def summary(checks: List[Dict]) -> Dict[str, int]:
    """Numbers for the progress event: fixed, dropped, flagged."""
    n = {c["code"]: c.get("n", 0) for c in checks}
    omnibus = next((c for c in checks if c["code"] == "omnibus_quote"), {})
    # a summary sentence is only a problem when the row has no results-table reference to check
    return {"fixed": (n.get("label_fixed", 0) + n.get("target_filled", 0) + n.get("categorical_fixed", 0)
                      + n.get("mediation_label_cleared", 0)),
            "dropped": n.get("duplicate_dropped", 0) + n.get("parse_dropped", 0),
            "flagged": omnibus.get("no_table", 0) + n.get("missing_label", 0)}
