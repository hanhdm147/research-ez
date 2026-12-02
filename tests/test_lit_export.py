"""Tests for core/lit_export.py: concept-matrix workbook, RIS and BibTeX. No AI, no network.

Run from the project root:
    python -m pytest tests/test_lit_export.py -q

Made-up data (temporary database, like the other tests):
  A_2018  Explanation provided -> Trust (survey)   positive          (Transparency -> Trust)
  A_2018  Error rate (Accuracy, polarity -1) -> Trust  negative  -> "+" after the flip
  B_2019  Explanation provided -> Trust (survey)   not significant
  B_2019  Explanation provided -> Trust moderated by Experience (moderation row, sign -)
  C_2022  Trust (survey) -> Reliance               positive
  C_2022  Trust (survey) -> Reliance               negative, NOT approved (ignored)
  C_2022  Unknown thing -> Reliance                IV not confirmed (skipped)
  D_2024  no relationships (listed in Papers only); no journal, no DOI
Expected concept matrix:
  Concepts: Transparency A,B = IV; Trust A,B = DV, C = IV; Experience B = Mod; Accuracy A = IV
  Relations: A "Transparency -> Trust" = "+"; B = "ns, xExperience(-)"; C "Trust -> Reliance" = "+"
"""

import io
import json
import sys
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import lit_export as le  # noqa: E402
from core.normalize import var_key  # noqa: E402

PAPERS = [
    {"citekey": "A_2018", "first_author": "Smith", "authors": "Smith, John; O'Neil, Ann B.", "year": 2018,
     "title": "AI advice & trust: an IoT field study of ChatGPT use", "journal": "Journal of Testing",
     "doi": "https://doi.org/10.1234/ABC.2018_1",
     "paper_info": {"title": "x", "year": 2018, "country_or_context": "United States", "sample_size": "200 adults",
                    "main_method": "OLS", "base_theories": ["Trust Theory", "TAM"]}},
    {"citekey": "B_2019", "first_author": "Nguyễn", "authors": "Nguyễn, Văn A and Lee, S.", "year": 2019,
     "title": "Explaining algorithms", "journal": "Management Science", "doi": "doi:10.5678/xyz",
     "paper_info": {"country_or_context": "Vietnam", "sample_size": "120", "main_method": "ANOVA",
                    "base_theories": []}},
    {"citekey": "C_2022", "first_author": "Wang", "authors": "Wang, L.", "year": 2022,
     "title": "Reliance on {robots} at 50% load", "journal": "J. Ops", "doi": "10.9999/abc",
     "paper_info": {}},
    {"citekey": "D_2024", "first_author": "Park", "authors": "", "year": None, "title": "Working paper",
     "journal": "", "doi": "", "paper_info": {}},
]


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None, approved=1):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": None,
            "estimator": "OLS", "is_main_or_robustness": "main", "relation_type": "causal",
            "page": 4 + row, "quote": f"quote {citekey}\n{row}", "verify_status": "VERIFIED",
            "approved": approved, "hypothesis_id": "NA"}


EXPL = ("Explanation provided", "explanation shown")
TRUST = ("Trust in algorithm", "survey scale")
RELY = ("Algorithm reliance", "advice taking")
RELS = [
    rel("A_2018", 1, *EXPL, *TRUST, "linear_positive"),
    rel("A_2018", 2, "Error rate", "% wrong", *TRUST, "linear_negative"),
    rel("B_2019", 1, *EXPL, *TRUST, "not_significant"),
    rel("B_2019", 2, *EXPL, *TRUST, "linear_negative", role="moderation", moderator="Experience (years)"),
    rel("C_2022", 1, *TRUST, *RELY, "linear_positive"),
    rel("C_2022", 2, *TRUST, *RELY, "linear_negative", approved=0),
    rel("C_2022", 3, "Unknown thing", "?", *RELY, "linear_positive"),
]


def var(name, measure, construct, polarity=1):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": "confirmed"}


