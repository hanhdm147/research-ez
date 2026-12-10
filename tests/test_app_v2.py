"""Tests for the unified interface (APP_v2.py + ui/v2/). No API call, no real database.

Checks:
  1. i18n: the 3 languages have the same keys, the same {params}, no empty text; every key used
     in ui/v2/ and every code of core/evidence.py and core/gaps.py has a translation.
  2. ui/v2/progress.py: stages, step states and the next-step logic on made-up numbers.
  3. AppTest: every page runs without an exception and without a missing-text marker, on an
     EMPTY and on a POPULATED made-up database, in all 3 languages; empty states show; the
     approve tick and "approve all verified" are saved; the evidence dialog opens; every view
     that embeds a section of the classic APP.py runs; deep links and the job monitor open the
     right screen and view.

Run from the project root:  python -m pytest tests/test_app_v2.py -q
"""

import ast
import json
import os
import re
import string
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core.normalize import var_key  # noqa: E402
from ui.v2 import progress  # noqa: E402
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT, VI, ZH, translate  # noqa: E402

PAGES = ("library", "fix", "evidence", "model", "review", "normalize", "map", "gaps", "settings")
# every view of every multi-view screen: (page, view key, views)
VIEWS = (("library", "v2_lib_view", ("list", "import", "analyze", "more")),
         ("review", "v2_review_view", ("focus", "table")),
         ("normalize", "v2_norm_view", ("assign", "merge", "families", "table")),
         ("map", "v2_gaps_view", ("map", "graph", "explore")),
         ("gaps", "v2_gapwork_view", ("candidates", "chat")),
         ("settings", "v2_settings_view", ("api", "prefs")),
         ("fix", "v2_fix_view", ("check", "spot", "all", "table", "variables", "roles")),
         ("evidence", "v2_ev_view", ("table", "map", "gaps", "tccm")),
         ("model", "v2_model_view", ("gap", "studio")))
MARK = MISSING.split("{")[0]   # "⟦"


# ------------------------------------------------------------------ made-up data
PAGE_TEXT = {
    2: "Results. We find that training increases sales by 12 percent in all stores of the chain. "
       "Price has no significant effect on sales in this sample of firms.",
    3: "Discussion. Training reduces employee turnover in the stores we studied in Vietnam. "
       "Future research should examine whether price affects turnover in other countries.",
}


def _rel(ck, row, iv, dv, form, page, quote, status="VERIFIED", approved=1, role="direct"):
    return dict(citekey=ck, row_no=row, hypothesis_id="NA", iv=iv, iv_measure="m", dv=dv, dv_measure="m",
                mediator=None, moderator=None, relation_type="causal", functional_form=form,
                structural_role=role, estimator="OLS", is_main_or_robustness="main", page=page, quote=quote,
                approved=approved, verify_status=status)


def fill_db() -> None:
    """3 papers: two analysed (one fully approved, one waiting for review), one not analysed."""
    conn = db.get_connection()
    info = json.dumps({"paper_info": {"country_or_context": "Vietnam", "main_method": "survey"}})
    for ck, year, done in (("Alpha_2020", 2020, True), ("Beta_2022", 2022, True), ("Gamma_2024", 2024, False)):
        conn.execute("INSERT INTO papers (citekey, pdf_filename, first_author, year, title, extraction_json, extracted_at) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (ck, ck + ".pdf", ck.split("_")[0], year, f"A made-up paper {ck}", info if done else None,
                      "2026-12-01 10:00:00" if done else None))
        conn.executemany("INSERT INTO pages (citekey, page_number, text) VALUES (?, ?, ?)",
                         [(ck, p, txt) for p, txt in PAGE_TEXT.items()])
    rels = [
        _rel("Alpha_2020", 1, "Training", "Sales", "linear_positive", 2,
             "We find that training increases sales by 12 percent in all stores of the chain."),
        _rel("Alpha_2020", 2, "Price", "Sales", "not_significant", 2,
             "Price has no significant effect on sales in this sample of firms."),
        _rel("Alpha_2020", 3, "Training", "Turnover", "linear_negative", 3,
             "Training reduces employee turnover in the stores we studied in Vietnam."),
        _rel("Beta_2022", 1, "Training", "Sales", "linear_negative", 2,
             "We find that training increases sales by 12 percent in all stores of the chain.", approved=0),
        _rel("Beta_2022", 2, "Price", "Turnover", "linear_positive", 3,
             "A quote that is not on the page at all, so it stays unverified.", status="UNVERIFIED", approved=0),
    ]
    cols = list(rels[0])
    conn.executemany(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [tuple(r[c] for c in cols) for r in rels])
    conn.commit()
    conn.close()
    db.save_variables([{"var_key": var_key(n, "m"), "raw_name": n, "measure": "m", "construct": n,
                        "polarity": 1, "status": "confirmed", "source": "user"}
                       for n in ("Training", "Sales", "Turnover")]
                      + [{"var_key": var_key("Price", "m"), "raw_name": "Price", "measure": "m",
                          "construct": "Price", "polarity": 1, "status": "suggested", "source": "ai"}])


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "v2.db"))
    db.init_db()
    return db.DB_PATH


