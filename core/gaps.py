"""Step 6a: deterministic gap finders over the knowledge graph (no LLM involved).

Input: the construct-level tests made by core.graph.build_tests() from APPROVED relationships
and CONFIRMED variables (family level works too: pass `families` to build_tests). Only tests
whose role is in core.graph.COUNTED_ROLES (direct, mediation) count as evidence for X -> Y;
moderation rows only add "moderators tested", as in the gap map.

Five gap types of Guidebook section 8.1 (MVP):
  1 conflicting_evidence  an X -> Y pair whose results disagree (gap-map status "mixed");
                          the tests are split by measure, estimator, context, main/robustness
                          and moderators to show which factor lines up with the signs
  2 knowledge_void        (a) X -> Z and Z -> Y are tested but X -> Y is not ("bridge");
                          (b) two frequently tested constructs never tested together
  3 context               > 75% of a pair's tests come from one country / context, or the
                          pair has no data after 2020
  5 measurement           every test of a pair measures X (or Y) the same way, while other
                          measures of that construct are used elsewhere in the set
  8 author_stated         "future research / limitation" sentences in the papers' own text
                          (keyword match on the stored PDF pages, references cut), linked to
                          the constructs they mention, and checked against LATER papers

Every gap is a plain dict (no UI text: codes and numbers only, APP.py translates):
  {"id", "type", "type_code", "reason", "x", "y", "details": {...}, "score",
   "evidence": [{"citekey", "page", "quote", ...}, ...]}
"score" is a simple, documented number used only for ranking (higher = more support).
Gaps are candidates: the Step 6b agent writes them up and the user approves each one.
"""

import json
import re
import sqlite3
from collections import Counter, defaultdict
from itertools import combinations
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from core.extract_common import drop_references
from core.gap_map import cell_status
from core.graph import COUNTED_ROLES
from core.normalize import norm_text

GAP_TYPES = {1: "conflicting_evidence", 2: "knowledge_void", 3: "context", 5: "measurement",
             8: "author_stated"}
MVP_TYPES = (1, 2, 3, 5, 8)

CONTEXT_SHARE = 0.75      # type 3: share of one context above which a pair is "single context"
RECENT_YEAR = 2020        # type 3: a pair with no test after this year has "no recent data"
COMMON_MIN_TESTS = 3      # type 2b: a construct is "common" with at least this many tests
MAX_EVIDENCE_PER_SIDE = 3  # type 2b: evidence tests kept for each construct

# Type 8: sentences in which authors point at their own gaps. Kept short on purpose: a missed
# sentence is better than a wrong one ("missing is better than wrong").
AUTHOR_STATED_RE = re.compile(
    r"\b(future (research|studies|study|work|investigations?)|further (research|studies|work|investigation)"
    r"|(research|studies|work) (is|are) (still )?(needed|required|warranted)"
    r"|(should|could|may|might) be (further )?(explored|examined|investigated|studied|tested|addressed)"
    r"|remains? (unclear|unexplored|unknown|open|understudied|an open question)"
    r"|(a|one|another|several|some) limitations?|limitations? of (this|our|the present) (study|research|paper|work)"
    r"|(this|our) study is limited|we (did|could) not (examine|test|measure|observe|investigate))\b",
    re.IGNORECASE)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])")
MAX_QUOTE_WORDS = 60
MIN_TERM_CHARS = 4         # type 8: shorter construct / variable names are not matched


# ------------------------------------------------------------------ helpers
def evidence(t: Dict) -> Dict:
    """One test -> one evidence entry (citekey, PDF page, quote + what was found)."""
    return {"citekey": t.get("citekey"), "page": t.get("page"), "quote": t.get("quote") or "",
            "row_no": t.get("row_no"), "x": t.get("x"), "y": t.get("y"), "sign": t.get("sign"),
            "raw_iv": t.get("raw_iv"), "raw_dv": t.get("raw_dv"), "iv_measure": t.get("iv_measure"),
            "dv_measure": t.get("dv_measure"), "year": t.get("year"), "role": t.get("role"),
            "verify_status": t.get("verify_status")}


