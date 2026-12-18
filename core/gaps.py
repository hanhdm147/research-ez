"""Step 6a: deterministic gap finders over the knowledge graph (no LLM involved).

Input: the construct-level tests made by core.graph.build_tests() from APPROVED relationships
and CONFIRMED variables (family level works too: pass `families` to build_tests).

Five gap types of Guidebook section 8.1 (MVP), with the rules chosen for "find real gaps"
(design locked on 01/12/2026). A pair seen in ONE paper only is not counted for types 2, 3, 5;
type 1 keeps it with strength "low".
  1 conflicting_evidence  an X -> Y pair whose DIRECT rows have two or more different signs.
                          Mediation rows are not mixed in (they may report an indirect effect),
                          moderation rows are not compared (moderator polarity is not applied in
                          core/graph.py). Tests are split by measure, estimator, context and paper
                          to show which factor lines up with the signs.
  2 knowledge_void        (a) bridge: X -> Z and Z -> Y are tested, X -> Y is not;
                          (b) common_untested: X and Y each appear in >= 2 papers, never together;
                          (c) moderator_coverage (own group): moderator M is tested on >= 2
                              outcomes of X but not on X's other outcomes.
  3 context               single_context: a pair with >= 2 papers, >= 3 tests and > 75% of its
                          tests from one country (parsed from paper_info.country_or_context,
                          otherwise "unknown"). "No data after 2020" is NOT evaluable: the DB has
                          no data-period column and the publication year is not the data year.
  5 measurement           a pair with >= 2 papers and >= 2 tests that measures X (or Y) one way,
                          while that construct is measured another way elsewhere. Only direct /
                          mediation rows (no interaction-term measures). Spellings are merged with
                          rapidfuzz token_set_ratio >= 85 (plain ratio when one side is 1 word, so
                          "ROA" and "industry-adjusted ROA" stay different).
  6 theoretical           (FB-07) over the theories each paper names (core/theory.py, merged spellings);
                          only pairs with >= 2 papers, direct rows:
                          atheoretical   no paper of the pair names a theory;
                          single_theory  every paper that names a theory names the same ONE theory
                                         (and >= 2 papers do): the link is explained one way only;
                          theory_conflict the papers disagree on the sign (+ / - / ns) and the papers
                                         on each side build on different, non-overlapping theories.
  8 author_stated         "future research / limitation" sentences in the stored PDF pages
                          (References cut, first pages and lead-in sentences skipped), only for
                          papers with approved rows. Whether a later paper did it is NOT checked
                          here (Step 6c): status not_checked / possibly_addressed / unlinked.

Every gap is a plain dict (no UI text: codes and numbers only, ui/classic_tools.py translates):
  {"gap_id", "type", "type_code", "reason_code", "x", "y", "params": {...}, "strength",
   "n_tests", "n_papers", "score", "evidence": [{"citekey", "page", "quote", ...}, ...]}
gap_id is stable between runs (type 8: a hash of citekey + page + sentence), so Step 6b can
store approved gaps. "score" is only for ranking. Gaps are candidates: the Step 6b agent writes
them up and the user approves each one.
"""

import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from itertools import combinations
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rapidfuzz import fuzz

from core.extract_common import drop_references
from core.graph import COUNTED_ROLES
from core.normalize import norm_text

GAP_TYPES = {1: "conflicting_evidence", 2: "knowledge_void", 3: "context", 4: "methodological",
             5: "measurement", 6: "theoretical", 8: "author_stated"}
MVP_TYPES = (1, 2, 3, 4, 5, 6, 8)   # type 4 (method / outcome audit) added by FB-13 (core/gaps_small.py)

MIN_PAPERS = 2             # types 2, 3, 5: a pair / construct must come from at least 2 papers
CONTEXT_SHARE = 0.75       # type 3: share of one country above which a pair is "single context"
CONTEXT_MIN_TESTS = 3      # type 3
MEASURE_MIN_TESTS = 2      # type 5
MEASURE_MATCH = 85         # type 5: rapidfuzz score above which two measure spellings are one
MAX_EVIDENCE_PER_SIDE = 3  # type 2b: evidence tests kept for each construct
SKIP_FIRST_PAGES = 2       # type 8: title page / abstract / start of the introduction
MIN_SENTENCE_WORDS = 6     # type 8: shorter sentences are headings or lead-ins
MAX_QUOTE_WORDS = 60
MIN_TERM_CHARS = 4         # type 8: shorter construct / variable names are not matched

