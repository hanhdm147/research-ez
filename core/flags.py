"""Exception-only review (FB-11, A1; tightened by FB-57) and the one shared count (FB-59).
No LLM, no UI text: codes and numbers only.

Decision by Hân (2026-12-03, tightened 2026-12-04): a row counts without a click when its quote was
found in the PDF and nothing about it is doubtful. Every other row is FLAGGED and waits for the
user's decision in Review. Nothing is dropped silently: rows that wait, rows the user rejected and
rows that use a variable not confirmed yet ("provisional") are all counted in corpus_counts(),
which every screen and export reads (FB-59: one shared count, so screens can no longer disagree).

Rule (FB-57, 2026-12-04):
  VERIFIED                                   -> no flag
  PAGE_FIXED and verify_score >= AUTO_SCORE  -> no flag (the quote IS in the PDF, only the page moved)
  PAGE_FIXED and a lower score               -> page_fixed (+ page_far when more than 1 page away)
  UNVERIFIED / never checked                 -> unverified
  omnibus summary sentence                   -> no flag when it has a table_ref AND a table value,
                                                otherwise omnibus (+ no_value without a value)

Who approved a row is kept in relationships.review_source: 'auto' (this rule), 'user' (a human
click; never overwritten by the rule) or NULL (nobody yet).

Mediation and moderation rows are NOTES of a direct row (Hân, FB-07): a direct row is a review
item when it is flagged or one of its notes is; a note without a direct row is a review item of
its own. review_items() is the list the Review screen shows and the "to check" number counts.
"""

from __future__ import annotations

import random
from typing import Dict, Iterable, List, Optional

import core.db as db

FLAG_CODES = ("unverified", "page_fixed", "page_far", "omnibus", "no_value")
AUTO_SCORE = 90.0          # verify_score (rapidfuzz, 0-100) that makes a PAGE_FIXED quote trusted
NOTE_ROLES = ("mediation", "moderation")
SPOT_CHECK_N = 5


def _filled(value) -> bool:
    return bool(str(value or "").strip())


def row_flags(r: Dict) -> List[str]:
    """Reasons why this row needs a human look; [] = it can count without a click."""
    flags: List[str] = []
    status = (r.get("verify_status") or "").strip().upper()
    if status not in ("VERIFIED", "PAGE_FIXED"):
        flags.append("unverified")
    elif status == "PAGE_FIXED":
        try:
            score = float(r.get("verify_score") or 0)
        except (TypeError, ValueError):
            score = 0.0
        if score < AUTO_SCORE:
            flags.append("page_fixed")
            try:
                if abs(int(r.get("verified_page") or 0) - int(r.get("page") or 0)) > 1:
                    flags.append("page_far")
            except (TypeError, ValueError):
                pass
    if (r.get("quote_type") or "") == "omnibus_summary" and not (_filled(r.get("table_ref"))
                                                                 and _filled(r.get("effect_size"))):
        flags.append("omnibus")
        if not _filled(r.get("effect_size")):
            flags.append("no_value")
    return flags


def is_flagged(r: Dict) -> bool:
    return bool(row_flags(r))


# ------------------------------------------------------------------ notes (FB-07)
def is_note(r: Dict) -> bool:
    return (r.get("structural_role") or "direct") in NOTE_ROLES


def _hyp(r: Dict) -> str:
    h = (r.get("hypothesis_id") or "").strip()
    return "" if h.upper() in ("NA", "N/A", "NONE") else h


def _same(a, b) -> bool:
    return " ".join(str(a or "").lower().split()) == " ".join(str(b or "").lower().split())


def notes_of(r: Dict, rels: Iterable[Dict]) -> List[Dict]:
    """Mediation / moderation rows that belong to the direct row r (same paper): a moderation that
    names r's hypothesis as its target, or any note with the same X and Y."""
    if is_note(r):
        return []
    h = _hyp(r)
    return [n for n in rels if is_note(n) and n.get("citekey") == r.get("citekey") and (
        (h and (n.get("target_hypothesis") or "").strip() == h)
        or (_same(n.get("iv"), r.get("iv")) and _same(n.get("dv"), r.get("dv"))))]


