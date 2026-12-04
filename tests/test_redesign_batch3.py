"""Redesign batch 3 (2026-12-04): step 7 four linear screens (FB-54), step 8 shared filter + map -> gaps +
PDF chips (FB-60), step 9 theme clustering (FB-56), page-1 design pre-check, user rationale (FB-61).

No API call, no real database (temporary DB as in tests/test_app_v2.py; the LLM is a fake function).
Run from the project root:  python -m pytest tests/test_redesign_batch3.py -q
"""

import io
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core import corpus_filter as cf  # noqa: E402
from core import precheck, themes  # noqa: E402
from tests.test_app_v2 import _app, _goto, _texts, fill_db  # noqa: E402
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT  # noqa: E402

MARK = MISSING.split("{")[0]
SEM_PAGE = ("Abstract. Drawing on the technology acceptance model, we test six hypotheses with a survey of "
            "412 respondents and PLS-SEM (SmartPLS 4).")


@pytest.fixture
def full_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "b3.db"))
    db.init_db()
    fill_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO pages (citekey, page_number, text) VALUES ('Gamma_2024', 1, ?)", (SEM_PAGE,))
    conn.execute("UPDATE papers SET design = 'SURVEY_SEM', country = 'Vietnam', theme = 'Pricing' "
                 "WHERE citekey = 'Alpha_2020'")
    conn.execute("UPDATE papers SET design = 'EXPERIMENT', country = 'Taiwan' WHERE citekey = 'Beta_2022'")
    conn.commit()
    conn.close()
    return db.DB_PATH


def _clean(at):
    assert not at.exception, [e.value for e in at.exception]
    text = _texts(at)
    assert MARK not in text
    return text


# ------------------------------------------------------------------ step 9a: themes (core)
SCOPE = {"topic": "ChatGPT adoption in tourism", "focal_dv": "Behavioral intention"}
IDS = ["A_2020", "B_2021", "C_2022", "D_2023", "E_2024", "F_2025"]


def test_trivial_labels_from_scope_are_banned():
    assert themes.trivial_label("ChatGPT in Tourism", SCOPE)
    assert themes.trivial_label("Tourism", SCOPE)
    assert themes.trivial_label("Adoption factors", SCOPE)
    assert not themes.trivial_label("Trust and perceived risk", SCOPE)
    assert not themes.trivial_label("ChatGPT", {})          # no scope: only generic words are banned


def test_clean_proposal_rules():
    answer = {"themes": [
        {"label": "Trust and perceived risk", "justification": "All test trust " + "word " * 40,
         "papers": ["a_2020", "B_2021", "ghost", "B_2021"]},                # case, unknown id, duplicate
        {"label": "ChatGPT in tourism", "justification": "x", "papers": ["C_2022", "D_2023"]},   # scope label
        {"label": "Acceptance beliefs", "justification": "TAM", "papers": ["A_2020", "C_2022", "D_2023"]},
        {"label": "Lonely", "justification": "", "papers": ["E_2024"]},                          # < 2 papers
    ]}
    out = themes.clean_proposal(answer, IDS, SCOPE)
    labels = [t["label"] for t in out["themes"]]
    assert labels == ["Trust and perceived risk", "Acceptance beliefs"]     # A_2020 taken by the first theme
    assert out["themes"][0]["papers"] == ["A_2020", "B_2021"] and out["themes"][1]["papers"] == ["C_2022", "D_2023"]
    assert set(out["other"]) == {"E_2024", "F_2025"}
    assert {r["why"] for r in out["refused"]} == {"scope", "too_few"}
    assert out["themes"][0]["justification"].endswith("…")                 # cut to 30 words


def test_clean_proposal_keeps_five_largest():
    ids = [f"P{i}" for i in range(14)]
    answer = {"themes": [{"label": f"Concept {c}", "papers": ids[2 * i:2 * i + 2]} for i, c in enumerate("ABCDEF")]}
    out = themes.clean_proposal(answer, ids)
    assert len(out["themes"]) == themes.MAX_THEMES
    assert any(r["why"] == "too_many" for r in out["refused"])
    assert len(out["other"]) == 14 - 10


def test_propose_calls_the_llm_once_and_lists_the_rows():
    seen = []

    def ask(prompt, schema):
        seen.append(prompt)
        return schema(themes=[{"label": "Service quality", "justification": "j", "papers": ["A", "B"]}])
    rows = [{"study_id": "A", "theories_used": "TAM", "research_focus": "f", "_lists": {"antecedents": ["PU"]}},
            {"study_id": "B", "theories_used": "", "research_focus": "", "_lists": {}}]
    out = themes.propose(rows, ask, SCOPE)
    assert len(seen) == 1 and "id: A" in seen[0] and "chatgpt" in seen[0].lower()   # the scope ban is in the prompt
    assert out["themes"][0]["papers"] == ["A", "B"]


