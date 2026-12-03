"""Tests for the core modules of feedback batches A / B (FB-10 to FB-33): flags, roles,
small-library gap finders, TCCM, journal ranking, project scope, the quick OpenAlex check and the
v5.1 extraction fields. No network, no LLM.

    python -m pytest tests/test_batch_ab.py -q
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import flags, gaps_small, journal_rank, roles, scope, tccm  # noqa: E402


def _t(ck, x, y, sign="+", role="direct", **kw):
    return {"citekey": ck, "x": x, "y": y, "sign": sign, "role": role, "page": 3, "quote": f"{x} {y} {ck}",
            "verify_status": "VERIFIED", **kw}


# ------------------------------------------------------------------ A1 (FB-11)
def test_row_flags_only_for_rows_that_need_a_look():
    assert flags.row_flags({"verify_status": "VERIFIED"}) == []
    assert flags.row_flags({"verify_status": "UNVERIFIED"}) == ["unverified"]
    assert flags.row_flags({"verify_status": "PAGE_FIXED", "page": 3, "verified_page": 7}) == ["page_fixed", "page_far"]
    assert flags.row_flags({"verify_status": "VERIFIED", "quote_type": "omnibus_summary"}) == ["omnibus", "no_value"]
    assert flags.row_flags({"verify_status": "VERIFIED", "quote_type": "omnibus_summary",
                            "effect_size": "β = .21"}) == ["omnibus"]


# ------------------------------------------------------------------ A2 (FB-12)
def test_roles_traits_outcome_kinds_and_aliases():
    assert roles.cross_theory_partner("Effort Expectancy", "Perceived Ease of Use")
    assert not roles.cross_theory_partner("Trust", "Perceived Ease of Use")
    assert roles.split_outcome("intention to recommend the hotel", "Behavioral Intention") == "Recommendation Intention"
    assert roles.split_outcome("purchase intention", "Behavioural Intention") == "Purchase Intention"
    assert roles.split_outcome("intention to use", "Behavioral Intention") == "Behavioral Intention"
    assert roles.native_construct("Effort expectancy", "Perceived Ease of Use") == "Effort Expectancy"
    tests = [_t("A", "Trust", "Intention"), _t("A", "Innovativeness", "Trust"), _t("B", "Ease", "Trust")]
    r = roles.construct_roles(tests)
    assert r["Innovativeness"] == "trait" and r["Trust"] == "mediator" and r["Intention"] == "outcome"
    assert roles.construct_roles(tests, {"trust": "antecedent"})["Trust"] == "antecedent"


# ------------------------------------------------------------------ A3 / A5 (FB-13, FB-15)
def test_evidence_pack_counts_roles_apart():
    tests = [_t("A", "X", "Y"), _t("B", "X", "Y", role="mediation", mediator="M"),
             _t("C", "X", "Y", role="moderation", moderators=["W"]), _t("D", "X", "M"), _t("D", "M", "Y")]
    pack = gaps_small.evidence_pack(tests, "X", "Y")
    assert pack["counts"] == {"direct": 1, "mediated": 1, "moderated": 1, "legs": 1}
    assert pack["papers"] == ["A", "B", "C"]


def test_conflict_needs_three_papers_and_no_cross_theory_alias():
    two = [_t("A", "X", "Y", "+"), _t("B", "X", "Y", "-")]
    assert gaps_small.conflict_allowed(two) == (False, "insufficient_replications")
    three = two + [_t("C", "X", "Y", "+")]
    assert gaps_small.conflict_allowed(three) == (True, "")
    alias = [_t("A", "EE", "Y", x_construct="Effort Expectancy"), _t("B", "EE", "Y", x_construct="Perceived Ease of Use"),
             _t("C", "EE", "Y", x_construct="Effort Expectancy")]
    assert gaps_small.conflict_allowed(alias) == (False, "cross_theory_alias")


def test_method_audit_flags_a_dominant_design():
    meta = {f"P{i}": {"design": "SURVEY_SEM", "cross_sectional": True, "outcome_class": ["intention"]}
            for i in range(6)}
    codes = {g["reason_code"] for g in gaps_small.find_method_audit(meta)}
    assert {"design_dominance", "cross_sectional", "intention_only"} <= codes
    assert all(g["type"] == 4 for g in gaps_small.find_method_audit(meta))
    assert gaps_small.find_method_audit(dict(list(meta.items())[:3])) == []   # fewer than 5 coded papers


def test_readiness_reports_numbers_for_every_kind():
    r = gaps_small.readiness(4, {"A": {"design": "SURVEY_SEM"}}, [_t("A", "X", "Y")])
    assert set(r) == {"method", "author", "mechanism", "thin", "conflict", "untested", "context"}
    assert r["untested"] == {"ready": False, "n": 4, "need": gaps_small.SMALL_LIBRARY}


# ------------------------------------------------------------------ A4 (FB-21)
def test_tccm_counts_sum_to_n_papers():
    papers = [{"citekey": "A", "year": 2020, "design": "SURVEY_SEM", "theories": '["TAM"]', "country": "Vietnam",
               "cross_sectional": 1, "outcome_class": '["intention"]', "extracted_at": "x"},
              {"citekey": "B", "year": 2021, "design": None, "theories": None, "country": None,
               "cross_sectional": None, "outcome_class": None, "extracted_at": "x"},
              {"citekey": "C", "year": 2022}]                                   # not analyzed: left out
    rows = tccm.paper_rows(papers, [_t("A", "X", "Y")])
    assert [r["citekey"] for r in rows] == ["A", "B"]
    for col, items in tccm.counts(rows).items():
        assert sum(i["n"] for i in items) >= len(rows), col
    assert sum(i["n"] for i in tccm.counts(rows)["design"]) == 2
    assert tccm.construct_matrix(rows)["cells"]["A"] == {"X": "A", "Y": "O"}


# ------------------------------------------------------------------ FB-33
def test_journal_rank_uses_openalex_abdc_and_the_curated_list():
    r = journal_rank.rank("Tourism Management", ["abdc-a-star", "fnege-1"])
    assert r["abdc"] == "A*" and r["ssci"] is True and "Tourism top" in r["lists"] and r["other"] == ["fnege-1"]
    assert journal_rank.badge_codes(r)[:2] == ["ABDC A*", "SSCI"]
    unknown = journal_rank.rank("Some Local Journal", [])
    assert unknown["ssci"] is None and journal_rank.badge_codes(unknown) == []
    assert journal_rank.rank("Harvard Business Review")["ssci"] is None   # never claimed when unsure


# ------------------------------------------------------------------ B1 (FB-20)
def test_scope_round_trip(tmp_path):
    p = tmp_path / "scope.json"
    assert scope.load_scope(p) == {"topic": "", "focal_dv": ""}
    scope.save_scope(" GenAI adoption in tourism ", "intention to use", p)
    s = scope.load_scope(p)
    assert s == {"topic": "GenAI adoption in tourism", "focal_dv": "intention to use"}
    assert scope.scope_words(s) == "GenAI adoption tourism"
    assert "focal outcome: intention to use" in scope.scope_line(s)
    assert scope.scope_line({"topic": "", "focal_dv": ""}) == ""


# ------------------------------------------------------------------ B4 (FB-19)
def test_quick_check_without_key_and_with_hits(monkeypatch):
    import core.novelty as nv
    card = {"x": "Trust", "y": "Intention", "title": "Trust and intention"}
    assert nv.quick_check(card, None, set())["reason"] == "no_key"
    monkeypatch.setattr(nv, "search", lambda client, qs, known: {"found": [{"title": str(i)} for i in range(9)]})
    res = nv.quick_check(card, object(), set(), "tourism")
    assert res["reason"] == "" and len(res["hits"]) == nv.QUICK_HITS and "tourism" in res["query"]


# ------------------------------------------------------------------ A7 (FB-10): v5.1 fields saved
def test_paper_tccm_reads_the_v51_paper_fields():
    t = db.paper_tccm({"paper_info": {"country": "Vietnam", "sample_n": 300, "data_collection_year": "2023",
                                      "cross_sectional": True, "outcome_classes": ["intention"]},
                       "author_gaps": [{"kind": "limitation", "quote": "Only one country.", "page": 9,
                                        "constructs": [], "theme": "sample_context"}]})
    assert t["country"] == "Vietnam" and t["sample_n"] == 300 and t["cross_sectional"] == 1


# ------------------------------------------------------------------ FB-53 (spec v2)
def test_auto_support_badge_confidence_and_cue():
    from core.support import auto_support
    assert auto_support("SURVEY_SEM", 5) == {"badge": "good", "confidence": "high", "cue": "quant_hypotheses"}
    assert auto_support("SURVEY_SEM", 0)["confidence"] == "low"
    assert auto_support("QUALITATIVE_PROPOSITION", 0)["badge"] == "none"
    assert auto_support("QUALITATIVE_PROPOSITION", 3) == {"badge": "partial", "confidence": "low",
                                                         "cue": "qualitative_with_rows"}
    assert auto_support(None, 0)["badge"] == "none" and auto_support(None, 2)["badge"] == "good"


def test_support_override_is_logged_excludes_from_gaps_and_warns(tmp_path, monkeypatch):
    import core.support as sup
    from core.gaps import load_inputs
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "sup.db"))
    db.init_db()
    conn = db.get_connection()
    for i in range(5):
        ck = f"P{i}_2020"
        design = "QUALITATIVE_PROPOSITION" if i == 4 else "SURVEY_SEM"
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, design, extracted_at) VALUES (?, ?, 2020, ?, 'x')",
                     (ck, ck + ".pdf", design))
        if i < 4:
            conn.execute("INSERT INTO relationships (citekey, row_no, iv, iv_measure, dv, dv_measure, functional_form, "
                         "structural_role, page, quote, approved, verify_status, estimator, is_main_or_robustness, "
                         "relation_type) VALUES (?, 1, 'X', 'm', 'Y', 'm', 'linear_positive', 'direct', 2, 'q', 1, "
                         "'VERIFIED', 'OLS', 'main', 'causal')", (ck,))
    conn.commit()
    conn.close()
    s = sup.paper_support()
    assert s["P4_2020"]["badge"] == "none" and sup.excluded_citekeys(s) == {"P4_2020"}
    assert sup.warning(s) is None                        # 1 / 5 = 20 % < 25 %
    sup.set_override("P0_2020", "none", note="test")     # 4 SEM + 1 review -> now 2 excluded
    assert sup.paper_support()["P0_2020"]["override"] == "none"
    assert sup.warning() == {"x": 2, "n": 5, "k": 3}
    assert "P0_2020" not in load_inputs(with_pages=False)["approved_citekeys"]
    sup.set_override("P0_2020", "good")                  # back to the automatic badge: override cleared
    assert sup.paper_support()["P0_2020"]["override"] is None
    assert [(r["citekey"], r["auto_badge"], r["user_badge"]) for r in sup.support_log()] == \
        [("P0_2020", "good", "none"), ("P0_2020", "good", "good")]


# ------------------------------------------------------------------ B3 (FB-18): model studio
def test_model_studio_edits_votes_no_question_marks_and_exports():
    import io
    import zipfile

    from openpyxl import load_workbook

    from core import model_studio as ms
    from core.research_model import to_docx, to_xlsx
    tests = [_t("A", "Trust", "BI", "+"), _t("B", "Trust", "BI", "+"), _t("C", "Risk", "BI", "-"),
             _t("D", "Risk", "BI", "+"), _t("E", "Ease", "BI", "+", role="moderation", moderators=["Age"])]
    rows = ms.start_edges("BI", tests)
    assert {(r["kind"], r["x"], r.get("via")) for r in rows} == {("direct", "Trust", None), ("direct", "Risk", None)}
    m = ms.build_studio_model("T", "Q", rows, tests)
    by = {h["x"]: h for h in m["hypotheses"]}
    assert by["Trust"]["tally"]["status"] == "replicated" and by["Risk"]["tally"]["status"] == "mixed"
    assert m["n_question_marks"] == 0 and all(h["direction"] in ms.DIRECTIONS for h in m["hypotheses"])
    # an edit (new edge, a moderation, a bad row) changes the diagram and the votes
    rows2 = rows + [{"kind": "direct", "x": "Fun", "y": "BI"},
                    {"kind": "moderation", "x": "Ease", "y": "BI", "via": "Age", "direction": "-"},
                    {"kind": "mediation", "x": "Fun", "y": "BI"}]
    m2 = ms.build_studio_model("T", "Q", rows2, tests)
    assert m2["dot"] != m["dot"] and '"Fun"' in m2["dot"] and "style=dashed" in m2["dot"]
    assert [p["code"] for p in m2["problems"]] == ["missing_via"]
    assert {h["x"]: h["tally"]["status"] for h in m2["hypotheses"]}["Fun"] == "new"
    mod = next(h for h in m2["hypotheses"] if h["kind"] == "moderation")
    assert mod["tally"]["contrast"] == 1 and mod["text"] == "Age weakens the relationship between Ease and BI."
    lab = {k: k for k in ("model hypotheses measures theories methods citations id text theory construct variable "
                          "measure paper page quote method n_tests title question no_measure note note_label").split()}
    wb = load_workbook(io.BytesIO(to_xlsx(m2, lab)))
    assert "Evidence votes" in wb.sheetnames
    with zipfile.ZipFile(io.BytesIO(to_docx(m2, lab))) as z:
        assert "Fun" in z.read("word/document.xml").decode("utf-8")


def test_corpus_controls_and_bib():
    from core import model_studio as ms
    c = ms.corpus_controls([{"citekey": "A", "controls": '["Age", "Gender"]'}, {"citekey": "B", "controls": '["age"]'},
                            {"citekey": "C", "controls": None}])
    assert c[0]["name"] == "Age" and c[0]["n_papers"] == 2 and "2 paper(s)" in c[0]["reason"]
    bib = ms.to_bib([{"citekey": "Kim_2024", "authors": "Kim, J.; Lee, S.", "title": "A {b}", "year": 2024}])
    assert bib.startswith("@article{Kim_2024,") and "Kim, J. and Lee, S." in bib and "{b}" not in bib


# ------------------------------------------------------------------ FB-31 / FB-32: "AI at work" diagram
def test_ai_flow_highlights_the_running_step():
    from core.ai_flow import FLOWS, current_node, flow_dot, flow_of
    assert flow_of({"kind": "agent", "op": "model"}) == "model" and flow_of({"kind": "agent", "op": "start"}) == "agent"
    assert current_node("analysis", []) == ("read", [])
    assert current_node("analysis", ["prepared", "try", "stream", "answer"]) == ("answer", ["read", "model"])
    assert current_node("agent", ["agent_router", "agent_query"]) == ("query", ["router"])
    dot = flow_dot("agent", {n: n.upper() for n, _ in FLOWS["agent"]}, "query", ["router"])
    assert '"✓ ROUTER"' in dot and '"⚙ QUERY"' in dot and "penwidth=2.5" in dot
    from ui.v2.i18n_ab import AB_TEXT
    for flow, steps in FLOWS.items():
        for node, _ in steps:
            assert all(f"flow_{flow}_{node}" in table for table in AB_TEXT.values()), (flow, node)


# ------------------------------------------------------------------ FB-39 / FB-40
def test_highlight_quote_colours_variables_and_statistics():
    from ui.v2.page_extract import highlight_quote
    out = highlight_quote("Trust raised intention (β = 0.31, p < .001); F(2, 300) = 4.1; risk was ns.", "Trust", "intention")
    assert out.startswith(":blue[**Trust**]") and ":green[**intention**]" in out
    assert ":orange[**β = 0.31**]" in out and ":orange[**p \\< .001**]" in out and ":orange[**ns.**]" in out
    assert "instruments" in highlight_quote("instruments", "abc", "xyz")       # 'ns' inside a word is left alone


def test_decision_log_rows_and_csv(tmp_path, monkeypatch):
    from core import decision_log
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "log.db"))
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES ('K_2024', 'K.pdf', 2024)")
    conn.execute("INSERT INTO relationships (citekey, row_no, iv, iv_measure, dv, dv_measure, functional_form, "
                 "structural_role, page, quote, approved, verify_status, estimator, is_main_or_robustness, "
                 "relation_type) VALUES ('K_2024', 1, '=X', 'm', 'Y', 'm', 'linear_positive', 'direct', 2, 'q', 0, "
                 "'UNVERIFIED', 'OLS', 'main', 'causal')")
    conn.commit()
    conn.close()
    rows = decision_log.decision_rows()
    assert rows[0]["kind"] == "relationship" and rows[0]["decision"] == "not_approved"
    assert "unverified" in rows[0]["detail"]
    text = decision_log.to_csv(rows).decode("utf-8-sig")
    assert text.startswith("kind,citekey,item") and "'#1 =X" not in text and "#1 =X" in text


def test_mark_extracted_auto_approves_unflagged_rows_only():
    """FB-11 acceptance: a specific VERIFIED row counts without a click; a quote not on the page waits."""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_review_tab as rt
    import json
    rt.make_db()                       # resets approvals to 0 after its own mark_extracted
    try:
        rows = rt.rows()
        data = {"citekey": "Fake_2020", "tested_relationships": [
            {k: rows[1][k] for k in ("iv", "dv", "iv_measure", "dv_measure", "functional_form", "page", "quote",
                                     "structural_role", "estimator", "relation_type", "is_main_or_robustness")},
            {**{k: rows[2][k] for k in ("iv", "dv", "iv_measure", "dv_measure", "functional_form", "page",
                                         "structural_role", "estimator", "relation_type", "is_main_or_robustness")},
             "quote": "A sentence that is printed on no page of this made-up paper at all."}]}
        db.mark_extracted("Fake_2020", json.dumps(data))
        got = {r["row_no"]: (r["verify_status"], r["approved"]) for r in db.list_relationships("Fake_2020")}
        assert got[1] == ("VERIFIED", 1) and got[2][1] == 0
    finally:
        db.DB_PATH = str(ROOT / "research_gap.db")
