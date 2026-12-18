"""Literature-review exports: a concept matrix for Excel, and citations as RIS and BibTeX.

Pure functions plus one thin DB loader. No AI, no Streamlit, no UI text: the sheet titles and
column headers below are English defaults that the caller may replace with `labels=` (ui/classic_tools.py can
pass its VI / EN / zh-TW strings), and progress is reported only as event codes with `emit()`.

Data rules (same as the graph, core/graph.py):
  - only relationships with approved = 1 are used
  - a relationship enters the matrices only when its IV and DV have a CONFIRMED construct
    (graph.build_tests); rows that do not are counted as skipped, never guessed
  - with level="family", constructs are replaced by their confirmed family (db.family_map())

Concept matrix workbook (Webster & Watson 2002 style, one row per paper):
  1. Papers         citation, context, sample, method, theories, number of approved tests
  2. Concepts       paper x construct; cell = role(s) of the construct in that paper:
                    IV / DV / Mod (moderator) / Med (mediator); last row = number of papers
  3. Relations      paper x "X -> Y"; cell = signs found: + / - / ns / ~ (nonlinear), and
                    "xZ(+)" for a moderation test of the pair by Z; last row = number of papers
  4. Evidence       one row per test: paper, X, Y, sign, role, raw names, measures, page, quote
  5. Legend         the symbols above

Citation formats (checked against the specifications, not guessed):
  RIS     - tag line "XX  - value" (two-character tag, two spaces, hyphen, space); a record
            starts with TY and ends with ER; lines end with CR LF; one AU line per author in
            "Last, First" form; PY = 4-digit year; TI title; T2 journal (secondary title);
            DO DOI; UR URL; ID reference ID. Sources: RIS spec as documented at
            https://gris.readthedocs.io/en/latest/specification.html and
            https://en.wikipedia.org/wiki/RIS_(file_format)
  BibTeX  - @article requires author, title, journal, year (Patashnik, "BibTeXing", 1988,
            https://www.openoffice.org/bibliographic/btxdoc.html); authors are joined with
            " and "; capitals that must survive styles are protected with braces. A paper without
            a journal becomes @misc (no required fields). `doi` and `url` are not in the original
            standard styles but are read by biblatex, Zotero, JabRef and most modern .bst files;
            classic styles ignore unknown fields, so they are harmless.
"""

import io
import json
import re
import sqlite3
from collections import OrderedDict
from typing import Callable, Dict, Iterable, List, Optional, Tuple, Union

import pandas as pd

from core.graph import COUNTED_ROLES, build_tests

StatusFn = Optional[Callable[[str, Dict], None]]

# Event codes sent with emit(); ui/classic_tools.py translates them as ev_<code>.
EVENT_CODES = ("export_no_data", "export_matrix_ready", "export_citations_ready")

SIGN_TEXT = {"+": "+", "-": "-", "0": "ns", "~": "~"}
SIGN_ORDER = {"+": 0, "-": 1, "ns": 2, "~": 3}
ROLE_ORDER = ("IV", "DV", "Mod", "Med")

# Default (English) sheet titles and column headers. Pass labels={key: text} to translate.
LABELS: Dict[str, str] = {
    "sheet_papers": "Papers", "sheet_concepts": "Concepts", "sheet_relations": "Relations",
    "sheet_evidence": "Evidence", "sheet_legend": "Legend",
    "citekey": "Citekey", "authors": "Authors", "year": "Year", "title": "Title", "journal": "Journal",
    "doi": "DOI", "context": "Context / country", "sample": "Sample", "method": "Main method",
    "theories": "Theories", "n_tests": "Approved tests used", "constructs": "Constructs studied",
    "total_papers": "Number of papers", "x": "X", "y": "Y", "sign": "Sign", "role": "Role",
    "moderators": "Moderators", "mediator": "Mediator", "raw_iv": "IV (as in paper)",
    "raw_dv": "DV (as in paper)", "iv_measure": "IV measure", "dv_measure": "DV measure",
    "estimator": "Estimator", "main": "Main / robustness", "page": "PDF page", "quote": "Quote",
    "verify_status": "Quote check", "symbol": "Symbol", "meaning": "Meaning",
    "legend_IV": "construct used as independent variable (X)",
    "legend_DV": "construct used as dependent variable (Y)",
    "legend_Mod": "construct tested as moderator", "legend_Med": "construct tested as mediator",
    "legend_+": "positive effect found", "legend_-": "negative effect found",
    "legend_ns": "tested, not significant", "legend_~": "nonlinear effect found",
    "legend_xZ": "moderation of X -> Y by Z, with the sign of the interaction",
}


