"""Fast design pre-check before a full extraction (redesign step 9b, FB-53). No UI text, no LLM.

Reads the first pages (title, abstract, keywords, start of the introduction) that are already in the `pages` table and looks
for design words. In about a millisecond it says whether the paper will give hypothesis rows X -> Y:
    good     ✓ quantitative hypothesis tests (survey / SEM / regression / experiment)
    partial  ⚠ the pipeline works in part (fsQCA / NCA, meta-analysis, archival / econometric, mixed methods)
    none     ✗ no statistical tests (qualitative, conceptual, review)
    unknown  ? no design word found on the first pages
It never blocks anything: the user may analyze any paper. A one-click override is saved in
papers.precheck_override and logged in support_log (note 'precheck'), like the support label.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

PAGES = 2               # title page + abstract (+ keywords); these decide
EXTRA_PAGE = 3          # read only when pages 1-2 have no design word; it may only say good / partial
MAX_CHARS = 6000        # per page: the introduction is enough, the method section is not needed
BADGES = ("good", "partial", "none")

# (pattern, category, design label) - word boundaries, case-insensitive
CUES = [
    (r"structural equation model\w*|\bsem\b|pls-?sem|cb-?sem|partial least squares|smartpls|\bamos\b",
     "good", "SURVEY_SEM"),
    (r"\bsurvey\w*|questionnaire\w*|respondents", "good", "SURVEY_SEM"),
    (r"hypothes[ie]s|hypothesi[sz]ed", "good", None),
    (r"regression analys\w*|hierarchical regression|logistic regression|\bprocess macro\b", "good",
     "SURVEY_REGRESSION"),
    (r"\bexperiment\w*|between-subjects|within-subjects|scenario-based|vignette", "good", "EXPERIMENT"),
    (r"fsqca|qualitative comparative analysis|necessary condition analysis|\bnca\b", "partial",
     "CONFIGURATIONAL_QCA_NCA"),
    (r"meta-analy\w*", "partial", "META_ANALYSIS"),
    (r"panel data|econometric\w*|difference-in-differences|archival data|secondary data|\bfixed effects\b",
     "partial", "ARCHIVAL_ECONOMETRIC"),
    (r"semi-structured interview\w*|in-depth interview\w*|focus group\w*|thematic analysis|grounded theory|"
     r"netnograph\w*|qualitative (?:study|research|approach|data|content analysis)|case stud(?:y|ies)",
     "none", "QUALITATIVE_PROPOSITION"),
    # "Literature review" alone is NOT a cue: it is a section heading of almost every empirical paper
    (r"systematic (?:literature )?review|bibliometric|conceptual (?:paper|framework paper)|"
     r"research agenda|scoping review", "none", "QUALITATIVE_PROPOSITION"),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), cat, label) for p, cat, label in CUES]


def classify(text: str) -> Dict:
    """{"badge", "design", "cues": [matched words], "hits": {category: n}} for the first-pages text."""
    hits = {"good": 0, "partial": 0, "none": 0}
    cues: List[str] = []
    labels: Dict[str, int] = {}
    for rx, cat, label in _COMPILED:
        found = rx.findall(text or "")
        if not found:
            continue
        hits[cat] += len(found)
        word = found[0] if isinstance(found[0], str) else found[0][0]
        if word.lower() not in (c.lower() for c in cues):
            cues.append(word.strip())
        if label:
            labels[label] = labels.get(label, 0) + len(found)
    if not any(hits.values()):
        badge = "unknown"
    elif hits["partial"]:
        badge = "partial"
    elif hits["good"] and hits["none"]:
        badge = "partial"                 # mixed methods: rows for the quantitative part only
    elif hits["none"]:
        badge = "none"
    else:
        badge = "good"
    design = max(labels, key=lambda k: labels[k]) if labels else None
    if badge == "partial" and design and design.startswith("SURVEY") and hits["partial"]:
        design = max((k for k in labels if not k.startswith("SURVEY")), key=lambda k: labels[k], default=design)
    return {"badge": badge, "design": design, "cues": cues[:4], "hits": hits}


def classify_paper(main_text: str, extra_text: str = "") -> Dict:
    """classify() of the abstract pages; when they hold no design word, the next page may add
    good / partial cues only (an introduction cites other studies' designs, so "qualitative study"
    or "research agenda" there says nothing about this paper)."""
    out = classify(main_text)
    if out["badge"] != "unknown" or not extra_text:
        return out
    extra = classify(extra_text)
    if extra["badge"] in ("good", "partial") and not extra["hits"]["none"]:
        return {**extra, "from_extra_page": True}
    if extra["hits"]["good"] and not extra["hits"]["partial"]:
        return {**extra, "badge": "good", "from_extra_page": True}
    return out


def _paper_texts(citekey: str):
    return first_pages_text(citekey, PAGES), first_pages_text(citekey, EXTRA_PAGE, start=EXTRA_PAGE)


def first_pages_text(citekey: str, pages: int = PAGES, start: int = 1) -> str:
    import core.db as db
    conn = db.get_connection()
    try:
        rows = conn.execute("SELECT text FROM pages WHERE citekey = ? AND page_number BETWEEN ? AND ? "
                            "ORDER BY page_number", (citekey, start, pages)).fetchall()
    finally:
        conn.close()
    return "\n".join((r[0] or "")[:MAX_CHARS] for r in rows)


def precheck(citekey: str) -> Dict:
    """classify() of one paper plus the user's override (badge = override when set)."""
    import core.db as db
    out = classify_paper(*_paper_texts(citekey))
    paper = db.get_paper(citekey) or {}
    override = paper.get("precheck_override") if paper.get("precheck_override") in BADGES else None
    out.update(auto=out["badge"], override=override, badge=override or out["badge"])
    return out


def precheck_waiting(citekeys: Optional[List[str]] = None) -> Dict[str, Dict]:
    """{citekey: precheck()} for the papers that have page text and are not analyzed yet."""
    import core.db as db
    out = {}
    for p in db.list_papers():
        ck = p["citekey"]
        if citekeys is not None and ck not in citekeys:
            continue
        if p.get("extracted_at") or not p.get("pages"):
            continue
        out[ck] = precheck(ck)
    return out


def set_override(citekey: str, badge: Optional[str]) -> None:
    """Save the user's pre-check answer and log it (support_log, note 'precheck')."""
    import core.db as db
    auto = classify_paper(*_paper_texts(citekey))["badge"]
    value = badge if badge in BADGES and badge != auto else None
    db.set_precheck_override(citekey, value)
    conn = db.get_connection()
    try:
        conn.execute("INSERT INTO support_log (citekey, auto_badge, user_badge, note) VALUES (?, ?, ?, ?)",
                     (citekey, auto, badge, "precheck"))
        conn.commit()
    finally:
        conn.close()
