"""Which free model reads key papers best? A small benchmark for the Key Paper Reader (04/12 stability review).

The list of free models is read live from OpenRouter (GET /api/v1/models: prompt and completion price "0",
text in / text out, context >= 100k); no model name is written in this file. Each model reads every PDF once
with the grounded reader (sentence ids, strict JSON schema where supported, temperature 0) and is scored on:

  ok            the call returned a usable answer (valid JSON that fits the schema)
  id_rate       share of fields whose sentence ids resolve to real PDF sentences (quote = exact PDF text)
  on_page_rate  share of fields shown as Verified (ids, or a raw quote repaired with >= 90)
  completeness  how many of motivation, rq, method, >= 1 hypothesis, >= 1 limitation, >= 1 future are filled (/6)
  seconds       wall time of the call
  rate_limited  1 when the provider answered 429

Free accounts allow 20 requests a minute and 50 a day (1,000 a day after buying 10 credits): the script
waits 4 s between calls and stops at --max-calls. Results: eval/results/<date>_models.csv, best first.

Usage (from the project root, .venv active; uses OPENROUTER_API_KEY from .env):
  python eval/eval_models.py papers/A.pdf papers/B.pdf papers/C.pdf --max-models 5
  python eval/eval_models.py A.pdf --models some/model:free other/model:free
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import llm, reader  # noqa: E402

FIELDS_WANTED = ("motivation", "rq", "method", "hypothesis", "limitation", "future")
MIN_CONTEXT = 100_000


def live_free_models() -> List[str]:
    """Free text models from the live OpenRouter list (routers and paid models excluded)."""
    out = []
    for m in llm._get_models():
        price = m.get("pricing") or {}
        arch = m.get("architecture") or {}
        if str(price.get("prompt")) != "0" or str(price.get("completion")) != "0":
            continue
        if not str(m.get("id", "")).endswith(":free"):
            continue    # only ':free' ids are ever sent by the app (nothing can be charged)
        if "text" not in (arch.get("input_modalities") or ["text"]) or "text" not in (arch.get("output_modalities") or ["text"]):
            continue
        if int(m.get("context_length") or 0) < MIN_CONTEXT:
            continue
        out.append(m["id"])
    # models that cannot turn their reasoning off are slow: try them last
    return sorted(out, key=lambda mid: llm.is_slow_reasoner(llm.model_caps(mid)))


def pdf_pages(path: str) -> Dict[int, str]:
    import pymupdf
    with pymupdf.open(path) as doc:
        return {i + 1: page.get_text("text") for i, page in enumerate(doc)}


def score(fields: List[Dict]) -> Dict:
    cited = [f for f in fields if f["field"] != "method"]
    n = max(1, len(cited))
    have = {f["field"] for f in fields if (f.get("text") or f.get("quote"))}
    return {"fields": len(fields),
            "id_rate": round(sum(1 for f in cited if f.get("ids")) / n, 3),
            "on_page_rate": round(sum(1 for f in cited if f.get("verify") in ("verified", "page_fixed", "repaired")) / n, 3),
            "completeness": sum(1 for k in FIELDS_WANTED if k in have)}


def run(pdfs: List[str], models: List[str], max_calls: int, pause: float) -> List[Dict]:
    rows, calls = [], 0
    for model in models:
        for pdf in pdfs:
            if calls >= max_calls:
                return rows
            calls += 1
            pages = pdf_pages(pdf)
            seen = {"429": 0}

            def on_status(code, params=None):
                pass

            def ask(prompt, schema, model=model):
                answer, _prov, used = llm.ask_json(prompt, schema, openrouter_models=[model], gemini_models=[],
                                                   on_status=on_status, grounded=True)
                ask.last = ("OpenRouter", used)
                return answer
            ask.last = None
            t0 = time.time()
            row = {"model": model, "pdf": Path(pdf).name, "ok": 0, "fields": 0, "id_rate": 0.0, "on_page_rate": 0.0,
                   "completeness": 0, "seconds": 0.0, "rate_limited": 0, "model_used": "", "error": ""}
            try:
                out = reader.read_paper(pages, Path(pdf).stem, ask, reader.read_toc(pdf))
                row.update(score(out["fields"]), ok=1, model_used=out.get("model") or "")
            except Exception as e:  # noqa: BLE001 - one model failing is a result, not a crash
                row["error"] = str(e)[:200]
                seen["429"] = int("429" in str(e))
            row["seconds"] = round(time.time() - t0, 1)
            row["rate_limited"] = seen["429"]
            rows.append(row)
            print(f"{model:55s} {row['pdf'][:28]:28s} ok={row['ok']} ids={row['id_rate']:.2f} "
                  f"on_page={row['on_page_rate']:.2f} complete={row['completeness']}/6 {row['seconds']}s "
                  f"{row['error'][:60]}", flush=True)
            time.sleep(pause)
    return rows


def ranked(rows: List[Dict]) -> List[Dict]:
    by: Dict[str, List[Dict]] = {}
    for r in rows:
        by.setdefault(r["model"], []).append(r)
    summary = []
    for model, rs in by.items():
        n = len(rs)
        summary.append({"model": model, "runs": n, "ok_rate": round(sum(r["ok"] for r in rs) / n, 3),
                        "id_rate": round(sum(r["id_rate"] for r in rs) / n, 3),
                        "on_page_rate": round(sum(r["on_page_rate"] for r in rs) / n, 3),
                        "completeness": round(sum(r["completeness"] for r in rs) / n, 2),
                        "seconds": round(sum(r["seconds"] for r in rs) / n, 1),
                        "rate_limited": sum(r["rate_limited"] for r in rs)})
    return sorted(summary, key=lambda s: (-s["ok_rate"], -s["on_page_rate"], -s["completeness"], s["seconds"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pdfs", nargs="+")
    ap.add_argument("--models", nargs="*", help="free model ids to test (default: the live free list)")
    ap.add_argument("--max-models", type=int, default=5)
    ap.add_argument("--max-calls", type=int, default=20, help="stay inside the free daily quota")
    ap.add_argument("--pause", type=float, default=4.0, help="seconds between calls (20 requests a minute)")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    models = args.models or live_free_models()[:args.max_models]
    print(f"{len(models)} models x {len(args.pdfs)} PDFs (max {args.max_calls} calls)")
    rows = run(args.pdfs, models, args.max_calls, args.pause)
    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    detail, rank = out_dir / f"{stamp}_models_runs.csv", out_dir / f"{stamp}_models.csv"
    for path, data in ((detail, rows), (rank, ranked(rows))):
        if data:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(data[0]))
                w.writeheader()
                w.writerows(data)
    print(f"ranked: {rank}")


if __name__ == "__main__":
    main()
