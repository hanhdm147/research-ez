"""Repository and export service for Screen 3 (Key Paper Reader) synthesis matrix tables.

Pure Python + SQLite module with zero UI dependencies and zero AI calls (Package C1).
Manages per-project matrix tables (`4 fixed + n custom` columns, `1 <= n <= 16`),
cell upserts (overwrite and append modes with page references), and UTF-8-SIG CSV / Excel exports.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence

from core import db, scout_store
from core.pdf_text_clean import NOTE_SEPARATOR, merge_cell_text, page_markers, remove_from_cell
from core.sheet_safe import clean_cell, csv_cell

PASTEL_COLORS: List[str] = [
    "#FEF08A",
    "#BBF7D0",
    "#BFDBFE",
    "#FBCFE8",
    "#DDD6FE",
    "#FED7AA",
    "#99F6E4",
    "#E2E8F0",
]

MIN_CUSTOM_COLS = 1
MAX_CUSTOM_COLS = 16
FIXED_COLUMN_KEYS = ("stt", "title", "author_year", "journal")
VALID_SOURCES = ("manual", "ai_approved")

# Column preset codes only (no UI strings in core/; translated via rm_preset_* / rm_tpl_* in ui/v2/i18n_scout.py).
PRESET_MODES = ("tccm", "quant", "custom")
PRESET_COLUMN_CODES: Dict[str, tuple[str, ...]] = {
    "tccm": ("theory", "context", "characteristics", "method", "findings", "limitations"),
    "quant": ("hypotheses", "iv", "med_mod", "dv", "sample_data", "analysis_method", "limitations"),
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def pastel_color_for(index_zero_based: int) -> str:
    """Return the circular pastel hex color for custom column index 0..15 (columns 5..20)."""
    return PASTEL_COLORS[index_zero_based % len(PASTEL_COLORS)]


def preset_column_codes(mode: str) -> List[str]:
    """Return the semantic column codes for a quick-start template ('tccm' or 'quant')."""
    if mode not in PRESET_MODES:
        raise ValueError(f"Unknown matrix preset mode: {mode!r}")
    return list(PRESET_COLUMN_CODES.get(mode, ()))


@contextmanager
def _connect(*, write: bool = False) -> Iterator[sqlite3.Connection]:
    scout_store.ensure_tables()
    with closing(db.get_connection()) as conn:
        conn.row_factory = sqlite3.Row
        if write:
            conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            if write:
                conn.commit()
        except Exception:
            if write and conn.in_transaction:
                conn.rollback()
            raise


def _resolve_local_pdf(row: Dict[str, Any], papers_dir: Optional[Path] = None) -> Optional[Path]:
    """Return the verified local PDF Path if the file actually exists on disk, else None."""
    pdf_path_val = (row.get("pdf_path") or "").strip()
    if pdf_path_val:
        candidate = Path(pdf_path_val)
        if candidate.is_file():
            return candidate
    citekey = (row.get("citekey") or "").strip()
    if citekey:
        p_dir = Path(papers_dir) if papers_dir is not None else Path("data/papers")
        pdf_filename = (row.get("paper_pdf_filename") or "").strip() or f"{citekey}.pdf"
        for cand in (p_dir / pdf_filename, p_dir / f"{citekey}.pdf", row.get("paper_original_path")):
            if cand and Path(cand).is_file():
                return Path(cand)
    return None


def format_author_year(paper: Dict[str, Any]) -> str:
    """Format compact Author & Year metadata from a shortlist paper row."""
    authors_raw = (paper.get("authors") or "").strip()
    first = (paper.get("first_author") or "").strip()
    year = paper.get("year")
    author_part = first
    if authors_raw:
        parts = [p.strip() for p in authors_raw.replace(";", ",").split(",") if p.strip()]
        if not first and parts:
            author_part = parts[0]
        elif first:
            semi_parts = [p.strip() for p in authors_raw.split(";") if p.strip()]
            if len(semi_parts) == 2:
                s0 = semi_parts[0].split(",")[0].strip()
                s1 = semi_parts[1].split(",")[0].strip()
                author_part = f"{s0} & {s1}"
            elif len(semi_parts) > 2:
                s0 = semi_parts[0].split(",")[0].strip()
                author_part = f"{s0} et al."
    if not author_part:
        author_part = "?"
    return f"{author_part} ({year})" if year else author_part


def list_project_pdf_papers(
    project_id: int,
    *,
    starred_only: bool = False,
    papers_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return active papers in `project_id` that have a valid local PDF file on disk.

    Sorted with starred key papers (`starred DESC`) first, then most recently saved (`added_at DESC, item_id ASC`).
    """
    if project_id is None:
        return []
    sql = """
        SELECT s.*,
               p.pdf_filename AS paper_pdf_filename,
               p.original_path AS paper_original_path
        FROM shortlist s
        LEFT JOIN papers p ON p.citekey = s.citekey
        WHERE s.removed = 0 AND s.project_id = ?
    """
    params: List[Any] = [int(project_id)]
    if starred_only:
        sql += " AND COALESCE(s.starred, 0) = 1"
    sql += " ORDER BY COALESCE(s.starred, 0) DESC, COALESCE(s.added_at, '') DESC, s.item_id ASC"

    with _connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    valid: List[Dict[str, Any]] = []
    for row in rows:
        local_pdf = _resolve_local_pdf(row, papers_dir=papers_dir)
        if local_pdf is None:
            continue
        row["resolved_pdf_path"] = str(local_pdf)
        status = row.get("read_status") or "unread"
        if status == "reading" or status == "skimming":
            status = "skimmed"
        row["read_status"] = status
        row["starred"] = int(bool(row.get("starred")))
        for json_col in ("tier_badges", "badges", "read_pages"):
            raw = row.get(json_col)
            if isinstance(raw, str):
                try:
                    row[json_col] = json.loads(raw or "[]")
                except ValueError:
                    row[json_col] = []
            elif raw is None:
                row[json_col] = []
        row.pop("paper_pdf_filename", None)
        row.pop("paper_original_path", None)
        valid.append(row)
    return valid


