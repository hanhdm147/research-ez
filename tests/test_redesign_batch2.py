"""Redesign batch 2 (2026-12-04): step 4 study table (FB-55), step 5 prompt v5.2, step 6 roles + aliases (FB-12).

No API call, no real database (temporary DB as in tests/test_app_v2.py).
Run from the project root:  python -m pytest tests/test_redesign_batch2.py -q
"""

import io
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
import core.study_table as stt  # noqa: E402
from core import extract_common  # noqa: E402
from core.roles import alias_links, family_alias_notes, library_roles  # noqa: E402
from tests.test_app_v2 import _app, _goto, _rel, fill_db  # noqa: E402
from ui.v2.i18n import LANG_NAMES, V2_TEXT, EN  # noqa: E402


@pytest.fixture
def full_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "b2.db"))
    db.init_db()
    fill_db()
    return db.DB_PATH


def _t(ck, x, y, sign="+", role="direct", mediator=None, moderators=(), form=None, note=None, row=1):
    return {"citekey": ck, "row_no": row, "x": x, "y": y, "sign": sign, "role": role, "mediator": mediator,
            "moderators": list(moderators), "functional_form": form or {"+": "linear_positive", "-": "linear_negative",
                                                                        "0": "not_significant"}.get(sign, "nonlinear"),
            "group_note": note, "estimator": "PLS-SEM"}


# ------------------------------------------------------------------ step 4: derived columns
def test_derive_roles_dual_and_moderator_tags():
    tests = [_t("A", "Perceived Usefulness", "Attitude"), _t("A", "Perceived Ease of Use", "Attitude"),
             _t("A", "Attitude", "Behavioral Intention"), _t("A", "Trust", "Behavioral Intention", sign="0"),
             _t("A", "Trust", "Behavioral Intention", role="moderation", moderators=["Gender"], form="group_difference",
                sign="~", note="stronger for women"),
             _t("A", "Trust", "Behavioral Intention", role="moderation", moderators=["Innovativeness (5 items)"]),
             _t("A", "Trust", "Behavioral Intention", role="mediation",
                mediator="Satisfaction (4 items adapted, 5-point Likert)")]
    d = stt.derive(tests)
    assert "Attitude [M→O]" in d["outcomes"] and "Attitude [M→O]" in d["mediators"]
    assert "Behavioral Intention" in d["outcomes"]
    assert "Satisfaction" in d["mediators"]                       # the measure in brackets is cut
    assert "Gender [MGA]" in d["moderators"] and "Innovativeness [Interaction]" in d["moderators"]
    assert "Perceived Usefulness" in d["antecedents"] and "Gender" not in " ".join(d["antecedents"])
    r = d["results"]
    assert r["direct"] == {"n": 4, "sig": 3, "pos": 3, "neg": 0, "ns_paths": ["Trust → Behavioral Intention"]}
    assert r["moderation"] == {"n": 2, "sig": 2} and r["mediation"] == {"n": 1, "sig": 1}
    text = stt.results_text(r)
    assert text.startswith("Direct: 3/4 significant") and "n.s.: Trust → Behavioral Intention" in text


def test_role_override_wins_in_derive():
    tests = [_t("A", "Risk Aversion", "Attitude"), _t("A", "Attitude", "Intention")]
    assert "Attitude" in stt.derive(tests)["mediators"]
    d = stt.derive(tests, {"attitude": "outcome"})
    assert "Attitude" in d["outcomes"] and "Attitude" not in d["mediators"]
    d = stt.derive([_t("A", "Gender", "Trust"), _t("A", "Trust", "Intention")], {"Trust": "trait"})
    assert "Trust" not in d["outcomes"] and "Trust" in d["antecedents"]


def test_mediator_names_split_chains():
    assert stt.mediator_names("Perceived enjoyment and Attitude towards ChatGPT (serial)") == \
        ["Perceived enjoyment", "Attitude towards ChatGPT"]
    assert stt.mediator_names("Trust in GAI, Perceived value") == ["Trust in GAI", "Perceived value"]
    assert stt.mediator_names(None) == []


