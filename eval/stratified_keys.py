"""Stratified answer keys (format 1.0): read, convert to the harness format, and convert old keys.

Two kinds of answer keys are accepted side by side:
  * old keys      eval/gold/<citekey>.json         (run_eval.py / run_reliable_eval.py format, unchanged)
  * stratified    eval/answer_keys/<citekey>.yaml  (or .yml / .json with the same structure)
When both exist for one citekey, the stratified key is used (it is the newer, richer one).

    python eval/stratified_keys.py convert Kim_2023      # old key -> eval/answer_keys/drafts/Kim_2023.yaml
    python eval/stratified_keys.py convert --all         # every old key that has no stratified key yet
    python eval/stratified_keys.py list                  # which key is used for each citekey

The converter never overwrites a file and writes into eval/answer_keys/drafts/, which is NOT
loaded. Fields it cannot fill from the old key are left as null and listed as TODO (for example
baseline_condition). Fill them in, check with schema_validator.py, then move the file up into
eval/answer_keys/ to use it.

YAML needs PyYAML (installed with langchain-core, which is in requirements.txt). If it is
missing, the same structure can be saved as .json and nothing else changes.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

import reliable_keys as rk  # noqa: E402
from schema_validator import validate_stratified  # noqa: E402

ANSWER_KEYS_DIR = EVAL_DIR / "answer_keys"
KEY_SUFFIXES = (".yaml", ".yml", ".json")
LONG_TABLE_ROWS = 8   # same rule as reliable_metrics.LONG_TABLE_ROWS for old keys

ROLE_TO_STRUCTURAL = {"DIRECT": "direct", "MAIN_EFFECT": "direct", "PLANNED_CONTRAST": "direct",
                      "TOTAL": "direct", "MEDIATION": "mediation", "MODERATION": "moderation"}
DIRECTION_TO_FORM = {"POSITIVE": "linear_positive", "NEGATIVE": "linear_negative",
                     "NON_SIGNIFICANT": "not_significant", "NONLINEAR": "nonlinear"}
FORM_TO_DIRECTION = {v: k for k, v in DIRECTION_TO_FORM.items()}


class AnswerKeyError(SystemExit):
    """Raised (exit code 1) when a stratified key does not pass the schema check."""


# ============================================================ reading
def _yaml():
    try:
        import yaml  # type: ignore
    except ImportError as e:  # pragma: no cover - depends on the local install
        raise SystemExit("Reading .yaml answer keys needs PyYAML (pip install pyyaml), "
                         "or save the key as .json with the same structure.") from e
    return yaml


def read_key_file(path: Path) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    if Path(path).suffix.lower() in (".yaml", ".yml"):
        return _yaml().safe_load(text)
    return json.loads(text)


def write_key_file(path: Path, data: dict) -> Path:
    """Write a stratified key; never overwrites. .yaml when PyYAML is available, else .json."""
    path = Path(path)
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError:
            path = path.with_suffix(".json")
            yaml = None
    else:
        yaml = None
    if path.exists():
        raise SystemExit(f"{path} already exists: not overwritten")
    path.parent.mkdir(parents=True, exist_ok=True)
    if yaml is not None:
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def key_files(folder: Path) -> List[Path]:
    """Top-level key files only (sub-folders such as _examples/ are not loaded)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in KEY_SUFFIXES
                  and not p.name.startswith(("_", ".")))


# ============================================================ stratified -> harness format
def _up(v) -> str:
    return str(v or "").strip().upper()