def list_matrix_tables(project_id: int) -> List[Dict[str, Any]]:
    """List all matrix tables of `project_id` with `column_count` (n) and `filled_cell_count`."""
    if project_id is None:
        return []
    sql = """
        SELECT t.id,
               t.project_id,
               t.name,
               t.created_at,
               t.updated_at,
               (SELECT COUNT(*) FROM project_matrix_columns c WHERE c.table_id = t.id) AS column_count,
               (SELECT COUNT(*)
                FROM project_matrix_cells ce
                JOIN shortlist s ON s.item_id = ce.paper_id
                WHERE ce.table_id = t.id
                  AND s.removed = 0
                  AND s.project_id = t.project_id
                  AND TRIM(ce.content) != '') AS filled_cell_count
        FROM project_matrix_tables t
        WHERE t.project_id = ?
        ORDER BY t.id ASC
    """
    with _connect() as conn:
        return [dict(r) for r in conn.execute(sql, (int(project_id),)).fetchall()]


def get_matrix_table(table_id: int) -> Optional[Dict[str, Any]]:
    """Return one matrix table record with its ordered `columns` list, or None."""
    with _connect() as conn:
        t_row = conn.execute("SELECT * FROM project_matrix_tables WHERE id = ?", (int(table_id),)).fetchone()
        if t_row is None:
            return None
        cols = [
            dict(r)
            for r in conn.execute(
                "SELECT id, table_id, col_order, name, ai_hint, color_hex, created_at "
                "FROM project_matrix_columns WHERE table_id = ? ORDER BY col_order ASC, id ASC",
                (int(table_id),),
            ).fetchall()
        ]
        out = dict(t_row)
        out["columns"] = cols
        out["column_count"] = len(cols)
        return out


def _validate_table_inputs(name: str, columns: Sequence[Dict[str, Any]]) -> tuple[str, List[Dict[str, Any]]]:
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("table_name_required")
    if not isinstance(columns, Sequence) or not (MIN_CUSTOM_COLS <= len(columns) <= MAX_CUSTOM_COLS):
        raise ValueError(f"custom_column_count_out_of_range:{len(columns) if isinstance(columns, Sequence) else 0}")

    normalized: List[Dict[str, Any]] = []
    for idx, col in enumerate(columns):
        col_name = str(col.get("name") or "").strip()
        if not col_name:
            raise ValueError(f"column_name_required:{idx + 5}")
        ai_hint = str(col.get("ai_hint") or "").strip()
        color_hex = str(col.get("color_hex") or "").strip() or pastel_color_for(idx)
        col_id = col.get("id")
        normalized.append(
            {
                "id": int(col_id) if col_id is not None else None,
                "col_order": 5 + idx,
                "name": col_name,
                "ai_hint": ai_hint,
                "color_hex": color_hex,
            }
        )
    return clean_name, normalized