def test_apply_rename_merge_move(full_db):
    prop = {"themes": [{"label": "Training effects", "justification": "Both test training.",
                        "papers": ["Alpha_2020", "Beta_2022"]}], "other": [], "refused": []}
    assert themes.apply_proposal(prop) == 2
    p = db.get_paper("Alpha_2020")
    assert p["theme"] == "Training effects" and p["theme_source"] == "ai"
    assert db.theme_notes()["Training effects"]["source"] == "ai"
    assert themes.rename_theme("Training effects", "Human capital") == 2
    assert db.get_paper("Beta_2022")["theme_source"] == "user"
    assert "Training effects" not in db.theme_notes() and db.theme_notes()["Human capital"]["justification"]
    themes.move_paper("Beta_2022", "Pricing")
    assert themes.merge_themes("Pricing", "Human capital") == 1
    assert {db.get_paper(c)["theme"] for c in ("Alpha_2020", "Beta_2022")} == {"Human capital"}


# ------------------------------------------------------------------ step 9b: pre-check
@pytest.mark.parametrize("text,badge", [
    (SEM_PAGE, "good"),
    ("We conducted 24 semi-structured interviews and a thematic analysis.", "none"),
    ("A systematic literature review of 80 studies proposes a research agenda.", "none"),
    ("Using fsQCA on survey data from 300 respondents.", "partial"),
    ("A survey of 200 managers followed by in-depth interviews with 12 of them.", "partial"),
    ("On the history of the hotel industry.", "unknown"),
])
def test_precheck_classify(text, badge):
    assert precheck.classify(text)["badge"] == badge


def test_precheck_extra_page_never_says_no_fit():
    # an introduction cites other designs: page 3 may add good / partial cues, never a "no fit"
    assert precheck.classify_paper("Title page", "Prior qualitative study and a research agenda.")["badge"] == "unknown"
    assert precheck.classify_paper("Title page", "We surveyed 300 respondents.")["badge"] == "good"
    assert precheck.classify_paper("A survey with PLS-SEM.", "a systematic review")["badge"] == "good"
    assert precheck.classify("Literature review. Hypothesis development.")["badge"] == "good"   # heading only


def test_precheck_waiting_and_logged_override(full_db):
    waiting = precheck.precheck_waiting()
    assert list(waiting) == ["Gamma_2024"] and waiting["Gamma_2024"]["badge"] == "good"
    assert waiting["Gamma_2024"]["design"] == "SURVEY_SEM"
    precheck.set_override("Gamma_2024", "none")
    again = precheck.precheck("Gamma_2024")
    assert again["badge"] == "none" and again["auto"] == "good" and again["override"] == "none"
    from core.support import support_log
    assert support_log()[-1]["note"] == "precheck"
    precheck.set_override("Gamma_2024", "good")                  # back to the automatic answer: cleared
    assert precheck.precheck("Gamma_2024")["override"] is None


# ------------------------------------------------------------------ step 8: shared filter
def test_corpus_filter(full_db):
    papers = cf.load_papers()
    opts = cf.options(papers)
    assert opts["designs"] == ["EXPERIMENT", "SURVEY_SEM"] and "Vietnam" in opts["countries"]
    assert cf.keep_citekeys(papers, {}) == {"Alpha_2020", "Beta_2022"}          # analyzed papers only
    assert cf.keep_citekeys(papers, {"designs": ["SURVEY_SEM"]}) == {"Alpha_2020"}
    assert cf.keep_citekeys(papers, {"countries": ["Taiwan"]}) == {"Beta_2022"}
    assert cf.keep_citekeys(papers, {"themes": [""]}) == {"Beta_2022"}          # "(none)" option
    assert cf.keep_citekeys(papers, {"years": (2021, 2024), "years_on": True}) == {"Beta_2022"}
    assert not cf.is_active({"years": (2020, 2022)}) and cf.is_active({"designs": ["X"]})


def test_gap_report_counts_the_papers_used(full_db):
    from core.gaps import find_gaps_in_db
    rep = find_gaps_in_db()
    assert rep["n_papers_used"] == 1 and rep["n_library"] == 3                 # only Alpha has approved rows