def emit(on_status: StatusFn, code: str, **params) -> None:
    if on_status:
        on_status(code, params)


def _label(labels: Optional[Dict[str, str]], key: str) -> str:
    return (labels or {}).get(key) or LABELS[key]


def _clean(value) -> str:
    """One-line text: None -> '', whitespace (incl. newlines) collapsed."""
    return " ".join(str(value).split()) if value is not None else ""


# ------------------------------------------------------------------ inputs
def paper_info_of(extraction_json: Optional[str]) -> Dict:
    """paper_info dict from papers.extraction_json ({} when missing or broken)."""
    if not extraction_json:
        return {}
    try:
        info = json.loads(extraction_json).get("paper_info") or {}
    except (ValueError, AttributeError):
        return {}
    return info if isinstance(info, dict) else {}


def load_inputs(level: str = "construct") -> Dict:
    """Read everything the exports need from the database (db.DB_PATH).
    Returns {papers, relationships, variables, families}; papers carry paper_info."""
    import core.db as db  # imported here so the pure functions work without a database

    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        papers = [dict(r) for r in conn.execute(
            "SELECT citekey, first_author, authors, year, title, journal, doi, extraction_json "
            "FROM papers ORDER BY year IS NULL, year, citekey")]
    finally:
        conn.close()
    for p in papers:
        p["paper_info"] = paper_info_of(p.pop("extraction_json", None))
    return {"papers": papers, "relationships": db.approved_relationships(),
            "variables": db.list_variables(), "families": db.family_map() if level == "family" else None}


def construct_tests(relationships: List[Dict], variables: Dict[str, Dict], papers: List[Dict],
                    families: Optional[Dict[str, Dict]] = None) -> Tuple[List[Dict], List[Dict]]:
    """graph.build_tests on approved rows only (rows with approved = 0 are dropped here too)."""
    approved = [r for r in relationships if int(r.get("approved", 1) or 0) == 1]
    years = {p["citekey"]: p.get("year") for p in papers}
    return build_tests(approved, variables, years, families, include_provisional=False)  # export: confirmed only


def _known_concepts(variables: Dict[str, Dict], families: Optional[Dict[str, Dict]]) -> set:
    names = {(v.get("construct") or "").strip() for v in variables.values()
             if v.get("status") == "confirmed" and (v.get("construct") or "").strip()}
    if families:
        names = {families.get(n.lower(), {}).get("family", n) for n in names}
    return names


# ------------------------------------------------------------------ concept matrix
def _signs_cell(tokens: List[str]) -> str:
    plain = sorted({t for t in tokens if not t.startswith("x")}, key=lambda s: SIGN_ORDER.get(s, 9))
    mods = sorted({t for t in tokens if t.startswith("x")})
    return ", ".join(plain + mods)