def create_matrix_table(project_id: int, name: str, columns: Sequence[Dict[str, Any]]) -> int:
    """Create a new synthesis matrix table for `project_id` with `1..16` custom columns (`col_order = 5..4+n`)."""
    clean_name, norm_cols = _validate_table_inputs(name, columns)
    now = _now()
    with _connect(write=True) as conn:
        proj = conn.execute("SELECT id FROM projects WHERE id = ?", (int(project_id),)).fetchone()
        if proj is None:
            raise ValueError(f"project_not_found:{project_id}")
        cur = conn.execute(
            "INSERT INTO project_matrix_tables (project_id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (int(project_id), clean_name, now, now),
        )
        table_id = int(cur.lastrowid)
        for col in norm_cols:
            conn.execute(
                "INSERT INTO project_matrix_columns (table_id, col_order, name, ai_hint, color_hex, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (table_id, col["col_order"], col["name"], col["ai_hint"], col["color_hex"], now),
            )
        return table_id


def update_matrix_table(table_id: int, name: str, columns: Sequence[Dict[str, Any]]) -> None:
    """Update table name and add/remove/rename/reorder custom columns (`<=16`), preserving cells of kept columns."""
    clean_name, norm_cols = _validate_table_inputs(name, columns)
    now = _now()
    with _connect(write=True) as conn:
        t_row = conn.execute("SELECT id FROM project_matrix_tables WHERE id = ?", (int(table_id),)).fetchone()
        if t_row is None:
            raise ValueError(f"table_not_found:{table_id}")

        existing_ids = {
            int(r["id"])
            for r in conn.execute(
                "SELECT id FROM project_matrix_columns WHERE table_id = ?",
                (int(table_id),),
            ).fetchall()
        }
        kept_ids = {c["id"] for c in norm_cols if c["id"] in existing_ids}
        to_delete = existing_ids - kept_ids
        for dead_id in to_delete:
            conn.execute(
                "DELETE FROM project_matrix_columns WHERE id = ? AND table_id = ?",
                (dead_id, int(table_id)),
            )

        for col in norm_cols:
            cid = col["id"]
            if cid is not None and cid in existing_ids:
                conn.execute(
                    "UPDATE project_matrix_columns "
                    "SET col_order = ?, name = ?, ai_hint = ?, color_hex = ? "
                    "WHERE id = ? AND table_id = ?",
                    (col["col_order"], col["name"], col["ai_hint"], col["color_hex"], cid, int(table_id)),
                )
            else:
                conn.execute(
                    "INSERT INTO project_matrix_columns (table_id, col_order, name, ai_hint, color_hex, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (int(table_id), col["col_order"], col["name"], col["ai_hint"], col["color_hex"], now),
                )

        conn.execute(
            "UPDATE project_matrix_tables SET name = ?, updated_at = ? WHERE id = ?",
            (clean_name, now, int(table_id)),
        )


def delete_matrix_table(table_id: int) -> None:
    """Delete a matrix table (cascades to columns and cells; sets NULL on pdf_annotations)."""
    with _connect(write=True) as conn:
        conn.execute("DELETE FROM project_matrix_tables WHERE id = ?", (int(table_id),))


def _normalize_page_refs(page_refs: Optional[Sequence[int]]) -> List[int]:
    if not page_refs:
        return []
    seen: set[int] = set()
    ordered: List[int] = []
    for p in page_refs:
        try:
            val = int(p)
        except (TypeError, ValueError):
            continue
        if val > 0 and val not in seen:
            seen.add(val)
            ordered.append(val)
    return ordered


def _parse_page_refs(raw: Optional[str]) -> List[int]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []
    return _normalize_page_refs(parsed)


def _format_page_suffix(pages: Sequence[int]) -> str:
    if not pages:
        return ""
    if len(pages) == 1:
        return f" (p.{pages[0]})"
    joined = ", ".join(str(p) for p in pages)
    return f" (pp.{joined})"