@pytest.fixture
def full_db(empty_db):
    fill_db()
    return empty_db


# ------------------------------------------------------------------ 1. i18n
def _fields(text):
    return sorted({f for _, f, _, _ in string.Formatter().parse(text) if f})


def test_languages_have_same_keys_and_params():
    assert LANG_NAMES == list(V2_TEXT)
    base = V2_TEXT[EN]
    for lang in LANG_NAMES:
        table = V2_TEXT[lang]
        assert set(table) == set(base), (lang, set(base) ^ set(table))
        for k, v in table.items():
            assert v.strip(), (lang, k)
            assert _fields(v) == _fields(base[k]), (lang, k)


def _used_keys():
    """Keys passed as string constants to t(...), and title/body/label keys of empty_state(...)."""
    keys = set()
    for path in list((ROOT / "ui" / "v2").glob("*.py")) + [ROOT / "APP_v2.py"]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name == "t" and node.args and isinstance(node.args[0], ast.Constant):
                keys.add(node.args[0].value)
            elif name in ("empty_state", "page_header"):
                for a in node.args[1:3]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        keys.add(a.value)
                for a in node.args[3:4]:
                    if isinstance(a, ast.List):
                        for el in a.elts:
                            if isinstance(el, ast.Tuple) and isinstance(el.elts[0], ast.Constant):
                                keys.add(el.elts[0].value)
    return keys


def test_every_used_key_is_translated():
    missing = sorted(k for k in _used_keys() if k not in V2_TEXT[EN])
    assert not missing, missing


