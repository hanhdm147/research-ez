"""3-tier duplicate check between Zotero items and the papers already in Research EZ.

  Tier 1 (hard key, certain)    TIER1_ZOTERO_KEY  the item is already in zotero_sync_map
                                TIER1_DOI         same normalized DOI
  Tier 2 (physical identity)    TIER2_PDF_HASH    same SHA-256 of the main PDF (catches a PDF the
                                                  user uploaded by hand before connecting Zotero)
                                TIER2_CITEKEY     same citekey (case-insensitive), unless both sides
                                                  have DOIs and they differ
  Tier 3 (fuzzy, never automatic)
                                TIER3_FUZZY       normalized title similarity >= 0.92 AND same first
                                                  author surname AND same year. Shown to the user, who
                                                  picks merge / import as new / skip.
No match -> NEW. Pure functions: no database, no network.
"""

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from rapidfuzz import fuzz

from core.paper_id import clean_surname
from core.zotero_models import normalize_doi, normalize_title

FUZZY_THRESHOLD = 0.92


@dataclass
class Match:
    tier: str                 # NEW | TIER1_ZOTERO_KEY | TIER1_DOI | TIER2_PDF_HASH | TIER2_CITEKEY | TIER3_FUZZY
    citekey: Optional[str] = None
    score: float = 1.0

    @property
    def automatic(self) -> bool:
        return self.tier.startswith(("TIER1", "TIER2"))


def surname_key(name: str) -> str:
    return clean_surname(name or "").lower()


def title_similarity(a: str, b: str) -> float:
    a, b = normalize_title(a), normalize_title(b)
    if not a or not b:
        return 0.0
    return fuzz.ratio(a, b) / 100.0


class PaperIndex:
    """Lookup tables over the existing papers (dicts with citekey, doi, sha256, title,
    first_author, year). New papers planned in the same run are added with add()."""

    def __init__(self, papers: Iterable[Dict]):
        self.papers: List[Dict] = []
        self.by_doi: Dict[str, str] = {}
        self.by_hash: Dict[str, str] = {}
        self.by_key: Dict[str, Dict] = {}
        for p in papers:
            self.add(p)

    def add(self, p: Dict) -> None:
        self.papers.append(p)
        ck = p.get("citekey")
        if not ck:
            return
        d = normalize_doi(p.get("doi") or "")
        if d:
            self.by_doi.setdefault(d, ck)
        if p.get("sha256"):
            self.by_hash.setdefault(p["sha256"], ck)
        self.by_key.setdefault(ck.lower(), p)

    def match(self, doi: str = "", pdf_sha256: str = "", citekey: str = "", title: str = "",
              first_author: str = "", year: Optional[int] = None, mapped_citekey: Optional[str] = None) -> Match:
        if mapped_citekey and mapped_citekey.lower() in self.by_key:
            return Match("TIER1_ZOTERO_KEY", self.by_key[mapped_citekey.lower()]["citekey"])
        d = normalize_doi(doi)
        if d and d in self.by_doi:
            return Match("TIER1_DOI", self.by_doi[d])
        if pdf_sha256 and pdf_sha256 in self.by_hash:
            return Match("TIER2_PDF_HASH", self.by_hash[pdf_sha256])
        if citekey and citekey.lower() in self.by_key:
            other = self.by_key[citekey.lower()]
            od = normalize_doi(other.get("doi") or "")
            if not (d and od and d != od):
                return Match("TIER2_CITEKEY", other["citekey"])
        best: Optional[Match] = None
        if title and year:
            sk = surname_key(first_author)
            for p in self.papers:
                if not p.get("citekey") or p.get("year") != year or surname_key(p.get("first_author", "")) != sk:
                    continue
                s = title_similarity(title, p.get("title") or "")
                if s >= FUZZY_THRESHOLD and (best is None or s > best.score):
                    best = Match("TIER3_FUZZY", p["citekey"], s)
        return best or Match("NEW")
