"""Tier 0 of the Gap Card pipeline: a closed-world Evidence Packet built by Python before any
LLM call. No LLM, no network, no database writes, no UI text.

Every piece of evidence gets a fixed id [E1], [E2], ... with: citekey, PDF page, x / y / m
construct, direction (POSITIVE / NEGATIVE / NON_SIGNIFICANT / NONLINEAR), effect_type (DIRECT /
INDIRECT / TOTAL / UNSPECIFIED / MODERATION, from the effect-separation sidecar store of
core/effect_store.py when available), sample context (country, method, sample size), method
design code, review state and the original quote. ALLOWED_CITEKEYS is the closed list of
papers the Writer may cite; core/citation_gate.py enforces it.

Inputs (all optional except the evidence):
  packet_from_rows(rows, x, y, m)        rows already in packet form (benchmark, tests)
  packet_from_gap(gap, labels, ...)      a candidate gap of core/gaps.py (its "evidence" list)
  packet_from_cell(cell, ...)            a cell of core/effect_contradictions.analyze_cells()
OpenAlex results for the Critic are packed separately with pack_openalex() -> [OA1], [OA2], ...
"""

import hashlib
import json
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence

from core.gap_card_schema import CANDIDATE_HINT, SCHEMA_VERSION

SIGN_TO_DIRECTION = {"+": "POSITIVE", "-": "NEGATIVE", "0": "NON_SIGNIFICANT", "~": "NONLINEAR"}
DIRECTION_SIGN = {v: k for k, v in SIGN_TO_DIRECTION.items()}
PACKET_EFFECT_TYPES = ("DIRECT", "INDIRECT", "TOTAL", "UNSPECIFIED", "MODERATION")
TRUSTED_VERIFY = ("VERIFIED", "PAGE_FIXED")
MARGINAL_P = (0.05, 0.10)      # p in this range = marginal result (reported as NON_SIGNIFICANT)
SMALL_SAMPLE = 50              # N below this = small sample
MAX_QUOTE_WORDS = 60

# Method design codes read from paper_info.main_method / method text. A missed match gives
# UNKNOWN ("missing is better than wrong").
METHOD_DESIGNS = ("CROSS_SECTIONAL_SELF_REPORT", "EXPERIMENT", "LONGITUDINAL", "ARCHIVAL", "QUALITATIVE",
                  "UNKNOWN")
_DESIGN_RULES = [
    ("EXPERIMENT", re.compile(r"experiment|randomi[sz]ed|vignette|a/b test|between-subjects|within-subjects", re.I)),
    ("LONGITUDINAL", re.compile(r"longitudinal|panel|multi-wave|time-lagged|diary", re.I)),
    ("ARCHIVAL", re.compile(r"archival|secondary data|log data|transaction|behavioral data|regression on .*data", re.I)),
    ("QUALITATIVE", re.compile(r"interview|case study|qualitative|grounded theory", re.I)),
    ("CROSS_SECTIONAL_SELF_REPORT", re.compile(r"survey|questionnaire|self-report|cross-sectional|pls-sem|\bsem\b", re.I)),
]


def method_design(text: Optional[str]) -> str:
    for code, rx in _DESIGN_RULES:
        if text and rx.search(text):
            return code
    return "UNKNOWN"


def _short(quote: Optional[str]) -> str:
    words = (quote or "").split()
    return " ".join(words[:MAX_QUOTE_WORDS]) + (" ..." if len(words) > MAX_QUOTE_WORDS else "")


def _norm_row(r: Dict) -> Dict:
    direction = r.get("direction") or SIGN_TO_DIRECTION.get(r.get("sign"), "NON_SIGNIFICANT")
    etype = (r.get("effect_type") or "UNSPECIFIED").upper()
    if etype not in PACKET_EFFECT_TYPES:
        etype = "UNSPECIFIED"
    ctx = dict(r.get("sample_context") or {})
    for k in ("country", "industry", "method", "sample_size"):
        if r.get(k) is not None and k not in ctx:
            ctx[k] = r[k]
    design = r.get("method_design") or method_design(ctx.get("method"))
    return {"citekey": r["citekey"], "page": r.get("page"), "year": r.get("year"),
            "x_construct": r.get("x") or r.get("x_construct"), "y_construct": r.get("y") or r.get("y_construct"),
            "m_construct": r.get("m") or r.get("m_construct") or r.get("mediator"),
            "direction": direction, "effect_type": etype,
            "sample_context": {k: ctx.get(k) for k in ("country", "industry", "method", "sample_size")
                               if ctx.get(k) not in (None, "")},
            "method_design": design if design in METHOD_DESIGNS else "UNKNOWN",
            "p_value": r.get("p_value"),
            "reviewed": bool(r.get("reviewed", True)),
            "verify_status": r.get("verify_status"),
            "row_no": r.get("row_no"),
            "quote": _short(r.get("quote")),
            "limitation_note": r.get("limitation_note")}


