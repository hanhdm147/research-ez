"""Sentence-ID grounding and quote repair for the Key Paper Reader. Pure Python, no AI, no UI text.

Free models paraphrase when asked to copy a sentence word for word (seen on 04/12: a re-read of the
same paper turned "Verified" quotes into "Paraphrased"). So the model never copies text any more:

1. number_pages(): the selected PDF pages are split into sentences and numbered "[P{page}-S{n}]".
   Sentence splitting uses pySBD when it is installed (it knows "et al.", "Fig. 2.", "p. 12"), else
   a regex splitter with the same abbreviation guard.
2. The model answers with sentence ids only; resolve_ids() turns them into the exact sentence text
   and its PDF page: the quote is the PDF text by construction ("verified").
3. repair_quote() is the fallback for an answer that still carries a raw quote (or an id that does
   not exist): rapidfuzz against every sentence of the paper. Score >= 90 (and a similar length)
   -> "repaired" (the exact PDF sentence replaces the quote), 75-89 -> "likely" (confirm),
   below 75 -> "paraphrased" (the UI says "Check").
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process, utils

ID_RE = re.compile(r"P(\d+)-S(\d+)", re.I)
MIN_SENTENCE = 20          # shorter pieces (page numbers, running heads) get no id
REPAIRED, LIKELY = 90, 75  # rapidfuzz score thresholds
LEN_RATIO = (0.6, 1.4)     # quote length / sentence length accepted for a repair
_ABBR = re.compile(r"\b(?:et al|e\.g|i\.e|cf|vs|Fig|Figs|Tab|Eq|Eqs|No|Vol|pp|p|ca|approx|resp|Dr|Prof)\.$", re.I)

try:   # optional: better sentence boundaries in academic text
    import pysbd as _pysbd
    _SEG = _pysbd.Segmenter(language="en", clean=False)
except Exception:  # noqa: BLE001 - not installed: the regex splitter is used
    _SEG = None


def flatten(text: str) -> str:
    """Join words broken at a line end ("algo-\\nrithm") and collapse white space."""
    text = re.sub(r"(\w)-\n(?=[a-z])", r"\1", text or "")
    return " ".join(text.replace("­", "").split())


def split_sentences(text: str) -> List[str]:
    flat = flatten(text)
    if not flat:
        return []
    if _SEG is not None:
        parts = [p.strip() for p in _SEG.segment(flat)]
    else:
        parts, buf = [], ""
        for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z(\"“\[])", flat):
            buf = f"{buf} {piece}".strip() if buf else piece
            if _ABBR.search(buf):        # "et al." / "Fig." / "p." is not the end of a sentence
                continue
            parts.append(buf)
            buf = ""
        if buf:
            parts.append(buf)
    return [p for p in (x.strip() for x in parts) if len(p) >= MIN_SENTENCE]


def sentence_map(pages: Dict[int, str], chosen: Optional[List[int]] = None) -> Dict[str, Tuple[int, str]]:
    """{"P3-S12": (3, sentence)} for the chosen pages (all pages when None), in page order."""
    out: Dict[str, Tuple[int, str]] = {}
    for n in sorted(chosen if chosen is not None else pages):
        for i, s in enumerate(split_sentences(pages.get(n) or ""), start=1):
            out[f"P{n}-S{i}"] = (n, s)
    return out


def number_pages(smap: Dict[str, Tuple[int, str]], max_chars: int) -> str:
    """The prompt text: one '=== PDF page N ===' block per page, one '[Pn-Sm] sentence' per line."""
    lines, total, page = [], 0, None
    for sid, (n, s) in smap.items():
        line = f"[{sid}] {s}"
        if n != page:
            line = f"\n=== PDF page {n} ===\n" + line
            page = n
        if total + len(line) > max_chars:
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines).strip()


def norm_id(raw) -> Optional[str]:
    m = ID_RE.search(str(raw or ""))
    return f"P{int(m.group(1))}-S{int(m.group(2))}" if m else None


def resolve_ids(ids, smap: Dict[str, Tuple[int, str]], limit: int = 2) -> Tuple[Optional[int], str, List[str]]:
    """(page, exact text, valid ids) for the ids the model gave; at most `limit` sentences, all on the page
    of the first valid id (a quote never spans pages)."""
    valid: List[str] = []
    for raw in ids or []:
        sid = norm_id(raw)
        if sid and sid in smap and sid not in valid:
            if valid and smap[sid][0] != smap[valid[0]][0]:
                continue
            valid.append(sid)
        if len(valid) >= limit:
            break
    if not valid:
        return None, "", []
    valid.sort(key=lambda s: int(ID_RE.search(s).group(2)))
    return smap[valid[0]][0], " ".join(smap[s][1] for s in valid), valid


def repair_quote(quote: str, smap: Dict[str, Tuple[int, str]],
                 hint_page: Optional[int] = None) -> Tuple[str, Optional[int], str, float]:
    """(status, page, text, score). status: repaired | likely | paraphrased (see module doc).
    The sentence on the hinted page wins a tie."""
    q = flatten(quote)
    if len(q) < MIN_SENTENCE or not smap:
        return "paraphrased", None, q, 0.0
    keys = sorted(smap, key=lambda k: smap[k][0] != hint_page)   # hinted page first: wins a tie
    choices = [smap[k][1] for k in keys]
    best = (0.0, None)
    for _text, score, idx in process.extract(q, choices, scorer=fuzz.token_set_ratio,
                                             processor=utils.default_process, limit=8):
        ratio = len(q) / max(1, len(choices[idx]))
        if not LEN_RATIO[0] <= ratio <= LEN_RATIO[1]:
            score = min(score, fuzz.ratio(utils.default_process(q), utils.default_process(choices[idx])))
        if score > best[0]:
            best = (score, idx)
    score, idx = best
    if idx is None or score < LIKELY:
        return "paraphrased", None, q, round(score, 1)
    page, text = smap[keys[idx]]
    return ("repaired" if score >= REPAIRED else "likely"), page, text, round(score, 1)
