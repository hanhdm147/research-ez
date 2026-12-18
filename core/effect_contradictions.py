"""Gap-map cells with direct, indirect and total effects counted apart, and contradiction rules
that only compare like with like. No LLM, no change to the main database.

Input: the construct-level tests of core.graph.build_tests() (approved relationships, confirmed
variables; family level works too) + effect labels keyed by (citekey, row_no) from
core.effect_store.labels_by_row() (or labels_for_rows() below, computed on the fly).

Comparison groups of a cell X -> Y:
  direct          DIRECT rows, and UNSPECIFIED rows of a paper that tests a mediator for this
                  pair (most are SEM / regression paths that control for M; flagged needs_review)
  total           TOTAL rows, and UNSPECIFIED rows of a paper with no mediator for this pair
                  (no mediator in the model: the estimate is the overall effect)
  indirect[M]     INDIRECT rows, one group per mediator M (construct when known)
  MODERATION rows are never counted (sign of the interaction term, see core/graph.py).

Rules:
  true contradiction    one group has a positive result in one paper and a negative result in
                        ANOTHER paper (direct vs direct, total vs total, indirect via the same M)
  suppression           inside one paper, the direct (or total / c-or-c') effect and the
                        indirect effect via M have opposite signs (competitive mediation, Zhao,
                        Lynch & Chen 2010); also two opposite-sign c-or-c' rows inside one paper
                        that tests a mediator ("candidate"); across papers, a direct / total
                        result opposite to an indirect result ("cross_paper")
  mediator divergence   indirect effects with opposite signs through DIFFERENT mediators
  mixed                 a group has a significant result and a "not significant" one
Cell status (first that applies): TRUE_CONTRADICTION, SUPPRESSION_MECHANISM,
MEDIATOR_DIVERGENCE, MIXED, CONSISTENT, INSUFFICIENT_DATA (no counted row).

Mediation pattern per paper, X, M, Y (Zhao, Lynch & Chen 2010 typology):
  COMPLEMENTARY (a*b and c' same sign), COMPETITIVE (opposite signs, "suppression"),
  INDIRECT_ONLY (a*b significant, c' not), DIRECT_ONLY (c' significant, a*b not),
  NO_EFFECT (neither), INCONCLUSIVE (missing / nonlinear / mixed signs, or only the total effect
  or a c-or-c' row with the same sign as a*b). The indirect sign comes from INDIRECT rows, or is
  implied from X -> M and M -> Y rows of the same paper (a x b) when there is no INDIRECT row.
  With only a total effect c (or a c-or-c' row): opposite sign to a*b still means COMPETITIVE,
  because c' = c - a*b keeps the sign of c.

UI text: none. effect_events(cell) returns (code, params); ui/classic_tools.py translates "ev_" + code.
EVENT_CODES lists them; docs/effect_separation.md has the suggested VI / EN / zh-TW strings.
"""

import hashlib
from collections import defaultdict
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from core.effect_classifier import classify_rows
from core.gap_map import cell_status
# This module splits mediation rows into indirect / direct effects itself, so it reads both roles
# (core.graph.COUNTED_ROLES counts direct rows only since the v5 batch).
COUNTED_ROLES = ("direct", "mediation")
from core.normalize import split_moderator

SIGN_KEYS = {"+": "pos", "-": "neg", "0": "ns", "~": "nonlinear"}
STATUSES = ("TRUE_CONTRADICTION", "SUPPRESSION_MECHANISM", "MEDIATOR_DIVERGENCE", "MIXED", "CONSISTENT",
            "INSUFFICIENT_DATA")
PATTERNS = ("COMPLEMENTARY", "COMPETITIVE", "INDIRECT_ONLY", "DIRECT_ONLY", "NO_EFFECT", "INCONCLUSIVE")

EVENT_CODES = {
    "effsep_status": ("x", "y", "status"),                       # translate "effstatus_<status>" too
    "effsep_layer_counts": ("layer", "n", "n_papers", "pos", "neg", "ns", "nonlinear"),
    "effsep_indirect_counts": ("mediator", "n", "n_papers", "pos", "neg", "ns", "nonlinear"),
    "effsep_contradiction": ("layer", "papers_pos", "papers_neg"),
    "effsep_suppression": ("citekey", "mediator", "scope", "pattern"),   # translate "effpattern_<pattern>"
    "effsep_mediator_divergence": ("mediators_pos", "mediators_neg"),
    "effsep_cross_layer": ("layer_a", "sign_a", "layer_b", "sign_b"),
    "effsep_needs_review": ("n_rows",),
    "effsep_naive_changed": ("naive_status", "status"),
}