# Parts of the design that cannot be judged with the current data (reported, never guessed).
NOT_EVALUABLE = [
    {"type": 3, "reason_code": "no_recent_data", "why": "no_data_period_column"},
    {"type": 8, "reason_code": "later_follow_up", "why": "needs_openalex_step_6c"},
]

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
# split after . ! ? and after a colon followed by a capital (so a lead-in "...noted:" stands alone)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])|(?<=:)\s+(?=[A-Z])")

# Type 3: country names and common spellings -> one name. Lower-case spellings match any case;
# abbreviations written in capitals match capitals only (so the word "us" is not the USA).
# Not exhaustive on purpose: a context that names no listed country is "unknown", never guessed.
COUNTRIES = {
    "United States": ["united states", "USA", "U.S.", "U.S.A.", "US", "america", "american"],
    "United Kingdom": ["united kingdom", "UK", "U.K.", "britain", "british", "england", "scotland"],
    "China": ["china", "chinese", "PRC"], "Taiwan": ["taiwan", "taiwanese"],
    "Hong Kong": ["hong kong"], "Vietnam": ["vietnam", "viet nam", "vietnamese"],
    "Japan": ["japan", "japanese"], "South Korea": ["south korea", "korea", "korean"],
    "India": ["india", "indian"], "Singapore": ["singapore"], "Indonesia": ["indonesia"],
    "Malaysia": ["malaysia"], "Thailand": ["thailand"], "Philippines": ["philippines"],
    "Australia": ["australia", "australian"], "New Zealand": ["new zealand"],
    "Canada": ["canada", "canadian"], "Mexico": ["mexico"], "Brazil": ["brazil", "brazilian"],
    "Germany": ["germany", "german"], "France": ["france", "french"], "Italy": ["italy", "italian"],
    "Spain": ["spain", "spanish"], "Netherlands": ["netherlands", "dutch"], "Switzerland": ["switzerland", "swiss"],
    "Sweden": ["sweden", "swedish"], "Denmark": ["denmark", "danish"], "Norway": ["norway", "norwegian"],
    "Finland": ["finland", "finnish"], "Belgium": ["belgium"], "Austria": ["austria"], "Poland": ["poland"],
    "Israel": ["israel", "israeli"], "Turkey": ["turkey", "türkiye"], "Saudi Arabia": ["saudi arabia"],
    "United Arab Emirates": ["united arab emirates", "UAE"], "South Africa": ["south africa"],
    "Nigeria": ["nigeria"], "Egypt": ["egypt"], "Pakistan": ["pakistan"], "Bangladesh": ["bangladesh"],
}


def _alias_re(aliases: List[str], flags: int):
    return re.compile(r"(?<![\w.])(" + "|".join(re.escape(a) for a in aliases) + r")(?![\w])", flags) \
        if aliases else None


_COUNTRY_RE = [(name, _alias_re([a for a in aliases if a.islower()], re.IGNORECASE),
                _alias_re([a for a in aliases if not a.islower()], 0))
               for name, aliases in COUNTRIES.items()]


# ------------------------------------------------------------------ helpers
def evidence(t: Dict) -> Dict:
    """One test -> one evidence entry (citekey, PDF page, quote + what was found)."""
    return {"citekey": t.get("citekey"), "page": t.get("page"), "quote": t.get("quote") or "",
            "row_no": t.get("row_no"), "x": t.get("x"), "y": t.get("y"), "sign": t.get("sign"),
            "raw_iv": t.get("raw_iv"), "raw_dv": t.get("raw_dv"), "iv_measure": t.get("iv_measure"),
            "dv_measure": t.get("dv_measure"), "year": t.get("year"), "role": t.get("role"),
            "verify_status": t.get("verify_status")}


def counted_tests(tests: Iterable[Dict]) -> List[Dict]:
    """Tests that count for X -> Y (direct rows; COUNTED_ROLES in core/graph.py)."""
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


