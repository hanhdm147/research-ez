"""Gap finders for a SMALL library (10-30 papers): FB-13, FB-15, FB-22 (A3 + A5). No LLM, no UI text.

The count rules of core/gaps.py were written for a large graph. On 8-20 papers most pairs are seen
once, so "untested pair" cards are mostly implausible and conflicts rest on 2 papers. The external
review (2026-12-03, part 2) gave rules of thumb, kept here as constants:

  method / outcome audit   >= 5 coded papers and > 75% one design / cross-sectional / outcome class
  author-stated theme      the same theme named by >= 2 papers
  missing mechanism        >= 2 papers test X -> Y directly and no paper tests a mediator of it
  context dominance        >= 8 coded papers, > 70% of them from one country
  conflict                 >= 3 papers on the same NATIVE pair (fewer: an "insufficient replications"
                           note, never a gap card); never across a cross-theory alias (core/roles.py)
  untested pairs (2a, 2b)  off below 30 papers; the agent offers a "check this pair" lookup instead

New finders (all return gaps in the format of core.gaps._gap):
  type 2 thin_evidence      a pair tested by 1-2 papers, with its direct / mediated / moderated tests
                            side by side (FB-15: the evidence pack)
  type 2 missing_mechanism  a replicated direct X -> Y without any mediation row on it
  type 2 pair_lookup        built on demand for an X -> Y the user names (no rule, just the pack)
  type 4 design_dominance / cross_sectional / intention_only   (method and outcome audit, paper level)
  type 3 corpus_country     context dominance over the whole library
  type 8 author_theme       author-stated limitations / future research (prompt v5.1 author_gaps)
                            grouped by theme across >= 2 papers, linked to constructs
  type 8 author_stated      one structured author statement (v5.1) linked to constructs
readiness() says which gap kinds the library can support now (FB-22 strip).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

from core.gaps import _gap, _papers, by_pair, counted_tests, evidence
from core.normalize import norm_text
from core.roles import cross_theory_partner, is_trait

SMALL_LIBRARY = 30            # below this many papers: no 2a / 2b untested-pair cards
AUDIT_MIN_PAPERS = 5
AUDIT_SHARE = 0.75
THEME_MIN_PAPERS = 2
MECHANISM_MIN_PAPERS = 2
CONTEXT_MIN_PAPERS = 8
CONTEXT_CORPUS_SHARE = 0.70
CONFLICT_MIN_PAPERS = 3
THIN_MAX_PAPERS = 2
LINK_MATCH = 85               # rapidfuzz score: an author statement names a construct
THEMES = ("method", "sample_context", "construct", "theory", "outcome", "other")


# ------------------------------------------------------------------ FB-15: evidence pack
def evidence_pack(tests: Iterable[Dict], x: str, y: str) -> Dict:
    """Every library row about X -> Y, counted apart (FB-15):
    direct (X -> Y), mediated (X -> [M] -> Y, the mediator named), moderated (X -> Y moderated by W),
    legs (X -> M and M -> Y tested as direct rows: an indirect path built from separate tests).
    Each item: citekey, page, sign, role, mediator / moderators, hypothesis id, quote."""
    tests = list(tests)

    def item(t):
        return {"citekey": t.get("citekey"), "page": t.get("page"), "sign": t.get("sign"), "role": t.get("role"),
                "mediator": t.get("mediator"), "moderators": list(t.get("moderators") or []),
                "hypothesis_id": t.get("hypothesis_id"), "quote": t.get("quote") or "",
                "verify_status": t.get("verify_status"), "group_note": t.get("group_note")}

    pair = [t for t in tests if t.get("x") == x and t.get("y") == y]
    direct = [item(t) for t in pair if t.get("role") == "direct"]
    mediated = [item(t) for t in pair if t.get("role") == "mediation"]
    moderated = [item(t) for t in pair if t.get("role") == "moderation"]
    legs = []
    firsts = defaultdict(list)
    for t in tests:
        if t.get("role") == "direct" and t.get("x") == x and t.get("y") not in (x, y):
            firsts[t["y"]].append(t)
    for t in tests:
        if t.get("role") == "direct" and t.get("y") == y and t.get("x") in firsts:
            legs.append({"via": t["x"], "x_m": [item(a) for a in firsts[t["x"]]], "m_y": [item(t)]})
    return {"x": x, "y": y, "direct": direct, "mediated": mediated, "moderated": moderated, "legs": legs,
            "counts": {"direct": len(direct), "mediated": len(mediated), "moderated": len(moderated),
                       "legs": len(legs)},
            "papers": sorted({i["citekey"] for i in direct + mediated + moderated if i["citekey"]})}


def pack_evidence(pack: Dict) -> List[Dict]:
    """The pack as gap evidence entries (citations need citekey, page and quote)."""
    out = []
    for key in ("direct", "mediated", "moderated"):
        for i in pack[key]:
            out.append({**i, "x": pack["x"], "y": pack["y"]})
    return out


def pair_lookup(tests: List[Dict], x: str, y: str) -> Optional[Dict]:
    """Type 2 'pair_lookup' for a pair the user names: what the library holds about it (FB-13
    replacement of the untested-pair cards). None when the library has no row at all about it."""
    pack = evidence_pack(tests, x, y)
    ev = pack_evidence(pack)
    if not ev:
        return None
    params = {"counts": pack["counts"], "papers": pack["papers"]}
    g = _gap(2, "pair_lookup", x, y, params, ev, 10.0, "medium" if len(pack["papers"]) >= 2 else "low")
    g["pack"] = pack
    return g


# ------------------------------------------------------------------ pair-level finders
def find_thin_evidence(tests: List[Dict], max_papers: int = THIN_MAX_PAPERS) -> List[Dict]:
    """Pairs whose DIRECT tests come from 1..max_papers papers, with their mediated / moderated
    tests side by side. Only pairs whose X or Y is used by >= 2 papers (central constructs), and
    never with a trait as Y."""
    papers_of = defaultdict(set)
    for t in tests:
        papers_of[t["x"]].add(t["citekey"])
        papers_of[t["y"]].add(t["citekey"])
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        n = len(_papers(ts))
        if not 1 <= n <= max_papers or is_trait(y):
            continue
        if len(papers_of[x]) < 2 and len(papers_of[y]) < 2:
            continue
        pack = evidence_pack(tests, x, y)
        params = {"counts": pack["counts"], "papers": pack["papers"], "n_direct_papers": n}
        gaps.append(_gap(2, "thin_evidence", x, y, params, pack_evidence(pack),
                         len(papers_of[x]) + len(papers_of[y]) - n, "low" if n == 1 else "medium"))
    return gaps


def find_missing_mechanism(tests: List[Dict], min_papers: int = MECHANISM_MIN_PAPERS) -> List[Dict]:
    """A direct X -> Y replicated by >= min_papers papers, with no mediation row on X -> Y."""
    mediated = {(t["x"], t["y"]) for t in tests if t.get("role") == "mediation"}
    gaps = []
    for (x, y), ts in by_pair(counted_tests(tests)).items():
        papers = _papers(ts)
        if len(papers) < min_papers or (x, y) in mediated or is_trait(y):
            continue
        signs = Counter(t["sign"] for t in ts)
        params = {"papers": papers, "signs": dict(signs)}
        gaps.append(_gap(2, "missing_mechanism", x, y, params, [evidence(t) for t in ts], len(papers),
                         "high" if len(papers) >= 3 else "medium"))
    return gaps


def conflict_allowed(ts: Sequence[Dict], min_papers: int = CONFLICT_MIN_PAPERS) -> Tuple[bool, str]:
    """(may a conflict card fire, reason code when not). Needs >= min_papers papers on the same
    native pair, and no cross-theory alias inside the pair (family level can join e.g. effort
    expectancy and perceived ease of use: their disagreement is not a conflict)."""
    natives_x = {t.get("x_construct") or t["x"] for t in ts}
    natives_y = {t.get("y_construct") or t["y"] for t in ts}
    for group in (natives_x, natives_y):
        g = sorted(group)
        if any(cross_theory_partner(a, b) for i, a in enumerate(g) for b in g[i + 1:]):
            return False, "cross_theory_alias"
    per_native = Counter((t.get("x_construct") or t["x"], t.get("y_construct") or t["y"]) for t in ts)
    papers_native = defaultdict(set)
    for t in ts:
        papers_native[(t.get("x_construct") or t["x"], t.get("y_construct") or t["y"])].add(t["citekey"])
    if not per_native or max(len(p) for p in papers_native.values()) < min_papers:
        return False, "insufficient_replications"
    return True, ""


# ------------------------------------------------------------------ paper-level finders
def _paper_ev(citekeys: Iterable[str], meta: Dict[str, Dict], field: str) -> List[Dict]:
    """Evidence entries for a paper-level gap: one per paper, quote = the coded value (no page)."""
    return [{"citekey": ck, "page": None, "quote": f"{field}: {meta[ck].get(field)}", "role": "paper_meta"}
            for ck in sorted(citekeys)]


def find_method_audit(meta: Dict[str, Dict], min_papers: int = AUDIT_MIN_PAPERS,
                      share: float = AUDIT_SHARE) -> List[Dict]:
    """Type 4 over the coded papers ({citekey: {design, cross_sectional, outcome_class, country}}):
    design_dominance  > share of the papers use one design (e.g. 8 / 8 SURVEY_SEM)
    cross_sectional   > share of the papers with a known value are cross-sectional
    intention_only    > share of the papers measure intention and none measures actual behaviour"""
    gaps = []
    designs = {ck: m.get("design") for ck, m in meta.items() if m.get("design")}
    if len(designs) >= min_papers:
        top, n = Counter(designs.values()).most_common(1)[0]
        if n / len(designs) > share:
            ps = [ck for ck, d in designs.items() if d == top]
            gaps.append(_gap(4, "design_dominance", None, None,
                             {"design": top, "n": n, "n_coded": len(designs), "share": round(n / len(designs), 2),
                              "papers": sorted(ps)}, _paper_ev(ps, meta, "design"), n, "high"))
    cs = {ck: m.get("cross_sectional") for ck, m in meta.items() if m.get("cross_sectional") is not None}
    if len(cs) >= min_papers:
        n = sum(1 for v in cs.values() if v)
        if n / len(cs) > share:
            ps = [ck for ck, v in cs.items() if v]
            gaps.append(_gap(4, "cross_sectional", None, None,
                             {"n": n, "n_coded": len(cs), "share": round(n / len(cs), 2), "papers": sorted(ps)},
                             _paper_ev(ps, meta, "cross_sectional"), n, "high"))
    oc = {ck: set(m.get("outcome_class") or []) for ck, m in meta.items() if m.get("outcome_class")}
    if len(oc) >= min_papers:
        intention = [ck for ck, v in oc.items() if "intention" in v or "purchase" in v or "wom" in v]
        behaviour = [ck for ck, v in oc.items() if "behaviour" in v]
        if len(intention) / len(oc) > share and not behaviour:
            gaps.append(_gap(4, "intention_only", None, None,
                             {"n": len(intention), "n_coded": len(oc), "n_behaviour": 0,
                              "share": round(len(intention) / len(oc), 2), "papers": sorted(intention)},
                             _paper_ev(intention, meta, "outcome_class"), len(intention), "high"))
    return gaps


def find_corpus_country(meta: Dict[str, Dict], min_papers: int = CONTEXT_MIN_PAPERS,
                        share: float = CONTEXT_CORPUS_SHARE) -> List[Dict]:
    """Type 3 'corpus_country': > share of the coded papers collected data in one country."""
    from core.gaps import parse_country
    countries = {}
    for ck, m in meta.items():
        c = parse_country(m.get("country"))
        if c not in ("unknown", "multiple", ""):
            countries[ck] = c
    if len(countries) < min_papers:
        return []
    top, n = Counter(countries.values()).most_common(1)[0]
    if n / len(countries) <= share:
        return []
    ps = [ck for ck, c in countries.items() if c == top]
    return [_gap(3, "corpus_country", None, None,
                 {"country": top, "n": n, "n_coded": len(countries), "share": round(n / len(countries), 2),
                  "papers": sorted(ps)}, _paper_ev(ps, meta, "country"), n, "high")]


# ------------------------------------------------------------------ author-stated (v5.1)
def link_constructs(statement: Dict, nodes: Iterable[str], raw_names: Optional[Dict[str, str]] = None) -> List[str]:
    """Graph constructs an author statement is about: the AI's construct list of the statement and
    its sentence, matched to node names (and raw variable names -> node) with rapidfuzz."""
    raw_names = raw_names or {}
    names = [str(c) for c in statement.get("constructs") or [] if str(c).strip()]
    sentence = norm_text(statement.get("quote"))
    found = []
    for node in nodes:
        n = norm_text(node)
        if len(n) < 4:
            continue
        hit = n in sentence or any(fuzz.token_set_ratio(n, norm_text(c)) >= LINK_MATCH for c in names)
        if hit and node not in found:
            found.append(node)
    for raw, node in raw_names.items():
        if node not in found and len(raw) >= 4 and (raw in sentence or
                                                    any(fuzz.ratio(raw, norm_text(c)) >= LINK_MATCH for c in names)):
            found.append(node)
    return found


def _sid(citekey: str, page, quote: str) -> str:
    return hashlib.sha1(f"{citekey}|{page}|{norm_text(quote)}".encode("utf-8")).hexdigest()[:12]


def find_author_gaps_v51(meta: Dict[str, Dict], tests: List[Dict],
                         min_papers: int = THEME_MIN_PAPERS) -> Tuple[List[Dict], Dict]:
    """Type 8 from the structured author_gaps of prompt v5.1. Returns (gaps, stats):
    one 'author_theme' gap per theme named by >= min_papers papers, and one 'author_stated' gap per
    statement linked to >= 1 construct. stats = {statements, linked, link_rate} for the A5 test."""
    nodes = sorted({t["x"] for t in tests} | {t["y"] for t in tests})
    raw_names = {}
    for t in tests:
        for raw, node in ((t.get("raw_iv"), t["x"]), (t.get("raw_dv"), t["y"])):
            if raw:
                raw_names[norm_text(raw)] = node
    by_theme: Dict[str, List[Dict]] = defaultdict(list)
    gaps, n_all, n_linked = [], 0, 0
    for ck, m in sorted(meta.items()):
        for s in m.get("author_gaps") or []:
            n_all += 1
            linked = link_constructs(s, nodes, raw_names)
            theme = s.get("theme") if s.get("theme") in THEMES else "other"
            entry = {"citekey": ck, "page": s.get("page"), "quote": s.get("quote") or "", "role": "author_statement",
                     "kind": s.get("kind"), "theme": theme, "linked": linked}
            by_theme[theme].append(entry)
            if linked:
                n_linked += 1
                x = linked[0]
                y = linked[1] if len(linked) > 1 else None
                g = _gap(8, "author_stated", x, y, {"mentioned": linked, "theme": theme, "kind": s.get("kind"),
                                                    "statement_citekey": ck, "year": m.get("year")},
                         [entry], 2 + len(linked) / 10, "medium")
                g["gap_id"] = f"8:v51:{_sid(ck, s.get('page'), s.get('quote') or '')}"
                gaps.append(g)
    for theme, entries in sorted(by_theme.items()):
        papers = sorted({e["citekey"] for e in entries})
        if len(papers) < min_papers or theme == "other":
            continue
        mentioned = sorted({c for e in entries for c in e["linked"]})
        g = _gap(8, "author_theme", None, None,
                 {"theme": theme, "papers": papers, "n_statements": len(entries), "mentioned": mentioned},
                 entries, len(papers) * 2, "high" if len(papers) >= 3 else "medium", key=theme)
        gaps.append(g)
    stats = {"statements": n_all, "linked": n_linked,
             "link_rate": round(n_linked / n_all, 2) if n_all else 0.0}
    return gaps, stats


# ------------------------------------------------------------------ FB-22 readiness
def readiness(n_papers: int, meta: Dict[str, Dict], tests: List[Dict]) -> Dict:
    """Which gap kinds the library supports now, with the numbers behind each answer:
    {kind: {"ready": bool, ...numbers}} for method, author, mechanism, thin, conflict, untested,
    context. Codes and numbers only."""
    pairs = by_pair(counted_tests(tests))
    pair_papers = [len(_papers(ts)) for ts in pairs.values()]
    coded = sum(1 for m in meta.values() if m.get("design") or m.get("outcome_class"))
    with_gaps = sum(1 for m in meta.values() if m.get("author_gaps"))
    countries = sum(1 for m in meta.values() if m.get("country"))
    return {
        "method": {"ready": coded >= AUDIT_MIN_PAPERS, "n": coded, "need": AUDIT_MIN_PAPERS},
        "author": {"ready": with_gaps >= THEME_MIN_PAPERS, "n": with_gaps, "need": THEME_MIN_PAPERS},
        "mechanism": {"ready": any(n >= MECHANISM_MIN_PAPERS for n in pair_papers),
                      "n": sum(1 for n in pair_papers if n >= MECHANISM_MIN_PAPERS), "need": MECHANISM_MIN_PAPERS},
        "thin": {"ready": bool(pair_papers), "n": sum(1 for n in pair_papers if 1 <= n <= THIN_MAX_PAPERS),
                 "need": 1},
        "conflict": {"ready": any(n >= CONFLICT_MIN_PAPERS for n in pair_papers),
                     "n": sum(1 for n in pair_papers if n >= CONFLICT_MIN_PAPERS), "need": CONFLICT_MIN_PAPERS},
        "untested": {"ready": n_papers >= SMALL_LIBRARY, "n": n_papers, "need": SMALL_LIBRARY},
        "context": {"ready": countries >= CONTEXT_MIN_PAPERS, "n": countries, "need": CONTEXT_MIN_PAPERS},
    }


def load_paper_meta(citekeys: Optional[Iterable[str]] = None) -> Dict[str, Dict]:
    """{citekey: {design, cross_sectional, outcome_class, country, author_gaps, year, theories}}
    from the papers table (filled by db.mark_extracted / paper_tccm). Analyzed papers only."""
    import core.db as db
    keep = set(citekeys) if citekeys is not None else None
    conn = db.get_connection()
    try:
        rows = conn.execute("SELECT citekey, year, design, cross_sectional, outcome_class, country, author_gaps, "
                            "theories, extraction_json IS NOT NULL FROM papers").fetchall()
    finally:
        conn.close()
    out = {}
    for ck, year, design, cs, oc, country, ag, th, extracted in rows:
        if not extracted or (keep is not None and ck not in keep):
            continue

        def js(v):
            try:
                return json.loads(v) if v else []
            except ValueError:
                return []
        out[ck] = {"year": year, "design": design, "cross_sectional": None if cs is None else bool(cs),
                   "outcome_class": js(oc), "country": country, "author_gaps": js(ag), "theories": js(th)}
    return out