DYNAMIC_PREFIX_KEYS = {   # keys built in code as prefix + code: every code must have its text
    "stage_": progress.PAPER_STAGES, "vs_": progress.VERIFY_KEYS, "state_": ("todo", "active", "done"),
    "next_": ("add_papers", "analyze", "review", "normalize", "explore_gaps"),
    "next_btn_": ("add_papers", "analyze", "review", "normalize", "explore_gaps"),
    "att_": ("no_text", "unverified_open", "skipped_rows", "candidates"),
    "att_btn_": ("no_text", "unverified_open", "skipped_rows", "candidates"),
    "lib_view_": ("list", "import", "analyze", "more"), "rv_view_": ("focus", "table"),
    "nm_view_": ("assign", "merge", "families", "table"),
    "nm_reason_": ("no_suggestion", "reverse", "negative_word", "new_name", "compound"),
    "nm_pair_why_": ("ai", "name"), "nm_merge_": ("same", "opposite"), "nm_pol_": ("pos", "neg"),
    "nm_pol_btn_": ("pos", "neg"), "gp_view_": ("map", "graph", "explore"),
    "gw_view_": ("candidates", "chat"), "set_view_": ("api", "prefs"),
    "fix_view_": ("spot", "all", "table", "variables"), "ev_view_": ("map", "gaps", "tccm"), "md_view_": ("gap", "studio"),
    "ms_st_": ("replicated", "thin", "mixed", "new"),
    "ms_problem_": ("incomplete", "self_loop", "missing_via", "duplicate"),
    "sup_": ("good", "partial", "none", "unknown"), "sup_why_": ("good", "partial", "none"),
    "sup_cue_": ("quant_hypotheses", "mixed_or_archival", "no_statistical_tests", "no_design_rows_found",
                 "no_design_no_rows", "qualitative_with_rows", "no_hypothesis_rows"),
    "ms_lab_": ("model", "hypotheses", "measures", "theories", "methods", "citations", "id", "text", "theory",
                "construct", "variable", "measure", "paper", "page", "quote", "method", "n_tests", "title",
                "question", "no_measure", "note", "note_label", "support", "query", "controls", "control",
                "reason", "votes", "status", "vote", "st_tested", "st_legs_only", "st_needs_citation",
                "st_replicated", "st_thin", "st_mixed", "st_new"),
    "ready_": ("method", "author", "thin", "mechanism", "conflict", "context", "untested"),
    "tccm_c_": ("citekey", "year", "theory", "country", "sample_n", "data_year", "design", "cross_sectional",
                "outcome_class", "controls", "antecedents", "mediators", "moderators", "outcomes"),
    "flag_": ("unverified", "page_fixed", "page_far", "omnibus", "no_value"),
    "pack_role_": ("direct", "mediated", "moderated"),
    "job_kind_": ("analysis", "norm", "fam", "agent", "model"), "rv_filter_": ("flagged", "open", "unverified"),
    "main_": ("main", "robustness"), "sign_": ("pos", "neg", "ns", "nl"), "vst_": ("suggested", "confirmed"),
    "role_": ("direct", "mediation", "moderation", "author_statement"),
    "gstrength_": ("high", "medium", "low"),
    "help_page_": ("library", "review", "normalize", "map", "gaps", "settings", "fix", "evidence", "model"),
    "help_": ("gp_chat", "tip_hint"),   # section_title(...) help keys
    "": ("nm_a_help", "nm_b_help", "nm_merge_help", "fm_help"),
    "gm_l_": ("positive", "negative", "mixed", "ns", "nonlinear", "empty"),
}


def test_every_core_code_is_translated():
    from core.evidence import EVENT_CODES, STRENGTHS, VERDICTS
    from core.gaps import GAP_TYPES, NOT_EVALUABLE
    need = {"ev_" + c for c in EVENT_CODES if c not in ("evcard_title",)}
    need |= {"evverdict_" + v for v in VERDICTS}
    need |= {"evstrength_" + s for s in list(STRENGTHS.values()) + ["several_papers"]}
    need |= {f"gaptype_{k}" for k in GAP_TYPES} | {"gpne_" + n["reason_code"] for n in NOT_EVALUABLE}
    need |= {"gapr_" + c for c in progress.GAP_REASON_CODES}
    need |= {p + c for p, codes in DYNAMIC_PREFIX_KEYS.items() for c in codes}
    assert not sorted(need - set(V2_TEXT[EN]))
    # event params match the template params
    for code, params in EVENT_CODES.items():
        if code not in ("evcard_title", "evcard_verdict", "evcard_strength"):
            assert _fields(V2_TEXT[EN]["ev_" + code]) == sorted(params), code


def test_label_budget_in_visual_width_units():
    from ui.v2.i18n import label_overflows, visual_width
    assert visual_width("Approve & next") == 12.5
    assert visual_width("通過並下一筆") == 11.4
    assert visual_width("Duyệt") == 5.05
    assert not label_overflows(), label_overflows()


TEXT_CALLS = {"markdown", "button", "caption", "title", "header", "subheader", "info", "warning", "success",
              "error", "toast", "metric", "selectbox", "text_input", "pills", "segmented_control", "toggle",
              "checkbox", "expander", "popover", "dialog", "tabs"}