def to_internal(data: dict) -> dict:
    """Turn a VALID stratified key into the dict format of eval/gold/*.json (plus extra fields) so
    reliable_match / reliable_metrics can use it. Extra fields: forbidden (per role), page_numbers,
    grounding_anchors, importance_tier, is_long_table_row, design_specific, slices."""
    meta = data.get("paper_metadata") or {}
    aliases = data.get("construct_aliases") or {}

    def acc(name):
        return list((aliases.get(name) or {}).get("accepted_aliases") or []) if name else []

    def forb(name):
        return list((aliases.get(name) or {}).get("forbidden_confusions") or []) if name else []

    rels = []
    for r in data.get("expected_relations") or []:
        role = _up(r.get("relationship_role"))
        eff = _up(r.get("effect_type"))
        if not role:
            role = "MEDIATION" if eff == "INDIRECT" else "DIRECT"
        structural = ROLE_TO_STRUCTURAL.get(role, "direct")
        third = r.get("m_or_mod_canonical") or None
        ds = r.get("design_specific") or {}
        pages = list(r.get("page_numbers") or [])
        anchors = list(r.get("grounding_anchors") or [])
        out = {
            "gold_id": r.get("gold_id"),
            "priority": r.get("priority") or "core",
            "iv": r.get("x_canonical"), "iv_aliases": acc(r.get("x_canonical")),
            "dv": r.get("y_canonical"), "dv_aliases": acc(r.get("y_canonical")),
            "moderator": third if structural == "moderation" else None,
            "moderator_aliases": acc(third) if structural == "moderation" else [],
            "mediator": third if structural == "mediation" else None,
            "mediator_aliases": acc(third) if structural == "mediation" else [],
            "structural_role": structural,
            "functional_form": DIRECTION_TO_FORM.get(_up(r.get("direction"))),
            "effect_type": None if eff in ("", "UNSPECIFIED") else eff.lower(),
            "section": "appendix" if _up(r.get("source_section")) == "APPENDIX" else "main",
            "table_id": r.get("table_id"),
            "page": pages[0] if pages else None,
            "page_numbers": pages,
            "grounding_anchors": anchors,
            "quote": anchors[0] if anchors else "",
            "evidence": r.get("table_id") or "",
            "importance_tier": _up(r.get("importance_tier")) or "CORE_HYPOTHESIS",
            "is_long_table_row": r.get("is_long_table_row"),
            "relationship_role": role,
            "hypothesis_id": ds.get("hypothesis_label"),
            "study": ds.get("study_number"),
            "design_specific": ds,
            "forbidden": {"iv": forb(r.get("x_canonical")), "dv": forb(r.get("y_canonical")),
                          "moderator": forb(third) if structural == "moderation" else [],
                          "mediator": forb(third) if structural == "mediation" else []},
        }
        rels.append(out)
    return {
        "citekey": meta.get("citekey"),
        "key_format": "stratified_1.0",
        "paper_type": meta.get("paper_type"),
        "has_appendix": meta.get("has_appendix"),
        "table_density": str(meta.get("table_density") or "").lower() or None,
        "sub_method": meta.get("sub_method"),
        "include_controls_policy": bool(meta.get("include_controls_policy", False)),
        "appendix_start_page": meta.get("appendix_start_page"),
        "slices": {s["slice_id"]: list(s.get("expected_gold_ids") or [])
                   for s in data.get("perturbation_slices") or [] if isinstance(s, dict) and s.get("slice_id")},
        "relationships": rels,
    }


def enrich_legacy(key: dict) -> dict:
    """Add the stratified-only fields to a normalized old key, with safe defaults:
    importance_tier from is_main_or_robustness, no forbidden list, no page_numbers (grounding then
    works exactly as in run_reliable_eval.py)."""
    out = dict(key)
    out.setdefault("key_format", "legacy_json")
    out.setdefault("slices", {})
    rels = []
    for r in key.get("relationships", []):
        r = dict(r)
        if not r.get("importance_tier"):
            if str(r.get("is_main_or_robustness") or "main").lower().startswith("robust") or r.get("section") == "appendix":
                r["importance_tier"] = "ROBUSTNESS_APPENDIX"
            elif r.get("priority") == "core":
                r["importance_tier"] = "CORE_HYPOTHESIS"
            else:
                r["importance_tier"] = "SECONDARY_PATH"
        r.setdefault("forbidden", {})
        r.setdefault("page_numbers", [])
        r.setdefault("grounding_anchors", [])
        r.setdefault("is_long_table_row", None)
        rels.append(r)
    out["relationships"] = rels
    return out


# ============================================================ loading both kinds
def load_all_keys(gold_dir: Optional[Path] = None, answer_dir: Optional[Path] = None,
                  meta_path: Optional[Path] = None, citekeys: Optional[set] = None,
                  notes: Optional[List[str]] = None) -> Dict[str, dict]:
    """{citekey: key in harness format} from eval/gold/*.json and eval/answer_keys/*.

    Every stratified key is checked with schema_validator first; any error stops the run
    (AnswerKeyError) before scoring, with the file name and field in the message."""
    notes = notes if notes is not None else []
    keys = {ck: enrich_legacy(k) for ck, k in rk.load_keys(gold_dir, meta_path, citekeys).items()}
    problems = []
    for path in key_files(Path(answer_dir) if answer_dir else ANSWER_KEYS_DIR):
        data = read_key_file(path)
        errors, warnings = validate_stratified(data)
        if errors:
            problems.append(f"{path.name}:\n  " + "\n  ".join(errors))
            continue
        internal = to_internal(data)
        ck = internal["citekey"] or path.stem
        if citekeys and ck not in citekeys:
            continue
        if ck in keys:
            notes.append(f"{ck}: stratified key {path.name} used instead of eval/gold/{ck}.json")
        keys[ck] = rk.normalize_key(internal)
        for w in warnings:
            notes.append(f"{path.name}: {w}")
    if problems:
        raise AnswerKeyError("Answer key schema check failed (fix these before scoring):\n" + "\n".join(problems))
    return keys


