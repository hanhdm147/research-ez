"""Construct roles, outcome kinds and cross-theory aliases (FB-12, A2). No LLM, no UI text.

Three problems of the 8-paper run (external review, 2026-12-03):
  1. "Behavioral Intention" merged use, purchase and recommendation intention, which made a fake
     replication of Trust -> BI. split_outcome() keeps the kind of intention in the construct name.
  2. Traits (innovativeness, risk aversion, personality) were proposed as outcomes of gaps.
     role_of() gives every construct ONE role from the library rows (antecedent, mediator, outcome,
     moderator) and a trait word always wins, so a trait is never an outcome.
  3. Effort expectancy (UTAUT) was merged with perceived ease of use (TAM) without a mark, which
     produced a fake conflict. CROSS_THEORY_ALIASES lists such pairs: they stay two constructs and
     may share a FAMILY (one `family` column, Hân's "keep it simple" decision); every place that
     compares them shows the alias badge, and the conflict rule (core/gaps.py) does not fire across it.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Dict, Iterable, List, Optional

ROLES = ("trait", "antecedent", "mediator", "moderator", "outcome")

TRAIT_RE = re.compile(
    r"\b(innovativeness|personality|openness|conscientiousness|extraversion|extroversion|agreeableness|"
    r"neuroticism|risk aversion|risk-aversion|technology anxiety|technophobia|need for cognition|"
    r"generation|gender|age|culture|cultural|nationality|income|education|personal innovativeness|"
    r"self-efficacy|locus of control|tech(nology)? readiness|optimism|insecurity|discomfort)\b",
    re.IGNORECASE)

GENERIC_INTENTION = {"behavioral intention", "behavioural intention", "behavioral intentions",
                     "behavioural intentions", "intention", "intentions", "usage intention",
                     "use intention", "intention to use", "adoption intention", "behavioural intention to use",
                     "behavioral intention to use", "intention to adopt"}

OUTCOME_KINDS = (  # (pattern on the RAW name, specific construct)
    (re.compile(r"\b(purchas|buy|booking|book)\w*", re.I), "Purchase Intention"),
    (re.compile(r"\b(recommend\w*|word[- ]of[- ]mouth|e?wom)\b", re.I), "Recommendation Intention"),
    (re.compile(r"\b(continu\w*|reuse|re-use)\b", re.I), "Continuance Intention"),
    (re.compile(r"\b(revisit|return)\w*", re.I), "Revisit Intention"),
    (re.compile(r"\b(actual use|use behaviou?r|usage behaviou?r|actual usage)\b", re.I), "Use Behavior"),
)

# Same idea in two theories: never a silent merge (UTAUT / UTAUT2 vs TAM / TPB / DOI).
CROSS_THEORY_ALIASES = [
    ("effort expectancy", "perceived ease of use"),
    ("performance expectancy", "perceived usefulness"),
    ("social influence", "subjective norm"),
    ("facilitating conditions", "perceived behavioral control"),
    ("hedonic motivation", "perceived enjoyment"),
    ("complexity", "perceived ease of use"),
    ("relative advantage", "perceived usefulness"),
]


def _n(text: Optional[str]) -> str:
    return " ".join(re.sub(r"\([^)]*\)", " ", str(text or "")).lower().replace("behaviour", "behavior").split())


def cross_theory_partner(a: Optional[str], b: Optional[str]) -> bool:
    """True when a and b are the same idea named by two theories (e.g. effort expectancy and
    perceived ease of use)."""
    x, y = _n(a), _n(b)
    for p, q in CROSS_THEORY_ALIASES:
        if (p in x and q in y) or (q in x and p in y):
            return True
    return False


def alias_of(name: Optional[str]) -> Optional[str]:
    """The known cross-theory partner of a construct name, or None."""
    x = _n(name)
    for p, q in CROSS_THEORY_ALIASES:
        if x == p:
            return q.title()
        if x == q:
            return p.title()
    return None


def is_trait(name: Optional[str]) -> bool:
    return bool(name and TRAIT_RE.search(str(name)))


def split_outcome(raw_name: Optional[str], construct: Optional[str]) -> Optional[str]:
    """Keep the kind of intention: a generic construct ('Behavioral Intention') for a raw name that
    is about purchase / recommendation / continuance / revisit / actual use becomes that specific
    construct. Any other construct is returned unchanged."""
    if not construct:
        return construct
    if _n(construct) not in GENERIC_INTENTION:
        return construct
    for pat, specific in OUTCOME_KINDS:
        if pat.search(raw_name or ""):
            return specific
    return construct


def native_construct(raw_name: Optional[str], construct: Optional[str]) -> Optional[str]:
    """A raw name that IS one side of a cross-theory pair keeps its own construct: 'Effort
    expectancy' suggested as 'Perceived Ease of Use' stays 'Effort Expectancy'."""
    if construct and cross_theory_partner(raw_name, construct) and alias_of(_n(raw_name)):
        return _n(raw_name).title()
    return construct


def role_counts(tests: Iterable[Dict]) -> Dict[str, Counter]:
    """{construct: Counter(x=, y=, mediator=, moderator=)} from construct-level tests."""
    out: Dict[str, Counter] = {}
    for t in tests:
        out.setdefault(t["x"], Counter())["x"] += 1
        out.setdefault(t["y"], Counter())["y"] += 1
        if t.get("mediator"):
            out.setdefault(t["mediator"], Counter())["mediator"] += 1
        for m in t.get("moderators") or []:
            out.setdefault(m, Counter())["moderator"] += 1
    return out


def role_of(name: str, counts: Optional[Counter] = None, override: Optional[str] = None) -> str:
    """One role per construct. A role saved by the user wins; then a trait word; then the
    library rows: only a cause -> antecedent, only an effect -> outcome, both or named as a
    mediator -> mediator, only a moderator -> moderator."""
    if override in ROLES:
        return override
    if is_trait(name):
        return "trait"
    c = counts or Counter()
    if c["mediator"] or (c["x"] and c["y"]):
        return "mediator"
    if c["y"]:
        return "outcome"
    if c["x"]:
        return "antecedent"
    if c["moderator"]:
        return "moderator"
    return "antecedent"


def construct_roles(tests: List[Dict], overrides: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """{construct: role} for every construct of the tests."""
    overrides = {k.lower(): v for k, v in (overrides or {}).items() if v}
    counts = role_counts(tests)
    return {name: role_of(name, c, overrides.get(name.lower())) for name, c in counts.items()}
