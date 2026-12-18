"""Effect-type classifier v2: rules from config/effect_patterns.yaml, false-positive guards,
dual-mention flag, sign(a x b) disambiguation and an explicit reconciliation order.

No LLM, no API call, no change to the main database. Same input rows and same label keys as
core/effect_classifier.py (v1), so core/effect_contradictions.py and core/effect_store.py can use
the labels unchanged. v1 stays on main untouched; this module sits next to it.

What v2 adds to v1
  1. Weighted quote score per class (INDIRECT / DIRECT / TOTAL) with the patterns and weights of
     the YAML file, instead of v1's "specific / generic" cue sets.
  2. False-positive guards run BEFORE scoring: "total sample", "a total of", "direct comparison",
     "directly measured" ... are blanked out for that class; negated mediation ("did not mediate",
     "no significant indirect effect") subtracts from INDIRECT.
  3. Dual mention: one quote naming both the direct and the indirect effect -> confidence - 0.25
     and needs_review; the row's own sign is compared with sign(a x b) of the paper to pick the label.
  4. Duplicate X -> Y rows: a paper with two cue-less X -> Y rows (one +, one -; or one significant,
     one not) and ONE significant triad X -> M (a), M -> Y (b): the row whose sign equals
     sign(a x b) is the INDIRECT effect via M, the other one the DIRECT effect (needs_review).
     core/effect_contradictions.py then finds the COMPETITIVE / INDIRECT_ONLY pattern instead of
     a "candidate" or a false contradiction.
  5. Reconciliation order (tier 3): MANUAL_OVERRIDE > COMBINED_AGREEMENT > STRONG_QUOTE_RULE >
     TRIANGLE_GRAPH_INFERENCE > FALLBACK_UNSPECIFIED. A quote and a paper structure that disagree
     never produce a silent label: either the strong quote wins with needs_review, or UNSPECIFIED.
  6. Gap-map policy (analyze_cells_v2): v1 cells + policy from the YAML (papers per side for a true
     contradiction, suppression never a contradiction, INSUFFICIENT_DATA under N papers) + a
     gap_map_signal per Zhao, Lynch & Chen (2010) pattern.

Signs are compared on the RAW rows (functional_form), before polarity: for a triad,
raw(a) x raw(b) = true(a x b) x pol(X) x pol(Y), the same factor as raw(c), so the comparison is valid.

Labels: v1 keys {effect_type, mediator, source_method, confidence, needs_review, context,
reason_code, cues, classifier_version} + {decision (tier-3 step), scores, guards, dual_mention}.
reason_code is an event code; ui/classic_tools.py translates "ev_effreason_<code>" (docs/effect_patterns_v2.md
lists the new codes in three languages). No UI text here.
"""

from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from rapidfuzz import fuzz

from core import effect_contradictions as ecd
from core.effect_classifier import _name, _role, same_name
from core.effect_rules import CLASSES, load_rules

SIGN_OF_FORM = {"linear_positive": "+", "linear_negative": "-", "not_significant": "0", "nonlinear": "~"}
DECISIONS = ("MANUAL_OVERRIDE", "COMBINED_AGREEMENT", "STRONG_QUOTE_RULE", "QUOTE_RULE", "ROLE",
             "TRIANGLE_GRAPH_INFERENCE", "FALLBACK_UNSPECIFIED")
NEW_REASON_CODES = ("manual_override", "guard_blocked", "negated_mediation", "dual_mention",
                    "triangle_indirect", "triangle_direct", "quote_vs_structure", "weak_quote")


def row_sign(r: Dict) -> Optional[str]:
    return SIGN_OF_FORM.get((r.get("functional_form") or "").strip().lower())


