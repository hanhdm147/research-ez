"""Tests for core/md_export.py: Gap Cards and research models to Markdown with APA citations.

Fake data only; the database tests use a temporary file (db.DB_PATH), never research_gap.db.
Run: python -m pytest tests/test_md_export.py -q
"""

import io
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import core.db as db  # noqa: E402
from core import md_export as mx  # noqa: E402

PAPERS = {
    "Kim_2023": {"citekey": "Kim_2023", "authors": "Kim, Jae-Won; Lee, S.; Park, H. J.", "year": 2023,
                 "title": "Algorithm aversion in hiring: Evidence from a field study", "journal": "MIS Quarterly",
                 "doi": "https://doi.org/10.25300/MISQ/2023/1"},
    "Taudien_2026": {"citekey": "Taudien_2026", "authors": "Anna Taudien and Peter van der Berg", "year": 2026,
                     "title": "Who decides? Human-AI delegation", "journal": "Information Systems Research",
                     "doi": "doi:10.1287/isre.2026.1"},
    "Solo_2020": {"citekey": "Solo_2020", "authors": "Solo, Han", "year": 2020, "title": "A single author paper",
                  "journal": None, "doi": None},
}


def make_card(**over):
    card = {"gap_id": "1:mixed:ai-advice|advice-taking", "gap_type": 1, "type_code": "conflicting_evidence",
            "reason_code": "mixed_results", "x": "AI Advice", "y": "Advice Taking", "strength": "high",
            "title": "Mixed effects of AI advice on advice taking",
            "description": "One paper finds a positive effect, another a negative one.",
            "research_question": "When does AI advice increase advice taking?",
            "citations": [{"citekey": "Kim_2023", "page": 7, "quote": "AI advice increased advice taking."},
                          {"citekey": "Taudien_2026", "page": 12, "quote": "Participants relied less on AI."}],
            "novelty_label": "partly_done",
            "related_papers": [{"openalex_id": "W1", "title": "Trust in algorithms", "year": 2022, "journal": "JMIS",
                                "doi": "10.1/x", "verdict": "similar", "why": "Same X", "cited_by_count": 40}],
            "novelty": {"queries": ["ai advice taking"], "n_found": 30, "n_read": 12, "searched_on": "2026-12-01"},
            "search_queries": ["AI advice taking moderators"], "params": {}, "status": "approved"}
    card.update(over)
    return card


def make_model(gap_id="1:mixed:ai-advice|advice-taking", **over):
    model = {"gap_id": gap_id, "title": "Mixed effects of AI advice on advice taking",
             "research_question": "When does AI advice increase advice taking?", "novelty_label": "partly_done",
             "hypotheses": [
                 {"id": "H1", "kind": "direct", "x": "AI Advice", "y": "Advice Taking", "via": None,
                  "direction": "+", "text": "AI advice is positively associated with advice taking.",
                  "theory": "Dual Process Theory", "source": "ai"},
                 {"id": "H2", "kind": "moderation", "x": "AI Advice", "y": "Advice Taking", "via": "Task Type",
                  "direction": "?", "text": "Task type moderates the relationship.", "theory": "", "source": "user"},
                 {"id": "H3", "kind": "mediation", "x": "AI Advice", "y": "Advice Taking", "via": "Trust",
                  "direction": "?", "text": "Trust mediates the relationship.", "theory": "", "source": "template"}],
             "measures": [{"construct": "AI Advice", "variable": "advice source", "measure": "AI vs human",
                           "citekey": "Kim_2023", "page": 7}],
             "no_measure": ["Task Type"],
             "theories": [{"theory": "Dual Process Theory", "papers": ["Taudien_2026", "Kim_2023"]}],
             "methods": [{"method": "OLS", "n_tests": 3, "papers": ["Kim_2023"]}],
             "citations": [{"citekey": "Kim_2023", "page": 7, "quote": "AI advice increased advice taking."}]}
    model.update(over)
    return model


