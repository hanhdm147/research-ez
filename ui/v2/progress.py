"""Progress numbers for the Home dashboard and the workspaces (no Streamlit, no UI text).

Everything is read from core.db.DB_PATH. Functions return codes and numbers only; the pages
translate them with ui.v2.i18n.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional, Tuple

import core.db as db
from core.flags import corpus_counts, paper_stage, review_items

VERIFY_KEYS = ("VERIFIED", "PAGE_FIXED", "UNVERIFIED", "NONE")
STEPS = ("library", "extract", "gaps")              # the 3 workspaces, in workflow order
PAPER_STAGES = ("no_text", "to_analyze", "to_review", "reviewed")


def verify_key(status: Optional[str]) -> str:
    """VERIFIED / PAGE_FIXED / UNVERIFIED, or NONE when the quote was never checked."""
    s = (status or "").strip().upper()
    return s if s in VERIFY_KEYS else "NONE"


def paper_rows(papers: List[Dict], rels: List[Dict]) -> List[Dict]:
    """One row per paper with its relationship counts and a stage code (PAPER_STAGES)."""
    by_paper: Dict[str, List[Dict]] = {}
    for r in rels:
        by_paper.setdefault(r["citekey"], []).append(r)
    out = []
    for p in papers:
        rs = by_paper.get(p["citekey"], [])
        n_approved = sum(1 for r in rs if r.get("approved"))
        status = Counter(verify_key(r.get("verify_status")) for r in rs)
        stage = paper_stage(p, rs)      # FB-59: the same rule as the status bar (core/flags.py)
        n_check = len(review_items(rs))
        out.append({"citekey": p["citekey"], "year": p.get("year"), "title": p.get("title") or "",
                    "authors": p.get("authors") or p.get("first_author") or "", "journal": p.get("journal") or "",
                    "doi": p.get("doi") or "", "pages": p.get("pages") or 0, "extracted": bool(p.get("extracted")),
                    "n_rels": len(rs), "n_approved": n_approved,
                    "n_trusted": status["VERIFIED"] + status["PAGE_FIXED"],
                    "n_unverified": status["UNVERIFIED"] + status["NONE"], "stage": stage, "n_check": n_check,
                    "design": p.get("design") or "", "sample_n": p.get("sample_n")})
    return out


def collect_stats(with_graph: bool = True) -> Dict:
    """All numbers the Home page needs. with_graph=False skips building the graph tests."""
    papers = db.list_papers()
    rels = db.list_relationships()
    variables = db.list_variables()
    rows = paper_rows(papers, rels)
    stages = Counter(r["stage"] for r in rows)
    verify = Counter(verify_key(r.get("verify_status")) for r in rels)
    var_status = Counter((v.get("status") or "suggested") for v in variables.values())
    stats = {
        "n_papers": len(papers),
        "n_with_text": sum(1 for p in papers if p.get("pages")),
        "n_extracted": sum(1 for p in papers if p.get("extracted")),
        "stages": {s: stages.get(s, 0) for s in PAPER_STAGES},
        "n_rels": len(rels),
        "n_approved": sum(1 for r in rels if r.get("approved")),
        "verify": {k: verify.get(k, 0) for k in VERIFY_KEYS},
        "n_vars": len(variables),
        "n_vars_confirmed": var_status.get("confirmed", 0),
        "n_vars_open": sum(n for s, n in var_status.items() if s != "confirmed"),
        "n_candidates": len(db.list_candidates()),
        "n_tests": 0, "n_pairs": 0, "n_skipped": 0, "n_papers_in_graph": 0, "n_constructs": 0,
        "n_unverified_open": sum(1 for r in rels if not r.get("approved") and r.get("review_source") != "user"
                                 and verify_key(r.get("verify_status")) in ("UNVERIFIED", "NONE")),
    }
    # FB-59: "not approved" on every screen = the review items of core/flags.py, not rows - approved
    counts = corpus_counts(with_graph=False, papers=papers, rels=rels)
    stats["counts"] = counts
    stats["n_not_approved"] = counts["flags"]
    if with_graph and stats["n_approved"]:
        from core.evidence import load_tests, pairs_with_evidence
        tests, skipped = load_tests()
        stats["n_tests"] = len(tests)
        stats["n_skipped"] = len(skipped)
        stats["n_pairs"] = len(pairs_with_evidence(tests))
        stats["n_papers_in_graph"] = len({x["citekey"] for x in tests})
        stats["n_constructs"] = len({x["x"] for x in tests} | {x["y"] for x in tests})
    return stats


def attention_items(stats: Dict) -> List[Tuple[str, int, str]]:
    """Things that need the user now: [(code, count, target)], empty items left out.
    target: library / review / normalize / find."""
    items = [("no_text", stats["stages"]["no_text"], "library"),
             ("unverified_open", stats.get("n_unverified_open", 0), "review"),
             ("skipped_rows", stats.get("n_skipped", 0), "normalize"),
             ("candidates", stats.get("n_candidates", 0), "find")]
    return [i for i in items if i[1]]


def strong_gap_count() -> int:
    """Gap candidates of strength high or medium (core.gaps, deterministic, no LLM)."""
    from core.gaps import find_gaps_in_db
    return sum(1 for g in find_gaps_in_db()["gaps"] if g.get("strength") in ("high", "medium"))


def step_state(stats: Dict) -> Dict[str, Dict]:
    """{step: {"state": todo|active|done, "done": n, "total": n}} for the 3 workspaces."""
    lib_total = stats["n_papers"]
    library = {"state": "todo" if lib_total == 0 else ("done" if stats["n_with_text"] == lib_total else "active"),
               "done": stats["n_with_text"], "total": lib_total}
    # Extract & review: a paper counts as done when it has at least one approved row or was
    # analysed with nothing found.
    st_ = stats["stages"]
    ex_total = stats["n_with_text"]
    ex_done = st_["reviewed"]
    if ex_total == 0:
        ex_state = "todo"
    elif ex_done == ex_total and stats["n_vars_open"] == 0 and stats["n_vars_confirmed"] > 0:
        ex_state = "done"
    elif stats["n_extracted"] or stats["n_rels"]:
        ex_state = "active"
    else:
        ex_state = "todo"
    extract = {"state": ex_state, "done": ex_done, "total": ex_total}
    gaps = {"state": "active" if stats["n_tests"] else "todo", "done": stats["n_pairs"], "total": stats["n_pairs"]}
    return {"library": library, "extract": extract, "gaps": gaps}


def next_action(stats: Dict) -> Tuple[str, str]:
    """(action code, workspace) of the single most useful next step for the user."""
    st_ = stats["stages"]
    if stats["n_papers"] == 0:
        return "add_papers", "library"
    if stats["n_extracted"] == 0 and stats["n_rels"] == 0:
        return "analyze", "extract"
    if st_["to_review"] and stats["n_approved"] == 0:
        return "review", "extract"
    if stats["n_approved"] and (stats["n_vars_confirmed"] == 0 or stats["n_vars_open"]):
        return "normalize", "extract"
    if st_["to_review"]:
        return "review", "extract"
    if st_["to_analyze"]:
        return "analyze", "extract"
    if stats["n_tests"]:
        return "explore_gaps", "gaps"
    return "normalize", "extract"


def _names(values) -> str:
    return ", ".join(str(v) for v in values if v) or "-"


def gap_line(gap: Dict) -> Tuple[str, Dict]:
    """(code, params) that explain one gap of core.gaps in one sentence. The code is translated
    as "gapr_<code>"; every param is a string or a number."""
    p = gap.get("params") or {}
    code = gap.get("reason_code") or ""
    if code == "mixed_results":
        out = {k: p.get(k, 0) for k in ("pos", "neg", "ns", "nonlinear")}
        out["n_papers"] = gap.get("n_papers", 0)
        return code, out
    if code == "bridge":
        return code, {"via": _names(b.get("via") for b in p.get("bridges") or []),
                      "sign": p.get("implied_sign") or "?"}
    if code == "common_untested":
        return code, {"n_x": p.get("n_papers_x", 0), "n_y": p.get("n_papers_y", 0)}
    if code == "moderator_coverage":
        return code, {"moderator": p.get("moderator") or "?", "covered": _names(p.get("covered_outcomes") or []),
                      "missing": _names(p.get("missing_outcomes") or [])}
    if code == "single_context":
        return code, {"country": p.get("country") or "?", "share": round(100 * float(p.get("share") or 0)),
                      "n_unknown": p.get("n_unknown", 0)}
    if code == "alternative_measures":
        return code, {"construct": p.get("construct") or "?", "used": p.get("measure_used") or "?",
                      "alternatives": _names(a.get("measure") for a in p.get("alternatives") or [])}
    if code == "atheoretical":
        return code, {"n_papers": gap.get("n_papers", 0)}
    if code == "single_theory":
        return code, {"theory": p.get("theory") or "?", "n_papers": gap.get("n_papers", 0),
                      "n_without": p.get("n_without", 0)}
    if code == "theory_conflict":
        names = {"+": "+", "-": "−", "0": "ns"}
        sides = "; ".join(f"{names.get(k, k)}: {_names(v)}" for k, v in (p.get("by_sign") or {}).items())
        return code, {"sides": sides or "-"}
    if code in ("not_checked", "possibly_addressed", "unlinked"):
        return code, {"year": p.get("year") or "?", "mentioned": _names(p.get("mentioned") or []),
                      "later": _names(p.get("later_papers") or [])}
    # small-library rules (core/gaps_small.py, FB-13 / FB-15 / FB-22)
    if code in ("pair_lookup", "thin_evidence"):
        c = p.get("counts") or {}
        return code, {"direct": c.get("direct", 0), "mediated": c.get("mediated", 0),
                      "moderated": c.get("moderated", 0), "n_papers": len(p.get("papers") or [])}
    if code == "missing_mechanism":
        return code, {"n_papers": len(p.get("papers") or [])}
    if code in ("design_dominance", "cross_sectional", "intention_only", "corpus_country"):
        return code, {"value": p.get("design") or p.get("country") or "", "n": p.get("n", 0),
                      "n_coded": p.get("n_coded", 0), "share": round(100 * float(p.get("share") or 0))}
    if code == "author_stated":
        return code, {"theme": p.get("theme") or "other", "mentioned": _names(p.get("mentioned") or [])}
    if code == "author_theme":
        return code, {"theme": p.get("theme") or "other", "n_papers": len(p.get("papers") or []),
                      "n": p.get("n_statements", 0)}
    return "unknown", {"code": code}


GAP_REASON_CODES = ("mixed_results", "bridge", "common_untested", "moderator_coverage", "single_context",
                    "alternative_measures", "atheoretical", "single_theory", "theory_conflict", "not_checked",
                    "possibly_addressed", "unlinked", "pair_lookup", "thin_evidence", "missing_mechanism",
                    "design_dominance", "cross_sectional", "intention_only", "corpus_country", "author_stated",
                    "author_theme", "unknown")