def _gap(gtype: int, reason: str, x: Optional[str], y: Optional[str], params: Dict, ev: List[Dict],
         score: float, strength: str, key: str = "") -> Dict:
    ident = f"{gtype}:{reason}:{x or ''}->{y or ''}" + (f":{key}" if key else "")
    test_ev = [e for e in ev if e.get("role") != "author_statement"]
    return {"gap_id": ident, "type": gtype, "type_code": GAP_TYPES[gtype], "reason_code": reason,
            "x": x, "y": y, "params": params, "strength": strength,
            "n_tests": len({(e["citekey"], e.get("row_no")) for e in test_ev}),
            "n_papers": len({e["citekey"] for e in ev if e.get("citekey")}),
            "score": float(score), "evidence": ev}


def parse_country(context: Optional[str]) -> str:
    """One country name found in a free-text context, 'multiple' when several, else 'unknown'."""
    text = context or ""
    found = {name for name, lower, caps in _COUNTRY_RE
             if (lower and lower.search(text)) or (caps and caps.search(text))}
    return next(iter(found)) if len(found) == 1 else ("multiple" if found else "unknown")


def _country_of(t: Dict, contexts: Optional[Dict[str, str]]) -> str:
    """Parsed country of a test's paper, '' when unknown or several."""
    c = parse_country((contexts or {}).get(t.get("citekey")))
    return "" if c in ("unknown", "multiple") else c


