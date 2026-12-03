"""Exception-only review (FB-11, A1). No LLM, no UI text: codes and numbers only.

Decision by Hân (2026-12-03): a row whose quote is VERIFIED and specific (not a summary sentence of
several tests) counts without a click. Every other row is FLAGGED and waits for the user's decision
in Review. Nothing is dropped silently: rows that wait, rows the user rejected and rows that use a
variable not confirmed yet ("provisional") are all counted in status_counts(), which the pages show.

Flag codes (row_flags):
  unverified   the quote was not found in the PDF text (UNVERIFIED) or never checked
  page_fixed   the quote was found, but on another page than the AI said (PAGE_FIXED)
  page_far     ... more than one page away (also page_fixed)
  omnibus      the quote is a summary sentence of several tests (quote_type omnibus_summary)
  no_value     omnibus quote and no effect size copied from the table (also omnibus)
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

import core.db as db

FLAG_CODES = ("unverified", "page_fixed", "page_far", "omnibus", "no_value")


def row_flags(r: Dict) -> List[str]:
    """Reasons why this row needs a human look; [] = it can count without a click."""
    flags: List[str] = []
    status = (r.get("verify_status") or "").strip().upper()
    if status not in ("VERIFIED", "PAGE_FIXED"):
        flags.append("unverified")
    elif status == "PAGE_FIXED":
        flags.append("page_fixed")
        try:
            if abs(int(r.get("verified_page") or 0) - int(r.get("page") or 0)) > 1:
                flags.append("page_far")
        except (TypeError, ValueError):
            pass
    if (r.get("quote_type") or "") == "omnibus_summary":
        flags.append("omnibus")
        if not (r.get("effect_size") or "").strip():
            flags.append("no_value")
    return flags


def is_flagged(r: Dict) -> bool:
    return bool(row_flags(r))


def auto_approve(citekey: Optional[str] = None) -> int:
    """Tick 'approved' on every row without a flag that is not approved yet. Called right after a
    new extraction is saved (its rows all start at approved = 0). Returns the rows changed."""
    rows = [r for r in db.list_relationships(citekey) if not r.get("approved") and not row_flags(r)]
    if rows:
        db.update_relationships({r["id"]: {"approved": 1} for r in rows})
    return len(rows)


def review_queue(rels: Iterable[Dict]) -> List[Dict]:
    """Rows that still need the user's decision: flagged and not approved."""
    return [r for r in rels if not r.get("approved") and row_flags(r)]


def status_counts(with_graph: bool = True) -> Dict[str, int]:
    """Numbers of the status bar (FB-11 / FB-17): papers, extracted, flags to check, rows active,
    rows rejected (not approved, no flag), provisional tests, and rows hidden (should be 0)."""
    papers = db.list_papers()
    rels = db.list_relationships()
    active = [r for r in rels if r.get("approved")]
    flagged = review_queue(rels)
    rejected = [r for r in rels if not r.get("approved") and not row_flags(r)]
    out = {"papers": len(papers), "extracted": sum(1 for p in papers if p.get("extracted")),
           "rows": len(rels), "active": len(active), "flags": len(flagged), "rejected": len(rejected),
           "provisional": 0, "hidden": 0}
    if with_graph and active:
        from core.evidence import load_tests
        tests, skipped = load_tests()
        out["provisional"] = sum(1 for t in tests if t.get("provisional"))
        out["hidden"] = len(skipped)
    return out