# ------------------------------------------------------------------ APA
@pytest.mark.parametrize("raw, surname, formatted", [
    ("Kim, Jae-Won", "Kim", "Kim, J.-W."),
    ("Kim, J. W.", "Kim", "Kim, J. W."),
    ("Kim, JW", "Kim", "Kim, J. W."),
    ("Anna Taudien", "Taudien", "Taudien, A."),
    ("Peter van der Berg", "van der Berg", "van der Berg, P."),
    ("Ludwig van Beethoven", "van Beethoven", "van Beethoven, L."),
    ("Plato", "Plato", "Plato"),
])
def test_apa_author(raw, surname, formatted):
    assert mx.apa_author(raw) == (surname, formatted)


def test_apa_author_list_lengths():
    names = [f"A{i}, B." for i in range(1, 25)]
    assert mx.apa_author_list(names[:1]) == "A1, B."
    assert mx.apa_author_list(names[:2]) == "A1, B., & A2, B."
    assert mx.apa_author_list(names[:3]) == "A1, B., A2, B., & A3, B."
    twenty = mx.apa_author_list(names[:20])
    assert twenty.endswith("& A20, B.") and "A19, B.," in twenty
    many = mx.apa_author_list(names)     # 24 authors: first 19, ellipsis, last
    assert "A19, B., . . . A24, B." in many and "A20" not in many and "&" not in many


def test_references_and_intext():
    c = mx.Citations(PAPERS)
    assert c.intext("Kim_2023") == "(Kim et al., 2023)"
    assert c.intext("Kim_2023", 7) == "(Kim et al., 2023, PDF p. 7)"
    assert c.intext("Taudien_2026") == "(Taudien & van der Berg, 2026)"
    assert c.intext("Solo_2020") == "(Solo, 2020)"
    assert c.intext_many(["Taudien_2026", "Kim_2023", "Kim_2023"]) == \
        "(Kim et al., 2023; Taudien & van der Berg, 2026)"
    assert c.reference("Kim_2023") == ("Kim, J.-W., Lee, S., & Park, H. J. (2023). Algorithm aversion in hiring: "
                                       "Evidence from a field study. *MIS Quarterly*. "
                                       "https://doi.org/10.25300/MISQ/2023/1")
    # title ending with "?" gets no extra period; "doi:" prefix removed
    assert c.reference("Taudien_2026") == ("Taudien, A., & van der Berg, P. (2026). Who decides? Human-AI "
                                           "delegation. *Information Systems Research*. "
                                           "https://doi.org/10.1287/isre.2026.1")
    assert c.reference("Solo_2020") == "Solo, H. (2020). A single author paper."
    assert c.reference_list() == [c.reference(k) for k in ("Kim_2023", "Solo_2020", "Taudien_2026")]
    assert c.missing_meta() == []


def test_same_author_year_gets_letters_and_nd():
    papers = {"A": {"citekey": "A", "authors": "Lee, S.", "year": 2021, "title": "Beta study"},
              "B": {"citekey": "B", "authors": "Lee, S.", "year": 2021, "title": "Alpha study"},
              "C": {"citekey": "C", "authors": "Doe, J.", "year": None, "title": "Undated"},
              "D": {"citekey": "D", "authors": None, "first_author": None, "year": 2019, "title": "No author"}}
    c = mx.Citations(papers)
    c.use(["A", "B", "C", "D"])
    assert c.intext("B") == "(Lee, 2021a)" and c.intext("A") == "(Lee, 2021b)"
    assert c.intext("C") == "(Doe, n.d.)"
    assert c.intext("D") == "(*No author*, 2019)"
    assert c.reference("D") == "No author. (2019)."
    assert c.reference_list()[0].startswith("Doe, J. (n.d.).")
    assert set(c.missing_meta()) == {"C", "D"}


def test_unknown_citekey_is_reported_not_invented():
    c = mx.Citations(PAPERS)
    assert c.intext("Ghost_2024", 3) == "(Ghost\\_2024, PDF p. 3)"
    assert "[not in the paper library]" in c.reference("Ghost_2024")
    assert c.missing_meta() == ["Ghost_2024"]


