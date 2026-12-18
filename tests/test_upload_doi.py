"""Tests for "every paper needs a DOI" at upload and the separate Find Papers tab.
No real API call (Crossref is faked); uses a small made-up database.

Run from the project root:
    python tests/test_upload_doi.py
Checks:
  1. core/paper_id.find_doi_by_title: sure match, unsure match, nothing found, errors
  2. APP.check_pending_dois logic (✅ / ❌ / ⚠️), DOI cleaned
  3. ui/classic_tools.py (AppTest): tab order, save blocked without DOI, saved with a clean DOI,
     duplicate DOI blocked, "Find DOI from title" fills the DOI, seed paper picked from the library
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import fitz  # noqa: E402  (PyMuPDF)
import requests  # noqa: E402

import core.db as db  # noqa: E402
import core.paper_id as pid  # noqa: E402

FAILED = []
TITLE = "Decision authority and the returns to algorithms"


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


class FakeResp:
    def __init__(self, status, data):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.params = resp, exc, None

    def get(self, url, params=None, timeout=None):
        self.params = params
        if self.exc:
            raise self.exc
        return self.resp


def crossref(*items):
    return FakeResp(200, {"message": {"items": [{"DOI": d, "title": [t]} for d, t in items]}})


# ------------------------------------------------------------------ 1. Crossref title search
def test_find_doi():
    sess = FakeSession(crossref(("10.1002/SMJ.3569", TITLE), ("10.1/other", "Something else")))
    got = pid.find_doi_by_title(TITLE, session=sess)
    check("1a. exact title -> sure, DOI lower case", got and got["sure"] and got["doi"] == "10.1002/smj.3569", str(got))
    check("1b. query.bibliographic sent, 3 rows", sess.params["query.bibliographic"] == TITLE and sess.params["rows"] == 3)
    got = pid.find_doi_by_title(TITLE, session=FakeSession(crossref(("10.9/x", "Algorithms in decision making: a review"))))
    check("1c. different title -> not sure", got and not got["sure"] and got["similarity"] < 90, str(got))
    check("1d. no items -> None", pid.find_doi_by_title(TITLE, session=FakeSession(crossref())) is None)
    check("1e. HTTP error -> None", pid.find_doi_by_title(TITLE, session=FakeSession(FakeResp(503, {}))) is None)
    check("1f. network error -> None",
          pid.find_doi_by_title(TITLE, session=FakeSession(exc=requests.ConnectionError("down"))) is None)
    check("1g. too short title -> None, no call", pid.find_doi_by_title("Short", session=FakeSession(exc=AssertionError())) is None)


# ------------------------------------------------------------------ helpers for the app
def tiny_pdf_bytes(text_on_page: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text_on_page)
    data = doc.tobytes()
    doc.close()
    return data


def fresh_db(with_paper_doi=None):
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "t.db")
    db.init_db()
    if with_paper_doi:
        conn = db.get_connection()
        conn.execute("INSERT INTO papers (citekey, pdf_filename, doi, title) VALUES "
                     "('Old_2020', 'Old_2020.pdf', ?, 'An old paper in the library')", (with_paper_doi,))
        conn.commit()
        conn.close()


def pending_row(name, doi, data):
    # a name no real paper will have, so the test never overwrites one of your PDFs in data/papers
    return {"journal": "J", "year": 1901, "title": TITLE, "authors": "Zztestpaper, T.", "citekey": "Zztestpaper_1901",
            "first_author": "Zztestpaper", "file": name, "doi": doi, "source": "gemini", "sha256": pid.file_sha256(data)}


def app_with_pending(rows, bytes_by_hash):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90)
    at.session_state["pending"] = rows
    at.session_state["pending_bytes"] = bytes_by_hash
    at.session_state["pending_originals"] = {}
    return at.run()


def save_button(at):
    return next(b for b in at.button if b.label.startswith("💾 Lưu vào thư viện"))


# ------------------------------------------------------------------ 2 + 3. APP
def test_app():
    from streamlit.testing.v1 import AppTest
    papers_dir = ROOT / "data" / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)

    fresh_db()
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    labels = [t.label for t in at.tabs]
    check("3a. app runs; Find Papers is the 2nd tab", not at.exception and labels[1] == "🔎 Tìm tài liệu", str(labels))
    check("3b. Manage Papers tab no longer holds the search box",
          "sb_run" not in [b.key for b in at.tabs[0].button if b.key])

    data = tiny_pdf_bytes("A made-up paper for the DOI test.")
    h = pid.file_sha256(data)

    # missing DOI -> blocked
    at = app_with_pending([pending_row("a.pdf", "", data)], {h: data})
    check("3c. missing DOI: ❌ status and save button disabled",
          at.session_state["pending"][0]["doi_status"] == "❌" and save_button(at).disabled, str(at.session_state["pending"][0].get("doi_status")))
    check("3d. clear error message", any("Thiếu hoặc sai DOI" in e.value and "a.pdf" in e.value for e in at.error),
          str([e.value for e in at.error]))

    # "Find DOI from title" (Crossref faked through core.paper_id)
    real_find = pid.find_doi_by_title
    pid.find_doi_by_title = lambda title, session=None: {"doi": "10.1002/smj.3569", "title": TITLE,
                                                          "similarity": 100.0, "sure": True}
    try:
        btn = next(b for b in at.button if b.label.startswith("🔎 Tìm DOI theo tiêu đề"))
        btn.click().run()
    finally:
        pid.find_doi_by_title = real_find
    row = at.session_state["pending"][0]
    check("3e. Find DOI filled it and the row turned ✅", row["doi"] == "10.1002/smj.3569" and row["doi_status"] == "✅", str(row))
    check("3f. save button enabled now", not save_button(at).disabled)

    # valid DOI given as a URL in upper case -> saved clean
    fresh_db()
    at = app_with_pending([pending_row("b.pdf", "https://doi.org/10.1002/SMJ.3569", data)], {h: data})
    check("3g. DOI cleaned in the table", at.session_state["pending"][0]["doi"] == "10.1002/smj.3569")
    assert not (papers_dir / "Zztestpaper_1901.pdf").exists(), "test file name already used"
    save_button(at).click().run()
    saved = [(p["citekey"], p.get("doi")) for p in db.list_papers()]
    conn = db.get_connection()
    doi_in_db = conn.execute("SELECT doi FROM papers").fetchall()
    conn.close()
    check("3h. paper saved with the clean DOI", len(saved) == 1 and doi_in_db == [("10.1002/smj.3569",)], str(doi_in_db))
    (papers_dir / f"{saved[0][0]}.pdf").unlink(missing_ok=True)  # clean up the test PDF

    # DOI already in the library -> ⚠️ and blocked
    fresh_db(with_paper_doi="10.1002/smj.3569")
    at = app_with_pending([pending_row("c.pdf", "10.1002/smj.3569", data)], {h: data})
    check("3i. DOI already in library: ⚠️ and blocked",
          at.session_state["pending"][0]["doi_status"] == "⚠️" and save_button(at).disabled)
    # same DOI twice in one batch
    fresh_db()
    data2 = tiny_pdf_bytes("Another made-up paper.")
    rows = [pending_row("d.pdf", "10.1000/x", data), pending_row("e.pdf", "10.1000/X", data2)]
    at = app_with_pending(rows, {h: data, pid.file_sha256(data2): data2})
    check("3j. same DOI twice in a batch: both ⚠️",
          [r["doi_status"] for r in at.session_state["pending"]] == ["⚠️", "⚠️"])

    # Find Papers tab: seed from the library
    fresh_db(with_paper_doi="10.1002/smj.3569")
    os.environ["OPENALEX_API_KEY"] = "test-key"
    real_get = requests.Session.get
    requests.Session.get = lambda self, url, params=None, timeout=None: FakeResp(
        200, {"rate_limit": {"daily_budget_usd": 1, "daily_remaining_usd": 1}})
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        sel = at.selectbox(key="sb_lib")
        check("3k. seed picker lists library papers with a DOI", "Old_2020" in sel.options[1], str(sel.options))
        sel.select_index(1).run()
        check("3l. typed DOI box locked when a library paper is chosen", at.text_input(key="sb_doi").disabled)
    finally:
        requests.Session.get = real_get
        os.environ.pop("OPENALEX_API_KEY", None)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_find_doi()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
