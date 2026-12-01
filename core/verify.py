# core/verify.py
"""Step 2 check: is each quote really on the page the AI said?

Pure Python (rapidfuzz), no LLM. The page text stored by ingest.py (PyMuPDF,
PDF page numbers) is the ground truth.

Labels
- VERIFIED    : the quote is found on the stated page (or starts there and runs onto the next page)
- PAGE_FIXED  : the quote is found, but on another page -> verified_page holds the right page
                (searched first on the stated page ±1, then in the whole paper)
- UNVERIFIED  : not found well enough anywhere in the paper (shown in yellow later)
"""

import re
from typing import Dict, Optional, Tuple

from rapidfuzz import fuzz

THRESHOLD = 85      # minimum similarity (0-100), as in the guidebook
MIN_QUOTE_LEN = 20  # very short quotes match almost anywhere, so they are not trusted
SEARCH_RADIUS = 1   # also look 1 page before and after the stated page
FAR_MIN_QUOTE_LEN = 40  # searching the WHOLE paper needs a longer quote (fewer chance matches)

_HYPHENS = "-­‐‑‒–—−"  # normal, soft, unicode dashes, minus
_QUOTE_MAP = str.maketrans({
    "‘": "'", "’": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "‟": '"', "″": '"',
    "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl",
})


def clean(text: Optional[str]) -> str:
    """Make PDF text and quotes comparable: same quotes, no hyphens, no line breaks."""
    if not text:
        return ""
    text = text.translate(_QUOTE_MAP).lower()
    # "experi-\nence" -> "experience": drop a hyphen at a line end together with the break
    text = re.sub(f"[{_HYPHENS}]\\s*\\n\\s*", "", text)
    # drop all other hyphens too, so "decision-support" == "decisionsupport" on both sides
    text = re.sub(f"[{_HYPHENS}]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def verify_quote(quote: Optional[str], page: Optional[int],
                 pages: Dict[int, str]) -> Tuple[str, float, Optional[int]]:
    """Check one quote.

    quote: the sentence the AI copied; page: the PDF page it gave;
    pages: {page_number: text} of the whole paper.
    Returns (status, best_score, verified_page).
    """
    q = clean(quote)
    if len(q) < MIN_QUOTE_LEN or not pages:
        return "UNVERIFIED", 0.0, None

    cleaned = {n: clean(t) for n, t in pages.items()}
    stated = page if isinstance(page, int) else None

    if stated is not None:
        # 1) the stated page and its neighbours (stated page first, so it wins any tie)
        nearby = range(stated - SEARCH_RADIUS, stated + SEARCH_RADIUS + 1)
        starts = sorted((n for n in nearby if n in cleaned), key=lambda n: n != stated)
        best_score, best_page = _best_match(q, starts, cleaned)
        # 2) not found nearby: the AI may be several pages off (e.g. Kim_2023 said p.16,
        #    the sentence is on p.14). Search the whole paper, only for long enough quotes.
        if best_score < THRESHOLD and len(q) >= FAR_MIN_QUOTE_LEN:
            far_score, far_page = _best_match(q, sorted(cleaned), cleaned)
            if far_score > best_score:
                best_score, best_page = far_score, far_page
    else:
        best_score, best_page = _best_match(q, sorted(cleaned), cleaned)  # no page given
    best_score = round(best_score, 1)

    if best_score < THRESHOLD:
        return "UNVERIFIED", best_score, None
    if best_page == stated:
        return "VERIFIED", best_score, best_page
    return "PAGE_FIXED", best_score, best_page


def _best_match(q: str, starts, cleaned: Dict[int, str]) -> Tuple[float, Optional[int]]:
    """Best similarity of the cleaned quote q over the given start pages.
    Each page is tried alone, then joined with the next page (for a sentence that runs from
    the bottom of one page onto the next). On a tie the earlier candidate is kept."""
    candidates = [(n, cleaned[n], False) for n in starts]
    candidates += [(n, cleaned[n] + " " + cleaned[n + 1], True) for n in starts if n + 1 in cleaned]
    best_score, best_page = 0.0, None
    for start, text, joined in candidates:
        score = fuzz.partial_ratio(q, text)
        if score > best_score:
            best_score, best_page = score, start
            # A joined match may lie entirely on the SECOND page (e.g. stated p.10, searched
            # p.11+12, quote is on p.12): then report the second page, not the first.
            if joined and fuzz.partial_ratio(q, cleaned[start + 1]) >= score:
                best_page = start + 1
    return best_score, best_page