# ------------------------------------------------------------------ type 1: conflicting evidence
SPLIT_FACTORS = {
    "iv_measure": lambda t, ctx: norm_text(t.get("iv_measure")),
    "dv_measure": lambda t, ctx: norm_text(t.get("dv_measure")),
    "estimator": lambda t, ctx: norm_text(t.get("estimator")),
    "context": lambda t, ctx: _country_of(t, ctx),
    "paper": lambda t, ctx: t.get("citekey") or "",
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
    """Type 1: pairs whose DIRECT rows have >= 2 different signs (+, -, 0, ~).
    strength: high = a positive AND a negative result from >= 2 papers; medium = >= 2 papers;
    low = one paper only. params: sign counts, papers, moderators tested, explaining factors.
    score = number of direct tests (+ 2 high, + 1 medium)."""
    moderation = defaultdict(set)
    for t in tests:
        if t.get("role") == "moderation":
            for m in t.get("moderators") or []:
                moderation[(t["x"], t["y"])].add(m)
    gaps = []
    for (x, y), ts in by_pair(t for t in tests if t.get("role") == "direct").items():
        counts = _sign_counts(ts)
        if sum(1 for n in counts.values() if n) < 2:
            continue
        papers = _papers(ts)
        if len(papers) < MIN_PAPERS:
            strength = "low"
        elif counts["pos"] and counts["neg"]:
            strength = "high"
        else:
            strength = "medium"
        params = {**counts, "papers": papers, "moderators_tested": sorted(moderation.get((x, y), set())),
                  "explained_by": _explaining_factors(ts, contexts)}
        gaps.append(_gap(1, "mixed_results", x, y, params, [evidence(t) for t in ts],
                         len(ts) + {"high": 2, "medium": 1, "low": 0}[strength], strength))
    return gaps


# ------------------------------------------------------------------ type 2: knowledge void
def _papers_of_construct(tests: Iterable[Dict]) -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = defaultdict(set)
    for t in tests:
        out[t["x"]].add(t["citekey"])
        out[t["y"]].add(t["citekey"])
    return out


def find_knowledge_voids(tests: List[Dict], min_papers: int = MIN_PAPERS) -> List[Dict]:
    """Type 2 (counted rows, see COUNTED_ROLES; X and Y must each appear in >= min_papers papers for a, b).
    (a) 'bridge': X -> Z and Z -> Y are tested, X -> Y is not. One gap per (X, Y), listing every
        bridge Z. implied_sign = product of the two signs when every path agrees (+/-), else None.
    (b) 'common_untested': X is used as a cause and Y as an effect somewhere, and neither X -> Y
        nor Y -> X is tested.
    (c) 'moderator_coverage': see find_moderator_coverage().
    strength: medium (a, b). score = bridges + tests / 10 (a), papers of X + Y / 10 (b)."""
    counted = [t for t in counted_tests(tests) if t["x"] != t["y"]]
    pairs = by_pair(counted)
    tested = set(pairs)
    papers_of = _papers_of_construct(counted)
    common = {c for c, ps in papers_of.items() if len(ps) >= min_papers}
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
        if x not in common or y not in common:
            continue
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
        params = {"bridges": paths, "reverse_tested": (y, x) in tested,
                  "implied_sign": next(iter(implied)) if len(implied) == 1 else None, "papers": _papers(ev)}
        gaps.append(_gap(2, "bridge", x, y, params, ev, len(zs) + len(ev) / 10, "medium"))

    as_x = {t["x"] for t in counted}
    as_y = {t["y"] for t in counted}
    tests_of: Dict[str, List[Dict]] = defaultdict(list)
    for t in counted:
        tests_of[t["x"]].append(t)
        tests_of[t["y"]].append(t)
    for a, b in combinations(sorted(common), 2):
        if (a, b) in tested or (b, a) in tested:
            continue
        for x, y in ((a, b), (b, a)):
            if x in as_x and y in as_y and (x, y) not in bridges:
                ev = [evidence(t) for t in tests_of[x][:MAX_EVIDENCE_PER_SIDE] + tests_of[y][:MAX_EVIDENCE_PER_SIDE]]
                params = {"n_papers_x": len(papers_of[x]), "n_papers_y": len(papers_of[y]), "papers": _papers(ev)}
                gaps.append(_gap(2, "common_untested", x, y, params, ev,
                                 (len(papers_of[x]) + len(papers_of[y])) / 10, "medium"))
    return gaps + find_moderator_coverage(tests)


def find_moderator_coverage(tests: List[Dict], min_outcomes: int = 2) -> List[Dict]:
    """Type 2c 'moderator_coverage' (own group, outside the Guidebook list): moderator M is tested
    on >= min_outcomes outcomes Y of X (moderation rows), but X has other outcomes (any row) where
    M is not tested. One gap per (X, M); y = None. Useful while each paper is still separate, so
    no paper minimum; strength low with one paper, else medium. score = missing outcomes."""
    covered: Dict[Tuple[str, str], Dict[str, List[Dict]]] = defaultdict(lambda: defaultdict(list))
    outcomes: Dict[str, Dict[str, Dict]] = defaultdict(dict)
    for t in tests:
        if t["x"] == t["y"]:
            continue
        outcomes[t["x"]].setdefault(t["y"], t)
        if t.get("role") == "moderation":
            for m in t.get("moderators") or []:
                if m not in (t["x"], t["y"]):
                    covered[(t["x"], m)][t["y"]].append(t)
    gaps = []
    for (x, m), ys in sorted(covered.items()):
        missing = sorted(y for y in outcomes[x] if y not in ys and y != m)
        if len(ys) < min_outcomes or not missing:
            continue
        ev = [evidence(t) for y in sorted(ys) for t in ys[y]] + [evidence(outcomes[x][y]) for y in missing]
        params = {"moderator": m, "covered_outcomes": sorted(ys), "missing_outcomes": missing,
                  "papers": _papers(ev)}
        strength = "low" if len(params["papers"]) < MIN_PAPERS else "medium"
        gaps.append(_gap(2, "moderator_coverage", x, None, params, ev, len(missing), strength, key=m))
    return gaps


# ------------------------------------------------------------------ type 3: context / population
def find_context_gaps(tests: List[Dict], contexts: Optional[Dict[str, str]] = None,
                      share: float = CONTEXT_SHARE, min_tests: int = CONTEXT_MIN_TESTS,
                      min_papers: int = MIN_PAPERS) -> List[Dict]:
    """Type 3 'single_context': a pair (counted rows) with >= min_papers papers and
    >= min_tests tests where one country holds MORE than `share` of ALL its tests (tests whose
    country is unknown count in the total, so they never help). contexts = {citekey:
    country_or_context text}. strength: high with >= 3 papers, else medium. score = tests."""
    country = {k: parse_country(v) for k, v in (contexts or {}).items()}
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        papers = _papers(ts)
        if len(ts) < min_tests or len(papers) < min_papers:
            continue
        per_test = [country.get(t["citekey"], "unknown") for t in ts]
        named = Counter(c for c in per_test if c not in ("unknown", "multiple"))
        if not named:
            continue
        top, n_top = named.most_common(1)[0]
        if n_top / len(ts) > share:
            params = {"country": top, "share": round(n_top / len(ts), 3),
                      "n_unknown": sum(1 for c in per_test if c in ("unknown", "multiple")), "papers": papers}
            gaps.append(_gap(3, "single_context", x, y, params, [evidence(t) for t in ts], len(ts),
                             "high" if len(papers) >= 3 else "medium"))
    return gaps


# ------------------------------------------------------------------ type 5: measurement
def _measure_clusters(spellings: List[str]) -> Dict[str, str]:
    """{normalised spelling: representative} - greedy merge of near-identical spellings.
    token_set_ratio >= MEASURE_MATCH; when one side is a single word, plain ratio is used instead
    (token_set_ratio gives 100 whenever one side's words are inside the other)."""
    reps: List[str] = []
    out: Dict[str, str] = {}
    for s in spellings:
        for r in reps:
            one_word = min(len(s.split()), len(r.split())) < 2
            score = fuzz.ratio(s, r) if one_word else fuzz.token_set_ratio(s, r)
            if score >= MEASURE_MATCH:
                out[s] = r
                break
        else:
            reps.append(s)
            out[s] = s
    return out


def same_measure(a: str, b: str) -> bool:
    """True when two measure spellings are merged by the type-5 rule."""
    na, nb = norm_text(a), norm_text(b)
    return len(set(_measure_clusters([na, nb]).values())) == 1


def find_measurement_gaps(tests: List[Dict], min_tests: int = MEASURE_MIN_TESTS,
                          min_papers: int = MIN_PAPERS) -> List[Dict]:
    """Type 5 'alternative_measures': a pair (counted rows) with >= min_papers papers
    and >= min_tests tests where every test measures X (or Y) the same way, while that construct
    is measured another way in some other direct / mediation row. One gap per pair and side.
    Evidence = the pair's tests + one test per alternative measure. strength: high with >= 3
    papers, else medium. score = tests + alternatives."""
    counted = counted_tests(tests)
    spell: Dict[str, Dict[str, Tuple[str, Dict]]] = defaultdict(dict)   # node -> {norm: (text, test)}
    for t in counted:
        for node, m in ((t["x"], t.get("iv_measure")), (t["y"], t.get("dv_measure"))):
            k = norm_text(m)
            if k and k not in spell[node]:
                spell[node][k] = ((m or "").strip(), t)
    clusters = {node: _measure_clusters(list(s)) for node, s in spell.items()}
    gaps = []
    for (x, y), ts in by_pair(counted).items():
        papers = _papers(ts)
        if len(ts) < min_tests or len(papers) < min_papers:
            continue
        for side, node, field in (("x", x, "iv_measure"), ("y", y, "dv_measure")):
            keys = [norm_text(t.get(field)) for t in ts]
            if not all(keys):
                continue
            used = {clusters[node][k] for k in keys}
            if len(used) != 1:
                continue
            used_rep = next(iter(used))
            alts: Dict[str, Tuple[str, Dict]] = {}
            for k, (text, t) in sorted(spell[node].items()):
                rep = clusters[node][k]
                if rep != used_rep and rep not in alts:
                    alts[rep] = (text, t)
            if not alts:
                continue
            ev = [evidence(t) for t in ts] + [evidence(t) for _, t in alts.values()]
            params = {"side": side, "construct": node, "measure_used": spell[node][used_rep][0],
                      "alternatives": [{"measure": text, "citekey": t.get("citekey"), "page": t.get("page")}
                                       for text, t in alts.values()], "papers": papers}
            gaps.append(_gap(5, "alternative_measures", x, y, params, ev, len(ts) + len(alts),
                             "high" if len(papers) >= 3 else "medium", key=side))
    return gaps


# ------------------------------------------------------------------ type 8: author-stated
def author_statements(pages: Iterable[Dict], citekeys: Optional[Iterable[str]] = None) -> List[Dict]:
    """Sentences in which authors state limitations / future research, from the PDF page text.
    pages: [{citekey, page_number, text}]; citekeys: keep only these papers (None = all).
    The References section is cut first (as in extraction); the first SKIP_FIRST_PAGES pages,
    sentences shorter than MIN_SENTENCE_WORDS words and lead-in sentences ending with ':' are
    skipped. Returns [{citekey, page, quote, statement_id}], long sentences cut to 60 words."""
    keep = set(citekeys) if citekeys is not None else None
    per_paper: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for p in pages:
        if keep is None or p["citekey"] in keep:
            per_paper[p["citekey"]].append((int(p["page_number"]), p.get("text") or ""))
    out = []
    for citekey in sorted(per_paper):
        for page, text in drop_references(sorted(per_paper[citekey])):
            if page <= SKIP_FIRST_PAGES:
                continue
            flat = " ".join(re.sub(r"-\n(?=[a-z])", "", text).split())  # join hyphenated line breaks
            for sentence in SENTENCE_RE.split(flat):
                sentence = sentence.strip()
                words = sentence.split()
                if len(words) < MIN_SENTENCE_WORDS or sentence.endswith(":") \
                        or not AUTHOR_STATED_RE.search(sentence):
                    continue
                quote = " ".join(words[:MAX_QUOTE_WORDS]) + (" ..." if len(words) > MAX_QUOTE_WORDS else "")
                sid = hashlib.sha1(f"{citekey}|{page}|{norm_text(sentence)}".encode("utf-8")).hexdigest()[:12]
                out.append({"citekey": citekey, "page": page, "quote": quote, "statement_id": sid})
    return out


def _term_index(tests: Iterable[Dict]) -> Dict[str, set]:
    """{search term (lower case): {construct nodes}} from node names and raw variable names."""
    idx: Dict[str, set] = defaultdict(set)
    for t in tests:
        for node, raw, construct in ((t["x"], t.get("raw_iv"), t.get("x_construct")),
                                     (t["y"], t.get("raw_dv"), t.get("y_construct"))):
            for term in (node, raw, construct):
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
                            paper_years: Optional[Dict[str, Optional[int]]] = None,
                            approved_citekeys: Optional[Iterable[str]] = None) -> List[Dict]:
    """Type 8: author-stated limitations / future research of papers with approved rows
    (approved_citekeys; default = the papers of `tests`). The constructs a statement mentions are
    found by name (construct, family or raw variable name). Whether a later study did it is
    checked in Step 6c, not here:
      'not_checked'         constructs found, no later paper in the set tests them
      'possibly_addressed'  a LATER paper in the set has a direct / mediation test linking two
                            mentioned constructs (or, with one mentioned, any test of it)
      'unlinked'            no construct of the graph is mentioned (kept: the authors' own words)
    strength: medium for not_checked, low otherwise. gap_id uses the statement hash."""
    paper_years = paper_years or {}
    citekeys = set(approved_citekeys) if approved_citekeys is not None else {t["citekey"] for t in tests}
    counted = counted_tests(tests)
    terms = _term_index(tests)
    gaps = []
    for st in author_statements(pages, citekeys):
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
            status, score = "not_checked", 3.0
        x = mentioned[0] if mentioned else None
        y = mentioned[1] if len(mentioned) > 1 else None
        params = {"mentioned": mentioned, "year": year, "later_papers": _papers(later),
                  "statement_citekey": st["citekey"], "statement_id": st["statement_id"]}
        ev = [{"citekey": st["citekey"], "page": st["page"], "quote": st["quote"], "year": year,
               "role": "author_statement"}] + [evidence(t) for t in later]
        g = _gap(8, status, x, y, params, ev, score + len(mentioned) / 10,
                 "medium" if status == "not_checked" else "low")
        g["gap_id"] = f"8:{st['statement_id']}"
        gaps.append(g)
    return gaps


