"""Clean text selected in a PDF and keep one `(p.X)` marker per page in a matrix cell. Pure Python."""

from __future__ import annotations

import re

# Quotes from the same page share one line and one page marker.
SEPARATOR = " • "
NOTE_SEPARATOR = " — "


def clean_quote(text: str) -> str:
    """Join words hyphenated across lines and collapse whitespace."""
    out = (text or "").replace("­", "")
    # "perfec-\ntionism" is one word; "human-\nAI" keeps its hyphen.
    out = re.sub(r"(?<=[^\W\d_])-[ \t]*\r?\n\s*(?=[a-z])", "", out)
    out = re.sub(r"(?<=\w)-[ \t]*\r?\n\s*(?=\w)", "-", out)
    return " ".join(out.split())


def _suffix(page: int) -> str:
    return f" (p.{int(page)})"


def merge_cell_text(existing: str, new: str, page: int) -> str:
    """Add `new` (found on `page`) to a cell without repeating the page marker or the same quote."""
    suffix = _suffix(page)
    piece = (new or "").strip()
    if piece.endswith(suffix.strip()):
        piece = piece[: -len(suffix.strip())].rstrip()
    lines = (existing or "").rstrip().split("\n") if (existing or "").strip() else []
    if not piece:
        return "\n".join(lines)
    for index, line in enumerate(lines):
        if not line.rstrip().endswith(suffix.strip()):
            continue
        body = line.rstrip()[: -len(suffix.strip())].rstrip()
        parts = body.split(SEPARATOR)
        if any(part == piece or part.startswith(piece + NOTE_SEPARATOR) for part in parts):
            return "\n".join(lines)
        lines[index] = SEPARATOR.join([*parts, piece]) + suffix
        return "\n".join(lines)
    return "\n".join([*lines, piece + suffix])


def remove_from_cell(existing: str, quote: str, page: int) -> str:
    """Remove one quote (and the note typed with it) from a cell; text edited by hand is left alone."""
    suffix = _suffix(page).strip()
    out = []
    removed = False
    for line in (existing or "").split("\n"):
        if not removed and line.rstrip().endswith(suffix):
            parts = line.rstrip()[: -len(suffix)].rstrip().split(SEPARATOR)
            for part in parts:
                if part == quote or part.startswith(quote + NOTE_SEPARATOR):
                    parts.remove(part)
                    removed = True
                    break
            if removed:
                if parts:
                    out.append(f"{SEPARATOR.join(parts)} {suffix}")
                continue
        out.append(line)
    return "\n".join(out).strip()


PAGE_MARKER = r"[ \t]*\(pp?\.\s*[\d ,]+\)"


def strip_page_markers(content: str) -> str:
    """The cell text without its `(p.X)` markers."""
    return re.sub(PAGE_MARKER, "", content or "").strip()


def page_markers(content: str) -> list[int]:
    """Page numbers named by `(p.X)` or `(pp.X, Y)` markers, in order of appearance."""
    pages: list[int] = []
    for group in re.findall(r"\(pp?\.\s*([\d ,]+)\)", content or ""):
        for number in re.findall(r"\d+", group):
            if int(number) not in pages:
                pages.append(int(number))
    return pages
