"""AI theme clustering of the study table (FB-56, redesign step 9a). No UI text.

One LLM JSON call reads the study rows (theories, research focus, harmonised constructs) and
proposes 3-5 CONCEPT-CENTRIC themes. Python then checks the answer before anything is shown:
  - only papers of the table, each paper in at most one theme (first answer wins);
  - a theme needs at least MIN_PAPERS papers; smaller themes and papers without a theme go to OTHER;
  - labels that only repeat the project scope (e.g. "ChatGPT", "Tourism" for a review of ChatGPT in
    tourism) or a banned generic word are refused, their papers go to OTHER;
  - at most MAX_THEMES themes (the largest are kept);
  - every theme keeps its one-line justification (cut to JUSTIFICATION_MAX_WORDS words).
The result is a PROPOSAL; apply_proposal() writes the themes as draft tags (theme_source 'ai').
Users rename, merge and move papers afterwards; those edits are marked 'user'.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, Iterable, List, Optional

from pydantic import BaseModel, Field

MIN_THEMES, MAX_THEMES = 3, 5
MIN_PAPERS = 2
OTHER = "Other"
JUSTIFICATION_MAX_WORDS = 30
FOCUS_CHARS = 260
# words that never make a theme on their own (too generic to tell papers apart)
GENERIC = {"other", "misc", "miscellaneous", "general", "various", "study", "studies", "research", "paper",
           "papers", "theme", "themes", "adoption", "use", "usage", "literature", "review", "context",
           "factors", "determinants", "antecedents", "outcomes", "effects", "impact", "analysis"}
STOP = {"a", "an", "and", "the", "of", "in", "on", "for", "to", "with", "by", "at", "from", "as", "or", "&",
        "its", "their", "toward", "towards", "into", "via", "among", "between", "based", "driven"}


class ThemeItem(BaseModel):
    label: str = Field(..., description="2-6 words, concept-centric")
    justification: str = Field("", description="one line: what the papers share")
    papers: List[str] = Field(default_factory=list, description="study ids")


class ThemeProposal(BaseModel):
    themes: List[ThemeItem] = Field(default_factory=list)


def _words(text: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in STOP]


def scope_terms(scope: Optional[Dict[str, str]]) -> set:
    """Content words of the review topic and the focal DV (lower case)."""
    scope = scope or {}
    return set(_words(scope.get("topic", ""))) | set(_words(scope.get("focal_dv", "")))


def trivial_label(label: str, scope: Optional[Dict[str, str]] = None) -> bool:
    """True when the label says nothing beyond the project scope or generic words."""
    words = _words(label)
    if not words:
        return True
    banned = scope_terms(scope) | GENERIC
    return all(w in banned or w.rstrip("s") in banned for w in words)


def _row_text(r: Dict) -> str:
    lists = r.get("_lists") or {}
    cons = []
    for k in ("antecedents", "mediators", "moderators", "outcomes"):
        cons += [c for c in lists.get(k) or [] if c]
    focus = (r.get("research_focus") or "")[:FOCUS_CHARS]
    return (f"- id: {r['study_id']}\n  theories: {r.get('theories_used') or '-'}\n  focus: {focus or '-'}\n"
            f"  constructs: {', '.join(dict.fromkeys(cons))[:400] or '-'}")


def theme_prompt(rows: Iterable[Dict], scope: Optional[Dict[str, str]] = None) -> str:
    rows = list(rows)
    banned = sorted(scope_terms(scope))
    ban_line = (f"Never use a label that only repeats the scope of the review ({', '.join(banned)}): every paper "
                "shares it, so it does not separate them.\n") if banned else ""
    return (
        "You group the studies of a literature review into themes. A theme is CONCEPT-CENTRIC: name the shared "
        "theoretical lens, mechanism or construct family (for example 'Trust and perceived risk', 'Technology "
        f"acceptance beliefs'), never a method, a country or a year. Propose {MIN_THEMES} to {MAX_THEMES} themes. "
        f"Each theme has at least {MIN_PAPERS} papers; a paper that fits no theme is left out (it goes to "
        "'Other'). Each paper is in at most one theme. Label: 2 to 6 words. Justification: one line saying "
        "what the papers share (descriptive only: no evaluation of quality, no theoretical argument).\n"
        + ban_line +
        "Use only the study ids given below.\n\nStudies:\n" + "\n".join(_row_text(r) for r in rows)
        + '\n\nReturn JSON: {"themes": [{"label": "", "justification": "", "papers": ["id"]}]}')


def _short(text: str, limit: int = JUSTIFICATION_MAX_WORDS) -> str:
    words = (text or "").split()
    return " ".join(words[:limit]) + (" …" if len(words) > limit else "")


def clean_proposal(answer, study_ids: Iterable[str], scope: Optional[Dict[str, str]] = None) -> Dict:
    """Checked proposal: {"themes": [{label, justification, papers}], "other": [ids], "refused": [{label, why}]}.
    answer: a ThemeProposal or a dict with the same shape."""
    if isinstance(answer, BaseModel):
        answer = answer.model_dump()
    ids = list(dict.fromkeys(study_ids))
    known = {i.lower(): i for i in ids}
    taken: set = set()
    themes, refused = [], []
    seen_labels: set = set()
    for item in (answer or {}).get("themes") or []:
        label = re.sub(r"\s+", " ", str(item.get("label") or "")).strip(" .;:-")
        papers = []
        for p in item.get("papers") or []:
            ck = known.get(str(p).strip().lower())
            if ck and ck not in taken and ck not in papers:
                papers.append(ck)
        if not label or label.lower() == OTHER.lower():
            continue
        if trivial_label(label, scope):
            refused.append({"label": label, "why": "scope"})
            continue
        if label.lower() in seen_labels:
            refused.append({"label": label, "why": "duplicate"})
            continue
        if len(papers) < MIN_PAPERS:
            refused.append({"label": label, "why": "too_few"})
            continue
        seen_labels.add(label.lower())
        taken.update(papers)
        themes.append({"label": label, "justification": _short(str(item.get("justification") or "")),
                       "papers": papers})
    themes.sort(key=lambda th: -len(th["papers"]))
    for th in themes[MAX_THEMES:]:
        refused.append({"label": th["label"], "why": "too_many"})
        taken.difference_update(th["papers"])
    themes = themes[:MAX_THEMES]
    return {"themes": themes, "other": [i for i in ids if i not in taken], "refused": refused}


def propose(rows: List[Dict], ask: Callable, scope: Optional[Dict[str, str]] = None) -> Dict:
    """One LLM call. ask(prompt, schema) -> ThemeProposal (core.llm.ask_json wrapped by the caller)."""
    answer = ask(theme_prompt(rows, scope), ThemeProposal)
    return clean_proposal(answer, [r["study_id"] for r in rows], scope)


# ------------------------------------------------------------------ writing the tags (core.db)
def apply_proposal(proposal: Dict, other_label: str = OTHER) -> int:
    """Write the proposal as draft tags (theme_source 'ai'); returns the number of papers tagged.
    Papers of 'other' get other_label. Old AI justifications are replaced."""
    import core.db as db
    n = 0
    for name, note in db.theme_notes().items():
        if note.get("source") == "ai":
            db.delete_theme_note(name)
    for th in proposal.get("themes") or []:
        db.set_theme_note(th["label"], th.get("justification") or "", source="ai")
        for ck in th["papers"]:
            db.set_paper_theme(ck, th["label"], source="ai")
            n += 1
    for ck in proposal.get("other") or []:
        db.set_paper_theme(ck, other_label, source="ai")
        n += 1
    return n


def _papers_with(theme: str) -> List[str]:
    import core.db as db
    conn = db.get_connection()
    try:
        return [r[0] for r in conn.execute("SELECT citekey FROM papers WHERE theme = ? COLLATE NOCASE", (theme,))]
    finally:
        conn.close()


def rename_theme(old: str, new: str) -> int:
    """Rename a theme on every paper (marked 'user'); the justification follows. Returns papers changed."""
    import core.db as db
    new = (new or "").strip()
    if not new or not (old or "").strip():
        return 0
    note = db.theme_notes().get(old) or {}
    papers = _papers_with(old)
    for ck in papers:
        db.set_paper_theme(ck, new, source="user")
    if new.lower() != old.lower():
        db.delete_theme_note(old)
    db.set_theme_note(new, note.get("justification") or "", source="user")
    return len(papers)


def merge_themes(source: str, target: str) -> int:
    """Move every paper of `source` into `target` (marked 'user'); the source justification is dropped."""
    import core.db as db
    if not source or not target or source.lower() == target.lower():
        return 0
    papers = _papers_with(source)
    for ck in papers:
        db.set_paper_theme(ck, target, source="user")
    db.delete_theme_note(source)
    return len(papers)


def move_paper(citekey: str, theme: str) -> None:
    import core.db as db
    db.set_paper_theme(citekey, theme, source="user")