# ------------------------------------------------------------------ type 6: theoretical (FB-07)
def _paper_sign(ts: Sequence[Dict]) -> str:
    """The sign a paper reports for a pair: its single sign, else 'mixed'."""
    signs = {t["sign"] for t in ts}
    return next(iter(signs)) if len(signs) == 1 else "mixed"


def find_theory_gaps(tests: List[Dict], theories: Optional[Dict[str, List[str]]],
                     min_papers: int = MIN_PAPERS) -> List[Dict]:
    """Type 6 over {citekey: [merged theory names]} (core.theory.paper_theories). One gap per pair
    and rule; see the module docstring. A paper missing from `theories` (no saved extraction) is
    unknown, not "no theory": atheoretical needs every paper of the pair to be known."""
    if theories is None:
        return []
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        papers = _papers(ts)
        if len(papers) < min_papers:
            continue
        named = {p: theories.get(p) or [] for p in papers}
        with_theory = [p for p in papers if named[p]]
        ev = [evidence(t) for t in ts]
        if not with_theory and all(p in theories for p in papers):
            gaps.append(_gap(6, "atheoretical", x, y, {"papers": papers}, ev, len(papers),
                             "high" if len(papers) >= 3 else "medium"))
            continue
        if not with_theory:
            continue
        all_names = sorted({n for p in with_theory for n in named[p]})
        if len(all_names) == 1 and len(with_theory) >= min_papers:
            gaps.append(_gap(6, "single_theory", x, y,
                             {"theory": all_names[0], "papers": papers,
                              "n_without": len(papers) - len(with_theory)}, ev, len(with_theory),
                             "high" if len(with_theory) >= 3 else "medium"))
            continue
        per_paper = defaultdict(list)
        for t in ts:
            per_paper[t["citekey"]].append(t)
        by_sign: Dict[str, Set[str]] = defaultdict(set)
        for p in with_theory:
            sign = _paper_sign(per_paper[p])
            if sign in ("+", "-", "0"):
                by_sign[sign].update(named[p])
        sides = [v for v in by_sign.values() if v]
        if len(sides) >= 2 and all(a.isdisjoint(b) for a, b in combinations(sides, 2)):
            params = {"by_sign": {k: sorted(v) for k, v in sorted(by_sign.items())}, "papers": papers}
            gaps.append(_gap(6, "theory_conflict", x, y, params, ev, len(papers),
                             "high" if len(papers) >= 3 else "medium"))
    return gaps


