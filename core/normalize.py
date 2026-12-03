"""Step 3 (v2): map raw variable names to standard constructs.

Only APPROVED relationships are used. One variable = one (raw name, measure) pair, so the same
name measured in two ways stays two rows ("jingle"); several names can share one construct
("jangle"). Each variable also gets a polarity: +1 if more of the variable means more of the
construct, -1 if it means less (e.g. picking time -> Service Efficiency: -1). Step 5 uses the
polarity to turn result signs the right way.

The AI only suggests: rows are saved as 'suggested' and become official when the user ticks
them ('confirmed'). Variables already in the table are never sent again, so asking twice
only costs a call for the new ones.
"""

import re
from typing import Callable, Dict, List, Optional, Tuple

from core.llm import ask_json
from core.roles import cross_theory_partner, native_construct, split_outcome
from core.schema import ConstructSuggestionList, FamilySuggestionList

BATCH_SIZE = 40          # variables per AI call
QUOTE_CHARS = 160        # context sent per variable
FAMILY_BATCH = 80        # constructs per AI call when grouping the dictionary into families
INTERACTION_RE = re.compile(r"\s+[x×*]\s+|\s*×\s*")


def norm_text(text: Optional[str]) -> str:
    return " ".join((text or "").lower().split())


def var_key(name: str, measure: Optional[str]) -> str:
    """Identity of a variable: name and measure, case and spaces ignored."""
    return f"{norm_text(name)}|{norm_text(measure)}"


def split_moderator(text: str) -> List[Tuple[str, str]]:
    """'Experience x Lower Skilled (batches x skill)' -> [('Experience', 'batches x skill'),
    ('Lower Skilled', 'batches x skill')]. The measure is what is in the first brackets."""
    text = (text or "").strip()
    if not text:
        return []
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", text)
    name, measure = (m.group(1), m.group(2)) if m else (text, "")
    parts = [p.strip() for p in re.split(r"\s+[x×*]\s+|\s*×\s*", name) if p.strip()]
    return [(p, measure.strip()) for p in parts] or [(name, measure.strip())]


def split_interaction(name: Optional[str]) -> List[str]:
    """'Treatment × Experience' -> ['Treatment', 'Experience']; a plain name -> [name].
    Papers often report a moderation as the interaction term X × Z in the IV column."""
    name = (name or "").strip()
    parts = [p.strip() for p in INTERACTION_RE.split(name) if p.strip()]
    return parts if len(parts) > 1 else ([name] if name else [])


def collect_variables(relationships: List[Dict]) -> List[Dict]:
    """Distinct variables used in the given (approved) relationships, with context:
    {var_key, raw_name, measure, roles, papers, n_rels, example}."""
    found: Dict[str, Dict] = {}

    def add(name, measure, role, rel):
        name = (name or "").strip()
        if not name:
            return
        k = var_key(name, measure)
        v = found.setdefault(k, {"var_key": k, "raw_name": name, "measure": (measure or "").strip(),
                                 "roles": set(), "papers": set(), "n_rels": 0,
                                 "example": (rel.get("quote") or "")[:QUOTE_CHARS]})
        v["roles"].add(role)
        v["papers"].add(rel.get("citekey") or "")
        v["n_rels"] += 1

    plain_names = {norm_text(r.get(k)) for r in relationships for k in ("iv", "dv")
                   if len(split_interaction(r.get(k))) == 1}
    for r in relationships:
        iv_parts = split_interaction(r.get("iv"))
        if len(iv_parts) > 1:
            # interaction term X × Z: X is the IV, Z the moderator (also in the moderator column
            # most of the time). X needs no new row when the same name is used alone elsewhere.
            if norm_text(iv_parts[0]) not in plain_names:
                add(iv_parts[0], "", "IV", r)
            for part in iv_parts[1:]:
                if norm_text(part) not in plain_names and not r.get("moderator"):
                    add(part, "", "moderator", r)
        else:
            add(r.get("iv"), r.get("iv_measure"), "IV", r)
        add(r.get("dv"), r.get("dv_measure"), "DV", r)
        if r.get("mediator"):
            add(r.get("mediator"), "", "mediator", r)
        for name, measure in split_moderator(r.get("moderator") or ""):
            add(name, measure, "moderator", r)
    out = []
    for v in found.values():
        v["roles"] = ", ".join(sorted(v["roles"]))
        v["papers"] = ", ".join(sorted(p for p in v["papers"] if p))
        out.append(v)
    out.sort(key=lambda v: (v["raw_name"].lower(), v["measure"].lower()))
    return out


