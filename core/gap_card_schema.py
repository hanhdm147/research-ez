"""Gap Card v2: the 7-field JSON contract shared by the evidence packer, the citation gate,
the rubric and the writer / critic prompts (prompts/gap_writer_v2.yaml,
prompts/openalex_critic_v2.yaml). No LLM, no database, no UI text.

Fields 1-6 are written by the Writer, field 7 (novelty_audit_summary) by the OpenAlex Critic
and then completed by Python (core/gap_rubric.py adds grounding_25, evidence_strength_15,
total_score, tier and applied_caps_or_penalties). A Python-owned envelope wraps the card:
{card_id, packet_id, schema_version, prompt_version, allowed_citekeys, generated_at, card}.

to_export_card() maps a v2 card onto the older 7-field card of Guidebook 8.2 used by
core/md_export.py and eval/score_questions.py, so both keep working unchanged.
"""

import json
import re
from typing import Dict, List, Optional, Tuple

SCHEMA_VERSION = "2.0"

GAP_TYPES = ("TRUE_CONTRADICTION", "SUPPRESSION_MECHANISM", "CONTEXT_BOUNDARY", "MEASUREMENT_GAP",
             "MODERATOR_GAP", "MEDIATION_BRIDGE", "AUTHOR_STATED_GAP")
EVIDENCE_FLAGS = ("SOLID", "MODERATE", "PRELIMINARY_SINGLE_SOURCE", "MARGINAL_STATISTICS")
DIRECTIONS = ("POSITIVE", "NEGATIVE", "NON_SIGNIFICANT", "MIXED_BY_CONTEXT")
EFFECT_TYPES = ("DIRECT", "INDIRECT", "TOTAL", "UNSPECIFIED")
ROLES = ("DIRECT", "MEDIATION", "MODERATION", "SUPPRESSION")
EXPECTED_DIRECTIONS = ("POSITIVE", "NEGATIVE", "AMPLIFYING", "ATTENUATING")
METHOD_TYPES = ("FIELD_EXPERIMENT", "LAB_EXPERIMENT", "LONGITUDINAL_PANEL", "MULTI_SOURCE_SURVEY",
                "ARCHIVAL_BEHAVIORAL", "MIXED_METHODS")
VERDICTS = ("CONFIRMED_NOVEL", "PARTIALLY_ADDRESSED", "ALREADY_SOLVED", "UNVERIFIED_MISSING_ABSTRACT")
RELEVANCE = ("DIRECT_OVERLAP", "PARTIAL_OVERLAP", "DIFFERENT_POPULATION", "TANGENTIAL")
TIERS = ("A", "B", "C")

FIELDS = ("title_and_gap_type", "specific_gap_statement", "grounded_evidence", "theoretical_tension",
          "actionable_rq_and_hypotheses", "proposed_study_design", "novelty_audit_summary")
WRITER_FIELDS = FIELDS[:6]

# Rubric keys only Python may fill (the critic must leave them out).
PYTHON_RUBRIC_KEYS = ("grounding_25", "evidence_strength_15", "total_score", "tier", "applied_caps_or_penalties")
CRITIC_RUBRIC_KEYS = ("novelty_25", "theoretical_20", "actionability_15")

# v2 gap_type -> Guidebook 8.1 type number used by md_export / score_questions.
LEGACY_TYPE = {"TRUE_CONTRADICTION": 1, "SUPPRESSION_MECHANISM": 1, "CONTEXT_BOUNDARY": 3, "MEASUREMENT_GAP": 5,
               "MODERATOR_GAP": 2, "MEDIATION_BRIDGE": 2, "AUTHOR_STATED_GAP": 8}
# core/gaps.py candidate type -> most likely v2 gap_type (only a hint for the Writer).
CANDIDATE_HINT = {1: "TRUE_CONTRADICTION", 2: "MEDIATION_BRIDGE", 3: "CONTEXT_BOUNDARY", 5: "MEASUREMENT_GAP",
                  8: "AUTHOR_STATED_GAP"}
LEGACY_NOVELTY = {"CONFIRMED_NOVEL": "looks_new", "PARTIALLY_ADDRESSED": "partly_done",
                  "ALREADY_SOLVED": "maybe_done", "UNVERIFIED_MISSING_ABSTRACT": "not_checked"}

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def parse_json_text(text: str) -> Dict:
    """Parse a model answer: strips markdown fences and text around the outer JSON object."""
    if isinstance(text, dict):
        return text
    s = _FENCE.sub("", (text or "").strip())
    try:
        return json.loads(s)
    except ValueError:
        start, end = s.find("{"), s.rfind("}")
        if start >= 0 and end > start:
            return json.loads(s[start:end + 1])
        raise


def _get(d, *path, default=None):
    for p in path:
        if not isinstance(d, dict):
            return default
        d = d.get(p)
    return default if d is None else d


def gap_type(card: Dict) -> Optional[str]:
    return _get(card, "title_and_gap_type", "gap_type")


def targets(card: Dict) -> Dict[str, Optional[str]]:
    t = _get(card, "title_and_gap_type", "target_constructs", default={}) or {}
    return {"x": t.get("x"), "y": t.get("y"), "m_or_mod": t.get("m_or_mod")}


def verdict(card: Dict) -> Optional[str]:
    return _get(card, "novelty_audit_summary", "verdict")


def word_count(text) -> int:
    return len(re.findall(r"\w+", str(text or "")))