# ------------------------------------------------------------------ all together
def find_gaps(tests: List[Dict], contexts: Optional[Dict[str, str]] = None,
              pages: Optional[Iterable[Dict]] = None,
              paper_years: Optional[Dict[str, Optional[int]]] = None,
              types: Iterable[int] = MVP_TYPES,
              approved_citekeys: Optional[Iterable[str]] = None,
              theories: Optional[Dict[str, List[str]]] = None,
              paper_meta: Optional[Dict[str, Dict]] = None,
              n_library: Optional[int] = None) -> List[Dict]:
    """Run the chosen gap finders. Type 8 runs only when `pages` is given (or v5.1 author_gaps are in
    paper_meta), type 6 only when `theories` ({citekey: [theory names]}) is given.
    Small-library rules (FB-13, core/gaps_small.py) apply when n_library (papers in the library) is
    given and below SMALL_LIBRARY: conflicts need >= 3 papers on the native pair, untested-pair cards
    (2a bridge, 2b common_untested) are off, thin-evidence / missing-mechanism / method-audit /
    corpus-country / author-theme finders are on. A trait is never the Y of a gap (FB-12).
    Sorted by type, then score (high first), then X, Y, gap_id."""
    from core import gaps_small as gs
    from core.roles import is_trait
    types = set(types)
    small = n_library is not None and n_library < gs.SMALL_LIBRARY
    gaps: List[Dict] = []
    if 1 in types:
        conflicts = find_conflicting_evidence(tests, contexts)
        if small:
            direct = by_pair(t for t in tests if t.get("role") == "direct")
            conflicts = [g for g in conflicts if gs.conflict_allowed(direct.get((g["x"], g["y"]), []))[0]]
        gaps += conflicts
    if 2 in types:
        if small:
            gaps += find_moderator_coverage(tests)
            gaps += gs.find_thin_evidence(tests)
            gaps += gs.find_missing_mechanism(tests)
        else:
            gaps += find_knowledge_voids(tests)
    if 3 in types:
        gaps += find_context_gaps(tests, contexts)
        if paper_meta:
            gaps += gs.find_corpus_country(paper_meta)
    if 4 in types and paper_meta:
        gaps += gs.find_method_audit(paper_meta)
    if 5 in types:
        gaps += find_measurement_gaps(tests)
    if 6 in types:
        gaps += find_theory_gaps(tests, theories)
    if 8 in types:
        structured = {ck for ck, m in (paper_meta or {}).items() if m.get("author_gaps")}
        if structured:
            gaps += gs.find_author_gaps_v51({ck: paper_meta[ck] for ck in structured}, tests)[0]
        if pages is not None:
            keep = approved_citekeys if approved_citekeys is not None else {t["citekey"] for t in tests}
            keep = [ck for ck in keep if ck not in structured]   # regex only where v5.1 has no list
            gaps += find_author_stated_gaps(pages, tests, paper_years, keep)
    gaps = [g for g in gaps if not (g.get("y") and is_trait(g["y"]))]
    return sorted(gaps, key=lambda g: (g["type"], -g["score"], g["x"] or "", g["y"] or "", g["gap_id"]))


