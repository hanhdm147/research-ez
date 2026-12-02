"""Extract papers with the CURRENT prompt and save the result as a snapshot, without
touching the database (extraction_json, relationships and review marks stay as they are).

Run from the project root (uses the keys and models saved from the sidebar in .env):
    python eval/extract_to_snapshot.py v4_try1 Li_2026 Kim_2023 Knight_2026
    python eval/run_eval.py v4_try1 --papers Li_2026,Kim_2023,Knight_2026
The paper must already be uploaded (its pages are in the database).
Each file eval/output/<label>/<citekey>.json has the same shape as eval/snapshot.py writes,
so eval/run_eval.py can compare it with other labels. A paper that fails is reported and
skipped; the others still run. Every paper costs one or more real (free) API calls.
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv  # noqa: E402

from core.extract import extract_paper_data  # noqa: E402


def env_list(name: str) -> list:
    return [m.strip() for m in os.getenv(name, "").split(",") if m.strip()]


def run(label: str, citekeys: list, out_root: Path = ROOT / "eval" / "output", extract=extract_paper_data) -> dict:
    """Extract each paper and write <out_root>/<label>/<citekey>.json. Returns {citekey: rows or error}."""
    out_dir = out_root / label
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for key in citekeys:
        started = time.time()
        print(f"--- {key}: extracting ...", flush=True)
        try:
            result = extract(
                key,
                openrouter_models=env_list("OPENROUTER_MODELS") or None,
                gemini_models=None,  # main + fallback model from .env
                on_status=lambda code, params: None,
            )
        except Exception as e:  # keep going with the next paper
            print(f"    FAILED after {time.time() - started:.0f}s: {str(e)[:300]}")
            results[key] = f"error: {str(e)[:300]}"
            continue
        data = json.loads(result.model_dump_json())
        data["citekey"] = key
        data["_snapshot"] = {"label": label, "extracted_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                             "source": "eval/extract_to_snapshot.py"}
        (out_dir / f"{key}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        info = data.get("run_info") or {}
        n = len(data.get("tested_relationships", []))
        print(f"    {n} relationships, {info.get('provider')} / {info.get('model')}, "
              f"prompt {info.get('prompt_version')}, {time.time() - started:.0f}s")
        results[key] = n
    return results


def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    load_dotenv(ROOT / ".env", override=True)
    run(sys.argv[1], sys.argv[2:])


if __name__ == "__main__":
    main()
