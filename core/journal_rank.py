"""Journal ranking next to OpenAlex results (FB-33). Automatic, no file upload. No UI text.

Two sources, each shown with its name and year in the UI:
  1. OpenAlex `primary_location.source.listed_in` (seen in the live API on 2026-12-03, e.g. Tourism
     Management -> ['abdc-a-star', 'fnege-1', ...]). It carries the ABDC Journal Quality List rating
     (A*, A, B, C) and a few national lists, for free, with every search result. Codes we do not
     know are shown as they are.
  2. A small curated list shipped with the app (CURATED below, matched by journal name): FT50, UTD24,
     the AIS Senior Scholars' basket of 11, and common tourism / hospitality journals, with an SSCI
     flag ONLY where we are confident the journal is in the Social Sciences Citation Index; every
     other journal shows SSCI "unknown". This list is a convenience, not an official Clarivate
     list (the JCR / SSCI master list is licensed and has no free API).
Scimago (SJR quartiles) was checked on 2026-12-03: its download URL answers automated requests with a
browser challenge (HTTP 403), so it cannot be fetched automatically and bypassing that is not done.
Quartiles are therefore not shown.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

CURATED_SOURCE = "Research EZ curated list (FT50 2026, UTD24, AIS basket, tourism journals), 2026"
OPENALEX_SOURCE = "OpenAlex listed_in (live)"

# FT50 as revised by the Financial Times effective 29 April 2026: Human Relations, Journal of Business
# Ethics and Organization Studies removed; Academy of Management Annals, American Sociological Review and
# Psychological Science added. Source checked 2026-12-04: University of Alberta "Top Journals in Business and
# Management List" (updated 30 April 2026); ft.com could not be read automatically. OpenAlex also tags
# sources with "ft50" in listed_in (its own copy, version unknown); both are used (core/journal_tiers.py).
FT50 = """Academy of Management Annals; Academy of Management Journal; Academy of Management Review;
Accounting, Organizations and Society; Administrative Science Quarterly; American Economic Review;
American Sociological Review; Contemporary Accounting Research; Econometrica;
Entrepreneurship Theory and Practice; Harvard Business Review; Human Resource Management;
Information Systems Research; Journal of Accounting and Economics; Journal of Accounting Research;
Journal of Applied Psychology; Journal of Business Venturing;
Journal of Consumer Psychology; Journal of Consumer Research; Journal of Finance;
Journal of Financial and Quantitative Analysis; Journal of Financial Economics;
Journal of International Business Studies; Journal of Management; Journal of Management Information Systems;
Journal of Management Studies; Journal of Marketing; Journal of Marketing Research;
Journal of Operations Management; Journal of Political Economy; Journal of the Academy of Marketing Science;
Management Science; Manufacturing and Service Operations Management; Marketing Science; MIS Quarterly;
Operations Research; Organization Science;
Organizational Behavior and Human Decision Processes; Production and Operations Management;
Psychological Science; Quarterly Journal of Economics; Research Policy; Review of Accounting Studies;
Review of Economic Studies; Review of Finance; Review of Financial Studies; MIT Sloan Management Review;
Strategic Entrepreneurship Journal; Strategic Management Journal; The Accounting Review"""

UTD24 = """The Accounting Review; Journal of Accounting and Economics; Journal of Accounting Research;
Journal of Finance; Journal of Financial Economics; Review of Financial Studies; Information Systems Research;
INFORMS Journal on Computing; MIS Quarterly; Journal of Consumer Research; Journal of Marketing;
Journal of Marketing Research; Marketing Science; Management Science; Operations Research;
Journal of Operations Management; Manufacturing and Service Operations Management;
Production and Operations Management; Academy of Management Journal; Academy of Management Review;
Administrative Science Quarterly; Organization Science; Journal of International Business Studies;
Strategic Management Journal"""

AIS_BASKET = """European Journal of Information Systems; Information Systems Journal; Information Systems Research;
Journal of the Association for Information Systems; Journal of Information Technology;
Journal of Management Information Systems; Journal of Strategic Information Systems; MIS Quarterly;
Decision Support Systems; Information and Management; Information and Organization"""

TOURISM = """Tourism Management; Annals of Tourism Research; Journal of Travel Research;
International Journal of Hospitality Management; International Journal of Contemporary Hospitality Management;
Journal of Sustainable Tourism; Current Issues in Tourism; Journal of Travel and Tourism Marketing;
Tourism Management Perspectives; Journal of Hospitality and Tourism Management;
Journal of Destination Marketing and Management; Tourism Review; Journal of Hospitality and Tourism Research;
Cornell Hospitality Quarterly; Asia Pacific Journal of Tourism Research; Tourism Economics;
International Journal of Tourism Research"""

# Journals we are confident are SSCI-indexed (checked against our knowledge of the 2024-2025 lists;
# leave a journal out when unsure: it then shows "unknown").
NOT_SURE_SSCI = {"harvard business review", "mit sloan management review", "informs journal on computing",
                 "operations research", "manufacturing and service operations management",
                 "production and operations management", "review of finance", "journal of information technology",
                 "information and organization"}

ABDC = {"abdc-a-star": "A*", "abdc-a": "A", "abdc-b": "B", "abdc-c": "C"}


def norm(name: Optional[str]) -> str:
    t = (name or "").lower().replace("&amp;", "and").replace("&", "and")
    t = re.sub(r"^the\s+", "", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " ".join(t.split())


def _names(block: str) -> List[str]:
    return [norm(n) for n in block.replace("\n", " ").split(";") if n.strip()]


CURATED: Dict[str, Dict] = {}
for _label, _block in (("FT50", FT50), ("UTD24", UTD24), ("AIS basket", AIS_BASKET), ("Tourism top", TOURISM)):
    for _n in _names(_block):
        entry = CURATED.setdefault(_n, {"lists": [], "ssci": None})
        entry["lists"].append(_label)
for _n, _entry in CURATED.items():
    _entry["ssci"] = None if _n in NOT_SURE_SSCI else True


def rank(journal: Optional[str], listed_in: Optional[List[str]] = None) -> Dict:
    """{"abdc": "A*" | None, "lists": [...], "ssci": True | None, "other": [raw listed_in codes],
    "sources": [...]} for one journal. ssci None = unknown (never False: we have no full list)."""
    listed_in = list(listed_in or [])
    abdc = next((ABDC[c] for c in listed_in if c in ABDC), None)
    cur = CURATED.get(norm(journal)) or {}
    sources = []
    if listed_in:
        sources.append(OPENALEX_SOURCE)
    if cur:
        sources.append(CURATED_SOURCE)
    return {"abdc": abdc, "lists": list(cur.get("lists") or []), "ssci": cur.get("ssci"),
            "other": [c for c in listed_in if c not in ABDC], "sources": sources}


def badge_codes(r: Dict) -> List[str]:
    """Short labels for a badge row, e.g. ['ABDC A*', 'SSCI', 'FT50']."""
    out = []
    if r.get("abdc"):
        out.append(f"ABDC {r['abdc']}")
    if r.get("ssci"):
        out.append("SSCI")
    out += r.get("lists") or []
    return out