def loose_notes(rels: Iterable[Dict]) -> List[Dict]:
    """Notes that belong to no direct row of their paper."""
    rels = list(rels)
    attached = {n["id"] for r in rels for n in notes_of(r, rels)}
    return [n for n in rels if is_note(n) and n["id"] not in attached]


def _open_flagged(r: Dict) -> bool:
    return not r.get("approved") and r.get("review_source") != "user" and bool(row_flags(r))


def review_items(rels: Iterable[Dict]) -> List[Dict]:
    """What still needs the user's decision: direct rows that are flagged and open, or that carry a
    flagged open note, plus flagged open loose notes. A row the user already rejected is decided."""
    rels = list(rels)
    out = [r for r in rels if not is_note(r)
           and (_open_flagged(r) or any(_open_flagged(n) for n in notes_of(r, rels)))
           and r.get("review_source") != "user"]
    return out + [n for n in loose_notes(rels) if _open_flagged(n)]


def review_queue(rels: Iterable[Dict]) -> List[Dict]:
    """Older name of review_items() (kept for callers of batch A/B)."""
    return review_items(rels)


# ------------------------------------------------------------------ automatic approval
def auto_approve(citekey: Optional[str] = None) -> int:
    """Approve every row without a flag that nobody decided on yet (review_source NULL). Called right
    after a new extraction is saved, and once at app start for rows saved before the rule changed.
    Returns the rows changed."""
    rows = [r for r in db.list_relationships(citekey)
            if not r.get("approved") and not r.get("review_source") and not row_flags(r)]
    return db.set_auto_approved(r["id"] for r in rows)


def spot_check(rels: Iterable[Dict], n: int = SPOT_CHECK_N, seed: Optional[int] = None) -> List[Dict]:
    """FB-57: n random rows the rule approved, for a quick human look."""
    auto = [r for r in rels if r.get("approved") and r.get("review_source") == "auto"]
    return random.Random(seed).sample(auto, min(n, len(auto)))


# ------------------------------------------------------------------ the one shared count (FB-59)
def paper_stage(p: Dict, rels: List[Dict]) -> str:
    """no_text / to_analyze / to_review / reviewed for one paper and its rows."""
    if not p.get("pages"):
        return "no_text"
    if not p.get("extracted") and not rels:
        return "to_analyze"
    return "to_review" if review_items(rels) else "reviewed"


def corpus_counts(with_graph: bool = True, papers: Optional[List[Dict]] = None,
                  rels: Optional[List[Dict]] = None) -> Dict[str, int]:
    """Every number shown on a screen, a badge or an export comes from here.

    papers, extracted, papers_to_review, papers_reviewed, rows, active (approved), auto (approved by
    the rule), user_approved, flags (review items still open), flagged_rows (open flagged rows of
    any role), rejected (a human said no), provisional (active tests with a variable not confirmed),
    hidden (active rows that do not reach the graph; should be 0)."""
    papers = db.list_papers() if papers is None else papers
    rels = db.list_relationships() if rels is None else rels
    by_paper: Dict[str, List[Dict]] = {}
    for r in rels:
        by_paper.setdefault(r["citekey"], []).append(r)
    stages = [paper_stage(p, by_paper.get(p["citekey"], [])) for p in papers]
    active = [r for r in rels if r.get("approved")]
    out = {"papers": len(papers), "extracted": sum(1 for p in papers if p.get("extracted")),
           "papers_to_review": stages.count("to_review"), "papers_reviewed": stages.count("reviewed"),
           "rows": len(rels), "active": len(active),
           "auto": sum(1 for r in active if r.get("review_source") == "auto"),
           "user_approved": sum(1 for r in active if r.get("review_source") != "auto"),
           "flags": len(review_items(rels)),
           "flagged_rows": sum(1 for r in rels if _open_flagged(r)),
           "rejected": sum(1 for r in rels if not r.get("approved") and r.get("review_source") == "user"),
           "provisional": 0, "hidden": 0}
    if with_graph and active:
        from core.evidence import load_tests
        tests, skipped = load_tests()
        out["provisional"] = sum(1 for t in tests if t.get("provisional"))
        out["hidden"] = len(skipped)
    return out


def status_counts(with_graph: bool = True) -> Dict[str, int]:
    """Older name of corpus_counts() (status bar of batch A/B)."""
    return corpus_counts(with_graph)
