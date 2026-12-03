"""Step 5A: knowledge graph built from APPROVED relationships and CONFIRMED variables.

Two layers:
  - tests: one row per approved relationship whose IV and DV both have a confirmed
    construct (the detailed layer; every test keeps its paper, page and quote)
  - graph: a NetworkX DiGraph, one node per construct, one edge X -> Y that counts the tests
    of that pair by sign (the summary layer)

Signs are turned to the construct level with the polarities:
    sign(X -> Y) = sign of the finding  x  polarity(IV)  x  polarity(DV)
e.g. "technology -> picking time: negative" with picking time = Service Efficiency (-1)
becomes "technology -> Service Efficiency: positive".

Moderation rows report the sign of the INTERACTION term, not the X -> Y effect, so they are
not counted in X -> Y; their moderators are kept on the edge ("moderators tested").
Mediation rows report the INDIRECT effect X -> M -> Y, so they are not counted in X -> Y either
(since the v5 batch, FB-01); they stay in the edge's test list and in the evidence card.
An IV written as an interaction term ("Treatment × Experience") is read the same way:
X = Treatment, moderator = Experience, role = moderation.

Family level (step 3c): with families = db.family_map(), X and Y become the families of their
constructs and the sign gets one more turn: x family polarity(X) x family polarity(Y).
A construct without a confirmed family stays as itself (flagged in the test).
Gaps are computed from these counts in Python (core/gap_map.py); the AI is not involved.
"""

from typing import Dict, List, Optional, Tuple

import networkx as nx

from core.normalize import norm_text, split_interaction, split_moderator, var_key

SIGN_OF_FORM = {"linear_positive": 1, "linear_negative": -1, "not_significant": 0, "nonlinear": None,
                "group_difference": None}   # v5.1: categorical moderator, no direction of its own
SIGN_LABEL = {1: "+", -1: "-", 0: "0", None: "~"}   # ~ = nonlinear
COUNTED_ROLES = ("direct",)   # roles counted in X -> Y (FB-01: a mediation row reports the INDIRECT
                              # effect X -> M -> Y, so it no longer adds a test to the direct X -> Y edge)


def _name_index(variables: Dict[str, Dict]) -> Dict[str, set]:
    """raw name (normalised) -> {(construct, polarity)} of its confirmed variables."""
    idx: Dict[str, set] = {}
    for v in variables.values():
        if v.get("status") == "confirmed" and (v.get("construct") or "").strip():
            idx.setdefault(norm_text(v.get("raw_name")), set()).add(
                (v["construct"].strip(), -1 if v.get("polarity") == -1 else 1))
    return idx


def _construct(variables: Dict[str, Dict], name: Optional[str], measure: Optional[str],
               by_name: Optional[Dict[str, set]] = None) -> Tuple[Optional[str], int]:
    """(confirmed construct, polarity) of a raw variable, or (None, 1). Looks up name + measure
    first; with by_name, a name whose confirmed variables all share ONE construct and polarity
    is accepted whatever the measure (used for the parts of an interaction term)."""
    v = variables.get(var_key(name or "", measure))
    if v and v.get("status") == "confirmed" and (v.get("construct") or "").strip():
        return v["construct"].strip(), -1 if v.get("polarity") == -1 else 1
    if by_name is not None:
        options = by_name.get(norm_text(name)) or set()
        if len(options) == 1:
            return next(iter(options))
    return None, 1


def _provisional(variables: Dict[str, Dict], name: Optional[str], measure: Optional[str],
                 by_name: Optional[Dict[str, set]] = None) -> Tuple[Optional[str], int, bool]:
    """FB-11 (no silent dropping): (construct, polarity, provisional). A confirmed variable gives
    its construct (provisional False). Otherwise the AI-suggested construct of the variable, or the
    raw name itself, is used and the test is marked provisional, so the row still reaches the graph
    with a badge instead of vanishing."""
    c, pol = _construct(variables, name, measure, by_name)
    if c:
        return c, pol, False
    v = variables.get(var_key(name or "", measure))
    if v and (v.get("construct") or "").strip():
        return v["construct"].strip(), -1 if v.get("polarity") == -1 else 1, True
    raw = " ".join(str(name or "").split())
    if not raw:
        return None, 1, True
    # same raw name used by another variable with a suggested construct
    for other in variables.values():
        if norm_text(other.get("raw_name")) == norm_text(raw) and (other.get("construct") or "").strip():
            return other["construct"].strip(), -1 if other.get("polarity") == -1 else 1, True
    return raw[:1].upper() + raw[1:], 1, True


def _family(families: Optional[Dict[str, Dict]], construct: str) -> Tuple[str, int, bool]:
    """(node name, polarity to it, has a family)."""
    if not families:
        return construct, 1, True
    f = families.get(construct.lower())
    return (f["family"], f["polarity"], True) if f else (construct, 1, False)