def test_no_hard_coded_ui_text():
    """A string literal with words, given straight to a Streamlit call, would not be translated."""
    bad = []
    for path in list((ROOT / "ui" / "v2").glob("page_*.py")) + [ROOT / "ui" / "v2" / "components.py",
                                                                 ROOT / "APP_v2.py"]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in TEXT_CALLS and node.args:
                a = node.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str) and re.search(r"[A-Za-z]{3}", a.value):
                    if not a.value.startswith("🌐 Language"):
                        bad.append(f"{path.name}:{node.lineno}: {a.value!r}")
    assert not bad, bad


def test_translate_never_crashes():
    assert translate(EN, "no_such_key").startswith(MARK)
    assert translate(EN, "ev_page", wrong=1) == V2_TEXT[EN]["ev_page"]
    assert translate("xx", "nav_home") == V2_TEXT[EN]["nav_home"]


# ------------------------------------------------------------------ 2. progress logic
def _stats(**kw):
    s = {"n_papers": 0, "n_with_text": 0, "n_extracted": 0, "n_rels": 0, "n_approved": 0, "n_vars": 0,
         "n_vars_confirmed": 0, "n_vars_open": 0, "n_candidates": 0, "n_tests": 0, "n_pairs": 0, "n_skipped": 0,
         "stages": {"no_text": 0, "to_analyze": 0, "to_review": 0, "reviewed": 0},
         "verify": {k: 0 for k in progress.VERIFY_KEYS}}
    stages = kw.pop("stages", {})
    s.update(kw)
    s["stages"].update(stages)
    return s


def test_next_action_follows_the_workflow():
    assert progress.next_action(_stats())[0] == "add_papers"
    assert progress.next_action(_stats(n_papers=2, n_with_text=2, stages={"to_analyze": 2}))[0] == "analyze"
    assert progress.next_action(_stats(n_papers=2, n_with_text=2, n_extracted=1, n_rels=4,
                                       stages={"to_analyze": 1, "to_review": 1}))[0] == "review"
    assert progress.next_action(_stats(n_papers=2, n_extracted=2, n_rels=4, n_approved=3, n_vars_open=2,
                                       stages={"reviewed": 2}))[0] == "normalize"
    assert progress.next_action(_stats(n_papers=2, n_extracted=2, n_rels=4, n_approved=3, n_vars_confirmed=4,
                                       n_tests=3, stages={"reviewed": 2}))[0] == "explore_gaps"


def test_stats_and_stages_on_db(full_db):
    s = progress.collect_stats()
    assert s["n_papers"] == 3 and s["n_extracted"] == 2
    assert s["stages"] == {"no_text": 0, "to_analyze": 1, "to_review": 1, "reviewed": 1}
    assert s["n_rels"] == 5 and s["n_approved"] == 3
    assert s["verify"]["UNVERIFIED"] == 1 and s["verify"]["VERIFIED"] == 4
    assert s["n_vars_confirmed"] == 3 and s["n_vars_open"] == 1
    assert s["n_tests"] == 3          # FB-17: Price is not confirmed -> its row counts as provisional
    assert s["n_skipped"] == 0
    states = progress.step_state(s)
    assert states["library"]["state"] == "done" and states["extract"]["state"] == "active"
    assert states["gaps"]["state"] == "active"
    assert progress.next_action(s)[0] == "normalize"


def test_gap_line_has_a_template_for_every_reason():
    for code in progress.GAP_REASON_CODES:
        c, params = progress.gap_line({"reason_code": code, "params": {}, "n_papers": 1})
        text = translate(EN, "gapr_" + c, **params)
        assert "{" not in text, (code, text)


# ------------------------------------------------------------------ 3. AppTest
def _app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)


def _goto(at, url_path):
    from streamlit.util import calc_hash
    at._page_hash = calc_hash(url_path)   # st.Page(callable) is identified by the hash of its url_path
    return at.run()


def _texts(at):
    parts = []
    for kind in ("markdown", "caption", "title", "subheader", "info", "warning", "success", "error", "header"):
        parts += [str(getattr(e, "value", "")) for e in getattr(at, kind)]
    for kind in ("button", "selectbox", "checkbox", "text_input", "metric"):
        parts += [str(getattr(e, "label", "")) for e in getattr(at, kind)]
    # FB-90: the header card (breadcrumb, title, caption) and the KPI tiles are st.html blocks
    import html as _html
    parts += [_html.unescape(e.proto.body) for e in at.get("html")]
    return "\n".join(parts)