def build_concept_matrix(papers: List[Dict], tests: List[Dict], variables: Optional[Dict[str, Dict]] = None,
                         families: Optional[Dict[str, Dict]] = None,
                         labels: Optional[Dict[str, str]] = None) -> "OrderedDict[str, pd.DataFrame]":
    """{sheet title: DataFrame} for the workbook described in the module notes.
    `papers`: rows of the papers table with a `paper_info` dict. Papers without any usable test
    are kept in Papers (so the table lists the whole library) but not in the matrices."""
    L = lambda k: _label(labels, k)  # noqa: E731
    known = _known_concepts(variables or {}, families) | {t["x"] for t in tests} | {t["y"] for t in tests}
    by_paper: Dict[str, List[Dict]] = {}
    for t in tests:
        by_paper.setdefault(t["citekey"], []).append(t)
    order = [p["citekey"] for p in papers]
    order += sorted(k for k in by_paper if k not in order)   # tests of a paper missing from `papers`
    meta = {p["citekey"]: p for p in papers}

    # concepts: paper -> construct -> roles
    roles: Dict[str, Dict[str, set]] = {}
    relations: Dict[str, Dict[str, List[str]]] = {}
    for k in order:
        for t in by_paper.get(k, []):
            r = roles.setdefault(k, {})
            r.setdefault(t["x"], set()).add("IV")
            r.setdefault(t["y"], set()).add("DV")
            for m in t.get("moderators") or []:
                if m in known:
                    r.setdefault(m, set()).add("Mod")
            if t.get("mediator") and t["mediator"] in known:
                r.setdefault(t["mediator"], set()).add("Med")
            pair = f"{t['x']} -> {t['y']}"
            cell = relations.setdefault(k, {}).setdefault(pair, [])
            sign = SIGN_TEXT[t["sign"]]
            if t["role"] in COUNTED_ROLES:
                cell.append(sign)
            else:
                for m in t.get("moderators") or ["?"]:
                    cell.append(f"x{m}({sign})")

    concepts = sorted({c for r in roles.values() for c in r}, key=str.lower)
    pairs = sorted({p for r in relations.values() for p in r}, key=str.lower)
    rows_in_matrix = [k for k in order if k in roles]

    def first_col(k):
        p = meta.get(k, {})
        return {L("citekey"): k, L("year"): p.get("year")}

    concept_rows = [{**first_col(k), **{c: ", ".join(x for x in ROLE_ORDER if x in roles[k].get(c, ()))
                                        for c in concepts}} for k in rows_in_matrix]
    concept_df = pd.DataFrame(concept_rows, columns=[L("citekey"), L("year"), *concepts])
    if rows_in_matrix:
        concept_df.loc[len(concept_df)] = {L("citekey"): L("total_papers"), L("year"): None,
                                           **{c: int((concept_df[c] != "").sum()) for c in concepts}}

    relation_rows = [{**first_col(k), **{p: _signs_cell(relations[k].get(p, [])) for p in pairs}}
                     for k in rows_in_matrix]
    relation_df = pd.DataFrame(relation_rows, columns=[L("citekey"), L("year"), *pairs])
    if rows_in_matrix:
        relation_df.loc[len(relation_df)] = {L("citekey"): L("total_papers"), L("year"): None,
                                             **{p: int((relation_df[p] != "").sum()) for p in pairs}}

    paper_rows = []
    for k in order:
        p, info = meta.get(k, {}), meta.get(k, {}).get("paper_info") or {}
        theories = info.get("base_theories") or []
        paper_rows.append({
            L("citekey"): k, L("authors"): _clean(p.get("authors") or p.get("first_author")),
            L("year"): p.get("year"), L("title"): _clean(p.get("title")), L("journal"): _clean(p.get("journal")),
            L("doi"): normalize_doi(p.get("doi")), L("context"): _clean(info.get("country_or_context")),
            L("sample"): _clean(info.get("sample_size")), L("method"): _clean(info.get("main_method")),
            L("theories"): "; ".join(_clean(x) for x in theories) if isinstance(theories, list) else _clean(theories),
            L("n_tests"): len(by_paper.get(k, [])),
            L("constructs"): "; ".join(sorted(roles.get(k, {}), key=str.lower)),
        })
    papers_df = pd.DataFrame(paper_rows, columns=[L(c) for c in (
        "citekey", "authors", "year", "title", "journal", "doi", "context", "sample", "method", "theories",
        "n_tests", "constructs")])

    ev_cols = ("citekey", "year", "x", "y", "sign", "role", "moderators", "mediator", "raw_iv", "iv_measure",
               "raw_dv", "dv_measure", "estimator", "main", "page", "quote", "verify_status")
    evidence_rows = [{L("citekey"): t["citekey"], L("year"): meta.get(t["citekey"], {}).get("year"),
                      L("x"): t["x"], L("y"): t["y"], L("sign"): SIGN_TEXT[t["sign"]], L("role"): t["role"],
                      L("moderators"): "; ".join(t.get("moderators") or []), L("mediator"): t.get("mediator") or "",
                      L("raw_iv"): t.get("raw_iv") or "", L("iv_measure"): t.get("iv_measure") or "",
                      L("raw_dv"): t.get("raw_dv") or "", L("dv_measure"): t.get("dv_measure") or "",
                      L("estimator"): t.get("estimator") or "", L("main"): t.get("main") or "",
                      L("page"): t.get("page"), L("quote"): _clean(t.get("quote")),
                      L("verify_status"): t.get("verify_status") or ""}
                     for k in order for t in sorted(by_paper.get(k, []), key=lambda t: t.get("row_no") or 0)]
    evidence_df = pd.DataFrame(evidence_rows, columns=[L(c) for c in ev_cols])

    legend_df = pd.DataFrame([{L("symbol"): s, L("meaning"): L(f"legend_{s}")}
                              for s in ("IV", "DV", "Mod", "Med", "+", "-", "ns", "~")]
                             + [{L("symbol"): "xZ(+)", L("meaning"): L("legend_xZ")}],
                             columns=[L("symbol"), L("meaning")])
    return OrderedDict([(L("sheet_papers"), papers_df), (L("sheet_concepts"), concept_df),
                        (L("sheet_relations"), relation_df), (L("sheet_evidence"), evidence_df),
                        (L("sheet_legend"), legend_df)])


