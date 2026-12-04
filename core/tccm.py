"""TCCM / concept matrix of the library (FB-21, A4). No LLM, no UI text.

TCCM = Theory, Context, Characteristics, Methodology (Paul & Rosado-Serrano 2019), the usual frame of
a structured review. One row per analyzed paper, built only from what the extraction stored on the
papers table (prompt v5.1: design, theories, controls, country, sample_n, data_year, cross_sectional,
outcome_class) and from the library rows (constructs by role). Counts per column feed the method /
context gap finders of core/gaps_small.py and the A4 acceptance test (counts sum to N papers).
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Dict, Iterable, List, Optional

COLUMNS = ("citekey", "year", "theory", "country", "sample_n", "data_year", "design", "cross_sectional",
           "outcome_class", "controls", "antecedents", "mediators", "moderators", "outcomes")
COUNT_COLUMNS = ("theory", "country", "design", "cross_sectional", "outcome_class")
UNKNOWN = "unknown"


def _js(value) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    try:
        out = json.loads(value)
        return [str(v) for v in out] if isinstance(out, list) else [str(out)]
    except (ValueError, TypeError):
        return [str(value)]


def paper_rows(papers: Iterable[Dict], tests: Iterable[Dict] = (), theory_names: Optional[Dict[str, List[str]]] = None,
               overrides: Optional[Dict[str, str]] = None) -> List[Dict]:
    """One TCCM row per analyzed paper. papers: rows of the papers table (design, theories, ...).
    tests: construct-level tests (core.graph.build_tests) for the constructs by role.
    theory_names: {citekey: merged theory names} (core.theory.paper_theories), else the raw list."""
    from core.roles import assign_roles
    edges: Dict[str, list] = {}
    named: Dict[str, Dict[str, set]] = {}
    for t in tests:
        ck = t["citekey"]
        e = edges.setdefault(ck, [])
        d = named.setdefault(ck, {"mediators": set(), "moderators": set()})
        e.append((t["x"], t["y"]))
        if t.get("mediator"):
            d["mediators"].add(t["mediator"])
            e += [(t["x"], t["mediator"]), (t["mediator"], t["y"])]
        d["moderators"].update(t.get("moderators") or [])
    # FB-58: roles with the three-tier [M->O] rule (a dual construct is in mediators AND outcomes)
    by_paper = {ck: assign_roles(e, named[ck]["mediators"], named[ck]["moderators"], overrides) for ck, e in edges.items()}
    rows = []
    for p in papers:
        if not p.get("extraction_json") and not p.get("extracted_at") and not p.get("design"):
            continue
        ck = p["citekey"]
        cons = by_paper.get(ck, {})
        cs = p.get("cross_sectional")
        rows.append({
            "citekey": ck, "year": p.get("year"),
            "theory": (theory_names or {}).get(ck) or _js(p.get("theories")),
            "country": [c.strip() for c in str(p.get("country") or "").replace(" and ", ";").split(";") if c.strip()],
            "sample_n": p.get("sample_n"), "data_year": p.get("data_year"),
            "design": p.get("design") or UNKNOWN,
            "cross_sectional": UNKNOWN if cs is None else ("yes" if cs else "no"),
            "outcome_class": _js(p.get("outcome_class")),
            "controls": _js(p.get("controls")),
            "antecedents": sorted(cons.get("antecedents", set())),
            "mediators": sorted(cons.get("mediators", set())),
            "moderators": sorted(cons.get("moderators", set())),
            "outcomes": sorted(cons.get("outcomes", set())),
            "dual": sorted(cons.get("dual", set())),
        })
    return sorted(rows, key=lambda r: (r["year"] or 0, r["citekey"]))


def counts(rows: List[Dict]) -> Dict[str, List[Dict]]:
    """{column: [{"value", "n"}]} for COUNT_COLUMNS. Single-valued columns sum to N papers (a paper
    without a value counts as 'unknown'); list columns count each paper once per distinct value, plus
    'unknown' for papers with an empty list, so the 'papers covered' also adds up to N."""
    out = {}
    for col in COUNT_COLUMNS:
        c: Counter = Counter()
        for r in rows:
            v = r.get(col)
            if isinstance(v, list):
                if not v:
                    c[UNKNOWN] += 1
                for item in dict.fromkeys(v):
                    c[item] += 1
            else:
                c[v if v not in (None, "") else UNKNOWN] += 1
        out[col] = [{"value": k, "n": n} for k, n in sorted(c.items(), key=lambda kv: (-kv[1], str(kv[0])))]
    return out


def coverage(rows: List[Dict]) -> Dict[str, int]:
    """Papers with a known value per counted column (the rest is 'unknown')."""
    out = {}
    for col in COUNT_COLUMNS:
        out[col] = sum(1 for r in rows if (r.get(col) if isinstance(r.get(col), list) else r.get(col) not in (None, "", UNKNOWN)))
    return out


def construct_matrix(rows: List[Dict]) -> Dict:
    """Papers x constructs: {"constructs": [...], "cells": {citekey: {construct: role letter}}} with
    A = antecedent, M = mediator, W = moderator, O = outcome."""
    cells: Dict[str, Dict[str, str]] = {}
    names = set()
    for r in rows:
        row = {}
        for col, letter in (("antecedents", "A"), ("mediators", "M"), ("moderators", "W"), ("outcomes", "O")):
            for c in r[col]:
                row[c] = row.get(c, "") + letter
                names.add(c)
        cells[r["citekey"]] = row
    return {"constructs": sorted(names, key=lambda n: (-sum(1 for v in cells.values() if n in v), n.lower())),
            "cells": cells}


def load_tccm() -> Dict:
    """TCCM rows, counts and construct matrix of the current database (read only)."""
    import sqlite3

    import core.db as db
    from core.evidence import load_tests
    from core.theory import paper_theories
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        papers = [dict(r) for r in conn.execute(
            "SELECT citekey, year, design, theories, controls, country, sample_n, data_year, cross_sectional, "
            "outcome_class, extracted_at, extraction_json IS NOT NULL AS extraction_json FROM papers")]
    finally:
        conn.close()
    tests, _ = load_tests()
    rows = paper_rows(papers, tests, paper_theories(), db.role_overrides())
    return {"rows": rows, "counts": counts(rows), "coverage": coverage(rows), "n": len(rows),
            "matrix": construct_matrix(rows)}