def _run_page(at, lang, page):
    at.session_state["v2_lang"] = lang
    _goto(at, page)
    assert not at.exception, (lang, page, [e.value for e in at.exception])
    text = _texts(at)
    assert MARK not in text, (lang, page, re.findall(MARK + r"[^⟧]*⟧", text))
    return text


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_every_page_runs_on_empty_db(empty_db, lang):
    at = _app().run()
    assert not at.exception
    for page in PAGES:
        text = _run_page(at, lang, page)
        if page == "library":   # step 7: start buttons + the fits / does-not-fit box, only when empty
            assert V2_TEXT[lang]["home_welcome_title"] in text and V2_TEXT[lang]["sup_fits_title"] in text
        if page in ("map", "gaps"):
            assert V2_TEXT[lang]["gp_empty_title"] in text
        if page == "evidence":   # redesign step 4: screen 3 opens on the study table
            assert V2_TEXT[lang]["stt_empty"] in text


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_every_page_runs_on_populated_db(full_db, lang):
    at = _app().run()
    for page in PAGES:
        _run_page(at, lang, page)
    # every view of every multi-view screen (a fresh session each: AppTest does not re-apply a
    # session_state value to a widget that was drawn on an earlier page)
    for page, key, views in VIEWS:
        for view in views:
            at = _app().run()
            at.session_state[key] = view
            text = _run_page(at, lang, page)
            if (page, view) == ("map", "map"):   # the evidence card of the first pair is open next to the map
                assert "Training → Sales" in text or "Training → Turnover" in text
                assert at.get("popover"), "evidence chips"


EMBEDDED = (("library", "v2_lib_view", "import"), ("library", "v2_lib_view", "more"),
            ("library", "v2_lib_view", "analyze"), ("review", "v2_review_view", "table"),
            ("normalize", "v2_norm_view", "table"), ("map", "v2_gaps_view", "explore"),
            ("gaps", "v2_gapwork_view", "chat"))


@pytest.mark.parametrize("page,key,view", EMBEDDED)
def test_embedded_classic_sections_run_on_empty_db(empty_db, page, key, view):
    at = _app().run()
    at.session_state[key] = view
    _run_page(at, EN, page)
    # no classic chrome inside the new interface: no 7-tab bar, no language radio, no title
    assert not at.tabs
    assert "classic_lang" not in [r.key for r in at.radio]


def _review(at, paper):
    at.session_state["v2_lang"] = EN
    at.session_state["v2_review_view"] = "focus"
    at.session_state["v2_review_paper"] = paper
    _goto(at, "review")
    assert not at.exception, [e.value for e in at.exception]
    return at


def _beta():
    return {r["row_no"]: r for r in db.list_relationships("Beta_2022")}


def test_review_decisions_are_saved_and_move_on(full_db):
    at = _review(_app().run(), "Beta_2022")
    # FB-57: the VERIFIED row of Beta_2022 was approved by the rule at start, the UNVERIFIED one was not
    assert _beta()[1]["approved"] == 1 and _beta()[1]["review_source"] == "auto" and _beta()[2]["approved"] == 0
    # the card shows the next row that is not approved: row 2
    assert at.session_state["rv_sel"] == _beta()[2]["id"]
    at.button(key="rv_yes").click().run()
    assert _beta()[2]["approved"] == 1
    at.button(key="rv_no").click().run()
    assert _beta()[2]["approved"] == 0
    # picking a row in the list opens its card
    at.button(key=f"rv_pick_{_beta()[1]['id']}").click().run()
    assert at.session_state["rv_sel"] == _beta()[1]["id"]
    assert not at.exception


