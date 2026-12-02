"""Schema check for the stratified answer keys in eval/answer_keys/<citekey>.yaml (or .json).

Format "1.0" (see eval/answer_keys/README.md) has four fixed blocks:
  paper_metadata       citekey, paper_type, sub_method, has_appendix, appendix_start_page,
                       table_density, include_controls_policy, annotator_notes, last_verified_at
  construct_aliases    {canonical name: {accepted_aliases: [...], forbidden_confusions: [...]}}
  expected_relations   one entry per gold relationship (gold_id is the stable key for paired tests)
  perturbation_slices  page slices of the same PDF with the gold_ids each slice should still give

The run is blocked (errors) before any scoring when a required field is missing or has a value
outside its allowed list; warnings point at things that are allowed but look suspicious.
Every message starts with the gold_id or block name and names the field, so it is easy to fix.

    python eval/schema_validator.py                    # check every key in eval/answer_keys/
    python eval/schema_validator.py path/to/key.yaml   # check one file
"""

import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

SCHEMA_VERSIONS = {"1.0"}
PAPER_TYPES = {"survey_sem", "experiment", "archival_econometric", "qualitative", "other"}
TABLE_DENSITY = {"LOW", "MEDIUM", "HIGH"}
ROLES = {"DIRECT", "MAIN_EFFECT", "PLANNED_CONTRAST", "TOTAL", "MEDIATION", "MODERATION"}
EFFECT_TYPES = {"DIRECT", "INDIRECT", "TOTAL", "UNSPECIFIED"}
DIRECTIONS = {"POSITIVE", "NEGATIVE", "NON_SIGNIFICANT", "NONLINEAR"}
SECTIONS = {"MAIN", "APPENDIX"}
TIERS = {"CORE_HYPOTHESIS", "ROBUSTNESS_APPENDIX", "SECONDARY_PATH"}
PRIORITIES = {"core", "optional"}
CONTRAST_TYPES = {"MAIN_EFFECT", "INTERACTION_2WAY", "INTERACTION_3WAY", "PLANNED_CONTRAST", "MEDIATION_PROCESS"}
P_BANDS = {"lt_0.001", "lt_0.01", "lt_0.05", "lt_0.10", "ns"}
KNOWN_SLICES = {"long_table_only", "appendix_only", "noise_padded"}
METADATA_REQUIRED = ("citekey", "paper_type", "has_appendix", "table_density")
RELATION_REQUIRED = ("gold_id", "x_canonical", "y_canonical", "effect_type", "direction", "source_section",
                     "page_numbers", "importance_tier")
BRANCH_REQUIRED = {
    "survey_sem": ("hypothesis_label", "stat_anchor"),
    "experiment": ("study_number", "manipulation_x", "baseline_condition", "contrast_type", "stat_anchor"),
}
SIGNIFICANT_BANDS = {"lt_0.001", "lt_0.01", "lt_0.05"}


def _empty(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v)


def _norm(s) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", str(s or "").lower()).split())


def _enum(errors: List[str], where: str, field: str, value, allowed: set, upper: bool = True) -> None:
    v = value.upper() if (upper and isinstance(value, str)) else value
    if v not in allowed:
        errors.append(f"{where}: {field} = {value!r} (allowed: {', '.join(sorted(allowed))})")


