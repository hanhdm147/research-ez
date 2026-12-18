"""Tests for the review tab (step 4). No API call; uses a small made-up database.

Run from the project root:
    python tests/test_review_tab.py
Checks:
  1. core/review.py: changed cells are found correctly; the quote is marked on the page
  2. core/db.py: edits and approvals are saved; quote/page edits are checked again
  3. ui/classic_tools.py (Streamlit AppTest): the tab is there in 3 languages, shows the right summary,
     and the re-analysis pop-up warns about approved rows
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import pandas as pd  # noqa: E402

import core.db as db  # noqa: E402
from core.review import highlight_quote, review_changes, same_value  # noqa: E402

FAILED = []
PAGES = {1: "Title page of a made-up paper.",
         2: "Results. We find that training increases sales by 12 percent in all stores. "
            "The effect of price on sales is not significant in this sample of firms.",
         3: "Discussion. Larger stores benefit more from the training program than small ones."}
QUOTES = ["We find that training increases sales by 12 percent in all stores.",
          "The effect of price on sales is not significant in this sample of firms.",
          "Larger stores benefit more from the training program than small ones."]


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def make_db() -> str:
    """A fresh database with one paper (3 pages, 3 relationships), checked like the app does."""
    path = str(Path(tempfile.mkdtemp()) / "test.db")
    db.DB_PATH = path
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, first_author, year, title) "
                 "VALUES ('Fake_2020', 'Fake_2020.pdf', 'Fake', 2020, 'A made-up paper')")
    conn.executemany("INSERT INTO pages (citekey, page_number, text) VALUES ('Fake_2020', ?, ?)",
                     list(PAGES.items()))
    conn.commit()
    conn.close()
    rel = dict(hypothesis_id="NA", iv_measure="m", dv_measure="m", mediator=None, moderator=None,
               relation_type="causal", structural_role="direct", estimator="OLS",
               is_main_or_robustness="main")
    rels = [dict(rel, iv="Training", dv="Sales", functional_form="linear_positive", page=2, quote=QUOTES[0]),
            dict(rel, iv="Price", dv="Sales", functional_form="not_significant", page=2, quote=QUOTES[1]),
            dict(rel, iv="Store size", dv="Training benefit", functional_form="linear_positive",
                 page=2, quote=QUOTES[2])]  # stated p.2, really on p.3 -> PAGE_FIXED
    data = {"citekey": "Fake_2020", "tested_relationships": rels,
            "paper_info": {"title": "A made-up paper", "year": 2020, "country_or_context": "x",
                           "sample_size": "x", "main_method": "OLS", "base_theories": []}}
    db.mark_extracted("Fake_2020", json.dumps(data))
    # FB-11: mark_extracted approves unflagged rows at once; these tests start from "nothing approved"
    conn = db.get_connection()
    conn.execute("UPDATE relationships SET approved = 0")
    conn.commit()
    conn.close()
    return path


def rows():
    return {r["row_no"]: r for r in db.list_relationships("Fake_2020")}


# ------------------------------------------------------------------ 1. core/review.py
def test_review_helpers():
    check("1a. None, NaN, '' and spaces count as the same empty value",
          same_value(None, float("nan")) and same_value("", None) and same_value("  ", None))
    check("1b. 5 and 5.0, True and 1 count as the same", same_value(5, 5.0) and same_value(True, 1))
    check("1c. different text is a change", not same_value("Sales", "Revenue"))
    orig = pd.DataFrame({"approved": [False, False, True], "iv": ["A", "B", None], "page": [2, 3, 4]},
                        index=[10, 11, 12])
    edited = orig.copy()
    edited.at[10, "approved"] = True
    edited.at[11, "iv"] = "B2"
    edited.at[12, "iv"] = ""            # None -> '' is not a change
    edited = edited.loc[[12, 10, 11]]   # another order, as after a filter
    ch = review_changes(orig, edited, ["approved", "iv", "page"])
    check("1d. only the changed cells are reported, matched by id",
          ch == {10: {"approved": True}, 11: {"iv": "B2"}}, str(ch))
    html_box, found = highlight_quote(PAGES[2], "we find that training increases\nsales by 12 percent")
    check("1e. quote is marked on the page (case and line breaks ignored)",
          found and "<mark>We find that training increases sales by 12 percent</mark>" in html_box, html_box[:200])
    _, found2 = highlight_quote(PAGES[2], "A sentence that is nowhere in this page at all.")
    check("1f. no mark when the quote is not on the page", not found2)
    box3, _ = highlight_quote("x <script>alert(1)</script> y", "nothing")
    check("1g. page text is HTML-escaped", "<script>" not in box3 and "&lt;script&gt;" in box3)


# ------------------------------------------------------------------ 2. core/db.py
def test_db():
    make_db()
    r = rows()
    check("2a. made-up paper checked like in the app: VERIFIED, VERIFIED, PAGE_FIXED",
          [r[i]["verify_status"] for i in (1, 2, 3)] == ["VERIFIED", "VERIFIED", "PAGE_FIXED"],
          str([r[i]["verify_status"] for i in (1, 2, 3)]))

    res = db.update_relationships({r[1]["id"]: {"approved": True}})
    r = rows()
    check("2b. approving only: saved, source stays 'app', no re-check",
          r[1]["approved"] == 1 and r[1]["source"] == "app" and res == {"updated": 1, "rechecked": 0}, str(res))

    res = db.update_relationships({r[2]["id"]: {"iv": "Product price", "functional_form": "linear_negative",
                                                "citekey": "Hacked_2000", "verify_status": "VERIFIED"}})
    r = rows()
    check("2c. edit saved and marked source = 'edited'",
          r[2]["iv"] == "Product price" and r[2]["functional_form"] == "linear_negative"
          and r[2]["source"] == "edited", str((r[2]["iv"], r[2]["source"])))
    check("2d. columns that may not be edited are ignored (citekey stays)",
          r[2]["citekey"] == "Fake_2020")

    db.update_relationships({r[2]["id"]: {"quote": "A quote that the paper never wrote anywhere."}})
    check("2e. wrong quote -> checked again -> UNVERIFIED", rows()[2]["verify_status"] == "UNVERIFIED",
          rows()[2]["verify_status"])
    res = db.update_relationships({r[2]["id"]: {"quote": QUOTES[1]}})
    check("2f. correct quote again -> VERIFIED", rows()[2]["verify_status"] == "VERIFIED" and res["rechecked"] == 1,
          str((rows()[2]["verify_status"], res)))
    db.update_relationships({r[3]["id"]: {"page": 3.0}})
    check("2g. page fixed by the user -> checked again -> VERIFIED on p.3",
          (rows()[3]["verify_status"], rows()[3]["page"]) == ("VERIFIED", 3), str((rows()[3]["verify_status"], rows()[3]["page"])))

    db.update_relationships({r[2]["id"]: {"quote": "Nowhere to be found in this made-up paper, sorry."}})
    n = db.approve_verified("Fake_2020")
    r = rows()
    check("2h. 'approve all matched' ticks VERIFIED/PAGE_FIXED rows only",
          n == 1 and [r[i]["approved"] for i in (1, 2, 3)] == [1, 0, 1], str((n, [r[i]["approved"] for i in (1, 2, 3)])))
    check("2i. count_approved", db.count_approved() == {"Fake_2020": 2}, str(db.count_approved()))
    check("2j. get_page_text", db.get_page_text("Fake_2020", 3) == PAGES[3] and db.get_page_text("Fake_2020", 9) is None)


# ------------------------------------------------------------------ 3. ui/classic_tools.py
def test_app():
    from streamlit.testing.v1 import AppTest
    make_db()
    db.approve_verified("Fake_2020")  # 3 approved rows
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    check("3a. app runs without error", not at.exception, str([e.value for e in at.exception]))
    labels = [t.label for t in at.tabs]
    check("3b. review tab is the 4th tab", len(labels) >= 4 and labels[3] == "✅ Duyệt quan hệ", str(labels))
    summary = [m.value for m in at.markdown if "quan hệ ·" in m.value]
    check("3c. summary of the made-up paper", summary and summary[0].startswith("**3** quan hệ")
          and "✅ 3 đã duyệt" in summary[0], str(summary))
    for i, expected in ((1, "✅ Review Relationships"), (2, "✅ 審核關係")):
        at.radio[0].set_value(list(at.radio[0].options)[i]).run()
        check(f"3d. tab label in language {i + 1}", [t.label for t in at.tabs][3] == expected and not at.exception,
              str([t.label for t in at.tabs][:3]))
    at.radio[0].set_value(list(at.radio[0].options)[0]).run()
    # re-analysis pop-up: needs a key to get past the "no key" message (nothing is sent)
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    at.text_input(key="an_typed").input("Fake_2020").run()
    btn = [b for b in at.button if b.label.startswith("🚀") or "phân tích" in b.label.lower()]
    if btn:
        btn[0].click().run()
        warns = [w.value for w in at.warning]
        check("3e. re-analysis pop-up warns: 3 approved rows will be lost",
              any("3 dòng đã duyệt" in w for w in warns), str(warns))
    else:
        check("3e. analyze button found", False, str([b.label for b in at.button]))
    os.environ.pop("OPENROUTER_API_KEY", None)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_review_helpers()
    test_db()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