VARS = [var(*EXPL, "Transparency"), var(*TRUST, "Trust"), var(*RELY, "Reliance"),
        var("Error rate", "% wrong", "Accuracy", -1), var("Experience", "years", "Experience")]


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    conn = db.get_connection()
    with conn:
        for p in PAPERS:
            conn.execute("INSERT INTO papers (citekey, first_author, authors, year, title, journal, doi, "
                         "extraction_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (p["citekey"], p["first_author"], p["authors"], p["year"], p["title"], p["journal"],
                          p["doi"], json.dumps({"paper_info": p["paper_info"]}) if p["paper_info"] else None))
        cols = list(db.REL_FIELDS) + ["verify_status", "approved"]
        for r in RELS:
            conn.execute(f"INSERT INTO relationships (citekey, row_no, {', '.join(cols)}) VALUES "
                         f"(?, ?, {', '.join('?' for _ in cols)})", (r["citekey"], r["row_no"], *[r.get(c) for c in cols]))
    conn.close()
    db.save_variables(VARS)
    return tmp_path


def frames_from_db():
    data = le.load_inputs()
    tests, skipped = le.construct_tests(data["relationships"], data["variables"], data["papers"])
    return le.build_concept_matrix(data["papers"], tests, data["variables"]), tests, skipped


def cell(df, citekey, col):
    return df.loc[df["Citekey"] == citekey, col].iloc[0]


# ------------------------------------------------------------------ concept matrix
def test_load_inputs_reads_only_approved_rows(temp_db):
    data = le.load_inputs()
    assert [p["citekey"] for p in data["papers"]][:3] == ["A_2018", "B_2019", "C_2022"]
    assert data["papers"][0]["paper_info"]["country_or_context"] == "United States"
    assert data["papers"][2]["paper_info"] == {}
    assert all(r["approved"] == 1 for r in data["relationships"])
    assert len(data["relationships"]) == 6


def test_concept_matrix_roles_and_counts(temp_db):
    frames, tests, skipped = frames_from_db()
    assert list(frames) == ["Papers", "Concepts", "Relations", "Evidence", "Legend"]
    assert len(skipped) == 1 and skipped[0]["row_no"] == 3   # "Unknown thing" is never guessed
    con = frames["Concepts"]
    assert list(con.columns) == ["Citekey", "Year", "Accuracy", "Experience", "Reliance", "Transparency", "Trust"]
    assert list(con["Citekey"]) == ["A_2018", "B_2019", "C_2022", "Number of papers"]   # D_2024 has no tests
    assert cell(con, "A_2018", "Transparency") == "IV" and cell(con, "A_2018", "Accuracy") == "IV"
    assert cell(con, "A_2018", "Trust") == "DV"
    assert cell(con, "B_2019", "Experience") == "Mod"
    assert cell(con, "C_2022", "Trust") == "IV" and cell(con, "C_2022", "Reliance") == "DV"
    assert cell(con, "C_2022", "Transparency") == ""
    assert cell(con, "Number of papers", "Trust") == 3 and cell(con, "Number of papers", "Experience") == 1


def test_relation_matrix_signs(temp_db):
    frames, _, _ = frames_from_db()
    rel_df = frames["Relations"]
    assert set(rel_df.columns) == {"Citekey", "Year", "Accuracy -> Trust", "Transparency -> Trust",
                                   "Trust -> Reliance"}
    assert cell(rel_df, "A_2018", "Transparency -> Trust") == "+"
    assert cell(rel_df, "A_2018", "Accuracy -> Trust") == "+"          # negative finding x polarity -1
    assert cell(rel_df, "B_2019", "Transparency -> Trust") == "ns, xExperience(-)"
    assert cell(rel_df, "C_2022", "Trust -> Reliance") == "+"          # the unapproved "-" row is ignored
    assert cell(rel_df, "Number of papers", "Transparency -> Trust") == 2


def test_papers_and_evidence_sheets(temp_db):
    frames, tests, _ = frames_from_db()
    pap = frames["Papers"]
    assert list(pap["Citekey"]) == ["A_2018", "B_2019", "C_2022", "D_2024"]   # whole library listed
    assert cell(pap, "A_2018", "DOI") == "10.1234/ABC.2018_1"
    assert cell(pap, "A_2018", "Theories") == "Trust Theory; TAM"
    assert cell(pap, "A_2018", "Approved tests used") == 2
    assert cell(pap, "D_2024", "Approved tests used") == 0
    assert cell(pap, "C_2022", "Constructs studied") == "Reliance; Trust"
    ev = frames["Evidence"]
    assert len(ev) == len(tests) == 5
    row = ev[(ev["Citekey"] == "B_2019") & (ev["Role"] == "moderation")].iloc[0]
    assert (row["X"], row["Y"], row["Sign"], row["Moderators"], row["PDF page"]) == \
        ("Transparency", "Trust", "-", "Experience", 6)
    assert "\n" not in ev["Quote"].iloc[0]


