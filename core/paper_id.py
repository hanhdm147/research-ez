# core/paper_id.py
"""Find first author + year of an uploaded PDF and build a unique citekey.

Detection order (stops at the first that works):
  1. DOI printed on page 1-2  -> Crossref API (free, most accurate)
  2. Gemini reads page 1      -> first author surname, year, title
  3. Simple guess             -> most common year on page 1, author "Unknown"
The user can always edit the result in the app before saving.

Citekey rule: Surname_Year, then Surname_Year_2, Surname_Year_3 ... if taken.
"""

import hashlib
import re
import unicodedata
from collections import Counter
from typing import Dict, Iterable, List, Optional

import requests
from pydantic import BaseModel, Field

try:
    import pymupdf as fitz
except ImportError:
    import fitz

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
CROSSREF_MAILTO = "research-ez@example.com"  # put your email here (Crossref etiquette)


class PaperMeta(BaseModel):
    first_author_surname: str = Field(description="Family name of the FIRST author only, e.g. 'Kim'.")
    year: int = Field(description="Publication year, e.g. 2024.")
    title: str = Field(description="Full paper title.")
    journal: str = Field(description="Journal name, or '' if not shown.")
    authors: List[str] = Field(description="All authors in order, as 'Surname, Initials' e.g. 'Kim, J.'.")


# ---------------------------------------------------------------- helpers
def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def first_pages_text(data: bytes, n: int = 2) -> str:
    with fitz.open(stream=data, filetype="pdf") as doc:
        return "\n".join(doc[i].get_text("text") for i in range(min(n, len(doc))))


def clean_surname(name: str) -> str:
    """'Nguyễn' -> 'Nguyen', 'O'Brien' -> 'OBrien', 'van der Berg' -> 'VanderBerg'."""
    name = name.replace("Đ", "D").replace("đ", "d")
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    parts = re.findall(r"[A-Za-z]+", ascii_name)
    if not parts:
        return "Unknown"
    return parts[0].capitalize() + "".join(p if p[0].isupper() else p for p in parts[1:])


def make_citekey(surname: str, year: Optional[int], taken: Iterable[str]) -> str:
    """Han_2026, then Han_2026_2, Han_2026_3 ... (case-insensitive check)."""
    base = f"{clean_surname(surname)}_{year or 'nd'}"
    taken_lower = {t.lower() for t in taken}
    if base.lower() not in taken_lower:
        return base
    n = 2
    while f"{base}_{n}".lower() in taken_lower:
        n += 1
    return f"{base}_{n}"


def _format_author(a: Dict) -> str:
    """Crossref author -> 'Kim, J. H.'"""
    family = a.get("family") or a.get("name") or ""
    initials = " ".join(f"{p[0]}." for p in re.split(r"[\s\-]+", a.get("given", "")) if p)
    return f"{family}, {initials}".strip(", ")


# ---------------------------------------------------------------- detectors
def from_crossref(text: str) -> Optional[Dict]:
    match = DOI_RE.search(text)
    if not match:
        return None
    doi = match.group(1).rstrip(".,;)]}")
    try:
        r = requests.get(f"https://api.crossref.org/works/{doi}",
                         params={"mailto": CROSSREF_MAILTO}, timeout=10)
        if r.status_code != 200:
            return None
        msg = r.json()["message"]
        authors = msg.get("author") or []
        first = next((a for a in authors if a.get("sequence") == "first"), authors[0] if authors else {})
        parts = (msg.get("published") or msg.get("issued") or {}).get("date-parts", [[None]])
        year = parts[0][0] if parts and parts[0] else None
        surname = first.get("family") or first.get("name") or ""
        if not surname or not year:
            return None
        return {"first_author": surname, "year": int(year),
                "title": (msg.get("title") or [""])[0], "doi": doi, "source": "crossref",
                "journal": (msg.get("container-title") or [""])[0],
                "authors": "; ".join(_format_author(a) for a in authors)}
    except (requests.RequestException, KeyError, ValueError, IndexError):
        return None


def from_gemini(text: str, api_key: str, models: List[str]) -> Optional[Dict]:
    if not api_key or not models:
        return None
    from google.genai import types
    from core.gemini_client import make_client

    client = make_client(api_key, 60000)
    prompt = ("From the first page of this academic paper, return: the family name of the FIRST "
              "author, the publication year, the full title, the journal name and the list of "
              "all authors.\n\n" + text[:6000])
    for model in models:
        try:
            resp = client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json",
                                                   response_schema=PaperMeta, temperature=0.0),
            )
            meta = resp.parsed
            if isinstance(meta, PaperMeta):
                return {"first_author": meta.first_author_surname, "year": meta.year,
                        "title": meta.title, "doi": "", "source": "gemini",
                        "journal": meta.journal, "authors": "; ".join(meta.authors)}
        except Exception as e:
            print(f"  paper_id: {model} failed: {str(e)[:120]}")
    return None


def from_guess(text: str) -> Dict:
    years = Counter(int(y) for y in YEAR_RE.findall(text))
    year = years.most_common(1)[0][0] if years else None
    return {"first_author": "Unknown", "year": year, "title": "", "doi": "", "source": "guess",
            "journal": "", "authors": ""}


def detect_metadata(data: bytes, gemini_key: str = "", gemini_models: Optional[List[str]] = None) -> Dict:
    text = first_pages_text(data)
    return (from_crossref(text)
            or from_gemini(text, gemini_key, gemini_models or [])
            or from_guess(text))

# ---------------------------------------------------------------- DOI from a title
TITLE_MATCH_MIN = 90  # similarity (0-100) needed to fill a DOI automatically


def find_doi_by_title(title: str, session=None) -> Optional[Dict]:
    """Look up a DOI on Crossref from a paper title (free, no key).
    Uses query.bibliographic, which Crossref recommends for citation look-up (best match first).
    Returns {"doi", "title", "similarity", "sure"} for the best match, or None if nothing came back.
    sure = True only when the found title is at least TITLE_MATCH_MIN similar to the given one."""
    from rapidfuzz import fuzz

    title = (title or "").strip()
    if len(title) < 10:
        return None
    http = session or requests
    try:
        r = http.get("https://api.crossref.org/works",
                     params={"query.bibliographic": title, "rows": 3, "select": "DOI,title",
                             "mailto": CROSSREF_MAILTO}, timeout=15)
        if r.status_code != 200:
            return None
        items = (r.json().get("message") or {}).get("items") or []
    except (requests.RequestException, ValueError, AttributeError):
        return None
    best = None
    for it in items:
        found_title = (it.get("title") or [""])[0]
        if not it.get("DOI") or not found_title:
            continue
        sim = fuzz.token_sort_ratio(title.lower(), found_title.lower())
        if best is None or sim > best["similarity"]:
            best = {"doi": it["DOI"].lower(), "title": found_title, "similarity": round(sim, 1)}
    if best:
        best["sure"] = best["similarity"] >= TITLE_MATCH_MIN
    return best
