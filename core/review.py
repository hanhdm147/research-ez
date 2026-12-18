"""Helpers for the review tab (step 4): find edited cells, show a quote on its page.

Kept outside ui/classic_tools.py so they can be tested without starting Streamlit
(see tests/test_review_tab.py).
"""

import html
import math
from typing import Dict, List, Tuple

import pandas as pd
from rapidfuzz import fuzz

HIGHLIGHT_MIN_SCORE = 70  # below this, no part of the page is marked as the quote


def _norm(v):
    """One empty value for None / NaN / '' / spaces; whole floats and bools as int."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, str):
        return v.strip() or None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def same_value(a, b) -> bool:
    """Cell equality used to decide whether the user changed a cell."""
    try:
        return _norm(a) == _norm(b)
    except (TypeError, ValueError):  # e.g. pandas NA compared with a value
        return str(a) == str(b)


def review_changes(original: pd.DataFrame, edited: pd.DataFrame,
                   columns: List[str]) -> Dict[int, Dict]:
    """{row index (relationship id, or any text key): {column: new value}} for every changed cell.
    Rows are matched by index, so it works whatever filter or order is shown."""
    changes: Dict[int, Dict] = {}
    for rel_id, row in edited.iterrows():
        if rel_id not in original.index:
            continue
        diff = {}
        for c in columns:
            if not same_value(original.at[rel_id, c], row[c]):
                v = row[c]
                diff[c] = None if (isinstance(v, float) and math.isnan(v)) else v
        if diff:
            # numpy integers -> plain int (review tab ids); text keys (e.g. var_key) stay as they are
            changes[rel_id.item() if hasattr(rel_id, "item") else rel_id] = diff
    return changes


def highlight_quote(page_text: str, quote: str) -> Tuple[str, bool]:
    """HTML of the page text with the part closest to the quote marked in yellow.
    Returns (html, found). Matching ignores case and line breaks (rapidfuzz alignment).
    All page text is HTML-escaped before marking."""
    page = " ".join((page_text or "").split())
    q = " ".join((quote or "").split())
    found = False
    body = html.escape(page)
    if page and len(q) >= 10:
        al = fuzz.partial_ratio_alignment(q.lower(), page.lower())
        if al is not None and al.score >= HIGHLIGHT_MIN_SCORE:
            found = True
            body = (html.escape(page[:al.dest_start]) + "<mark>"
                    + html.escape(page[al.dest_start:al.dest_end]) + "</mark>"
                    + html.escape(page[al.dest_end:]))
    box = ('<div style="max-height:320px;overflow-y:auto;border:1px solid rgba(128,128,128,.35);'
           f'border-radius:6px;padding:10px;font-size:0.9rem;line-height:1.5">{body}</div>')
    return box, found
