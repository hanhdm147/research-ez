"""Measure paper discovery (core/discovery.py) against the reference list of a known review.

Idea: a good published review is a list of papers experts judged relevant. If we give the tool
the review's topic (keywords) and a few seed papers, how many of the review's references does it
find, and how high do they rank? Higher recall@k = less manual searching for the user.

Run from the project root (needs OPENALEX_API_KEY in .env; costs about $0.001-0.01 per run):
    python eval/discovery_recall.py eval/discovery/<case>.json
    python eval/discovery_recall.py eval/discovery/<case>.json --modes keyword seeds both semantic

Case file (JSON):
    {
      "name": "algorithm_aversion_review",
      "review": "10.xxxx/yyyy",              # DOI or OpenAlex ID of the review (gold = its references)
      "query": "\\"algorithm aversion\\" OR \\"algorithm appreciation\\"",
      "seeds": ["Algorithm aversion: people erroneously avoid algorithms after seeing them err", "10.xxxx/zzzz"],
      "year_to": 2023,                        # optional; default = review year (it cannot cite later work)
      "ks": [20, 50, 100, 200]
    }
Leakage guard: the review itself is never used as a seed and is removed from the results.
Output: one line per mode in the terminal + eval/results/<time>_discovery_<name>.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import discovery as dsc  # noqa: E402
from core import openalex as oa  # noqa: E402

MODES = ("keyword", "semantic", "seeds", "both")


def load_case(path: str) -> dict:
    case = json.loads(Path(path).read_text(encoding="utf-8"))
    if not case.get("review"):
        raise ValueError("case file needs 'review' (DOI or OpenAlex ID)")
    case.setdefault("name", Path(path).stem)
    case.setdefault("query", "")
    case.setdefault("seeds", [])
    case.setdefault("ks", [20, 50, 100, 200])
    return case


def run_case(case: dict, client: oa.Client, modes=("keyword", "seeds", "both"), search_limit: int = 200,
             max_forward: int = 200) -> dict:
    """Recall of each mode against the review's referenced_works. Pure function of the client answers."""
    review = oa.get_work(client, case["review"])
    if not review:
        raise oa.OpenAlexError("not_found", case["review"])
    review_id = oa.short_id(review.get("id"))
    gold = [oa.short_id(g) for g in review.get("referenced_works") or []]
    year_to = case.get("year_to") or review.get("publication_year")
    seeds = [s for s in case["seeds"] if s and oa.short_id(s) != review_id
             and oa.normalize_doi(s) != oa.normalize_doi(review.get("doi") or "")]
    report = {"name": case["name"], "review": review_id, "review_year": review.get("publication_year"),
              "gold": len(gold), "year_to": year_to, "query": case["query"], "seeds": seeds, "modes": {}}
    for mode in modes:
        query = case["query"] if mode in ("keyword", "semantic", "both") else ""
        use_seeds = seeds if mode in ("seeds", "both") else []
        if (mode != "seeds" and not query) or (mode == "seeds" and not use_seeds):
            continue
        calls0, cost0 = client.calls, client.cost_usd
        res = dsc.discover("", query=query, seeds=use_seeds, semantic=(mode == "semantic"), year_to=year_to,
                           search_limit=search_limit, max_forward=max_forward, client=client)
        ranked = [r["openalex_id"] for r in res["candidates"] if r["openalex_id"] != review_id]
        rec = dsc.recall_at_k(ranked, gold, case["ks"])
        rec.update(candidates=len(ranked), calls=client.calls - calls0,
                   cost_usd=round(client.cost_usd - cost0, 4), unresolved_seeds=res["unresolved"])
        report["modes"][mode] = rec
    return report


def print_report(rep: dict) -> None:
    print(f"\n{rep['name']}: review {rep['review']} ({rep['review_year']}), gold = {rep['gold']} references,"
          f" year_to = {rep['year_to']}")
    for mode, r in rep["modes"].items():
        ks = "  ".join(f"{k}={v:.2f}" for k, v in r.items() if k.startswith("recall@"))
        print(f"  {mode:<9} candidates={r['candidates']:<5} {ks}  calls={r['calls']} cost=${r['cost_usd']}")
        if r["unresolved_seeds"]:
            print(f"            seeds not found: {r['unresolved_seeds']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("case")
    ap.add_argument("--modes", nargs="+", default=["keyword", "seeds", "both"], choices=MODES)
    ap.add_argument("--limit", type=int, default=200, help="max keyword search results")
    ap.add_argument("--max-forward", type=int, default=200, help="max citing works per seed")
    args = ap.parse_args(argv)
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENALEX_API_KEY", "")
    if not key:
        print("OPENALEX_API_KEY is missing in .env (add it in the app sidebar).")
        return 1
    case = load_case(args.case)
    rep = run_case(case, oa.Client(key), args.modes, args.limit, args.max_forward)
    rep["run_date"] = time.strftime("%Y-%m-%d %H:%M")
    print_report(rep)
    out = ROOT / "eval" / "results" / f"{time.strftime('%Y%m%d_%H%M%S')}_discovery_{rep['name']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