def test_moderation_and_mediation_rows_are_notes_of_the_direct_row(full_db):
    """FB-07 (Hân): note rows are not in the list, follow their direct row, loose notes have one button."""
    conn = db.get_connection()
    cols = list(_rel("x", 1, "a", "b", "linear_positive", 2, "q"))
    for r in (dict(_rel("Beta_2022", 3, "Training", "Sales", "not_significant", 2, "Moderated quote.",
                        role="moderation", approved=0, status="UNVERIFIED"), moderator="Store size"),
              dict(_rel("Beta_2022", 4, "Bonus", "Loyalty", "linear_positive", 3, "Mediated quote.",
                        role="mediation", approved=0, status="UNVERIFIED"), mediator="Pride")):
        conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [r[c] for c in cols])
    conn.commit()
    conn.close()
    at = _review(_app().run(), "Beta_2022")
    picks = {b.key for b in at.button if (b.key or "").startswith("rv_pick_")}
    # attached notes are not in the list; a loose note (no direct row) is a row of its own (FB-57)
    assert picks == {f"rv_pick_{_beta()[n]['id']}" for n in (1, 2, 4)}
    at.button(key=f"rv_pick_{_beta()[1]['id']}").click().run()
    assert any("Notes of this row (1)" in (c.value or "") for c in at.caption)
    at.button(key="rv_yes").click().run()
    assert _beta()[1]["approved"] == 1 and _beta()[3]["approved"] == 1 and _beta()[4]["approved"] == 0
    at.button(key=f"rv_pick_{_beta()[4]['id']}").click().run()
    at.button(key="rv_yes").click().run()
    assert _beta()[4]["approved"] == 1 and not at.exception


def test_mark_terms_bolds_variables_and_escapes_markdown():
    from ui.v2.page_extract import mark_terms
    out = mark_terms("Training *raises* sales_total", ["Training", "sales"])
    assert out.startswith("**Training**") and "\\*raises\\*" in out and "**sales**" in out


def test_evidence_dialog_shows_highlighted_page(full_db):
    at = _review(_app().run(), "Alpha_2020")
    rid = at.session_state["rv_sel"]
    at.button(key=f"rv_pdf_{rid}").click().run()
    assert not at.exception
    html = "\n".join(str(m.value) for m in at.markdown)
    assert "<mark>" in html and "training increases sales" in html.lower()
    assert any(V2_TEXT[EN]["ev_no_pdf_file"] in str(i.value) for i in at.info)   # no PDF file in the test


def test_normalize_baskets_and_focus_card(full_db):
    """Price is suggested (basket A: +1, its own name); confirming it from basket A is saved.
    Reopening it from the confirmed list sets it back to suggested."""
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_norm_view"] = "assign"
    _goto(at, "normalize")
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="nm_confirm_a").click().run()
    assert db.list_variables()[var_key("Price", "m")]["status"] == "confirmed"
    at.selectbox(key="nm_reopen_pick").set_value(var_key("Price", "m")).run()
    at.button(key="nm_reopen_one").click().run()
    assert db.list_variables()[var_key("Price", "m")]["status"] == "suggested"
    assert not at.exception, [e.value for e in at.exception]


def test_language_switch_keeps_the_view(full_db):
    at = _review(_app().run(), "Beta_2022")
    for lang in (ZH, VI, EN):
        at.button_group(key="v2_lang_pick").set_value(lang).run()
        assert not at.exception, [e.value for e in at.exception]
        assert at.session_state["v2_lang"] == lang
        assert at.session_state["v2_review_view"] == "focus"
        assert at.session_state["v2_review_paper"] == "Beta_2022"


def test_stepper_and_next_step_button(full_db):
    """Research EZ Scout: Scout opens first; "Next step" and the stepper move between the 4 screens;
    the four screens of redesign step 7 are hidden pages that still open by their links."""
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.run()
    assert V2_TEXT[EN]["sc_hub_caption"] in _texts(at)
    at.button(key="next_step_btn").click().run()                   # -> 2. Library
    assert not at.exception, [e.value for e in at.exception]
    assert any(b.key and b.key.startswith("ls_") for b in at.button)
    _goto(at, "scout")
    at.button(key="stepper_litreview").click().run()               # jump to step 4, nothing is locked
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[EN]["lr_caption"] in _texts(at)
    _goto(at, "library")                                           # hidden page, still reachable
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[EN]["lib_caption"] in _texts(at)