def shape_problems(card: Dict, writer_only: bool = True) -> List[Tuple[str, str]]:
    """(field path, problem code) for missing fields and values outside the enums. Word
    ranges are not enforced (prose may be Vietnamese or Chinese), only non-empty strings."""
    out: List[Tuple[str, str]] = []
    if not isinstance(card, dict):
        return [("card", "not_an_object")]

    def need_str(path, value):
        if not isinstance(value, str) or not value.strip():
            out.append((path, "empty"))

    def need_enum(path, value, allowed):
        if value not in allowed:
            out.append((path, "bad_enum"))

    f1 = card.get("title_and_gap_type") or {}
    need_str("title_and_gap_type.title", f1.get("title"))
    need_enum("title_and_gap_type.gap_type", f1.get("gap_type"), GAP_TYPES)
    t = f1.get("target_constructs") or {}
    need_str("title_and_gap_type.target_constructs.x", t.get("x"))
    need_str("title_and_gap_type.target_constructs.y", t.get("y"))
    f2 = card.get("specific_gap_statement") or {}
    need_str("specific_gap_statement.core_gap", f2.get("core_gap"))
    need_str("specific_gap_statement.scope_boundary", f2.get("scope_boundary"))
    need_enum("specific_gap_statement.evidence_strength_flag", f2.get("evidence_strength_flag"), EVIDENCE_FLAGS)
    ge = card.get("grounded_evidence")
    if not isinstance(ge, list) or not ge:
        out.append(("grounded_evidence", "empty"))
    else:
        for i, item in enumerate(ge):
            p = f"grounded_evidence[{i}]"
            item = item if isinstance(item, dict) else {}
            need_str(p + ".claim", item.get("claim"))
            if not item.get("evidence_ids"):
                out.append((p + ".evidence_ids", "empty"))
            need_enum(p + ".reported_direction", item.get("reported_direction"), DIRECTIONS)
            need_enum(p + ".reported_effect_type", item.get("reported_effect_type"), EFFECT_TYPES)
    f4 = card.get("theoretical_tension") or {}
    need_str("theoretical_tension.competing_mechanisms", f4.get("competing_mechanisms"))
    need_str("theoretical_tension.why_it_matters", f4.get("why_it_matters"))
    if not isinstance(f4.get("is_pure_context_replication"), bool):
        out.append(("theoretical_tension.is_pure_context_replication", "not_bool"))
    f5 = card.get("actionable_rq_and_hypotheses") or {}
    rqs = f5.get("research_questions")
    if not isinstance(rqs, list) or not (1 <= len(rqs) <= 2):
        out.append(("actionable_rq_and_hypotheses.research_questions", "count_1_to_2"))
    hyps = f5.get("hypotheses")
    if not isinstance(hyps, list) or not (1 <= len(hyps) <= 3):
        out.append(("actionable_rq_and_hypotheses.hypotheses", "count_1_to_3"))
    else:
        for i, h in enumerate(hyps):
            p = f"actionable_rq_and_hypotheses.hypotheses[{i}]"
            h = h if isinstance(h, dict) else {}
            need_str(p + ".statement", h.get("statement"))
            need_enum(p + ".relationship_role", h.get("relationship_role"), ROLES)
            need_enum(p + ".expected_direction", h.get("expected_direction"), EXPECTED_DIRECTIONS)
    f6 = card.get("proposed_study_design") or {}
    need_enum("proposed_study_design.method_type", f6.get("method_type"), METHOD_TYPES)
    for k in ("sample_and_context", "measurement_remedy", "analytical_approach"):
        need_str("proposed_study_design." + k, f6.get(k))
    if writer_only:
        if card.get("novelty_audit_summary") is not None:
            out.append(("novelty_audit_summary", "must_be_null_for_writer"))
    else:
        f7 = card.get("novelty_audit_summary") or {}
        need_enum("novelty_audit_summary.verdict", f7.get("verdict"), VERDICTS)
    return out


def to_export_card(card: Dict, packet: Optional[Dict] = None) -> Dict:
    """v2 card -> the Guidebook 8.2 card of core/md_export.py and eval/score_questions.py
    (title, gap_type 1-8, description, research_question, citations [{citekey, page, quote}],
    novelty_label, related_papers)."""
    ev_index = {e["evidence_id"]: e for e in (packet or {}).get("evidence", [])}
    f2 = card.get("specific_gap_statement") or {}
    f5 = card.get("actionable_rq_and_hypotheses") or {}
    f7 = card.get("novelty_audit_summary") or {}
    citations, seen = [], set()
    for item in card.get("grounded_evidence") or []:
        for eid in item.get("evidence_ids") or []:
            e = ev_index.get(eid)
            if e and eid not in seen:
                seen.add(eid)
                citations.append({"citekey": e["citekey"], "page": e.get("page"), "quote": e.get("quote") or "",
                                  "evidence_id": eid})
    related = [{"title": r.get("title") or r.get("oa_id"), "doi": r.get("doi"), "year": r.get("year"),
                "verdict": {"DIRECT_OVERLAP": "same", "PARTIAL_OVERLAP": "similar"}.get(
                    r.get("relevance_assessment"), "unrelated"),
                "note": r.get("distinction_note")}
               for r in f7.get("checked_openalex_refs") or []]
    rb = f7.get("rubric_breakdown") or {}
    t = targets(card)
    return {"title": _get(card, "title_and_gap_type", "title", default=""),
            "gap_type": LEGACY_TYPE.get(gap_type(card)),
            "gap_type_v2": gap_type(card),
            "x": t["x"], "y": t["y"],
            "description": " ".join(s for s in (f2.get("core_gap"), f2.get("scope_boundary")) if s),
            "research_question": " ".join(f5.get("research_questions") or []),
            "citations": citations,
            "novelty_label": LEGACY_NOVELTY.get(f7.get("verdict"), "not_checked"),
            "novelty": {"search_queries": f7.get("search_queries_used") or [], "n_read": len(related)},
            "related_papers": related,
            "score": rb.get("total_score"), "tier": rb.get("tier")}
