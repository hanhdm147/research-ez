"""Tests for core/pdf_mark.py: the quote is boxed in yellow on the PDF page image.

A small PDF is made with PyMuPDF in a temporary folder (no real paper, no API).
Checks: exact quote, a quote broken over two lines with a hyphen and a Unicode minus, a quote that
is not on the page, the zoomed image, the PDF file is not changed, and the evidence dialog of the
interface shows the zoom when the paper's PDF exists.

Run from the project root:  python -m pytest tests/test_pdf_mark.py -q
"""

import hashlib
import os
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from core.pdf_mark import find_quote_rects, norm, render_marked_page  # noqa: E402

LINES = [
    "Results. Training increases sales by 12 percent in all",           # y = 100
    "stores of the chain (H1: beta = 0.41, p < 0.001). Price has no",   # y = 116
    "significant effect on turn-",                                       # y = 132
    "over in this sample (H2: beta = −0.05, p > 0.05).",            # y = 148
    "Discussion follows on the next lines of the page.",                 # y = 164
]


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "made_up.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(LINES):
        page.insert_text((72, 100 + 16 * i), line, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def _page(path):
    doc = pymupdf.open(path)
    return doc, doc[0]


def test_norm_unifies_dashes_and_case():
    assert norm("Turn−Over  (H2:") == "turn-over h2"
    assert norm("ﬁrm") == "firm"


def test_exact_quote_is_found_on_its_line(pdf):
    doc, page = _page(pdf)
    rects = find_quote_rects(page, "Training increases sales by 12 percent")
    assert len(rects) == 1
    assert 85 < rects[0].y1 < 105 and rects[0].x0 > 100   # first line, after "Results."
    doc.close()


def test_quote_over_a_line_break_with_hyphen_and_minus(pdf):
    doc, page = _page(pdf)
    # the quote of the AI joins the hyphenated word and uses an ASCII minus
    quote = "Price has no significant effect on turnover in this sample (H2: beta = -0.05, p > 0.05)"
    rects = find_quote_rects(page, quote)
    ys = sorted(round(r.y1) for r in rects)
    assert len(rects) == 3, rects          # one box per line: lines 2, 3 and 4
    assert ys[0] < 120 and ys[-1] > 140
    assert all(r.y0 > 95 for r in rects)   # nothing on line 1
    doc.close()


def test_quote_not_on_the_page(pdf):
    doc, page = _page(pdf)
    assert find_quote_rects(page, "Trust in algorithms grows with repeated exposure to advice") == []
    assert find_quote_rects(page, "short") == []
    doc.close()


def test_render_marks_and_zooms_without_changing_the_file(pdf):
    before = hashlib.sha256(pdf.read_bytes()).hexdigest()
    full, crop, found = render_marked_page(str(pdf), 1, "Training increases sales by 12 percent")
    assert found and full.startswith(b"\x89PNG") and crop.startswith(b"\x89PNG")
    # the yellow box is in the image: some pixels are yellow (red and green high, blue low)
    pix = pymupdf.Pixmap(crop)
    samples = pix.samples
    n = pix.n
    yellow = sum(1 for i in range(0, len(samples), n)
                 if samples[i] > 200 and samples[i + 1] > 180 and samples[i + 2] < 170)
    assert yellow > 200
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == before
    # not found: the page without boxes and no zoom
    full, crop, found = render_marked_page(str(pdf), 1, "A sentence that is not printed on this page at all")
    assert full and crop is None and not found
    assert render_marked_page(str(pdf), 9, "Training increases sales") is None


def test_evidence_dialog_shows_the_zoom(tmp_path, pdf, monkeypatch):
    import core.db as db
    sys.path.insert(0, str(ROOT / "tests"))
    from test_app_v2 import _app, _goto, fill_db
    from ui.v2.i18n import EN, V2_TEXT

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "mark.db"))
    db.init_db()
    fill_db()
    conn = db.get_connection()
    # Alpha_2020 has no file in data/papers: point original_path at the made-up PDF and give
    # row 1 a quote that is printed on its page 1
    conn.execute("UPDATE papers SET original_path = ? WHERE citekey = 'Alpha_2020'", (str(pdf),))
    conn.execute("UPDATE relationships SET page = 1, quote = ? WHERE citekey = 'Alpha_2020' AND row_no = 1",
                 ("Training increases sales by 12 percent in all",))
    conn.commit()
    conn.close()
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_review_view"] = "focus"
    at.session_state["v2_review_paper"] = "Alpha_2020"
    at.session_state["rv_filter_pills"] = []          # every row, not only the flagged ones (FB-11)
    _goto(at, "review")
    rid = next(r["id"] for r in db.list_relationships("Alpha_2020") if r["row_no"] == 1)
    at.session_state["rv_sel"] = rid
    at.run()
    at.button(key=f"rv_pdf_{rid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    captions = "\n".join(str(c.value) for c in at.caption)
    assert V2_TEXT[EN]["ev_zoom_caption"] in captions
    assert len(at.get("imgs")) >= 1 or len(at.get("image")) >= 1
