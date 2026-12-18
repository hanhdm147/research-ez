"""Tests for step 6d (core/research_model.py and its section in the chat tab). Fake LLM, temporary
DB. No network.

Run from the project root:
    python -m pytest tests/test_research_model.py -q
"""

import io
import sys
import zipfile
from pathlib import Path
from xml.dom import minidom

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
import core.llm as llm  # noqa: E402
from core import research_model as rm  # noqa: E402
from core.llm import LLMUnavailable  # noqa: E402
from core.normalize import var_key  # noqa: E402
from core.schema import Hypothesis, HypothesisList  # noqa: E402

VARS = [("Transp", "shown or not", "Transparency"), ("Tr", "survey, 7 items", "Trust"),
        ("Eff", "minutes", "Effort"), ("Age", "years", "Age")]
LAB = {k: k for k in ("model", "hypotheses", "measures", "theories", "methods", "citations", "id", "text", "theory",
                      "construct", "variable", "measure", "paper", "page", "quote", "method", "n_tests", "title",
                      "question", "no_measure", "note", "note_label")}


def card(reason="mixed_results", x="Transparency", y="Trust", gid="1:g", **params):
    return {"gap_id": gid, "gap_type": 1, "reason_code": reason, "x": x, "y": y, "title": "Gap title",
            "description": "Desc.", "research_question": "Why?", "novelty_label": "looks_new", "params": params,
            "citations": [{"citekey": "P1_2020", "page": 4, "quote": "=Quote & <tag>"}], "status": "approved"}


def insert(conn, key, row, iv, ivm, dv, dvm, form, page, role="direct", moderator=None, status="VERIFIED", approved=1):
    conn.execute("INSERT INTO relationships (citekey, row_no, iv, iv_measure, dv, dv_measure, functional_form, "
                 "structural_role, moderator, page, verified_page, quote, approved, verify_status, estimator, "
                 "is_main_or_robustness, relation_type) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'OLS','main','causal')",
                 (key, row, iv, ivm, dv, dvm, form, role, moderator, page, page, "q", approved, status))


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    db.init_db()
    conn = db.get_connection()
    theory = '{"paper_info": {"base_theories": ["Agency Theory", "NA"]}}'
    for key, raw in (("P1_2020", theory), ("P2_2021", "broken json"), ("P3_2022", theory.replace("Agency", "Hidden"))):
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, extraction_json) VALUES (?, ?, 2020, ?)",
                     (key, key + ".pdf", raw))
    insert(conn, "P1_2020", 1, "Transp", "shown or not", "Tr", "survey, 7 items", "linear_positive", 4)
    insert(conn, "P2_2021", 1, "Transp", "shown or not", "Tr", "survey, 7 items", "linear_positive", 6)
    insert(conn, "P2_2021", 2, "Transp", "shown or not", "Tr", "survey, 7 items", "linear_positive", 8, "moderation",
           "Age (years)")
    insert(conn, "P2_2021", 3, "Transp", "shown or not", "Eff", "minutes", "linear_negative", 9, status="UNVERIFIED")
    insert(conn, "P3_2022", 1, "Transp", "other", "Tr", "other", "linear_negative", 3, approved=0)
    conn.commit()
    conn.close()
    db.save_variables([{"var_key": var_key(n, m), "raw_name": n, "measure": m, "construct": c, "polarity": 1,
                        "status": "confirmed", "source": "user", "ai_definition": ""} for n, m, c in VARS])
    return tmp_path


def fake(*answers):
    """Fake LLM: each answer is a list of (id, text, theory) or an exception; the last repeats."""
    calls, queue = [], list(answers)

    def ask(prompt, schema):
        calls.append(prompt)
        a = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(a, Exception):
            raise a
        return HypothesisList(items=[Hypothesis(id=i, text=t, theory=th) for i, t, th in a])
    ask.calls = calls
    return ask


GOOD = [("H1", "Transparency is positively associated with Trust.", "Agency Theory")]


def run(ask, c=None, pair=None, thread="t"):
    db.save_approved_gap(c or card(), "q")
    g = rm.build_model_graph(ask, rm.open_checkpointer())
    return g, rm.start(g, (c or card())["gap_id"], thread, pair)


