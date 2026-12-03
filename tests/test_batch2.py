"""Batch 2 (FB-07 theory gaps, FB-08 research model from a gap): merged theory names (core/theory.py),
gap type 6 (core/gaps.py), hypothesis evidence, suggestions, add / drop and the search query
(core/research_model.py), OpenAlex search (core/openalex.py, fake session) and the app section.
Fake LLM, temporary DB. No network.

Run from the project root:  python -m pytest tests/test_batch2.py -q
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import core.db as db  # noqa: E402
from core import gaps as gp  # noqa: E402
from core import openalex  # noqa: E402
from core import research_model as rm  # noqa: E402
from core.theory import TheoryIndex, merge, paper_theories  # noqa: E402
from test_research_model import app, card, click, data, keys  # noqa: E402,F401  (fixtures)


# ------------------------------------------------------------------ core/theory.py
def test_theory_spellings_are_merged_without_guessing():
    raw = {"A": ["Technology Acceptance Model (TAM)"], "B": ["TAM", "the theory of planned behaviour"],
           "C": ["Extended Unified Theory of Acceptance and Use of Technology (UTAUT2)",
                 "Unified Theory of Acceptance and Use of Technology (UTAUT)"],
           "D": ["technology acceptance model", "NA", "Theory of Planned Behavior (TPB)", "none"],
           "E": ["UTAUT2"], "F": []}
    out = merge(raw)
    tam, tpb = "Technology Acceptance Model (TAM)", "Theory of Planned Behavior (TPB)"
    assert out["A"] == [tam] and out["B"] == [tam, tpb] and out["D"] == [tam, tpb]
    assert len(out["C"]) == 2                       # UTAUT and UTAUT2 stay different theories
    assert out["E"] == ["Extended Unified Theory of Acceptance and Use of Technology (UTAUT2)"]
    assert out["F"] == []
    idx = TheoryIndex(["Unified Theory of Acceptance and Use of Technology"])   # no acronym anywhere
    assert idx.key("UTAUT") == "utaut" != idx.key("Unified Theory of Acceptance and Use of Technology")


def test_paper_theories_reads_the_column_then_the_extraction(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "th.db"))
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, extraction_json, theories) VALUES "
                 "('A_2024', 'a.pdf', '{}', ?)", (json.dumps(["Technology Acceptance Model (TAM)"]),))
    conn.execute("INSERT INTO papers (citekey, pdf_filename, extraction_json) VALUES ('B_2024', 'b.pdf', ?)",
                 (json.dumps({"paper_info": {"base_theories": ["TAM"]}}),))
    conn.execute("INSERT INTO papers (citekey, pdf_filename, extraction_json) VALUES ('C_2024', 'c.pdf', 'bad')")
    conn.execute("INSERT INTO papers (citekey, pdf_filename) VALUES ('D_2024', 'd.pdf')")     # not analyzed
    conn.commit()
    conn.close()
    tam = ["Technology Acceptance Model (TAM)"]
    assert paper_theories() == {"A_2024": tam, "B_2024": tam, "C_2024": []}
    assert paper_theories(["B_2024"]) == {"B_2024": tam}


# ------------------------------------------------------------------ gap type 6
def t(ck, x, y, sign="+", role="direct", row=1):
    return {"citekey": ck, "row_no": row, "x": x, "y": y, "sign": sign, "role": role, "page": 3, "quote": "q",
            "moderators": [], "mediator": None}


def test_theory_gaps_three_rules():
    tests = [t("P1", "A", "B"), t("P2", "A", "B"),                         # atheoretical
             t("P1", "C", "D"), t("P2", "C", "D"), t("P3", "C", "D"),       # single theory (P3 names none)
             t("P1", "E", "F"), t("P2", "E", "F", "-"),                    # conflict: TAM (+) vs TPB (-)
             t("P3", "G", "H"),                                            # one paper: never a gap
             t("P1", "I", "J"), t("P2", "I", "J", "-")]                    # different signs, same theory
    theories = {"P1": ["TAM"], "P2": ["TAM"], "P3": []}
    theories_cd = {"P1": ["TAM"], "P2": ["TAM"], "P3": []}
    assert gp.find_theory_gaps(tests[:2], {}) == []        # papers without saved data are unknown
    gaps = gp.find_theory_gaps(tests[:2], {"P1": [], "P2": []})
    assert [(g["reason_code"], g["x"], g["y"], g["strength"]) for g in gaps] == [("atheoretical", "A", "B", "medium")]
    single = gp.find_theory_gaps(tests[2:5], theories_cd)
    assert [g["reason_code"] for g in single] == ["single_theory"]
    assert single[0]["params"] == {"theory": "TAM", "papers": ["P1", "P2", "P3"], "n_without": 1}
    conflict = gp.find_theory_gaps(tests[5:7], {"P1": ["TAM"], "P2": ["TPB"]})
    assert conflict[0]["reason_code"] == "theory_conflict"
    assert conflict[0]["params"]["by_sign"] == {"+": ["TAM"], "-": ["TPB"]}
    assert gp.find_theory_gaps(tests[7:8], theories) == []
    assert [g["reason_code"] for g in gp.find_theory_gaps(tests[8:], theories)] == ["single_theory"]
    assert gp.find_theory_gaps(tests, None) == []          # no theory data: type 6 does not run
    assert gp.find_theory_gaps([t("P1", "A", "B", role="mediation"), t("P2", "A", "B", role="mediation")],
                               {"P1": [], "P2": []}) == []
    assert 6 in gp.MVP_TYPES and gp.GAP_TYPES[6] == "theoretical"
    assert {g["type"] for g in gp.find_gaps(tests, theories=theories, types=[6])} == {6}


def test_theory_gap_lines_are_translated():
    from ui.v2.i18n import V2_TEXT
    from ui.v2.progress import GAP_REASON_CODES, gap_line
    g = gp.find_theory_gaps([t("P1", "E", "F"), t("P2", "E", "F", "-")], {"P1": ["TAM"], "P2": ["TPB"]})[0]
    code, params = gap_line(g)
    assert code == "theory_conflict" and params == {"sides": "+: TAM; −: TPB"}
    for lang in V2_TEXT.values():
        for c in ("atheoretical", "single_theory", "theory_conflict"):
            assert c in GAP_REASON_CODES and "gapr_" + c in lang
        assert "gaptype_6" in lang
        lang["gapr_" + code].format(**params)


# ------------------------------------------------------------------ research model (FB-08)
MODEL_TESTS = [t("P1", "X", "Y"), t("P2", "X", "Y", "0"), t("P1", "X", "M"), t("P2", "M", "Y", "-"),
               t("P3", "Z", "Y"), t("P3", "X", "W"),
               dict(t("P4", "X", "Y", "+", "moderation"), moderators=["Age"]),
               dict(t("P4", "X", "Y", "+", "mediation"), mediator="Trust")]


def test_edge_support_statuses():
    th = {"P1": ["TAM"], "P2": ["TPB"]}
    direct = rm.edge_support({"kind": "direct", "x": "X", "y": "Y", "via": None}, MODEL_TESTS, th)
    assert direct["status"] == "tested" and direct["papers"] == ["P1", "P2"] and (direct["pos"], direct["ns"]) == (1, 1)
    assert direct["theories"] == ["TAM", "TPB"] and direct["citations"][0] == {"citekey": "P1", "page": 3, "quote": "q"}
    legs = rm.edge_support({"kind": "mediation", "x": "X", "y": "Y", "via": "M"}, MODEL_TESTS)
    assert legs["status"] == "legs_only" and legs["papers"] == ["P1", "P2"]
    med = rm.edge_support({"kind": "mediation", "x": "X", "y": "Y", "via": "Trust"}, MODEL_TESTS)
    assert med["status"] == "tested" and med["papers"] == ["P4"]
    mod = rm.edge_support({"kind": "moderation", "x": "X", "y": "Y", "via": "Age"}, MODEL_TESTS)
    assert mod["status"] == "tested"
    none = rm.edge_support({"kind": "moderation", "x": "X", "y": "Y", "via": "Gender"}, MODEL_TESTS)
    assert none["status"] == "needs_citation" and none["n_papers"] == 0


def test_search_query_is_boolean_with_phrases():
    e = {"kind": "mediation", "x": "Perceived risk (5 items)", "y": 'Use "intention"', "via": "Trust"}
    assert rm.search_query(e) == '"Perceived risk" AND "Use intention" AND "Trust"'
    assert rm.search_query({"kind": "direct", "x": "A", "y": "B", "via": None}) == '"A" AND "B"'


def test_suggestions_from_the_library():
    edges = [{"id": "H1", "kind": "direct", "x": "X", "y": "Y", "via": None, "direction": "?"}]
    sugs = rm.suggest_additions(edges, MODEL_TESTS)
    got = {(s["kind"], s["name"], s["edge"]["kind"], s["edge"]["x"], s["edge"]["y"]) for s in sugs}
    assert got == {("antecedent", "Z", "direct", "Z", "Y"), ("antecedent", "M", "direct", "M", "Y"),
                   ("mediator", "M", "mediation", "X", "Y"),
                   ("moderator", "Age", "moderation", "X", "Y"), ("outcome", "W", "direct", "X", "W"),
                   ("outcome", "M", "direct", "X", "M")}
    assert next(s for s in sugs if s["name"] == "M" and s["kind"] == "mediator")["papers"] == ["P1", "P2"]
    assert [s["kind"] for s in sugs] == sorted((s["kind"] for s in sugs),
                                               key=["antecedent", "mediator", "moderator", "outcome"].index)


def test_edit_edges_adds_drops_and_renumbers():
    edges = [{"id": "H1", "kind": "direct", "x": "X", "y": "Y", "via": None, "direction": "?"},
             {"id": "H2", "kind": "moderation", "x": "X", "y": "Y", "via": "Age", "direction": "?"}]
    extra = [{"kind": "direct", "x": "Z", "y": "Y"}, {"kind": "direct", "x": "X", "y": "Y"},       # duplicate
             {"kind": "mediation", "x": "X", "y": "Y", "via": None}, {"kind": "direct", "x": "Y", "y": "Y"},
             {"kind": "mediation", "x": "X", "y": "Y", "via": "M"}]
    out = rm.edit_edges(edges, MODEL_TESTS, extra, [rm.edge_key(edges[1])])
    assert [(e["id"], e["kind"], e["x"], e["via"]) for e in out] == [
        ("H1", "direct", "X", None), ("H2", "direct", "Z", None), ("H3", "mediation", "X", "M")]
    assert out[1]["direction"] == "+"


def test_build_structure_adds_support_suggestions_and_changes(data):
    c = card(moderators_tested=["Age"])
    model = rm.build_structure(c)
    h1 = model["edges"][0]
    assert h1["support"]["status"] == "tested" and h1["support"]["papers"] == ["P1_2020", "P2_2021"]
    assert h1["support"]["theories"] == ["Agency Theory"] and h1["search_query"] == '"Transparency" AND "Trust"'
    assert model["needs_citation"] == [] and any(s["name"] == "Effort" for s in model["suggestions"])
    effort = next(s for s in model["suggestions"] if s["name"] == "Effort")["edge"]
    changed = rm.build_structure(c, extra=[effort], drop=[rm.edge_key(model["edges"][1])])
    assert [(e["id"], e["x"], e["y"], e["kind"]) for e in changed["edges"]] == [
        ("H1", "Transparency", "Trust", "direct"), ("H2", "Transparency", "Effort", "direct")]
    pair = rm.build_structure(card("unlinked", None, None), pair={"x": "Effort", "y": "Trust"})
    assert pair["needs_citation"] == ["H1"] and pair["edges"][0]["support"]["status"] == "needs_citation"


def test_export_has_the_evidence_column(data):
    from test_research_model import GOOD, LAB, fake, run
    lab = dict(LAB, support="Evidence", query="Query", st_tested="Tested", st_needs_citation="Needs citation",
               st_legs_only="Legs only")
    g, r = run(fake(GOOD))
    rows = rm._tables(r["model"], lab)[0]
    assert rows[1] == ["id", "text", "theory", "Evidence", "Query"]
    assert rows[2][0][3].startswith("Tested: P1_2020, P2_2021") and rows[2][0][4] == '"Transparency" AND "Trust"'
    assert rm.support_text(None, lab) == "" and rm.support_text({"status": "needs_citation", "papers": []}, lab) \
        == "Needs citation"


# ------------------------------------------------------------------ OpenAlex search (fake session)
class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params)))
        works = [{"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1234/known", "title": "Known"},
                 {"id": "https://openalex.org/W2", "doi": "https://doi.org/10.1234/new", "title": "New one",
                  "publication_year": 2025}]
        return FakeResponse({"results": works, "meta": {"cost_usd": 0.001}})


def test_search_works_sends_the_query_and_skips_library_papers():
    session = FakeSession()
    client = openalex.Client("key", session=session)
    out = openalex.search_works(client, '"A" AND "B"', limit=5, known_dois=["10.1234/KNOWN"])
    assert [c["title"] for c in out] == ["New one"] and out[0]["direction"] == "search"
    url, params = session.calls[0]
    assert url.endswith("/works") and params["search"] == '"A" AND "B"' and params["per_page"] == 5


# ------------------------------------------------------------------ the app section
def test_app_shows_evidence_and_rebuilds_with_a_suggestion(app):
    go, ask = app
    db.save_approved_gap(card(), "q")
    at = click(go(), "rm_build")
    captions = [c.value or "" for c in at.caption]
    assert any("📚 2" in c and "P1_2020, P2_2021" in c for c in captions), captions
    add = next(m for m in at.multiselect if (m.key or "").startswith("rm_add_"))
    effort = next(i for i in add.options if "Effort" in i)
    add.select(effort).run()
    click(at, next(k for k in keys(at) if (k or "").startswith("rm_rebuild_")))
    assert len(ask.calls) >= 2 and "rm_approve" in keys(at)
    assert any((tx.key or "").startswith("rm_H2_") for tx in at.text_area)        # H2 = Transparency -> Effort


def test_app_warns_about_a_path_without_papers(app):
    go, _ = app
    db.save_approved_gap(card("unlinked", None, None, gid="8:a"), "q")
    at = go()
    at.selectbox(key="rm_x_8:a").select("Effort").run()
    at.selectbox(key="rm_y_8:a").select("Trust").run()
    click(at, "rm_build")
    assert any("trích dẫn" in w.value for w in at.warning)          # default language: Vietnamese
    assert any('"Effort" AND "Trust"' in c.value for c in at.code)