def test_labels_translate_headers_and_sheets(temp_db):
    data = le.load_inputs()
    tests, _ = le.construct_tests(data["relationships"], data["variables"], data["papers"])
    frames = le.build_concept_matrix(data["papers"], tests, data["variables"],
                                     labels={"sheet_concepts": "Khái niệm", "citekey": "Mã", "total_papers": "Số bài"})
    con = frames["Khái niệm"]
    assert con.columns[0] == "Mã" and con["Mã"].iloc[-1] == "Số bài"


def test_family_level(temp_db):
    conn = db.get_connection()
    with conn:
        conn.execute("UPDATE constructs SET family = 'Algorithm Appreciation', family_polarity = 1, "
                     "family_status = 'confirmed' WHERE name IN ('Trust', 'Reliance')")
    conn.close()
    data = le.load_inputs(level="family")
    tests, _ = le.construct_tests(data["relationships"], data["variables"], data["papers"], data["families"])
    frames = le.build_concept_matrix(data["papers"], tests, data["variables"], data["families"])
    assert "Algorithm Appreciation" in frames["Concepts"].columns
    assert "Trust" not in frames["Concepts"].columns
    assert "Algorithm Appreciation -> Algorithm Appreciation" in frames["Relations"].columns


def test_xlsx_workbook(temp_db, tmp_path):
    events = []
    path = tmp_path / "matrix.xlsx"
    data = le.export_concept_matrix(str(path), on_status=lambda c, p: events.append((c, p)))
    assert path.read_bytes() == data
    wb = openpyxl.load_workbook(io.BytesIO(data))
    assert wb.sheetnames == ["Papers", "Concepts", "Relations", "Evidence", "Legend"]
    ws = wb["Concepts"]
    assert ws.freeze_panes == "B2"
    assert ws["A1"].value == "Citekey" and ws["A1"].font.bold
    assert ws.cell(row=ws.max_row, column=1).value == "Number of papers"
    assert ws.cell(row=ws.max_row, column=1).font.bold
    assert events == [("export_matrix_ready", {"papers": 3, "concepts": 5, "relations": 3, "tests": 5,
                                               "skipped": 1})]
    assert all(code in le.EVENT_CODES for code, _ in events)


def test_xlsx_no_data(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "empty.db"))
    db.init_db()
    events = []
    assert le.export_concept_matrix(on_status=lambda c, p: events.append((c, p))) is None
    assert events == [("export_no_data", {"papers": 0, "skipped": 0})]


def test_sheet_names_are_valid_for_excel():
    used = set()
    assert le._sheet_name("Quan hệ: X/Y [tất cả]?", used) == "Quan hệ_ X_Y _tất cả__"
    long = "A" * 40
    assert le._sheet_name(long, used) == "A" * 31
    assert le._sheet_name(long, used) == "A" * 28 + "_2"


# ------------------------------------------------------------------ helpers
def test_normalize_doi_and_authors():
    assert le.normalize_doi("https://doi.org/10.1234/ABC.2018_1.") == "10.1234/ABC.2018_1"
    assert le.normalize_doi("doi: 10.5678/xyz") == "10.5678/xyz"
    assert le.normalize_doi("no doi") == "" and le.normalize_doi(None) == ""
    assert le.split_authors("Kim, J.; Lee, S.") == ["Kim, J.", "Lee, S."]
    assert le.split_authors("Kim, J. and Lee, S.") == ["Kim, J.", "Lee, S."]
    assert le.split_authors("", "Park") == ["Park"]
    assert le.split_authors(None, None) == []
    assert le.citation_problems(PAPERS[3]) == ["year", "journal", "doi"]
    assert le.citation_problems(PAPERS[0]) == []


# ------------------------------------------------------------------ RIS
def test_ris_record_format():
    text = le.papers_to_ris(PAPERS[:1])
    lines = text.split("\r\n")
    assert lines == ["TY  - JOUR", "AU  - Smith, John", "AU  - O'Neil, Ann B.", "PY  - 2018",
                     "TI  - AI advice & trust: an IoT field study of ChatGPT use", "T2  - Journal of Testing",
                     "DO  - 10.1234/ABC.2018_1", "UR  - https://doi.org/10.1234/ABC.2018_1", "ID  - A_2018",
                     "ER  - ", ""]
    assert "\n" not in text.replace("\r\n", "")   # every line ends with CR LF