# ------------------------------------------------------------------ structure
TESTS = [{"x": "A", "y": "B", "sign": "+", "role": "direct"}, {"x": "A", "y": "B", "sign": "-", "role": "mediation"},
         {"x": "A", "y": "C", "sign": "+", "role": "direct"}, {"x": "A", "y": "C", "sign": "-", "role": "direct"},
         {"x": "A", "y": "D", "sign": "~", "role": "direct"}]


@pytest.mark.parametrize("y,sign", [("B", "+"), ("C", "?"), ("D", "?"), ("E", "?")])
def test_direction_needs_one_sign_among_direct_rows(y, sign):
    assert rm.direction(TESTS, "A", y) == sign


def test_edges_by_gap_type():
    e = rm.plan_edges(card(x="A", y="C", moderators_tested=["M1", "M2", "M3", "A"]), TESTS)
    assert [(i["id"], i["kind"], i["via"]) for i in e] == [("H1", "direct", None), ("H2", "moderation", "M1"),
                                                            ("H3", "moderation", "M2")]
    e = rm.plan_edges(card("bridge", "A", "Z", implied_sign="-", bridges=[{"via": "B", "path_sign": "-"}]), TESTS)
    assert [(i["kind"], i["via"], i["direction"]) for i in e] == [("direct", None, "-"), ("mediation", "B", "-")]
    e = rm.plan_edges(card("moderator_coverage", "A", None, moderator="M", missing_outcomes=list("BCDE")), TESTS)
    assert [i["y"] for i in e] == ["B", "C", "D"] and all(i["via"] == "M" for i in e)
    assert len(rm.plan_edges(card("single_context", "A", "B"), TESTS)) == 1


def test_gap_without_pair_needs_the_user():
    c = card("unlinked", None, None)
    assert rm.needs_pair(c) and rm.plan_edges(c, TESTS) == []
    assert rm.plan_edges(c, TESTS, {"x": "A", "y": "A"}) == []
    assert rm.plan_edges(c, TESTS, {"x": "A", "y": "B"})[0]["direction"] == "+"
    assert not rm.needs_pair(card("moderator_coverage", "A", None, missing_outcomes=["B"]))


def test_dot_escapes_names_and_draws_moderators():
    edges = [{"id": "H1", "kind": "direct", "x": 'A "x"', "y": "B\\", "via": None, "direction": "+"},
             {"id": "H2", "kind": "moderation", "x": 'A "x"', "y": "B\\", "via": "M", "direction": "?"}]
    d = rm.dot(edges)
    assert '"A \\"x\\""' in d and '"B\\\\"' in d and '"M" -> mid0' in d and "H1 (+)" in d


# ------------------------------------------------------------------ tables from approved data
def test_measures_have_the_right_paper_and_page(data):
    _, r = run(fake(GOOD))
    m = {(x["construct"], x["measure"], x["citekey"], x["page"]) for x in r["model"]["measures"]}
    assert m == {("Transparency", "shown or not", "P1_2020", 4), ("Transparency", "shown or not", "P2_2021", 6),
                 ("Trust", "survey, 7 items", "P1_2020", 4), ("Trust", "survey, 7 items", "P2_2021", 6)}


def test_moderator_measure_is_found(data):
    c = card(moderators_tested=["Age"])
    items = GOOD + [("H2", "Age moderates the link between Transparency and Trust.", "")]
    _, r = run(fake(items), c)
    assert ("Age", "years", "P2_2021", 8) in {(x["construct"], x["measure"], x["citekey"], x["page"])
                                             for x in r["model"]["measures"]}


def test_construct_without_verified_measure_is_listed(data):
    c = card("single_context", "Transparency", "Effort")
    _, r = run(fake([("H1", "Transparency is negatively associated with Effort.", "")]), c)
    assert r["model"]["no_measure"] == ["Effort"]


def test_theories_and_methods_come_from_approved_papers(data):
    _, r = run(fake(GOOD))
    assert r["model"]["theories"] == [{"theory": "Agency Theory", "papers": ["P1_2020"]}]
    assert r["model"]["methods"][0]["method"] == "OLS" and r["model"]["methods"][0]["papers"] == ["P1_2020", "P2_2021"]


# ------------------------------------------------------------------ the LLM only writes sentences
EDGES = [{"id": "H1", "kind": "direct", "x": "Transparency", "y": "Trust", "via": None, "direction": "+"}]


