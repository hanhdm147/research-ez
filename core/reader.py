"""Research EZ Scout, Screen 2: the Key Paper Reader. One structured LLM call per paper. No UI text.

1. select_pages(): which PDF pages the AI reads (pure Python, no AI):
   - drop the tail from the first page whose line is a stand-alone "References" / "Bibliography" heading
     (looked for in the second half of the paper);
   - body <= 12 pages: send the whole body;
   - otherwise: the first 3 and the last 3 body pages (abstract, introduction, discussion, limitations,
     conclusion) + up to 4 middle pages: those in a PDF bookmark section whose title matches
     theory / model / hypothes* / proposition / result / finding, else the pages with the most
     hypothesis cues (H1, "Hypothesis", "supported", "p < 0.0").
2. One ask_json call: Motivation, RQ, method, hypotheses (with supported / not supported / partial /
   unclear), limitations, future research. Every item carries the PDF page and a verbatim quote.
3. Every quote is checked against the page text (core/verify.py, rapidfuzz): "verified" (found on the
   stated page), "page_fixed" (found on another page: that page is used) or "paraphrased" (not found:
   the UI says "Paraphrased - check").
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field, field_validator, model_validator

from core.verify import verify_quote

BODY_ALL_MAX = 12
EDGE = 3
MIDDLE_MAX = 4
MAX_CHARS = 60000
REF_RE = re.compile(r"^\s*(references|bibliography|literature cited|reference list)\s*$", re.I | re.M)
TOC_RE = re.compile(r"theor|model|hypothes|proposition|result|finding|empirical|analysis", re.I)
CUE_RE = re.compile(r"\bH\d{1,2}[a-z]?\b|\bhypothes[ie]s\b|\bproposition\s+\d|\bsupported\b|p\s*[<≤]\s*0?\.0", re.I)


# ------------------------------------------------------------------ page selection
def body_end(pages: Dict[int, str]) -> int:
    """Last body page (before the reference list)."""
    nums = sorted(pages)
    if not nums:
        return 0
    half = nums[len(nums) // 2]
    for n in nums:
        if n >= half and REF_RE.search(pages[n] or ""):
            # the heading may sit at the bottom of the last body page: keep that page
            text = pages[n] or ""
            m = REF_RE.search(text)
            return n if m and m.start() > len(text) * 0.3 else max(nums[0], n - 1)
    return nums[-1]


def select_pages(pages: Dict[int, str], toc: Optional[List[Tuple[int, str, int]]] = None) -> Tuple[List[int], str]:
    """(sorted page numbers, rule) where rule is all_body / edges_toc / edges_cues."""
    nums = sorted(pages)
    if not nums:
        return [], "empty"
    end = body_end(pages)
    body = [n for n in nums if n <= end]
    if len(body) <= BODY_ALL_MAX:
        return body, "all_body"
    chosen = set(body[:EDGE]) | set(body[-EDGE:])
    middle = [n for n in body if n not in chosen]
    picked: List[int] = []
    rule = "edges_cues"
    if toc:
        starts = sorted((p, title) for _lvl, title, p in toc if isinstance(p, int) and p > 0)
        for i, (p, title) in enumerate(starts):
            if TOC_RE.search(title or ""):
                nxt = starts[i + 1][0] if i + 1 < len(starts) else end + 1
                picked += [n for n in range(p, min(nxt, end + 1)) if n in middle]
        picked = list(dict.fromkeys(picked))
        if picked:
            rule = "edges_toc"
            if len(picked) > MIDDLE_MAX:   # too many: keep the pages with the most hypothesis cues
                picked = sorted(picked, key=lambda n: -len(CUE_RE.findall(pages[n] or "")))[:MIDDLE_MAX]
    if not picked:
        scored = sorted(middle, key=lambda n: (-len(CUE_RE.findall(pages[n] or "")), n))
        picked = [n for n in scored[:MIDDLE_MAX] if CUE_RE.search(pages[n] or "")]
    chosen |= set(picked)
    return sorted(chosen), rule


def pages_text(pages: Dict[int, str], chosen: List[int], max_chars: int = MAX_CHARS) -> str:
    parts, total = [], 0
    for n in chosen:
        block = f"=== PDF page {n} ===\n{(pages.get(n) or '').strip()}\n"
        if total + len(block) > max_chars:
            block = block[:max(0, max_chars - total)]
        parts.append(block)
        total += len(block)
        if total >= max_chars:
            break
    return "\n".join(parts)


def read_toc(pdf_path: str) -> List[Tuple[int, str, int]]:
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz
    try:
        with fitz.open(pdf_path) as doc:
            return [(lvl, title, page) for lvl, title, page in doc.get_toc(simple=True)]
    except Exception:  # noqa: BLE001 - no bookmarks is normal
        return []


# ------------------------------------------------------------------ LLM schema and prompt
# Free models sometimes bend the shape (seen on 04/12 with a real paper: "method" came back as
# {"text": ..., "page": ...}, which threw the whole answer away after a 2-minute call). The validators
# below accept such near misses instead of failing: an object where a string is expected, a string
# where an object is expected, "p. 5" as a page, a single item or null where a list is expected.
def _as_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        return str(v.get("text") or v.get("statement") or v.get("value") or "")
    if isinstance(v, list):
        return "; ".join(_as_text(x) for x in v if x)
    return str(v)


def _as_page(v):
    if v is None or isinstance(v, int):
        return v
    m = re.search(r"\d+", str(v))
    return int(m.group()) if m else None


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


class Cited(BaseModel):
    text: str = ""
    page: Optional[int] = None
    quote: str = ""

    @model_validator(mode="before")
    @classmethod
    def _shape(cls, v):
        if v is None:
            return {}
        return {"text": v} if isinstance(v, str) else v

    _txt = field_validator("text", "quote", mode="before")(lambda v: _as_text(v))
    _pg = field_validator("page", mode="before")(lambda v: _as_page(v))


class Hypothesis(BaseModel):
    label: str = ""
    statement: str = ""
    result: str = "unclear"
    page: Optional[int] = None
    quote: str = ""

    _txt = field_validator("label", "statement", "result", "quote", mode="before")(lambda v: _as_text(v))
    _pg = field_validator("page", mode="before")(lambda v: _as_page(v))


class ReaderOut(BaseModel):
    motivation: Cited = Field(default_factory=Cited)
    rq: Cited = Field(default_factory=Cited)
    method: str = ""
    hypotheses: List[Hypothesis] = Field(default_factory=list)
    limitations: List[Cited] = Field(default_factory=list)
    future_research: List[Cited] = Field(default_factory=list)

    _method = field_validator("method", mode="before")(lambda v: _as_text(v))
    _lists = field_validator("hypotheses", "limitations", "future_research", mode="before")(lambda v: _as_list(v))


def reader_prompt(title: str, text: str, curiosity: str = "") -> str:
    note = f"\nThe reader is especially curious about: {curiosity.strip()}\n" if curiosity.strip() else ""
    return (
        "You read selected pages of one empirical journal paper for a PhD student's literature review.\n"
        f"Paper: {title}\n{note}\n"
        "Return JSON with:\n"
        "- motivation: the problem / tension that motivates the study (text <= 30 words)\n"
        "- rq: the research question(s), written as a question (text <= 30 words)\n"
        "- method: ONE plain string, not an object: design, sample and analysis in <= 20 words\n"
        "  (e.g. 'online experiment, N = 1,200, ANOVA')\n"
        "- hypotheses: every formally stated hypothesis or proposition: label (H1, H2a ...), statement (<= 30 words),\n"
        "  result = supported | not_supported | partial | unclear (from the results; unclear when not reported)\n"
        "- limitations: limitations the AUTHORS state (text <= 30 words each, at most 5)\n"
        "- future_research: directions for future research the AUTHORS state (text <= 30 words each, at most 5)\n"
        "Every item has page = the PDF page number shown in the '=== PDF page N ===' marker where you found it, and\n"
        "quote = ONE sentence copied EXACTLY, word for word, from that page (no ellipsis, no paraphrase).\n"
        "For a hypothesis the quote is the sentence that reports its result when there is one, else its statement.\n"
        "Use only these pages. If something is not there, leave it empty. Do not invent.\n\n" + text)


# ------------------------------------------------------------------ checking the answer
def _check(quote: str, page: Optional[int], pages: Dict[int, str]) -> Tuple[str, Optional[int]]:
    status, _score, found = verify_quote(quote, page, pages)
    if status == "VERIFIED":
        return "verified", found
    if status == "PAGE_FIXED":
        return "page_fixed", found
    return "paraphrased", None


def to_fields(answer: ReaderOut, pages: Dict[int, str]) -> List[Dict]:
    out: List[Dict] = []

    def add(field, text, page, quote, label="", result=""):
        if not (text or "").strip() and not (quote or "").strip():
            return
        verify, vpage = _check(quote, page, pages)
        out.append({"field": field, "text": " ".join((text or "").split()), "label": label, "result": result,
                    "page": vpage or page, "quote": " ".join((quote or "").split()), "verify": verify,
                    "verified_page": vpage})

    add("motivation", answer.motivation.text, answer.motivation.page, answer.motivation.quote)
    add("rq", answer.rq.text, answer.rq.page, answer.rq.quote)
    if answer.method.strip():
        out.append({"field": "method", "text": " ".join(answer.method.split())[:200], "label": "", "result": "",
                    "page": None, "quote": "", "verify": "", "verified_page": None})
    for h in answer.hypotheses[:20]:
        res = h.result if h.result in ("supported", "not_supported", "partial", "unclear") else "unclear"
        add("hypothesis", h.statement, h.page, h.quote, label=h.label.strip()[:12], result=res)
    for c in answer.limitations[:5]:
        add("limitation", c.text, c.page, c.quote)
    for c in answer.future_research[:5]:
        add("future", c.text, c.page, c.quote)
    return out


def read_paper(pages: Dict[int, str], title: str, ask: Callable, toc=None, curiosity: str = "") -> Dict:
    """{fields, pages_sent, rule}. ask(prompt, schema) -> ReaderOut (raises when no provider works)."""
    chosen, rule = select_pages(pages, toc)
    if not chosen:
        return {"fields": [], "pages_sent": [], "rule": rule}
    answer = ask(reader_prompt(title, pages_text(pages, chosen), curiosity), ReaderOut)
    return {"fields": to_fields(answer, pages), "pages_sent": chosen, "rule": rule}
