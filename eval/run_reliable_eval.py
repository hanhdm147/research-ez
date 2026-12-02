"""Reliable evaluation harness for a small number of answer keys (2–4 papers).

Run from the project root (same labels as eval/run_eval.py: "live" or a folder in eval/output/):
    python eval/run_reliable_eval.py v3                       # one run: metrics + CI + taxonomy
    python eval/run_reliable_eval.py live before_2a           # several runs, one report each
    python eval/run_reliable_eval.py --compare before_2a v3   # paired comparison A -> B
    python eval/run_reliable_eval.py --compare eval/runs/<old>.json live   # compare with a saved run
Options: --papers Kim_2023,Knight_2026  --boot 1000  --seed 0  --name-min 70  --no-save
         --embed-model <name>  (optional local embedding layer; needs sentence-transformers)
    python eval/reliable_keys.py                              # check gold files + metadata

What it adds to run_eval.py (which stays unchanged):
  - fuzzy matching with a synonym/abbreviation list, guards against look-alike names with another
    meaning, and an optimal one-to-one assignment (Hungarian algorithm);
  - partial credit: pair found / sign / effect type / grounding, plus strict (exact-name) F1 next
    to fuzzy F1;
  - 95% bootstrap CI (rows resampled within each paper) and the leave-one-paper-out range;
  - results split by paper_type, section (main / appendix) and structural role;
  - an automatic error taxonomy and a list of borderline matches to check by eye;
  - every run saved as an immutable JSON snapshot in eval/runs/ (never overwritten);
  - paired comparison of two runs: paired bootstrap CI, exact McNemar test, per-paper-type change,
    regression list (rows A got right and B got wrong) and fixes.
No AI call; the database is opened read-only (only for "live" and for the page text).
Report: eval/reports/<time>_<labels>.md (also printed).
"""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EVAL_DIR))

from core.verify import verify_quote  # noqa: E402
from reliable_keys import load_keys  # noqa: E402
from reliable_match import MatchConfig, load_embedder, match_paper  # noqa: E402
from reliable_metrics import bootstrap_ci, compare_runs, lopo, metrics, paper_outcomes  # noqa: E402
from reliable_report import compare_section, run_section  # noqa: E402

DB_PATH = ROOT / "research_gap.db"
OUTPUT_DIR = EVAL_DIR / "output"
RUNS_DIR = EVAL_DIR / "runs"
REPORTS_DIR = EVAL_DIR / "reports"
RUN_SCHEMA = 1
MIN_PAGE_CHARS = 20   # see evaluate_label


# ============================================================ loading (read-only)
def _ro(db_path: Path) -> Optional[sqlite3.Connection]:
    if not Path(db_path).exists():
        return None
    return sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)


def load_predictions(label: str, output_dir: Path = OUTPUT_DIR, db_path: Path = DB_PATH) -> Dict[str, dict]:
    """{citekey: {"rels": [...], "run_info": {...} or None}} — same sources as run_eval.py."""
    out: Dict[str, dict] = {}
    if label == "live":
        conn = _ro(db_path)
        if conn is None:
            raise SystemExit(f"'live' needs the database {db_path}")
        for ck, raw in conn.execute("SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL"):
            data = json.loads(raw)
            out[ck] = {"rels": data.get("tested_relationships", []), "run_info": data.get("run_info")}
        conn.close()
        return out
    folder = Path(output_dir) / label
    if not folder.is_dir():
        raise SystemExit(f"Unknown label '{label}': no folder {folder} (use 'live' or a snapshot name)")
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        out[data.get("citekey") or path.stem] = {"rels": data.get("tested_relationships", []),
                                                 "run_info": data.get("run_info")}
    return out


def load_pages(citekey: str, db_path: Path = DB_PATH) -> Dict[int, str]:
    conn = _ro(db_path)
    if conn is None:
        return {}
    try:
        pages = dict(conn.execute("SELECT page_number, text FROM pages WHERE citekey = ?", (citekey,)))
    except sqlite3.Error:
        pages = {}
    conn.close()
    return pages


def sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