def build_tests(relationships: List[Dict], variables: Dict[str, Dict],
                paper_years: Optional[Dict[str, Optional[int]]] = None,
                families: Optional[Dict[str, Dict]] = None,
                include_provisional: bool = True) -> Tuple[List[Dict], List[Dict]]:
    """Turn approved relationships into construct-level tests (family-level when `families`
    is given, see the module notes). Returns (tests, skipped).
    FB-11: with include_provisional (default) a row whose variables are not confirmed yet still
    becomes a test, using the suggested construct (or the raw name) and `provisional` = the sides
    that are not confirmed; `skipped` then lists only rows without any usable name. With
    include_provisional=False the old strict behaviour is kept (skipped rows carry a 'reason')."""
    paper_years = paper_years or {}
    by_name = _name_index(variables)
    tests, skipped = [], []
    for r in relationships:
        iv_parts = split_interaction(r.get("iv"))
        role = r.get("structural_role") or "direct"
        extra_mods = []
        if len(iv_parts) > 1:
            # the interaction term itself is not a construct: X is its first part
            x, pol_x = _construct(variables, iv_parts[0], "", by_name)
            extra_mods = iv_parts[1:]
            if role in ("direct", "mediation"):
                role = "moderation"
        else:
            x, pol_x = _construct(variables, r.get("iv"), r.get("iv_measure"))
        y, pol_y = _construct(variables, r.get("dv"), r.get("dv_measure"))
        provisional = []
        if include_provisional:
            if not x:
                x, pol_x, _ = _provisional(variables, iv_parts[0] if len(iv_parts) > 1 else r.get("iv"),
                                           "" if len(iv_parts) > 1 else r.get("iv_measure"), by_name)
                provisional.append("iv")
            if not y:
                y, pol_y, _ = _provisional(variables, r.get("dv"), r.get("dv_measure"))
                provisional.append("dv")
        if not x or not y:
            reason = "both" if not x and not y else ("iv" if not x else "dv")
            skipped.append({"citekey": r.get("citekey"), "row_no": r.get("row_no"), "iv": r.get("iv"),
                            "dv": r.get("dv"), "reason": reason})
            continue
        cx, cy = x, y
        x, fpol_x, x_has = _family(families, cx)
        y, fpol_y, y_has = _family(families, cy)
        pol_x, pol_y = pol_x * fpol_x, pol_y * fpol_y
        raw = SIGN_OF_FORM.get(r.get("functional_form"))
        sign = raw * pol_x * pol_y if raw in (1, -1) else raw
        moderators = []
        mod_specs = split_moderator(r.get("moderator") or "") or [(m, "") for m in extra_mods]
        for name, measure in mod_specs:
            c, _ = _construct(variables, name, measure, by_name)
            m = _family(families, c)[0] if c else name
            if m not in moderators:
                moderators.append(m)
        mediator = None
        if r.get("mediator"):
            mediator = _construct(variables, r["mediator"], "", by_name)[0] or r["mediator"]
        tests.append({
            "citekey": r.get("citekey"), "row_no": r.get("row_no"), "x": x, "y": y,
            "x_construct": cx, "y_construct": cy, "no_family": [c for c, has in ((cx, x_has), (cy, y_has)) if not has],
            "raw_iv": r.get("iv"), "raw_dv": r.get("dv"), "iv_measure": r.get("iv_measure"),
            "dv_measure": r.get("dv_measure"), "functional_form": r.get("functional_form"),
            "sign": SIGN_LABEL[sign], "flipped": raw in (1, -1) and pol_x * pol_y == -1,
            "role": role, "moderators": moderators, "mediator": mediator,
            "estimator": r.get("estimator") or "", "main": r.get("is_main_or_robustness") or "main",
            "relation_type": r.get("relation_type") or "", "year": paper_years.get(r.get("citekey")),
            "page": r.get("verified_page") or r.get("page"), "quote": r.get("quote") or "",
            "verify_status": r.get("verify_status"), "provisional": provisional,
            "hypothesis_id": r.get("hypothesis_id"), "group_note": r.get("group_note"),
        })
    return tests, skipped


def build_graph(tests: List[Dict]) -> nx.DiGraph:
    """Summary layer: node = construct; edge X -> Y with counts by sign, paper list and
    moderators tested. Only COUNTED_ROLES add to the counts; moderation rows add moderators."""
    g = nx.DiGraph()
    for t in tests:
        for node in (t["x"], t["y"]):
            if node not in g:
                g.add_node(node)
        if not g.has_edge(t["x"], t["y"]):
            g.add_edge(t["x"], t["y"], pos=0, neg=0, ns=0, nonlinear=0, n=0, papers=set(),
                       moderators=set(), tests=[])
        e = g.edges[t["x"], t["y"]]
        e["tests"].append(t)
        if t["role"] in COUNTED_ROLES:
            key = {"+": "pos", "-": "neg", "0": "ns", "~": "nonlinear"}[t["sign"]]
            e[key] += 1
            e["n"] += 1
            e["papers"].add(t["citekey"])
        for m in t["moderators"]:
            e["moderators"].add(m)
    return g


def graph_to_json(g: nx.DiGraph) -> Dict:
    """Plain dict (lists instead of sets) for saving or download."""
    return {"nodes": [{"id": n, "degree": g.degree(n)} for n in g.nodes],
            "edges": [{"source": u, "target": v, **{k: (sorted(val) if isinstance(val, set) else val)
                                                     for k, val in d.items() if k != "tests"},
                       "n_tests_all_roles": len(d["tests"])} for u, v, d in g.edges(data=True)]}
