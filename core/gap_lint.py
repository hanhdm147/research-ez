"""Flag weak research-gap claims using deterministic text patterns."""

import re

PILLARS = ("theory", "contradiction", "new_variable", "measurement", "context", "method")
_PROBLEM_FIELDS = ("pattern", "assumption", "tension", "alternative")
# Vietnamese phrases are written as \u escapes so core/ holds no translated literals.
_PATTERNS = {
    "first_study": r"\b(?:first study|first to|first in|nghi\u00ean c\u1ee9u \u0111\u1ea7u ti\u00ean)\b",
    "rarely_studied": r"\b(?:rarely studied|little is known|scarce|ch\u01b0a \u0111\u01b0\u1ee3c nghi\u00ean c\u1ee9u)\b",
    "simple_addition": r"\b(?:simply add|we add|adds (?:a )?variable)\b",
}
_INTEGRATION = r"\b(?:integrat(?:e|es|ed|ing)|combin(?:e|es|ed|ing))\b"
_THEORY = r"\b(?:theor(?:y|ies|etical)|frameworks?)\b"
_REASON = r"\b(?:because|since|whereas|unlike)\b"
_SOFTWARE = r"\b(?:SmartPLS|AMOS|Stata|EViews|SPSS|R|Python|NVivo|Mplus)\b"


def lint(card):
    problem = card.get("problem") or {}
    fields = {name: card.get(name) for name in ("rq_scope", "contribution", "known")}
    fields.update({name: problem.get(name) for name in _PROBLEM_FIELDS})
    findings = []

    def flag(code, field):
        findings.append({"code": code, "field": field})

    for field, raw in fields.items():
        text = " ".join((raw or "").split())
        for code, pattern in _PATTERNS.items():
            if re.search(pattern, text, re.IGNORECASE):
                flag(code, field)
        sentences = re.split(r"(?<!\d)[.!?。！？]|[.!?。！？](?=\s|$)", text)
        if any(re.search(_INTEGRATION, sentence, re.IGNORECASE)
               and re.search(_THEORY, sentence, re.IGNORECASE)
               and not re.search(_REASON, sentence, re.IGNORECASE) for sentence in sentences):
            flag("integrates_no_reason", field)

    if re.search(_SOFTWARE, fields["contribution"] or "", re.IGNORECASE):
        flag("software_as_method", "contribution")
    if "pillars" in card:
        pillars = {name.strip().casefold() for name in (card["pillars"] or []) if name.strip()}
        if pillars == {"context"}:
            flag("context_only", "pillars")
        if not 2 <= len(pillars) <= 3:
            flag("pillar_count", "pillars")
        if not any(finding["code"] == "software_as_method" for finding in findings):
            if any(re.search(_SOFTWARE, name, re.IGNORECASE) for name in pillars):
                flag("software_as_method", "pillars")
    return findings