def derive_triads(evidence: Sequence[Dict]) -> List[Dict]:
    """Competitive suppression inside one paper: a DIRECT (or TOTAL) row X -> Y and an INDIRECT
    row X -> M -> Y of the same paper with opposite signs (Zhao, Lynch & Chen 2010)."""
    by_paper = defaultdict(list)
    for e in evidence:
        by_paper[e["citekey"]].append(e)
    out = []
    for ck, rows in by_paper.items():
        for d in rows:
            if d["effect_type"] not in ("DIRECT", "TOTAL") or d["direction"] not in ("POSITIVE", "NEGATIVE"):
                continue
            for i in rows:
                if i["effect_type"] != "INDIRECT" or i["direction"] not in ("POSITIVE", "NEGATIVE"):
                    continue
                if (i["x_construct"], i["y_construct"]) != (d["x_construct"], d["y_construct"]):
                    continue
                pattern = "COMPETITIVE" if i["direction"] != d["direction"] else "COMPLEMENTARY"
                out.append({"citekey": ck, "x": d["x_construct"], "m": i["m_construct"], "y": d["y_construct"],
                            "direct_sign": DIRECTION_SIGN[d["direction"]],
                            "indirect_sign": DIRECTION_SIGN[i["direction"]],
                            "direct_source": d["effect_type"], "pattern": pattern,
                            "evidence_ids": [d["evidence_id"], i["evidence_id"]]})
    return out


def _flag_triads(triads: Iterable[Dict]) -> List[Dict]:
    out = []
    for t in triads:
        t = dict(t)
        pattern = (t.get("pattern") or t.get("mediation_pattern") or "").upper()
        t["pattern"] = pattern
        t["flag"] = "COMPETITIVE_SUPPRESSION" if pattern in ("COMPETITIVE", "COMPETITIVE_SUPPRESSION") else None
        out.append(t)
    return out


def _p_marginal(p) -> bool:
    try:
        return MARGINAL_P[0] < float(p) <= MARGINAL_P[1]
    except (TypeError, ValueError):
        return False


def _small(n) -> bool:
    try:
        return int(n) < SMALL_SAMPLE
    except (TypeError, ValueError):
        return False


def packet_stats(evidence: Sequence[Dict]) -> Dict:
    papers = sorted({e["citekey"] for e in evidence})
    reviewed = sorted({e["citekey"] for e in evidence
                       if all(x["reviewed"] for x in evidence if x["citekey"] == e["citekey"])})
    countries = sorted({str(e["sample_context"].get("country")) for e in evidence
                        if e["sample_context"].get("country")})
    designs = {e["citekey"]: e["method_design"] for e in evidence}
    known = [d for d in designs.values() if d != "UNKNOWN"]
    pair_dirs = defaultdict(set)
    for e in evidence:
        if e["effect_type"] in ("DIRECT", "TOTAL", "UNSPECIFIED"):
            pair_dirs[f"{e['x_construct']} -> {e['y_construct']}"].add(e["direction"])
    return {"n_evidence": len(evidence), "n_papers": len(papers), "papers": papers,
            "n_reviewed_papers": len(reviewed), "reviewed_share": round(len(reviewed) / len(papers), 3) if papers else 0.0,
            "n_trusted_quotes": sum(1 for e in evidence if e.get("verify_status") in TRUSTED_VERIFY),
            "countries": countries, "n_contexts": len(countries),
            "designs": designs,
            "all_cross_sectional_self_report": bool(known) and len(known) == len(designs)
                                              and all(d == "CROSS_SECTIONAL_SELF_REPORT" for d in known),
            "marginal_results": sum(1 for e in evidence if _p_marginal(e.get("p_value"))),
            "small_samples": sum(1 for e in evidence if _small(e["sample_context"].get("sample_size"))),
            "directions_by_pair": {k: sorted(v) for k, v in pair_dirs.items()}}