# ------------------------------------------------------------------ step 9c: rationale stays with the user
def test_rationale_is_the_users_text_only(full_db):
    from core.model_studio import build_studio_model, rationale_key
    from core.research_model import model_prompt, to_xlsx
    tests = [{"citekey": "Alpha_2020", "x": "Training", "y": "Sales", "sign": "+", "role": "direct",
              "page": 2, "quote": "q", "moderators": []}]
    row = {"kind": "direct", "x": "Training", "y": "Sales", "via": None, "direction": "+", "theory": ""}
    key = rationale_key(row)
    db.set_rationale(key, "Human capital theory: skills raise output.")
    model = build_studio_model("M", "Q", [row], tests, rationales=db.rationales())
    h = model["hypotheses"][0]
    assert h["rationale"].startswith("Human capital") and "because" not in h["text"]
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(to_xlsx(model, {k: k for k in (
        "model", "hypotheses", "measures", "theories", "methods", "citations", "id", "text", "theory", "construct",
        "variable", "measure", "paper", "page", "quote", "method", "n_tests", "title", "question", "no_measure",
        "note", "note_label", "rationale")})))
    assert "rationale" in wb.sheetnames
    db.set_rationale(key, "")
    assert db.rationales() == {}
    prompt = model_prompt({"title": "t", "description": "d"}, {"edges": [], "theories": []})
    assert "no theoretical rationale" in prompt


# ------------------------------------------------------------------ UI (AppTest)
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_screen3_filter_bar_and_views(full_db, lang):
    for view in ("table", "map", "tccm", "gaps"):
        at = _app().run()
        at.session_state["v2_lang"] = lang
        at.session_state["v2_ev_view"] = view
        _goto(at, "evidence")
        text = _clean(at)
        if view == "gaps":
            assert V2_TEXT[lang]["flt_gaps_note"] in text
        else:
            assert V2_TEXT[lang]["flt_line_all"].format(n=2) in text
            assert [m for m in at.multiselect if m.key == "ev_f_designs"]


def test_filter_reaches_table_and_map(full_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["ev_f_designs"] = ["EXPERIMENT"]    # (AppTest cannot set a multiselect with a format_func)
    _goto(at, "evidence")
    text = _clean(at)
    assert V2_TEXT[EN]["flt_line"].format(k=1, n=2) in text
    df = at.dataframe[0].value
    assert list(df.iloc[:, 0]) == ["Beta_2022"]


def test_map_cell_opens_focused_gaps(full_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_ev_view"] = "map"
    at.session_state["gp_cell"] = ("Training", "Turnover")
    _goto(at, "evidence")
    text = _clean(at)
    assert "thin evidence" in text
    at.button(key="gp_cell_gaps").click().run()
    text = _clean(at)
    assert at.session_state["v2_ev_view"] == "gaps"
    assert V2_TEXT[EN]["gp_focus"].format(x="Training", y="Turnover") in text
    assert V2_TEXT[EN]["gp_in_your_n"].format(n=2) in text       # Beta's row is auto-approved at app start
    chips = [b for b in at.button if b.key and b.key.startswith("gp_ev_")]
    assert chips and chips[0].label.startswith("[Alpha_2020, p.")
    at.button(key="gp_focus_clear").click().run()
    assert "gp_focus_pair" not in at.session_state


def test_theme_preview_apply_and_group(full_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["thm_proposal"] = {"themes": [{"label": "Training effects", "justification": "Both test training.",
                                                   "papers": ["Alpha_2020", "Beta_2022"]}],
                                       "other": [], "refused": [{"label": "Tourism", "why": "scope"}]}
    _goto(at, "evidence")
    text = _clean(at)
    assert V2_TEXT[EN]["thm_refused_scope"].format(label="Tourism") in text
    at.button(key="thm_apply").click().run()
    text = _clean(at)
    assert at.session_state["stt_by_theme"] is True
    labels = [e.label for e in at.expander]
    assert any(lab.startswith("🤖 Training effects (2)") for lab in labels)
    assert V2_TEXT[EN]["thm_why"].format(why="Both test training.") in text


def test_library_precheck_and_more(full_db):
    at = _app()                                                 # views set before the first run (see below)
    at.session_state["v2_lang"] = EN
    at.session_state["v2_lib_view"] = "analyze"
    at.run()
    _goto(at, "library")                                        # Scout opens first since 2026-12-04
    _clean(at)
    assert [e for e in at.expander if "Design pre-check: 1 papers waiting" in e.label], [e.label for e in at.expander]
    at = _app()                                                 # (set before the first run: AppTest keeps a drawn widget's value)
    at.session_state["v2_lang"] = EN
    at.session_state["v2_lib_view"] = "find"                    # an old link: lands on "More"
    at.run()
    _goto(at, "library")
    _clean(at)
    assert at.session_state["v2_lib_view"] == "more"
    assert [e for e in at.expander if e.label.startswith("🎯")]   # scope fields on Screen 1


def test_model_studio_rationale_field(full_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["ms_dv"] = "Sales"
    _goto(at, "model")
    text = _clean(at)
    assert V2_TEXT[EN]["ms_no_ai_rationale"] in text
    areas = [a for a in at.text_area if a.key and a.key.startswith("ms_rat_")]
    assert areas
    areas[0].input("My own argument.").run()
    _clean(at)
    assert "My own argument." in db.rationales().values()