# ------------------------------------------------------------------ Markdown safety
def test_md_escapes_layout_breakers():
    assert mx.md("a | b") == "a \\| b"
    assert mx.md("#tag and $x$") == "\\#tag and \\$x\\$"
    assert mx.md("- not a list") == "\\- not a list"
    assert mx.md("1. not a list") == "1\\. not a list"
    assert mx.md("line\nbreak  here") == "line break here"
    assert mx.md(None) == ""


# ------------------------------------------------------------------ Gap Cards
def test_card_has_every_required_field():
    c = mx.Citations(PAPERS)
    text = mx.card_markdown({"card": make_card(), "question": "Gaps about AI advice?",
                             "created_at": "2026-12-01 21:00:00"}, c)
    for heading in ("# Mixed effects of AI advice on advice taking", "| Gap type | 1 – Conflicting evidence |",
                    "## Description", "## Suggested research question", "## Evidence from the papers",
                    "## Related outside papers (OpenAlex)", "## References"):
        assert heading in text
    assert "🟡 Partly done (read 12 of 30 papers found, searched on 2026-12-01)" in text
    assert "> “AI advice increased advice taking.” (Kim et al., 2023, PDF p. 7)" in text
    assert "| Question asked | Gaps about AI advice? |" in text
    assert "*Trust in algorithms* (2022). JMIS. https://doi.org/10.1/x — similar; cited by 40; Same X" in text
    assert "(missing)" not in text
    assert mx.missing_fields(make_card()) == []


def test_missing_fields_are_written_and_reported():
    card = make_card(description="  ", citations=[{"citekey": "Kim_2023", "page": None, "quote": "x"}],
                     novelty_label=None, related_papers=None, gap_type=9)
    assert mx.missing_fields(card) == ["gap_type", "description", "citations", "novelty_label", "related_papers"]
    events = []
    res = mx.export_markdown([card], papers=PAPERS, on_status=lambda code, p: events.append((code, p)))
    assert res["markdown"].count("*(missing)*") == 5
    assert res["incomplete"] == {card["gap_id"]: mx.missing_fields(card)}
    assert ("mdexport_incomplete", {"gap_id": card["gap_id"],
                                    "fields": "gap_type, description, citations, novelty_label, related_papers"}) in events


def test_not_checked_card_says_so_and_pipe_does_not_break_table():
    card = make_card(novelty_label="not_checked", related_papers=[], novelty={}, x="A | B")
    text = mx.card_markdown(card, mx.Citations(PAPERS))
    assert "⚪ Not checked |" in text
    assert "None found (novelty not checked)." in text
    row = next(line for line in text.splitlines() if line.startswith("| X → Y"))
    assert len(re.findall(r"(?<!\\)\|", row)) == 3       # still two columns


def test_labels_translate_headings():
    text = mx.card_markdown(make_card(), mx.Citations(PAPERS),
                            labels={"description": "Mô tả", "type_1": "Bằng chứng trái ngược", "pdf_page": "tr. PDF"})
    assert "## Mô tả" in text and "1 – Bằng chứng trái ngược" in text and "PDF p." not in text


# ------------------------------------------------------------------ research models
def test_mermaid_diagram():
    chart = mx.mermaid(make_model())
    assert chart.splitlines()[0] == "flowchart LR"
    assert 'n0["AI Advice"]' in chart and 'n2["Task Type"]' in chart
    assert 'n0 -->|"H1 (+)"| n1' in chart
    assert 'n2 -.->|"H2: AI Advice → Advice Taking"| n1' in chart
    assert 'n0 -.->|"H3"| n3' in chart and "n3 -.-> n1" in chart
    quoted = mx.mermaid({"hypotheses": [{"id": "H1", "kind": "direct", "x": 'The "X"', "y": "Y", "direction": "?"}]})
    assert 'n0["The #quot;X#quot;"]' in quoted and '-->|"H1"|' in quoted


