"""Show how the last extraction of a paper was made, and its first quotes.

Run from the project root:
    python eval/show_run_info.py Park_2019
"""

import json
import sqlite3
import sys

DB_PATH = "research_gap.db"


def main() -> None:
    sys.stdout.reconfigure(errors="replace")  # a Windows console may not show every character
    if len(sys.argv) != 2:
        print("Usage: python eval/show_run_info.py <citekey>   e.g. Park_2019")
        return
    citekey = sys.argv[1]
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT extracted_at, extraction_json FROM papers WHERE citekey = ?",
                       (citekey,)).fetchone()
    conn.close()
    if not row or not row[1]:
        print(f"{citekey}: not analyzed yet (or citekey not found)")
        return
    data = json.loads(row[1])
    print(f"{citekey} - extracted at {row[0]}")
    print("run_info:", data.get("run_info") or "none (extracted before step 2a)")
    rels = data.get("tested_relationships", [])
    print(f"{len(rels)} relationships. First quotes:")
    for i, r in enumerate(rels[:3], start=1):
        print(f"  #{i} p.{r.get('page')}: {(r.get('quote') or '')[:80]}")


if __name__ == "__main__":
    main()
