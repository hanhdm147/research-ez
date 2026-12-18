"""Tests for prompt v4 (experimental papers): schema, database columns, prompt rules,
harness metrics and the snapshot runner. No API call; made-up data in a temporary database.

Run from the project root:
    python -m pytest tests/test_prompt_v4.py -q
"""

import json
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import core.db as db  # noqa: E402
from core import extract_common  # noqa: E402
from core.schema import ExtractionResult, PaperInfo
from core.schema import TestedRelationship as Rel  # alias: pytest would try to collect "Test*"

BASE_ROW = {
    "hypothesis_id": "H3a", "iv": "Help provider type (human agent vs. service robot)",
    "iv_measure": "manipulated", "dv": "Help-seeking tendency", "dv_measure": "1-7 scale",
    "relation_type": "causal", "functional_form": "linear_positive", "structural_role": "direct",
    "estimator": "two-way ANOVA", "is_main_or_robustness": "main", "page": 10,
    "quote": "participants were more likely to seek help from the human agent",
}
DESIGN = {"study_id": "Study 2", "conditions": "utilitarian condition only",
          "sample": "N = 400, Prolific", "effect_size": "F(1, 396) = 10.58, p = 0.001; d = 0.69"}


@pytest.fixture()
def temp_db(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(db, "DB_PATH", str(Path(tmp) / "test.db"))
        db.init_db()
        conn = db.get_connection()
        conn.execute("INSERT INTO papers (citekey, pdf_filename) VALUES ('Zz_2026', 'Zz_2026.pdf')")
        conn.execute("INSERT INTO pages (citekey, page_number, text) VALUES ('Zz_2026', 10, ?)",
                     ("Results. In the utilitarian context, participants were more likely to seek help "
                      "from the human agent rather than the service robot.",))
        conn.commit()
        conn.close()
        yield


# ------------------------------------------------------------ schema
def test_schema_accepts_old_and_new_rows():
    old = Rel(**BASE_ROW)  # a v3.1 row still loads
    assert old.study_id is None and old.effect_size is None
    new = Rel(**BASE_ROW, **DESIGN)
    assert new.study_id == "Study 2" and new.sample.startswith("N = 400")


# ------------------------------------------------------------ database
def test_init_db_adds_design_columns(temp_db):
    conn = db.get_connection()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(relationships)")}
    conn.close()
    assert {"study_id", "conditions", "sample", "effect_size"} <= cols


def test_mark_extracted_saves_and_edits_design_fields(temp_db):
    result = ExtractionResult(
        citekey="Zz_2026",
        paper_info=PaperInfo(title="T", year=2026, country_or_context="US", sample_size="400",
                             main_method="ANOVA", base_theories=[]),
        tested_relationships=[Rel(**BASE_ROW, **DESIGN), Rel(**BASE_ROW)])
    db.mark_extracted("Zz_2026", result.model_dump_json())
    rows = db.list_relationships("Zz_2026")
    assert rows[0]["study_id"] == "Study 2"
    assert rows[0]["effect_size"].startswith("F(1, 396)")
    assert rows[1]["study_id"] is None
    res = db.update_relationships({rows[1]["id"]: {"study_id": "Study 3", "conditions": "hedonic only"}})
    assert res["updated"] == 1
    again = db.list_relationships("Zz_2026")[1]
    assert again["study_id"] == "Study 3" and again["conditions"] == "hedonic only"


# ------------------------------------------------------------ prompt
def test_prompt_v4_rules():
    assert extract_common.PROMPT_VERSION.startswith(("v4", "v5"))
    rules = extract_common.EXTRACTION_RULES
    for needle in ("EXPERIMENTS", "simple effect", "more than two groups", "manipulation checks", '"tested_relationships": []',
                   "study_id", "effect_size", "control variables or covariates"):
        assert needle in rules, needle
    numbers = [int(n) for n in re.findall(r"^(\d+)\.", rules, re.M)]
    assert numbers == list(range(1, 23))  # rules 1..22 (v5 added 12-14, v5.1 16-20, v5.2 21-22), no gap or repeat
    prompt = extract_common.build_prompt("Zz_2026", "text")
    assert '"study_id"' in prompt and '"effect_size"' in prompt


def test_dedupe_keeps_rows_of_other_conditions():
    a = Rel(**BASE_ROW, **DESIGN)
    b = Rel(**{**BASE_ROW, **DESIGN, "conditions": "hedonic condition only"})
    c = Rel(**BASE_ROW, **DESIGN)  # exact repeat of a
    assert len(extract_common.dedupe([a, b, c])) == 2


# ------------------------------------------------------------ harness
def test_design_fill_and_study_key():
    import run_eval
    rels = [dict(BASE_ROW, **DESIGN), dict(BASE_ROW, study_id="Study 1", sample="", effect_size=None)]
    fill = run_eval.design_fill(rels)
    assert fill["fill_study"] == 1.0 and fill["fill_sample"] == 0.5 and fill["fill_effect"] == 0.5
    assert abs(fill["design"] - 2 / 3) < 1e-9
    assert run_eval.design_fill([])["design"] is None
    assert run_eval.study_key(" Study  2A ") == "study 2a"
    assert run_eval.study_key("NA") == run_eval.study_key(None) == ""


def test_evaluate_paper_reports_study_ok():
    import run_eval
    gold_row = {"gold_id": "G1", "priority": "core", "study": "Study 2", "iv": BASE_ROW["iv"],
                "iv_aliases": [], "dv": BASE_ROW["dv"], "dv_aliases": [], "moderator": None,
                "moderator_aliases": [], "mediator": None, "structural_role": "direct",
                "functional_form": "linear_positive", "page": 10}
    gold = {"status": "draft", "relationships": [gold_row, dict(gold_row, gold_id="G2", study="Study 3",
                                                                 dv="App evaluation")]}
    pred = {"rels": [dict(BASE_ROW, **DESIGN), dict(BASE_ROW, dv="App evaluation", study_id="Study 2")],
            "run_info": {"model": "fake", "prompt_version": "v4"}}
    s, _ = run_eval.evaluate_paper("Zz_2026", "t", pred, gold, {10: "no text"})
    assert s["recall_core"] == 1.0
    assert s["study_ok"] == 0.5  # second row names the wrong study
    assert s["design"] is not None


# ------------------------------------------------------------ snapshot runner
def test_extract_to_snapshot_writes_files_and_survives_errors(tmp_path):
    import extract_to_snapshot as ets

    def fake_extract(key, openrouter_models=None, gemini_models=None, on_status=None):
        if key == "Bad_2026":
            raise RuntimeError("quota")
        return ExtractionResult(
            citekey=key,
            paper_info=PaperInfo(title="T", year=2026, country_or_context="US", sample_size="400",
                                 main_method="ANOVA", base_theories=[]),
            tested_relationships=[Rel(**BASE_ROW, **DESIGN)])

    out = ets.run("fake_label", ["Zz_2026", "Bad_2026"], out_root=tmp_path, extract=fake_extract)
    assert out["Zz_2026"] == 1 and out["Bad_2026"].startswith("error")
    data = json.loads((tmp_path / "fake_label" / "Zz_2026.json").read_text(encoding="utf-8"))
    assert data["citekey"] == "Zz_2026"
    assert data["tested_relationships"][0]["study_id"] == "Study 2"
    assert not (tmp_path / "fake_label" / "Bad_2026.json").exists()


# ------------------------------------------------------------ UI strings
def test_review_labels_in_three_languages():
    app = (ROOT / "ui/classic_tools.py").read_text(encoding="utf-8")
    for key in ("rev_c_study", "rev_c_cond", "rev_c_sample", "rev_c_effect"):
        assert app.count(f'"{key}":') == 3, key
    for col in ("study_id", "conditions", "sample", "effect_size"):
        assert f'"{col}": cfg.TextColumn' in app, col
