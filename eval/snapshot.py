"""Save the current extraction of every paper to eval/output/<label>/<citekey>.json.

Run from the project root, BEFORE re-extracting with a new prompt, so the old
results are kept for comparison (the app overwrites extraction_json):
    python eval/snapshot.py v1_baseline
    ... re-extract the papers in the app ...
    python eval/snapshot.py v2_prompt
Each file holds the extraction JSON plus the quote-check labels of its rows.
"""

import json
import sqlite3
import sys
from pathlib import Path

DB_PATH = "research_gap.db"


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python eval/snapshot.py <label>   e.g. v1_baseline")
        return
    out_dir = Path("eval") / "output" / sys.argv[1]
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    papers = conn.execute(
        "SELECT citekey, extracted_at, extraction_json FROM papers WHERE extraction_json IS NOT NULL"
    ).fetchall()
    for p in papers:
        data = json.loads(p["extraction_json"])
        checks = conn.execute(
            """SELECT row_no, verify_status, verify_score, verified_page FROM relationships
               WHERE citekey = ? ORDER BY row_no""", (p["citekey"],)
        ).fetchall()
        data["_snapshot"] = {
            "label": sys.argv[1],
            "extracted_at": p["extracted_at"],
            "quote_checks": [dict(r) for r in checks],
        }
        (out_dir / f"{p['citekey']}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  saved {p['citekey']} ({len(data.get('tested_relationships', []))} relationships)")
    conn.close()
    print(f"Done: {len(papers)} paper(s) -> {out_dir}")


if __name__ == "__main__":
    main()
