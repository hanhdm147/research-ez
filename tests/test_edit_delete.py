"""Tests for editing / renaming / deleting a paper. No API call; made-up database.

Run from the project root:
    python tests/test_edit_delete.py
Checks:
  1. core/db.py: counts, DOI owner, edit details, rename (pages, relationships, approvals, PDF),
     refused IDs, delete (rows gone, PDF moved, other papers untouched)
  2. ui/classic_tools.py (AppTest): ✏️ and 🗑️ buttons, delete pop-up counts, edit pop-up values
     (clicks inside a pop-up are checked in a real browser: AppTest cannot rerun a pop-up alone)
The app test uses the made-up IDs Zzedit_1901 / Zzother_1902 and removes its files at the end,
so it never touches your real papers.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def add_paper(key, doi, n_pages=2, rels=((1, 1), (2, 0)), papers_dir=None):
    """A paper with pages and relationships (row_no, approved); optional PDF file."""
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, doi, title, year) VALUES (?, ?, ?, ?, 2020)",
                 (key, f"{key}.pdf", doi, f"Title of {key}"))
    conn.executemany("INSERT INTO pages (citekey, page_number, text) VALUES (?, ?, ?)",
                     [(key, i, f"page {i} of {key}") for i in range(1, n_pages + 1)])
    conn.executemany("INSERT INTO relationships (citekey, row_no, iv, dv, approved, quote, page, verify_status) "
                     "VALUES (?, ?, 'X', 'Y', ?, 'q', 1, 'VERIFIED')", [(key, r, a) for r, a in rels])
    conn.commit()
    conn.close()
    if papers_dir:
        Path(papers_dir).mkdir(parents=True, exist_ok=True)
        (Path(papers_dir) / f"{key}.pdf").write_bytes(b"%PDF-1.4 test " + key.encode())


def count(table, key):
    conn = sqlite3.connect(db.DB_PATH)
    n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE citekey = ?", (key,)).fetchone()[0]
    conn.close()
    return n


# ------------------------------------------------------------------ 1. db
def test_db():
    tmp = Path(tempfile.mkdtemp())
    db.DB_PATH = str(tmp / "t.db")
    papers, deleted = tmp / "papers", tmp / "deleted"
    db.init_db()
    add_paper("Kim_2024", "10.1000/a", papers_dir=papers)
    add_paper("Other_2020", "10.1000/b", rels=((1, 0),), papers_dir=papers)

    check("1a. counts", db.paper_counts("Kim_2024") == {"pages": 2, "relationships": 2, "approved": 1},
          str(db.paper_counts("Kim_2024")))
    check("1b. DOI owner (any case), own paper excluded",
          db.doi_owner("10.1000/A") == "Kim_2024" and db.doi_owner("10.1000/a", except_citekey="Kim_2024") is None)
    db.update_paper_info("Kim_2024", "New title", "Kim, T.", 2023, "SMJ", "10.1000/c")
    p = db.get_paper("Kim_2024")
    check("1c. details saved", (p["title"], p["authors"], p["year"], p["journal"], p["doi"]) ==
          ("New title", "Kim, T.", 2023, "SMJ", "10.1000/c"), str(p))

    for bad in ("", "Kim 2023", "Kim/2023", "Kìm_2023"):
        try:
            db.rename_paper("Kim_2024", bad, papers)
            check(f"1d. bad ID refused: {bad!r}", False)
        except ValueError as e:
            check(f"1d. bad ID refused: {bad!r}", str(e) == "bad_id", str(e))
    try:
        db.rename_paper("Kim_2024", "other_2020", papers)
        check("1e. ID already used (any case) refused", False)
    except ValueError as e:
        check("1e. ID already used (any case) refused", str(e) == "id_taken")

    res = db.rename_paper("Kim_2024", "Kim_2023", papers)
    conn = sqlite3.connect(db.DB_PATH)
    appr = conn.execute("SELECT row_no, approved FROM relationships WHERE citekey='Kim_2023' ORDER BY row_no").fetchall()
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    conn.close()
    check("1f. rename counts", res == {"pages": 2, "relationships": 2}, str(res))
    check("1g. nothing left under the old ID", sum(count(t, "Kim_2024") for t in ("papers", "pages", "relationships")) == 0)
    check("1h. pages and relationships under the new ID, approvals kept",
          count("pages", "Kim_2023") == 2 and appr == [(1, 1), (2, 0)], str(appr))
    check("1i. PDF renamed, pdf_filename updated",
          (papers / "Kim_2023.pdf").exists() and not (papers / "Kim_2024.pdf").exists()
          and db.get_paper("Kim_2023")["pdf_filename"] == "Kim_2023.pdf")
    check("1j. foreign keys still consistent", fk == [], str(fk))
    check("1k. same ID -> nothing to do", db.rename_paper("Kim_2023", "Kim_2023", papers) == {"pages": 0, "relationships": 0})

    res = db.delete_paper("Kim_2023", papers, deleted)
    check("1l. delete returns counts", (res["pages"], res["relationships"], res["approved"]) == (2, 2, 1), str(res))
    check("1m. all rows of the paper gone",
          sum(count(t, "Kim_2023") for t in ("papers", "pages", "relationships")) == 0)
    check("1n. PDF moved to the deleted folder, not destroyed",
          res["pdf"] and Path(res["pdf"]).exists() and Path(res["pdf"]).parent == deleted
          and not (papers / "Kim_2023.pdf").exists())
    check("1o. the other paper is untouched",
          count("papers", "Other_2020") == 1 and count("pages", "Other_2020") == 2
          and (papers / "Other_2020.pdf").exists())
    res2 = db.delete_paper("Other_2020", papers / "nowhere", deleted)
    check("1p. delete without a PDF file works", res2["pdf"] is None and count("papers", "Other_2020") == 0)


# ------------------------------------------------------------------ 2. APP
def test_app():
    from streamlit.testing.v1 import AppTest
    papers, deleted = ROOT / "data" / "papers", ROOT / "data" / "deleted"
    made = []
    for key in ("Zzedit_1901", "Zzother_1902", "Zzrenamed_1901"):
        assert not (papers / f"{key}.pdf").exists(), f"test file name {key}.pdf already used"
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    add_paper("Zzedit_1901", "10.1000/zz1", papers_dir=papers)
    add_paper("Zzother_1902", "10.1000/zz2", papers_dir=papers)
    made += [papers / "Zzedit_1901.pdf", papers / "Zzother_1902.pdf", papers / "Zzrenamed_1901.pdf"]
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        keys = [b.key for b in at.button if b.key]
        check("2a. ✏️ and 🗑️ for each paper", all(k in keys for k in
              ("edit_Zzedit_1901", "del_Zzedit_1901", "edit_Zzother_1902", "del_Zzother_1902")), str(keys))

        at.button(key="del_Zzother_1902").click().run()
        body = [m.value for m in at.markdown if "Zzother_1902" in m.value and "1 dòng đã duyệt" in m.value]
        check("2b. delete pop-up shows the counts (2 pages, 2 relationships, 1 approved)",
              body and "2 trang" in body[0] and "2 quan hệ" in body[0], str(body))
        # Clicks INSIDE a pop-up cannot be simulated by AppTest (a pop-up reruns on its own in the
        # browser, AppTest always reruns the whole page). Those clicks were checked in a real
        # browser; here we check that the edit pop-up opens with the paper's current values.
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        at.button(key="edit_Zzedit_1901").click().run()
        check("2c. edit pop-up opens with the current ID, title and DOI",
              at.text_input(key="ed_id_Zzedit_1901").value == "Zzedit_1901"
              and at.text_input(key="ed_t_Zzedit_1901").value == "Title of Zzedit_1901"
              and at.text_input(key="ed_d_Zzedit_1901").value == "10.1000/zz1")
        check("2d. app runs without error", not at.exception, str([e.value for e in at.exception]))
    finally:
        for f in made:
            Path(f).unlink(missing_ok=True)
        if deleted.exists() and not any(deleted.iterdir()):
            shutil.rmtree(deleted)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_db()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
