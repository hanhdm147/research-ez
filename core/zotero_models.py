"""Shared data model and small helpers for the Zotero import (core/zotero_*.py).

Both readers (core/zotero_local_api.py for a running Zotero, core/zotero_snapshot.py for a
read-only copy of zotero.sqlite when Zotero is closed) return the same ZoteroItem objects, so the
dedup and sync code does not care where the data came from.

Nothing in this module talks to Zotero or writes anything.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import PureWindowsPath
from typing import List, Optional
from urllib.parse import unquote, urlparse

# Item types that count as "academic documents". Notes, attachments, annotations and web
# clippings are skipped (reported as skipped, never imported).
ACADEMIC_TYPES = {
    "journalArticle", "conferencePaper", "preprint", "book", "bookSection", "thesis", "report",
    "manuscript", "dataset", "magazineArticle", "newspaperArticle", "encyclopediaArticle",
    "dictionaryEntry", "standard",
}
NEVER_ITEMS = {"note", "attachment", "annotation"}

# Supplement rule (contract section 5B): file name or attachment title contains one of these words
# (case-insensitive), or ends with _si / _sm, or the attachment has the Zotero tag appendix/supplement.
SUPPLEMENT_RE = re.compile(
    r"(supplement|appendix|appendices|online[\s_\-]*appendix|internet[\s_\-]*appendix|web[\s_\-]*appendix|"
    r"additional[\s_\-]*file|robustness|supporting[\s_\-]*information)", re.IGNORECASE)
SUPPLEMENT_END_RE = re.compile(r"[_\-\s](si|sm)$", re.IGNORECASE)
SUPPLEMENT_TAGS = {"appendix", "supplement"}
# Draft versions lose a tie for the primary PDF when another candidate exists.
DRAFT_RE = re.compile(r"(preprint|working[\s_\-]*paper|ssrn|arxiv|accepted[\s_\-]*manuscript)", re.IGNORECASE)
CITEKEY_EXTRA_RE = re.compile(r"^\s*citation\s*key\s*:\s*(\S+)\s*$", re.IGNORECASE | re.MULTILINE)
DOI_EXTRA_RE = re.compile(r"^\s*DOI\s*:\s*(\S+)\s*$", re.IGNORECASE | re.MULTILINE)
YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")


@dataclass
class ZoteroAttachment:
    key: str
    filename: str = ""
    content_type: str = ""
    link_mode: str = ""              # imported_file / imported_url / linked_file / linked_url
    path: Optional[str] = None       # absolute local path, None if unknown
    problem: str = ""                # "" / FILE_MISSING_ON_DISK / LINKED_BASE_DIR_MISSING
    title: str = ""                  # attachment title shown in Zotero
    tags: List[str] = field(default_factory=list)

    @property
    def is_pdf(self) -> bool:
        return (self.content_type or "").lower() == "application/pdf" or \
            (self.filename or self.path or "").lower().endswith(".pdf")

    @property
    def stem(self) -> str:
        name = self.filename or (PureWindowsPath(self.path).name if self.path else "")
        return name.rsplit(".", 1)[0] if "." in name else name

    @property
    def supplement_source(self) -> str:
        """'' (not a supplement) / AUTO_ZOTERO_TAG / AUTO_FILENAME_RULE."""
        if {t.lower() for t in self.tags} & SUPPLEMENT_TAGS:
            return "AUTO_ZOTERO_TAG"
        title = (self.title or "").rsplit(".", 1)[0]
        for text in (self.stem, title):
            if text and (SUPPLEMENT_RE.search(text) or SUPPLEMENT_END_RE.search(text)):
                return "AUTO_FILENAME_RULE"
        return ""

    @property
    def is_supplement(self) -> bool:
        return bool(self.supplement_source)

    @property
    def is_draft(self) -> bool:
        return bool(DRAFT_RE.search(self.stem) or DRAFT_RE.search(self.title or ""))

    def mtime(self) -> float:
        import os
        try:
            return os.path.getmtime(self.path) if self.path else 0.0
        except OSError:
            return 0.0


@dataclass
class ZoteroItem:
    key: str
    item_type: str
    version: int = 0
    library_id: int = 0
    title: str = ""
    creators: List[dict] = field(default_factory=list)   # [{"lastName", "firstName"} | {"name"}]
    date: str = ""
    doi: str = ""
    journal: str = ""
    extra: str = ""
    citekey_field: str = ""          # native "citationKey" field, if this Zotero version has one
    citekey_bbt: str = ""            # from Better BibTeX (JSON-RPC or better-bibtex.sqlite)
    bbt_pinned: Optional[bool] = None   # known only from better-bibtex.sqlite (None = unknown)
    attachments: List[ZoteroAttachment] = field(default_factory=list)

    # ---------------------------------------------------------- derived values
    @property
    def is_academic(self) -> bool:
        return self.item_type in ACADEMIC_TYPES

    @property
    def year(self) -> Optional[int]:
        m = YEAR_RE.search(self.date or "")
        return int(m.group(1)) if m else None

    @property
    def authors_list(self) -> List[dict]:
        authors = [c for c in self.creators if c.get("creatorType", "author") == "author"]
        return authors or list(self.creators)

    @property
    def first_author(self) -> str:
        a = self.authors_list
        if not a:
            return ""
        return a[0].get("lastName") or a[0].get("name") or ""

    @property
    def authors(self) -> str:
        """'Kim, J.; Lee, S. H.' like core/paper_id.py writes it."""
        out = []
        for c in self.authors_list:
            last = c.get("lastName") or c.get("name") or ""
            initials = " ".join(f"{p[0]}." for p in re.split(r"[\s\-]+", c.get("firstName") or "") if p)
            out.append(f"{last}, {initials}".strip(", "))
        return "; ".join(x for x in out if x)

    @property
    def doi_norm(self) -> str:
        return normalize_doi(self.doi or _first(DOI_EXTRA_RE, self.extra))

    @property
    def zotero_citekey(self) -> str:
        """Better BibTeX key first, then the native field, then a 'Citation Key:' line in Extra."""
        return (self.citekey_bbt or self.citekey_field or _first(CITEKEY_EXTRA_RE, self.extra)).strip()

    @property
    def citekey_source(self) -> str:
        """BBT_PINNED | BBT_DYNAMIC | ZOTERO_EXTRA | APP_GENERATED (contract section 2).
        BBT pins a key by writing it to the item (Citation Key field / 'Citation Key:' in Extra)."""
        written = (self.citekey_field or _first(CITEKEY_EXTRA_RE, self.extra)).strip()
        if self.citekey_bbt:
            pinned = self.bbt_pinned or (written and written == self.citekey_bbt)
            return "BBT_PINNED" if pinned else "BBT_DYNAMIC"
        return "ZOTERO_EXTRA" if written else "APP_GENERATED"

    @property
    def pdfs(self) -> List[ZoteroAttachment]:
        return [a for a in self.attachments if a.is_pdf]

    def split_pdfs(self, forced_supplements=(), forced_primary: str = ""):
        """Contract section 5B. Returns (primary or None, [supplements], ambiguous: bool).
        Only PDFs that exist on disk take part. forced_supplements: attachment keys the user marked
        as supplements (never promoted); forced_primary: attachment key the user swapped in."""
        pdfs = [a for a in self.pdfs if a.path]
        if not pdfs:
            return None, [], False
        if forced_primary and any(a.key == forced_primary for a in pdfs):
            primary = next(a for a in pdfs if a.key == forced_primary)
            return primary, [a for a in pdfs if a is not primary], False
        cands = [a for a in pdfs if not a.is_supplement and a.key not in set(forced_supplements)]
        if not cands:                       # everything looks like a supplement: take the first PDF
            cands = [a for a in pdfs if a.key not in set(forced_supplements)] or pdfs[:1]
            primary = cands[0]
            return primary, [a for a in pdfs if a is not primary], False
        if len(cands) > 1:
            finals = [a for a in cands if not a.is_draft]
            cands = finals or cands
        ambiguous = len(cands) > 1
        primary = max(cands, key=lambda a: a.mtime()) if ambiguous else cands[0]
        return primary, [a for a in pdfs if a is not primary], ambiguous


@dataclass
class ZoteroCollection:
    key: str
    name: str
    parent_key: Optional[str] = None
    library_id: int = 0


def _first(regex, text: str) -> str:
    m = regex.search(text or "")
    return m.group(1) if m else ""


def normalize_doi(doi: str) -> str:
    """'https://doi.org/10.1000/ABC ' -> '10.1000/abc'."""
    d = unquote((doi or "").strip()).lower()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return re.sub(r"\s+", "", d).rstrip(".")


def normalize_title(title: str) -> str:
    t = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"<[^>]+>", " ", t)            # <i>...</i> markup in Zotero titles
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def file_url_to_path(url: str) -> Optional[str]:
    """file:///C:/Users/Hân/My%20Papers/a.pdf -> C:\\Users\\Hân\\My Papers\\a.pdf ;
    file:///home/x/a.pdf -> /home/x/a.pdf ; file://server/share/a.pdf -> \\\\server\\share\\a.pdf"""
    url = (url or "").strip()
    if not url.lower().startswith("file:"):
        return None
    p = urlparse(url)
    path = unquote(p.path)
    if p.netloc and p.netloc.lower() != "localhost":
        return "\\\\" + p.netloc + path.replace("/", "\\")
    if re.match(r"^/[A-Za-z]:", path):
        return path[1:].replace("/", "\\")
    return path


def collection_tree(collections: List[ZoteroCollection]) -> List[tuple]:
    """[(depth, collection)] in tree order, for a 1-click picker (sub-collections indented)."""
    by_parent = {}
    keys = {c.key for c in collections}
    for c in collections:
        parent = c.parent_key if c.parent_key in keys else None
        by_parent.setdefault(parent, []).append(c)
    out = []

    def walk(parent, depth):
        for c in sorted(by_parent.get(parent, []), key=lambda x: x.name.lower()):
            out.append((depth, c))
            walk(c.key, depth + 1)

    walk(None, 0)
    return out


def descendants(collections: List[ZoteroCollection], key: str) -> List[str]:
    """key + the keys of all its sub-collections."""
    out, todo = [], [key]
    while todo:
        k = todo.pop()
        out.append(k)
        todo.extend(c.key for c in collections if c.parent_key == k)
    return out
