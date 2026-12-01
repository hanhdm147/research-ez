"""Show the quote check result of every relationship (step 2).

Run from the project root (with the app's .venv active):
    python check_verify.py            # show labels (rows not checked yet are checked first)
    python check_verify.py --repair   # repair broken characters (e.g. "Î²" -> "β"), then show
    python check_verify.py --recheck  # check ALL quotes again (after core/verify.py changed)
Both options can be used together. Approvals are never changed.
"""

import sys
from collections import Counter

from core.db import init_db, list_relationships, recheck_quotes, repair_broken_characters

ICON = {"VERIFIED": "OK  ", "PAGE_FIXED": "FIX ", "UNVERIFIED": "??  ", None: "--  "}


def main() -> None:
    sys.stdout.reconfigure(errors="replace")  # a Windows console may not show every character
    init_db()
    before = {r["id"]: r["verify_status"] for r in list_relationships()}
    if "--repair" in sys.argv:
        fixed = repair_broken_characters()
        print("Repaired broken characters:", fixed or "nothing to repair")
    if "--recheck" in sys.argv:
        print("Quotes checked again:", recheck_quotes())

    rows = list_relationships()
    for r in rows:
        moved = (f" (AI said p.{r['page']} -> found on p.{r['verified_page']})"
                 if r["verify_status"] == "PAGE_FIXED" else f" p.{r['page']}")
        changed = (f"   <- was {before.get(r['id'])}"
                   if before.get(r["id"]) not in (None, r["verify_status"]) else "")
        print(f"{ICON.get(r['verify_status'], '--  ')}[{r['citekey']} #{r['row_no']}] "
              f"score {r['verify_score']}{moved} | {(r['quote'] or '')[:70]}{changed}")
    print("\nSummary:", dict(Counter(r["verify_status"] for r in rows)))
    if any(r["verify_status"] is None for r in rows):
        print("Some rows are not checked: is rapidfuzz installed?  pip install rapidfuzz")


if __name__ == "__main__":
    main()
