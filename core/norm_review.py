"""Logic of the Normalize screen (no UI text: reasons are codes that ui/v2/i18n.py translates).

active_variables(): the variables used by APPROVED relationships (the same set the classic
  Normalize tab shows), each joined with its saved row (construct, polarity, status) if any.
classify(v, dictionary): which basket an AI suggestion goes to.
  Basket "A" (quick confirm) needs ALL five checks to pass:
    1. the variable has an AI suggestion (a construct);
    2. polarity is +1 (higher variable = more of the construct);
    3. the raw name has no negative or reverse word (NEGATIVE_WORDS, e.g. "limited", "lack");
    4. the construct is already in the dictionary, or its name is close to the raw name
       (rapidfuzz token_set_ratio >= NAME_MATCH);
    5. the raw name is one concept (no interaction "x" / "×", no "and" / "&" / "/").
  Otherwise basket "B" (one focus card at a time), with the codes of the checks that failed.
  "none" = no suggestion yet, "done" = confirmed.
merge_candidates(): pairs of constructs that may be synonyms (AI hint merge_into, or close
  names), minus the pairs the user kept apart (core/norm_store.py).
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from rapidfuzz import fuzz

import core.db as db
from core.normalize import collect_variables
from core.roles import cross_theory_partner, split_outcome

NEGATIVE_WORDS = (
    "lack", "limited", "limit", "low", "lower", "less", "least", "little", "no", "non", "not", "without",
    "absence", "absent", "poor", "inaccuracy", "inaccurate", "error", "errors", "risk", "risks", "cost",
    "costs", "barrier", "barriers", "difficulty", "difficult", "anxiety", "fear", "concern", "concerns",
    "distrust", "mistrust", "resistance", "aversion", "inhibitor", "threat", "loss", "unwillingness",
    "reluctance", "frustration", "overload", "uncertainty", "destruction", "negative", "fail", "failure",
)
NAME_MATCH = 80
REASONS = ("no_suggestion", "reverse", "negative_word", "new_name", "compound")
_WORD = re.compile(r"[a-z]+")
_COMPOUND = re.compile(r"\s[x×*&/]\s|\band\b|/", re.I)
MERGE_NAME_MATCH = 88


def active_variables() -> List[Dict]:
    """Variables of approved relationships with their saved normalization (status None = no row)."""
    saved = db.list_variables()
    out = []
    for v in collect_variables(db.approved_relationships()):
        row = saved.get(v["var_key"]) or {}
        out.append({**v, "construct": (row.get("construct") or "").strip(), "polarity": row.get("polarity") or 1,
                    "status": row.get("status"), "source": row.get("source"),
                    "ai_definition": row.get("ai_definition") or ""})
    return out


def negative_word(name: str) -> Optional[str]:
    """The first negative / reverse word in a variable name, or None."""
    for w in _WORD.findall((name or "").lower()):
        if w in NEGATIVE_WORDS:
            return w
    return None


def classify(v: Dict, dictionary: Iterable[str]) -> Tuple[str, List[str]]:
    """(basket, failed check codes). basket: "done", "none", "A" or "B"."""
    if v.get("status") == "confirmed":
        return "done", []
    construct = (v.get("construct") or "").strip()
    if not construct:
        return "none", ["no_suggestion"]
    reasons = []
    if int(v.get("polarity") or 1) < 0:
        reasons.append("reverse")
    if negative_word(v.get("raw_name")):
        reasons.append("negative_word")
    known = {d.lower() for d in dictionary}
    if construct.lower() not in known and fuzz.token_set_ratio(construct.lower(),
                                                               (v.get("raw_name") or "").lower()) < NAME_MATCH:
        reasons.append("new_name")
    if _COMPOUND.search(v.get("raw_name") or ""):
        reasons.append("compound")
    return ("B" if reasons else "A"), reasons


def baskets(variables: List[Dict], dictionary: Iterable[str]) -> Dict[str, List[Dict]]:
    """{"A": [...], "B": [...], "none": [...], "done": [...]}; each variable gets "reasons"."""
    names = list(dictionary)
    out = {"A": [], "B": [], "none": [], "done": []}
    for v in variables:
        basket, reasons = classify(v, names)
        out[basket].append({**v, "reasons": reasons})
    return out


def quotes_of(var_key: str, limit: int = 4) -> List[Dict]:
    """Approved relationships that use a variable (for the "view quotes" popover)."""
    out = []
    for r in db.approved_relationships():
        if any(v["var_key"] == var_key for v in collect_variables([r])):
            out.append(r)
            if len(out) >= limit:
                break
    return out


def merge_candidates(constructs: List[Dict], kept_apart: Set[Tuple[str, str]]) -> List[Dict]:
    """[{a, b, why: "ai" | "name", score}] for constructs that may be the same concept.
    a and b are construct rows of db.list_constructs() (with n_variables, examples, definition)."""
    by = {c["name"].lower(): c for c in constructs}
    seen, out = set(), []

    def add(x, y, why, score):
        key = tuple(sorted((x.lower(), y.lower())))
        if x.lower() == y.lower() or key in seen or key in kept_apart:
            return
        seen.add(key)
        # FB-12: say why a pair should usually stay apart
        if cross_theory_partner(x, y):
            why = "cross_theory"
        elif split_outcome(x, "Behavioral Intention") != split_outcome(y, "Behavioral Intention"):
            why = "outcome_kind"
        out.append({"a": by[x.lower()], "b": by[y.lower()], "why": why, "score": score})

    for c in constructs:
        target = (c.get("merge_into") or "").strip()
        if target and target.lower() in by:
            add(target, c["name"], "ai", 100)
    names = [c["name"] for c in constructs]
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            score = fuzz.token_set_ratio(x.lower(), y.lower())
            if score >= MERGE_NAME_MATCH:
                add(x, y, "name", int(score))
    out.sort(key=lambda p: (p["why"] != "ai", -p["score"]))
    return out


def in_use_constructs(variables: List[Dict]) -> Set[str]:
    return {v["construct"].lower() for v in variables if v.get("construct")}


def progress(variables: List[Dict], n_pairs: int, constructs: List[Dict]) -> Dict[str, int]:
    """Numbers of the checklist at the top of the screen."""
    used = in_use_constructs([v for v in variables if v.get("status") == "confirmed"])
    cons = [c for c in constructs if c["name"].lower() in used]
    return {"vars": len(variables), "confirmed": sum(1 for v in variables if v.get("status") == "confirmed"),
            "pairs": n_pairs, "constructs": len(cons),
            "with_family": sum(1 for c in cons if c.get("family_status") == "confirmed")}