def packet_from_rows(rows: Sequence[Dict], x: str, y: str, m: Optional[str] = None,
                     candidate_gap_type=None, triads: Optional[Iterable[Dict]] = None,
                     author_statements: Optional[Iterable[Dict]] = None,
                     construct_synonyms: Optional[Dict[str, List[str]]] = None,
                     packet_id: Optional[str] = None) -> Dict:
    """The packet. Rows keep their order; ids are E1..En in that order."""
    evidence = []
    for i, r in enumerate(rows, 1):
        e = _norm_row(r)
        e = {"evidence_id": f"E{i}", **e}
        evidence.append(e)
    tri = _flag_triads(triads if triads is not None else derive_triads(evidence))
    stats = packet_stats(evidence)
    if isinstance(candidate_gap_type, int):
        candidate_gap_type = CANDIDATE_HINT.get(candidate_gap_type)
    constructs = sorted({c for e in evidence for c in (e["x_construct"], e["y_construct"], e["m_construct"]) if c}
                        | {c for c in (x, y, m) if c})
    body = {"target": {"x": x, "y": y, "m_or_mod": m}, "evidence": evidence}
    pid = packet_id or "pk_" + hashlib.sha256(json.dumps(body, sort_keys=True, default=str)
                                             .encode("utf-8")).hexdigest()[:16]
    return {"packet_id": pid, "schema_version": SCHEMA_VERSION,
            "target": {"x": x, "y": y, "m_or_mod": m},
            "candidate_gap_type": candidate_gap_type,
            "allowed_citekeys": stats["papers"],
            "allowed_evidence_ids": [e["evidence_id"] for e in evidence],
            "constructs": constructs,
            "construct_synonyms": construct_synonyms or {},
            "evidence": evidence,
            "mediation_triads": tri,
            "author_statements": [{"citekey": a.get("citekey"), "page": a.get("page"), "quote": _short(a.get("quote"))}
                                  for a in (author_statements or [])],
            "stats": stats,
            "flags": {"single_source": stats["n_papers"] == 1,
                      "has_competitive_suppression": any(t["flag"] == "COMPETITIVE_SUPPRESSION" for t in tri),
                      "all_cross_sectional_self_report": stats["all_cross_sectional_self_report"],
                      "has_marginal_or_small_sample": bool(stats["marginal_results"] or stats["small_samples"]),
                      "has_unreviewed": stats["n_reviewed_papers"] < stats["n_papers"]}}


def _effect_of(t: Dict, labels: Optional[Dict]) -> str:
    lab = (labels or {}).get((t.get("citekey"), t.get("row_no")))
    if lab and lab.get("effect_type"):
        return lab["effect_type"].upper()
    if t.get("role") == "moderation":
        return "MODERATION"
    if t.get("role") == "mediation":
        return "INDIRECT"
    return "UNSPECIFIED"


def _row_from_test(t: Dict, effect_type: str, paper_info: Optional[Dict[str, Dict]]) -> Dict:
    info = (paper_info or {}).get(t.get("citekey")) or {}
    from core.gaps import parse_country
    country = parse_country(info.get("country_or_context")) if info.get("country_or_context") else None
    return {"citekey": t.get("citekey"), "page": t.get("page"), "year": t.get("year"), "row_no": t.get("row_no"),
            "x": t.get("x"), "y": t.get("y"), "m": t.get("mediator"),
            "sign": t.get("sign"), "effect_type": effect_type, "quote": t.get("quote"),
            "verify_status": t.get("verify_status"),
            "reviewed": t.get("verify_status") in TRUSTED_VERIFY,
            "country": None if country in (None, "unknown") else country,
            "method": info.get("main_method") or None, "sample_size": info.get("sample_size") or None}


def packet_from_gap(gap: Dict, labels: Optional[Dict] = None, paper_info: Optional[Dict[str, Dict]] = None,
                    triads: Optional[Iterable[Dict]] = None, **kw) -> Dict:
    """Packet for one candidate gap of core/gaps.py. Author statements (type 8) go to
    author_statements, tests to evidence."""
    ev = gap.get("evidence") or []
    tests = [e for e in ev if e.get("role") != "author_statement"]
    stmts = [e for e in ev if e.get("role") == "author_statement"]
    rows = [_row_from_test(t, _effect_of(t, labels), paper_info) for t in tests]
    params = gap.get("params") or {}
    m = params.get("moderator") or ((params.get("bridges") or [{}])[0].get("via") if params.get("bridges") else None)
    hint = CANDIDATE_HINT.get(gap.get("type"))
    if gap.get("reason_code") == "moderator_coverage":
        hint = "MODERATOR_GAP"
    return packet_from_rows(rows, gap.get("x") or "", gap.get("y") or "", m, hint, triads, stmts,
                            packet_id="pk_" + hashlib.sha256(str(gap.get("gap_id")).encode()).hexdigest()[:16], **kw)


