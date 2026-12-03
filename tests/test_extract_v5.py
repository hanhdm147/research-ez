"""Prompt v5 batch (FB-01, FB-05, FB-06): design + hypothesis list in the answer, the deterministic
self-check (core/extract_check.py), the new columns, and the Review titles. No API call.

Run from the project root:  python -m pytest tests/test_extract_v5.py -q
"""

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core import extract_common  # noqa: E402
from core.extract_check import self_check, summary  # noqa: E402
from core.schema import PaperExtraction  # noqa: E402

INFO = {"title": "UTAUT2 and ChatGPT", "year": 2025, "country_or_context": "Malaysia", "sample_size": "N = 400",
        "main_method": "PLS-SEM", "base_theories": ["UTAUT2"], "control_variables": ["Age", "Gender"]}


def rel(h, iv, dv="Intention", role="direct", form="linear_positive", quote=None, **kw):
    return {"hypothesis_id": h, "iv": iv, "iv_measure": "Likert", "dv": dv, "dv_measure": "Likert",
            "relation_type": "causal", "functional_form": form, "structural_role": role, "estimator": "PLS-SEM",
            "is_main_or_robustness": "main", "page": 9, "quote": quote or f"{iv} affects {dv} ({h}).", **kw}


def plan(h, iv, role="direct", **kw):
    return {"hypothesis_id": h, "structural_role": role, "iv": iv, "dv": "Intention", **kw}


# The Foroughi_2025 pattern: the paper calls the moderations of personal innovativeness H7a / H7b,
# the AI wrote H8a / H10b, added an unlabelled ranking row, and reused one summary sentence.
ANSWER = {
    "citekey": "Fo_2025", "paper_info": INFO,
    "paper_design": {"primary_design": "SURVEY_SEM", "secondary_designs": [], "has_numbered_hypotheses": True},
    "hypotheses": [plan("H1", "Performance expectancy"), plan("H2", "Effort expectancy"), plan("H3", "Habit"),
                   plan("H7a", "Performance expectancy", "moderation", moderator="Personal innovativeness",
                        target_hypothesis="H1"),
                   plan("H7b", "Effort expectancy", "moderation", moderator="Personal innovativeness")],
    "tested_relationships": [
        rel("H1", "Performance expectancy"), rel("H2", "Effort expectancy", form="not_significant"),
        rel("H8a", "Performance expectancy", role="moderation", form="not_significant",
            moderator="Personal innovativeness (5-point Likert)",
            quote="Personal innovativeness does not moderate the impacts of other predictors."),
        rel("H10b", "Effort expectancy", role="moderation", form="linear_negative",
            moderator="Personal innovativeness (5-point Likert)",
            quote="Personal innovativeness does not moderate the impacts of other predictors."),
        rel("NA", "Performance expectancy", quote="Performance expectancy is the leading contributor at 100%."),
    ],
}


def test_prompt_v5_has_design_plan_and_rules():
    assert extract_common.PROMPT_VERSION.startswith("v5")
    rules = extract_common.EXTRACTION_RULES
    for needle in ("paper_design", "Never renumber", "hypotheses", "importance-", "omnibus_summary",
                   "table_ref", "control_variables", "ONLY as a mediation row"):
        assert needle in rules, needle
    tpl = extract_common.JSON_TEMPLATE
    # the design and the hypothesis list come before the rows in the JSON template
    assert tpl.index('"paper_design"') < tpl.index('"hypotheses"') < tpl.index('"tested_relationships"')
    assert tpl in extract_common.build_prompt("<citekey>", "text")
    assert list(PaperExtraction.model_fields)[:5] == ["citekey", "paper_info", "paper_design", "hypotheses",
                                                      "tested_relationships"]


def test_parse_plan_reads_design_and_hypotheses_and_skips_bad_parts():
    text = json.dumps(ANSWER)
    p = extract_common.parse_plan(text)
    assert p["paper_design"].primary_design == "SURVEY_SEM" and len(p["hypotheses"]) == 5
    bad = dict(ANSWER, paper_design={"primary_design": "SURVEY"}, hypotheses=[{"iv": "x"}, plan("H1", "A")])
    p = extract_common.parse_plan(json.dumps(bad))
    assert p["paper_design"] is None and [h.hypothesis_id for h in p["hypotheses"]] == ["H1"]
    assert extract_common.parse_plan("not json") == {"paper_design": None, "hypotheses": [], "author_gaps": []}


def _extraction(answer=ANSWER):
    info, rels, _ = extract_common.parse_chunk(json.dumps(answer))
    return PaperExtraction(citekey=answer["citekey"], paper_info=info, tested_relationships=rels,
                           **extract_common.parse_plan(json.dumps(answer)))


