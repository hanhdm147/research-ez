"""PRISMA 2020 flow diagram of the Scout's Search & Screening Log (FB-71). No UI text.

The Scout keeps counts per search run (core/scout_store.py, table scout_runs) and the shortlist; the
frozen PRISMA module core/screening.py draws the official PRISMA 2020 template from a counts dict.
counts_from_log() maps one onto the other, so the diagram adds up by construction:

  Databases column (OpenAlex search, one run each; "New since my last search" runs too)
    identified          = sum n_returned
    duplicates removed  = sum (n_returned - n_unique)          OpenAlex rows merged by DOI / id / title
    removed by automation = sum (n_unique - n_shown)           minimum journal tier + ranking cut-off
    screened            = sum n_shown                          the user looked at title / abstract
    excluded            = sum (n_shown - n_kept)
    sought              = sum n_kept
  Other methods column (citation searching = snowball; Zotero imports and manual additions)
    identified          = sum n_snow_found + papers added from Zotero / by hand
    removed by automation = sum (n_snow_found - n_snow_shown)  linked to fewer than 2 picks / tier
    not sought          = sum (n_snow_shown - n_snow_kept)     looked at, not kept
    sought              = sum n_snow_kept + Zotero / manual papers
  Both columns, from the shortlist of that origin (clamped so a paper kept in two runs or removed later
  cannot break the sums): assessed = papers with a PDF, included = papers read (reader fields saved),
  awaiting full text = PDF but not read, awaiting retrieval = sought - assessed.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from core import scout_store as store
from core import screening

OTHER_SOURCES = {"zotero": "zotero", "manual": "manual"}   # shortlist origin -> source name in the diagram
SOURCE_LABELS = {"src_zotero": "Zotero", "src_manual": "Added by hand"}   # English defaults; the UI passes its own


def _int(v) -> int:
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def _retrieval(col: Dict, sought: int, items: List[Dict]) -> None:
    """Fill sought / assessed / included / awaiting_* of one column from its shortlist papers."""
    with_pdf = [i for i in items if i.get("citekey")]
    read = [i for i in with_pdf if i.get("read_at")]
    assessed = min(sought, len(with_pdf))
    included = min(assessed, len(read))
    col["sought"] = sought
    col["assessed"] = assessed
    col["included"] = included
    col["awaiting_full_text"] = assessed - included
    col["awaiting_retrieval"] = sought - assessed


def counts_from_log(log: Optional[Dict] = None, items: Optional[List[Dict]] = None) -> Dict:
    """The screening.prisma_counts() shape built from the Scout log and shortlist."""
    log = log if log is not None else store.screening_log()
    items = items if items is not None else store.list_shortlist()
    runs = log.get("runs") or []
    dbc, ot = screening._column(), screening._column()

    returned = sum(_int(r.get("n_returned")) for r in runs)
    unique = sum(min(_int(r.get("n_unique")), _int(r.get("n_returned"))) for r in runs)
    shown = sum(min(_int(r.get("n_shown")), _int(r.get("n_unique"))) for r in runs)
    kept = sum(min(_int(r.get("n_kept")), _int(r.get("n_shown"))) for r in runs)
    dbc["identified"] = returned
    if returned:
        dbc["by_source"] = {"openalex": returned}
    dbc["removed_duplicates"] = returned - unique
    dbc["removed_automation"] = unique - shown
    dbc["screened"] = shown
    dbc["excluded"] = shown - kept
    _retrieval(dbc, kept, [i for i in items if (i.get("origin") or "search") not in ("snowball",) + tuple(OTHER_SOURCES)])

    snow_found = sum(_int(r.get("n_snow_found")) for r in runs)
    snow_shown = sum(min(_int(r.get("n_snow_shown")), _int(r.get("n_snow_found"))) for r in runs)
    snow_kept = sum(min(_int(r.get("n_snow_kept")), _int(r.get("n_snow_shown"))) for r in runs)
    extra = {}
    for i in items:
        src = OTHER_SOURCES.get(i.get("origin") or "")
        if src:
            extra[src] = extra.get(src, 0) + 1
    if snow_found:
        ot["by_source"]["citation_searching"] = snow_found
    ot["by_source"].update(extra)
    ot["identified"] = snow_found + sum(extra.values())
    ot["removed_automation"] = snow_found - snow_shown
    ot["not_sought"] = snow_shown - snow_kept
    _retrieval(ot, snow_kept + sum(extra.values()),
               [i for i in items if (i.get("origin") or "") in ("snowball",) + tuple(OTHER_SOURCES)])
    return {"databases": dbc, "other": ot,
            "included": {"studies": dbc["included"] + ot["included"], "reports": dbc["included"] + ot["included"]},
            "pending": sum(c[k] for c in (dbc, ot) for k in ("awaiting_retrieval", "awaiting_full_text"))}


def diagram(labels: Optional[Dict] = None, counts: Optional[Dict] = None, compact: bool = False) -> Optional[str]:
    """The PRISMA 2020 SVG, or None when the counts do not add up (then no diagram is shown).
    compact = the on-screen version (narrower boxes, zero lines left out); exports use the full one."""
    counts = counts or counts_from_log()
    if screening.check_counts(counts):
        return None
    return screening.prisma_svg(counts, {**SOURCE_LABELS, **(labels or {})}, compact=compact)