def test_model_markdown_tables():
    text = mx.model_markdown({"model": make_model()}, mx.Citations(PAPERS))
    assert "```mermaid" in text
    assert ("| H2 | Task type moderates the relationship. *(edited)* | – | AI Advice → Advice Taking, "
            "moderated by Task Type | no direction |") in text
    assert "| AI Advice | advice source | AI vs human | (Kim et al., 2023, PDF p. 7) |" in text
    assert "| Task Type | – | *No measure in the approved papers* | – |" in text
    assert "| Dual Process Theory | (Kim et al., 2023; Taudien & van der Berg, 2026) |" in text
    assert "| OLS | 3 | (Kim et al., 2023) |" in text
    assert "## References" in text


# ------------------------------------------------------------------ whole documents
def test_export_markdown_groups_models_under_their_gap():
    other = make_card(gap_id="2:void:x|y", gap_type=2, title="Untested link", citations=[
        {"citekey": "Solo_2020", "page": 3, "quote": "Future research should test this."}])
    orphan = make_model(gap_id="8:author:z", title="Model of a gap not exported")
    events = []
    res = mx.export_markdown([make_card(), other], [make_model(), orphan], PAPERS, today="2026-12-02",
                             on_status=lambda code, p: events.append((code, p)))
    text = res["markdown"]
    assert text.startswith('---\ntitle: "Approved research gaps"\nexported: "2026-12-02"')
    assert text.index("## Mixed effects") < text.index("### Research model: Mixed effects") < text.index("## Untested link")
    assert text.index("## Research models of other gaps") < text.index("### Research model: Model of a gap not exported")
    assert text.count("\n## References") == 1               # one reference list at the end
    refs = text.split("\n## References\n", 1)[1]
    assert refs.index("Kim, J.-W.") < refs.index("Solo, H.") < refs.index("Taudien, A.")
    assert "1. Mixed effects of AI advice on advice taking" in text      # contents
    assert res["n_cards"] == 2 and res["n_models"] == 2 and res["incomplete"] == {} and res["missing_meta"] == []
    assert events[-1] == ("mdexport_ready", {"n_cards": 2, "n_models": 2, "n_refs": 3})
    assert {code for code, _ in events} <= set(mx.EVENT_CODES)


def test_export_without_front_matter_and_without_data():
    text = mx.export_markdown([make_card()], papers=PAPERS, front_matter=False)["markdown"]
    assert text.startswith("# Approved research gaps")
    events = []
    res = mx.export_markdown([], [], PAPERS, on_status=lambda code, p: events.append(code))
    assert res["markdown"] == "" and events == ["mdexport_no_data"]


def test_export_reports_papers_missing_from_library():
    card = make_card(citations=[{"citekey": "Ghost_2024", "page": 2, "quote": "Something."}])
    events = []
    res = mx.export_markdown([card], papers=PAPERS, on_status=lambda code, p: events.append((code, p)))
    assert res["missing_meta"] == ["Ghost_2024"]
    assert ("mdexport_missing_meta", {"n": 1, "citekeys": "Ghost_2024"}) in events


def test_zip_for_obsidian_and_notion():
    same_title = make_card(gap_id="3:ctx:a", gap_type=3, title="Mixed effects of AI advice on advice taking")
    bad = make_card(gap_id="5:measure:b", gap_type=5, title='CON: what/why? "quotes" #1')
    res = mx.export_markdown_zip([make_card(), same_title, bad], [make_model()], PAPERS, today="2026-12-02")
    z = zipfile.ZipFile(io.BytesIO(res["zip"]))
    names = z.namelist()
    assert names == res["files"]
    assert names == ["Mixed effects of AI advice on advice taking.md",
                     "Mixed effects of AI advice on advice taking (2).md", "CON what why quotes 1.md", "index.md"]
    first = z.read(names[0]).decode("utf-8")
    assert first.startswith("---\ntitle: \"Mixed effects of AI advice on advice taking\"\n")
    assert 'gap_type: 1\n' in first and 'tags: ["research-gap", "gap-type-1"]' in first
    assert "## Research model: Mixed effects" in first and first.count("## References") == 1
    second = z.read(names[1]).decode("utf-8")
    assert "Research model" not in second                    # the model belongs to the first gap only
    index = z.read("index.md").decode("utf-8")
    assert "- [Mixed effects of AI advice on advice taking](<Mixed effects of AI advice on advice taking.md>)" in index
    for n in names:
        assert not re.search(r'[<>:"/\\|?*]', n)