def test_citation_and_used_rows():
    p = {"citekey": "Kim_2023", "authors": "Kim, J.; Lee, S.; Park, H.", "year": 2023, "journal": "Tourism Review"}
    assert stt.citation(p) == "Kim et al. (2023) · Tourism Review"
    assert stt.citation({**p, "authors": "Kim, J.; Lee, S."}) == "Kim & Lee (2023) · Tourism Review"
    assert stt.citation({"citekey": "X_2020", "journal": ""}) == "X_2020 (n.d.)"
    rows = [{"approved": 1}, {"approved": 0, "review_source": None}, {"approved": 0, "review_source": "user"},
            {"approved": 1, "is_main_or_robustness": "robustness"}]
    assert len(stt.used_rows(rows)) == 2                          # pending counts, rejected / robustness do not


# ------------------------------------------------------------------ step 4: database, exports
def test_load_builds_one_row_per_analyzed_paper(full_db):
    data = stt.load()
    assert [r["study_id"] for r in data["rows"]] == ["Alpha_2020", "Beta_2022"]   # Gamma is not analyzed
    for r in data["rows"]:
        assert set(stt.STUDY_COLUMNS) <= set(r)
    alpha = data["rows"][0]
    assert "Sales" in alpha["outcomes"] and alpha["results_summary"]
    assert alpha["context_geo_and_setting"] == "Vietnam" and alpha["analytic_method"] == "survey"
    assert {p["study_id"] for p in data["paths"]} <= {"Alpha_2020", "Beta_2022"}
    assert stt.paths_of(data, "Alpha_2020")


def test_excel_has_two_sheets_and_bib(full_db):
    from openpyxl import load_workbook
    data = stt.load()
    wb = load_workbook(io.BytesIO(stt.to_xlsx(data)))
    assert wb.sheetnames == ["Study table", "Paths"]
    head = [c.value for c in wb["Study table"][1]]
    assert head == [stt.LABELS[c] for c in stt.STUDY_COLUMNS] and len(head) == 15
    assert wb["Study table"].max_row == 3 and wb["Paths"].max_row == len(data["paths"]) + 1
    bib = stt.to_bib(data)
    assert bib.count("@") == 2 and "Alpha_2020" in bib and "Gamma_2024" not in bib


def test_theme_and_new_paper_fields(full_db):
    db.set_paper_theme("Alpha_2020", "Trust in AI")
    extraction = {"paper_info": {"title": "t", "year": 2020, "country_or_context": "VN", "sample_size": "300",
                                 "main_method": "PLS-SEM", "base_theories": ["Technology Acceptance Model (TAM)"],
                                 "sample_n": 300, "research_focus": "How trust shapes intention to use AI.",
                                 "sample_profile": "Gen Z travellers, online panel", "setting": "hotel booking",
                                 "focal_dvs": ["Intention"]},
                  "tested_relationships": [_rel("Alpha_2020", 1, "Trust", "Intention", "linear_positive", 2,
                                                "We find that training increases sales by 12 percent in all stores of the chain.")]}
    db.mark_extracted("Alpha_2020", json.dumps(extraction))
    data = stt.load()
    alpha = next(r for r in data["rows"] if r["study_id"] == "Alpha_2020")
    assert alpha["theme"] == "Trust in AI"                       # a new extraction keeps the user's theme
    assert alpha["research_focus"] == "How trust shapes intention to use AI."
    assert alpha["sample_n_and_profile"] == "N = 300 · Gen Z travellers, online panel"
    assert alpha["context_geo_and_setting"].endswith("hotel booking")
    paper = next(p for p in data["papers"] if p["citekey"] == "Alpha_2020")
    assert json.loads(paper["focal_dvs"]) == ["Intention"]


def test_research_focus_is_cut_to_35_words():
    assert stt.short_words(" ".join(["w"] * 40)).endswith("…")
    assert len(stt.short_words(" ".join(["w"] * 40)).split()) == 36