def restrict_to_slice(keys: Dict[str, dict], slice_id: str) -> Dict[str, dict]:
    """Keep only papers that define this perturbation slice, and only its expected gold rows."""
    out = {}
    for ck, k in keys.items():
        ids = (k.get("slices") or {}).get(slice_id)
        if not ids:
            continue
        k = dict(k)
        k["relationships"] = [r for r in k["relationships"] if r.get("gold_id") in set(ids)]
        out[ck] = k
    return out


# ============================================================ old key -> stratified draft
def _design_specific(r: dict, paper_type: str) -> Optional[dict]:
    if paper_type == "survey_sem":
        hyp = r.get("hypothesis_id")
        return {"hypothesis_label": None if hyp in (None, "", "NA") else hyp,
                "mediation_triad_group": None,
                "is_competitive_suppression": False,
                "stat_anchor": {"beta": None, "p_band": None, "ci_excludes_zero": None}}
    if paper_type == "experiment":
        role = r.get("structural_role")
        contrast = {"moderation": "INTERACTION_2WAY", "mediation": "MEDIATION_PROCESS"}.get(role, "MAIN_EFFECT")
        conditions = r.get("conditions")
        return {"study_number": r.get("study"),
                "manipulation_x": conditions if isinstance(conditions, str) else None,
                "baseline_condition": r.get("baseline_condition"),
                "contrast_type": contrast,
                "stat_anchor": {"f_or_t_value": None, "p_band": None}}
    return None


def from_legacy(data: dict, meta: Optional[dict] = None, source: str = "") -> dict:
    """Draft a stratified key from an old eval/gold/<citekey>.json (nothing is lost: fields the new
    format has no place for are kept under legacy_extra)."""
    meta = meta or {}
    norm = rk.normalize_key(data, meta)
    paper_type = norm.get("paper_type")
    if paper_type == "unknown":
        paper_type = None
    rows = norm["relationships"]
    table_count: Dict[str, int] = {}
    for r in rows:
        if r.get("table_id"):
            table_count[r["table_id"]] = table_count.get(r["table_id"], 0) + 1
    aliases: Dict[str, dict] = {}

    def add(name, al):
        if not name:
            return
        e = aliases.setdefault(name, {"accepted_aliases": [], "forbidden_confusions": []})
        for a in al or []:
            if a and a != name and a not in e["accepted_aliases"]:
                e["accepted_aliases"].append(a)

    known = {"gold_id", "priority", "iv", "iv_aliases", "dv", "dv_aliases", "moderator", "moderator_aliases",
             "mediator", "mediator_aliases", "structural_role", "functional_form", "effect_type", "section",
             "table_id", "page", "quote", "evidence", "hypothesis_id", "is_main_or_robustness", "study",
             "conditions", "baseline_condition"}
    expected = []
    for r in rows:
        add(r.get("iv"), r.get("iv_aliases"))
        add(r.get("dv"), r.get("dv_aliases"))
        add(r.get("moderator"), r.get("moderator_aliases"))
        add(r.get("mediator"), r.get("mediator_aliases"))
        role = {"direct": "DIRECT", "mediation": "MEDIATION", "moderation": "MODERATION"}.get(r.get("structural_role"), "DIRECT")
        eff = (r.get("effect_type") or ("indirect" if role == "MEDIATION" else "direct")).upper()
        robust = str(r.get("is_main_or_robustness") or "main").lower().startswith("robust")
        tier = ("ROBUSTNESS_APPENDIX" if robust or r.get("section") == "appendix"
                else "CORE_HYPOTHESIS" if r.get("priority") == "core" else "SECONDARY_PATH")
        e = {"gold_id": r.get("gold_id"),
             "x_canonical": r.get("iv"), "y_canonical": r.get("dv"),
             "m_or_mod_canonical": r.get("moderator") or r.get("mediator") or None,
             "relationship_role": role, "effect_type": eff,
             "direction": FORM_TO_DIRECTION.get(r.get("functional_form")),
             "source_section": "APPENDIX" if r.get("section") == "appendix" else "MAIN",
             "table_id": r.get("table_id"),
             "is_long_table_row": bool(r.get("table_id") and table_count.get(r["table_id"], 0) >= LONG_TABLE_ROWS),
             "page_numbers": [r["page"]] if isinstance(r.get("page"), int) else [],
             "grounding_anchors": [r["quote"]] if r.get("quote") else [],
             "importance_tier": tier}
        if r.get("priority") and r["priority"] != "core":
            e["priority"] = r["priority"]
        ds = _design_specific(r, paper_type)
        if ds is not None:
            e["design_specific"] = ds
        extra = {k: v for k, v in r.items() if k not in known and v not in (None, "", [], {})}
        if r.get("evidence"):
            extra["evidence"] = r["evidence"]
        if extra:
            e["legacy_extra"] = extra
        expected.append(e)
    slices = []
    app = sorted({p for e in expected if e["source_section"] == "APPENDIX" for p in e["page_numbers"]})
    if app:
        slices.append({"slice_id": "appendix_only", "keep_pages": app,
                       "expected_gold_ids": [e["gold_id"] for e in expected if e["source_section"] == "APPENDIX"]})
    longp = sorted({p for e in expected if e["is_long_table_row"] for p in e["page_numbers"]})
    if longp:
        slices.append({"slice_id": "long_table_only", "keep_pages": longp,
                       "expected_gold_ids": [e["gold_id"] for e in expected if e["is_long_table_row"]]})
    notes = data.get("scope_notes") or []
    return {
        "schema_version": "1.0",
        "paper_metadata": {
            "citekey": norm.get("citekey"),
            "paper_type": paper_type,
            "sub_method": None,
            "has_appendix": norm.get("has_appendix") if isinstance(norm.get("has_appendix"), bool) else bool(app),
            "appendix_start_page": None,
            "table_density": (norm.get("table_density") or "").upper() or None,
            "include_controls_policy": False,
            "annotator_notes": " ".join(notes) if isinstance(notes, list) else str(notes),
            "last_verified_at": data.get("drafted_at"),
            "converted_from": source or None,
        },
        "construct_aliases": aliases,
        "expected_relations": expected,
        "perturbation_slices": slices,
    }