def test_self_check_fixes_labels_targets_duplicates_and_flags():
    clean, checks = self_check(_extraction())
    rows = clean.tested_relationships
    assert [r.hypothesis_id for r in rows] == ["H1", "H2", "H7a", "H7b"]          # NA ranking row dropped
    codes = {c["code"]: c for c in checks}
    assert codes["label_fixed"]["labels"] == ["H8a->H7a", "H10b->H7b"]
    assert [r.target_hypothesis for r in rows[2:]] == ["H1", "H2"]                # from the plan / the direct row
    assert codes["duplicate_dropped"]["n"] == 1
    assert {r.quote_type for r in rows[2:]} == {"omnibus_summary"} and codes["omnibus_quote"]["no_table"] == 2
    assert codes["missing_label"]["labels"] == ["H3"]
    assert summary(checks) == {"fixed": 4, "dropped": 1, "flagged": 3}


def test_self_check_without_a_plan_keeps_labels():
    answer = dict(ANSWER, hypotheses=[], paper_design=None)
    clean, checks = self_check(_extraction(answer))
    assert [r.hypothesis_id for r in clean.tested_relationships] == ["H1", "H2", "H8a", "H10b"]
    assert "label_fixed" not in {c["code"] for c in checks}


def test_mark_extracted_saves_design_theories_controls_and_new_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "v5.db"))
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename) VALUES ('Fo_2025', 'f.pdf')")
    conn.execute("INSERT INTO papers (citekey, pdf_filename, extraction_json) VALUES ('Old_2020', 'o.pdf', ?)",
                 (json.dumps({"paper_info": {"base_theories": ["TAM"]}, "tested_relationships": []}),))
    conn.commit()
    conn.close()
    clean, checks = self_check(_extraction())
    payload = json.loads(clean.model_dump_json())
    db.mark_extracted("Fo_2025", json.dumps({**payload, "checks": checks}))
    conn = db.get_connection()
    design, theories, controls = conn.execute(
        "SELECT design, theories, controls FROM papers WHERE citekey = 'Fo_2025'").fetchone()
    rows = conn.execute("SELECT hypothesis_id, target_hypothesis, quote_type FROM relationships "
                        "WHERE citekey = 'Fo_2025' ORDER BY row_no").fetchall()
    conn.close()
    assert design == "SURVEY_SEM" and json.loads(theories) == ["UTAUT2"] and json.loads(controls) == ["Age", "Gender"]
    assert rows[2] == ("H7a", "H1", "omnibus_summary")
    assert db.backfill_paper_meta() == 1          # the old paper gets its theories, no design
    conn = db.get_connection()
    assert conn.execute("SELECT design, theories FROM papers WHERE citekey = 'Old_2020'").fetchone() == \
        (None, '["TAM"]')
    conn.close()


def test_extract_paper_data_runs_the_self_check(monkeypatch):
    from core import extract
    events = []
    monkeypatch.setattr(extract, "input_stats", lambda ck: (10, 1000))
    monkeypatch.setattr(extract, "openrouter_key", lambda: "fake")
    monkeypatch.setattr(extract, "extract_with_openrouter", lambda ck, models, on_status: (_extraction(), "m:free"))
    monkeypatch.setattr(extract, "load_dotenv", lambda **kw: None)
    result = extract.extract_paper_data("Fo_2025", openrouter_models=["m:free"],
                                        on_status=lambda code, params: events.append((code, params)))
    assert len(result.tested_relationships) == 4 and result.run_info.prompt_version.startswith("v5")
    assert {c["code"] for c in result.checks} >= {"label_fixed", "duplicate_dropped"}
    check = dict(events)["self_check"]
    assert check == {"rels": 4, "fixed": 4, "dropped": 1, "flagged": 3}
    assert "checks" not in json.dumps(PaperExtraction.model_json_schema())   # never asked of the AI


@pytest.mark.parametrize("role, extra, expected", [
    ("direct", {}, "X → Y"),
    ("mediation", {"mediator": "Trust (3 items)"}, "X → [Trust] → Y"),
    ("moderation", {"moderator": "Risk aversion (Likert)"}, "X → Y · moderated by Risk aversion"),
])
def test_review_titles_show_the_role(role, extra, expected):
    from streamlit.testing.v1 import AppTest  # noqa: F401  (Streamlit is needed by the page module)
    import streamlit as st
    from ui.v2 import page_extract
    from ui.v2.i18n import EN
    st.session_state["v2_lang"] = EN
    assert page_extract.rel_title({"iv": "X", "dv": "Y", "structural_role": role, **extra}) == expected