def _sheet_name(name: str, used: set) -> str:
    """Excel sheet names: max 31 characters, none of []:*?/\\ , unique."""
    base = re.sub(r"[\[\]:*?/\\]", "_", name).strip("'")[:31] or "Sheet"
    out, n = base, 2
    while out.lower() in used:
        out = f"{base[:28]}_{n}"
        n += 1
    used.add(out.lower())
    return out


def matrix_to_xlsx(frames: "OrderedDict[str, pd.DataFrame]", target: Union[str, None, io.BytesIO] = None,
                   total_label: str = LABELS["total_papers"]) -> bytes:
    """Write the sheets to an .xlsx file (path or buffer) and return the bytes (for a download
    button). First row and the citekey column are frozen; widths are set from the content;
    a last row whose first cell is `total_label` is bold."""
    from openpyxl.styles import Alignment, Font

    buf = io.BytesIO()
    used: set = set()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for title, df in frames.items():
            name = _sheet_name(title, used)
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            ws.freeze_panes = "B2"
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            for i, col in enumerate(df.columns, start=1):
                longest = max([len(str(col))] + [len(str(v)) for v in df[col].tolist() if v is not None])
                ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max(8, longest + 2), 60)
            if len(df) and str(df.iloc[-1, 0]) == total_label:
                for cell in ws[len(df) + 1]:
                    cell.font = Font(bold=True)
    data = buf.getvalue()
    if isinstance(target, str):
        with open(target, "wb") as f:
            f.write(data)
    elif target is not None:
        target.write(data)
    return data


