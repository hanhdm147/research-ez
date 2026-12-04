"""One shared filter for Screen 3 (redesign step 8): the study table, the TCCM counts and the
evidence map show the SAME papers. No UI text.

A filter is a dict {"years": (min, max) or None, "designs": [...], "themes": [...], "countries": [...]};
an empty list means "no filter on that field". keep_citekeys() returns the analyzed papers that pass.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set

NO_VALUE = ""          # papers without a design / theme / country match the "(none)" option


def countries_of(paper: Dict) -> List[str]:
    raw = str(paper.get("country") or "").replace(" and ", ";").replace(",", ";")
    return [c.strip() for c in raw.split(";") if c.strip()]


def analyzed(papers: Iterable[Dict]) -> List[Dict]:
    return [p for p in papers if p.get("extracted_at") or p.get("extraction_json")]


def options(papers: Iterable[Dict]) -> Dict:
    """Values offered by the filter bar: years (min, max), designs, themes, countries (sorted)."""
    papers = analyzed(papers)
    years = [int(p["year"]) for p in papers if str(p.get("year") or "").isdigit()]
    return {
        "years": (min(years), max(years)) if years else None,
        "designs": sorted({p.get("design") or NO_VALUE for p in papers}),
        "themes": sorted({(p.get("theme") or NO_VALUE) for p in papers}, key=str.lower),
        "countries": sorted({c for p in papers for c in countries_of(p)} | ({NO_VALUE} if any(
            not countries_of(p) for p in papers) else set()), key=str.lower),
    }


def is_active(flt: Optional[Dict]) -> bool:
    flt = flt or {}
    return bool(flt.get("designs") or flt.get("themes") or flt.get("countries") or flt.get("years_on"))


def keep_citekeys(papers: Iterable[Dict], flt: Optional[Dict] = None) -> Set[str]:
    """Citekeys of the analyzed papers that pass the filter."""
    flt = flt or {}
    designs, themes, countries = (set(flt.get(k) or []) for k in ("designs", "themes", "countries"))
    years = flt.get("years") if flt.get("years_on") else None
    out = set()
    for p in analyzed(papers):
        if designs and (p.get("design") or NO_VALUE) not in designs:
            continue
        if themes and (p.get("theme") or NO_VALUE) not in themes:
            continue
        if countries:
            mine = countries_of(p) or [NO_VALUE]
            if not countries.intersection(mine):
                continue
        if years:
            y = int(p["year"]) if str(p.get("year") or "").isdigit() else None
            if y is None or not (years[0] <= y <= years[1]):
                continue
        out.add(p["citekey"])
    return out


def load_papers() -> List[Dict]:
    import sqlite3

    import core.db as db
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT citekey, year, design, theme, country, extracted_at, "
            "extraction_json IS NOT NULL AS extraction_json FROM papers")]
    finally:
        conn.close()