# ============================================================ one label
def evaluate_label(label: str, keys: Dict[str, dict], preds: Dict[str, dict],
                   pages: Dict[str, Dict[int, str]], cfg: MatchConfig,
                   n_boot: int = 1000, seed: int = 0, embed_model: Optional[str] = None) -> dict:
    """Evaluate one run on the papers that have both predictions and an answer key."""
    strict_cfg = MatchConfig(name_min=cfg.name_min, strict=True, word_lists=cfg.word_lists)
    papers, strict_papers = [], []
    for ck in sorted(ck for ck in preds if ck in keys):
        rels = [dict(r) for r in preds[ck]["rels"]]
        # pages with (almost) no text are left out: core/verify.py would join two empty pages into
        # " ", and rapidfuzz.partial_ratio(quote, " ") is 100, so any quote would look VERIFIED
        pg = {n: t for n, t in (pages.get(ck) or {}).items() if len((t or "").strip()) >= MIN_PAGE_CHARS}
        status: Optional[List[Optional[str]]] = None
        if pg:
            status = []
            for r in rels:
                st, _, found = verify_quote(r.get("quote"), r.get("page"), pg)
                r["_page_checked"] = found if found is not None else r.get("page")
                status.append(st)
        key = keys[ck]
        p = paper_outcomes(ck, key, rels, match_paper(key["relationships"], rels, cfg), cfg, status)
        p["m"] = metrics([p])
        papers.append(p)
        strict_papers.append(paper_outcomes(ck, key, rels, match_paper(key["relationships"], rels, strict_cfg),
                                            strict_cfg, status))
    by_type = {}
    for t in sorted({p["paper_type"] for p in papers}):
        by_type[t] = metrics([p for p in papers if p["paper_type"] == t])
    infos = [preds[p["citekey"]].get("run_info") or {} for p in papers]
    return {"schema": RUN_SCHEMA, "label": label, "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "prompt_versions": sorted({str(i.get("prompt_version")) for i in infos if i.get("prompt_version")}),
            "models": sorted({str(i.get("model")) for i in infos if i.get("model")}),
            "chunker_versions": sorted({str(i.get("chunker_version")) for i in infos if i.get("chunker_version")}),
            "snapshot_sha256": sha({p["citekey"]: preds[p["citekey"]]["rels"] for p in papers}),
            "gold_sha256": sha({p["citekey"]: keys[p["citekey"]]["relationships"] for p in papers}),
            "settings": {"n_boot": n_boot, "seed": seed, "name_min": cfg.name_min, "band": cfg.borderline_band,
                         "role_penalty": cfg.role_penalty, "embed_model": embed_model},
            "metrics": metrics(papers), "ci": bootstrap_ci(papers, n_boot, seed),
            "lopo": lopo(papers), "strict_metrics": metrics(strict_papers),
            "by_type": by_type, "papers": papers}


def save_run(run: dict, runs_dir: Path = RUNS_DIR) -> Path:
    """Write the run as a new file; an existing file is never overwritten."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in run["label"])[:50]
    path, n = runs_dir / f"{stamp}_{safe}.json", 1
    while path.exists():
        n += 1
        path = runs_dir / f"{stamp}_{safe}_{n}.json"
    path.write_text(json.dumps(run, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    return path


def load_run(path: Path) -> dict:
    run = json.loads(Path(path).read_text(encoding="utf-8"))
    if run.get("schema") != RUN_SCHEMA:
        raise SystemExit(f"{path}: unknown run format (schema {run.get('schema')})")
    return run


# ============================================================ main
def main(argv: Optional[List[str]] = None) -> str:
    try:
        sys.stdout.reconfigure(errors="replace")  # a Windows console may not show every character
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Reliable evaluation with few answer keys.")
    ap.add_argument("labels", nargs="*", help="'live' and/or snapshot folder names")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="paired comparison: labels or saved run .json")
    ap.add_argument("--papers", default="", help="comma-separated citekeys (default: all with a key)")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap draws (default 1000)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name-min", type=float, default=70.0, help="fuzzy name threshold 0-100 (default 70)")
    ap.add_argument("--embed-model", default=None, help="optional local embedding model (sentence-transformers)")
    ap.add_argument("--no-save", action="store_true", help="do not write eval/runs/ and eval/reports/")
    ap.add_argument("--gold-dir", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--output-dir", default=str(OUTPUT_DIR), help=argparse.SUPPRESS)
    ap.add_argument("--db", default=str(DB_PATH), help=argparse.SUPPRESS)
    ap.add_argument("--runs-dir", default=str(RUNS_DIR), help=argparse.SUPPRESS)
    ap.add_argument("--reports-dir", default=str(REPORTS_DIR), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if not args.labels and not args.compare:
        args.labels = ["live"]
    wanted = {p.strip() for p in args.papers.split(",") if p.strip()} or None

    cfg = MatchConfig(name_min=args.name_min)
    if args.embed_model:
        cfg.embedder = load_embedder(args.embed_model)
    keys = load_keys(Path(args.gold_dir) if args.gold_dir else None, citekeys=wanted)
    page_cache: Dict[str, Dict[int, str]] = {}

    def get_run(label: str) -> dict:
        if label.endswith(".json"):
            return load_run(Path(label))
        preds = load_predictions(label, Path(args.output_dir), Path(args.db))
        if wanted:
            preds = {k: v for k, v in preds.items() if k in wanted}
        for ck in preds:
            if ck in keys and ck not in page_cache:
                page_cache[ck] = load_pages(ck, Path(args.db))
        run = evaluate_label(label, keys, preds, page_cache, cfg, args.boot, args.seed, args.embed_model)
        if not args.no_save:
            print(f"Saved run {save_run(run, Path(args.runs_dir))}")
        return run

    labels = list(args.compare) if args.compare else args.labels
    runs = [get_run(lb) for lb in labels]
    parts = [f"# Reliable evaluation report ({time.strftime('%Y-%m-%d %H:%M')})", ""]
    if args.compare:
        a, b = runs
        cmp = compare_runs(a["papers"], b["papers"], args.boot, args.seed)
        parts += [compare_section(a["label"], b["label"], cmp), ""]
    parts += [run_section(r) for r in runs]
    report = "\n".join(parts)
    print(report)
    if not args.no_save:
        rd = Path(args.reports_dir)
        rd.mkdir(parents=True, exist_ok=True)
        tag = "_vs_".join(Path(lb).stem for lb in labels)[:60]
        path = rd / f"{time.strftime('%Y%m%d_%H%M%S')}_{tag}.md"
        path.write_text(report, encoding="utf-8")
        print(f"\nSaved report {path}")
    return report


if __name__ == "__main__":
    main()
