"""Effect-type classifier: is a relationship row a DIRECT, INDIRECT or TOTAL effect of X on Y?

No LLM, no API calls, no change to the main database. Input: relationship rows as stored in the
`relationships` table (iv, dv, mediator, structural_role, functional_form, quote, citekey,
row_no, id, page). Output: one label dict per row. The labels are saved in a separate sidecar
database by core/effect_store.py and used by core/effect_contradictions.py, so that the gap map
never mixes an indirect effect (X -> M -> Y) with a direct or total effect of X on Y.

Why this is needed: prompt v3.1 (core/extract_common.py, rule 5) stores a MEDIATION row with the
sign of the INDIRECT effect, while core/graph.py counted direct and mediation rows together (before the v5 batch) in the
X -> Y cell (COUNTED_ROLES). A positive indirect effect next to a negative direct effect
(competitive mediation / suppression) then looks like a contradiction, which it is not.

Two layers decide the label:

1. Quote cues (regular expressions below, CUES). "Specific" cues name the effect
   ("indirect effect", "direct effect", "total effect", "c'", "Sobel", "a x b"); "generic" cues
   only hint at mediation ("mediated", "via", "through").
2. Paper structure (same citekey). A paper is a "mediation context" for the pair X -> Y when it
   also has a mediation row X -> Y (via some M), or rows X -> M and M -> Y. In such a paper a
   direct row X -> Y without a cue may be the total effect c OR the direct effect c', so it is
   left UNSPECIFIED and flagged needs_review (never guessed).

Labels (effect_type):
  DIRECT       effect of X on Y controlling for the mediator(s) (c'), named by the quote
  INDIRECT     effect of X on Y through a mediator M (a x b); mediator = M (raw name)
  TOTAL        overall effect of X on Y (c), named by the quote
  UNSPECIFIED  the row does not say which; context tells whether the paper has a mediator for
               this pair ("mediation_context") or not ("no_mediation_in_paper")
  MODERATION   interaction-term rows: not an X -> Y effect, never counted (core/graph.py rule)

Each label: {effect_type, mediator, source_method (QUOTE_RULE | ROLE | TRIANGLE_GRAPH | COMBINED),
confidence (0..1, confidence in the label itself), needs_review (bool), context, reason_code,
cues: [matched cue names]}. reason_code is an event code (no UI text in core/): ui/classic_tools.py
translates "ev_effreason_<reason_code>".

The patterns are plain Python constants so they can be edited without touching the logic;
change CLASSIFIER_VERSION whenever CUES or the rules change (stored with every label).
"""

import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from rapidfuzz import fuzz

from core.normalize import norm_text, split_interaction, split_moderator

CLASSIFIER_VERSION = "effects-v1"

EFFECT_TYPES = ("DIRECT", "INDIRECT", "TOTAL", "UNSPECIFIED", "MODERATION")
SOURCE_METHODS = ("QUOTE_RULE", "ROLE", "TRIANGLE_GRAPH", "COMBINED", "MANUAL")

# (cue name, effect type, specific?, pattern). Case-insensitive. "direct effect" never matches
# inside "indirect effect" thanks to the word boundary.
CUES: List[Tuple[str, str, bool, str]] = [
    ("indirect_effect", "INDIRECT", True, r"\bindirect(ly)?\b"),
    ("sobel", "INDIRECT", True, r"\bsobel\b"),
    ("a_times_b", "INDIRECT", True, r"\ba\s*[×x*]\s*b\b|\bab\s*(=|path)"),
    ("mediation_word", "INDIRECT", False, r"\bmediat\w*"),
    ("via_through", "INDIRECT", False, r"\b(via|through)\b"),
    ("direct_effect", "DIRECT", True, r"\bdirect (effects?|paths?)\b"),
    ("c_prime", "DIRECT", True, r"(?<![\w])c\s*['’′]|\bc[- ]prime\b"),
    ("residual_direct", "DIRECT", True, r"\bresidual (direct )?effects?\b"),
    ("controlling_mediator", "DIRECT", True,
     r"\b(controlling|accounting|after (controlling|accounting)) for (the )?(mediat\w*|indirect)"),
    ("total_effect", "TOTAL", True, r"\btotal effects?\b"),
    ("overall_effect", "TOTAL", False, r"\boverall effects?\b"),
    ("unmediated", "TOTAL", False, r"\bunmediated\b"),
]
_CUE_RE = [(name, etype, specific, re.compile(p, re.IGNORECASE)) for name, etype, specific, p in CUES]