def test_safe_filename_windows_reserved():
    used = set()
    assert mx.safe_filename("CON", used) == "_CON.md"
    assert mx.safe_filename("...", used) == "gap.md"
    assert mx.safe_filename("x" * 200, used) == "x" * 80 + ".md"


# ------------------------------------------------------------------ database
@pytest.fixture
def temp_db(monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(Path(tempfile.mkdtemp()) / "export.db"))
    db.init_db()
    conn = db.get_connection()
    for p in PAPERS.values():
        conn.execute("INSERT INTO papers (citekey, authors, year, title, journal, doi) VALUES (?, ?, ?, ?, ?, ?)",
                     (p["citekey"], p["authors"], p["year"], p["title"], p["journal"], p["doi"]))
    conn.commit()
    conn.close()
    return db.DB_PATH


def _add_step6_tables():
    """The approved_gaps / research_models tables as step 6b-6d create them."""
    conn = db.get_connection()
    conn.execute("""CREATE TABLE IF NOT EXISTS approved_gaps (gap_id TEXT PRIMARY KEY, gap_type INTEGER NOT NULL, x TEXT, y TEXT,
        title TEXT NOT NULL, description TEXT NOT NULL, research_question TEXT NOT NULL, novelty_label TEXT,
        status TEXT NOT NULL, question TEXT, card_json TEXT NOT NULL,
        created_at TEXT DEFAULT (datetime('now', 'localtime')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS research_models (thread_id TEXT PRIMARY KEY, gap_id TEXT NOT NULL,
        model_json TEXT NOT NULL, created_at TEXT DEFAULT (datetime('now', 'localtime')))""")
    for card, when in ((make_card(), "2026-12-01 20:00:00"),
                       (make_card(gap_id="2:void:x|y", gap_type=2, title="Second"), "2026-12-01 21:00:00")):
        conn.execute("INSERT INTO approved_gaps (gap_id, gap_type, x, y, title, description, research_question, "
                     "novelty_label, status, question, card_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (card["gap_id"], card["gap_type"], card["x"], card["y"], card["title"], card["description"],
                      card["research_question"], card["novelty_label"], card["status"], "my question",
                      json.dumps(card, ensure_ascii=False), when))
    conn.execute("INSERT INTO research_models (thread_id, gap_id, model_json) VALUES (?, ?, ?)",
                 ("t1", make_model()["gap_id"], json.dumps(make_model(), ensure_ascii=False)))
    conn.commit()
    conn.close()


def test_load_before_step6_tables_exist(temp_db):
    data = mx.load_export_inputs()
    assert data["cards"] == [] and data["models"] == []
    assert set(data["papers"]) == set(PAPERS)


def test_load_and_export_from_db(temp_db):
    _add_step6_tables()
    data = mx.load_export_inputs()
    assert [r["gap_id"] for r in data["cards"]] == [make_card()["gap_id"], "2:void:x|y"]
    assert data["cards"][0]["card"]["title"] == make_card()["title"]
    assert data["models"][0]["model"]["gap_id"] == make_card()["gap_id"]
    res = mx.export_markdown(data["cards"], data["models"], data["papers"], today="2026-12-02")
    assert "| Question asked | my question |" in res["markdown"]
    assert "| Approved on | 2026-12-01 20:00:00 |" in res["markdown"]
    assert "### Research model: Mixed effects" in res["markdown"]
    only = mx.load_export_inputs(gap_ids=["2:void:x|y"])
    assert [r["gap_id"] for r in only["cards"]] == ["2:void:x|y"] and only["models"] == []