def test_pending_navigation_opens_page_and_view(full_db):
    """A callback (e.g. "ask the agent about this gap" in the classic graph section) cannot switch
    pages: it leaves a request that APP_v2.py applies on the next run."""
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["_pending_nav"] = {"page": "gaps", "views": {"v2_gapwork_view": "chat"}}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["v2_gapwork_view"] == "chat"
    assert "_pending_nav" not in at.session_state
    assert V2_TEXT[EN]["gw_caption"] in _texts(at)


def test_job_monitor_follows_a_finished_job_to_its_screen(full_db):
    """A normalization job that finished while the user was on Home: the sidebar monitor says so,
    and "Open" goes to Normalize > Assign, where the job follower reads the result and clears the job."""
    import queue
    import threading
    import time

    done = threading.Thread(target=lambda: None)
    done.start()
    done.join()
    q = queue.Queue()
    q.put(("result", {"n": 2, "total": 2, "used": "test-model"}))
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["job"] = {"kind": "norm", "thread": done, "queue": q, "started_at": time.time() - 75,
                               "lot": 0, "lots": 1, "lot_started": time.time(), "log": []}
    _goto(at, "library")
    assert not at.exception, [e.value for e in at.exception]
    assert V2_TEXT[EN]["job_finished"] in _texts(at)
    assert V2_TEXT[EN]["job_kind_norm"] in _texts(at)
    at.button(key="job_open_sidebar").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["v2_norm_view"] == "assign"
    assert at.session_state["job"] is None   # follow_norm_job read the outcome and unlocked the page
    assert any("test-model" in str(m.value) for m in at.success)