@pytest.mark.parametrize("items,code", [
    ([("H1", "Transparency is positively related to Trust.")], ""),
    ([("H2", "Transparency and Trust.")], "wrong_ids"), ([], "wrong_ids"),
    ([("H1", "Transparency and Trust."), ("H1", "Transparency and Trust.")], "wrong_ids"),
    ([("H1", " ")], "empty_field"), ([("H1", "Openness raises Trust.")], "missing_construct"),
    ([("H1", "Transparency negatively affects Trust.")], "wrong_direction"),
    ([("H1", "Transparency raises Trust (Smith, 2019).")], "unknown_paper")])
def test_check_items(items, code):
    assert rm.check_items([{"id": i, "text": t} for i, t in items], EDGES, ["P1_2020"]) == code


def test_no_direction_means_no_direction_words():
    e = [{**EDGES[0], "direction": "?"}]
    assert rm.check_items([{"id": "H1", "text": "Transparency positively affects Trust."}], e, []) == "wrong_direction"


def test_unknown_theory_is_dropped(data):
    _, r = run(fake([("H1", GOOD[0][1], "Made-up Theory")]))
    assert r["model"]["hypotheses"][0]["theory"] == "" and r["model"]["hypotheses"][0]["source"] == "ai"


def test_bad_answer_is_asked_again(data):
    ask = fake([("H1", "Nothing.", "")], GOOD)
    _, r = run(ask)
    assert len(ask.calls) == 2 and "missing_construct" in ask.calls[1]
    assert r["model"]["hypotheses"][0]["source"] == "ai"


def test_template_after_two_retries(data):
    ask = fake([("H1", "Nothing.", "")])
    _, r = run(ask)
    h = r["model"]["hypotheses"][0]
    assert len(ask.calls) == 3 and h["source"] == "template"
    assert h["text"] == "Transparency is positively associated with Trust."


def test_template_at_once_when_the_llm_is_down(data):
    ask = fake(LLMUnavailable("down"))
    _, r = run(ask)
    assert len(ask.calls) == 1 and r["pending"] and r["model"]["hypotheses"][0]["source"] == "template"


# ------------------------------------------------------------------ approval
def test_nothing_is_saved_before_approval_then_once(data):
    g, r = run(fake(GOOD))
    assert r["pending"] and db.list_research_models() == []
    for _ in range(2):
        r = rm.resume(g, "t", {"decision": "approve", "texts": {}})
    assert r["outcome"] == "saved" and len(db.list_research_models()) == 1


def test_edit_keeps_structure(data):
    g, _ = run(fake(GOOD))
    rm.resume(g, "t", {"decision": "approve", "texts": {"H1": "My sentence.", "H9": "extra"}})
    m = db.list_research_models()[0]["model"]
    assert [(h["id"], h["text"], h["source"]) for h in m["hypotheses"]] == [("H1", "My sentence.", "user")]
    assert m["edges"] == m["edges"][:1] and m["measures"]


@pytest.mark.parametrize("answer", [{"decision": "approve", "texts": {"H1": "  "}}, {"decision": "maybe"}, {}])
def test_invalid_decision_asks_again(data, answer):
    g, _ = run(fake(GOOD))
    assert rm.resume(g, "t", answer or {"x": 1})["pending"] and db.list_research_models() == []


def test_reject_saves_nothing(data):
    g, _ = run(fake(GOOD))
    assert rm.resume(g, "t", {"decision": "reject"})["outcome"] == "rejected" and db.list_research_models() == []


def test_pair_needed_and_unknown_gap(data):
    ask = fake(GOOD)
    g, r = run(ask, card("unlinked", None, None, gid="8:a"))
    assert r["outcome"] == "needs_pair" and ask.calls == []
    r = rm.start(g, "8:a", "t2", {"x": "Transparency", "y": "Trust"})
    assert r["pending"]
    assert rm.start(g, "nope", "t3")["outcome"] == "gap_not_found"


def test_pending_model_survives_restart(data):
    saver = rm.open_checkpointer()
    db.save_approved_gap(card(), "q")
    rm.start(rm.build_model_graph(fake(GOOD), saver), "1:g", "t")
    saver.conn.close()
    ask = fake(GOOD)
    g = rm.build_model_graph(ask, rm.open_checkpointer())
    assert rm.pending_models(g) == ["t"]
    assert rm.resume(g, "t", {"decision": "approve"})["outcome"] == "saved" and ask.calls == []