# ------------------------------------------------------------------ labels
def labels_for_rows(rows: Iterable[Dict]) -> Dict[Tuple[str, int], Dict]:
    """Labels computed on the fly (no store): {(citekey, row_no): label}."""
    return {(lab["citekey"], lab["row_no"]): lab for lab in classify_rows(rows)}


def _fallback_label(t: Dict) -> Dict:
    """A test without a stored label: role decides (mediation -> INDIRECT, else UNSPECIFIED)."""
    if t.get("role") == "mediation":
        return {"effect_type": "INDIRECT", "mediator": t.get("mediator"), "context": "mediation_context",
                "needs_review": True, "source_method": "ROLE"}
    return {"effect_type": "UNSPECIFIED", "mediator": None, "context": "no_mediation_in_paper",
            "needs_review": True, "source_method": "ROLE"}


def mediator_resolver(variables: Optional[Dict[str, Dict]] = None,
                      families: Optional[Dict[str, Dict]] = None) -> Callable[[str], str]:
    """Function raw mediator text -> construct (family when `families` is given).
    core.graph.build_tests() looks the mediator up with its '(how it is measured)' part still
    attached, so it usually falls back to the raw text; here the name alone is looked up among
    the CONFIRMED variables (one construct for that name), otherwise the bare name is kept."""
    from core.graph import _construct, _family, _name_index
    by_name = _name_index(variables) if variables else {}

    def resolve(text: str) -> str:
        parts = split_moderator(text or "")
        name = parts[0][0] if parts else (text or "")
        if variables:
            c = _construct(variables, name, parts[0][1] if parts else "", by_name)[0]
            if c:
                return _family(families, c)[0]
        return name
    return resolve


def _mediator_key(t: Dict, lab: Dict, resolve: Callable[[str], str]) -> str:
    raw = t.get("mediator") or lab.get("mediator")
    return resolve(raw) if raw else "?"


def group_of(t: Dict, lab: Dict, resolve: Optional[Callable[[str], str]] = None) -> Optional[Tuple[str, Optional[str]]]:
    """('direct' | 'total' | 'indirect', mediator or None), or None when the row is not counted."""
    etype = (lab.get("effect_type") or "").upper()
    if t.get("role") not in COUNTED_ROLES or etype == "MODERATION":
        return None
    if etype == "INDIRECT":
        return "indirect", _mediator_key(t, lab, resolve or mediator_resolver())
    if etype == "DIRECT":
        return "direct", None
    if etype == "TOTAL":
        return "total", None
    return ("direct", None) if lab.get("context") == "mediation_context" else ("total", None)


# ------------------------------------------------------------------ counting
def _empty_counts() -> Dict:
    return {"pos": 0, "neg": 0, "ns": 0, "nonlinear": 0, "n": 0, "papers": set(),
            "papers_pos": set(), "papers_neg": set()}


def _add(c: Dict, t: Dict) -> None:
    k = SIGN_KEYS.get(t.get("sign"), "nonlinear")
    c[k] += 1
    c["n"] += 1
    c["papers"].add(t["citekey"])
    if k == "pos":
        c["papers_pos"].add(t["citekey"])
    elif k == "neg":
        c["papers_neg"].add(t["citekey"])


def _cross_paper_conflict(c: Dict) -> bool:
    return any(p != q for p in c["papers_pos"] for q in c["papers_neg"])


def _single_sign(signs: Iterable[str]) -> Optional[str]:
    s = set(signs)
    return next(iter(s)) if len(s) == 1 else None


def _product(a: Optional[str], b: Optional[str]) -> Optional[str]:
    if a is None or b is None or "~" in (a, b):
        return None
    if "0" in (a, b):
        return "0"
    return "+" if a == b else "-"


def mediation_pattern(indirect: Optional[str], direct: Optional[str], direct_source: Optional[str]) -> str:
    """Pattern from the indirect sign (a*b) and the direct-side sign; direct_source is 'DIRECT'
    (c'), 'TOTAL' (c), 'C_OR_C_PRIME' or None."""
    if indirect not in ("+", "-", "0") or (direct is not None and direct not in ("+", "-", "0")):
        return "INCONCLUSIVE"
    if direct is None:
        return "INCONCLUSIVE"
    if direct_source == "DIRECT":
        if indirect == "0":
            return "NO_EFFECT" if direct == "0" else "DIRECT_ONLY"
        if direct == "0":
            return "INDIRECT_ONLY"
        return "COMPLEMENTARY" if direct == indirect else "COMPETITIVE"
    if indirect in ("+", "-") and direct in ("+", "-") and direct != indirect:
        return "COMPETITIVE"   # c' = c - a*b keeps the sign of c (or the row is c' itself)
    return "INCONCLUSIVE"


