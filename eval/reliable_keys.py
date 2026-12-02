"""Reliable evaluation, part 0: load and check answer keys (gold files) with optional metadata.

Backward compatible with the existing eval/gold/<citekey>.json format (see eval/check_gold.py):
every new field is OPTIONAL and unknown fields (for example study, conditions, sample,
effect_size) are kept and ignored, so keys written for run_eval.py work unchanged.

Optional paper-level metadata (top level of the gold file, or in eval/gold_meta.json):
  paper_type    : survey_sem | experiment | archival_econometric | qualitative | other
  has_appendix  : true / false
  table_density : low | medium | high
Optional row-level fields:
  effect_type   : direct | indirect | total   (default: indirect for structural_role "mediation", else unset)
  section       : main | appendix             (default: guessed from table_id / evidence, else main)
  table_id      : e.g. "Table 3", "Table B1"  (default: first "Table N"/"Figure N" found in evidence)

Values in the gold file win over eval/gold_meta.json.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent
GOLD_DIR = EVAL_DIR / "gold"
META_PATH = EVAL_DIR / "gold_meta.json"

PAPER_TYPES = {"survey_sem", "experiment", "archival_econometric", "qualitative", "other"}
TABLE_DENSITY = {"low", "medium", "high"}
EFFECT_TYPES = {"direct", "indirect", "total"}
SECTIONS = {"main", "appendix"}
ROW_ALLOWED = {
    "priority": {"core", "optional"},
    "structural_role": {"direct", "mediation", "moderation"},
    "functional_form": {"linear_positive", "linear_negative", "not_significant", "nonlinear"},
}
TABLE_RE = re.compile(r"\b(Table|Figure|Fig\.)\s*([A-Z]?\d+[a-z]?)", re.I)
APPENDIX_RE = re.compile(r"\bappendix|\bonline supplement|\bsupplementary", re.I)


def load_meta(path: Optional[Path] = None) -> Dict[str, dict]:
    path = Path(path) if path else META_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_") and isinstance(v, dict)}


def guess_table_id(row: dict) -> Optional[str]:
    if row.get("table_id"):
        return str(row["table_id"])
    m = TABLE_RE.search(str(row.get("evidence") or ""))
    if not m:
        return None
    kind = "Figure" if m.group(1).lower().startswith("fig") else "Table"
    return f"{kind} {m.group(2).upper()}"


def guess_section(row: dict, table_id: Optional[str]) -> str:
    if row.get("section") in SECTIONS:
        return row["section"]
    if table_id and re.match(r"^(Table|Figure) [A-Z]\d", table_id):   # "Table B1" = appendix numbering
        return "appendix"
    if APPENDIX_RE.search(str(row.get("evidence") or "")):
        return "appendix"
    return "main"


def normalize_key(data: dict, meta: Optional[dict] = None) -> dict:
    """Return a copy of a gold file with the optional fields filled in (no field is removed)."""
    meta = meta or {}
    out = dict(data)
    out["paper_type"] = data.get("paper_type") or meta.get("paper_type") or "unknown"
    out["has_appendix"] = data.get("has_appendix", meta.get("has_appendix"))
    out["table_density"] = data.get("table_density") or meta.get("table_density")
    rels = []
    for r in data.get("relationships", []):
        r = dict(r)
        r.setdefault("iv_aliases", [])
        r.setdefault("dv_aliases", [])
        r.setdefault("moderator_aliases", [])
        r.setdefault("mediator_aliases", [])
        if r.get("effect_type") not in EFFECT_TYPES:
            r["effect_type"] = "indirect" if r.get("structural_role") == "mediation" else None
        r["table_id"] = guess_table_id(r)
        r["section"] = guess_section(r, r["table_id"])
        rels.append(r)
    out["relationships"] = rels
    return out


def validate_key(data: dict) -> Tuple[List[str], List[str]]:
    """(errors, warnings) for one gold file. No database needed (quotes are checked by check_gold.py)."""
    errors, warnings = [], []
    if not data.get("citekey"):
        errors.append("missing 'citekey'")
    rels = data.get("relationships")
    if not isinstance(rels, list):
        return errors + ["missing 'relationships' list"], warnings
    pt = data.get("paper_type")
    if pt is not None and pt not in PAPER_TYPES:
        errors.append(f"paper_type = {pt!r} (allowed: {', '.join(sorted(PAPER_TYPES))})")
    td = data.get("table_density")
    if td is not None and td not in TABLE_DENSITY:
        errors.append(f"table_density = {td!r} (allowed: {', '.join(sorted(TABLE_DENSITY))})")
    if "has_appendix" in data and not isinstance(data["has_appendix"], bool):
        errors.append("has_appendix must be true or false")
    seen = set()
    for i, r in enumerate(rels, start=1):
        gid = r.get("gold_id") or f"row {i}"
        if not r.get("gold_id"):
            errors.append(f"{gid}: missing gold_id")
        elif r["gold_id"] in seen:
            errors.append(f"{gid}: duplicate gold_id")
        seen.add(r.get("gold_id"))
        for f in ("iv", "dv"):
            if not str(r.get(f) or "").strip():
                errors.append(f"{gid}: '{f}' is empty")
        for f, allowed in ROW_ALLOWED.items():
            if r.get(f) not in allowed:
                errors.append(f"{gid}: {f} = {r.get(f)!r}")
        if r.get("effect_type") is not None and r["effect_type"] not in EFFECT_TYPES:
            errors.append(f"{gid}: effect_type = {r['effect_type']!r} (allowed: direct, indirect, total)")
        if r.get("section") is not None and r["section"] not in SECTIONS:
            errors.append(f"{gid}: section = {r['section']!r} (allowed: main, appendix)")
        if r.get("structural_role") == "moderation" and not r.get("moderator"):
            errors.append(f"{gid}: moderation row without moderator")
        if r.get("structural_role") == "mediation" and not r.get("mediator"):
            warnings.append(f"{gid}: mediation row without mediator")
        if not isinstance(r.get("page"), int):
            warnings.append(f"{gid}: page is not a number (grounding check will skip it)")
    if pt is None:
        warnings.append("no paper_type (set it in the gold file or eval/gold_meta.json)")
    return errors, warnings


def load_keys(gold_dir: Optional[Path] = None, meta_path: Optional[Path] = None,
              citekeys: Optional[set] = None) -> Dict[str, dict]:
    """{citekey: normalized key} for every *.json in the gold folder."""
    gold_dir = Path(gold_dir) if gold_dir else GOLD_DIR
    meta = load_meta(meta_path)
    keys = {}
    for path in sorted(gold_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        ck = data.get("citekey") or path.stem
        if citekeys and ck not in citekeys:
            continue
        keys[ck] = normalize_key(data, meta.get(ck))
    return keys


if __name__ == "__main__":  # python eval/reliable_keys.py -> check every gold file + metadata
    import sys
    bad = 0
    meta = load_meta()
    for p in sorted(GOLD_DIR.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        merged = {**{k: v for k, v in meta.get(d.get("citekey") or p.stem, {}).items()}, **d}
        errs, warns = validate_key(merged)
        bad += bool(errs)
        print(f"{p.name}: {len(errs)} error(s), {len(warns)} warning(s)")
        for e in errs:
            print("  ERROR", e)
        for w in warns:
            print("  warn ", w)
    sys.exit(1 if bad else 0)
