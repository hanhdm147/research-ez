"""100-point Gap Card rubric and A / B / C tiers. Pure Python, no LLM, no UI text.

Pillar                  Points  Who scores it
grounding_25              25    Python (citation gate result + coverage of the packet)
novelty_25                25    Critic, clamped by Python to the band of its verdict
theoretical_20            20    Critic, clamped by Python
actionability_15          15    Critic, minus Python penalties (CG-05, CG-06, schema)
evidence_strength_15      15    Python (papers, contexts, review state, weak statistics)

CG-07 caps (applied whatever the Critic proposes, each recorded in applied_caps_or_penalties):
  CG-07.1  one paper only            evidence_strength <= 6, flag PRELIMINARY_SINGLE_SOURCE,
                                     tier at most B
  CG-07.2  verdict ALREADY_SOLVED    novelty <= 5, tier locked to C
  CG-07.3  pure context replication  theoretical <= 8 (writer flag OR critic override)
  CG-07.4  OpenAlex returned works   novelty <= 15 when the Critic checked none of them
           but no [OA#] was checked
  CG-07.5  pure replication that     tier C (a replication-only gap already partly covered
           OpenAlex partly covers    adds little)
AUTO_FAIL (CG-01/02/03/04 still broken after the single repair): every pillar 0, tier C.
Tiers: A >= 80, B 65-79, C < 65. A locked tier also caps total_score (C -> 64, B -> 79).
"""

from typing import Dict, Iterable, List, Sequence

VERDICT_BANDS = {"CONFIRMED_NOVEL": (20, 25), "PARTIALLY_ADDRESSED": (12, 19),
                 "UNVERIFIED_MISSING_ABSTRACT": (10, 15), "ALREADY_SOLVED": (0, 5)}
MAX = {"grounding_25": 25, "novelty_25": 25, "theoretical_20": 20, "actionability_15": 15,
       "evidence_strength_15": 15}
TIER_A, TIER_B = 80, 65
PAPER_POINTS = {0: 0, 1: 5, 2: 8, 3: 10}   # 4 or more papers: 12
SINGLE_SOURCE_CAP = 6
PURE_REPLICATION_CAP = 8
UNCHECKED_OA_CAP = 15
CG06_PENALTY, CG06_CAP = 5, 10
CG05_PENALTY = 4
SCHEMA_PENALTY = 3


def _clamp(v, lo, hi) -> int:
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        v = lo
    return max(lo, min(hi, v))


def tier_of(total: int) -> str:
    return "A" if total >= TIER_A else ("B" if total >= TIER_B else "C")


def grounding_score(card: Dict, packet: Dict, applied: List[str]) -> int:
    score = 25
    index = {e["evidence_id"]: e for e in packet["evidence"]}
    cited = [index[i] for item in card.get("grounded_evidence") or [] for i in (item or {}).get("evidence_ids") or []
             if i in index]
    cited_papers = {e["citekey"] for e in cited}
    if packet["allowed_citekeys"] and len(cited_papers) < 0.5 * len(packet["allowed_citekeys"]):
        score -= 5
        applied.append("GROUNDING_LOW_COVERAGE:-5")
    tx, ty = packet["target"]["x"], packet["target"]["y"]
    main = [e for e in packet["evidence"] if (e["x_construct"], e["y_construct"]) == (tx, ty)
            and e["effect_type"] in ("DIRECT", "TOTAL", "UNSPECIFIED")]
    sides = {e["direction"] for e in main} & {"POSITIVE", "NEGATIVE"}
    cited_sides = {e["direction"] for e in cited if e in main} & {"POSITIVE", "NEGATIVE"}
    if len(sides) == 2 and len(cited_sides) < 2:
        score -= 5
        applied.append("GROUNDING_ONE_SIDED:-5")
    return max(0, score)


def evidence_strength(packet: Dict, applied: List[str]) -> int:
    st, fl = packet["stats"], packet["flags"]
    score = PAPER_POINTS.get(st["n_papers"], 12)
    if st["n_contexts"] >= 2:
        score += 2
    if st["n_papers"] and st["reviewed_share"] >= 1.0:
        score += 1
    if fl.get("has_marginal_or_small_sample"):
        score -= 2
        applied.append("EVIDENCE_WEAK_STATISTICS:-2")
    score = _clamp(score, 0, 15)
    if fl.get("single_source") and score > SINGLE_SOURCE_CAP:
        score = SINGLE_SOURCE_CAP
        applied.append("CG-07.1:evidence_strength<=6")
    return score