def _paper_patterns(citekey: str, x: str, y: str, rows: List[Dict], paper_tests: List[Dict],
                    labels: Dict) -> List[Dict]:
    """Mediation patterns of one paper for the pair X -> Y."""
    by_type = defaultdict(list)
    indirect = defaultdict(list)
    for r in rows:
        if r["group"][0] == "indirect":
            indirect[r["group"][1]].append(r)
        else:
            by_type[r["effect_type"]].append(r)
    if by_type.get("DIRECT"):
        direct_rows, source = by_type["DIRECT"], "DIRECT"
    elif by_type.get("TOTAL"):
        direct_rows, source = by_type["TOTAL"], "TOTAL"
    else:
        direct_rows = [r for r in by_type.get("UNSPECIFIED", []) if r["context"] == "mediation_context"]
        source = "C_OR_C_PRIME" if direct_rows else None
    direct_sign = _single_sign(r["sign"] for r in direct_rows) if direct_rows else None
    out = []
    for m, ind_rows in indirect.items():
        ind_sign = _single_sign(r["sign"] for r in ind_rows)
        out.append({"citekey": citekey, "x": x, "m": m, "y": y, "indirect_sign": ind_sign,
                    "indirect_source": "INDIRECT_ROW", "direct_sign": direct_sign, "direct_source": source,
                    "pattern": mediation_pattern(ind_sign, direct_sign, source),
                    "path_a": None, "path_b": None, "path_c": [r["row_no"] for r in direct_rows],
                    "indirect_rows": [r["row_no"] for r in ind_rows]})
    # implied a x b from X -> M and M -> Y rows of the same paper (non-indirect rows only)
    direct_like = [t for t in paper_tests if t.get("role") in COUNTED_ROLES
                   and (labels.get((t["citekey"], t["row_no"])) or _fallback_label(t)).get("effect_type")
                   not in ("INDIRECT", "MODERATION")]
    a_paths = defaultdict(list)
    b_paths = defaultdict(list)
    for t in direct_like:
        if t["x"] == x and t["y"] not in (x, y):
            a_paths[t["y"]].append(t)
        if t["y"] == y and t["x"] not in (x, y):
            b_paths[t["x"]].append(t)
    for m in sorted(set(a_paths) & set(b_paths)):
        if m in indirect:
            continue
        a = _single_sign(t["sign"] for t in a_paths[m])
        b = _single_sign(t["sign"] for t in b_paths[m])
        ind_sign = _product(a, b)
        out.append({"citekey": citekey, "x": x, "m": m, "y": y, "indirect_sign": ind_sign,
                    "indirect_source": "IMPLIED_A_TIMES_B", "direct_sign": direct_sign, "direct_source": source,
                    "pattern": mediation_pattern(ind_sign, direct_sign, source),
                    "path_a": [t["row_no"] for t in a_paths[m]], "path_b": [t["row_no"] for t in b_paths[m]],
                    "path_c": [r["row_no"] for r in direct_rows], "indirect_rows": []})
    return out


