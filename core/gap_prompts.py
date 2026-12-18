"""Gap Card pipeline v2: Evidence Packet -> Writer -> citation gate (-> one repair) -> OpenAlex
Critic -> post-critic gate -> rubric. At most 3 LLM calls per card (1 Writer + at most 1
repair + 1 Critic Stage B). Stage A (query builder) uses the deterministic Python queries of
core.evidence_packer.fallback_queries() unless use_llm_queries=True (then one extra light call,
reported apart).

The LLM and OpenAlex are injected, so tests and the benchmark run without network:
  call_llm(stage, system_prompt, user_prompt, params) -> str | dict
      stage in {"writer", "repair", "query_builder", "critic"}
  search_openalex(queries: List[str]) -> List[OpenAlex work dict]
make_llm_caller() wraps core.llm.ask_json for real use (NOT tested with real APIs yet).
No UI text: results carry codes; ui/classic_tools.py translates (see docs/gap_card_quality.md).
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from core import citation_gate as gate
from core.evidence_packer import evidence_summary, fallback_queries, pack_openalex, writer_view
from core.gap_card_schema import SCHEMA_VERSION, WRITER_FIELDS, parse_json_text, targets
from core.gap_rubric import score_card

ROOT = Path(__file__).resolve().parent.parent
PROMPT_DIR = ROOT / "prompts"
WRITER_FILE = "gap_writer_v2.yaml"
CRITIC_FILE = "openalex_critic_v2.yaml"
OUTPUT_LANGUAGES = {"vi": "Vietnamese", "en": "English", "zh-TW": "Traditional Chinese"}
MAX_LLM_CALLS = 3

LLMFn = Callable[[str, str, str, Dict], object]
SearchFn = Callable[[List[str]], List[Dict]]


# ------------------------------------------------------------------ prompt files
def file_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_prompts(prompt_dir: Optional[Path] = None, writer_file: str = WRITER_FILE,
                 critic_file: str = CRITIC_FILE) -> Dict:
    """Both YAML prompt files + their SHA-256 (prompt_hash, for A/B comparison)."""
    import yaml   # PyYAML comes with langchain-core (requirements.txt)
    d = Path(prompt_dir or PROMPT_DIR)
    wp, cp = d / writer_file, d / critic_file
    writer = yaml.safe_load(wp.read_text(encoding="utf-8"))
    critic = yaml.safe_load(cp.read_text(encoding="utf-8"))
    return {"writer": writer, "critic": critic,
            "version": f"writer {writer['metadata']['version']} / critic {critic['metadata']['version']}",
            "hash": {"writer": file_hash(wp), "critic": file_hash(cp)}}


def render(template: str, **values) -> str:
    """Fill {name} placeholders by plain replacement (JSON braces in the prompt stay)."""
    out = template
    for k, v in values.items():
        out = out.replace("{" + k + "}", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1))
    return out


def language_name(lang: str) -> str:
    return OUTPUT_LANGUAGES.get(lang, lang or "English")


def writer_prompts(prompts: Dict, packet: Dict, lang: str = "en"):
    w = prompts["writer"]
    lang = language_name(lang)
    system = render(w["system_prompt"], output_language=lang)
    user = render(w["user_prompt_template"], output_language=lang,
                  candidate_gap_type=str(packet.get("candidate_gap_type") or "NONE"),
                  allowed_citekeys_json=json.dumps(packet["allowed_citekeys"], ensure_ascii=False),
                  mediation_triads_json=packet["mediation_triads"],
                  evidence_packet_json=writer_view(packet))
    return system, user


def repair_prompts(prompts: Dict, packet: Dict, previous, violations: Sequence[Dict], lang: str = "en"):
    w = prompts["writer"]
    system = render(w["system_prompt"], output_language=language_name(lang))
    prev = previous if isinstance(previous, str) else json.dumps(previous, ensure_ascii=False, indent=1)
    user = render(w["repair_prompt_template"],
                  allowed_citekeys_json=json.dumps(packet["allowed_citekeys"], ensure_ascii=False),
                  gate_violations_json=gate.repair_feedback(violations), previous_draft_json=prev)
    return system, user


def query_prompts(prompts: Dict, packet: Dict, card: Dict, year: Optional[int] = None):
    q = prompts["critic"]["query_builder"]
    user = render(q["user_prompt_template"], current_year=str(year or datetime.now().year),
                  construct_synonyms_json=packet.get("construct_synonyms") or {},
                  draft_gap_card_json={k: card.get(k) for k in WRITER_FIELDS})
    return q["system_prompt"], user


def critic_prompts(prompts: Dict, packet: Dict, card: Dict, oa_refs: Sequence[Dict], queries: Sequence[str],
                   lang: str = "en"):
    c = prompts["critic"]["novelty_auditor_and_scorer"]
    lang = language_name(lang)
    oa_view = [{k: r.get(k) for k in ("oa_id", "doi", "year", "title", "abstract", "abstract_status")}
               for r in oa_refs]
    user = render(c["user_prompt_template"], output_language=lang, search_queries_json=list(queries),
                  draft_gap_card_json={k: card.get(k) for k in WRITER_FIELDS},
                  evidence_summary_json=evidence_summary(packet), openalex_results_json=oa_view)
    return render(c["system_prompt"], output_language=lang), user


# ------------------------------------------------------------------ pipeline
def _parse(answer):
    try:
        return parse_json_text(answer) if not isinstance(answer, dict) else answer
    except (ValueError, TypeError):
        return None


def run_gap_card(packet: Dict, call_llm: LLMFn, search_openalex: Optional[SearchFn] = None,
                 oa_works: Optional[Sequence[Dict]] = None, lang: str = "en", use_llm_queries: bool = False,
                 prompts: Optional[Dict] = None, year: Optional[int] = None) -> Dict:
    """Run one Gap Card. Returns {status, envelope, card, rubric, gate, llm_calls, queries, oa_refs}.
    status: OK | AUTO_FAIL. An AUTO_FAIL stops before the Critic (no OpenAlex, no Critic call)."""
    prompts = prompts or load_prompts()
    wparams = prompts["writer"]["metadata"]["recommended_params"]
    cparams = prompts["critic"]["metadata"]["recommended_params"]
    banned = prompts["writer"].get("banned_cliche_phrases") or gate.DEFAULT_BANNED
    calls: List[str] = []
    light_calls: List[str] = []

    def ask(stage, system, user, params):
        if stage != "query_builder":
            if len(calls) >= MAX_LLM_CALLS:
                raise RuntimeError("llm_budget_exceeded")
            calls.append(stage)
        else:
            light_calls.append(stage)
        return call_llm(stage, system, user, params)

    raw = ask("writer", *writer_prompts(prompts, packet, lang), wparams)
    draft = _parse(raw)
    first = gate.pre_critic(draft, packet, banned)
    final_violations, repaired = first, False
    if gate.needs_repair(first):
        raw2 = ask("repair", *repair_prompts(prompts, packet, raw if draft is None else draft, first, lang), wparams)
        draft2 = _parse(raw2)
        final_violations = gate.pre_critic(draft2, packet, banned)
        draft, repaired = draft2, True
    auto_fail = repaired and gate.is_auto_fail(final_violations) or draft is None
    gate_log = {"first_pass": first, "after_repair": final_violations if repaired else None, "post_critic": []}
    card = dict(draft or {})
    card["novelty_audit_summary"] = None

    queries: List[str] = []
    oa_refs: List[Dict] = []
    post: List[Dict] = []
    if not auto_fail:
        if use_llm_queries:
            qa = _parse(ask("query_builder", *query_prompts(prompts, packet, card, year), cparams)) or {}
            queries = [q for q in qa.get("search_queries_used") or [] if isinstance(q, str) and q.strip()][:3]
        if len(queries) < 2:
            queries = fallback_queries(packet, card)
        works = list(oa_works) if oa_works is not None else (search_openalex(queries) if search_openalex else [])
        oa_refs = pack_openalex(works)
        audit = _parse(ask("critic", *critic_prompts(prompts, packet, card, oa_refs, queries, lang), cparams)) or {}
        summary, post = gate.post_critic(audit, packet, oa_refs)
        summary["search_queries_used"] = summary.get("search_queries_used") or queries
        card["novelty_audit_summary"] = summary
        gate_log["post_critic"] = post

    rubric = score_card(card, packet, oa_refs, final_violations, post, auto_fail=auto_fail)
    if card.get("novelty_audit_summary"):
        card["novelty_audit_summary"]["rubric_breakdown"] = dict(
            card["novelty_audit_summary"].get("rubric_breakdown") or {},
            **{k: rubric[k] for k in ("grounding_25", "novelty_25", "theoretical_20", "actionability_15",
                                      "evidence_strength_15", "total_score", "tier", "applied_caps_or_penalties")})
    envelope = {"card_id": "gc_" + hashlib.sha256((packet["packet_id"] + json.dumps(card, sort_keys=True, default=str)
                                                   + json.dumps(prompts["hash"], sort_keys=True)).encode()).hexdigest()[:16],
                "packet_id": packet["packet_id"], "schema_version": SCHEMA_VERSION,
                "prompt_version": prompts["version"], "prompt_hash": prompts["hash"],
                "allowed_citekeys": list(packet["allowed_citekeys"]),
                "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "output_language": language_name(lang)}
    return {"status": "AUTO_FAIL" if auto_fail else "OK", "envelope": envelope, "card": card, "rubric": rubric,
            "gate": gate_log, "repaired": repaired, "llm_calls": calls, "light_calls": light_calls,
            "queries": queries, "oa_refs": oa_refs, "targets": targets(card)}


# ------------------------------------------------------------------ real LLM (not tested with real APIs)
def make_llm_caller(openrouter_models: Optional[List[str]] = None, gemini_models: Optional[List[str]] = None,
                    on_status=None) -> LLMFn:
    """call_llm over core.llm.ask_json (OpenRouter :free -> Gemini). The answer is validated by a
    loose Pydantic model and then checked by the citation gate."""
    from pydantic import BaseModel, ConfigDict

    class LooseJSON(BaseModel):
        model_config = ConfigDict(extra="allow")

    from core import llm

    def call(stage, system, user, params):
        kwargs = {"on_status": on_status} if on_status else {}
        answer, _provider, _model = llm.ask_json(system + "\n\n" + user, LooseJSON, openrouter_models,
                                                 gemini_models, **kwargs)
        return answer.model_dump()
    return call