def export_concept_matrix(target: Union[str, None, io.BytesIO] = None, level: str = "construct",
                          labels: Optional[Dict[str, str]] = None, on_status: StatusFn = None,
                          inputs: Optional[Dict] = None) -> Optional[bytes]:
    """DB -> concept-matrix workbook. Returns the .xlsx bytes, or None when no approved test has
    confirmed constructs on both sides (event export_no_data)."""
    data = inputs or load_inputs(level)
    tests, skipped = construct_tests(data["relationships"], data["variables"], data["papers"], data.get("families"))
    if not tests:
        emit(on_status, "export_no_data", papers=len(data["papers"]), skipped=len(skipped))
        return None
    frames = build_concept_matrix(data["papers"], tests, data["variables"], data.get("families"), labels)
    out = matrix_to_xlsx(frames, target, _label(labels, "total_papers"))
    n_concepts = len(list(frames.values())[1].columns) - 2
    n_relations = len(list(frames.values())[2].columns) - 2
    emit(on_status, "export_matrix_ready", papers=len({t["citekey"] for t in tests}), concepts=n_concepts,
         relations=n_relations, tests=len(tests), skipped=len(skipped))
    return out


# ------------------------------------------------------------------ citations: shared helpers
DOI_RE = re.compile(r"10\.\d{4,9}/\S+", re.I)


def normalize_doi(doi: Optional[str]) -> str:
    """'https://doi.org/10.1/ABC' or 'doi:10.1/ABC' -> '10.1/ABC' ('' when no DOI is found)."""
    m = DOI_RE.search(_clean(doi))
    return m.group(0).rstrip(".,;") if m else ""


def split_authors(authors: Optional[str], first_author: Optional[str] = None) -> List[str]:
    """Author list from papers.authors ('Kim, J.; Lee, S.' -> ['Kim, J.', 'Lee, S.']).
    Also accepts ' and ' as a separator. Falls back to first_author; [] when nothing is known."""
    text = _clean(authors)
    if text:
        parts = re.split(r"\s*;\s*", text) if ";" in text else re.split(r"\s+and\s+", text)
        out = [p.strip(" ,") for p in parts if p.strip(" ,")]
        if out:
            return out
    return [_clean(first_author)] if _clean(first_author) else []


def _year(value) -> str:
    m = re.search(r"\b(\d{4})\b", str(value or ""))
    return m.group(1) if m else ""


def citation_problems(paper: Dict) -> List[str]:
    """Fields a reference manager will miss: any of 'authors', 'year', 'title', 'journal', 'doi'."""
    probs = []
    if not split_authors(paper.get("authors"), paper.get("first_author")):
        probs.append("authors")
    for field, ok in (("year", _year(paper.get("year"))), ("title", _clean(paper.get("title"))),
                      ("journal", _clean(paper.get("journal"))), ("doi", normalize_doi(paper.get("doi")))):
        if not ok:
            probs.append(field)
    return probs


# ------------------------------------------------------------------ RIS
RIS_EOL = "\r\n"


def _ris_line(tag: str, value: str) -> str:
    return f"{tag}  - {value}"


def paper_to_ris(paper: Dict) -> str:
    """One RIS record (without the final line break). JOUR when a journal is known, else GEN."""
    journal = _clean(paper.get("journal"))
    lines = [_ris_line("TY", "JOUR" if journal else "GEN")]
    lines += [_ris_line("AU", a[:255]) for a in split_authors(paper.get("authors"), paper.get("first_author"))]
    if _year(paper.get("year")):
        lines.append(_ris_line("PY", _year(paper.get("year"))))
    if _clean(paper.get("title")):
        lines.append(_ris_line("TI", _clean(paper.get("title"))))
    if journal:
        lines.append(_ris_line("T2", journal))
    doi = normalize_doi(paper.get("doi"))
    if doi:
        lines.append(_ris_line("DO", doi))
        lines.append(_ris_line("UR", f"https://doi.org/{doi}"))
    if _clean(paper.get("citekey")):
        lines.append(_ris_line("ID", _clean(paper.get("citekey"))))
    lines.append(_ris_line("ER", ""))
    return RIS_EOL.join(lines)


def papers_to_ris(papers: Iterable[Dict]) -> str:
    """RIS file content: records separated by one CRLF (no blank lines between records)."""
    return "".join(paper_to_ris(p) + RIS_EOL for p in papers)


# ------------------------------------------------------------------ BibTeX
_BIB_ESCAPE = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
               "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