def get_paper_matrix_cells(table_id: int, paper_id: str) -> Dict[int, Dict[str, Any]]:
    """Read stored cells for one paper, without placeholders for untouched columns."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT column_id, content, source, page_refs FROM project_matrix_cells "
            "WHERE table_id = ? AND paper_id = ?",
            (int(table_id), str(paper_id)),
        ).fetchall()
    return {
        int(row["column_id"]): {
            "content": row["content"] or "",
            "source": row["source"] or "manual",
            "page_refs": _parse_page_refs(row["page_refs"]),
        }
        for row in rows
    }


def upsert_matrix_cell(
    table_id: int,
    column_id: int,
    paper_id: str,
    content: str,
    source: str = "manual",
    page_refs: Optional[Sequence[int]] = None,
    append: bool = False,
    *,
    preserve_manual: bool = False,
) -> None:
    """Insert or update one cell `(table_id, column_id, paper_id)`.

    - `append=False`: overwrites `content` and `page_refs` (if `page_refs is None`, preserves existing refs only
      when not explicitly passed? Specification: `append=False` overwrites with new content; `page_refs` defaults to `[]`).
    - `append=True`: if cell already has non-empty content, appends a newline with `(p.X)` suffix when `page_refs`
      is provided, and merges `page_refs` without duplicates.
    - `preserve_manual=True`: keep an existing manual cell intact.
    """
    if source not in VALID_SOURCES:
        raise ValueError(f"invalid_cell_source:{source!r}")
    new_refs = _normalize_page_refs(page_refs)
    text = "" if content is None else str(content)
    now = _now()

    with _connect(write=True) as conn:
        col_row = conn.execute(
            "SELECT id FROM project_matrix_columns WHERE id = ? AND table_id = ?",
            (int(column_id), int(table_id)),
        ).fetchone()
        if col_row is None:
            raise ValueError(f"column_not_in_table:{column_id}:{table_id}")

        existing = conn.execute(
            "SELECT id, content, source, page_refs FROM project_matrix_cells "
            "WHERE table_id = ? AND column_id = ? AND paper_id = ?",
            (int(table_id), int(column_id), str(paper_id)),
        ).fetchone()

        if preserve_manual and existing and existing["source"] == "manual":
            return

        if append:
            piece = text.strip()
            if piece and new_refs:
                suffix = _format_page_suffix(new_refs)
                if not piece.endswith(suffix.strip()):
                    piece = f"{piece}{suffix}"
            if existing and str(existing["content"] or "").strip():
                prev_text = str(existing["content"]).rstrip()
                final_content = f"{prev_text}\n{piece}" if piece else prev_text
                prev_refs = _parse_page_refs(existing["page_refs"])
                merged_refs = _normalize_page_refs([*prev_refs, *new_refs])
            else:
                final_content = piece
                merged_refs = new_refs
        else:
            final_content = text
            merged_refs = new_refs

        refs_json = json.dumps(merged_refs)
        conn.execute(
            """
            INSERT INTO project_matrix_cells (table_id, column_id, paper_id, content, source, page_refs, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(table_id, column_id, paper_id) DO UPDATE SET
                content = excluded.content,
                source = excluded.source,
                page_refs = excluded.page_refs,
                updated_at = excluded.updated_at
            """,
            (int(table_id), int(column_id), str(paper_id), final_content, source, refs_json, now),
        )
        conn.execute(
            "UPDATE project_matrix_tables SET updated_at = ? WHERE id = ?",
            (now, int(table_id)),
        )


def get_matrix_grid(
    table_id: int,
    project_id: int,
    starred_only: bool = False,
    *,
    fixed_labels: Optional[Dict[str, str]] = None,
    papers_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build the complete `4 + n` matrix grid for `table_id` and `project_id`.

    Returns:
        - `table`: dict metadata of `project_matrix_tables`
        - `fixed_columns`: 4 fixed column descriptors (`col_order` 1..4: `stt`, `title`, `author_year`, `journal`)
        - `custom_columns`: list of `n` custom column dicts (`col_order` 5..4+n)
        - `rows`: list of paper rows (PDF-backed papers in `project_id`), each containing fixed metadata and `cells`
          keyed by `column_id` (`content`, `source`, `page_refs`).
    """
    default_labels = {
        "stt": "1. STT",
        "title": "2. Title",
        "author_year": "3. Author & Year",
        "journal": "4. Journal",
    }
    labels = {**default_labels, **(fixed_labels or {})}
    fixed_columns = [
        {"key": "stt", "col_order": 1, "name": labels["stt"]},
        {"key": "title", "col_order": 2, "name": labels["title"]},
        {"key": "author_year", "col_order": 3, "name": labels["author_year"]},
        {"key": "journal", "col_order": 4, "name": labels["journal"]},
    ]

    with _connect() as conn:
        t_row = conn.execute(
            "SELECT * FROM project_matrix_tables WHERE id = ? AND project_id = ?",
            (int(table_id), int(project_id)),
        ).fetchone()
        if t_row is None:
            raise ValueError(f"table_not_found:{table_id}")
        custom_columns = [
            dict(r)
            for r in conn.execute(
                "SELECT id, table_id, col_order, name, ai_hint, color_hex, created_at "
                "FROM project_matrix_columns WHERE table_id = ? ORDER BY col_order ASC, id ASC",
                (int(table_id),),
            ).fetchall()
        ]
        cell_rows = conn.execute(
            "SELECT column_id, paper_id, content, source, page_refs, updated_at "
            "FROM project_matrix_cells WHERE table_id = ?",
            (int(table_id),),
        ).fetchall()

    cell_map: Dict[tuple[str, int], Dict[str, Any]] = {}
    for cr in cell_rows:
        cid = int(cr["column_id"])
        pid = str(cr["paper_id"])
        cell_map[(pid, cid)] = {
            "column_id": cid,
            "paper_id": pid,
            "content": cr["content"] or "",
            "source": cr["source"] or "manual",
            "page_refs": _parse_page_refs(cr["page_refs"]),
            "updated_at": cr["updated_at"] or "",
        }

    papers = list_project_pdf_papers(project_id, starred_only=starred_only, papers_dir=papers_dir)
    rows: List[Dict[str, Any]] = []
    for idx, paper in enumerate(papers, start=1):
        pid = str(paper["item_id"])
        cells: Dict[int, Dict[str, Any]] = {}
        for col in custom_columns:
            cid = int(col["id"])
            cells[cid] = cell_map.get(
                (pid, cid),
                {
                    "column_id": cid,
                    "paper_id": pid,
                    "content": "",
                    "source": "manual",
                    "page_refs": [],
                    "updated_at": "",
                },
            )
        title_display = (paper.get("title") or "").strip()
        if paper.get("starred"):
            title_display = f"⭐ {title_display}" if title_display else "⭐"
        rows.append(
            {
                "stt": idx,
                "paper_id": pid,
                "starred": int(bool(paper.get("starred"))),
                "read_status": paper.get("read_status") or "unread",
                "title": (paper.get("title") or "").strip(),
                "title_display": title_display,
                "author_year": format_author_year(paper),
                "journal": (paper.get("journal") or "").strip(),
                "year": paper.get("year"),
                "doi": (paper.get("doi") or "").strip(),
                "pdf_path": paper.get("resolved_pdf_path") or "",
                "cells": cells,
            }
        )

    return {
        "table": dict(t_row),
        "fixed_columns": fixed_columns,
        "custom_columns": custom_columns,
        "rows": rows,
    }


def _grid_headers_and_matrix(grid: Dict[str, Any]) -> tuple[List[str], List[List[Any]]]:
    fixed_cols = grid.get("fixed_columns") or []
    custom_cols = grid.get("custom_columns") or []
    headers = [str(fc["name"]) for fc in fixed_cols] + [str(c["name"]) for c in custom_cols]
    data_rows: List[List[Any]] = []
    for row in grid.get("rows") or []:
        fixed_vals = [
            row.get("stt", ""),
            row.get("title_display") or row.get("title", ""),
            row.get("author_year", ""),
            row.get("journal", ""),
        ]
        cells = row.get("cells") or {}
        custom_vals = [
            (cells.get(int(c["id"])) or {}).get("content", "")
            for c in custom_cols
        ]
        data_rows.append(fixed_vals + custom_vals)
    return headers, data_rows


def export_matrix_csv(grid: Dict[str, Any]) -> bytes:
    """Export the matrix `grid` as UTF-8-SIG (with BOM) CSV bytes for direct Excel Windows opening."""
    headers, data_rows = _grid_headers_and_matrix(grid)
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([csv_cell(value) for value in headers])
    for r in data_rows:
        writer.writerow([csv_cell(value) for value in r])
    return buf.getvalue().encode("utf-8-sig")


def has_openpyxl() -> bool:
    """Return True if `openpyxl` is available in the active Python environment."""
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False


def export_matrix_xlsx(grid: Dict[str, Any]) -> bytes:
    """Export the matrix `grid` to `.xlsx` bytes with pastel header fills matching `color_hex`."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    headers, data_rows = _grid_headers_and_matrix(grid)
    custom_cols = grid.get("custom_columns") or []
    table_info = grid.get("table") or {}

    wb = openpyxl.Workbook()
    ws = wb.active
    raw_title = str(table_info.get("name") or "Matrix").strip()
    for ch in ('\\', '/', '*', '?', ':', '[', ']'):
        raw_title = raw_title.replace(ch, "_")
    ws.title = (raw_title[:31] or "Matrix")

    ws.append([clean_cell(value) for value in headers])
    fixed_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    header_font = Font(bold=True, color="0F172A")
    header_align = Alignment(vertical="center", wrap_text=True)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.alignment = header_align
        if col_idx <= 4:
            cell.fill = fixed_fill
        else:
            c_meta = custom_cols[col_idx - 5]
            hex_code = str(c_meta.get("color_hex") or "#FEF08A").lstrip("#").upper()
            if len(hex_code) == 6:
                cell.fill = PatternFill(start_color=hex_code, end_color=hex_code, fill_type="solid")

    body_align = Alignment(vertical="top", wrap_text=True)
    for r_vals in data_rows:
        ws.append([clean_cell(value) for value in r_vals])
        cur_row = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            ws.cell(row=cur_row, column=col_idx).alignment = body_align
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type in {"f", "e"}:   # a quote starting with "=" stays text
                cell.data_type = "s"

    ws.freeze_panes = "C2"
    widths = [8, 38, 24, 24] + [32] * len(custom_cols)
    for col_idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ------------------------------------------------------------------ PDF annotations CRUD (Package C2-Wire)
def compute_quote_hash(quote_text: str, target_lang: str = "") -> str:
    """Return SHA-256 hex digest of NFKC + whitespace-collapsed + lowercase `quote_text` (optionally scoped by `target_lang`)."""
    norm = unicodedata.normalize("NFKC", str(quote_text or ""))
    norm = re.sub(r"\s+", " ", norm).strip().lower()
    lang_tag = str(target_lang or "").strip().lower()
    payload = f"{lang_tag}::{norm}" if lang_tag else norm
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _serialize_rects(rects: Optional[Sequence[Dict[str, Any]]]) -> str:
    if not rects:
        return "[]"
    cleaned: List[Dict[str, float]] = []
    for r in rects:
        if not isinstance(r, dict):
            continue
        try:
            x = float(r["x"])
            y = float(r["y"])
            w = float(r["width"])
            h = float(r["height"])
        except (KeyError, TypeError, ValueError):
            continue
        cleaned.append({"x": x, "y": y, "width": w, "height": h})
    return json.dumps(cleaned)


def _hydrate_annotation_row(row: sqlite3.Row | Dict[str, Any]) -> Dict[str, Any]:
    d = dict(row)
    raw_rects = d.get("rects_json") or "[]"
    try:
        parsed = json.loads(raw_rects) if isinstance(raw_rects, str) else raw_rects
    except ValueError:
        parsed = []
    d["rects"] = parsed if isinstance(parsed, list) else []
    d["is_collapsed"] = int(bool(d.get("is_collapsed")))
    return d


def list_pdf_annotations(
    project_id: int,
    paper_id: str,
    table_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Return highlights belonging to `table_id` plus shared translations and marks for `(project_id, paper_id)`.

    Includes `col_order` and `column_name` joined from `project_matrix_columns` so the PDF annotator
    component can render `[C5]` column tags.
    """
    if project_id is None or not paper_id:
        return []
    if table_id is not None:
        sql = """
            SELECT a.*,
                   c.col_order AS col_order,
                   c.name AS column_name,
                   COALESCE(NULLIF(c.color_hex, ''), a.color_hex) AS resolved_color_hex
            FROM pdf_annotations a
            LEFT JOIN project_matrix_columns c ON c.id = a.column_id
            WHERE a.project_id = ?
              AND a.paper_id = ?
              AND (
                    a.kind = 'translation'
                    OR a.mark != ''
                    OR (a.kind = 'highlight' AND a.table_id = ?)
                  )
            ORDER BY a.page_num ASC, a.id ASC
        """
        params: tuple[Any, ...] = (int(project_id), str(paper_id), int(table_id))
    else:
        sql = """
            SELECT a.*,
                   NULL AS col_order,
                   NULL AS column_name,
                   a.color_hex AS resolved_color_hex
            FROM pdf_annotations a
            WHERE a.project_id = ?
              AND a.paper_id = ?
              AND (a.kind = 'translation' OR a.mark != '')
            ORDER BY a.page_num ASC, a.id ASC
        """
        params = (int(project_id), str(paper_id))

    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()

    out: List[Dict[str, Any]] = []
    for r in rows:
        item = _hydrate_annotation_row(r)
        resolved_hex = item.pop("resolved_color_hex", None)
        if resolved_hex:
            item["color_hex"] = resolved_hex
        out.append(item)
    return out


def add_highlight_and_assign_cell(
    project_id: int,
    paper_id: str,
    table_id: int,
    column_id: int,
    page_num: int,
    quote_text: str,
    rects: Optional[Sequence[Dict[str, Any]]],
    color_hex: str = "",
    *,
    note: str = "",
) -> int:
    """Save a `highlight` annotation and add `quote_text` (plus the user's `note`) with `(p.X)` to the cell."""
    clean_quote = str(quote_text or "").strip()
    if not clean_quote:
        raise ValueError("quote_text_required")
    p_num = max(1, int(page_num or 1))
    q_hash = compute_quote_hash(clean_quote)
    rects_json = _serialize_rects(rects)
    now = _now()

    with _connect(write=True) as conn:
        col_row = conn.execute(
            "SELECT id, color_hex FROM project_matrix_columns WHERE id = ? AND table_id = ?",
            (int(column_id), int(table_id)),
        ).fetchone()
        if col_row is None:
            raise ValueError(f"column_not_in_table:{column_id}:{table_id}")
        effective_color = str(col_row["color_hex"] or color_hex or "#FEF08A").strip() or "#FEF08A"
        cur = conn.execute(
            """
            INSERT INTO pdf_annotations (
                project_id, paper_id, table_id, column_id, kind, page_num,
                quote_text, quote_hash, color_hex, translation_text, rects_json,
                is_collapsed, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'highlight', ?, ?, ?, ?, '', ?, 0, ?, ?)
            """,
            (
                int(project_id),
                str(paper_id),
                int(table_id),
                int(column_id),
                p_num,
                clean_quote,
                q_hash,
                effective_color,
                rects_json,
                now,
                now,
            ),
        )
        annot_id = int(cur.lastrowid)

    existing = get_paper_matrix_cells(int(table_id), str(paper_id)).get(int(column_id)) or {}
    piece = f"{clean_quote}{NOTE_SEPARATOR}{note.strip()}" if note.strip() else clean_quote
    upsert_matrix_cell(
        int(table_id),
        int(column_id),
        str(paper_id),
        merge_cell_text(existing.get("content") or "", piece, p_num),
        source="manual",
        page_refs=[*(existing.get("page_refs") or []), p_num],
    )
    return annot_id


MARK_COLORS = {"plain": "#CBD5E1", "key": "#FDBA74"}


def add_mark(
    project_id: int,
    paper_id: str,
    page_num: int,
    quote_text: str,
    rects: Optional[Sequence[Dict[str, Any]]],
    mark: str,
) -> int:
    """Save a highlight that belongs to the paper only (`plain` or `key`): no table cell is written."""
    if mark not in MARK_COLORS:
        raise ValueError(f"unknown_mark:{mark!r}")
    quote = str(quote_text or "").strip()
    if not quote:
        raise ValueError("quote_text_required")
    p_num = max(1, int(page_num or 1))
    q_hash = compute_quote_hash(quote)
    now = _now()
    with _connect(write=True) as conn:
        same = conn.execute(
            "SELECT id FROM pdf_annotations WHERE project_id = ? AND paper_id = ? AND page_num = ? "
            "AND quote_hash = ? AND mark != ''",
            (int(project_id), str(paper_id), p_num, q_hash),
        ).fetchone()
        if same is not None:
            conn.execute("UPDATE pdf_annotations SET mark = ?, color_hex = ?, updated_at = ? WHERE id = ?",
                         (mark, MARK_COLORS[mark], now, same["id"]))
            return int(same["id"])
        cur = conn.execute(
            """
            INSERT INTO pdf_annotations (
                project_id, paper_id, table_id, column_id, kind, page_num,
                quote_text, quote_hash, color_hex, translation_text, rects_json,
                is_collapsed, created_at, updated_at, mark
            )
            VALUES (?, ?, NULL, NULL, 'highlight', ?, ?, ?, ?, '', ?, 0, ?, ?, ?)
            """,
            (int(project_id), str(paper_id), p_num, quote, q_hash, MARK_COLORS[mark],
             _serialize_rects(rects), now, now, mark),
        )
        return int(cur.lastrowid)


def unlink_annotation(annotation_id: int, project_id: int, paper_id: str) -> bool:
    """Delete a highlight and take its quote out of the cell it filled. True when something was removed."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM pdf_annotations WHERE id = ? AND project_id = ? AND paper_id = ?",
            (int(annotation_id), int(project_id), str(paper_id)),
        ).fetchone()
    if row is None:
        return False
    delete_pdf_annotation(row["id"])
    if row["table_id"] is None or row["column_id"] is None:
        return True
    cell = get_paper_matrix_cells(row["table_id"], str(paper_id)).get(int(row["column_id"]))
    if cell:
        content = remove_from_cell(cell["content"], row["quote_text"], row["page_num"])
        if content != cell["content"]:
            marked = page_markers(content)
            upsert_matrix_cell(row["table_id"], row["column_id"], str(paper_id), content,
                               source=cell["source"], page_refs=marked)
    return True


def get_or_create_translation_annotation(
    project_id: int,
    paper_id: str,
    page_num: int,
    quote_text: str,
    rects: Optional[Sequence[Dict[str, Any]]],
    translate_fn: Callable[..., str],
    *,
    target_lang: str = "",
) -> Dict[str, Any]:
    """Reuse an existing translation by `(paper_id, quote_hash)` (`0` AI tokens) or call `translate_fn` and save it."""
    clean_quote = str(quote_text or "").strip()
    if not clean_quote:
        raise ValueError("quote_text_required")
    p_num = max(1, int(page_num or 1))
    q_hash = compute_quote_hash(clean_quote, target_lang=target_lang)
    plain_hash = compute_quote_hash(clean_quote)
    rects_json = _serialize_rects(rects)
    now = _now()

    with _connect(write=True) as conn:
        existing = conn.execute(
            """
            SELECT * FROM pdf_annotations
            WHERE paper_id = ?
              AND kind = 'translation'
              AND quote_hash IN (?, ?)
            ORDER BY CASE WHEN quote_hash = ? THEN 0 ELSE 1 END, id DESC
            LIMIT 1
            """,
            (str(paper_id), q_hash, plain_hash, q_hash),
        ).fetchone()
        if existing is not None and (not target_lang or existing["quote_hash"] == q_hash):
            annot_id = int(existing["id"])
            updated_rects = rects_json if (rects and existing["rects_json"] == "[]") else existing["rects_json"]
            conn.execute(
                "UPDATE pdf_annotations SET is_collapsed = 0, rects_json = ?, updated_at = ? WHERE id = ?",
                (updated_rects, now, annot_id),
            )
            refreshed = conn.execute("SELECT * FROM pdf_annotations WHERE id = ?", (annot_id,)).fetchone()
            out = _hydrate_annotation_row(refreshed)
            out["cached"] = True
            return out

    try:
        translated = translate_fn(clean_quote, target_lang)
    except TypeError:
        translated = translate_fn(clean_quote)
    clean_translation = str(translated or "").strip()
    if not clean_translation:
        return {
            "id": None,
            "project_id": int(project_id),
            "paper_id": str(paper_id),
            "kind": "translation",
            "page_num": p_num,
            "quote_text": clean_quote,
            "quote_hash": q_hash,
            "translation_text": "",
            "rects": json.loads(rects_json),
            "is_collapsed": 0,
            "cached": False,
        }

    now = _now()
    with _connect(write=True) as conn:
        cur = conn.execute(
            """
            INSERT INTO pdf_annotations (
                project_id, paper_id, table_id, column_id, kind, page_num,
                quote_text, quote_hash, color_hex, translation_text, rects_json,
                is_collapsed, created_at, updated_at
            )
            VALUES (?, ?, NULL, NULL, 'translation', ?, ?, ?, '#FEF08A', ?, ?, 0, ?, ?)
            """,
            (
                int(project_id),
                str(paper_id),
                p_num,
                clean_quote,
                q_hash,
                clean_translation,
                rects_json,
                now,
                now,
            ),
        )
        annot_id = int(cur.lastrowid)
        saved = conn.execute("SELECT * FROM pdf_annotations WHERE id = ?", (annot_id,)).fetchone()
        out = _hydrate_annotation_row(saved)
        out["cached"] = False
        return out


def set_annotation_collapsed(annotation_id: int, is_collapsed: bool) -> None:
    """Set `is_collapsed` (`0` or `1`) on a `pdf_annotations` record."""
    with _connect(write=True) as conn:
        conn.execute(
            "UPDATE pdf_annotations SET is_collapsed = ?, updated_at = ? WHERE id = ?",
            (1 if is_collapsed else 0, _now(), int(annotation_id)),
        )


def delete_pdf_annotation(annotation_id: int) -> None:
    """Delete one `pdf_annotations` row by `id`."""
    with _connect(write=True) as conn:
        conn.execute("DELETE FROM pdf_annotations WHERE id = ?", (int(annotation_id),))