# ------------------------------------------------------------------ tier 1: quote score
def score_quote(quote: Optional[str], rules: Optional[Dict] = None) -> Dict:
    """Score a quote for each class after the guards.
    Returns {scores {cls: float}, groups {cls: [group names]}, guards [codes], negated bool,
    dual_mention bool, winner cls | None, best float, margin float}."""
    rules = rules or load_rules()
    text = " ".join((quote or "").split())
    guards: List[str] = []
    per_class = {}
    for cls in CLASSES:
        t = text
        for rx in rules["_guards"].get(cls, []):
            if rx.search(t):
                guards.append("negated_mediation" if cls == "INDIRECT" else f"ignore_{cls.lower()}")
                t = rx.sub(lambda m: " " * len(m.group(0)), t)
        per_class[cls] = t
    negated = "negated_mediation" in guards
    scores: Dict[str, float] = {}
    groups: Dict[str, List[str]] = {}
    for cls in CLASSES:
        s, hit = 0.0, []
        for name, weight, rxs in rules["_groups"][cls]:
            if any(rx.search(per_class[cls]) for rx in rxs):
                s += weight
                hit.append(name)
        if cls == "INDIRECT" and negated:
            s += float(rules["false_positive_guards"]["negate_indirect_penalty"]["weight"])
        scores[cls] = round(s, 2)
        groups[cls] = hit
    th = rules["scoring_thresholds"]
    ranked = sorted(CLASSES, key=lambda c: -scores[c])
    best, second = scores[ranked[0]], scores[ranked[1]]
    winner = ranked[0] if best >= th["min_winning_score"] and best - second >= th["min_margin_over_runner_up"] \
        else None
    strong = th["min_winning_score"]
    dual = bool(rules["_dual"]["enabled"] and scores["DIRECT"] >= strong and scores["INDIRECT"] >= strong)
    return {"scores": scores, "groups": groups, "guards": sorted(set(guards)), "negated": negated,
            "dual_mention": dual, "winner": winner, "best": best, "margin": round(best - second, 2)}


def quote_confidence(score: float, rules: Dict) -> float:
    """Linear from quote_confidence_min (at min_winning_score) to quote_confidence_max (at high_confidence_score)."""
    th = rules["scoring_thresholds"]
    lo, hi = th["min_winning_score"], th["high_confidence_score"]
    frac = 1.0 if hi <= lo else max(0.0, min(1.0, (score - lo) / (hi - lo)))
    return th["quote_confidence_min"] + frac * (th["quote_confidence_max"] - th["quote_confidence_min"])


def extract_mediator(quote: Optional[str], candidates: Iterable[str], rules: Dict) -> Optional[str]:
    """Mediator named in the quote, matched (fuzzy) to one of the paper's variable names."""
    cands = [c for c in candidates if c]
    cutoff = float(rules["mediator_extraction"].get("fuzzy_construct_match_cutoff", 80))
    for rx in rules["_mediator_patterns"]:
        for m in rx.finditer(quote or ""):
            found = " ".join(m.group("mediator").split()).strip(" -")
            if not found:
                continue
            best = max(cands, key=lambda c: fuzz.token_set_ratio(found.lower(), c.lower()), default=None)
            if best and fuzz.token_set_ratio(found.lower(), best.lower()) >= cutoff:
                return best
    return None


# ------------------------------------------------------------------ tier 2: paper structure
class PaperStructure:
    """Rows of one paper with signs: edges X -> Y (direct rows), mediation rows, triads."""

    def __init__(self, rows: List[Dict]):
        self.edges: List[Tuple[str, str, Optional[str], str]] = []   # (x, y, sign, raw dv/iv text) of direct rows
        self.mediation: List[Tuple[str, str, str, Optional[str], str]] = []   # (x, y, m, sign, raw m)
        self.raw_names: Dict[str, str] = {}
        for r in rows:
            role = _role(r)
            x, y = _name(r.get("iv")), _name(r.get("dv"))
            self.raw_names.setdefault(x, (r.get("iv") or "").strip())
            self.raw_names.setdefault(y, (r.get("dv") or "").strip())
            if role == "mediation":
                m_raw = (r.get("mediator") or "").strip()
                self.mediation.append((x, y, _name(m_raw), row_sign(r), m_raw))
            elif role == "direct":
                self.edges.append((x, y, row_sign(r), ""))

    def names(self) -> List[str]:
        return [v for v in self.raw_names.values() if v]

    @staticmethod
    def _single(signs: List[Optional[str]]) -> Optional[str]:
        s = set(signs)
        return next(iter(s)) if len(s) == 1 else None

    def triads(self, x: str, y: str) -> List[Dict]:
        """Mediators of X -> Y in this paper with the indirect sign: from mediation rows (sign of
        the row) or implied from X -> M and M -> Y rows (sign(a) x sign(b))."""
        out: Dict[str, Dict] = {}
        for mx, my, m, sign, m_raw in self.mediation:
            if m and same_name(mx, x) and same_name(my, y):
                key = next((k for k in out if same_name(k, m)), m)
                out.setdefault(key, {"m": key, "m_raw": m_raw, "signs": [], "source": "INDIRECT_ROW"})["signs"].append(sign)
        a_paths: Dict[str, List[Optional[str]]] = defaultdict(list)
        b_paths: Dict[str, List[Optional[str]]] = defaultdict(list)
        for ex, ey, sign, _ in self.edges:
            if same_name(ex, x) and not same_name(ey, y):
                a_paths[ey].append(sign)
            if same_name(ey, y) and not same_name(ex, x):
                b_paths[ex].append(sign)
        for m, a_signs in a_paths.items():
            b_key = next((k for k in b_paths if same_name(k, m)), None)
            if b_key is None or any(same_name(k, m) for k in out):
                continue
            ab = ecd._product(self._single(a_signs), self._single(b_paths[b_key]))
            out[m] = {"m": m, "m_raw": self.raw_names.get(m, m), "signs": [ab], "source": "IMPLIED_A_TIMES_B"}
        for t in out.values():
            t["indirect_sign"] = self._single(t.pop("signs"))
        return list(out.values())