def analyze_cells(tests: List[Dict], labels: Optional[Dict[Tuple[str, int], Dict]] = None,
                  variables: Optional[Dict[str, Dict]] = None,
                  families: Optional[Dict[str, Dict]] = None) -> Dict[Tuple[str, str], Dict]:
    """{(x, y): cell} for every pair with at least one counted row. A cell:
    {x, y, direct, total (counts), indirect {M: counts}, patterns [...], status, contradictions,
     suppression, mediator_divergence, cross_layer, mixed_layers, needs_review, naive_status,
     naive_pos_and_neg, rows [...]}; counts = {pos, neg, ns, nonlinear, n, papers, papers_pos,
     papers_neg} (sets; use cell_to_json for JSON). Pass the same `variables` / `families` as
    build_tests() so that mediators are read as constructs (mediator_resolver)."""
    labels = labels or {}
    resolve = mediator_resolver(variables, families)
    by_paper: Dict[str, List[Dict]] = defaultdict(list)
    for t in tests:
        by_paper[t["citekey"]].append(t)
    cells: Dict[Tuple[str, str], Dict] = {}
    for t in tests:
        if t["x"] == t["y"]:
            continue
        lab = labels.get((t["citekey"], t["row_no"])) or _fallback_label(t)
        grp = group_of(t, lab, resolve)
        if grp is None:
            continue
        c = cells.setdefault((t["x"], t["y"]), {
            "x": t["x"], "y": t["y"], "direct": _empty_counts(), "total": _empty_counts(), "indirect": {},
            "naive": _empty_counts(), "rows": []})
        if grp[0] == "indirect":
            _add(c["indirect"].setdefault(grp[1], _empty_counts()), t)
        else:
            _add(c[grp[0]], t)
        _add(c["naive"], t)   # what core/gap_map.py counts today (direct + mediation pooled)
        c["rows"].append({"citekey": t["citekey"], "row_no": t["row_no"], "page": t.get("page"),
                          "quote": t.get("quote") or "", "sign": t.get("sign"), "role": t.get("role"),
                          "effect_type": (lab.get("effect_type") or "").upper(), "group": grp,
                          "mediator": grp[1], "context": lab.get("context"),
                          "needs_review": bool(lab.get("needs_review")),
                          "source_method": lab.get("source_method"), "verify_status": t.get("verify_status")})
    for (x, y), c in cells.items():
        _judge(c, by_paper, labels)
    return cells


def _judge(c: Dict, by_paper: Dict[str, List[Dict]], labels: Dict) -> None:
    x, y = c["x"], c["y"]
    layers = [("direct", c["direct"]), ("total", c["total"])] + \
             [(f"indirect:{m}", cnt) for m, cnt in sorted(c["indirect"].items())]
    c["contradictions"] = [{"layer": name, "papers_pos": sorted(cnt["papers_pos"]),
                            "papers_neg": sorted(cnt["papers_neg"])}
                           for name, cnt in layers if _cross_paper_conflict(cnt)]
    c["mixed_layers"] = [name for name, cnt in layers if cnt["n"] and
                         sum(1 for k in ("pos", "neg", "ns", "nonlinear") if cnt[k]) >= 2]
    # per-paper mediation patterns
    rows_by_paper = defaultdict(list)
    for r in c["rows"]:
        rows_by_paper[r["citekey"]].append(r)
    patterns = []
    for ck, rows in sorted(rows_by_paper.items()):
        patterns += _paper_patterns(ck, x, y, rows, by_paper.get(ck, []), labels)
    c["patterns"] = patterns
    suppression = [{"citekey": p["citekey"], "mediator": p["m"], "scope": "within_paper", "pattern": p["pattern"]}
                   for p in patterns if p["pattern"] == "COMPETITIVE"]
    for ck, rows in sorted(rows_by_paper.items()):
        amb = {r["sign"] for r in rows if r["effect_type"] == "UNSPECIFIED" and r["context"] == "mediation_context"}
        if {"+", "-"} <= amb and not any(s["citekey"] == ck for s in suppression):
            suppression.append({"citekey": ck, "mediator": None, "scope": "candidate", "pattern": "INCONCLUSIVE"})
    # cross-paper: direct / total result opposite to an indirect result from another paper
    cross_layer = []
    for side in ("direct", "total"):
        cnt = c[side]
        for m, ind in sorted(c["indirect"].items()):
            for sa, sb, pa, pb in (("+", "-", cnt["papers_pos"], ind["papers_neg"]),
                                   ("-", "+", cnt["papers_neg"], ind["papers_pos"])):
                if any(p != q for p in pa for q in pb):
                    cross_layer.append({"layer_a": side, "sign_a": sa, "layer_b": f"indirect:{m}", "sign_b": sb})
                    if not any(s["mediator"] == m for s in suppression):
                        suppression.append({"citekey": None, "mediator": m, "scope": "cross_paper",
                                            "pattern": "COMPETITIVE"})
    for sa, sb, pa, pb in (("+", "-", c["direct"]["papers_pos"], c["total"]["papers_neg"]),
                           ("-", "+", c["direct"]["papers_neg"], c["total"]["papers_pos"])):
        if any(p != q for p in pa for q in pb):
            cross_layer.append({"layer_a": "direct", "sign_a": sa, "layer_b": "total", "sign_b": sb})
    c["suppression"] = suppression
    c["cross_layer"] = cross_layer
    pos_m = sorted(m for m, cnt in c["indirect"].items() if cnt["pos"])
    neg_m = sorted(m for m, cnt in c["indirect"].items() if cnt["neg"])
    diverge = any(a != b for a in pos_m for b in neg_m)
    c["mediator_divergence"] = {"mediators_pos": pos_m, "mediators_neg": neg_m} if diverge else None
    c["needs_review"] = sum(1 for r in c["rows"] if r["needs_review"])
    if c["contradictions"]:
        status = "TRUE_CONTRADICTION"
    elif suppression:
        status = "SUPPRESSION_MECHANISM"
    elif c["mediator_divergence"]:
        status = "MEDIATOR_DIVERGENCE"
    elif c["mixed_layers"]:
        status = "MIXED"
    elif c["rows"]:
        status = "CONSISTENT"
    else:
        status = "INSUFFICIENT_DATA"
    c["status"] = status
    nv = c["naive"]
    c["naive_status"] = cell_status(nv["pos"], nv["neg"], nv["ns"], nv["nonlinear"])
    c["naive_pos_and_neg"] = bool(nv["pos"] and nv["neg"])


