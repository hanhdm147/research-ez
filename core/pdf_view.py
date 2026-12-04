"""Page-by-page PDF viewer for the Key Paper Reader (PyMuPDF PNGs, no JavaScript). No UI text.

render_page(): one PDF page as PNG with translucent boxes in four colours (motivation, RQ, hypothesis,
limitation / future research) around the quotes found on that page (core/pdf_mark.find_quote_rects:
exact search, then a fuzzy word alignment), plus boxes around the hits of a search term.
search_pdf(): the pages where a term occurs (PyMuPDF search_for, case-insensitive), with hit counts.
The document is opened read-only and never saved.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from core.pdf_mark import find_quote_rects

COLORS = {   # RGB 0-1, drawn at OPACITY
    "motivation": (0.20, 0.45, 0.95),   # blue
    "rq": (0.60, 0.30, 0.90),           # purple
    "hypothesis": (0.15, 0.70, 0.30),   # green
    "limitation": (1.00, 0.70, 0.10),   # amber
    "future": (1.00, 0.70, 0.10),       # amber (same family as limitations: author-stated gap leads)
    "search": (1.00, 0.25, 0.25),       # red outline for search hits
    "note": (0.95, 0.85, 0.10),         # yellow: a quote the user added
}
OPACITY = 0.30
HEX = {k: "#%02x%02x%02x" % tuple(int(c * 255) for c in v) for k, v in COLORS.items()}


def page_count(path: str) -> int:
    import pymupdf
    try:
        with pymupdf.open(path) as doc:
            return doc.page_count
    except Exception:  # noqa: BLE001
        return 0


def render_page(path: str, page_no: int, marks: Sequence[Tuple[str, str]] = (), zoom: float = 1.4,
                search: str = "") -> Optional[Tuple[bytes, List[str]]]:
    """(PNG bytes, kinds of the marks found on the page). marks = [(kind, quote)]; page_no is 1-based.
    None when the file or the page cannot be opened."""
    import pymupdf
    try:
        with pymupdf.open(path) as doc:
            if not 1 <= page_no <= doc.page_count:
                return None
            page = doc[page_no - 1]
            found: List[str] = []
            for kind, quote in marks:
                rects = find_quote_rects(page, quote)
                if rects:
                    found.append(kind)
                for r in rects:
                    page.draw_rect(r + (-1.5, -1.5, 1.5, 1.5), color=None, fill=COLORS.get(kind, COLORS["note"]),
                                   fill_opacity=OPACITY, overlay=True)
            if search and len(search.strip()) >= 2:
                for r in page.search_for(search.strip()):
                    page.draw_rect(r + (-1, -1, 1, 1), color=COLORS["search"], width=1.2, overlay=True)
            png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
            return png, found
    except Exception:  # noqa: BLE001 - a broken page must not break the reader
        return None


def search_pdf(path: str, term: str, limit: int = 40) -> List[Dict]:
    """[{page, hits}] for every page where `term` occurs (case-insensitive), first `limit` pages."""
    import pymupdf
    term = (term or "").strip()
    if len(term) < 2:
        return []
    out = []
    try:
        with pymupdf.open(path) as doc:
            for i, page in enumerate(doc):
                n = len(page.search_for(term))
                if n:
                    out.append({"page": i + 1, "hits": n})
                    if len(out) >= limit:
                        break
    except Exception:  # noqa: BLE001
        return []
    return out


def page_sentences(text: str, min_chars: int = 40) -> List[str]:
    """Sentences of a page text (for the "pick a sentence" drawer): joins hyphenated line breaks."""
    import re
    flat = re.sub(r"-\n(?=[a-z])", "", text or "")
    flat = " ".join(flat.split())
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(“\"])", flat)
    return [p.strip() for p in parts if len(p.strip()) >= min_chars]