def test_ris_generic_type_and_no_blank_lines():
    text = le.papers_to_ris(PAPERS)
    assert "\r\n\r\n" not in text
    assert text.count("TY  - ") == text.count("ER  - ") == 4
    d = le.paper_to_ris(PAPERS[3])
    assert d.split("\r\n") == ["TY  - GEN", "AU  - Park", "TI  - Working paper", "ID  - D_2024", "ER  - "]


def test_ris_reads_back_with_rispy():
    rispy = pytest.importorskip("rispy")
    entries = rispy.loads(le.papers_to_ris(PAPERS))
    assert [e["type_of_reference"] for e in entries] == ["JOUR", "JOUR", "JOUR", "GEN"]
    assert entries[0]["authors"] == ["Smith, John", "O'Neil, Ann B."]
    assert entries[0]["year"] == "2018"
    assert entries[0]["doi"] == "10.1234/ABC.2018_1"
    assert entries[1]["authors"] == ["Nguyễn, Văn A", "Lee, S."]
    assert entries[1]["secondary_title"] == "Management Science"


# ------------------------------------------------------------------ BibTeX
def test_bibtex_entry_format():
    entry = le.paper_to_bibtex(PAPERS[0])
    assert entry == (
        "@article{A_2018,\n"
        "  author = {Smith, John and O'Neil, Ann B.},\n"
        "  title = {{AI} advice \\& trust: an {IoT} field study of {ChatGPT} use},\n"
        "  journal = {Journal of Testing},\n"
        "  year = {2018},\n"
        "  doi = {10.1234/ABC.2018_1},\n"
        "  url = {https://doi.org/10.1234/ABC.2018_1}\n"
        "}")


def test_bibtex_escaping_misc_and_unique_keys():
    assert le.bib_escape("50% {robots} #1 $5 a_b ~ ^") == r"50\% \{robots\} \#1 \$5 a\_b \textasciitilde{} \textasciicircum{}"
    assert le.bib_title("COVID-19 and Machine learning") == "{COVID-19} and Machine learning"
    misc = le.paper_to_bibtex(PAPERS[3])
    assert misc.startswith("@misc{D_2024,") and "journal" not in misc and "year" not in misc
    used = set()
    assert [le.bib_key(k, used) for k in ("Kim_2023", "Kim_2023", "kim_2023", "Kim 2023 (x)", "")] == \
        ["Kim_2023", "Kim_2023b", "kim_2023c", "Kim_2023_x", "paper"]


def test_bibtex_reads_back_with_bibtexparser():
    bibtexparser = pytest.importorskip("bibtexparser")
    if not hasattr(bibtexparser, "parse_string"):
        pytest.skip("bibtexparser v2 API needed")
    lib = bibtexparser.parse_string(le.papers_to_bibtex(PAPERS))
    assert not lib.failed_blocks
    assert [e.key for e in lib.entries] == ["A_2018", "B_2019", "C_2022", "D_2024"]
    assert [e.entry_type for e in lib.entries] == ["article", "article", "article", "misc"]
    b = lib.entries[1]
    assert b.fields_dict["author"].value == "Nguyễn, Văn A and Lee, S."
    assert b.fields_dict["doi"].value == "10.5678/xyz"
    assert lib.entries[2].fields_dict["title"].value == r"Reliance on \{robots\} at 50\% load"


def test_export_citations_from_db(temp_db):
    events = []
    bib = le.export_citations("bibtex", on_status=lambda c, p: events.append((c, p)))
    assert bib.count("@") == 4
    ris = le.export_citations("ris", citekeys=["B_2019"], on_status=lambda c, p: events.append((c, p)))
    assert ris.count("TY  - ") == 1 and "ID  - B_2019" in ris
    assert events == [("export_citations_ready", {"fmt": "bibtex", "entries": 4, "incomplete": 1, "missing_doi": 1}),
                      ("export_citations_ready", {"fmt": "ris", "entries": 1, "incomplete": 0, "missing_doi": 0})]
    with pytest.raises(ValueError):
        le.export_citations("endnote", papers=[])
