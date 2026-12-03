"""Re-extract the library with the CURRENT prompt (A7 / FB-10), resumable.

    python eval/reextract_library.py --papers Seyfi_2025,Foroughi_2025,Chauhan_2025   # pilot, cache only
    python eval/reextract_library.py --all --apply                                     # all papers, write DB

- Every answer is cached as data/extract_cache/<citekey>__<prompt_version>__<text hash>.json, so a
  stopped run resumes without new API calls (the cache is git-ignored: it holds quotes of the papers).
- Without --apply nothing is written to the database (the cache and a summary only).
- With --apply the database is first copied to data/backups/ (core.cleanup.backup_db), then each
  paper's extraction replaces its rows (db.mark_extracted, which also checks the quotes).
- --max-minutes stops starting new papers after that time (the 2-day cap of the plan is enforced by
  running the script again later; cached papers cost nothing).
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv  # noqa: E402

from core import db  # noqa: E402
from core.extract_common import PROMPT_VERSION, paper_text  # noqa: E402

CACHE_DIR = ROOT / "data" / "extract_cache"


def env_list(name: str) -> list:
    return [m.strip() for m in os.getenv(name, "").split(",") if m.strip()]


def cache_path(citekey: str, cache_dir: Path = CACHE_DIR) -> Path:
    digest = hashlib.sha256(paper_text(citekey).encode("utf-8")).hexdigest()[:12]
    return cache_dir / f"{citekey}__{PROMPT_VERSION}__{digest}.json"


def summarize(data: dict) -> dict:
    rows = data.get("tested_relationships") or []
    return {"rows": len(rows),
            "direct": sum(1 for r in rows if r.get("structural_role") == "direct"),
            "mediation": sum(1 for r in rows if r.get("structural_role") == "mediation"),
            "moderation": sum(1 for r in rows if r.get("structural_role") == "moderation"),
            "group_difference": sum(1 for r in rows if r.get("functional_form") == "group_difference"),
            "author_gaps": len(data.get("author_gaps") or []),
            "design": (data.get("paper_design") or {}).get("primary_design"),
            "checks": [c.get("code") for c in data.get("checks") or []],
            "model": (data.get("run_info") or {}).get("model")}


def recheck_cached(data: dict) -> dict:
    """Run the deterministic self-check (core/extract_check.py) again on a cached answer, e.g. after
    a fix of a check rule. The earlier checks are kept, the new ones are added; no API call."""
    from core.extract_check import self_check
    from core.schema import PaperExtraction
    fields = set(PaperExtraction.model_fields)
    result, checks = self_check(PaperExtraction.model_validate({k: v for k, v in data.items() if k in fields}))
    new = json.loads(result.model_dump_json())
    out = {**data, **{k: new[k] for k in new}}
    seen = {json.dumps(c, sort_keys=True) for c in data.get("checks") or []}
    out["checks"] = list(data.get("checks") or []) + [c for c in checks if json.dumps(c, sort_keys=True) not in seen]
    return out


def run(citekeys, apply=False, max_minutes=None, extract=None, cache_dir: Path = CACHE_DIR,
        recheck: bool = False) -> dict:
    """Extract (or load from cache) each paper; returns {citekey: summary or 'error: ...'}."""
    if extract is None:
        from core.extract import extract_paper_data as extract
    cache_dir.mkdir(parents=True, exist_ok=True)
    started_all = time.time()
    out = {}
    for key in citekeys:
        if max_minutes and time.time() - started_all > max_minutes * 60:
            out[key] = "skipped: time cap"
            continue
        path = cache_path(key, cache_dir)
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            print(f"--- {key}: from cache {path.name}", flush=True)
            if recheck:
                data = recheck_cached(data)
        else:
            print(f"--- {key}: extracting with prompt {PROMPT_VERSION} ...", flush=True)
            t0 = time.time()
            try:
                result = extract(key, openrouter_models=env_list("OPENROUTER_MODELS") or None,
                                 gemini_models=None, on_status=lambda code, params: None)
            except Exception as e:  # noqa: BLE001 - keep going with the next paper
                print(f"    FAILED after {time.time() - t0:.0f}s: {str(e)[:300]}", flush=True)
                out[key] = f"error: {str(e)[:300]}"
                continue
            data = json.loads(result.model_dump_json())
            data["citekey"] = key
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        if apply:
            db.mark_extracted(key, json.dumps(data, ensure_ascii=False))
        out[key] = summarize(data)
        print(f"    {out[key]}", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--papers", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--apply", action="store_true", help="write the extractions to the database")
    ap.add_argument("--max-minutes", type=float, default=None)
    ap.add_argument("--recheck", action="store_true", help="run the self-check again on cached answers")
    ap.add_argument("--db", default=db.DB_PATH)
    args = ap.parse_args()
    load_dotenv(ROOT / ".env", override=True)
    db.DB_PATH = args.db
    import core.extract_common as ec
    ec.DB_PATH = args.db
    db.init_db()
    keys = [k.strip() for k in args.papers.split(",") if k.strip()]
    if args.all:
        keys = [p["citekey"] for p in db.list_papers()]
    if not keys:
        ap.error("give --papers or --all")
    if args.apply:
        from core.cleanup import backup_db
        print("backup:", backup_db("before_v5_1"))
    res = run(keys, apply=args.apply, max_minutes=args.max_minutes, recheck=args.recheck)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    report = ROOT / "eval" / "results" / f"{stamp}_reextract_{PROMPT_VERSION}.json"
    report.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print("report:", report)


if __name__ == "__main__":
    main()
