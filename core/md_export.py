"""Export approved Gap Cards (step 6b/6c) and research models (step 6d) to Markdown.

The Markdown is plain CommonMark + GitHub tables + one Mermaid code block, so it opens in
Obsidian and imports into Notion without a plugin. No AI, no Streamlit, no UI text: the headings
and field names below are English defaults that the caller may replace with `labels=` (ui/classic_tools.py can
pass its VI / EN / zh-TW strings), and progress is reported only as event codes with `emit()`.

Inputs (same shapes as the step 6b-6d code; nothing is recomputed here):
  - Gap Card: the dict made by core/agent.make_card() and stored in approved_gaps.card_json:
      gap_id, gap_type, type_code, reason_code, x, y, strength, title, description,
      research_question, citations [{citekey, page, quote}], novelty_label, related_papers,
      novelty {queries, n_found, n_read, searched_on, reason}, search_queries, params, status
    A row of db.list_approved_gaps() ({..., "card": {...}}) is accepted too; its question and
    created_at are shown.
  - Research model: the dict stored in research_models.model_json (core/research_model.py):
      gap_id, title, research_question, novelty_label, edges, nodes, dot, measures, no_measure,
      theories, methods, citations, hypotheses [{id, kind, x, y, via, direction, text, theory, source}]
    A row of db.list_research_models() ({..., "model": {...}}) is accepted too.
  - Papers: rows of the papers table (citekey, authors, first_author, year, title, journal, doi).

Rules:
  - Every Gap Card field of Guidebook 8.2 is always written (REQUIRED_FIELDS, the same list as the
    eval scorer); an empty field is written as the "missing" label and reported, never invented.
  - Citations use APA 7 style built only from the papers table. In-text: (Kim, 2023),
    (Kim & Lee, 2023), (Kim et al., 2023); quotes add the PDF page: (Kim et al., 2023, PDF p. 5).
    The page is the PDF page (the app never knows the journal page), so it is labelled "PDF p.".
    Reference: Author, A. A., & Author, B. (Year). Title. *Journal*. https://doi.org/...
    Volume, issue and journal pages are not stored, so they are left out. The title is kept as
    stored (APA sentence case is not forced). No year -> "n.d."; 21+ authors -> first 19, ". . .",
    last; two papers with the same in-text citation get 2023a / 2023b. A citekey missing from the
    papers table falls back to the citekey and is reported.
  - Free text is escaped so it cannot break the layout (tables, tags such as #x in Obsidian,
    $math$, links); whitespace is collapsed to one line.
"""

import io
import json
import re
import sqlite3
import zipfile
from datetime import date
from typing import Callable, Dict, Iterable, List, Optional, Tuple

StatusFn = Optional[Callable[[str, Dict], None]]

# Event codes sent with emit(); ui/classic_tools.py translates them as ev_<code>.
EVENT_CODES = ("mdexport_no_data", "mdexport_ready", "mdexport_incomplete", "mdexport_missing_meta")

# Guidebook 8.2 / eval/score_questions.py (PR #3): fields a complete Gap Card must have.
REQUIRED_FIELDS = ("title", "gap_type", "description", "research_question", "citations",
                   "novelty_label", "related_papers")
CITATION_FIELDS = ("citekey", "page", "quote")
NOVELTY_ICONS = {"looks_new": "🟢", "partly_done": "🟡", "maybe_done": "🔴", "not_checked": "⚪"}
MAX_APA_AUTHORS = 20
PARTICLES = {"van", "von", "de", "der", "den", "da", "di", "du", "del", "della", "dos", "das", "le", "la",
             "ten", "ter", "bin", "al"}