def validate_stratified(data: dict) -> Tuple[List[str], List[str]]:
    """(errors, warnings) for one stratified answer key (already parsed into a dict)."""
    errors: List[str] = []
    warnings: List[str] = []
    if not isinstance(data, dict):
        return ["file is not a mapping (expected the 4 blocks at the top level)"], []
    if str(data.get("schema_version")) not in SCHEMA_VERSIONS:
        errors.append(f"schema_version = {data.get('schema_version')!r} (allowed: {', '.join(sorted(SCHEMA_VERSIONS))})")

    # ---------------------------------------------------------------- paper_metadata
    meta = data.get("paper_metadata")
    if not isinstance(meta, dict):
        errors.append("paper_metadata: block missing")
        meta = {}
    for f in METADATA_REQUIRED:
        if f not in meta or (f != "has_appendix" and _empty(meta.get(f))):
            errors.append(f"paper_metadata: missing '{f}'")
    paper_type = meta.get("paper_type")
    if paper_type is not None:
        _enum(errors, "paper_metadata", "paper_type", paper_type, PAPER_TYPES, upper=False)
    if meta.get("table_density") is not None:
        _enum(errors, "paper_metadata", "table_density", meta["table_density"], TABLE_DENSITY)
    if "has_appendix" in meta and not isinstance(meta["has_appendix"], bool):
        errors.append("paper_metadata: has_appendix must be true or false")
    if "include_controls_policy" in meta and not isinstance(meta["include_controls_policy"], bool):
        errors.append("paper_metadata: include_controls_policy must be true or false")
    asp = meta.get("appendix_start_page")
    if asp is not None and (not isinstance(asp, int) or asp < 1):
        errors.append("paper_metadata: appendix_start_page must be a PDF page number (integer >= 1)")
    if meta.get("has_appendix") is True and asp is None:
        warnings.append("paper_metadata: has_appendix is true but appendix_start_page is empty")
    if meta.get("has_appendix") is False and asp is not None:
        warnings.append("paper_metadata: appendix_start_page is set but has_appendix is false")

    # ---------------------------------------------------------------- construct_aliases
    aliases = data.get("construct_aliases") or {}
    if not isinstance(aliases, dict):
        errors.append("construct_aliases: must be a mapping {canonical name: {accepted_aliases, forbidden_confusions}}")
        aliases = {}
    for name, entry in aliases.items():
        where = f"construct_aliases[{name}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: must have accepted_aliases and forbidden_confusions lists")
            continue
        acc = entry.get("accepted_aliases") or []
        forb = entry.get("forbidden_confusions") or []
        for f, v in (("accepted_aliases", acc), ("forbidden_confusions", forb)):
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                errors.append(f"{where}: {f} must be a list of strings")
        if isinstance(acc, list) and isinstance(forb, list):
            both = {_norm(a) for a in acc} & {_norm(f) for f in forb}
            if both:
                errors.append(f"{where}: in both accepted_aliases and forbidden_confusions: {', '.join(sorted(both))}")
            if _norm(name) in {_norm(f) for f in forb}:
                errors.append(f"{where}: the canonical name itself is listed as a forbidden confusion")

    # ---------------------------------------------------------------- expected_relations
    rels = data.get("expected_relations")
    if not isinstance(rels, list) or not rels:
        errors.append("expected_relations: missing or empty list")
        rels = []
    seen = set()
    for i, r in enumerate(rels, start=1):
        if not isinstance(r, dict):
            errors.append(f"expected_relations[{i}]: must be a mapping")
            continue
        gid = r.get("gold_id") or f"expected_relations[{i}]"
        for f in RELATION_REQUIRED:
            if _empty(r.get(f)):
                errors.append(f"{gid}: missing '{f}'")
        if r.get("gold_id"):
            if r["gold_id"] in seen:
                errors.append(f"{gid}: duplicate gold_id (gold_id must be unique: it is the key for paired tests)")
            seen.add(r["gold_id"])
        if r.get("effect_type") is not None:
            _enum(errors, gid, "effect_type", r["effect_type"], EFFECT_TYPES)
        if r.get("direction") is not None:
            _enum(errors, gid, "direction", r["direction"], DIRECTIONS)
        if r.get("source_section") is not None:
            _enum(errors, gid, "source_section", r["source_section"], SECTIONS)
        if r.get("importance_tier") is not None:
            _enum(errors, gid, "importance_tier", r["importance_tier"], TIERS)
        if r.get("relationship_role") is not None:
            _enum(errors, gid, "relationship_role", r["relationship_role"], ROLES)
        if r.get("priority") is not None:
            _enum(errors, gid, "priority", r["priority"], PRIORITIES, upper=False)
        role = str(r.get("relationship_role") or "").upper()
        eff = str(r.get("effect_type") or "").upper()
        third = r.get("m_or_mod_canonical")
        if role == "MODERATION" and _empty(third):
            errors.append(f"{gid}: relationship_role MODERATION needs m_or_mod_canonical (the moderator)")
        if (role == "MEDIATION" or eff == "INDIRECT") and _empty(third):
            errors.append(f"{gid}: an indirect / mediation path needs m_or_mod_canonical (the mediator)")
        if not _empty(third) and role not in ("MEDIATION", "MODERATION") and eff != "INDIRECT":
            errors.append(f"{gid}: m_or_mod_canonical is set but relationship_role is not MEDIATION or MODERATION "
                          "(cannot tell mediator from moderator)")
        if role == "MODERATION" and eff == "INDIRECT":
            errors.append(f"{gid}: MODERATION with effect_type INDIRECT (use MEDIATION, or effect_type DIRECT)")
        pages = r.get("page_numbers")
        if pages is not None and (not isinstance(pages, list) or not all(isinstance(p, int) and p >= 1 for p in pages)):
            errors.append(f"{gid}: page_numbers must be a list of PDF page numbers (integers >= 1)")
            pages = None
        if pages and isinstance(asp, int):
            sec = str(r.get("source_section") or "").upper()
            if sec == "APPENDIX" and min(pages) < asp:
                warnings.append(f"{gid}: source_section APPENDIX but page {min(pages)} is before appendix_start_page {asp}")
            if sec == "MAIN" and max(pages) >= asp:
                warnings.append(f"{gid}: source_section MAIN but page {max(pages)} is at/after appendix_start_page {asp}")
        if str(r.get("source_section") or "").upper() == "APPENDIX" and meta.get("has_appendix") is False:
            errors.append(f"{gid}: source_section APPENDIX but paper_metadata.has_appendix is false")
        anchors = r.get("grounding_anchors")
        if anchors is not None and (not isinstance(anchors, list) or not all(isinstance(a, str) for a in anchors)):
            errors.append(f"{gid}: grounding_anchors must be a list of strings")
        elif not anchors:
            warnings.append(f"{gid}: no grounding_anchors (grounding is then checked only with the page text in the DB)")
        if "is_long_table_row" in r and not isinstance(r["is_long_table_row"], bool):
            errors.append(f"{gid}: is_long_table_row must be true or false")
        for f in ("x_canonical", "y_canonical", "m_or_mod_canonical"):
            name = r.get(f)
            if not _empty(name) and name not in aliases:
                warnings.append(f"{gid}: {f} {name!r} has no entry in construct_aliases (no aliases / forbidden list)")
        _check_branch(errors, warnings, gid, r, paper_type)

    # ---------------------------------------------------------------- perturbation_slices
    slices = data.get("perturbation_slices") or []
    if not isinstance(slices, list):
        errors.append("perturbation_slices: must be a list")
        slices = []
    gold_pages = {r.get("gold_id"): set(r.get("page_numbers") or []) for r in rels if isinstance(r, dict)}
    seen_slices = set()
    for s in slices:
        sid = (s or {}).get("slice_id") if isinstance(s, dict) else None
        where = f"perturbation_slices[{sid or '?'}]"
        if not isinstance(s, dict) or not sid:
            errors.append(f"{where}: needs slice_id")
            continue
        if sid in seen_slices:
            errors.append(f"{where}: duplicate slice_id")
        seen_slices.add(sid)
        if sid not in KNOWN_SLICES:
            warnings.append(f"{where}: custom slice_id (known: {', '.join(sorted(KNOWN_SLICES))})")
        keep = s.get("keep_pages")
        if sid != "noise_padded" and _empty(keep):
            errors.append(f"{where}: missing keep_pages")
        if keep is not None and (not isinstance(keep, list) or not all(isinstance(p, int) and p >= 1 for p in keep)):
            errors.append(f"{where}: keep_pages must be a list of PDF page numbers")
            keep = None
        ids = s.get("expected_gold_ids")
        if not isinstance(ids, list) or not ids:
            errors.append(f"{where}: missing expected_gold_ids")
            continue
        unknown = [g for g in ids if g not in gold_pages]
        if unknown:
            errors.append(f"{where}: expected_gold_ids not in expected_relations: {', '.join(map(str, unknown))}")
        if keep:
            outside = [g for g in ids if g in gold_pages and gold_pages[g] and not (gold_pages[g] & set(keep))]
            if outside:
                warnings.append(f"{where}: {', '.join(outside)} have no page inside keep_pages")
    return errors, warnings