def _significant_triads(paper: PaperStructure, x: str, y: str) -> List[Dict]:
    return [t for t in paper.triads(x, y) if t["indirect_sign"] in ("+", "-")]


def disambiguate_duplicates(rows: List[Dict], quote_results: Dict[int, Dict], paper: PaperStructure,
                            rules: Dict) -> Dict[int, Dict]:
    """Tier-2 suggestions {row index: {effect_type, mediator, confidence, reason}} for pairs X -> Y
    with exactly two cue-less direct rows and exactly one significant triad (see module notes)."""
    cfg = rules["triad_detection"].get("duplicate_xy_disambiguation") or {}
    if not cfg.get("enabled", True):
        return {}
    pairs: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if _role(r) == "direct" and quote_results[i]["winner"] is None and not quote_results[i]["dual_mention"]:
            pairs[(_name(r.get("iv")), _name(r.get("dv")))].append(i)
    out: Dict[int, Dict] = {}
    for (x, y), idx in pairs.items():
        if len(idx) != 2:
            continue
        triads = _significant_triads(paper, x, y)
        if len(triads) != 1:
            continue
        t = triads[0]
        ab = t["indirect_sign"]
        s = {i: row_sign(rows[i]) for i in idx}
        signs = set(s.values())
        if signs == {"+", "-"}:
            conf = float(cfg.get("opposite_signs_confidence", 0.80))
            ind = next(i for i in idx if s[i] == ab)
        elif "0" in signs and len(signs) == 2 and (signs - {"0"}) == {ab}:
            conf = float(cfg.get("sig_and_ns_confidence", 0.78))
            ind = next(i for i in idx if s[i] == ab)
        else:
            continue
        other = next(i for i in idx if i != ind)
        out[ind] = {"effect_type": "INDIRECT", "mediator": t["m_raw"], "confidence": conf, "reason": "triangle_indirect"}
        out[other] = {"effect_type": "DIRECT", "mediator": None, "confidence": conf, "reason": "triangle_direct"}
    return out


# ------------------------------------------------------------------ tier 3: reconciliation
def _label(effect_type: str, mediator: Optional[str], source: str, decision: str, confidence: float,
           needs_review: bool, context: str, reason: str, q: Dict, rules: Dict) -> Dict:
    cutoff = rules["scoring_thresholds"]["needs_review_confidence_cutoff"]
    if decision != "MANUAL_OVERRIDE" and confidence < cutoff:
        needs_review = True
    cues = [f"{cls.lower()}:{g}" for cls in CLASSES for g in q["groups"][cls]] + q["guards"]
    return {"effect_type": effect_type, "mediator": mediator, "source_method": source, "decision": decision,
            "confidence": round(confidence, 2), "needs_review": bool(needs_review), "context": context,
            "reason_code": reason, "cues": sorted(set(cues)), "scores": q["scores"], "guards": q["guards"],
            "dual_mention": q["dual_mention"], "classifier_version": rules["classifier_version"]}