def packet_from_cell(cell: Dict, paper_info: Optional[Dict[str, Dict]] = None, years: Optional[Dict] = None,
                     **kw) -> Dict:
    """Packet for one effect-separated gap-map cell (core/effect_contradictions.analyze_cells)."""
    rows = []
    for r in cell.get("rows") or []:
        t = dict(r, x=cell["x"], y=cell["y"], year=(years or {}).get(r.get("citekey")))
        rows.append(_row_from_test(t, (r.get("effect_type") or "UNSPECIFIED").upper(), paper_info))
    hint = {"TRUE_CONTRADICTION": "TRUE_CONTRADICTION", "SUPPRESSION_MECHANISM": "SUPPRESSION_MECHANISM"}.get(
        cell.get("status"))
    triads = [dict(p, pattern=p.get("pattern")) for p in cell.get("patterns") or []]
    return packet_from_rows(rows, cell["x"], cell["y"], None, hint, triads, **kw)


# ------------------------------------------------------------------ prompt views
def writer_view(packet: Dict) -> Dict:
    """What the Writer sees (no internal row numbers)."""
    keep = ("evidence_id", "citekey", "page", "year", "x_construct", "y_construct", "m_construct", "direction",
            "effect_type", "sample_context", "method_design", "p_value", "reviewed", "quote", "limitation_note")
    return {"target": packet["target"], "constructs": packet["constructs"],
            "evidence": [{k: e.get(k) for k in keep if e.get(k) not in (None, "", {})} for e in packet["evidence"]],
            "author_statements": packet["author_statements"],
            "stats": {k: packet["stats"][k] for k in ("n_papers", "n_reviewed_papers", "countries",
                                                       "all_cross_sectional_self_report", "marginal_results",
                                                       "small_samples")}}


def evidence_summary(packet: Dict) -> Dict:
    """Short source summary for the Critic (Stage B)."""
    return {"target": packet["target"], "n_papers": packet["stats"]["n_papers"],
            "papers": packet["allowed_citekeys"], "countries": packet["stats"]["countries"],
            "designs": sorted(set(packet["stats"]["designs"].values())),
            "years": sorted({e["year"] for e in packet["evidence"] if e.get("year")}),
            "flags": packet["flags"]}


# ------------------------------------------------------------------ OpenAlex for the Critic
def pack_openalex(works: Sequence[Dict], limit: int = 8) -> List[Dict]:
    """OpenAlex works (API JSON or candidate rows) -> [{oa_id OA1.., openalex_id, doi, year,
    title, abstract, abstract_status OK|MISSING, first_author, cited_by_count}]."""
    from core.openalex import abstract_text, normalize_doi, short_id
    out = []
    for i, w in enumerate(list(works)[:limit], 1):
        abstract = w.get("abstract") or abstract_text(w.get("abstract_inverted_index")) or ""
        authors = w.get("authorships") or []
        first = w.get("first_author") or (((authors[0] or {}).get("author") or {}).get("display_name")
                                          if authors else None)
        out.append({"oa_id": f"OA{i}", "openalex_id": short_id(w.get("id") or w.get("openalex_id")),
                    "doi": normalize_doi(w.get("doi") or "") if w.get("doi") else None,
                    "year": w.get("publication_year") or w.get("year"),
                    "title": w.get("display_name") or w.get("title") or "",
                    "abstract": abstract.strip(),
                    "abstract_status": "OK" if abstract.strip() else "MISSING",
                    "first_author": first, "cited_by_count": w.get("cited_by_count")})
    return out


def fallback_queries(packet: Dict, card: Optional[Dict] = None, max_queries: int = 3) -> List[str]:
    """Deterministic OpenAlex queries from the target constructs (+ synonyms): used when the
    Stage A query builder is skipped or returns nothing."""
    t = dict(packet["target"])
    if card:
        tc = ((card.get("title_and_gap_type") or {}).get("target_constructs") or {})
        t.update({k: v for k, v in tc.items() if v})
    x, y, m = t.get("x"), t.get("y"), t.get("m_or_mod")
    syn = packet.get("construct_synonyms") or {}
    queries = [" ".join(s for s in (x, y, m) if s)]
    xs, ys = (syn.get(x) or [])[:1], (syn.get(y) or [])[:1]
    if xs or ys:
        queries.append(" ".join([(xs or [x])[0], (ys or [y])[0]] + ([m] if m else [])))
    queries.append(f"{x} {y}")
    seen, out = set(), []
    for q in queries:
        q = " ".join(q.split())
        if q and q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out[:max_queries]
