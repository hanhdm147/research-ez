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


# ------------------------------------------------------------------ dual role [M->O] (FB-58, 2026-12-04)
# A construct that is predicted AND predicts something was always read as a mediator, so outcomes
# such as intention, satisfaction or attitude were missed (thesis Table 2.1: 18 of 26 consequences).
# Tier 1 = conative / behavioural outcomes: always an outcome, even with outgoing edges.
# Tier 2 = evaluative states: outcome AND mediator ([M->O]) when every outgoing edge goes to a
#          Tier-1 outcome and the construct has an upstream mediator or >= 2 antecedents.
# Tier 3 = everything else: the old rule (both directions -> mediator).
# CAVEAT: these word lists were derived from Table 2.1 itself, so the recall gain measured on that
# table is optimistic (eval/compare_table_2_1.py prints this warning with its results).
TIER1_RE = re.compile(
    r"\b(intentions?|intend\w*|continuance|continu\w+ (use|usage|intention)|willingness|willing|"
    r"(use|usage|purchase|adoption|actual|travel|booking)? ?behaviou?rs?|word[- ]of[- ]mouth|e?wom|"
    r"recommend(s|ing)? (to )?others|loyalty|brand love|actual use|actual usage|use behaviou?r)\b", re.IGNORECASE)
TIER1_NOT_RE = re.compile(r"\b(behaviou?ral control|perceived behaviou?ral|behaviou?ral beliefs?|"
                          r"organizational citizenship)\b", re.IGNORECASE)
TIER2_RE = re.compile(r"\b(attitudes?|satisfaction|satisfied|perceived value|customer value|expected value)\b",
                      re.IGNORECASE)
MO_TAG = "[M→O]"


def tier_of(name: Optional[str]) -> int:
    """1 conative / behavioural outcome, 2 evaluative state (attitude, satisfaction, perceived value),
    3 anything else."""
    text = str(name or "")
    if TIER1_RE.search(text) and not TIER1_NOT_RE.search(text):
        return 1
    if TIER2_RE.search(text):
        return 2
    return 3


def assign_roles(edges: Iterable, mediators: Iterable[str] = (), moderators: Iterable[str] = (),
                 overrides: Optional[Dict[str, str]] = None) -> Dict[str, set]:
    """Roles of the constructs of ONE paper (or one library) from its X -> Y edges.

    edges: (x, y) pairs (direct tests, and the legs of mediation rows); mediators: names given as
    mediator of a row; moderators: moderator names; overrides: {name (any case): role} chosen by the
    user (antecedent / mediator / moderator / outcome / mediator_outcome).
    Returns {"antecedents", "mediators", "moderators", "outcomes", "dual"} (sets of names); a dual
    ([M->O]) construct is in outcomes AND mediators, and listed in "dual"."""
    edges = [(x, y) for x, y in edges if x and y]
    xs, ys = {x for x, _ in edges}, {y for _, y in edges}
    med_named = {m for m in mediators if m}
    mods = {m for m in moderators if m}
    base_med = med_named | (xs & ys)
    out_of: Dict[str, set] = {}
    into: Dict[str, set] = {}
    for x, y in edges:
        out_of.setdefault(x, set()).add(y)
        into.setdefault(y, set()).add(x)
    ante, med, outc, dual = set(), set(), set(), set()
    for name in xs | ys | med_named:
        tier = tier_of(name)
        if name in base_med and tier == 1:
            outc.add(name)                                   # Tier 1: always an outcome
        elif name in base_med and tier == 2 and out_of.get(name) \
                and all(tier_of(y) == 1 for y in out_of[name]) \
                and (any(u in base_med for u in into.get(name, ())) or len(into.get(name, ())) >= 2):
            outc.add(name)
            med.add(name)
            dual.add(name)
        elif name in base_med:
            med.add(name)
        elif name in ys:
            outc.add(name)
        else:
            ante.add(name)
    for name, role in {k.lower(): v for k, v in (overrides or {}).items() if v}.items():
        hits = [n for n in ante | med | outc | mods if n.lower() == name]
        if role == "trait":                  # a trait is never an outcome: it stays a cause / moderator
            for n in hits:                   # never an outcome or a mediator state
                for group in (outc, med, dual):
                    group.discard(n)
                if n not in mods:
                    ante.add(n)
            continue
        for n in hits:
            for group in (ante, med, outc, dual, mods):
                group.discard(n)
            {"antecedent": ante, "mediator": med, "moderator": mods, "outcome": outc}.get(role, set()).add(n)
            if role == "mediator_outcome":
                med.add(n)
                outc.add(n)
                dual.add(n)
    return {"antecedents": ante, "mediators": med, "moderators": mods, "outcomes": outc, "dual": dual}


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
    if c["y"] and tier_of(name) == 1:                # FB-58: a conative outcome stays an outcome
        return "outcome"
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