def test_settings_show_the_api_block(empty_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    _goto(at, "settings")
    assert not at.exception, [e.value for e in at.exception]
    from ui.api_settings import API_TEXT
    assert API_TEXT[EN]["llm_main_header"] in "\n".join(str(h.value) for h in at.subheader)


@pytest.mark.parametrize(("env_name", "check"), [
    ("GEMINI_API_KEY", "llm_main_check"),
    ("LLM_BACKUP_API_KEY", "llm_backup_check"),
    ("OPENALEX_API_KEY", None),
    ("TAVILY_API_KEY", None),
])
def test_settings_key_actions_follow_input(empty_db, tmp_path, monkeypatch, env_name, check):
    from ui import api_settings

    monkeypatch.setattr(api_settings, "ENV_PATH", str(tmp_path / "test.env"))
    monkeypatch.setenv("LLM_PRIMARY_PROVIDER", "gemini")
    monkeypatch.delenv(env_name, raising=False)
    at = _app()
    _goto(at, "settings")
    assert not at.exception

    save, remove = f"save_{env_name}", f"rm_{env_name}"
    actions = [save, remove] + ([check] if check else [])
    assert all(at.button(key=key).proto.disabled for key in actions)

    at.text_input(key=f"in_{env_name}").set_value("test-key").run()
    assert not at.button(key=save).proto.disabled
    assert at.button(key=remove).proto.disabled
    if check:
        assert not at.button(key=check).proto.disabled

    monkeypatch.setenv(env_name, "saved-test-key")
    monkeypatch.setattr(api_settings, "fetch_openalex_budget", lambda _: None)
    at.run()
    assert not at.button(key=remove).proto.disabled
    at.text_input(key=f"in_{env_name}").set_value("   ").run()
    assert not at.exception
    assert all(at.button(key=key).proto.disabled for key in actions)


def _sidebar_children(at):
    return {button.key for button in at.sidebar.button if button.key.startswith("sb_go_")}


def test_sidebar_accordion_keeps_manual_peek_and_syncs_when_step_changes(empty_db):
    at = _app().run()
    scout_children = {"sb_go_" + child for child in ("scout_idea", "scout_field", "scout_history", "scout_locked")}
    assert _sidebar_children(at) == scout_children
    at.sidebar.button(key="sb_go_scout_idea").click().run()
    assert at.session_state["_nav_current_page"] == "scout_idea"
    assert _sidebar_children(at) == scout_children
    at.sidebar.button(key="sb_toggle_reader").click().run()
    assert _sidebar_children(at) == {"sb_go_rd_read", "sb_go_rd_matrix"}
    assert at.session_state["_nav_current_page"] == "scout_idea"
    at.run()
    assert _sidebar_children(at) == {"sb_go_rd_read", "sb_go_rd_matrix"}
    at.sidebar.button(key="sb_toggle_reader").click().run()
    assert not _sidebar_children(at)
    at.sidebar.button(key="sb_step_litreview").click().run()
    assert _sidebar_children(at) == {"sb_go_lr_table", "sb_go_lr_thematic", "sb_go_lr_evidence", "sb_go_lr_gaps"}
    assert not at.exception


def test_sidebar_every_step_and_settings_reachable_on_empty_database(empty_db):
    at = _app().run()
    for step in ("scout_library", "reader", "litreview", "scout", "settings"):
        button = at.sidebar.button(key=f"sb_step_{step}")
        assert not button.proto.disabled
        button.click().run()
        assert at.session_state["_nav_current_page"] == step
        assert not at.exception
    assert at.sidebar.segmented_control(key="v2_lang_pick").value == VI


@pytest.mark.parametrize("locale", LANG_NAMES)
def test_sidebar_unsorted_deep_link(empty_db, locale):
    at = _app()
    at.session_state["v2_lang"] = locale
    at.run()
    at.sidebar.button(key="sb_step_scout_library").click().run()
    at.sidebar.button(key="sb_go_ls_unsorted").click().run()
    assert not at.exception
    assert at.session_state["ls_scope"] == "inbox"
    assert at.session_state["ls_tabs"] == translate(locale, "ls_documents")


@pytest.mark.parametrize("locale", LANG_NAMES)
def test_sidebar_note_tables_deep_link(empty_db, locale, tmp_path):
    from core import library_storage

    library_storage.create_project("Notes project", base_dir=tmp_path)
    at = _app()
    at.session_state["v2_lang"] = locale
    at.run()
    at.sidebar.button(key="sb_step_reader").click().run()
    at.sidebar.button(key="sb_go_rd_matrix").click().run()
    assert not at.exception
    assert at.segmented_control(key="rm_top_tab").value == "matrix"


@pytest.mark.parametrize("locale", LANG_NAMES)
def test_sidebar_gap_cards_deep_link(empty_db, locale):
    at = _app()
    at.session_state["v2_lang"] = locale
    at.run()
    at.sidebar.button(key="sb_step_litreview").click().run()
    at.sidebar.button(key="sb_go_lr_gaps").click().run()
    assert not at.exception
    assert at.session_state["lr_tab"] == translate(locale, "s4_tab_gaps")


@pytest.mark.parametrize("with_project", [False, True])
def test_sidebar_citation_expansion_opens_from_library_dashboard(empty_db, with_project, tmp_path):
    from core import library_storage

    scope = library_storage.create_project("Citations", base_dir=tmp_path)["id"] if with_project else "all"
    at = _app().run()
    at.sidebar.button(key="sb_step_scout_library").click().run()
    at.sidebar.button(key="sb_go_ls_snowball").click().run()
    assert not at.exception
    assert at.session_state["ls_scope"] == scope
    assert at.session_state["ls_tabs"] == translate(VI, "ls_snowball_tab")


def test_sidebar_job_card_present_only_while_running(empty_db, monkeypatch):
    from core import bg_jobs

    jobs = []
    monkeypatch.setattr(bg_jobs, "running", lambda: jobs)
    at = _app().run()
    assert not any(
        button.key == "bg_side_test" for button in at.sidebar.button
    )
    jobs.append({"job_id": "test", "kind": "scout", "done": 1, "total": 3})
    at.run()
    assert at.sidebar.button(key="bg_side_test").label
    jobs.clear()
    at.run()
    assert not any(button.key == "bg_side_test" for button in at.sidebar.button)
    assert not at.exception
