"""In-memory exports of the selected Matrix Studio rows and attributes."""

import csv
import io
import json
import re

import pandas as pd

from core import lit_export
from core.pdf_text_clean import page_markers, strip_page_markers
from core.reader_matrix_store import format_author_year
from core.sheet_safe import clean_cell, csv_cell

METADATA = {"title": "Title", "authors": "Authors", "year": "Year", "journal": "Journal",
            "doi": "DOI", "citekey": "Citekey", "page_refs": "Page Refs"}
SHEETS = {"sheet_matrix": "Matrix", "sheet_meta": "Metadata & DOI"}
PROMPT = {"prompt_title": "Matrix synthesis", "prompt_project": "Project", "prompt_table": "Table",
          "prompt_rule": "synthesise only from the data below and keep the [Author, Year, p.X] codes"}


def case_key(row):
    return row.get("citekey") or row["item_id"]


def pages_text(pages):
    return ", ".join(f"p.{page}" for page in pages)


def _cell(row, column):
    cell = row["cells"].get(column["id"], {})
    return cell.get("content", ""), cell.get("page_refs", [])


def _referenced(value, pages):
    """Add the pages the text does not name yet: the Reader already writes `(p.X)` after each quote."""
    named = page_markers(value)
    missing = [page for page in pages if page not in named]
    return f"{value} ({pages_text(missing)})".strip() if missing else value


def matrix_records(rows, columns, mode="inline", *, full_metadata=False, labels=None):
    labels = {**METADATA, **(labels or {})}
    keys = ("citekey", "title", "authors", "year", "journal", "doi") if full_metadata else ("citekey", "title")
    headers = [labels[key] for key in keys]
    if mode == "separate":
        headers.append(labels["page_refs"])
    attributes = []
    used = set(headers) | set(labels.values())
    for column in columns:
        name = column["name"]
        while name in used:
            name += f" ({column['id']})"
        used.add(name)
        attributes.append(name)
    headers.extend(attributes)
    records = []
    for row in rows:
        metadata = {**row, "citekey": case_key(row)}
        values = [metadata.get(key) for key in keys]
        cells = [_cell(row, column) for column in columns]
        if mode == "separate":
            values.append("; ".join(f"{name}: {pages_text(pages)}"
                                    for name, (_, pages) in zip(attributes, cells) if pages))
        values.extend(_referenced(value, pages) if mode == "inline" else strip_page_markers(value)
                      for value, pages in cells)
        records.append(values)
    return headers, records


def to_csv(rows, columns, mode="inline", *, labels=None):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    headers, records = matrix_records(rows, columns, mode, full_metadata=True, labels=labels)
    writer.writerows([[csv_cell(value) for value in line] for line in (headers, *records)])
    return out.getvalue().encode("utf-8-sig")


def to_xlsx(rows, columns, mode="inline", *, labels=None):
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment

    def clean(values):
        return [clean_cell(value) for value in values]

    sheets = {**SHEETS, **{k: v for k, v in (labels or {}).items() if k in SHEETS}}
    headers, records = matrix_records(rows, columns, mode, labels=labels)
    meta_headers, meta_records = matrix_records(rows, [], full_metadata=True, labels=labels)
    headers, records = clean(headers), [clean(r) for r in records]
    meta_records = [clean(r) for r in meta_records]
    source = lit_export.matrix_to_xlsx({
        sheets["sheet_matrix"]: pd.DataFrame(records, columns=headers),
        sheets["sheet_meta"]: pd.DataFrame(meta_records, columns=meta_headers),
    })
    workbook = load_workbook(io.BytesIO(source))
    for sheet in workbook:
        sheet.freeze_panes = "C2"
        sheet.auto_filter.ref = sheet.dimensions
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if cell.data_type in {"f", "e"}:
                    cell.data_type = "s"
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def _markdown_table(headers, records):
    def line(values):
        cells = [re.sub(r"\r\n?|\n", "<br>", str(value if value is not None else ""))
                 .replace("\\", "\\\\").replace("|", r"\|") for value in values]
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in records)]) + "\n"


def to_markdown(rows, columns, mode="inline", *, labels=None):
    return _markdown_table(*matrix_records(rows, columns, mode, labels=labels))


def to_prompt(rows, columns, project, table, *, labels=None):
    text = {**PROMPT, **{k: v for k, v in (labels or {}).items() if k in PROMPT}}
    headers, _ = matrix_records([], columns, labels=labels)
    records = []
    for row in rows:
        author = format_author_year({**row, "year": None})
        author_year = f"{author}, {row.get('year') or 'n.d.'}"
        values = [case_key(row), row.get("title")]
        for column in columns:
            value, pages = _cell(row, column)
            # each "(p.X)" in the text becomes a code next to its own quote; other pages follow at the end
            named = page_markers(value)
            value = re.sub(r"\(pp?\.\s*[\d ,]+\)", lambda m: " ".join(
                f"[{author_year}, p.{page}]" for page in page_markers(m.group(0))), value)
            citations = " ".join(f"[{author_year}, p.{page}]" for page in pages if page not in named)
            values.append(" ".join(part for part in (value, citations) if part))
        records.append(values)
    return (f"# {text['prompt_title']}\n\n{text['prompt_project']}: {project}\n\n"
            f"{text['prompt_table']}: {table}\n\n{text['prompt_rule']}\n\n"
            + _markdown_table(headers, records))


def _notes(row, columns):
    notes = []
    for column in columns:
        value, pages = _cell(row, column)
        if value.strip() or pages:
            notes.append(f"{column['name']}: {_referenced(value, pages)}")
    return notes


def to_bibtex(rows, columns):
    used = set()
    entries = []
    for row in rows:
        entry = lit_export.paper_to_bibtex({**row, "citekey": case_key(row)}, used)
        notes = _notes(row, columns)
        if notes:
            body = entry[:-2] if entry.endswith("\n}") else entry[:-1]
            entry = f"{body},\n  annote = {{{lit_export.bib_escape('; '.join(notes))}}}\n}}"
        entries.append(entry)
    return "\n\n".join(entries) + ("\n" if entries else "")


def to_ris(rows, columns):
    eol = lit_export.RIS_EOL
    entries = []
    for row in rows:
        lines = lit_export.paper_to_ris({**row, "citekey": case_key(row)}).split(eol)
        lines[-1:-1] = [f"N1  - {' '.join(note.split())}" for note in _notes(row, columns)]
        entries.append(eol.join(lines) + eol)
    return "".join(entries)


def to_json(rows, columns):
    headers, _ = matrix_records([], columns)
    cases = []
    for row in rows:
        attributes = {}
        for name, column in zip(headers[2:], columns):
            value, pages = _cell(row, column)
            attributes[name] = {"value": value, "page_refs": pages}
        cases.append({"case": case_key(row), "attributes": attributes})
    return json.dumps(cases, ensure_ascii=False, indent=2)
