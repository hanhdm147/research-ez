# core/ingest.py
"""Step 1: read a PDF and store its text page by page in SQLite."""

from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 (new import name)
except ImportError:
    import fitz  # older PyMuPDF versions

from core.db import get_connection


def ingest_pdf(pdf_path: str, citekey: str, *, preserve_paper: bool = False) -> int:
    """Read a PDF and save its text page by page. Returns the number of pages."""
    pdf_file = Path(pdf_path)
    if not pdf_file.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_file.resolve()}")

    # FIX: Path(...).name works with both Windows "\" and Unix "/" paths.
    # The old code used pdf_path.split("/"), which breaks on Windows paths.
    filename = pdf_file.name

    conn = get_connection()
    c = conn.cursor()

    with fitz.open(pdf_file) as doc:  # FIX: the document is now closed after use
        page_count = len(doc)

        # Save paper record
        if preserve_paper:
            c.execute(
                """INSERT INTO papers (citekey, pdf_filename) VALUES (?, ?)
                   ON CONFLICT(citekey) DO UPDATE SET pdf_filename = excluded.pdf_filename""",
                (citekey, filename),
            )
        else:
            c.execute("INSERT OR REPLACE INTO papers (citekey, pdf_filename) VALUES (?, ?)",
                      (citekey, filename))

        # FIX: remove old pages of this paper first. In the old schema the pages
        # table had no key, so "INSERT OR REPLACE" never replaced anything and every
        # run of the test script added another full copy of the paper.
        # Duplicated pages made the prompt 2x, 3x, 4x longer -> 504 timeouts.
        c.execute("DELETE FROM pages WHERE citekey = ?", (citekey,))

        # Extract text page by page (page_number starts at 1 = PDF page order,
        # not the page number printed on the article)
        for i, page in enumerate(doc):
            text = page.get_text("text")
            c.execute(
                "INSERT INTO pages (citekey, page_number, text) VALUES (?, ?, ?)",
                (citekey, i + 1, text),
            )

    conn.commit()
    conn.close()
    print(f"Loaded {filename} ({citekey}): {page_count} pages into the database.")
    return page_count