def counted_tests(tests: Iterable[Dict]) -> List[Dict]:
    """Tests that count for X -> Y (direct and mediation rows)."""
    return [t for t in tests if t.get("role") in COUNTED_ROLES]


def by_pair(tests: Iterable[Dict]) -> Dict[Tuple[str, str], List[Dict]]:
    """{(x, y): [tests]} in first-seen order, self-loops (x == y) dropped."""
    pairs: Dict[Tuple[str, str], List[Dict]] = {}
    for t in tests:
        if t["x"] != t["y"]:
            pairs.setdefault((t["x"], t["y"]), []).append(t)
    return pairs


def _sign_counts(tests: Sequence[Dict]) -> Dict[str, int]:
    c = Counter(t["sign"] for t in tests)
    return {"pos": c["+"], "neg": c["-"], "ns": c["0"], "nonlinear": c["~"]}


def _papers(tests: Iterable[Dict]) -> List[str]:
    return sorted({t["citekey"] for t in tests if t.get("citekey")})


def _gap(gtype: int, reason: str, x: Optional[str], y: Optional[str], details: Dict,
         ev: List[Dict], score: float, key: str = "") -> Dict:
    ident = f"{gtype}:{reason}:{x or ''}->{y or ''}" + (f":{key}" if key else "")
    return {"id": ident, "type": gtype, "type_code": GAP_TYPES[gtype], "reason": reason, "x": x, "y": y,
            "details": details, "evidence": ev, "score": float(score)}


def _first_spelling(values: Iterable[str]) -> Dict[str, str]:
    """{normalised value: first original spelling}, blanks dropped."""
    out: Dict[str, str] = {}
    for v in values:
        k = norm_text(v)
        if k and k not in out:
            out[k] = (v or "").strip()
    return out


# ------------------------------------------------------------------ type 1: conflicting evidence
def _context_of(t: Dict, contexts: Optional[Dict[str, str]]) -> str:
    return norm_text((contexts or {}).get(t.get("citekey")) or "")


SPLIT_FACTORS = {
    "iv_measure": lambda t, ctx: norm_text(t.get("iv_measure")),
    "dv_measure": lambda t, ctx: norm_text(t.get("dv_measure")),
    "estimator": lambda t, ctx: norm_text(t.get("estimator")),
    "context": _context_of,
    "main": lambda t, ctx: t.get("main") or "main",
}


def _explaining_factors(tests: Sequence[Dict], contexts: Optional[Dict[str, str]]) -> List[Dict]:
    """Factors whose values separate the signs: at least two known values, and inside each value
    group every test has the same sign. {factor, groups: {value: sign}}."""
    out = []
    for name, fn in SPLIT_FACTORS.items():
        groups: Dict[str, set] = defaultdict(set)
        for t in tests:
            v = fn(t, contexts)
            if not v:
                break                      # a test without a value: this factor cannot explain
            groups[v].add(t["sign"])
        else:
            if len(groups) >= 2 and all(len(s) == 1 for s in groups.values()) \
                    and len({next(iter(s)) for s in groups.values()}) >= 2:
                out.append({"factor": name, "groups": {v: next(iter(s)) for v, s in sorted(groups.items())}})
    return out