# Default (English) headings and field names. Pass labels={key: text} to translate.
LABELS: Dict[str, str] = {
    "doc_title": "Approved research gaps", "exported_on": "Exported on",
    "doc_note": "Built by Research EZ from approved relationships. Pages are PDF page numbers.",
    "contents": "Contents",
    "field": "Field", "value": "Value", "gap_type": "Gap type", "pair": "X → Y", "novelty": "Novelty",
    "status": "Status", "strength": "Evidence strength", "question": "Question asked", "gap_id": "Gap ID",
    "approved_on": "Approved on", "description": "Description", "research_question": "Suggested research question",
    "citations": "Evidence from the papers", "related_papers": "Related outside papers (OpenAlex)",
    "search_queries": "Search queries", "references": "References", "missing": "(missing)",
    "none_found": "None found.", "no_related_checked": "None found (novelty not checked).",
    "novelty_detail": "read {n_read} of {n_found} papers found, searched on {searched_on}",
    "type_1": "Conflicting evidence", "type_2": "Knowledge void", "type_3": "Context / population",
    "type_4": "Methodological", "type_5": "Measurement", "type_6": "Theoretical",
    "type_7": "Practice vs. research", "type_8": "Author-stated",
    "novelty_looks_new": "Looks new", "novelty_partly_done": "Partly done",
    "novelty_maybe_done": "Maybe done", "novelty_not_checked": "Not checked",
    "status_approved": "Approved", "status_edited": "Edited and approved",
    "strength_high": "High", "strength_medium": "Medium", "strength_low": "Low",
    "verdict_same": "same question", "verdict_similar": "similar", "verdict_unrelated": "unrelated",
    "cited_by": "cited by {n}",
    "model": "Research model", "model_note": "First draft built from approved data; check every "
                                               "hypothesis before use.",
    "diagram": "Diagram", "hypotheses": "Hypotheses", "id": "ID", "text": "Hypothesis", "theory": "Theory",
    "relationship": "Relationship", "direction": "Direction", "edited": "edited",
    "kind_direct": "direct", "kind_mediation": "mediated by", "kind_moderation": "moderated by",
    "dir_+": "positive", "dir_-": "negative", "dir_?": "no direction",
    "measures": "Measurement", "construct": "Construct", "variable": "Variable (as in paper)",
    "measure": "Measure", "source": "Source", "no_measure": "No measure in the approved papers",
    "theories": "Theories in the papers", "paper": "Papers", "methods": "Methods used in the papers",
    "method": "Method", "n_tests": "Tests", "other_models": "Research models of other gaps",
    "pdf_page": "PDF p.", "missing_meta": "[not in the paper library]", "nd": "n.d.",
}


def emit(on_status: StatusFn, code: str, **params) -> None:
    if on_status:
        on_status(code, params)


def _L(labels: Optional[Dict[str, str]], key: str) -> str:
    return (labels or {}).get(key) or LABELS.get(key, key)


def _clean(value) -> str:
    """One-line text: None -> '', whitespace (incl. newlines) collapsed."""
    return " ".join(str(value).split()) if value is not None else ""


_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|#$~])")


def md(value) -> str:
    """Inline Markdown text that cannot start a heading, list, quote or table, nor make a tag,
    link, emphasis or math in Obsidian / Notion."""
    text = _MD_SPECIAL.sub(r"\\\1", _clean(value))
    return re.sub(r"^(\d+)([.)])(\s)", r"\1\\\2\3", re.sub(r"^([+=-])(\s|$)", r"\\\1\2", text))


def _yaml(value) -> str:
    """A YAML scalar: JSON strings and numbers are valid YAML."""
    return json.dumps(value if isinstance(value, (int, float)) and not isinstance(value, bool) else _clean(value),
                      ensure_ascii=False)


def _table(head: List[str], rows: List[List[str]]) -> List[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    return out + ["| " + " | ".join(c if c != "" else " " for c in row) + " |" for row in rows]


def _h(level: int, text: str) -> str:
    return "#" * max(1, min(level, 6)) + " " + text


# ------------------------------------------------------------------ APA citations
def split_authors(authors: Optional[str], first_author: Optional[str] = None) -> List[str]:
    """'Kim, J.; Lee, S.' -> ['Kim, J.', 'Lee, S.'] (' and ' also accepted); falls back to first_author."""
    text = _clean(authors)
    if text:
        parts = re.split(r"\s*;\s*", text) if ";" in text else re.split(r"\s+and\s+|\s*&\s*", text)
        out = [p.strip(" ,") for p in parts if p.strip(" ,")]
        if out:
            return out
    return [_clean(first_author)] if _clean(first_author) else []


def _initials(given: str) -> str:
    out = []
    for tok in given.replace(".", ". ").split():
        if re.fullmatch(r"[A-Z]{2,3}", tok):                 # "JW" -> "J. W."
            out += [f"{c}." for c in tok]
        elif "-" in tok.strip("-"):                          # "Jae-Won" -> "J.-W."
            out.append("-".join(f"{p[0].upper()}." for p in tok.split("-") if p))
        elif tok[0].isalpha():
            out.append(f"{tok[0].upper()}.")
    return " ".join(out)


def apa_author(name: str) -> Tuple[str, str]:
    """(surname, 'Surname, A. B.') from 'Surname, Given' or 'Given Surname'."""
    name = _clean(name)
    if "," in name:
        surname, given = (p.strip() for p in name.split(",", 1))
    else:
        parts = name.split()
        if len(parts) < 2:
            return name, name
        start = len(parts) - 1
        while start > 1 and parts[start - 1].lower() in PARTICLES:
            start -= 1
        surname, given = " ".join(parts[start:]), " ".join(parts[:start])
    initials = _initials(given)
    return surname, f"{surname}, {initials}" if initials else surname


def _year(value) -> str:
    m = re.search(r"\b(\d{4})\b", str(value or ""))
    return m.group(1) if m else ""


def apa_author_list(formatted: List[str]) -> str:
    if len(formatted) <= 1:
        return "".join(formatted)
    if len(formatted) == 2:
        return f"{formatted[0]}, & {formatted[1]}"
    if len(formatted) <= MAX_APA_AUTHORS:
        return ", ".join(formatted[:-1]) + f", & {formatted[-1]}"
    return ", ".join(formatted[:MAX_APA_AUTHORS - 1]) + f", . . . {formatted[-1]}"


def normalize_doi(doi: Optional[str]) -> str:
    d = _clean(doi)
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    return re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE)


