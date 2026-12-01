"""Check the gold (answer key) files in eval/gold/ and write a review table.

Run from the project root:
    python eval/check_gold.py               # all files in eval/gold/
    python eval/check_gold.py Kim_2023      # one paper
For each file it checks:
  - required fields and allowed values (same values as core/schema.py)
  - unique gold_id
  - the quote is really on the stated PDF page (same check as the app: core/verify.py)
and writes eval/gold/<citekey>_review.csv (opens in Excel) so the rows are easy to review.
Exit code 1 if any file has an error, so it can be used before running the harness.
"""

import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.verify import verify_quote  # noqa: E402

GOLD_DIR = ROOT / "eval" / "gold"
DB_PATH = ROOT / "research_gap.db"

ALLOWED = {
    "priority": {"core", "optional"},
    "structural_role": {"direct", "mediation", "moderation"},
    "functional_form": {"linear_positive", "linear_negative", "not_significant", "nonlinear"},
    "relation_type": {"causal", "associational", "configurational"},
    "is_main_or_robustness": {"main", "robustness"},
}
REQUIRED_TEXT = ["gold_id", "iv", "dv", "quote"]
LIST_FIELDS = ["iv_aliases", "dv_aliases", "moderator_aliases"]
CSV_COLUMNS = ["gold_id", "priority", "structural_role", "iv", "moderator", "mediator", "dv",
               "functional_form", "is_main_or_robustness", "page", "quote_check", "evidence",
               "note", "quote"]


def load_pages(citekey: str) -> dict:
    if not DB_PATH.exists():
        return {}
    conn = sqlite3.connect(DB_PATH)
    pages = dict(conn.execute("SELECT page_number, text FROM pages WHERE citekey = ?", (citekey,)))
    conn.close()
    return pages


def check_file(path: Path) -> int:
    """Check one gold file, print problems, write the review CSV. Returns the number of errors."""
    errors, warnings = [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        print(f"ERROR {path.name}: not valid JSON ({e})")
        return 1
    citekey = data.get("citekey")
    rels = data.get("relationships")
    if not citekey or not isinstance(rels, list):
        print(f"ERROR {path.name}: needs 'citekey' and a 'relationships' list")
        return 1
    if path.stem != citekey:
        warnings.append(f"file name '{path.stem}' differs from citekey '{citekey}'")

    pages = load_pages(citekey)
    if not pages:
        warnings.append("no page text in the database for this citekey: quotes not checked")

    seen, out_rows = set(), []
    for i, r in enumerate(rels, start=1):
        gid = r.get("gold_id") or f"row {i}"
        for f in REQUIRED_TEXT:
            if not str(r.get(f) or "").strip():
                errors.append(f"{gid}: '{f}' is empty")
        for f, allowed in ALLOWED.items():
            if r.get(f) not in allowed:
                errors.append(f"{gid}: {f} = {r.get(f)!r} (allowed: {', '.join(sorted(allowed))})")
        for f in LIST_FIELDS:
            if not isinstance(r.get(f, []), list):
                errors.append(f"{gid}: '{f}' must be a list")
        if not isinstance(r.get("page"), int):
            errors.append(f"{gid}: page must be a whole number (PDF page)")
        if gid in seen:
            errors.append(f"{gid}: gold_id used twice")
        seen.add(gid)
        if r.get("structural_role") == "moderation" and not r.get("moderator"):
            errors.append(f"{gid}: moderation row without a moderator")
        if r.get("structural_role") == "mediation" and not r.get("mediator"):
            errors.append(f"{gid}: mediation row without a mediator")

        check = "-"
        if pages and isinstance(r.get("page"), int):
            status, score, found = verify_quote(r.get("quote"), r["page"], pages)
            check = f"{status} {score}" + (f" (p.{found})" if status == "PAGE_FIXED" else "")
            if status == "PAGE_FIXED":
                warnings.append(f"{gid}: quote found on p.{found}, not p.{r['page']}: fix 'page'")
            elif status == "UNVERIFIED":
                errors.append(f"{gid}: quote not found on p.{r['page']} (score {score}): copy it again from the PDF")
        out_rows.append({**{c: r.get(c, "") for c in CSV_COLUMNS}, "quote_check": check})

    csv_path = path.with_name(f"{citekey}_review.csv")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel shows β, × correctly
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(out_rows)

    core = sum(r.get("priority") == "core" for r in rels)
    print(f"\n{citekey}: {len(rels)} rows ({core} core, {len(rels) - core} optional), "
          f"status = {data.get('status', '?')}")
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    if not errors:
        print("  OK: format valid" + (", every quote found on its page" if pages else ""))
    print(f"  review table: {csv_path.relative_to(ROOT)}")
    return len(errors)


def main() -> None:
    sys.stdout.reconfigure(errors="replace")  # a Windows console may not show every character
    wanted = sys.argv[1:]
    files = sorted(p for p in GOLD_DIR.glob("*.json")
                   if not wanted or p.stem in wanted)
    if not files:
        print(f"No gold files found in {GOLD_DIR}" + (f" for {wanted}" if wanted else ""))
        sys.exit(1)
    total = sum(check_file(p) for p in files)
    print(f"\n{'ALL OK' if total == 0 else f'{total} error(s)'} in {len(files)} file(s)")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