# ------------------------------------------------------------------ summaries
def false_conflicts_removed(cells: Dict[Tuple[str, str], Dict]) -> Dict:
    """Cells that today's pooled count shows with + and - but that are NOT a true contradiction
    once effects are separated: {n_naive_pos_and_neg, n_true_contradiction, removed: [(x, y, status)]}."""
    naive = [c for c in cells.values() if c["naive_pos_and_neg"]]
    removed = [(c["x"], c["y"], c["status"]) for c in naive if c["status"] != "TRUE_CONTRADICTION"]
    return {"n_naive_pos_and_neg": len(naive),
            "n_true_contradiction": sum(1 for c in cells.values() if c["status"] == "TRUE_CONTRADICTION"),
            "removed": sorted(removed)}


def _jsonable(v):
    if isinstance(v, set):
        return sorted(v)
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return v


def cell_to_json(cell: Dict) -> Dict:
    """JSON-ready copy (sets -> sorted lists)."""
    return _jsonable(cell)


def agent_context(cell: Dict, max_quotes: int = 6) -> Dict:
    """Compact, JSON-ready context for the Step 6 Gap Agent: status, separated counts, patterns
    and a few quotes (citekey, PDF page, quote, effect type). The agent may cite only these."""
    def counts(cnt):
        return {k: cnt[k] for k in ("pos", "neg", "ns", "nonlinear", "n")} | {"papers": sorted(cnt["papers"])}
    rows = cell["rows"]
    return {"x": cell["x"], "y": cell["y"], "status": cell["status"], "naive_status": cell["naive_status"],
            "direct": counts(cell["direct"]), "total": counts(cell["total"]),
            "indirect": {m: counts(cnt) for m, cnt in sorted(cell["indirect"].items())},
            "patterns": [{k: p[k] for k in ("citekey", "m", "indirect_sign", "direct_sign", "direct_source",
                                            "pattern", "indirect_source")} for p in cell["patterns"]],
            "contradictions": cell["contradictions"], "suppression": cell["suppression"],
            "mediator_divergence": cell["mediator_divergence"], "needs_review": cell["needs_review"],
            "quotes": [{k: r[k] for k in ("citekey", "page", "quote", "sign", "effect_type", "mediator")}
                       for r in rows[:max_quotes]]}


def effect_events(cell: Dict) -> List[Tuple[str, Dict]]:
    """(code, params) pairs describing one cell; ui/classic_tools.py translates 'ev_' + code."""
    ev: List[Tuple[str, Dict]] = [("effsep_status", {"x": cell["x"], "y": cell["y"], "status": cell["status"]})]
    for layer in ("direct", "total"):
        cnt = cell[layer]
        if cnt["n"]:
            ev.append(("effsep_layer_counts", {"layer": layer, "n": cnt["n"], "n_papers": len(cnt["papers"]),
                                               "pos": cnt["pos"], "neg": cnt["neg"], "ns": cnt["ns"],
                                               "nonlinear": cnt["nonlinear"]}))
    for m, cnt in sorted(cell["indirect"].items()):
        ev.append(("effsep_indirect_counts", {"mediator": m, "n": cnt["n"], "n_papers": len(cnt["papers"]),
                                              "pos": cnt["pos"], "neg": cnt["neg"], "ns": cnt["ns"],
                                              "nonlinear": cnt["nonlinear"]}))
    for k in cell["contradictions"]:
        ev.append(("effsep_contradiction", {"layer": k["layer"], "papers_pos": ", ".join(k["papers_pos"]),
                                            "papers_neg": ", ".join(k["papers_neg"])}))
    for s in cell["suppression"]:
        ev.append(("effsep_suppression", {"citekey": s["citekey"] or "", "mediator": s["mediator"] or "",
                                          "scope": s["scope"], "pattern": s["pattern"]}))
    if cell["mediator_divergence"]:
        md = cell["mediator_divergence"]
        ev.append(("effsep_mediator_divergence", {"mediators_pos": ", ".join(md["mediators_pos"]),
                                                  "mediators_neg": ", ".join(md["mediators_neg"])}))
    for cl in cell["cross_layer"]:
        ev.append(("effsep_cross_layer", dict(cl)))
    if cell["needs_review"]:
        ev.append(("effsep_needs_review", {"n_rows": cell["needs_review"]}))
    naive_conflict = cell["naive_status"] == "mixed"
    if naive_conflict and cell["status"] in ("SUPPRESSION_MECHANISM", "MEDIATOR_DIVERGENCE", "CONSISTENT"):
        ev.append(("effsep_naive_changed", {"naive_status": cell["naive_status"], "status": cell["status"]}))
    return ev