def find_conflicting_evidence(tests: List[Dict], contexts: Optional[Dict[str, str]] = None) -> List[Dict]:
    """Type 1: pairs whose counted tests disagree (positive vs negative / not significant / nonlinear).
    Same rule as the gap map's "mixed" cell (direct + mediation rows). Because a mediation row may
    report an indirect effect rather than X -> Y itself, details also say whether the conflict
    remains among the direct rows alone (mixed_without_mediation); the agent should say so.
    details: sign counts, papers, n_mediation, mixed_without_mediation, moderators tested on that
    pair, explaining factors. score = number of counted tests (+ 1 when the conflict is robust)."""
    moderation = defaultdict(set)
    for t in tests:
        if t.get("role") not in COUNTED_ROLES:
            for m in t.get("moderators") or []:
                moderation[(t["x"], t["y"])].add(m)
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        counts = _sign_counts(ts)
        if cell_status(counts["pos"], counts["neg"], counts["ns"], counts["nonlinear"]) != "mixed":
            continue
        direct = [t for t in ts if t.get("role") == "direct"]
        dc = _sign_counts(direct)
        details = {"n_tests": len(ts), **counts, "papers": _papers(ts),
                   "n_mediation": len(ts) - len(direct),
                   # mediation rows may report an indirect effect, not X -> Y itself; the conflict is
                   # only "robust" when it is still there among the direct rows alone
                   "mixed_without_mediation": cell_status(dc["pos"], dc["neg"], dc["ns"], dc["nonlinear"]) == "mixed",
                   "moderators_tested": sorted(moderation.get((x, y), set())),
                   "explained_by": _explaining_factors(ts, contexts)}
        gaps.append(_gap(1, "mixed_results", x, y, details, [evidence(t) for t in ts],
                          len(ts) + (1 if details["mixed_without_mediation"] else 0)))
    return gaps


# ------------------------------------------------------------------ type 2: knowledge void
def find_knowledge_voids(tests: List[Dict], common_min_tests: int = COMMON_MIN_TESTS) -> List[Dict]:
    """Type 2.
    (a) 'bridge': X -> Z and Z -> Y are tested, X -> Y is not. One gap per (X, Y), listing every
        bridge Z. implied_sign = product of the two signs when every path agrees (+/-), else None.
        score = number of bridges + number of tests on them / 10.
    (b) 'common_untested': both constructs have >= common_min_tests counted tests (as X or Y),
        X is used as a cause and Y as an effect somewhere, and neither X -> Y nor Y -> X is tested.
        score = (tests of X + tests of Y) / 10."""
    counted = counted_tests(tests)
    pairs = by_pair(counted)
    tested = set(pairs)
    out_edges: Dict[str, List[str]] = defaultdict(list)
    for x, z in pairs:
        out_edges[x].append(z)

    gaps = []
    bridges: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    for x in list(out_edges):
        for z in out_edges[x]:
            for y in out_edges.get(z, []):
                if y != x and (x, y) not in tested and z not in bridges[(x, y)]:
                    bridges[(x, y)].append(z)
    for (x, y), zs in sorted(bridges.items()):
        ev, paths, implied = [], [], set()
        for z in zs:
            first, second = pairs[(x, z)], pairs[(z, y)]
            ev += [evidence(t) for t in first + second]
            s1 = {t["sign"] for t in first}
            s2 = {t["sign"] for t in second}
            path_sign = None
            if len(s1) == 1 and len(s2) == 1 and s1 <= {"+", "-"} and s2 <= {"+", "-"}:
                path_sign = "+" if (next(iter(s1)) == next(iter(s2))) else "-"
            implied.add(path_sign)
            paths.append({"via": z, "n_xz": len(first), "n_zy": len(second), "path_sign": path_sign})
        details = {"bridges": paths, "reverse_tested": (y, x) in tested,
                   "implied_sign": next(iter(implied)) if len(implied) == 1 else None,
                   "papers": _papers(ev)}
        gaps.append(_gap(2, "bridge", x, y, details, ev, len(zs) + len(ev) / 10))

    n_of: Counter = Counter()
    as_x, as_y = set(), set()
    tests_of: Dict[str, List[Dict]] = defaultdict(list)
    for t in counted:
        if t["x"] == t["y"]:
            continue
        n_of[t["x"]] += 1
        n_of[t["y"]] += 1
        as_x.add(t["x"])
        as_y.add(t["y"])
        tests_of[t["x"]].append(t)
        tests_of[t["y"]].append(t)
    common = sorted(c for c, n in n_of.items() if n >= common_min_tests)
    for a, b in combinations(common, 2):
        if (a, b) in tested or (b, a) in tested:
            continue
        for x, y in ((a, b), (b, a)):
            if x in as_x and y in as_y and (x, y) not in bridges:
                ev = [evidence(t) for t in tests_of[x][:MAX_EVIDENCE_PER_SIDE] + tests_of[y][:MAX_EVIDENCE_PER_SIDE]]
                details = {"n_tests_x": n_of[x], "n_tests_y": n_of[y], "papers": _papers(ev)}
                gaps.append(_gap(2, "common_untested", x, y, details, ev, (n_of[x] + n_of[y]) / 10))
    return gaps


