"""Tier 2 of the Gap Card pipeline: hard, deterministic checks of the Writer's draft and the
Critic's audit against the Evidence Packet. Pure Python, 0 API calls, no UI text.

Rules (design of 02/12/2026):
  CG-01 citekey whitelist      every citation pattern in fields 1-6 (Author_YYYY citekeys,
                               "(Author, YYYY)", "Author et al. (YYYY)", grounded_evidence
                               citekeys) must be in ALLOWED_CITEKEYS; [E#] must exist; [OA#] may
                               not appear in fields 1-6. Field 7 may add only [OA#] of the
                               OpenAlex packet (and author-year forms of those works).
  CG-02 evidence binding       each grounded_evidence item has >= 1 existing [E#] and its
                               citekeys equal exactly the papers of those [E#].
  CG-03 sign / effect fidelity reported_direction and reported_effect_type agree with the [E#]
                               (no POSITIVE for NON_SIGNIFICANT, no INDIRECT folded into DIRECT,
                               no TOTAL vs DIRECT swap); one item may not mix effect types or
                               different X -> Y paths (no X -> M row used for X -> Y).
  CG-04 suppression vs conflict the packet flags COMPETITIVE_SUPPRESSION but gap_type is
                               TRUE_CONTRADICTION.
  CG-05 specificity            target_constructs x / y are constructs of the packet; the title
                               and every hypothesis name >= 2 target constructs; banned cliche
                               phrases in title / core_gap only when core_gap names < 2 target
                               constructs or scope_boundary is empty.
  CG-06 method remedy          MEASUREMENT_GAP on a packet where every paper is a cross-sectional
                               self-report survey, and the design repeats that limitation.
  CG-07 rubric caps            applied in core/gap_rubric.py (post-critic).
Severity: "hard" (CG-01..03: one repair, then AUTO_FAIL), "repair" (CG-04: one repair, then
AUTO_FAIL; CG-05 / SCHEMA: one repair, then a score penalty), "penalty" (CG-06: -5 points).
"""

import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

from core.gap_card_schema import (CRITIC_RUBRIC_KEYS, PYTHON_RUBRIC_KEYS, VERDICTS, WRITER_FIELDS, gap_type,
                                  shape_problems, targets)

DEFAULT_BANNED = ("more research is needed", "further research is required", "remains underexplored",
                  "scarce literature", "little is known", "few studies have examined")
CONSTRUCT_MATCH = 85     # rapidfuzz partial_ratio for "the text names this construct"
HARD_RULES = ("CG-01", "CG-02", "CG-03")
REPAIR_RULES = ("CG-01", "CG-02", "CG-03", "CG-04", "CG-05", "SCHEMA")

_YEAR = r"(?:19|20)\d{2}"
CITEKEY_RE = re.compile(r"\b([A-Z][A-Za-z'\-]+(?:_[A-Za-z0-9]+)*_" + _YEAR + r"[a-z]?(?:_[A-Za-z0-9]+)*)\b")
PAREN_RE = re.compile(r"\(([^()]*?" + _YEAR + r"[a-z]?[^()]*)\)")
NAME_YEAR_RE = re.compile(r"([A-Z][A-Za-z'\-]+)(?:\s+et\s+al\.?)?(?:\s*(?:,|&|and)\s*[A-Z][A-Za-z'\-]+)*,?\s+("
                          + _YEAR + r")[a-z]?")
NARRATIVE_RE = re.compile(r"\b([A-Z][A-Za-z'\-]+)(?:\s+et\s+al\.?|\s+(?:&|and)\s+[A-Z][A-Za-z'\-]+)?\s+\(("
                          + _YEAR + r")[a-z]?\)")
EID_RE = re.compile(r"\bE(\d{1,3})\b")
OAID_RE = re.compile(r"\bOA(\d{1,3})\b")
NOT_NAMES = {"In", "Since", "By", "From", "Until", "After", "Before", "During", "Of", "And", "The", "To",
             "Through", "Around", "Circa", "Year", "Wave", "Study", "Sample", "Data", "As", "At", "For", "On",
             "See", "E.g.", "Eg", "Ie", "Between", "Fall", "Spring", "Summer", "Winter", "January", "February",
             "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"}