# ------------------------------------------------------------------ export
def test_xlsx_has_every_table_and_no_formula(data):
    from openpyxl import load_workbook
    g, r = run(fake(GOOD))
    wb = load_workbook(io.BytesIO(rm.to_xlsx(r["model"], LAB)))
    assert wb.sheetnames == ["model", "hypotheses", "measures", "theories", "methods", "citations"]
    assert wb["hypotheses"]["B2"].value == GOOD[0][1]
    quote = wb["citations"]["C2"]
    assert quote.value == "=Quote & <tag>" and quote.data_type == "s"
    assert wb["measures"].max_row == 1 + len(r["model"]["measures"])


def test_docx_is_valid_xml_with_the_model(data):
    _, r = run(fake(GOOD))
    model = {**r["model"], "title": "Bad \x00 char & <b>"}
    z = zipfile.ZipFile(io.BytesIO(rm.to_docx(model, LAB)))
    assert z.testzip() is None
    for name in z.namelist():
        minidom.parseString(z.read(name))
    body = z.read("word/document.xml").decode("utf-8")
    assert GOOD[0][1] in body and "P1_2020" in body and "Transparency → Trust" in body and "&lt;b&gt;" in body


# ------------------------------------------------------------------ the app
@pytest.fixture
def app(data, monkeypatch):
    monkeypatch.chdir(ROOT)
    import core.openrouter_models as orm
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key-for-tests")
    monkeypatch.setattr(orm, "list_free_models", lambda *a, **k: [])
    monkeypatch.setattr(orm, "free_quota", lambda *a, **k: None)
    ask = fake(GOOD)
    monkeypatch.setattr(llm, "ask_json", lambda p, s, **k: (ask(p, s), "Fake", "fake"))

    def go():
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        assert not at.exception, [e.value for e in at.exception]
        return at
    return go, ask


def keys(at):
    return {b.key for b in at.button}


def click(at, key):
    at.button(key=key).click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_app_without_approved_gap_has_no_model_section(app):
    go, _ = app
    assert "rm_build" not in keys(go())


@pytest.mark.parametrize("lang", [0, 1, 2])
def test_app_build_edit_approve(app, lang):
    go, ask = app
    db.save_approved_gap(card(), "q")
    at = go()
    at.radio[0].set_value(list(at.radio[0].options)[lang]).run()
    click(at, "rm_build")
    assert len(ask.calls) == 1 and "rm_approve" in keys(at) and db.list_research_models() == []
    next(t for t in at.text_area if (t.key or "").startswith("rm_H1_")).input("Edited sentence.").run()
    click(at, "rm_approve")
    assert db.list_research_models()[0]["model"]["hypotheses"][0]["text"] == "Edited sentence."
    assert "rm_approve" not in keys(at) and "rm_build" in keys(at)


def test_app_reject_and_empty_text(app):
    go, _ = app
    db.save_approved_gap(card(), "q")
    at = click(go(), "rm_build")
    next(t for t in at.text_area if (t.key or "").startswith("rm_H1_")).input(" ").run()
    click(at, "rm_approve")
    assert any("không được để trống" in e.value for e in at.error) and db.list_research_models() == []
    click(at, "rm_reject")
    assert "rm_build" in keys(at) and db.list_research_models() == []


def test_app_asks_for_a_pair_when_the_gap_has_none(app):
    go, ask = app
    db.save_approved_gap(card("unlinked", None, None, gid="8:a"), "q")
    at = go()
    click(at, "rm_build")                      # both lists start on the same construct
    assert any("phải khác nhau" in w.value for w in at.warning) and ask.calls == []
    at.selectbox(key="rm_x_8:a").select("Transparency").run()
    at.selectbox(key="rm_y_8:a").select("Trust").run()
    click(at, "rm_build")
    assert "rm_approve" in keys(at)


def test_app_pending_model_comes_back(app):
    go, ask = app
    db.save_approved_gap(card(), "q")
    click(go(), "rm_build")
    at = go()
    assert "rm_approve" in keys(at) and len(ask.calls) == 1
