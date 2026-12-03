"""Theory names of the papers (FB-07): one name per theory, whatever the spelling.

The extraction stores the theories a paper builds on in `paper_info.base_theories`; prompt v5 also
copies them into the `papers.theories` column (JSON list). Spellings differ between papers:
"Technology Acceptance Model (TAM)", "TAM", "the technology acceptance model", "Extended Unified
Theory of Acceptance and Use of Technology (UTAUT2)". This module merges them without an LLM:

  key(name)            lower case, without "the" / "extended" / "an" in front, without a bracketed
                       acronym at the end, spaces collapsed.
  acronym in brackets  "... (TAM)" links the acronym TAM to the full name, so a paper that writes
                       only "TAM", or only the full name, is merged with it (only acronyms seen in
                       brackets somewhere in the library are used: no guessing). A full name seen
                       with two acronyms (UTAUT, UTAUT2) is not merged into either.

The display name of a merged theory is the longest spelling with its acronym, e.g.
"Technology Acceptance Model (TAM)". UTAUT and UTAUT2 stay different theories.
"""

import json
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional

NOT_A_THEORY = {"", "na", "n a", "n/a", "none", "not specified", "not stated", "not reported", "unknown", "-"}
LEAD_WORDS = re.compile(r"^(?:the|an|a|extended|extension of the|extension of|an extended|the extended)\s+")
ACRONYM_RE = re.compile(r"\s*\(([A-Za-z][A-Za-z0-9\-&]{1,11})\)\s*$")


def _plain(text: str) -> str:
    text = " ".join(str(text or "").lower().replace("’", "'").split())
    text = re.sub(r"[“”\"]", "", text).replace("behaviour", "behavior")
    for _ in range(2):
        text = LEAD_WORDS.sub("", text)
    return text.strip(" .;,")


def split_name(name: str):
    """'Technology Acceptance Model (TAM)' -> ('technology acceptance model', 'TAM').
    A name that is only an acronym -> ('tam', None)."""
    raw = " ".join(str(name or "").split())
    m = ACRONYM_RE.search(raw)
    acro = m.group(1) if m and any(c.isupper() for c in m.group(1)) else None
    base = raw[:m.start()] if acro else raw
    return _plain(base), acro


def is_theory(name) -> bool:
    return isinstance(name, str) and _plain(name) not in NOT_A_THEORY


class TheoryIndex:
    """Merges the theory names of a set of papers. index.key(name) is the merged key,
    index.label(key) the display name."""

    def __init__(self, names: Iterable[str]):
        names = [n for n in names if is_theory(n)]
        self.acronyms = set()                       # acronyms seen in brackets
        full: Dict[str, set] = defaultdict(set)     # full name -> acronyms written with it
        for n in names:
            base, acro = split_name(n)
            if acro and base and acro.lower() != base:
                self.acronyms.add(acro.lower())
                full[base].add(acro.lower())
        self.full = {b: next(iter(a)) for b, a in full.items() if len(a) == 1}   # unambiguous only
        self.spellings: Dict[str, List[str]] = defaultdict(list)
        for n in names:
            k = self.key(n)
            if n.strip() not in self.spellings[k]:
                self.spellings[k].append(n.strip())

    def key(self, name: str) -> str:
        """The acronym when the library links one to this theory, else the plain full name."""
        base, acro = split_name(name)
        if acro and base:
            return acro.lower()
        if base in self.acronyms:
            return base
        return self.full.get(base, base)

    def label(self, key: str) -> str:
        spellings = self.spellings.get(key) or [key]
        with_acro = [s for s in spellings if ACRONYM_RE.search(s)]
        return max(with_acro or spellings, key=lambda s: (len(s), s))


def _names_of(theories_json: Optional[str], extraction_json: Optional[str]) -> List[str]:
    for raw, path in ((theories_json, None), (extraction_json, ("paper_info", "base_theories"))):
        if not raw:
            continue
        try:
            value = json.loads(raw)
            for p in path or ():
                value = (value or {}).get(p)
        except (ValueError, TypeError, AttributeError):
            continue
        if isinstance(value, list):
            names = [v for v in value if is_theory(v)]
            if names:
                return names
    return []


def merge(raw: Dict[str, List[str]]) -> Dict[str, List[str]]:
    """{citekey: [spellings]} -> {citekey: [merged display names]} (papers without a theory: [])."""
    index = TheoryIndex(n for names in raw.values() for n in names)
    out: Dict[str, List[str]] = {}
    for citekey, names in raw.items():
        labels: List[str] = []
        for n in names:
            if is_theory(n):
                lab = index.label(index.key(n))
                if lab not in labels:
                    labels.append(lab)
        out[citekey] = labels
    return out


def paper_theories(citekeys: Optional[Iterable[str]] = None) -> Dict[str, List[str]]:
    """{citekey: [merged theory names]} for the analyzed papers in core.db.DB_PATH (read only).
    Reads papers.theories, falling back to paper_info.base_theories in extraction_json."""
    import core.db as db
    wanted = set(citekeys) if citekeys is not None else None
    conn = db.get_connection()
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(papers)")}
        sel = "theories" if "theories" in cols else "NULL"
        rows = conn.execute(f"SELECT citekey, {sel}, extraction_json FROM papers "
                            "WHERE extraction_json IS NOT NULL").fetchall()
    finally:
        conn.close()
    merged = merge({ck: _names_of(th, ex) for ck, th, ex in rows})   # merge over the whole library
    return {ck: v for ck, v in merged.items() if wanted is None or ck in wanted}