class Citations:
    """APA in-text citations and the reference list for one set of papers.
    `papers`: {citekey: paper row} or a list of paper rows."""

    def __init__(self, papers, labels: Optional[Dict[str, str]] = None):
        rows = papers.values() if isinstance(papers, dict) else papers or []
        self.papers = {p["citekey"]: p for p in rows if p.get("citekey")}
        self.labels = labels
        self.used: List[str] = []
        self._suffix: Dict[str, str] = {}

    # -- one paper
    def _surnames(self, key: str) -> List[str]:
        p = self.papers.get(key) or {}
        return [apa_author(a)[0] for a in split_authors(p.get("authors"), p.get("first_author"))]

    def _short(self, key: str) -> str:
        p = self.papers.get(key)
        if not p:
            return key
        names = self._surnames(key)
        if not names:
            return f"*{md(p.get('title'))}*" if _clean(p.get("title")) else md(key)
        if len(names) == 1:
            return md(names[0])
        if len(names) == 2:
            return f"{md(names[0])} & {md(names[1])}"
        return f"{md(names[0])} et al."

    def _year_text(self, key: str) -> str:
        y = _year((self.papers.get(key) or {}).get("year")) or _L(self.labels, "nd")
        return y + self._suffix.get(key, "")

    def use(self, keys: Iterable[str]) -> None:
        """Mark papers as cited (fixes the a/b year letters before any text is written)."""
        for k in keys:
            if k and k not in self.used:
                self.used.append(k)
        groups: Dict[Tuple[str, str], List[str]] = {}
        for k in self.used:
            if k in self.papers:
                y = _year(self.papers[k].get("year")) or _L(self.labels, "nd")
                groups.setdefault((self._short(k).lower(), y), []).append(k)
        self._suffix = {}
        for same in groups.values():
            if len(same) > 1:
                same.sort(key=lambda k: (_clean(self.papers[k].get("title")).lower(), k))
                sep = "-" if not _year(self.papers[same[0]].get("year")) else ""
                self._suffix.update({k: f"{sep}{chr(97 + i)}" for i, k in enumerate(same)})

    def intext(self, key: str, page=None) -> str:
        """(Kim et al., 2023) or (Kim et al., 2023, PDF p. 5). Unknown papers show the citekey."""
        self.use([key])
        pg = f", {_L(self.labels, 'pdf_page')} {page}" if page not in (None, "") else ""
        if key not in self.papers:
            return f"({md(key)}{pg})"
        return f"({self._short(key)}, {self._year_text(key)}{pg})"

    def intext_many(self, keys: Iterable[str]) -> str:
        """(Kim, 2023; Lee & Park, 2021) in APA order (alphabetical)."""
        keys = [k for k in dict.fromkeys(keys) if k]
        self.use(keys)
        parts = sorted((self.intext(k)[1:-1] for k in keys), key=str.lower)
        return f"({'; '.join(parts)})" if parts else ""

    def reference(self, key: str) -> str:
        p = self.papers.get(key)
        if not p:
            return f"{md(key)}. ({_L(self.labels, 'nd')}). {_L(self.labels, 'missing_meta')}"
        authors = apa_author_list([apa_author(a)[1] for a in split_authors(p.get("authors"), p.get("first_author"))])
        title = md(p.get("title")) or md(key)
        title_end = "" if re.search(r"[.?!]$", title) else "."
        when = f"({self._year_text(key)})."
        head = f"{md(authors)} {when} {title}{title_end}" if authors else f"{title}{title_end} {when}"
        journal = md(p.get("journal"))
        doi = normalize_doi(p.get("doi"))
        return " ".join(x for x in (head, f"*{journal}*." if journal else "",
                                    f"https://doi.org/{doi}" if doi else "") if x)

    def missing_meta(self) -> List[str]:
        """Cited citekeys with no row in the papers table, or a row without authors/year/title."""
        out = []
        for k in self.used:
            p = self.papers.get(k)
            if not p or not split_authors(p.get("authors"), p.get("first_author")) or not _year(p.get("year")) \
                    or not _clean(p.get("title")):
                out.append(k)
        return out

    def reference_list(self, keys: Optional[Iterable[str]] = None) -> List[str]:
        keys = list(dict.fromkeys(keys)) if keys is not None else list(self.used)
        self.use(keys)

        def sort_key(k):
            p = self.papers.get(k) or {}
            names = [n.lower() for n in self._surnames(k)] or [_clean(p.get("title")).lower() or k.lower()]
            return (names, _year(p.get("year")) or "9999", self._suffix.get(k, ""), k)
        return [self.reference(k) for k in sorted(keys, key=sort_key)]