# ------------------------------------------------------------------ type 3: context / population
def find_context_gaps(tests: List[Dict], contexts: Optional[Dict[str, str]] = None,
                      share: float = CONTEXT_SHARE, recent_year: int = RECENT_YEAR,
                      min_tests: int = 2) -> List[Dict]:
    """Type 3.
    'single_context': a pair with >= min_tests tests of known context where one context holds
        more than `share` of them (contexts = {citekey: country_or_context text}).
    'no_recent_data': every test of the pair with a known year is from `recent_year` or before.
    score = number of tests of the pair."""
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        known = [(t, _context_of(t, contexts)) for t in ts]
        known = [(t, c) for t, c in known if c]
        if len(known) >= min_tests:
            top, n_top = Counter(c for _, c in known).most_common(1)[0]
            if n_top / len(known) > share:
                spelling = _first_spelling((contexts or {}).get(t["citekey"]) for t, c in known if c == top)
                details = {"context": spelling.get(top, top), "share": round(n_top / len(known), 3),
                           "n_known": len(known), "n_unknown": len(ts) - len(known), "papers": _papers(ts)}
                gaps.append(_gap(3, "single_context", x, y, details, [evidence(t) for t in ts], len(ts)))
        years = [t["year"] for t in ts if t.get("year") is not None]
        if years and max(years) <= recent_year:
            details = {"latest_year": max(years), "recent_year": recent_year, "n_tests": len(ts),
                       "papers": _papers(ts)}
            gaps.append(_gap(3, "no_recent_data", x, y, details, [evidence(t) for t in ts], len(ts)))
    return gaps


# ------------------------------------------------------------------ type 5: measurement
def find_measurement_gaps(tests: List[Dict]) -> List[Dict]:
    """Type 5: for each pair and each side (x / y), every test uses ONE measure of that construct.
    'alternative_measures': other measures of the same construct are used elsewhere in the set
        (evidence = the pair's tests + one test per alternative measure).
    'single_measure': no alternative is known, but the pair has >= 2 tests all on one measure.
    score = tests of the pair + number of alternatives."""
    counted = counted_tests(tests)
    # all measures of each construct node, whatever role, with one example test each
    measures: Dict[str, Dict[str, Tuple[str, Dict]]] = defaultdict(dict)
    for t in tests:
        for node, m in ((t["x"], t.get("iv_measure")), (t["y"], t.get("dv_measure"))):
            k = norm_text(m)
            if k and k not in measures[node]:
                measures[node][k] = ((m or "").strip(), t)
    gaps = []
    for (x, y), ts in by_pair(counted).items():
        for side, node, field in (("x", x, "iv_measure"), ("y", y, "dv_measure")):
            used = _first_spelling(t.get(field) for t in ts)
            if len(used) != 1 or any(not norm_text(t.get(field)) for t in ts):
                continue
            used_key, used_text = next(iter(used.items()))
            alts = {k: t for k, t in measures[node].items() if k != used_key}
            ev = [evidence(t) for t in ts]
            if alts:
                alt_list = []
                for k, (text, t) in sorted(alts.items()):
                    alt_list.append({"measure": text, "citekey": t.get("citekey"), "page": t.get("page")})
                    ev.append(evidence(t))
                details = {"side": side, "construct": node, "measure_used": used_text,
                           "alternatives": alt_list, "n_tests": len(ts), "papers": _papers(ts)}
                gaps.append(_gap(5, "alternative_measures", x, y, details, ev, len(ts) + len(alts), key=side))
            elif len(ts) >= 2:
                details = {"side": side, "construct": node, "measure_used": used_text, "alternatives": [],
                           "n_tests": len(ts), "papers": _papers(ts)}
                gaps.append(_gap(5, "single_measure", x, y, details, ev, len(ts), key=side))
    return gaps