# CG-06: text that proposes a single-wave / single-source survey, and words that negate it.
REPEAT_RE = re.compile(r"cross[- ]sectional|single[- ](?:wave|source|time[- ]point)|one[- ]time survey|"
                       r"one point in time|at a single time|self[- ]reported (?:survey|questionnaire) only|"
                       r"cắt ngang|một thời điểm|單一時點|橫斷面|横断面", re.IGNORECASE)
NEGATION_RE = re.compile(r"\b(?:not|no|avoid\w*|instead|rather than|unlike|beyond|replac\w*|move away|"
                         r"overcom\w*|eliminat\w*|address\w*|remed\w*|reduc\w*|mitigat\w*)\b|"
                         r"không|thay vì|tránh|khắc phục|而非|避免|取代|克服", re.IGNORECASE)
SEPARATION_RE = re.compile(r"source|wave|time|lag|record|behavio|archival|objective|log|supervisor|"
                           r"nguồn|thời điểm|hành vi|來源|時點|行為", re.IGNORECASE)


def violation(rule: str, code: str, severity: str, path: str = "", **detail) -> Dict:
    return {"rule": rule, "code": code, "severity": severity, "path": path, "detail": detail}


# ------------------------------------------------------------------ text helpers
def iter_strings(value, path: str = "") -> Iterable[Tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from iter_strings(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from iter_strings(v, f"{path}[{i}]")


def _key_parts(citekey: str) -> Tuple[str, str]:
    m = re.match(r"([^_]+)_(" + _YEAR + ")", citekey or "")
    return (m.group(1).lower(), m.group(2)) if m else ((citekey or "").lower(), "")


def citations_in_text(text: str) -> List[Dict]:
    """Citation-like mentions: {"kind": citekey|author_year, "text", "surname", "year"}."""
    out = []
    for m in CITEKEY_RE.finditer(text or ""):
        s, y = _key_parts(m.group(1))
        out.append({"kind": "citekey", "text": m.group(1), "surname": s, "year": y})
    spans = []
    for m in PAREN_RE.finditer(text or ""):
        for part in m.group(1).split(";"):
            for n in NAME_YEAR_RE.finditer(part):
                if n.group(1) not in NOT_NAMES and not CITEKEY_RE.fullmatch(n.group(0).strip()):
                    out.append({"kind": "author_year", "text": n.group(0).strip(), "surname": n.group(1).lower(),
                                "year": n.group(2)})
        spans.append(m.span())
    for m in NARRATIVE_RE.finditer(text or ""):
        if m.group(1) not in NOT_NAMES:
            out.append({"kind": "author_year", "text": m.group(0).strip(), "surname": m.group(1).lower(),
                        "year": m.group(2)})
    # one mention per (surname, year, kind)
    seen, uniq = set(), []
    for c in out:
        k = (c["kind"], c["surname"], c["year"], c["text"] if c["kind"] == "citekey" else "")
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def names(text: str, construct: Optional[str]) -> bool:
    if not construct or not text:
        return False
    return fuzz.partial_ratio(construct.lower(), text.lower()) >= CONSTRUCT_MATCH


def _n_named(text: str, constructs: Sequence[Optional[str]]) -> int:
    return sum(1 for c in constructs if c and names(text, c))


# ------------------------------------------------------------------ pre-critic gate
def _cg01(card: Dict, packet: Dict) -> List[Dict]:
    allowed = {k.lower() for k in packet["allowed_citekeys"]}
    allowed_ny = {_key_parts(k) for k in packet["allowed_citekeys"]}
    allowed_e = set(packet["allowed_evidence_ids"])
    out, seen = [], set()
    for field in WRITER_FIELDS:
        for path, text in iter_strings(card.get(field), field):
            if re.search(r"\.(evidence_ids|citekeys)\[\d+\]$", path):
                continue
            for c in citations_in_text(text):
                ok = c["text"].lower() in allowed if c["kind"] == "citekey" else (c["surname"], c["year"]) in allowed_ny
                if not ok and (c["text"], path) not in seen:
                    seen.add((c["text"], path))
                    out.append(violation("CG-01", "CITEKEY_NOT_ALLOWED", "hard", path, citation=c["text"]))
            for m in EID_RE.finditer(text):
                eid = "E" + m.group(1)
                if eid not in allowed_e:
                    out.append(violation("CG-01", "EVIDENCE_ID_UNKNOWN", "hard", path, evidence_id=eid))
            for m in OAID_RE.finditer(text):
                out.append(violation("CG-01", "OA_ID_IN_WRITER_FIELDS", "hard", path, oa_id="OA" + m.group(1)))
    for i, item in enumerate(card.get("grounded_evidence") or []):
        for ck in (item or {}).get("citekeys") or []:
            if str(ck).lower() not in allowed:
                out.append(violation("CG-01", "CITEKEY_NOT_ALLOWED", "hard", f"grounded_evidence[{i}].citekeys",
                                     citation=ck))
    return out


def _cg02_03(card: Dict, packet: Dict) -> List[Dict]:
    index = {e["evidence_id"]: e for e in packet["evidence"]}
    out = []
    for i, item in enumerate(card.get("grounded_evidence") or []):
        item = item or {}
        path = f"grounded_evidence[{i}]"
        ids = [str(e).strip("[] ") for e in item.get("evidence_ids") or []]
        if not ids:
            out.append(violation("CG-02", "NO_EVIDENCE_IDS", "hard", path))
            continue
        unknown = [e for e in ids if e not in index]
        if unknown:
            out.append(violation("CG-02", "EVIDENCE_ID_UNKNOWN", "hard", path, evidence_ids=unknown))
        evs = [index[e] for e in ids if e in index]
        if not evs:
            continue
        want = sorted({e["citekey"] for e in evs})
        got = sorted({str(c) for c in item.get("citekeys") or []})
        if [c.lower() for c in want] != [c.lower() for c in got]:
            out.append(violation("CG-02", "CITEKEYS_DO_NOT_MATCH_EVIDENCE", "hard", path, expected=want, got=got))
        # CG-03 direction
        dirs = sorted({e["direction"] for e in evs})
        rep = item.get("reported_direction")
        expected = "MIXED_BY_CONTEXT" if len(dirs) > 1 or dirs == ["NONLINEAR"] else dirs[0]
        if rep != expected:
            out.append(violation("CG-03", "DIRECTION_MISMATCH", "hard", path, evidence_ids=ids,
                                 expected=expected, reported=rep))
        # CG-03 effect type
        types = sorted({e["effect_type"] for e in evs})
        rtype = item.get("reported_effect_type")
        if len(types) > 1 and ("INDIRECT" in types or {"DIRECT", "TOTAL"} <= set(types)):
            out.append(violation("CG-03", "MIXED_EFFECT_TYPES_IN_ONE_CLAIM", "hard", path, evidence_ids=ids,
                                 effect_types=types))
        elif len(types) == 1:
            t = types[0]
            bad = ((t == "INDIRECT" and rtype != "INDIRECT")
                   or (t in ("DIRECT", "TOTAL", "UNSPECIFIED", "MODERATION") and rtype == "INDIRECT")
                   or (t == "DIRECT" and rtype == "TOTAL") or (t == "TOTAL" and rtype == "DIRECT"))
            if bad:
                out.append(violation("CG-03", "EFFECT_TYPE_MISMATCH", "hard", path, evidence_ids=ids,
                                     expected=t, reported=rtype))
        paths = {(e["x_construct"], e["y_construct"]) for e in evs}
        if len(paths) > 1:
            out.append(violation("CG-03", "MIXED_PATHS_IN_ONE_CLAIM", "hard", path, evidence_ids=ids,
                                 paths=sorted(f"{a} -> {b}" for a, b in paths)))
    return out


def _cg04(card: Dict, packet: Dict) -> List[Dict]:
    if packet["flags"].get("has_competitive_suppression") and gap_type(card) == "TRUE_CONTRADICTION":
        tri = [t for t in packet["mediation_triads"] if t.get("flag") == "COMPETITIVE_SUPPRESSION"]
        return [violation("CG-04", "SUPPRESSION_LABELED_AS_CONTRADICTION", "repair", "title_and_gap_type.gap_type",
                          expected="SUPPRESSION_MECHANISM", citekeys=sorted({t["citekey"] for t in tri}))]
    return []


def _cg05(card: Dict, packet: Dict, banned: Sequence[str]) -> List[Dict]:
    out = []
    t = targets(card)
    known = {c.lower() for c in packet["constructs"]}
    for k in ("x", "y"):
        if t[k] and t[k].lower() not in known:
            out.append(violation("CG-05", "TARGET_NOT_IN_PACKET", "repair", f"title_and_gap_type.target_constructs.{k}",
                                 construct=t[k]))
    tcs = [t["x"], t["y"], t["m_or_mod"]]
    title = (card.get("title_and_gap_type") or {}).get("title") or ""
    if _n_named(title, tcs) < 2:
        out.append(violation("CG-05", "TITLE_MISSING_CONSTRUCTS", "repair", "title_and_gap_type.title"))
    for i, h in enumerate((card.get("actionable_rq_and_hypotheses") or {}).get("hypotheses") or []):
        if _n_named((h or {}).get("statement") or "", tcs) < 2:
            out.append(violation("CG-05", "HYPOTHESIS_MISSING_CONSTRUCTS", "repair",
                                 f"actionable_rq_and_hypotheses.hypotheses[{i}]"))
    f2 = card.get("specific_gap_statement") or {}
    core = f2.get("core_gap") or ""
    specific = _n_named(core, tcs) >= 2 and bool((f2.get("scope_boundary") or "").strip())
    for path, text in (("title_and_gap_type.title", title), ("specific_gap_statement.core_gap", core)):
        hits = [b for b in banned if b.lower() in text.lower()]
        if hits and not specific:
            out.append(violation("CG-05", "CLICHE_WITHOUT_SPECIFICS", "repair", path, phrases=hits))
    return out


def design_repeats_limitation(card: Dict) -> bool:
    d = card.get("proposed_study_design") or {}
    for k in ("sample_and_context", "measurement_remedy", "analytical_approach"):
        for sentence in re.split(r"(?<=[.;!?。])\s*", d.get(k) or ""):
            if REPEAT_RE.search(sentence) and not NEGATION_RE.search(sentence):
                return True
    if d.get("method_type") == "MULTI_SOURCE_SURVEY" and not SEPARATION_RE.search(d.get("measurement_remedy") or ""):
        return True
    return False


def _cg06(card: Dict, packet: Dict) -> List[Dict]:
    if gap_type(card) == "MEASUREMENT_GAP" and packet["flags"].get("all_cross_sectional_self_report") \
            and design_repeats_limitation(card):
        return [violation("CG-06", "METHOD_REPEATS_LIMITATION", "penalty", "proposed_study_design", points=-5)]
    return []


def pre_critic(card: Dict, packet: Dict, banned: Sequence[str] = DEFAULT_BANNED) -> List[Dict]:
    """All pre-critic violations of a Writer draft (fields 1-6)."""
    if not isinstance(card, dict):
        return [violation("SCHEMA", "NOT_A_JSON_OBJECT", "hard")]
    out = [violation("SCHEMA", code.upper(), "repair", path) for path, code in shape_problems(card, writer_only=True)]
    out += _cg01(card, packet) + _cg02_03(card, packet) + _cg04(card, packet) + _cg05(card, packet, banned)
    out += _cg06(card, packet)
    return out


def needs_repair(violations: Iterable[Dict]) -> bool:
    return any(v["rule"] in REPAIR_RULES and v["severity"] in ("hard", "repair") for v in violations)


def is_auto_fail(violations_after_repair: Iterable[Dict]) -> bool:
    """After the single repair: any CG-01/02/03 or CG-04 left -> AUTO_FAIL."""
    return any(v["rule"] in HARD_RULES + ("CG-04",) or v["code"] == "NOT_A_JSON_OBJECT"
               for v in violations_after_repair)


def repair_feedback(violations: Iterable[Dict]) -> List[Dict]:
    """Compact list for {gate_violations_json} in the repair prompt (no penalties)."""
    return [{"rule": v["rule"], "code": v["code"], "path": v["path"], **v["detail"]}
            for v in violations if v["severity"] in ("hard", "repair")]


# ------------------------------------------------------------------ post-critic gate
def post_critic(audit: Dict, packet: Dict, oa_refs: Sequence[Dict]) -> Tuple[Dict, List[Dict]]:
    """Check and clean the Critic's answer ({"novelty_audit_summary": {...}, "critic_flags": {...}}
    or the summary itself). Returns (clean summary + critic_flags, violations). Invalid [OA#]
    refs are dropped; Python-only rubric keys are removed; ALREADY_SOLVED resting only on
    records without abstract becomes UNVERIFIED_MISSING_ABSTRACT."""
    raw = audit if isinstance(audit, dict) else {}
    summary = dict(raw.get("novelty_audit_summary") or (raw if "verdict" in raw else {}))
    flags = dict(raw.get("critic_flags") or {})
    out: List[Dict] = []
    by_id = {r["oa_id"]: r for r in oa_refs}
    allowed_ny = {_key_parts(k) for k in packet["allowed_citekeys"]}
    oa_ny = {((r.get("first_author") or "").split()[-1].lower() if r.get("first_author") else "", str(r.get("year")))
             for r in oa_refs}
    if summary.get("verdict") not in VERDICTS:
        out.append(violation("CG-01", "BAD_VERDICT", "hard", "novelty_audit_summary.verdict",
                             verdict=summary.get("verdict")))
        summary["verdict"] = "UNVERIFIED_MISSING_ABSTRACT"
    refs = []
    for i, r in enumerate(summary.get("checked_openalex_refs") or []):
        r = dict(r or {})
        oid = str(r.get("oa_id") or "").strip("[] ")
        rec = by_id.get(oid)
        if not rec:
            out.append(violation("CG-01", "OA_ID_UNKNOWN", "hard", f"checked_openalex_refs[{i}]", oa_id=oid))
            continue
        if r.get("year") not in (None, "") and str(r.get("year")) != str(rec.get("year")):
            out.append(violation("CG-01", "OA_YEAR_MISMATCH", "repair", f"checked_openalex_refs[{i}]", oa_id=oid))
        if r.get("doi") and rec.get("doi") and str(r["doi"]).lower().replace("https://doi.org/", "") != rec["doi"]:
            out.append(violation("CG-01", "OA_DOI_MISMATCH", "repair", f"checked_openalex_refs[{i}]", oa_id=oid))
        r.update({"oa_id": oid, "year": rec.get("year"), "doi": rec.get("doi"), "title": rec.get("title"),
                  "abstract_status": rec.get("abstract_status")})
        refs.append(r)
    summary["checked_openalex_refs"] = refs
    for path, text in iter_strings({k: summary.get(k) for k in ("refinement_advice", "checked_openalex_refs")},
                                   "novelty_audit_summary"):
        for c in citations_in_text(text):
            ok = (c["surname"], c["year"]) in allowed_ny | oa_ny
            if not ok:
                out.append(violation("CG-01", "CITATION_NOT_IN_PACKETS", "hard", path, citation=c["text"]))
        for m in OAID_RE.finditer(text):
            if "OA" + m.group(1) not in by_id:
                out.append(violation("CG-01", "OA_ID_UNKNOWN", "hard", path, oa_id="OA" + m.group(1)))
    rb = dict(summary.get("rubric_breakdown") or {})
    filled = [k for k in PYTHON_RUBRIC_KEYS if k in rb]
    if filled:
        out.append(violation("CG-07", "CRITIC_FILLED_PYTHON_FIELDS", "repair", "rubric_breakdown", keys=filled))
    summary["rubric_breakdown"] = {k: rb[k] for k in rb if k not in PYTHON_RUBRIC_KEYS}
    for k in CRITIC_RUBRIC_KEYS:
        if not isinstance(summary["rubric_breakdown"].get(k), (int, float)):
            out.append(violation("CG-07", "CRITIC_SCORE_MISSING", "repair", "rubric_breakdown." + k))
    if summary["verdict"] == "ALREADY_SOLVED":
        overlap = [r for r in refs if r.get("relevance_assessment") == "DIRECT_OVERLAP"] or refs
        if overlap and all(r.get("abstract_status") == "MISSING" for r in overlap):
            out.append(violation("CG-07", "SOLVED_FROM_TITLE_ONLY", "repair", "novelty_audit_summary.verdict"))
            summary["verdict"] = "UNVERIFIED_MISSING_ABSTRACT"
            flags["abstract_coverage_warning"] = True
    if summary["verdict"] != "CONFIRMED_NOVEL" and not (summary.get("refinement_advice") or "").strip():
        out.append(violation("CG-07", "REFINEMENT_ADVICE_MISSING", "repair", "novelty_audit_summary.refinement_advice"))
    summary["critic_flags"] = flags
    return summary, out