_BIB_ESCAPE_RE = re.compile(r"[\\&%$#_{}~^]")
# a word with a capital after its first letter (AI, ChatGPT, IoT, COVID-19) keeps its capitals
_PROTECT_RE = re.compile(r"(?<![\w{])([^\W\d_]*[A-Z][\w-]*[A-Z][\w-]*|[A-Z]\d[\w-]*)(?![\w}])")


def bib_escape(text: Optional[str]) -> str:
    """Escape LaTeX special characters (non-ASCII letters are kept: save the file as UTF-8)."""
    return _BIB_ESCAPE_RE.sub(lambda m: _BIB_ESCAPE[m.group(0)], _clean(text))


def bib_title(title: Optional[str]) -> str:
    """Escaped title with acronyms and inner-capital words wrapped in braces, e.g. '{AI} advice'."""
    escaped = bib_escape(title)
    return _PROTECT_RE.sub(lambda m: "{" + m.group(1) + "}", escaped)


def bib_key(citekey: Optional[str], used: set) -> str:
    """Citation key from the citekey: letters, digits and _-:. only; unique (Kim_2023, Kim_2023b...)."""
    base = re.sub(r"[^A-Za-z0-9_\-:.]", "", _clean(citekey).replace(" ", "_")) or "paper"
    key, n = base, 0
    while key.lower() in used:
        n += 1
        key = base + (chr(ord("a") + n) if n < 26 else str(n))
    used.add(key.lower())
    return key


def paper_to_bibtex(paper: Dict, used_keys: Optional[set] = None) -> str:
    """One BibTeX entry: @article when a journal is known, else @misc."""
    used_keys = used_keys if used_keys is not None else set()
    journal = _clean(paper.get("journal"))
    fields: List[Tuple[str, str]] = []
    authors = split_authors(paper.get("authors"), paper.get("first_author"))
    if authors:
        fields.append(("author", " and ".join(bib_escape(a) for a in authors)))
    if _clean(paper.get("title")):
        fields.append(("title", bib_title(paper.get("title"))))
    if journal:
        fields.append(("journal", bib_escape(journal)))
    if _year(paper.get("year")):
        fields.append(("year", _year(paper.get("year"))))
    doi = normalize_doi(paper.get("doi"))
    if doi:
        # doi and url are verbatim fields in biblatex: no escaping (a "\\_" would be printed as is)
        fields.append(("doi", re.sub(r"[{}\\]", "", doi)))
        fields.append(("url", f"https://doi.org/{doi}"))
    body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields)
    entry_type = "article" if journal else "misc"
    key = bib_key(paper.get("citekey"), used_keys)
    return f"@{entry_type}{{{key},\n{body}\n}}" if body else f"@{entry_type}{{{key}\n}}"


def papers_to_bibtex(papers: Iterable[Dict]) -> str:
    """BibTeX file content (UTF-8), one blank line between entries."""
    used: set = set()
    return "\n\n".join(paper_to_bibtex(p, used) for p in papers) + "\n"


def export_citations(fmt: str, citekeys: Optional[Iterable[str]] = None, on_status: StatusFn = None,
                     papers: Optional[List[Dict]] = None) -> str:
    """Library (or the chosen citekeys) -> RIS or BibTeX text. fmt: 'ris' or 'bibtex'.
    Emits export_citations_ready with the number of entries and of papers missing a field."""
    if fmt not in ("ris", "bibtex"):
        raise ValueError(f"unknown citation format: {fmt}")
    papers = papers if papers is not None else load_inputs()["papers"]
    if citekeys is not None:
        wanted = set(citekeys)
        papers = [p for p in papers if p["citekey"] in wanted]
    text = papers_to_ris(papers) if fmt == "ris" else papers_to_bibtex(papers)
    problems = {p["citekey"]: citation_problems(p) for p in papers}
    emit(on_status, "export_citations_ready", fmt=fmt, entries=len(papers),
         incomplete=sum(1 for v in problems.values() if v),
         missing_doi=sum(1 for v in problems.values() if "doi" in v))
    return text