# ------------------------------------------------------------------ type 8: author-stated
def author_statements(pages: Iterable[Dict]) -> List[Dict]:
    """Sentences in which authors state limitations / future research, from the PDF page text.
    pages: [{citekey, page_number, text}]. The References section is cut first (as in extraction).
    Returns [{citekey, page, quote}], one per matching sentence, long sentences cut to 60 words."""
    per_paper: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for p in pages:
        per_paper[p["citekey"]].append((int(p["page_number"]), p.get("text") or ""))
    out = []
    for citekey in sorted(per_paper):
        for page, text in drop_references(sorted(per_paper[citekey])):
            flat = " ".join(re.sub(r"-\n(?=[a-z])", "", text).split())  # join hyphenated line breaks
            for sentence in SENTENCE_RE.split(flat):
                if AUTHOR_STATED_RE.search(sentence):
                    words = sentence.split()
                    quote = " ".join(words[:MAX_QUOTE_WORDS]) + (" ..." if len(words) > MAX_QUOTE_WORDS else "")
                    out.append({"citekey": citekey, "page": page, "quote": quote})
    return out


def _term_index(tests: Iterable[Dict]) -> Dict[str, set]:
    """{search term (lower case): {construct nodes}} from node names and raw variable names."""
    idx: Dict[str, set] = defaultdict(set)
    for t in tests:
        for node, raw in ((t["x"], t.get("raw_iv")), (t["y"], t.get("raw_dv"))):
            for term in (node, raw, t.get("x_construct") if node == t["x"] else t.get("y_construct")):
                term = norm_text(term)
                if len(term) >= MIN_TERM_CHARS:
                    idx[term].add(node)
    return idx


def _mentioned(sentence: str, terms: Dict[str, set]) -> List[str]:
    s = norm_text(sentence)
    found = set()
    for term, nodes in terms.items():
        if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", s):
            found |= nodes
    return sorted(found)


def find_author_stated_gaps(pages: Iterable[Dict], tests: List[Dict],
                            paper_years: Optional[Dict[str, Optional[int]]] = None) -> List[Dict]:
    """Type 8: author-stated limitations / future research, checked against later papers.
    For each statement, the constructs it mentions are found by name (construct, family or raw
    variable name). A LATER paper (year > the stating paper's year) 'follows up' when it has a
    counted test linking two mentioned constructs (or, with one construct mentioned, any test of it).
      'open'                mentioned constructs found, no later follow-up
      'possibly_addressed'  a later paper follows up (its tests are added to the evidence)
      'unlinked'            no construct of the graph is mentioned (kept: the author's own words)
    score: open 3, unlinked 1, possibly_addressed 0.5 (+ number of mentioned constructs / 10)."""
    paper_years = paper_years or {}
    counted = counted_tests(tests)
    terms = _term_index(tests)
    gaps = []
    for i, st in enumerate(author_statements(pages)):
        mentioned = _mentioned(st["quote"], terms)
        year = paper_years.get(st["citekey"])
        later = []
        if mentioned and year is not None:
            want = set(mentioned)
            for t in counted:
                ty = paper_years.get(t["citekey"], t.get("year"))
                if t["citekey"] == st["citekey"] or ty is None or ty <= year:
                    continue
                hit = {t["x"], t["y"]} & want
                if (len(want) == 1 and hit) or len(hit) >= 2:
                    later.append(t)
        if not mentioned:
            status, score = "unlinked", 1.0
        elif later:
            status, score = "possibly_addressed", 0.5
        else:
            status, score = "open", 3.0
        x = mentioned[0] if mentioned else None
        y = mentioned[1] if len(mentioned) > 1 else None
        details = {"status": status, "mentioned": mentioned, "year": year, "later_papers": _papers(later),
                   "statement_citekey": st["citekey"]}
        ev = [{"citekey": st["citekey"], "page": st["page"], "quote": st["quote"], "year": year,
               "role": "author_statement"}] + [evidence(t) for t in later]
        gaps.append(_gap(8, status, x, y, details, ev, score + len(mentioned) / 10,
                         key=f"{st['citekey']}:p{st['page']}:{i}"))
    return gaps


