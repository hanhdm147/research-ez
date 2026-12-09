"""Shared helpers of the step 4 tests (docs/specs/step4-synthesis-screen.md). Not a test module."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

from core import db
from core import library_storage as library
from core import reader_matrix_store as mstore
from core import scout_store as store
from test_reader_matrix_store import _make_pdf_bytes, matrix_env  # noqa: F401  (fixture re-exported)

ROOT = Path(__file__).resolve().parent.parent

NAMES = {"char1": "Characteristic 1", "char2": "Characteristic 2", "lens": "Lens", "subcluster": "Sub-cluster",
         "cluster": "Cluster", "theory": "Theory"}


def add_paper(project_id: Optional[int], title: str, *, year: int = 2021, author: str = "Smith",
              pdf: bool = True, starred: bool = False, citekey: str = "") -> str:
    """One shortlist paper; with a project and a PDF it appears in the matrix grid."""
    paper = library.save_library_paper(title, year=year, authors=f"A. {author}")
    iid = paper["item_id"]
    conn = db.get_connection()
    conn.execute("UPDATE shortlist SET first_author = ? WHERE item_id = ?", (author, iid))
    conn.commit()
    conn.close()
    if project_id is not None:
        library.assign_papers_to_project([iid], project_id)
        if pdf:
            library.attach_pdf(iid, _make_pdf_bytes(f"Paper text of {title} {iid}"))
    if starred:
        store.set_item(iid, starred=1)
    if citekey:
        store.set_item(iid, citekey=citekey)
    return iid


def add_hyp(item_id: str, x: str, y: str, result: str, *, page: int = 3, quote: str = "") -> None:
    existing = [f for f in store.reader_fields(item_id) if f["field"] == "hypothesis"]
    fields = [{"field": "hypothesis", "text": f["text"], "label": f["label"], "result": f["result"], "x": f["x"],
               "y": f["y"], "page": f["page"], "quote": f["quote"], "verify": "verified"} for f in existing]
    fields.append({"field": "hypothesis", "text": f"{x} -> {y}", "label": f"H{len(fields) + 1}", "result": result,
                   "x": x, "y": y, "page": page, "quote": quote or f"{x} affects {y}.", "verify": "verified"})
    store.save_reader(item_id, fields)


def set_cell(table_id: int, role: str, item_id: str, text: str) -> None:
    from core import thematic_map as tm

    column_id = tm.get_roles(table_id)[role]
    mstore.upsert_matrix_cell(table_id, column_id, item_id, text, source="manual")


def thematic_table(project_id: int) -> int:
    from core import thematic_map as tm

    return tm.create_thematic_table(project_id, NAMES)


def row(item_id: str, **kw) -> Dict:
    """A map row for the pure functions (no database)."""
    base = {"item_id": item_id, "citation": f"Smith ({kw.get('year', 2021)})", "author": "Smith", "year": 2021,
            "char1": "", "char2": "", "lens": "", "subcluster": "", "cluster": "", "theory": "", "starred": False}
    base.update(kw)
    return base


def rows(spec: Iterable[tuple]) -> List[Dict]:
    """spec: (subcluster, cluster) pairs, one per paper."""
    return [row(f"p{i}", subcluster=s, cluster=c) for i, (s, c) in enumerate(spec)]