MEDIATOR_MATCH = 90   # rapidfuzz token_set_ratio above which two variable names are the same


def quote_cues(quote: Optional[str]) -> Dict[str, List[str]]:
    """{"specific": {effect_type: [cue names]}, "generic": {...}} found in the quote."""
    out: Dict[str, Dict[str, List[str]]] = {"specific": defaultdict(list), "generic": defaultdict(list)}
    text = quote or ""
    for name, etype, specific, rx in _CUE_RE:
        if rx.search(text):
            out["specific" if specific else "generic"][etype].append(name)
    return {k: dict(v) for k, v in out.items()}


def _name(text: Optional[str]) -> str:
    """Variable name without the '(how it is measured)' part, normalised."""
    parts = split_moderator(text or "")
    return norm_text(parts[0][0] if parts else text)


def same_name(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return a == b or fuzz.token_set_ratio(a, b) >= MEDIATOR_MATCH


def _role(r: Dict) -> str:
    role = (r.get("structural_role") or "direct").lower()
    if role != "moderation" and len(split_interaction(r.get("iv"))) > 1:
        return "moderation"   # interaction term in the IV column (same rule as core/graph.py)
    if role == "direct" and (r.get("mediator") or "").strip():
        return "mediation"    # a mediator is named: the row describes a mediation analysis
    return role


def _label(effect_type: str, mediator: Optional[str], source: str, confidence: float, needs_review: bool,
           context: str, reason: str, cues: Iterable[str]) -> Dict:
    return {"effect_type": effect_type, "mediator": mediator, "source_method": source,
            "confidence": round(confidence, 2), "needs_review": bool(needs_review), "context": context,
            "reason_code": reason, "cues": sorted(set(cues)), "classifier_version": CLASSIFIER_VERSION}


class _PaperIndex:
    """Mediation structure of one paper, built from its own rows (raw names, normalised)."""

    def __init__(self, rows: List[Dict]):
        self.mediation = []   # (x, y, m) of mediation rows
        self.edges = []       # (x, y) of direct rows
        for r in rows:
            role = _role(r)
            x, y = _name(r.get("iv")), _name(r.get("dv"))
            if role == "mediation":
                self.mediation.append((x, y, _name(r.get("mediator"))))
            elif role == "direct":
                self.edges.append((x, y))

    def mediators_for(self, x: str, y: str) -> List[str]:
        """Mediators M such that this paper has a mediation row X -> Y via M, or rows X -> M and M -> Y."""
        found: List[str] = []
        for mx, my, m in self.mediation:
            if same_name(mx, x) and same_name(my, y) and m and m not in found:
                found.append(m)
        outs = [b for a, b in self.edges if same_name(a, x) and not same_name(b, y)]
        ins = {a for a, b in self.edges if same_name(b, y) and not same_name(a, x)}
        for m in outs:
            if any(same_name(m, i) for i in ins) and m not in found:
                found.append(m)
        return found

    def has_mediation_row(self, x: str, y: str) -> bool:
        return any(same_name(mx, x) and same_name(my, y) for mx, my, _ in self.mediation)


def classify_row(r: Dict, paper: Optional[_PaperIndex] = None) -> Dict:
    """Label one relationship row (see the module notes). `paper` = _PaperIndex of its paper."""
    role = _role(r)
    cues = quote_cues(r.get("quote"))
    spec, gen = cues["specific"], cues["generic"]
    all_cues = [c for d in (spec, gen) for names in d.values() for c in names]
    mediator = (r.get("mediator") or "").strip() or None

    if role == "moderation":
        return _label("MODERATION", None, "ROLE", 1.0, False, "moderation", "moderation_row", all_cues)

    x, y = _name(r.get("iv")), _name(r.get("dv"))
    paper_mediators = paper.mediators_for(x, y) if paper else []
    context = "mediation_context" if (mediator or paper_mediators) else "no_mediation_in_paper"
    spec_types = set(spec)

    if role == "mediation":
        if spec_types == {"DIRECT"}:      # e.g. "the direct effect remained significant" on a mediation row
            return _label("DIRECT", None, "COMBINED", 0.7, True, context, "mediation_row_quotes_direct", all_cues)
        if spec_types == {"TOTAL"}:
            return _label("TOTAL", None, "COMBINED", 0.7, True, context, "mediation_row_quotes_total", all_cues)
        if not mediator:
            return _label("INDIRECT", None, "ROLE", 0.6, True, context, "mediation_row_no_mediator", all_cues)
        if "INDIRECT" in spec_types or "INDIRECT" in gen:
            return _label("INDIRECT", mediator, "COMBINED", 0.95, False, context, "mediation_row_indirect_cue",
                          all_cues)
        return _label("INDIRECT", mediator, "ROLE", 0.85, False, context, "mediation_row", all_cues)

    # role == "direct"
    if len(spec_types) == 1:
        etype = next(iter(spec_types))
        if etype == "INDIRECT":
            m = paper_mediators[0] if len(paper_mediators) == 1 else None
            return _label("INDIRECT", m, "COMBINED", 0.75, True, context, "direct_row_quotes_indirect", all_cues)
        return _label(etype, None, "QUOTE_RULE", 0.9, False, context, f"quote_{etype.lower()}", all_cues)
    if len(spec_types) > 1:
        # e.g. "the indirect effect was significant, the direct effect was not": a direct row reports
        # the direct part; TOTAL + DIRECT in one sentence stays open.
        if spec_types == {"INDIRECT", "DIRECT"}:
            return _label("DIRECT", None, "COMBINED", 0.6, True, context, "quote_direct_and_indirect", all_cues)
        return _label("UNSPECIFIED", None, "QUOTE_RULE", 0.5, True, context, "quote_conflicting_cues", all_cues)
    if context == "mediation_context":
        # a cue-less direct row in a paper that tests a mediator for this pair: c or c'?
        return _label("UNSPECIFIED", None, "TRIANGLE_GRAPH", 0.5, True, context, "c_or_c_prime", all_cues)
    if "mediation_word" in gen.get("INDIRECT", []):   # "via" / "through" alone are too common
        return _label("UNSPECIFIED", None, "QUOTE_RULE", 0.6, True, context, "generic_mediation_cue", all_cues)
    if gen.get("TOTAL"):
        return _label("TOTAL", None, "QUOTE_RULE", 0.7, False, context, "quote_overall", all_cues)
    return _label("UNSPECIFIED", None, "ROLE", 0.9, False, context, "plain_effect", all_cues)


def classify_rows(rows: Iterable[Dict]) -> List[Dict]:
    """Label every row; each result = the row's keys (citekey, row_no, id, page, iv, dv, quote)
    + the label. Paper structure is built per citekey from the rows given (pass all the rows
    of a paper, approved or not, for the best structure)."""
    rows = list(rows)
    by_paper: Dict[str, List[Dict]] = defaultdict(list)
    for r in rows:
        by_paper[r.get("citekey") or ""].append(r)
    index = {ck: _PaperIndex(rs) for ck, rs in by_paper.items()}
    out = []
    for r in rows:
        lab = classify_row(r, index[r.get("citekey") or ""])
        out.append({"id": r.get("id"), "citekey": r.get("citekey"), "row_no": r.get("row_no"),
                    "page": r.get("page"), "iv": r.get("iv"), "dv": r.get("dv"), "quote": r.get("quote"),
                    "mediator_raw": r.get("mediator"), "structural_role": r.get("structural_role"), **lab})
    return out