# ------------------------------------------------------------------ all together
def find_gaps(tests: List[Dict], contexts: Optional[Dict[str, str]] = None,
              pages: Optional[Iterable[Dict]] = None,
              paper_years: Optional[Dict[str, Optional[int]]] = None,
              types: Iterable[int] = MVP_TYPES) -> List[Dict]:
    """Run the chosen gap finders. Type 8 runs only when `pages` is given.
    Sorted by type, then score (high first), then X, Y."""
    types = set(types)
    gaps: List[Dict] = []
    if 1 in types:
        gaps += find_conflicting_evidence(tests, contexts)
    if 2 in types:
        gaps += find_knowledge_voids(tests)
    if 3 in types:
        gaps += find_context_gaps(tests, contexts)
    if 5 in types:
        gaps += find_measurement_gaps(tests)
    if 8 in types and pages is not None:
        gaps += find_author_stated_gaps(pages, tests, paper_years)
    return sorted(gaps, key=lambda g: (g["type"], -g["score"], g["x"] or "", g["y"] or "", g["id"]))


def gaps_for_pair(gaps: Iterable[Dict], x: str, y: str) -> List[Dict]:
    """Gaps about one X -> Y cell of the gap map (for the 'ask the agent about this cell' button)."""
    return [g for g in gaps if g.get("x") == x and g.get("y") == y]


def summary(gaps: Iterable[Dict]) -> Dict[str, int]:
    """{'<type>:<reason>': count} - numbers only, for emit() / the UI."""
    return dict(Counter(f"{g['type']}:{g['reason']}" for g in gaps))


# ------------------------------------------------------------------ reading the database
def load_inputs(families: Optional[Dict[str, Dict]] = None, with_pages: bool = True) -> Dict:
    """Everything the finders need, read from core.db.DB_PATH (read only):
    {tests, skipped, contexts, paper_years, pages}. Only approved relationships and confirmed
    variables are used (core.graph.build_tests). contexts come from paper_info.country_or_context
    in each paper's extraction_json."""
    import core.db as db
    from core.graph import build_tests

    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        papers = [dict(r) for r in conn.execute("SELECT citekey, year, extraction_json FROM papers")]
        pages = ([dict(r) for r in conn.execute(
            "SELECT citekey, page_number, text FROM pages ORDER BY citekey, page_number")]
            if with_pages else None)
    finally:
        conn.close()
    paper_years = {p["citekey"]: p["year"] for p in papers}
    contexts: Dict[str, str] = {}
    for p in papers:
        try:
            info = (json.loads(p["extraction_json"] or "{}") or {}).get("paper_info") or {}
        except (ValueError, TypeError, AttributeError):
            info = {}
        ctx = (info.get("country_or_context") or "").strip() if isinstance(info, dict) else ""
        if ctx:
            contexts[p["citekey"]] = ctx
    tests, skipped = build_tests(db.approved_relationships(), db.list_variables(), paper_years, families)
    return {"tests": tests, "skipped": skipped, "contexts": contexts, "paper_years": paper_years,
            "pages": pages}


def find_gaps_in_db(families: Optional[Dict[str, Dict]] = None, types: Iterable[int] = MVP_TYPES) -> List[Dict]:
    """find_gaps() on the current database (core.db.DB_PATH)."""
    data = load_inputs(families, with_pages=8 in set(types))
    return find_gaps(data["tests"], data["contexts"], data["pages"], data["paper_years"], types)