def conflict_notes(tests: List[Dict]) -> List[Dict]:
    """Pairs with mixed direct results that are NOT shown as conflict cards in a small library:
    [{x, y, reason (insufficient_replications | cross_theory_alias), papers}] (FB-13)."""
    from core import gaps_small as gs
    direct = by_pair(t for t in tests if t.get("role") == "direct")
    out = []
    for g in find_conflicting_evidence(tests):
        ok, why = gs.conflict_allowed(direct.get((g["x"], g["y"]), []))
        if not ok:
            out.append({"x": g["x"], "y": g["y"], "reason": why, "papers": g["params"]["papers"]})
    return out


def find_gaps_report(*args, **kwargs) -> Dict:
    """{'gaps': find_gaps(...), 'not_evaluable': NOT_EVALUABLE, 'summary': summary(gaps)}, plus
    'notes' (conflicts below the replication minimum) and 'readiness' (FB-22) when the library
    size is given."""
    gaps = find_gaps(*args, **kwargs)
    out = {"gaps": gaps, "not_evaluable": [dict(n) for n in NOT_EVALUABLE], "summary": summary(gaps)}
    tests = args[0] if args else kwargs.get("tests", [])
    if kwargs.get("n_library") is not None:
        from core import gaps_small as gs
        meta = kwargs.get("paper_meta") or {}
        out["notes"] = conflict_notes(tests)
        out["readiness"] = gs.readiness(kwargs["n_library"], meta, tests)
        out["author_links"] = gs.find_author_gaps_v51(
            {ck: m for ck, m in meta.items() if m.get("author_gaps")}, tests)[1]
    return out