# ------------------------------------------------------------------ store + database
def save_triads(cells: Dict[Tuple[str, str], Dict], store_path: Optional[str] = None) -> int:
    """Replace the mediation_triads table of the sidecar store with the cells' patterns."""
    from core.effect_store import _now, connect
    now = _now()
    conn = connect(store_path)
    n = 0
    try:
        with conn:
            conn.execute("DELETE FROM mediation_triads")
            for c in cells.values():
                for p in c["patterns"]:
                    tid = hashlib.sha256(f"{p['citekey']}|{p['x']}|{p['m']}|{p['y']}|{p['indirect_source']}"
                                         .encode("utf-8")).hexdigest()[:32]
                    conn.execute(
                        "INSERT OR REPLACE INTO mediation_triads (triad_id, citekey, x_construct, m_construct, "
                        "y_construct, indirect_source, indirect_sign, direct_sign, direct_source, path_a_fp, "
                        "path_b_fp, path_c_fp, mediation_pattern, detected_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (tid, p["citekey"], p["x"], p["m"], p["y"], p["indirect_source"], p["indirect_sign"],
                         p["direct_sign"], p["direct_source"], _rows_key(p["path_a"]), _rows_key(p["path_b"]),
                         _rows_key(p["path_c"]), p["pattern"], now))
                    n += 1
    finally:
        conn.close()
    return n


def _rows_key(rows: Optional[List[int]]) -> Optional[str]:
    """Row numbers of a path inside its paper (e.g. 'rows:3,5'); None when the path is absent."""
    return "rows:" + ",".join(str(r) for r in rows) if rows else None


def load_tests_readonly(main_db_path: Optional[str] = None,
                        families: Optional[Dict[str, Dict]] = None) -> Tuple[List[Dict], Dict[str, Dict]]:
    """Construct-level tests from the main database opened READ-ONLY (approved rows, confirmed
    variables), like core.gaps.load_inputs but without a writable connection.
    Returns (tests, variables)."""
    from core.effect_store import connect_main_readonly
    from core.graph import build_tests
    conn = connect_main_readonly(main_db_path)
    try:
        years = {r["citekey"]: r["year"] for r in conn.execute("SELECT citekey, year FROM papers")}
        rels = [dict(r) for r in conn.execute(
            "SELECT * FROM relationships WHERE approved = 1 ORDER BY citekey, row_no")]
        variables = {r["var_key"]: dict(r) for r in conn.execute("SELECT * FROM variables")}
    finally:
        conn.close()
    tests, _ = build_tests(rels, variables, years, families, include_provisional=False)
    return tests, variables


def analyze_db(main_db_path: Optional[str] = None, store_path: Optional[str] = None,
               families: Optional[Dict[str, Dict]] = None, sync_first: bool = True) -> Dict[Tuple[str, str], Dict]:
    """Sync labels from the main database (read-only) into the sidecar store, then build the
    separated cells and save the triads. The main database is never written."""
    from core.effect_store import default_store_path, labels_by_row, sync_from_db
    store_path = store_path or default_store_path(main_db_path)
    if sync_first:
        sync_from_db(main_db_path, store_path)
    tests, variables = load_tests_readonly(main_db_path, families)
    cells = analyze_cells(tests, labels_by_row(store_path), variables, families)
    save_triads(cells, store_path)
    return cells