# ------------------------------------------------------------------ Gap Cards
def card_of(item: dict) -> Tuple[dict, dict]:
    """(card, row extras) from a card dict or a db.list_approved_gaps() row."""
    if not isinstance(item.get("card"), dict):
        return item, {}
    card = dict(item["card"])
    if not card.get("status") and item.get("status"):
        card["status"] = item["status"]
    return card, {k: item.get(k) for k in ("question", "created_at")}


def _opt(labels: Optional[Dict[str, str]], prefix: str, value) -> str:
    """Label of a coded value (status_approved -> 'Approved'), or the value itself when unknown."""
    key = f"{prefix}_{_clean(value)}"
    return _L(labels, key) if key in LABELS or key in (labels or {}) else _clean(value)


def missing_fields(card: dict) -> List[str]:
    """Required Gap Card fields that are empty (same rules as eval/score_questions.py)."""
    out = []
    for f in REQUIRED_FIELDS:
        v = card.get(f)
        if f == "gap_type":
            try:
                ok = int(v) in range(1, 9)
            except (TypeError, ValueError):
                ok = False
        elif f == "related_papers":
            ok = isinstance(v, list)
        elif f == "citations":
            ok = isinstance(v, list) and len(v) > 0 and all(
                isinstance(c, dict) and all(c.get(k) not in (None, "") for k in CITATION_FIELDS) for c in v)
        else:
            ok = isinstance(v, str) and v.strip() != ""
        if not ok:
            out.append(f)
    return out


def _novelty_text(card: dict, labels) -> str:
    label = _clean(card.get("novelty_label"))
    if not label:
        return f"*{_L(labels, 'missing')}*"
    text = f"{NOVELTY_ICONS.get(label, '')} {md(_opt(labels, 'novelty', label))}".strip()
    n = card.get("novelty") or {}
    if n.get("searched_on") and label != "not_checked":
        text += " (" + md(_L(labels, "novelty_detail").format(
            n_read=n.get("n_read", 0), n_found=n.get("n_found", 0), searched_on=n.get("searched_on"))) + ")"
    return text


def _related_line(p: dict, labels) -> str:
    title = md(p.get("title")) or md(p.get("openalex_id")) or "?"
    parts = [f"*{title}*"]
    if _year(p.get("year")):
        parts.append(f"({_year(p.get('year'))})")
    head = " ".join(parts) + "."
    if _clean(p.get("journal")):
        head += f" {md(p.get('journal'))}."
    doi = normalize_doi(p.get("doi"))
    link = f"https://doi.org/{doi}" if doi else _clean(p.get("oa_url")) or _clean(p.get("openalex_id"))
    if link:
        head += f" {link}"
    extra = []
    if p.get("verdict"):
        extra.append(md(_opt(labels, "verdict", p["verdict"])))
    if p.get("cited_by_count") not in (None, ""):
        extra.append(md(_L(labels, "cited_by").format(n=p["cited_by_count"])))
    if _clean(p.get("why")):
        extra.append(md(p["why"]))
    return f"- {head}" + (f" — {'; '.join(extra)}" if extra else "")