def score_card(card: Dict, packet: Dict, oa_refs: Sequence[Dict] = (), pre_violations: Iterable[Dict] = (),
               post_violations: Iterable[Dict] = (), auto_fail: bool = False) -> Dict:
    """Full rubric_breakdown. `card` holds the Critic's cleaned novelty_audit_summary (with
    critic_flags) from core.citation_gate.post_critic(); `pre_violations` are those left after
    the repair round."""
    applied: List[str] = []
    pre = list(pre_violations)
    post = list(post_violations)
    f7 = card.get("novelty_audit_summary") or {}
    crit = f7.get("rubric_breakdown") or {}
    flags = f7.get("critic_flags") or {}
    verdict = f7.get("verdict")
    out = {"critic_proposed": {k: crit.get(k) for k in ("novelty_25", "theoretical_20", "actionability_15")},
           "scoring_rationale": crit.get("scoring_rationale")}

    if auto_fail:
        applied.append("AUTO_FAIL")
        out.update({k: 0 for k in MAX}, total_score=0, tier="C", applied_caps_or_penalties=applied,
                   auto_fail=True, evidence_strength_flag=None)
        return out

    grounding = grounding_score(card, packet, applied)
    strength = evidence_strength(packet, applied)

    # novelty
    if not verdict:
        novelty = 0
        applied.append("NOT_AUDITED:novelty=0")
    else:
        lo, hi = VERDICT_BANDS[verdict]
        proposed = crit.get("novelty_25")
        novelty = _clamp(proposed if proposed is not None else (lo + hi) / 2, lo, hi)
        if proposed is not None and novelty != _clamp(proposed, 0, 25):
            applied.append(f"NOVELTY_CLAMPED_TO_VERDICT_BAND:{lo}-{hi}")
        if verdict == "ALREADY_SOLVED":
            applied.append("CG-07.2:novelty<=5,tier=C")
        if oa_refs and not f7.get("checked_openalex_refs") and novelty > UNCHECKED_OA_CAP:
            novelty = UNCHECKED_OA_CAP
            applied.append("CG-07.4:novelty<=15")
        if verdict != "CONFIRMED_NOVEL" and not (f7.get("refinement_advice") or "").strip() and novelty > lo:
            novelty = lo
            applied.append("REFINEMENT_ADVICE_MISSING:novelty=band_min")

    # theoretical
    theoretical = _clamp(crit.get("theoretical_20"), 0, 20)
    pure = bool((card.get("theoretical_tension") or {}).get("is_pure_context_replication")) \
        or bool(flags.get("override_pure_context_replication"))
    if pure and theoretical > PURE_REPLICATION_CAP:
        theoretical = PURE_REPLICATION_CAP
        applied.append("CG-07.3:theoretical<=8")

    # actionability
    actionability = _clamp(crit.get("actionability_15"), 0, 15)
    rules_left = {v["rule"] for v in pre}
    if any(v["rule"] == "CG-06" for v in pre):
        actionability = min(max(0, actionability - CG06_PENALTY), CG06_CAP)
        applied.append("CG-06:METHOD_REPEATS_LIMITATION:-5")
    if "CG-05" in rules_left:
        actionability = max(0, actionability - CG05_PENALTY)
        applied.append("CG-05:-4")
    if "SCHEMA" in rules_left:
        actionability = max(0, actionability - SCHEMA_PENALTY)
        applied.append("SCHEMA_INCOMPLETE:-3")

    flag = (card.get("specific_gap_statement") or {}).get("evidence_strength_flag")
    if packet["flags"].get("single_source") and flag != "PRELIMINARY_SINGLE_SOURCE":
        applied.append("CG-07.1:flag_forced_PRELIMINARY_SINGLE_SOURCE")
        flag = "PRELIMINARY_SINGLE_SOURCE"

    total = grounding + novelty + theoretical + actionability + strength
    tier = tier_of(total)
    if verdict == "ALREADY_SOLVED":
        tier = "C"
    if pure and verdict in ("PARTIALLY_ADDRESSED", "ALREADY_SOLVED", "UNVERIFIED_MISSING_ABSTRACT"):
        if tier != "C":
            applied.append("CG-07.5:pure_replication_partly_covered:tier=C")
        tier = "C"
    if packet["flags"].get("single_source") and tier == "A":
        tier = "B"
        applied.append("CG-07.1:tier<=B")
    # a locked tier also bounds the displayed total, so total and tier never disagree
    cap = {"B": TIER_A - 1, "C": TIER_B - 1}.get(tier)
    if cap is not None and total > cap:
        applied.append(f"TOTAL_CAPPED_BY_TIER_LOCK:{total}->{cap}")
        total = cap
    out.update({"grounding_25": grounding, "novelty_25": novelty, "theoretical_20": theoretical,
                "actionability_15": actionability, "evidence_strength_15": strength, "total_score": total,
                "tier": tier, "applied_caps_or_penalties": applied, "auto_fail": False,
                "evidence_strength_flag": flag, "pure_context_replication": pure,
                "post_critic_issues": [v["code"] for v in post]})
    return out


def rank_cards(results: Sequence[Dict]) -> List[Dict]:
    """Display order: tier A, B, C; inside a tier, higher total first. ALREADY_SOLVED and
    AUTO_FAIL cards stay visible at the end (never dropped silently)."""
    order = {"A": 0, "B": 1, "C": 2}

    def key(r):
        rb = r.get("rubric") or {}
        return (order.get(rb.get("tier"), 3), bool(rb.get("auto_fail")), -(rb.get("total_score") or 0))
    return sorted(results, key=key)