def _check_branch(errors: List[str], warnings: List[str], gid: str, r: dict, paper_type) -> None:
    """Fields that only make sense for one study design (design_specific)."""
    req = BRANCH_REQUIRED.get(paper_type)
    ds = r.get("design_specific")
    if req is None:
        return
    if not isinstance(ds, dict):
        errors.append(f"{gid}: missing 'design_specific' (needed for paper_type {paper_type}: {', '.join(req)})")
        return
    for f in req:
        if _empty(ds.get(f)):
            errors.append(f"{gid}: design_specific.{f} missing (required for {paper_type})")
    sa = ds.get("stat_anchor")
    if isinstance(sa, dict):
        if _empty(sa.get("p_band")):
            errors.append(f"{gid}: design_specific.stat_anchor.p_band missing")
        else:
            _enum(errors, gid, "design_specific.stat_anchor.p_band", sa.get("p_band"), P_BANDS, upper=False)
            direction = str(r.get("direction") or "").upper()
            if direction == "NON_SIGNIFICANT" and sa.get("p_band") in SIGNIFICANT_BANDS:
                warnings.append(f"{gid}: direction NON_SIGNIFICANT but p_band {sa['p_band']}")
            if direction in ("POSITIVE", "NEGATIVE") and sa.get("p_band") == "ns":
                warnings.append(f"{gid}: direction {direction} but p_band ns")
        beta = sa.get("beta")
        if isinstance(beta, (int, float)) and not isinstance(beta, bool):
            direction = str(r.get("direction") or "").upper()
            if (beta < 0 and direction == "POSITIVE") or (beta > 0 and direction == "NEGATIVE"):
                warnings.append(f"{gid}: stat_anchor.beta {beta} does not match direction {direction}")
    elif sa is not None:
        errors.append(f"{gid}: design_specific.stat_anchor must be a mapping")
    if paper_type == "survey_sem":
        if "is_competitive_suppression" in ds and not isinstance(ds["is_competitive_suppression"], bool):
            errors.append(f"{gid}: design_specific.is_competitive_suppression must be true or false")
        needs_triad = str(r.get("effect_type") or "").upper() == "INDIRECT" or ds.get("is_competitive_suppression")
        if needs_triad and _empty(ds.get("mediation_triad_group")):
            errors.append(f"{gid}: design_specific.mediation_triad_group missing (needed for indirect / suppression paths)")
    if paper_type == "experiment" and ds.get("contrast_type") is not None:
        _enum(errors, gid, "design_specific.contrast_type", ds["contrast_type"], CONTRAST_TYPES)


def validate_file(path: Path) -> Tuple[List[str], List[str]]:
    from stratified_keys import read_key_file  # local import: avoids a cycle
    try:
        data = read_key_file(Path(path))
    except Exception as e:  # noqa: BLE001 - any parse problem is reported, not raised
        return [f"cannot read the file: {e}"], []
    errors, warnings = validate_stratified(data)
    ck = ((data or {}).get("paper_metadata") or {}).get("citekey") if isinstance(data, dict) else None
    if ck and ck != Path(path).stem:
        warnings.append(f"paper_metadata.citekey {ck!r} differs from the file name {Path(path).stem!r}")
    return errors, warnings


def main(argv: List[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from stratified_keys import ANSWER_KEYS_DIR, key_files
    files = [Path(a) for a in argv] if argv else key_files(ANSWER_KEYS_DIR)
    if not files:
        print(f"No answer keys found in {ANSWER_KEYS_DIR}")
        return 0
    bad = 0
    for p in files:
        errs, warns = validate_file(p)
        bad += bool(errs)
        print(f"{p.name}: {len(errs)} error(s), {len(warns)} warning(s)")
        for e in errs:
            print("  ERROR", e)
        for w in warns:
            print("  warn ", w)
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    sys.exit(main(sys.argv[1:]))
