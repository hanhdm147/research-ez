"""Check the relationships table (step 1 of the DB work).

Run from the project root (with the app's .venv active):
    python check_relationships.py
It only reads the database (plus init_db, which creates the table and copies
relationships for papers that have an extraction but no rows yet).
"""

from core.db import count_relationships, init_db, list_relationships, sync_relationships_from_extractions


def main() -> None:
    init_db()  # creates the table if needed and fills it from extraction_json

    counts = count_relationships()
    print("=== Relationships per paper ===")
    for citekey, n in counts.items():
        print(f"  {citekey:<20} {n}")
    total = sum(counts.values())
    print(f"  {'TOTAL':<20} {total}")

    # Running the copy again must add nothing
    again = sync_relationships_from_extractions()
    print(f"\nSecond run added: {again or 'nothing'}  (expected: nothing)")
    print(f"Total after second run: {sum(count_relationships().values())}  (expected: {total})")

    print("\n=== First 3 rows ===")
    for r in list_relationships()[:3]:
        print(f"  [{r['citekey']} #{r['row_no']}] {r['iv']} -> {r['dv']} | "
              f"{r['functional_form']} | moderator: {r['moderator']} | p.{r['page']} | approved={r['approved']}")


if __name__ == "__main__":
    main()