def build_prompt(batch: List[Dict], dictionary: List[Dict]) -> str:
    dict_lines = "\n".join(f"- {c['name']}: {c.get('definition') or ''}".rstrip(": ") for c in dictionary) or "(empty)"
    var_lines = "\n".join(
        f'{i}. name="{v["raw_name"]}" | measure="{v["measure"] or "-"}" | role={v["roles"]} | '
        f'context="{v["example"]}"' for i, v in enumerate(batch))
    return f"""You normalize variable names from business and management research papers.

For each numbered variable, give the standard CONSTRUCT it measures.

Rules:
1. Reuse a construct from the dictionary whenever it fits; then is_new = false.
2. Otherwise propose a new construct: short (1-4 words), general, English, Title Case,
   and give a one-sentence definition; is_new = true.
3. Different names for the same concept get the same construct (e.g. "FO" and
   "Foreign Ownership"). A measure is NOT a construct: ROA, ROE and Tobin's Q all belong to
   "Firm Performance".
4. Do not merge different concepts just because they share a word.
5. polarity = +1 if a higher value of the variable means MORE of the construct, -1 if it means
   LESS (e.g. "batch picking time" -> "Service Efficiency" is -1; "refund rate" -> "Service
   Quality" is -1). Use -1 only when the direction is really reversed.
6. A treatment or group indicator (e.g. "access to the technology (1 = treatment)") belongs to
   the construct of what is given or compared, with polarity +1.
7. Keep the KIND of an outcome: use intention, purchase intention, recommendation / word-of-mouth
   intention, continuance intention, revisit intention and actual use behavior are DIFFERENT
   constructs; never put them all under "Behavioral Intention".
8. Keep theory-specific constructs apart: Effort Expectancy (UTAUT) is not Perceived Ease of Use
   (TAM), Performance Expectancy is not Perceived Usefulness, Social Influence is not Subjective
   Norm. Use the name of the theory the paper uses; a family can link them later.
9. Answer for EVERY number, using var_id exactly as given.

Dictionary of existing constructs:
{dict_lines}

Variables:
{var_lines}

Answer as JSON: {{"items": [{{"var_id": 0, "construct_name": "...", "polarity": 1, "is_new": false, "definition": ""}}, ...]}}
"""


def suggest_constructs(variables: List[Dict], dictionary: List[Dict],
                       openrouter_models: Optional[List[str]] = None,
                       gemini_models: Optional[List[str]] = None,
                       on_status: Callable[[str, dict], None] = lambda c, p: None,
                       ask=ask_json) -> Tuple[List[Dict], List[str]]:
    """Ask the AI for the given variables, BATCH_SIZE per call. Returns (rows ready for
    db.save_variables with status 'suggested', list of 'provider · model' used).
    Missing or broken answers for a variable are simply left out (it stays without suggestion)."""
    rows, used = [], []
    known = {c["name"].lower(): c["name"] for c in dictionary}
    for start in range(0, len(variables), BATCH_SIZE):
        batch = variables[start:start + BATCH_SIZE]
        on_status("norm_batch", {"done": start, "total": len(variables)})
        answer, provider, model = ask(build_prompt(batch, dictionary), ConstructSuggestionList,
                                      openrouter_models=openrouter_models, gemini_models=gemini_models,
                                      on_status=on_status)
        used.append(f"{provider} · {model}")
        for item in answer.items:
            if not (0 <= item.var_id < len(batch)) or not item.construct_name.strip():
                continue
            v = batch[item.var_id]
            name = item.construct_name.strip()
            name = native_construct(v["raw_name"], name)   # FB-12: no silent cross-theory merge
            name = split_outcome(v["raw_name"], name)       # FB-12: keep the kind of intention
            name = known.get(name.lower(), name)  # same spelling as the dictionary
            rows.append({"var_key": v["var_key"], "raw_name": v["raw_name"], "measure": v["measure"],
                         "construct": name, "polarity": -1 if item.polarity < 0 else 1,
                         "status": "suggested", "source": "ai",
                         "ai_definition": (item.definition or "").strip()})
    return rows, used


