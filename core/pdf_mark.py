"""Mark a quote on the PDF page image (yellow box), for the evidence dialog of the interface.

find_quote_rects(page, quote): where the quote is on a PyMuPDF page, as one rectangle per text line.
  1. exact search (page.search_for) of the quote with normalized spaces;
  2. if that fails (line breaks, hyphenation, β, minus signs, ligatures): a fuzzy alignment of the
     quote with the page words (rapidfuzz, same threshold as the text highlight of core/review.py);
     the words inside the aligned span are joined per text line.
render_marked_page(path, page_no, quote): PNG of the whole page with the boxes drawn, a zoomed PNG
  of the area around the quote, and whether the quote was found.
The boxes are drawn on a copy of the page in memory; the PDF file is never written.
Works only for PDFs with a text layer (a scanned page has no words to find).
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional, Tuple

from rapidfuzz import fuzz

from core.review import HIGHLIGHT_MIN_SCORE

YELLOW = (1.0, 0.86, 0.1)
OPACITY = 0.38
MIN_QUOTE_CHARS = 10

# characters that the PDF text layer and the extracted quote often write differently
_SAME = {"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "­": "",
         "‘": "'", "’": "'", "“": '"', "”": '"', " ": " ",
         "ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}
_SAME_RE = re.compile("|".join(map(re.escape, _SAME)))


def norm(text: str) -> str:
    """Lowercase, NFKC, unify dashes / quotes / ligatures, keep letters, digits and a few signs."""
    text = unicodedata.normalize("NFKC", _SAME_RE.sub(lambda m: _SAME[m.group(0)], text or ""))
    text = re.sub(r"[^\w.=<>+\-%]", " ", text.lower())
    return " ".join(text.split())


def _line_boxes(words) -> list:
    """Join word boxes that are on the same text line (same block and line number)."""
    import pymupdf

    lines = {}
    for w in words:
        key = (w[5], w[6])
        r = pymupdf.Rect(w[:4])
        lines[key] = lines[key] | r if key in lines else r
    return list(lines.values())


def _merge_lines(rects) -> list:
    """Join rectangles that sit on the same line (they overlap vertically), so a box is drawn once
    and the yellow does not get darker where two pieces overlap."""
    out = []
    for r in sorted(rects, key=lambda r: (r.y0, r.x0)):
        for i, o in enumerate(out):
            if min(r.y1, o.y1) - max(r.y0, o.y0) > 0.5 * min(r.height, o.height):
                out[i] = o | r
                break
        else:
            out.append(r)
    return out


def find_quote_rects(page, quote: str) -> list:
    """Rectangles (page coordinates) covering the quote, one per text line; [] when not found."""
    q = " ".join((quote or "").split())
    if len(q) < MIN_QUOTE_CHARS:
        return []
    try:
        rects = page.search_for(q)
    except Exception:
        rects = []
    if rects:
        return _merge_lines(rects)
    words = page.get_text("words")
    if not words:
        return []
    # one string of the normalized page words, with the character span of every word
    parts, spans, pos = [], [], 0
    for w in words:
        n = norm(w[4])
        if not n:
            spans.append(None)
            continue
        parts.append(n)
        spans.append((pos, pos + len(n)))
        pos += len(n) + 1
    page_str = " ".join(parts)
    nq = norm(q)
    if len(nq) < MIN_QUOTE_CHARS or not page_str:
        return []
    al = fuzz.partial_ratio_alignment(nq, page_str)
    if al is None or al.score < HIGHLIGHT_MIN_SCORE:
        return []
    hit = [w for w, sp in zip(words, spans) if sp and sp[0] < al.dest_end and sp[1] > al.dest_start]
    return _merge_lines(_line_boxes(hit))


def render_marked_page(path: str, page_no: int, quote: str, zoom: float = 1.6,
                       zoom_crop: float = 2.6) -> Optional[Tuple[bytes, Optional[bytes], bool]]:
    """(page PNG with yellow boxes, zoomed PNG around the quote or None, found).
    page_no is the 1-based PDF page number. None when the file or the page cannot be opened."""
    import pymupdf

    try:
        with pymupdf.open(path) as doc:
            if not 1 <= page_no <= doc.page_count:
                return None
            page = doc[page_no - 1]
            rects = find_quote_rects(page, quote)
            for r in rects:   # in memory only: the document is never saved
                page.draw_rect(r + (-1.5, -1.5, 1.5, 1.5), color=None, fill=YELLOW, fill_opacity=OPACITY,
                               overlay=True)
            full = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
            crop = None
            if rects:
                area = rects[0]
                for r in rects[1:]:
                    area |= r
                clip = pymupdf.Rect(area.x0 - 30, area.y0 - 40, area.x1 + 30, area.y1 + 40) & page.rect
                crop = page.get_pixmap(matrix=pymupdf.Matrix(zoom_crop, zoom_crop), clip=clip).tobytes("png")
            return full, crop, bool(rects)
    except Exception:
        return None