def convert(citekey: str, gold_dir: Path = rk.GOLD_DIR, answer_dir: Path = ANSWER_KEYS_DIR,
            meta_path: Optional[Path] = None) -> Tuple[Path, List[str]]:
    src = Path(gold_dir) / f"{citekey}.json"
    if not src.exists():
        raise SystemExit(f"No old answer key {src}")
    for folder in (Path(answer_dir), Path(answer_dir) / "drafts"):
        for suf in KEY_SUFFIXES:
            if (folder / f"{citekey}{suf}").exists():
                raise SystemExit(f"{citekey}: {folder / (citekey + suf)} already exists: not overwritten")
    data = json.loads(src.read_text(encoding="utf-8"))
    draft = from_legacy(data, rk.load_meta(meta_path).get(citekey), source=f"eval/gold/{src.name}")
    path = write_key_file(Path(answer_dir) / "drafts" / f"{citekey}.yaml", draft)
    errors, _ = validate_stratified(draft)
    return path, errors


def group_todos(errors: List[str]) -> List[Tuple[str, List[str]]]:
    """'K01: design_specific.study_number missing ...' x 48 -> one line with the 48 gold_ids."""
    groups: Dict[str, List[str]] = {}
    for e in errors:
        gid, _, msg = e.partition(": ")
        groups.setdefault(msg or e, []).append(gid if msg else "-")
    return list(groups.items())


def main(argv: Optional[List[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Stratified answer keys: convert old keys, list keys.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="draft eval/answer_keys/drafts/<citekey>.yaml from eval/gold/<citekey>.json")
    c.add_argument("citekeys", nargs="*")
    c.add_argument("--all", action="store_true")
    c.add_argument("--gold-dir", default=str(rk.GOLD_DIR), help=argparse.SUPPRESS)
    c.add_argument("--answer-dir", default=str(ANSWER_KEYS_DIR), help=argparse.SUPPRESS)
    ls = sub.add_parser("list", help="show which answer key is used for each citekey")
    ls.add_argument("--gold-dir", default=str(rk.GOLD_DIR), help=argparse.SUPPRESS)
    ls.add_argument("--answer-dir", default=str(ANSWER_KEYS_DIR), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.cmd == "convert":
        cks = list(args.citekeys)
        if args.all:
            have = {p.stem for p in key_files(Path(args.answer_dir))}
            cks = [p.stem for p in sorted(Path(args.gold_dir).glob("*.json")) if p.stem not in have]
        if not cks:
            print("Nothing to convert.")
            return 0
        for ck in cks:
            path, errors = convert(ck, Path(args.gold_dir), Path(args.answer_dir))
            print(f"Wrote {path} (draft). Fields to fill in before it can be used: {len(errors)}")
            for msg, ids in group_todos(errors):
                print(f"  TODO {msg}: {len(ids)} row(s) ({', '.join(ids[:6])}{' ...' if len(ids) > 6 else ''})")
        return 0
    notes: List[str] = []
    keys = load_all_keys(Path(args.gold_dir), Path(args.answer_dir), notes=notes)
    for ck, k in sorted(keys.items()):
        print(f"{ck}: {k.get('key_format')} · {k.get('paper_type')} · {len(k['relationships'])} rows")
    for n in notes:
        print("  note", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