def classify_row_v2(r: Dict, q: Dict, paper: PaperStructure, rules: Dict, suggestion: Optional[Dict] = None,
                    override: Optional[Dict] = None) -> Dict:
    """Label one row from its quote result q (score_quote), the paper structure and an optional
    tier-2 suggestion (disambiguate_duplicates) or manual override."""
    role = _role(r)
    x, y = _name(r.get("iv")), _name(r.get("dv"))
    mediator_col = (r.get("mediator") or "").strip() or None
    triads = paper.triads(x, y)
    context = "mediation_context" if (mediator_col or triads) else "no_mediation_in_paper"
    rec = rules["reconciliation"]
    th = rules["scoring_thresholds"]

    # tier 0: manual override
    if override and override.get("effect_type"):
        return _label(override["effect_type"].upper(), override.get("mediator"), "MANUAL", "MANUAL_OVERRIDE", 1.0,
                      False, context, "manual_override", q, rules)
    if role == "moderation":
        return _label("MODERATION", None, "ROLE", "ROLE", 1.0, False, "moderation", "moderation_row", q, rules)

    winner, best = q["winner"], q["best"]
    qconf = quote_confidence(best, rules) if winner else 0.0
    dual_pen = rules["_dual"]["penalty"] if q["dual_mention"] else 0.0
    sig_triads = [t for t in triads if t["indirect_sign"] in ("+", "-")]

    def pick_mediator() -> Optional[str]:
        if mediator_col:
            return mediator_col
        names = [t["m_raw"] for t in triads] or paper.names()
        found = extract_mediator(r.get("quote"), names, rules)
        if found:
            return found
        return triads[0]["m_raw"] if len(triads) == 1 else None

    # dual mention: the row's sign against sign(a x b) of the paper's single significant triad
    if q["dual_mention"]:
        sign = row_sign(r)
        if len(sig_triads) == 1 and sign in ("+", "-"):
            ab = sig_triads[0]["indirect_sign"]
            if sign == ab:
                return _label("INDIRECT", pick_mediator(), "COMBINED", "COMBINED_AGREEMENT",
                              max(0.0, qconf - dual_pen), True, context, "dual_mention", q, rules)
            return _label("DIRECT", None, "COMBINED", "COMBINED_AGREEMENT", max(0.0, qconf - dual_pen), True,
                          context, "dual_mention", q, rules)
        # no usable triad: the extraction role decides (prompt rule 5: a mediation row holds the indirect sign)
        if role == "mediation":
            return _label("INDIRECT", pick_mediator(), "COMBINED", "STRONG_QUOTE_RULE", max(0.0, qconf - dual_pen),
                          True, context, "dual_mention", q, rules)
        return _label("DIRECT", None, "COMBINED", "STRONG_QUOTE_RULE", max(0.0, qconf - dual_pen), True, context,
                      "dual_mention", q, rules)

    if role == "mediation":
        if winner in ("DIRECT", "TOTAL"):   # e.g. "the direct effect remained significant" on a mediation row
            return _label(winner, None, "COMBINED", "STRONG_QUOTE_RULE", min(qconf, 0.7), True, context,
                          f"mediation_row_quotes_{winner.lower()}", q, rules)
        m = pick_mediator()
        if not m:
            return _label("INDIRECT", None, "ROLE", "ROLE", 0.6, True, context, "mediation_row_no_mediator", q, rules)
        if winner == "INDIRECT":
            conf = min(rec["agreement_cap"], max(qconf, 0.85) + rec["agreement_bonus"])
            return _label("INDIRECT", m, "COMBINED", "COMBINED_AGREEMENT", conf, False, context,
                          "mediation_row_indirect_cue", q, rules)
        return _label("INDIRECT", m, "ROLE", "ROLE", 0.85, False, context, "mediation_row", q, rules)

    # role == "direct"
    if winner:
        # does the paper structure agree with the quote?
        if winner == "INDIRECT":
            agree, conflict = bool(triads), not triads
        else:
            agree, conflict = context == "mediation_context", False
        reason = f"quote_{winner.lower()}"
        mediator = pick_mediator() if winner == "INDIRECT" else None
        if agree:
            conf = min(rec["agreement_cap"], qconf + rec["agreement_bonus"])
            return _label(winner, mediator, "COMBINED", "COMBINED_AGREEMENT", conf, winner == "INDIRECT" and not mediator,
                          context, reason, q, rules)
        if best >= th["strong_quote_score"]:
            return _label(winner, mediator, "QUOTE_RULE", "STRONG_QUOTE_RULE", qconf,
                          bool(conflict and rec.get("conflict_needs_review", True)) or (winner == "INDIRECT" and not mediator),
                          context, "quote_vs_structure" if conflict else reason, q, rules)
        if conflict:
            return _label("UNSPECIFIED", None, "COMBINED", "FALLBACK_UNSPECIFIED", 0.5, True, context,
                          "quote_vs_structure", q, rules)
        return _label(winner, mediator, "QUOTE_RULE", "QUOTE_RULE", qconf, False, context, "weak_quote", q, rules)

    if suggestion:
        return _label(suggestion["effect_type"], suggestion["mediator"], "TRIANGLE_GRAPH", "TRIANGLE_GRAPH_INFERENCE",
                      suggestion["confidence"], True, context, suggestion["reason"], q, rules)
    if context == "mediation_context":
        return _label("UNSPECIFIED", None, "TRIANGLE_GRAPH", "FALLBACK_UNSPECIFIED", 0.5, True, context,
                      "c_or_c_prime", q, rules)
    if q["negated"]:
        return _label("UNSPECIFIED", None, "QUOTE_RULE", "FALLBACK_UNSPECIFIED", 0.9, False, context,
                      "negated_mediation", q, rules)
    if any(g.startswith("ignore_") for g in q["guards"]):
        return _label("UNSPECIFIED", None, "QUOTE_RULE", "FALLBACK_UNSPECIFIED", 0.9, False, context,
                      "guard_blocked", q, rules)
    if q["best"] > 0:   # a cue too weak to decide ("via", "directly affects")
        return _label("UNSPECIFIED", None, "QUOTE_RULE", "FALLBACK_UNSPECIFIED", 0.6, True, context,
                      "generic_mediation_cue" if q["scores"]["INDIRECT"] > 0 else "weak_quote", q, rules)
    return _label("UNSPECIFIED", None, "ROLE", "FALLBACK_UNSPECIFIED", 0.9, False, context, "plain_effect", q, rules)


