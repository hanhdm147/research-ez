import codecs
import csv
import io
import json

import pytest
from openpyxl import load_workbook

from core import matrix_export as export
from core import reader_matrix_store as reader_store
from core import sheet_safe
from ui.v2.i18n import EN, VI, ZH
from ui.v2.i18n_studio import STUDIO_TEXT


def test_exports_keep_unicode_metadata_and_pdf_pages():
    rows = [{
        "item_id": "a", "citekey": "Nguyen2024", "authors": "Nguyen, H.", "first_author": "Nguyen",
        "year": 2024, "journal": "Journal", "doi": "10.1000/example", "title": "Giá trị",
        "cells": {1: {"content": "Dữ liệu | kết quả\ndòng 2", "page_refs": [3, 7]}},
    }]
    columns = [{"id": 1, "name": "Finding"}]
    data = export.to_csv(rows, columns, "separate")
    assert data.startswith(codecs.BOM_UTF8)
    record = next(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    assert (record["Authors"], record["Year"], record["Journal"], record["DOI"], record["Citekey"]) == (
        "Nguyen, H.", "2024", "Journal", "10.1000/example", "Nguyen2024",
    )
    assert record["Title"] == "Giá trị"
    assert record["Page Refs"] == "Finding: p.3, p.7"
    book = load_workbook(io.BytesIO(export.to_xlsx(rows, columns)))
    assert book.sheetnames == ["Matrix", "Metadata & DOI"]
    assert book["Matrix"].freeze_panes == "C2"
    assert book["Matrix"].auto_filter.ref == "A1:C2"
    assert book["Matrix"]["C2"].alignment.wrap_text
    assert "(p.3, p.7)" in book["Matrix"]["C2"].value
    assert "Dữ liệu \\| kết quả<br>dòng 2" in export.to_markdown(rows, columns, "hidden")
    assert "p.3" not in export.to_markdown(rows, columns, "hidden")
    prompt = export.to_prompt(rows, columns, "Project", "Matrix")
    assert "synthesise only from the data below and keep the [Author, Year, p.X] codes" in prompt
    assert "[Nguyen, 2024, p.3] [Nguyen, 2024, p.7]" in prompt
    assert "annote = {Finding:" in export.to_bibtex(rows, columns)
    assert "N1  - Finding:" in export.to_ris(rows, columns)
    assert "(p.3, p.7)" in export.to_bibtex(rows, columns)
    assert "(p.3, p.7)" in export.to_ris(rows, columns)
    data = json.loads(export.to_json(rows, columns))
    assert data[0]["case"] == "Nguyen2024"
    assert data[0]["attributes"]["Finding"]["page_refs"] == [3, 7]


def test_xlsx_drops_control_characters_from_pdf_text():
    columns = [{"id": 1, "name": "Theory"}]
    rows = [{"item_id": "a", "title": "T\x0c", "cells": {1: {"content": "trust\x00 theory", "page_refs": [2]}}}]
    book = load_workbook(io.BytesIO(export.to_xlsx(rows, columns)))
    assert book["Matrix"]["C2"].value == "trust theory (p.2)"


def test_pages_already_written_by_the_reader_are_not_repeated():
    columns = [{"id": 1, "name": "Theory"}]
    rows = [{"item_id": "a", "title": "T", "first_author": "Kim", "year": 2023,
             "cells": {1: {"content": "first quote (p.1)\nsecond quote (p.3)", "page_refs": [1, 3, 5]}}}]
    cell = lambda mode: export.matrix_records(rows, columns, mode)[1][0][-1]
    assert cell("inline") == "first quote (p.1)\nsecond quote (p.3) (p.5)"
    assert cell("hidden") == "first quote\nsecond quote"
    prompt = export.to_prompt(rows, columns, "P", "T")
    assert "(p." not in prompt and prompt.count("p.1]") == 1
    assert "first quote [Kim, 2023, p.1]<br>second quote [Kim, 2023, p.3] [Kim, 2023, p.5]" in prompt


def test_formula_like_text_stays_text_in_every_spreadsheet():
    columns = [{"id": 1, "name": "Effect"}]
    rows = [{"item_id": "a", "title": "=1+1", "cells": {1: {"content": "-0.42*** (p.6)\x0c", "page_refs": [6]}}}]
    record = next(csv.DictReader(io.StringIO(export.to_csv(rows, columns).decode("utf-8-sig"))))
    assert (record["Title"], record["Effect"]) == ("'=1+1", "'-0.42*** (p.6)")
    assert sheet_safe.csv_cell("-0.42") == "-0.42"
    grid = {"table": {"name": "T"}, "custom_columns": [{"id": 1, "name": "Effect", "color_hex": "#FEF08A"}],
            "fixed_columns": [{"name": name} for name in ("STT", "Title", "Author", "Journal")],
            "rows": [{"stt": 1, "title": "=1+1", "cells": {1: {"content": "= 0.15\x0c"}}}]}
    sheet = load_workbook(io.BytesIO(reader_store.export_matrix_xlsx(grid))).active
    assert (sheet["B2"].data_type, sheet["B2"].value, sheet["E2"].value) == ("s", "=1+1", "= 0.15")
    assert "'= 0.15" in reader_store.export_matrix_csv(grid).decode("utf-8-sig")


@pytest.mark.parametrize("language", (VI, EN, ZH))
def test_exports_use_the_interface_language(language):
    labels = {key[3:]: text for key, text in STUDIO_TEXT[language].items() if key.startswith("ms_")}
    columns = [{"id": 1, "name": "Theory"}]
    rows = [{"item_id": "a", "title": "T", "cells": {}}]
    header = export.to_csv(rows, columns, labels=labels).decode("utf-8-sig").splitlines()[0]
    assert header.split(",")[:3] == [labels["citekey"], labels["title"], labels["authors"]]
    book = load_workbook(io.BytesIO(export.to_xlsx(rows, columns, labels=labels)))
    assert book.sheetnames == [labels["sheet_matrix"], labels["sheet_meta"]]
    prompt = export.to_prompt(rows, columns, "P", "Q", labels=labels)
    assert prompt.startswith(f"# {labels['prompt_title']}") and labels["prompt_rule"] in prompt