def card_markdown(item: dict, cites: Citations, labels: Optional[Dict[str, str]] = None, level: int = 1,
                  references: bool = True) -> str:
    """One Gap Card. `level` = heading level of its title."""
    card, extras = card_of(item)
    L = lambda k: _L(labels, k)  # noqa: E731
    if labels and cites.labels is None:
        cites.labels = labels
    miss = f"*{L('missing')}*"
    cits = [c for c in card.get("citations") or [] if isinstance(c, dict)]
    cites.use(c.get("citekey") for c in cits)

    try:
        t = int(card.get("gap_type"))
        gap_type = f"{t} – {md(L(f'type_{t}'))}" if 1 <= t <= 8 else miss
    except (TypeError, ValueError):
        gap_type = miss
    x, y = md(card.get("x")), md(card.get("y"))
    status = _clean(card.get("status"))
    rows = [[md(L("gap_type")), gap_type],
            [md(L("pair")), f"{x or '–'} → {y or '–'}" if x or y else "–"],
            [md(L("novelty")), _novelty_text(card, labels)]]
    if status:
        rows.append([md(L("status")), md(_opt(labels, "status", status))])
    if card.get("strength"):
        rows.append([md(L("strength")), md(_opt(labels, "strength", card["strength"]))])
    if _clean(extras.get("question")):
        rows.append([md(L("question")), md(extras["question"])])
    if _clean(extras.get("created_at")):
        rows.append([md(L("approved_on")), md(extras["created_at"])])
    if card.get("gap_id"):
        rows.append([md(L("gap_id")), f"`{_clean(card['gap_id']).replace('`', '')}`"])

    out = [_h(level, md(card.get("title")) or miss), "", *_table([md(L("field")), md(L("value"))], rows), "",
           _h(level + 1, md(L("description"))), "", md(card.get("description")) or miss, "",
           _h(level + 1, md(L("research_question"))), "", md(card.get("research_question")) or miss, "",
           _h(level + 1, md(L("citations"))), ""]
    good = [c for c in cits if all(c.get(k) not in (None, "") for k in CITATION_FIELDS)]
    if not good:
        out += [miss, ""]
    for c in good:
        out += [f"> “{md(c['quote'])}” {cites.intext(c['citekey'], c['page'])}", ""]

    out += [_h(level + 1, md(L("related_papers"))), ""]
    related = card.get("related_papers")
    if not isinstance(related, list):
        out += [miss, ""]
    elif not related:
        out += [md(L("no_related_checked" if card.get("novelty_label") in (None, "", "not_checked")
                     else "none_found")), ""]
    else:
        out += [_related_line(p, labels) for p in related if isinstance(p, dict)] + [""]

    queries = [q for q in card.get("search_queries") or [] if _clean(q)]
    if queries:
        out += [_h(level + 1, md(L("search_queries"))), "", *[f"- {md(q)}" for q in queries], ""]
    if references:
        keys = [c["citekey"] for c in good]
        if keys:
            out += [_h(level + 1, md(L("references"))), "", *[f"{r}" + "\n" for r in cites.reference_list(keys)]]
    return "\n".join(out).rstrip() + "\n"


# ------------------------------------------------------------------ research models
def model_of(item: dict) -> dict:
    return item["model"] if isinstance(item.get("model"), dict) else item


def _mermaid_label(text: str) -> str:
    return '"' + _clean(text).replace('"', "#quot;") + '"'


def mermaid(model: dict) -> str:
    """Mermaid flowchart of the model (Obsidian and Notion render ```mermaid blocks).
    Direct: X --> Y; mediation: X -.-> M -.-> Y; moderation: M -.-> Y labelled with its X → Y."""
    hyps = model.get("hypotheses") or model.get("edges") or []
    nodes: List[str] = []
    for h in hyps:
        for n in (h.get("x"), h.get("via"), h.get("y")):
            if n and n not in nodes:
                nodes.append(n)
    nid = {n: f"n{i}" for i, n in enumerate(nodes)}
    lines = ["flowchart LR"] + [f"  {nid[n]}[{_mermaid_label(n)}]" for n in nodes]
    for h in hyps:
        x, y, via, hid = h.get("x"), h.get("y"), h.get("via"), _clean(h.get("id"))
        if not x or not y:
            continue
        if h.get("kind") == "mediation" and via:
            lines += [f"  {nid[x]} -.->|{_mermaid_label(hid)}| {nid[via]}", f"  {nid[via]} -.-> {nid[y]}"]
        elif h.get("kind") == "moderation" and via:
            lines.append(f"  {nid[via]} -.->|{_mermaid_label(f'{hid}: {x} → {y}')}| {nid[y]}")
        else:
            sign = h.get("direction")
            lines.append(f"  {nid[x]} -->|{_mermaid_label(hid + ('' if sign in (None, '?') else f' ({sign})'))}| {nid[y]}")
    return "\n".join(lines)