def classify_rows_v2(rows: Iterable[Dict], rules: Optional[Dict] = None,
                     overrides: Optional[Dict[Tuple[str, int], Dict]] = None) -> List[Dict]:
    """Label every row (same output shape as effect_classifier.classify_rows). Pass all rows of a
    paper (approved or not) for the best structure. overrides = {(citekey, row_no): {effect_type,
    mediator}} from the Review tab (tier 0)."""
    rules = rules or load_rules()
    overrides = overrides or {}
    rows = list(rows)
    by_paper: Dict[str, List[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        by_paper[r.get("citekey") or ""].append(i)
    out: List[Optional[Dict]] = [None] * len(rows)
    for ck, idx in by_paper.items():
        prow = [rows[i] for i in idx]
        paper = PaperStructure(prow)
        qres = {j: score_quote(r.get("quote"), rules) for j, r in enumerate(prow)}
        sugg = disambiguate_duplicates(prow, qres, paper, rules)
        for j, r in enumerate(prow):
            lab = classify_row_v2(r, qres[j], paper, rules, sugg.get(j), overrides.get((ck, r.get("row_no"))))
            out[idx[j]] = {"id": r.get("id"), "citekey": r.get("citekey"), "row_no": r.get("row_no"),
                           "page": r.get("page"), "iv": r.get("iv"), "dv": r.get("dv"), "quote": r.get("quote"),
                           "mediator_raw": r.get("mediator"), "structural_role": r.get("structural_role"), **lab}
    return out  # type: ignore[return-value]


def labels_for_rows_v2(rows: Iterable[Dict], rules: Optional[Dict] = None,
                       overrides: Optional[Dict[Tuple[str, int], Dict]] = None) -> Dict[Tuple[str, int], Dict]:
    """{(citekey, row_no): label}: the join key of core.graph.build_tests() tests."""
    return {(lab["citekey"], lab["row_no"]): lab for lab in classify_rows_v2(rows, rules, overrides)}


# ------------------------------------------------------------------ gap-map policy
def apply_policy(cell: Dict, rules: Dict) -> Dict:
    """Re-judge one v1 cell with gap_map_conflict_policy; adds status_v1, signal per pattern."""
    pol = rules["gap_map_conflict_policy"]
    signals = rules["triad_detection"].get("pattern_signals") or {}
    n_side = int(pol["min_papers_each_side_for_true_contradiction"])
    cell["status_v1"] = cell["status"]
    papers = {r["citekey"] for r in cell["rows"]}
    unreviewed_only = bool(cell["rows"]) and all(r["effect_type"] == "UNSPECIFIED" and r["needs_review"]
                                                 for r in cell["rows"])
    cell["contradictions"] = [k for k in cell["contradictions"]
                              if len(k["papers_pos"]) >= n_side and len(k["papers_neg"]) >= n_side]
    for p in cell["patterns"]:
        p["gap_map_signal"] = signals.get(p["pattern"], p["pattern"])
    if pol["unreviewed_only_is_insufficient"] and unreviewed_only and cell["contradictions"]:
        # + and - made only of unreviewed "c or c'" rows: not evidence of a real contradiction yet
        cell["contradictions_unreviewed"], cell["contradictions"] = cell["contradictions"], []
    if cell["contradictions"]:
        status = "TRUE_CONTRADICTION"
    elif cell["suppression"]:
        status = "TRUE_CONTRADICTION" if pol["treat_suppression_as_contradiction"] else "SUPPRESSION_MECHANISM"
    elif cell["mediator_divergence"]:
        status = "MEDIATOR_DIVERGENCE"
    elif not cell["rows"] or len(papers) < int(pol["min_papers_for_status"]) or \
            (pol["unreviewed_only_is_insufficient"] and unreviewed_only):
        status = "INSUFFICIENT_DATA"
    elif cell["mixed_layers"]:
        status = "MIXED"
    else:
        status = "CONSISTENT"
    cell["status"] = status
    return cell


def analyze_cells_v2(tests: List[Dict], labels: Dict[Tuple[str, int], Dict],
                     variables: Optional[Dict[str, Dict]] = None, families: Optional[Dict[str, Dict]] = None,
                     rules: Optional[Dict] = None) -> Dict[Tuple[str, str], Dict]:
    """core.effect_contradictions.analyze_cells() with v2 labels, then the YAML policy."""
    rules = rules or load_rules()
    cells = ecd.analyze_cells(tests, labels, variables, families)
    for c in cells.values():
        apply_policy(c, rules)
    return cells


def manual_overrides(store_path: Optional[str] = None) -> Dict[Tuple[str, int], Dict]:
    """Manual labels saved by core.effect_store.set_override() (tier 0)."""
    from core.effect_store import labels
    return {(r["citekey"], r["row_no"]): {"effect_type": r["effect_type"], "mediator": r["mediator"]}
            for r in labels(store_path) if r.get("is_manual_override")}


def analyze_db_v2(main_db_path: Optional[str] = None, store_path: Optional[str] = None,
                  families: Optional[Dict[str, Dict]] = None, rules_path: Optional[str] = None,
                  save_triads: bool = True) -> Dict[Tuple[str, str], Dict]:
    """Whole pipeline on the real files: rows read from the main database READ-ONLY, manual
    overrides read from the sidecar store, v2 labels computed in memory, cells + policy, triads
    saved to the sidecar store. The main database is never written."""
    from core.effect_store import default_store_path, read_relationships
    rules = load_rules(rules_path)
    store_path = store_path or default_store_path(main_db_path)
    rows = read_relationships(main_db_path)
    labels = labels_for_rows_v2(rows, rules, manual_overrides(store_path))
    tests, variables = ecd.load_tests_readonly(main_db_path, families)
    cells = analyze_cells_v2(tests, labels, variables, families, rules)
    if save_triads:
        ecd.save_triads(cells, store_path)
    return cells