# ------------------------------------------------------------------ redesign step 6 (FB-12): role table
def library_roles(tests: List[Dict], overrides: Optional[Dict[str, str]] = None) -> List[Dict]:
    """One row per construct of the library for the role editor: name, automatic role (the
    three-tier [M->O] rule over the whole library, a trait word wins), the user's role if any, the
    role in use, the number of papers, and the cross-theory alias partner when one is known.
    Never merges anything: an alias is only reported."""
    overrides = {k.lower(): v for k, v in (overrides or {}).items() if v}
    edges, meds, mods, papers, canon = [], set(), set(), {}, {}

    def c(name):                     # case variants ('Perceived usefulness' / 'Perceived Usefulness') = one row
        return canon.setdefault(" ".join(str(name).split()).lower(), " ".join(str(name).split())) if name else name

    for t in tests:
        x, y, m = c(t["x"]), c(t["y"]), c(t.get("mediator"))
        edges.append((x, y))
        if m:
            meds.add(m)
            edges += [(x, m), (m, y)]
        mods.update(c(w) for w in t.get("moderators") or [])
        for n in [x, y, m, *(c(w) for w in t.get("moderators") or [])]:
            if n:
                papers.setdefault(n, set()).add(t.get("citekey"))
    auto = assign_roles(edges, meds, mods)
    names = sorted(papers, key=lambda n: (-len(papers[n]), n.lower()))
    present = {_n(n): n for n in names}
    rows = []
    for n in names:
        if is_trait(n):
            a = "trait"
        elif n in auto["dual"]:
            a = "mediator_outcome"
        elif n in auto["mediators"]:
            a = "mediator"
        elif n in auto["outcomes"]:
            a = "outcome"
        elif n in auto["moderators"] and n not in auto["antecedents"]:
            a = "moderator"
        else:
            a = "antecedent"
        partner = alias_of(n)
        rows.append({"name": n, "auto": a, "user": overrides.get(n.lower()),
                     "role": overrides.get(n.lower()) or a, "n_papers": len(papers[n]),
                     "alias": partner, "alias_in_library": bool(partner and _n(partner) in present),
                     "alias_partner_name": present.get(_n(partner)) if partner else None})
    return rows


def alias_links(names: Iterable[str]) -> List[tuple]:
    """Cross-theory pairs (a, b) that are BOTH in `names` (e.g. Effort Expectancy and Perceived
    Ease of Use). Shown as badges; never merged."""
    names = list(dict.fromkeys(n for n in names if n))
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if _n(a) != _n(b) and alias_of(a) and _n(alias_of(a)) == _n(b):
                out.append((a, b))
    return out


def family_alias_notes(families: Optional[Dict[str, Dict]]) -> Dict[str, List[tuple]]:
    """{family: [(construct a, construct b)]} for families that group a cross-theory pair: a
    family-level count of such a family rests on an alias link, so the map shows a badge."""
    members: Dict[str, List[str]] = {}
    for construct, f in (families or {}).items():
        members.setdefault(f["family"], []).append(construct)
    out = {}
    for fam, names in members.items():
        links = alias_links([n.title() for n in names])
        if links:
            out[fam] = links
    return out