def _relationship(h: dict, labels) -> str:
    kind = h.get("kind") or "direct"
    base = f"{md(h.get('x'))} → {md(h.get('y'))}"
    if kind != "direct" and h.get("via"):
        return f"{base}, {md(_L(labels, f'kind_{kind}'))} {md(h['via'])}"
    return base


def model_markdown(item: dict, cites: Citations, labels: Optional[Dict[str, str]] = None, level: int = 1,
                   references: bool = True) -> str:
    m = model_of(item)
    L = lambda k: _L(labels, k)  # noqa: E731
    if labels and cites.labels is None:
        cites.labels = labels
    hyps = m.get("hypotheses") or []
    measures = m.get("measures") or []
    cits = [c for c in m.get("citations") or [] if isinstance(c, dict) and c.get("citekey")]
    keys = ([x["citekey"] for x in measures if x.get("citekey")] + [c["citekey"] for c in cits]
            + [k for t in m.get("theories") or [] for k in t.get("papers") or []]
            + [k for x in m.get("methods") or [] for k in x.get("papers") or []])
    cites.use(keys)

    out = [_h(level, f"{md(L('model'))}: {md(m.get('title'))}"), "", f"*{md(L('model_note'))}*", ""]
    if _clean(m.get("research_question")):
        out += [f"**{md(L('research_question'))}:** {md(m['research_question'])}", ""]
    out += [_h(level + 1, md(L("diagram"))), "", "```mermaid", mermaid(m), "```", ""]

    out += [_h(level + 1, md(L("hypotheses"))), ""]
    rows = []
    for h in hyps:
        text = md(h.get("text")) + (f" *({md(L('edited'))})*" if h.get("source") == "user" else "")
        rows.append([md(h.get("id")), text, md(h.get("theory")) or "–", _relationship(h, labels),
                     md(L(f"dir_{h.get('direction') or '?'}"))])
    out += _table([md(L(k)) for k in ("id", "text", "theory", "relationship", "direction")], rows) + [""]

    out += [_h(level + 1, md(L("measures"))), ""]
    rows = [[md(x.get("construct")), md(x.get("variable")), md(x.get("measure")),
             cites.intext(x["citekey"], x.get("page")) if x.get("citekey") else "–"] for x in measures]
    rows += [[md(n), "–", f"*{md(L('no_measure'))}*", "–"] for n in m.get("no_measure") or []]
    out += _table([md(L(k)) for k in ("construct", "variable", "measure", "source")], rows) + [""]

    if m.get("theories"):
        out += [_h(level + 1, md(L("theories"))), ""]
        out += _table([md(L("theory")), md(L("paper"))],
                      [[md(t.get("theory")), cites.intext_many(t.get("papers") or [])] for t in m["theories"]]) + [""]
    if m.get("methods"):
        out += [_h(level + 1, md(L("methods"))), ""]
        out += _table([md(L("method")), md(L("n_tests")), md(L("paper"))],
                      [[md(x.get("method")), str(x.get("n_tests", "")), cites.intext_many(x.get("papers") or [])]
                       for x in m["methods"]]) + [""]
    good = [c for c in cits if all(c.get(k) not in (None, "") for k in CITATION_FIELDS)]
    if good:
        out += [_h(level + 1, md(L("citations"))), ""]
        for c in good:
            out += [f"> “{md(c['quote'])}” {cites.intext(c['citekey'], c['page'])}", ""]
    if references and keys:
        out += [_h(level + 1, md(L("references"))), "", *[r + "\n" for r in cites.reference_list(keys)]]
    return "\n".join(out).rstrip() + "\n"


# ------------------------------------------------------------------ whole documents
def _front_matter(fields: List[Tuple[str, object]]) -> List[str]:
    lines = ["---"]
    for k, v in fields:
        if isinstance(v, list):
            lines.append(f"{k}: [{', '.join(_yaml(x) for x in v)}]")
        elif v not in (None, ""):
            lines.append(f"{k}: {_yaml(v)}")
    return lines + ["---", ""]


def _models_by_gap(models: List[dict]) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    for item in models or []:
        out.setdefault(model_of(item).get("gap_id") or "", []).append(item)
    return out


