"""How well Research EZ supports each paper (FB-53, spec v2 of 2026-12-03). No LLM, no UI text.

The pipeline turns hypothesis tests into X -> Y rows. It fits quantitative papers that test
hypotheses (survey / SEM / regression, experiments), fits archival / panel / QCA / meta-analysis
papers in part, and does not fit qualitative, conceptual, review or math-only papers.

auto_support(paper, n_rows) -> {"badge": good | partial | none | unknown, "confidence": high | low,
"cue": code}. The badge comes from the design label of the extraction (core/scope.SUPPORT); the
confidence is low when the label and the rows disagree (a "survey" paper with no hypothesis row, a
"qualitative" paper with rows, no label at all), so that paper goes to the Fix-flags screen with
its one-line cue. The user can change any badge in one click (set_override); every change is
logged in support_log (auto badge, user badge, note, time). Papers whose final badge is 'none'
are left out of the relationship gap counts (core/gaps.load_inputs) but stay visible, and their
author_gaps can still be read.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

import core.db as db
from core.scope import SUPPORT

BADGES = ("good", "partial", "none")
WARN_SHARE = 0.25          # gap-screen note when (partial + none) / N >= 25 %
DESIGN_CUES = {"good": "quant_hypotheses", "partial": "mixed_or_archival", "none": "no_statistical_tests"}


def auto_support(design: Optional[str], n_rows: int) -> Dict[str, str]:
    """Badge, confidence and a cue code for one analyzed paper."""
    label = (design or "").strip().upper()
    badge = SUPPORT.get(label)
    if badge is None:
        if n_rows:
            return {"badge": "good", "confidence": "low", "cue": "no_design_rows_found"}
        return {"badge": "none", "confidence": "low", "cue": "no_design_no_rows"}
    if badge == "none" and n_rows:
        return {"badge": "partial", "confidence": "low", "cue": "qualitative_with_rows"}
    if badge in ("good", "partial") and not n_rows:
        return {"badge": badge, "confidence": "low", "cue": "no_hypothesis_rows"}
    return {"badge": badge, "confidence": "high", "cue": DESIGN_CUES[badge]}


def paper_support(papers: Optional[List[Dict]] = None, rels: Optional[Iterable[Dict]] = None) -> Dict[str, Dict]:
    """{citekey: {badge, auto, confidence, cue, override, design}} for every analyzed paper."""
    papers = papers if papers is not None else _papers()
    rels = rels if rels is not None else db.list_relationships()
    n_rows: Dict[str, int] = {}
    for r in rels:
        if (r.get("structural_role") or "direct") != "author_statement":
            n_rows[r["citekey"]] = n_rows.get(r["citekey"], 0) + 1
    out = {}
    for p in papers:
        if not p.get("extracted_at"):
            continue
        auto = auto_support(p.get("design"), n_rows.get(p["citekey"], 0))
        override = p.get("support_override") if p.get("support_override") in BADGES else None
        out[p["citekey"]] = {**auto, "auto": auto["badge"], "badge": override or auto["badge"],
                             "override": override, "design": p.get("design")}
    return out


def _papers() -> List[Dict]:
    import sqlite3
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT citekey, design, extracted_at, support_override FROM papers")]
    finally:
        conn.close()


def excluded_citekeys(support: Optional[Dict[str, Dict]] = None) -> set:
    """Papers left out of the relationship gap counts (final badge 'none')."""
    support = support if support is not None else paper_support()
    return {ck for ck, s in support.items() if s["badge"] == "none"}


def set_override(citekey: str, badge: Optional[str], note: str = "") -> None:
    """Set (or clear with None / the automatic badge) the user's badge, and log the change."""
    info = paper_support().get(citekey) or {}
    auto = info.get("auto")
    value = badge if badge in BADGES and badge != auto else None
    conn = db.get_connection()
    try:
        conn.execute("UPDATE papers SET support_override = ? WHERE citekey = ?", (value, citekey))
        conn.execute("INSERT INTO support_log (citekey, auto_badge, user_badge, note) VALUES (?, ?, ?, ?)",
                     (citekey, auto, badge, note or ""))
        conn.commit()
    finally:
        conn.close()


def support_log() -> List[Dict]:
    conn = db.get_connection()
    try:
        rows = conn.execute("SELECT citekey, auto_badge, user_badge, note, created_at FROM support_log "
                            "ORDER BY id").fetchall()
    finally:
        conn.close()
    return [dict(zip(("citekey", "auto_badge", "user_badge", "note", "created_at"), r)) for r in rows]


def warning(support: Optional[Dict[str, Dict]] = None) -> Optional[Dict[str, int]]:
    """{x, n, k} when (partial + none) / N >= WARN_SHARE (x = partial or excluded, k = included), else None."""
    support = support if support is not None else paper_support()
    n = len(support)
    x = sum(1 for s in support.values() if s["badge"] in ("partial", "none"))
    if not n or x / n < WARN_SHARE:
        return None
    return {"x": x, "n": n, "k": n - sum(1 for s in support.values() if s["badge"] == "none")}