def gaps_for_pair(gaps: Iterable[Dict], x: str, y: str) -> List[Dict]:
    """Gaps about one X -> Y cell of the gap map (for the 'ask the agent about this cell' button)."""
    return [g for g in gaps if g.get("x") == x and g.get("y") == y]


def summary(gaps: Iterable[Dict]) -> Dict[str, int]:
    """{'<type>:<reason_code>': count} - numbers only, for emit() / the UI."""
    return dict(Counter(f"{g['type']}:{g['reason_code']}" for g in gaps))


# ------------------------------------------------------------------ reading the database
def load_inputs(families: Optional[Dict[str, Dict]] = None, with_pages: bool = True) -> Dict:
    """Everything the finders need, read from core.db.DB_PATH (read only):
    {tests, skipped, contexts, paper_years, pages, approved_citekeys, theories}. Only approved relationships
    and confirmed variables are used (core.graph.build_tests). contexts come from
    paper_info.country_or_context in each paper's extraction_json."""
    import core.db as db
    from core.graph import build_tests
    from core.theory import paper_theories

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
    rels = db.approved_relationships()
    try:   # FB-53: papers labelled 'not supported' stay visible but are left out of the gap counts
        from core.support import excluded_citekeys
        excluded = excluded_citekeys()
    except sqlite3.Error:
        excluded = set()
    rels = [r for r in rels if r["citekey"] not in excluded]
    tests, skipped = build_tests(rels, db.list_variables(), paper_years, families)
    from core.gaps_small import load_paper_meta
    return {"tests": tests, "skipped": skipped, "contexts": contexts, "paper_years": paper_years,
            "pages": pages, "approved_citekeys": sorted({r["citekey"] for r in rels}),
            "theories": paper_theories(), "paper_meta": load_paper_meta(),
            "n_library": len(papers)}


def find_gaps_in_db(families: Optional[Dict[str, Dict]] = None, types: Iterable[int] = MVP_TYPES) -> Dict:
    """find_gaps_report() on the current database (core.db.DB_PATH)."""
    types = set(types)
    data = load_inputs(families, with_pages=8 in types)
    out = find_gaps_report(data["tests"], data["contexts"], data["pages"], data["paper_years"], types,
                           data["approved_citekeys"], data["theories"],
                           paper_meta=data["paper_meta"], n_library=data["n_library"])
    # FB-60 (redesign step 8): every gap is read as "In your N papers" - N = papers whose rows feed the finders
    out["n_library"] = data["n_library"]
    out["n_papers_used"] = len(data["approved_citekeys"])
    return out
