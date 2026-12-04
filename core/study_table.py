"""15-column study table: one row per paper (FB-55, redesign step 4). No LLM, no UI text.

The study table is the centre of Screen 3 ("Lit Review Table & Gaps"). Its rows are PARENT rows
built from two sources:
  - paper-level fields stored by the extraction (papers table: design, theories, sample_n,
    country, author_gaps; prompt v5.2 adds research_focus, sample_profile, setting, focal_dvs);
  - the CHILD table `relationships` (one row per path). Columns 5-9 (antecedents, mediators,
    moderators, outcomes, results_summary) are DERIVED here from the child rows every time, with
    the three-tier [M->O] rule of core/roles.py and the user's role overrides (step 6). The user
    edits child rows (Screen 2); the study row is rebuilt, never edited by hand.

Rows used: every main (not robustness) row of an analyzed paper except the rows the user rejected
(approved = 0 set by a human). Rows still waiting for a check count, so a fresh extraction
already fills the table. Construct names come from core.graph.build_tests (confirmed construct,
else the suggested construct, else the raw name), so the table speaks the harmonized vocabulary.

Labels: the default English texts are in LABELS; the UI passes translated labels (same keys), as in
core/lit_export.py. The 15 column ids are fixed (STUDY_COLUMNS).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple

from core.roles import MO_TAG, assign_roles

STUDY_COLUMNS = ("study_id", "citation_and_journal", "theories_used", "research_focus", "antecedents",
                 "mediators", "moderators", "outcomes", "results_summary", "research_design",
                 "analytic_method", "sample_n_and_profile", "context_geo_and_setting", "author_gaps", "theme")
DERIVED_COLUMNS = ("antecedents", "mediators", "moderators", "outcomes", "results_summary")
PATH_COLUMNS = ("study_id", "hypothesis", "role", "x", "mediator", "moderator", "y", "result", "effect_size",
                "raw_iv", "raw_dv", "page", "quote", "quote_check", "review")
FOCUS_MAX_WORDS = 35
INTERACTION_TAG, MGA_TAG = "[Interaction]", "[MGA]"
# a moderator that is a set of groups (multi-group analysis), not a continuous interaction term
CATEGORICAL_RE = re.compile(
    r"\b(gender|sex|generation|gen ?[xyz]|age group|cohort|country|countries|culture|cultural|nationality|"
    r"region|user type|customer type|segment|group|groups|users? vs|non-users?|experience level|"
    r"platform type|industry)\b", re.IGNORECASE)

LABELS: Dict[str, str] = {
    "study_id": "Study ID", "citation_and_journal": "Citation & journal", "theories_used": "Theories",
    "research_focus": "Research focus", "antecedents": "Antecedents", "mediators": "Mediators",
    "moderators": "Moderators", "outcomes": "Outcomes", "results_summary": "Results summary",
    "research_design": "Research design", "analytic_method": "Analytic method",
    "sample_n_and_profile": "Sample (N, profile)", "context_geo_and_setting": "Context (country, setting)",
    "author_gaps": "Author-stated gaps", "theme": "Theme",
    "hypothesis": "Hypothesis", "role": "Role", "x": "X", "mediator": "Mediator (M)", "moderator": "Moderator (W)",
    "y": "Y", "result": "Result", "effect_size": "Effect size", "raw_iv": "IV (as in paper)",
    "raw_dv": "DV (as in paper)", "page": "PDF page", "quote": "Quote", "quote_check": "Quote check",
    "review": "Review",
    "sheet_studies": "Study table", "sheet_paths": "Paths",
    "res_direct": "Direct: {sig}/{n} significant (+{pos} / -{neg})",
    "res_ns": "n.s.: {paths}", "res_mediation": "Mediation: {sig}/{n} significant",
    "res_moderation": "Moderation: {sig}/{n} significant", "res_none": "No tested path",
    "sign_+": "+", "sign_-": "-", "sign_0": "n.s.", "sign_~": "nonlinear / group difference",
    "role_direct": "direct", "role_mediation": "mediation", "role_moderation": "moderation",
    "review_auto": "auto-approved", "review_user": "approved", "review_pending": "to check",
    "et_al": "et al.", "nd": "n.d.",
    "design_SURVEY_SEM": "Survey, SEM", "design_SURVEY_REGRESSION": "Survey, regression",
    "design_EXPERIMENT": "Experiment", "design_ARCHIVAL_ECONOMETRIC": "Archival / econometric",
    "design_CONFIGURATIONAL_QCA_NCA": "Configurational (QCA / NCA)", "design_META_ANALYSIS": "Meta-analysis",
    "design_QUALITATIVE_PROPOSITION": "Qualitative / conceptual",
}


def _L(labels: Optional[Dict[str, str]], key: str) -> str:
    return (labels or {}).get(key) or LABELS.get(key, key)


def _clean(value) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def _js(value) -> List:
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        out = json.loads(value)
        return out if isinstance(out, list) else [out]
    except (ValueError, TypeError):
        return [value]


def _info(paper: Dict) -> Dict:
    raw = paper.get("extraction_json")
    if isinstance(raw, dict):
        return raw.get("paper_info") or {}
    try:
        info = (json.loads(raw) or {}).get("paper_info") if raw else {}
    except (ValueError, TypeError, AttributeError):
        info = {}
    return info if isinstance(info, dict) else {}


def is_analyzed(paper: Dict) -> bool:
    return bool(paper.get("extracted_at") or paper.get("extraction_json"))


def used_rows(relationships: Iterable[Dict]) -> List[Dict]:
    """Child rows behind the study table: main rows, without the rows a human rejected."""
    out = []
    for r in relationships:
        if (r.get("is_main_or_robustness") or "main") == "robustness":
            continue
        if not int(r.get("approved") or 0) and r.get("review_source") == "user":
            continue
        out.append(r)
    return out


def short_words(text: Optional[str], limit: int = FOCUS_MAX_WORDS) -> str:
    words = _clean(text).split()
    return " ".join(words[:limit]) + (" …" if len(words) > limit else "")


# ------------------------------------------------------------------ citation (plain text, APA-like)
def citation(paper: Dict, labels: Optional[Dict[str, str]] = None) -> str:
    """'Kim & Lee (2023) · Journal' / 'Kim et al. (2023) · Journal' (plain text for a table cell)."""
    from core.md_export import apa_author, split_authors
    names = [apa_author(a)[0] for a in split_authors(paper.get("authors"), paper.get("first_author"))]
    if not names:
        who = _clean(paper.get("citekey"))
    elif len(names) == 1:
        who = names[0]
    elif len(names) == 2:
        who = f"{names[0]} & {names[1]}"
    else:
        who = f"{names[0]} {_L(labels, 'et_al')}"
    m = re.search(r"\b(\d{4})\b", str(paper.get("year") or ""))
    out = f"{who} ({m.group(1) if m else _L(labels, 'nd')})"
    journal = _clean(paper.get("journal"))
    return f"{out} · {journal}" if journal else out


# ------------------------------------------------------------------ derived columns (5-9)
def _moderator_tag(tests: List[Dict], name: str) -> str:
    for t in tests:
        if name in [strip_measure(m) for m in t.get("moderators") or []] and (t.get("functional_form") == "group_difference"
                                                     or _clean(t.get("group_note"))):
            return MGA_TAG
    return MGA_TAG if CATEGORICAL_RE.search(name) else INTERACTION_TAG


_PAREN_RE = re.compile(r"\s*\(.*$")          # 'Name (how it is measured ...' -> 'Name'
_MED_SPLIT_RE = re.compile(r"\s*(?:,|;|→|->|\band\b)\s*", re.IGNORECASE)


def strip_measure(name: Optional[str]) -> str:
    """'Satisfaction (4 items, 5-point Likert)' -> 'Satisfaction' (prompt rule 6 writes the measure
    in brackets after the name)."""
    text = _clean(name)
    cut = _PAREN_RE.sub("", text).strip(" .")
    return cut or text


def mediator_names(text: Optional[str]) -> List[str]:
    """'Satisfaction (4 items, 5-point Likert)' -> ['Satisfaction']; a serial / parallel chain
    'Perceived enjoyment and Attitude (serial)' -> ['Perceived enjoyment', 'Attitude']."""
    out = []
    for part in _MED_SPLIT_RE.split(strip_measure(text)):
        part = part.strip(" .")
        if part and part not in out:
            out.append(part[:1].upper() + part[1:])
    return out


def derive(tests: List[Dict], overrides: Optional[Dict[str, str]] = None) -> Dict:
    """Columns 5-9 of ONE paper from its construct-level tests (core.graph.build_tests).
    Returns {"antecedents", "mediators", "moderators", "outcomes": [names with tags],
    "results": {...counts...}, "dual": [...]}"""
    edges, meds, mods = [], set(), set()
    for t in tests:
        edges.append((t["x"], t["y"]))
        chain = mediator_names(t.get("mediator"))
        meds.update(chain)
        for a, b in zip([t["x"], *chain], [*chain, t["y"]]) if chain else ():
            edges.append((a, b))
        mods.update(strip_measure(m) for m in t.get("moderators") or [])
    roles = assign_roles(edges, meds, mods, overrides)
    dual = roles["dual"]

    def tagged(names: Iterable[str]) -> List[str]:
        return [f"{n} {MO_TAG}" if n in dual else n for n in sorted(names, key=str.lower)]

    res = {"direct": {"n": 0, "sig": 0, "pos": 0, "neg": 0, "ns_paths": []},
           "mediation": {"n": 0, "sig": 0}, "moderation": {"n": 0, "sig": 0}}
    for t in tests:
        role = t.get("role") if t.get("role") in res else "direct"
        r = res[role]
        r["n"] += 1
        significant = t.get("sign") in ("+", "-", "~")
        r["sig"] += int(significant)
        if role == "direct":
            r["pos"] += int(t.get("sign") == "+")
            r["neg"] += int(t.get("sign") == "-")
            if not significant:
                path = f"{t['x']} → {t['y']}"
                if path not in r["ns_paths"]:
                    r["ns_paths"].append(path)
    return {"antecedents": tagged(roles["antecedents"] - roles["moderators"]),
            "mediators": tagged(roles["mediators"]),
            "moderators": [f"{m} {_moderator_tag(tests, m)}" for m in sorted(roles["moderators"], key=str.lower)],
            "outcomes": tagged(roles["outcomes"]), "results": res, "dual": sorted(dual)}


def results_text(res: Dict, labels: Optional[Dict[str, str]] = None) -> str:
    d = res["direct"]
    parts = []
    if d["n"]:
        parts.append(_L(labels, "res_direct").format(sig=d["sig"], n=d["n"], pos=d["pos"], neg=d["neg"]))
        if d["ns_paths"]:
            parts.append(_L(labels, "res_ns").format(paths="; ".join(d["ns_paths"][:6])
                                                     + (" …" if len(d["ns_paths"]) > 6 else "")))
    for role in ("mediation", "moderation"):
        if res[role]["n"]:
            parts.append(_L(labels, "res_" + role).format(**res[role]))
    return " · ".join(parts) if parts else _L(labels, "res_none")


# ------------------------------------------------------------------ the table
def _gaps_text(raw) -> str:
    out = []
    for g in _js(raw):
        if isinstance(g, dict) and _clean(g.get("quote")):
            out.append(f"[p.{g.get('page')}] {_clean(g.get('quote'))}" if g.get("page") else _clean(g.get("quote")))
    return " | ".join(out)


def _method(paper: Dict, tests: List[Dict]) -> str:
    m = _clean(_info(paper).get("main_method"))
    if m:
        return m
    est = Counter(_clean(t.get("estimator")) for t in tests if _clean(t.get("estimator")))
    return ", ".join(e for e, _ in est.most_common(2))


def _sample(paper: Dict) -> str:
    info = _info(paper)
    n = paper.get("sample_n")
    head = f"N = {n}" if n not in (None, "") else _clean(info.get("sample_size"))
    profile = _clean(paper.get("sample_profile"))
    return " · ".join(p for p in (head, profile) if p)


def _context(paper: Dict) -> str:
    country = _clean(paper.get("country")) or _clean(_info(paper).get("country_or_context"))
    return " · ".join(p for p in (country, _clean(paper.get("setting"))) if p)


def build_rows(papers: Iterable[Dict], tests: Iterable[Dict], theory_names: Optional[Dict[str, List[str]]] = None,
               overrides: Optional[Dict[str, str]] = None,
               labels: Optional[Dict[str, str]] = None) -> List[Dict]:
    """One study row per ANALYZED paper (oldest first). Values are strings (lists joined with '; ');
    `_lists` keeps the derived lists and `_results` the counts for tests and other views."""
    by_paper: Dict[str, List[Dict]] = {}
    for t in tests:
        by_paper.setdefault(t["citekey"], []).append(t)
    rows = []
    for p in sorted((p for p in papers if is_analyzed(p)), key=lambda p: (p.get("year") or 0, p["citekey"])):
        ck = p["citekey"]
        mine = by_paper.get(ck, [])
        d = derive(mine, overrides)
        theories = (theory_names or {}).get(ck) or [str(x) for x in _js(p.get("theories"))]
        design = p.get("design")
        rows.append({
            "study_id": ck,
            "citation_and_journal": citation(p, labels),
            "theories_used": "; ".join(theories),
            "research_focus": short_words(p.get("research_focus")),
            "antecedents": "; ".join(d["antecedents"]),
            "mediators": "; ".join(d["mediators"]),
            "moderators": "; ".join(d["moderators"]),
            "outcomes": "; ".join(d["outcomes"]),
            "results_summary": results_text(d["results"], labels) if mine else "",
            "research_design": _L(labels, "design_" + design) if design else "",
            "analytic_method": _method(p, mine),
            "sample_n_and_profile": _sample(p),
            "context_geo_and_setting": _context(p),
            "author_gaps": _gaps_text(p.get("author_gaps")),
            "theme": _clean(p.get("theme")),
            "_lists": {k: d[k] for k in ("antecedents", "mediators", "moderators", "outcomes", "dual")},
            "_results": d["results"], "_n_paths": len(mine),
        })
    return rows


def path_rows(tests: Iterable[Dict], relationships: Iterable[Dict],
              labels: Optional[Dict[str, str]] = None) -> List[Dict]:
    """Sheet 2: one row per path (child row) with its construct names and evidence."""
    by_key = {(r.get("citekey"), r.get("row_no")): r for r in relationships}
    out = []
    for t in sorted(tests, key=lambda t: (t["citekey"], t.get("row_no") or 0)):
        r = by_key.get((t["citekey"], t.get("row_no"))) or {}
        if int(r.get("approved") or 0):
            review = _L(labels, "review_auto" if r.get("review_source") == "auto" else "review_user")
        else:
            review = _L(labels, "review_pending")
        sign = _L(labels, "sign_" + (t.get("sign") or "~"))
        out.append({
            "study_id": t["citekey"], "hypothesis": _clean(t.get("hypothesis_id")),
            "role": _L(labels, "role_" + (t.get("role") or "direct")),
            "x": t["x"], "mediator": t.get("mediator") or "", "moderator": "; ".join(t.get("moderators") or []),
            "y": t["y"],
            "result": sign + (f" ({_clean(t.get('group_note'))})" if _clean(t.get("group_note")) else ""),
            "effect_size": _clean(r.get("effect_size")), "raw_iv": _clean(t.get("raw_iv")),
            "raw_dv": _clean(t.get("raw_dv")), "page": t.get("page"), "quote": _clean(t.get("quote")),
            "quote_check": t.get("verify_status") or "", "review": review,
        })
    return out


# ------------------------------------------------------------------ database
def load(labels: Optional[Dict[str, str]] = None) -> Dict:
    """{"rows": study rows, "paths": path rows, "papers": paper rows} of the current database."""
    import core.db as db
    from core.graph import build_tests
    from core.theory import paper_theories

    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        papers = [dict(r) for r in conn.execute("SELECT * FROM papers")]
    finally:
        conn.close()
    rels = used_rows(db.list_relationships())
    analyzed = {p["citekey"] for p in papers if is_analyzed(p)}
    rels = [r for r in rels if r.get("citekey") in analyzed]
    years = {p["citekey"]: p.get("year") for p in papers}
    tests, _ = build_tests(rels, db.list_variables(), years, include_provisional=True)
    try:
        theories = paper_theories()
    except Exception:  # noqa: BLE001 - the raw theory list is a fine fallback
        theories = None
    return {"rows": build_rows(papers, tests, theories, db.role_overrides(), labels),
            "paths": path_rows(tests, rels, labels), "papers": papers}


def frames(data: Dict, labels: Optional[Dict[str, str]] = None):
    """(study DataFrame, paths DataFrame) with the translated headers."""
    import pandas as pd
    studies = pd.DataFrame([{_L(labels, c): r[c] for c in STUDY_COLUMNS} for r in data["rows"]],
                           columns=[_L(labels, c) for c in STUDY_COLUMNS])
    paths = pd.DataFrame([{_L(labels, c): r[c] for c in PATH_COLUMNS} for r in data["paths"]],
                         columns=[_L(labels, c) for c in PATH_COLUMNS])
    return studies, paths


def to_xlsx(data: Dict, labels: Optional[Dict[str, str]] = None) -> bytes:
    """Excel file: Sheet 1 = study table, Sheet 2 = paths (one row per child row)."""
    from collections import OrderedDict

    from core.lit_export import matrix_to_xlsx
    studies, paths = frames(data, labels)
    return matrix_to_xlsx(OrderedDict([(_L(labels, "sheet_studies"), studies), (_L(labels, "sheet_paths"), paths)]))


def to_bib(data: Dict) -> str:
    """BibTeX of the papers in the study table (core.lit_export.papers_to_bibtex)."""
    from core.lit_export import papers_to_bibtex
    keys = {r["study_id"] for r in data["rows"]}
    return papers_to_bibtex([p for p in sorted(data["papers"], key=lambda p: (p.get("year") or 0, p["citekey"]))
                             if p["citekey"] in keys])


def paths_of(data: Dict, citekey: str) -> List[Dict]:
    return [p for p in data["paths"] if p["study_id"] == citekey]


def theme_counts(rows: List[Dict]) -> List[Tuple[str, int]]:
    c = Counter(r["theme"] for r in rows if r.get("theme"))
    return sorted(c.items(), key=lambda kv: (-kv[1], kv[0].lower()))