def _report(cards: List[dict], cites: Citations) -> Dict:
    incomplete = {}
    for item in cards:
        card, _ = card_of(item)
        miss = missing_fields(card)
        if miss:
            incomplete[_clean(card.get("gap_id")) or _clean(card.get("title")) or "?"] = miss
    return {"incomplete": incomplete, "missing_meta": cites.missing_meta()}


def _emit_report(on_status: StatusFn, n_cards: int, n_models: int, report: Dict, n_refs: int) -> None:
    for gap_id, fields in report["incomplete"].items():
        emit(on_status, "mdexport_incomplete", gap_id=gap_id, fields=", ".join(fields))
    if report["missing_meta"]:
        emit(on_status, "mdexport_missing_meta", n=len(report["missing_meta"]),
             citekeys=", ".join(report["missing_meta"]))
    emit(on_status, "mdexport_ready", n_cards=n_cards, n_models=n_models, n_refs=n_refs)


def export_markdown(cards: List[dict], models: Optional[List[dict]] = None, papers=None,
                    labels: Optional[Dict[str, str]] = None, front_matter: bool = True,
                    today: Optional[str] = None, on_status: StatusFn = None) -> Dict:
    """One Markdown document: every approved Gap Card, each followed by its research models, then
    the models whose gap is not in `cards`, then one APA reference list.
    Returns {markdown, incomplete {gap_id: [fields]}, missing_meta [citekeys], n_cards, n_models}."""
    L = lambda k: _L(labels, k)  # noqa: E731
    cards, models = list(cards or []), list(models or [])
    cites = Citations(papers or {}, labels)
    if not cards and not models:
        emit(on_status, "mdexport_no_data")
        return {"markdown": "", "incomplete": {}, "missing_meta": [], "n_cards": 0, "n_models": 0}
    today = today or date.today().isoformat()
    by_gap = _models_by_gap(models)
    out = _front_matter([("title", L("doc_title")), ("exported", today), ("tags", ["research-gap"])]) \
        if front_matter else []
    out += [_h(1, md(L("doc_title"))), "", f"{md(L('exported_on'))} {today}. {md(L('doc_note'))}", ""]
    if len(cards) > 1:
        out += [_h(2, md(L("contents"))), ""]
        out += [f"{i}. {md(card_of(c)[0].get('title')) or '?'}" for i, c in enumerate(cards, 1)] + [""]
    used_models = set()
    for item in cards:
        card, _ = card_of(item)
        out += [card_markdown(item, cites, labels, level=2, references=False)]
        for mi in by_gap.get(card.get("gap_id") or "", []):
            used_models.add(id(mi))
            out += [model_markdown(mi, cites, labels, level=3, references=False)]
    rest = [mi for mi in models if id(mi) not in used_models]
    if rest:
        out += [_h(2, md(L("other_models"))), ""]
        out += [model_markdown(mi, cites, labels, level=3, references=False) for mi in rest]
    refs = cites.reference_list()
    if refs:
        out += [_h(2, md(L("references"))), "", *[r + "\n" for r in refs]]
    report = _report(cards, cites)
    _emit_report(on_status, len(cards), len(models), report, len(refs))
    return {"markdown": "\n".join(out).rstrip() + "\n", **report, "n_cards": len(cards), "n_models": len(models)}


def safe_filename(text: str, used: set, limit: int = 80) -> str:
    """File name that works on Windows, macOS and in Obsidian links."""
    name = re.sub(r'[<>:"/\\|?*#^\[\]\x00-\x1f]', " ", _clean(text))
    name = " ".join(name.split()).strip(" .")[:limit].strip(" .") or "gap"
    if name.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                                      *(f"LPT{i}" for i in range(1, 10))}:
        name = f"_{name}"
    base, i = name, 2
    while name.lower() in used:
        name = f"{base} ({i})"
        i += 1
    used.add(name.lower())
    return name + ".md"