# ------------------------------------------------------------ step 3c: families of constructs
def build_family_prompt(batch: List[Dict], all_names: List[str], families: List[Dict]) -> str:
    fam_lines = "\n".join(f"- {f['name']}: {f.get('definition') or ''}".rstrip(": ") for f in families) or "(none yet)"
    con_lines = "\n".join(
        f'{i}. name="{c["name"]}" | definition="{c.get("definition") or "-"}" | '
        f'example variables="{c.get("examples") or "-"}"' for i, c in enumerate(batch))
    others = ", ".join(f'"{n}"' for n in all_names)
    return f"""You organize the construct dictionary of a literature review in business and management research.
The researcher wants a SMALL map: constructs that belong together must be grouped, so that
results from different papers can be compared.

For each numbered construct give:
- merge_into: the name of ANOTHER construct from the full list below that means exactly the same
  thing, in the same direction (e.g. "Willingness State" and "Willingness to Delegate"). Leave it
  empty when unsure. Never merge opposite directions (use the family polarity for those).
  Never merge constructs of different theories (Effort Expectancy / Perceived Ease of Use,
  Performance Expectancy / Perceived Usefulness): give them the same family instead. Never merge
  different kinds of outcome (use / purchase / recommendation intention).
- family: the broader concept (higher-order construct) it belongs to, 1-3 words, English,
  Title Case, as a researcher would name a block of a research model (e.g. "Work Efficiency",
  "Service Quality", "Worker Experience", "AI Adoption", "Task Characteristics",
  "Environmental Conditions"). Reuse a family from the existing list whenever it fits.
  Aim for few families: about one family for every 3-6 constructs, and never one family per
  construct unless it really stands alone.
- family_polarity: +1 if MORE of the construct means MORE of the family, -1 if it means LESS
  (e.g. "Picking Time" -> "Work Efficiency" is -1; "Refund Rate" -> "Service Quality" is -1).
- family_definition: one short sentence defining the family (needed for new families).
Answer for EVERY number, using construct_id exactly as given.

Existing families:
{fam_lines}

Full list of construct names (for merge_into): {others}

Constructs to place:
{con_lines}

Answer as JSON: {{"items": [{{"construct_id": 0, "merge_into": "", "family": "...", "family_polarity": 1, "family_definition": "..."}}, ...]}}
"""


def resolve_merges(merges: Dict[str, str]) -> Dict[str, str]:
    """Follow chains (A -> B, B -> C gives A -> C); drop self-merges and cycles.
    Keys and values are construct names; comparison ignores case."""
    lower = {k.lower(): v for k, v in merges.items() if v and v.lower() != k.lower()}
    out = {}
    for k, v in merges.items():
        if not v or v.lower() == k.lower():
            continue
        seen, target = {k.lower()}, v
        while target.lower() in lower and target.lower() not in seen:
            seen.add(target.lower())
            target = lower[target.lower()]
        if target.lower() in seen:   # cycle
            continue
        out[k] = target
    return out


def suggest_families(constructs: List[Dict], families: List[Dict],
                     openrouter_models: Optional[List[str]] = None,
                     gemini_models: Optional[List[str]] = None,
                     on_status: Callable[[str, dict], None] = lambda c, p: None,
                     ask=ask_json) -> Tuple[List[Dict], List[str]]:
    """Ask the AI to group constructs into families (and point out synonyms), FAMILY_BATCH per
    call. constructs: rows of db.list_constructs(). Returns (rows for db.save_construct_families
    with family_status 'suggested', list of 'provider · model' used)."""
    names = [c["name"] for c in constructs]
    by_lower = {n.lower(): n for n in names}
    fams = [dict(f) for f in families]
    known_fam = {f["name"].lower(): f["name"] for f in fams}
    rows, used = [], []
    for start in range(0, len(constructs), FAMILY_BATCH):
        batch = constructs[start:start + FAMILY_BATCH]
        on_status("fam_batch", {"done": start, "total": len(constructs)})
        answer, provider, model = ask(build_family_prompt(batch, names, fams), FamilySuggestionList,
                                      openrouter_models=openrouter_models, gemini_models=gemini_models,
                                      on_status=on_status)
        used.append(f"{provider} · {model}")
        for item in answer.items:
            if not (0 <= item.construct_id < len(batch)) or not item.family.strip():
                continue
            c = batch[item.construct_id]
            fam = known_fam.get(item.family.strip().lower(), item.family.strip())
            if fam.lower() not in known_fam:   # later batches reuse the families found so far
                known_fam[fam.lower()] = fam
                fams.append({"name": fam, "definition": (item.family_definition or "").strip()})
            merge = by_lower.get((item.merge_into or "").strip().lower())
            if merge and cross_theory_partner(c["name"], merge):
                merge = None   # FB-12: a cross-theory alias is linked by the family, never merged
            rows.append({"name": c["name"], "family": fam, "family_polarity": -1 if item.family_polarity < 0 else 1,
                         "family_status": "suggested", "family_source": "ai",
                         "merge_into": merge if merge and merge.lower() != c["name"].lower() else None,
                         "family_definition": (item.family_definition or "").strip()})
    chains = resolve_merges({r["name"]: r["merge_into"] for r in rows if r["merge_into"]})
    for r in rows:
        r["merge_into"] = chains.get(r["name"])
    return rows, used