# ------------------------------------------------------------------ step 5: prompt v5.2
def test_prompt_v52_fields():
    assert extract_common.PROMPT_VERSION == "v5.2"
    rules = extract_common.EXTRACTION_RULES
    for needle in ("introduction", "research_focus", "sample_profile", "focal_dvs", "FINAL usable sample"):
        assert needle in rules, needle
    prompt = extract_common.build_prompt("Zz_2026", "text")
    assert '"focal_dvs"' in prompt and '"research_focus"' in prompt
    answer = {"citekey": "Zz", "paper_info": {"title": "t", "year": 2025, "country_or_context": "x",
                                              "sample_size": "1", "main_method": "m", "base_theories": [],
                                              "focal_dvs": "Intention; Word of mouth", "sample_n": "1,204 respondents"},
              "tested_relationships": []}
    info, rows, dropped = extract_common.parse_chunk(json.dumps(answer))
    assert info.focal_dvs == ["Intention", "Word of mouth"] and info.sample_n == 1204


# ------------------------------------------------------------------ step 6: roles and aliases
def test_alias_links_and_library_roles():
    assert alias_links(["Effort Expectancy", "Perceived Ease of Use (PEOU)", "Trust"]) == \
        [("Effort Expectancy", "Perceived Ease of Use (PEOU)")]
    assert alias_links(["Effort Expectancy", "Trust"]) == []
    tests = [_t("A", "Effort Expectancy", "Behavioral Intention"), _t("B", "Perceived Ease of Use", "Attitude"),
             _t("B", "Attitude", "Behavioral Intention"), _t("B", "Personal Innovativeness", "Attitude")]
    rows = {r["name"]: r for r in library_roles(tests, {"Attitude": "outcome"})}
    assert rows["Effort Expectancy"]["alias_in_library"] and rows["Effort Expectancy"]["alias_partner_name"] == "Perceived Ease of Use"
    assert rows["Personal Innovativeness"]["auto"] == "trait"
    assert rows["Behavioral Intention"]["auto"] == "outcome"
    assert rows["Attitude"]["user"] == "outcome" and rows["Attitude"]["role"] == "outcome"
    fams = {"effort expectancy": {"family": "Ease", "polarity": 1}, "perceived ease of use": {"family": "Ease", "polarity": 1},
            "trust": {"family": "Trust", "polarity": 1}}
    assert list(family_alias_notes(fams)) == ["Ease"]


def test_role_override_store(full_db):
    db.set_role_override("Sales", "mediator")
    assert db.role_overrides() == {"Sales": "mediator"}
    db.set_role_override("sales", "auto")                         # back to the rule (any case)
    assert db.role_overrides() == {}
    db.set_role_override("Sales", "nonsense")
    assert db.role_overrides() == {}


# ------------------------------------------------------------------ UI (AppTest, 3 languages)
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_study_table_tab_runs(full_db, lang):
    db.set_paper_theme("Alpha_2020", "Pricing")
    at = _app().run()
    at.session_state["v2_lang"] = lang
    _goto(at, "evidence")
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["v2_ev_view"] == "table"
    text = "\n".join(str(x.value) for x in [*at.markdown, *at.caption, *at.info])
    assert "⟦" not in text and V2_TEXT[lang]["stt_select_hint"] in text
    assert len(at.dataframe) == 1
    at.toggle(key="stt_by_theme").set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [e.label for e in at.expander]
    assert any(lab.startswith("Pricing") for lab in labels)


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_roles_view_runs(full_db, lang):
    db.set_role_override("Sales", "outcome")
    at = _app().run()
    at.session_state["v2_lang"] = lang
    at.session_state["v2_fix_view"] = "roles"
    _goto(at, "fix")
    assert not at.exception, [e.value for e in at.exception]
    text = "\n".join(str(x.value) for x in [*at.markdown, *at.caption, *at.info, *at.warning])
    assert "⟦" not in text and V2_TEXT[lang]["rl_mo_caveat"] in text


@pytest.mark.parametrize("level", ("native", "family"))
def test_map_level_toggle(full_db, level):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_ev_view"] = "map"
    at.session_state["gp_level"] = level
    _goto(at, "evidence")
    assert not at.exception, [e.value for e in at.exception]
    text = "\n".join(str(x.value) for x in [*at.markdown, *at.caption, *at.info])
    assert "⟦" not in text