def export_markdown_zip(cards: List[dict], models: Optional[List[dict]] = None, papers=None,
                        labels: Optional[Dict[str, str]] = None, today: Optional[str] = None,
                        on_status: StatusFn = None) -> Dict:
    """A zip of notes for an Obsidian vault or a Notion import: one note per Gap Card (with its
    models and its own references) plus an index note linking to them.
    Returns {zip (bytes), files [names], incomplete, missing_meta, n_cards, n_models}."""
    L = lambda k: _L(labels, k)  # noqa: E731
    cards, models = list(cards or []), list(models or [])
    all_cites = Citations(papers or {}, labels)
    if not cards and not models:
        emit(on_status, "mdexport_no_data")
        return {"zip": b"", "files": [], "incomplete": {}, "missing_meta": [], "n_cards": 0, "n_models": 0}
    today = today or date.today().isoformat()
    by_gap = _models_by_gap(models)
    used, files, index = {"index"}, {}, []
    used_models = set()
    groups = [(item, by_gap.get(card_of(item)[0].get("gap_id") or "", [])) for item in cards]
    for item, gap_models in groups:
        card, extras = card_of(item)
        cites = Citations(papers or {}, labels)
        body = card_markdown(item, cites, labels, level=1, references=False)
        for mi in gap_models:
            used_models.add(id(mi))
            body += "\n" + model_markdown(mi, cites, labels, level=2, references=False)
        refs = cites.reference_list()
        if refs:
            body += "\n" + "\n".join([_h(2, md(L("references"))), "", *[r + "\n" for r in refs]])
        all_cites.use(cites.used)
        t = card.get("gap_type")
        fm = _front_matter([("title", card.get("title")), ("gap_id", card.get("gap_id")),
                            ("gap_type", t if isinstance(t, int) else _clean(t)), ("x", card.get("x")),
                            ("y", card.get("y")), ("novelty", card.get("novelty_label")),
                            ("status", card.get("status")), ("approved", extras.get("created_at")),
                            ("exported", today), ("tags", ["research-gap", f"gap-type-{t}"])])
        name = safe_filename(card.get("title") or card.get("gap_id") or "gap", used)
        files[name] = "\n".join(fm) + body.rstrip() + "\n"
        index.append(f"- [{md(card.get('title')) or name}](<{name}>)")
    rest = [mi for mi in models if id(mi) not in used_models]
    for mi in rest:
        m = model_of(mi)
        cites = Citations(papers or {}, labels)
        body = model_markdown(mi, cites, labels, level=1, references=True)
        all_cites.use(cites.used)
        name = safe_filename(f"{L('model')} {m.get('title') or m.get('gap_id') or ''}", used)
        files[name] = "\n".join(_front_matter([("title", m.get("title")), ("gap_id", m.get("gap_id")),
                                               ("exported", today), ("tags", ["research-model"])])) + body
        index.append(f"- [{md(L('model'))}: {md(m.get('title')) or name}](<{name}>)")
    files["index.md"] = "\n".join(
        _front_matter([("title", L("doc_title")), ("exported", today), ("tags", ["research-gap"])])
        + [_h(1, md(L("doc_title"))), "", f"{md(L('exported_on'))} {today}. {md(L('doc_note'))}", "", *index]) + "\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text.encode("utf-8"))
    report = _report(cards, all_cites)
    _emit_report(on_status, len(cards), len(models), report, len(all_cites.used))
    return {"zip": buf.getvalue(), "files": list(files), **report, "n_cards": len(cards), "n_models": len(models)}


# ------------------------------------------------------------------ database
def load_export_inputs(gap_ids: Optional[Iterable[str]] = None) -> Dict:
    """{cards, models, papers} from db.DB_PATH. Reads approved_gaps / research_models directly, so
    it also works on a database made before step 6b (both lists are then empty)."""
    import core.db as db  # imported here so the pure functions work without a database

    wanted = set(gap_ids) if gap_ids is not None else None
    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        cols = {r[1] for r in conn.execute("PRAGMA table_info(papers)")}
        fields = [c for c in ("citekey", "authors", "first_author", "year", "title", "journal", "doi") if c in cols]
        papers = {r["citekey"]: dict(r) for r in conn.execute(f"SELECT {', '.join(fields)} FROM papers")}
        cards, models = [], []
        if "approved_gaps" in tables:
            for r in conn.execute("SELECT * FROM approved_gaps ORDER BY created_at, gap_id"):
                row = dict(r)
                try:
                    row["card"] = json.loads(row.pop("card_json") or "{}")
                except ValueError:
                    continue
                if wanted is None or row.get("gap_id") in wanted:
                    cards.append(row)
        if "research_models" in tables:
            for r in conn.execute("SELECT * FROM research_models ORDER BY created_at, thread_id"):
                row = dict(r)
                try:
                    row["model"] = json.loads(row.pop("model_json") or "{}")
                except ValueError:
                    continue
                if wanted is None or row.get("gap_id") in wanted:
                    models.append(row)
    finally:
        conn.close()
    return {"cards": cards, "models": models, "papers": papers}
