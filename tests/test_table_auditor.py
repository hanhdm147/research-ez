"""Tests for core/table_auditor.py (3-gate table auditor). No AI, no network, no database.

Run from the project root:
    python -m pytest tests/test_table_auditor.py -q

The 10 mock tables in tests/fixtures/mock_tables_auditor.json follow the plan in the spec:
  F01 hierarchical regression, 1 DV, Control variables section  -> K = 5 (min 4, max 6); K = 11 with controls
  F02 panel regression, 3 parallel DVs, X4 only in Spend           -> K = 3 + 3 + 3 + 1 = 10
  F03 10x10 correlation matrix with * and AVE on the diagonal      -> DESCRIPTIVE_CORR, ignored
  F04 CFA item table PU1..BI3                                      -> MEASUREMENT_CFA, ignored
  F05 SEM path table over 2 pages, Panel A/B, 2 wrapped labels     -> K = 14 (not 18)
  F06 appendix robustness table, 0 rows extracted                  -> ZERO_EXTRACTED_WARNING, exactly 1 retry
  F07 12 paths, extraction 6 then 8 after the retry                -> MISSING_ROWS_WARNING, retry locked at 1
  F08 Mean (SD) per condition, no F/t/p                            -> ANOVA block -> DESCRIPTIVE_CORR
  F09 literature review table (text only)                          -> OTHER, ignored
  F10 table with broken columns (60% rows wrong width)             -> MANUAL_CHECK_LAYOUT, 0 retries
"""

import copy
import json
import math
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import table_auditor as ta  # noqa: E402

FIXTURES = json.loads((ROOT / "tests" / "fixtures" / "mock_tables_auditor.json").read_text(encoding="utf-8"))["tables"]
BY_ID = {f["id"]: f for f in FIXTURES}
RULES = ta.load_rules()


def audit(fid, **kw):
    return ta.audit_table(copy.deepcopy(BY_ID[fid]["table"]), RULES, **kw)


# ---------------------------------------------------------------------------------------------
# Fixture answers
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fid", [f["id"] for f in FIXTURES])
def test_fixture_expected_fields(fid):
    result = audit(fid)
    for key, want in BY_ID[fid]["expect"].items():
        if key in ("verdicts", "include_controls_true", "wrapped_rows", "section_rows", "layout_issues_include"):
            continue
        assert result.get(key) == want, f"{fid}: {key} = {result.get(key)!r}, expected {want!r}"


def test_ten_fixtures_present():
    assert len(FIXTURES) == 10


def test_f01_include_controls_switch():
    off = audit("F01_hier_1dv_controls")
    on = audit("F01_hier_1dv_controls", include_controls=True)
    assert off["base_k"] == 5 and off["control_rows_detected"] == 6
    assert on["base_k"] == 11
    assert off["row_type_counts"]["STAT_SUBROW"] == 11
    assert off["row_type_counts"]["FOOTER_STAT_ROW"] == 4
    assert off["row_type_counts"]["NOTE_ROW"] == 1


def test_f02_counts_per_dv_not_per_column():
    result = audit("F02_panel_3dv")
    assert result["d_unique"] == 3 and result["dv_groups"] == ["Loyalty", "Spend", "Trust"]
    assert result["base_k"] == 10            # not 4 (rows) and not 24 (cells)


def test_f05_wrapped_labels_and_panels():
    result = audit("F05_sem_path_two_pages")
    counts = result["row_type_counts"]
    assert result["merged_parts"] == 2
    assert counts["WRAPPED_LABEL_ROW"] == 2
    assert counts["SECTION_SUBHEADER"] == 2
    assert result["substantive_rows"] == 14


def test_f05_wrapped_labels_without_coordinates():
    table = copy.deepcopy(BY_ID["F05_sem_path_two_pages"]["table"])
    for part in table["parts"]:
        part["rows"] = [r["cells"] if isinstance(r, dict) else r for r in part["rows"]]
    result = ta.audit_table(table, RULES)
    assert result["base_k"] == 14            # label ends with an arrow -> still merged


@pytest.mark.parametrize("fid", ["F06_appendix_zero_extracted", "F07_missing_then_retry", "F10_broken_columns"])
def test_retry_sequence(fid):
    fx = BY_ID[fid]
    result = audit(fid)
    used = 0
    for attempt, want in zip(fx["extraction_attempts"], fx["expect"]["verdicts"]):
        verdict = ta.judge(result, attempt, used, RULES)
        assert verdict["audit_status"] == want["audit_status"]
        assert verdict["targeted_retry_allowed"] == want["targeted_retry_allowed"]
        used = verdict["targeted_retry_used"]
        assert used <= 1


def test_f10_layout_gate_blocks_everything():
    result = audit("F10_broken_columns")
    assert "COLUMN_MISMATCH" in result["layout_issues"]
    assert result["table_class"] is None and result["expected_rows_min"] is None
    assert result["targeted_retry_eligible"] is False


# ---------------------------------------------------------------------------------------------
# Measurable criteria from the spec (on the mock tables)
# ---------------------------------------------------------------------------------------------
def test_classification_f1_regression_vs_ignored():
    tp = fp = fn = 0
    for fx in FIXTURES:
        want = fx["expect"].get("table_class")
        if want is None:                     # layout-blocked table has no class
            continue
        got = audit(fx["id"])["table_class"]
        tp += got == "REGRESSION_SEM" and want == "REGRESSION_SEM"
        fp += got == "REGRESSION_SEM" and want != "REGRESSION_SEM"
        fn += got != "REGRESSION_SEM" and want == "REGRESSION_SEM"
    f1 = 2 * tp / (2 * tp + fp + fn)
    assert f1 >= 0.95


def test_zero_false_alarms_on_correlation_and_cfa():
    for fid in ("F03_corr_matrix_stars_ave", "F04_cfa_items"):
        result = audit(fid)
        verdict = ta.judge(result, 0, 0, RULES)
        assert verdict["audit_status"] == "IGNORED_NON_REGRESSION"
        assert verdict["audit_warning_increment"] == 0 and not verdict["targeted_retry_allowed"]


def test_retry_cap_never_exceeded():
    result = audit("F07_missing_then_retry")
    used = 0
    for _ in range(5):                       # keep failing: still only one retry in total
        verdict = ta.judge(result, 3, used, RULES)
        used = verdict["targeted_retry_used"]
    assert used == 1


def test_speed_all_fixtures_under_budget():
    tables = [copy.deepcopy(f["table"]) for f in FIXTURES] * 3      # ~30 tables, a long paper
    start = time.perf_counter()
    ta.audit_paper(tables, rules=RULES)
    elapsed = time.perf_counter() - start
    assert elapsed < 0.5, f"{elapsed * 1000:.0f} ms"             # spec target 100 ms; CI slack


# ---------------------------------------------------------------------------------------------
# Gate 1 edge cases
# ---------------------------------------------------------------------------------------------
def test_scanned_table_without_text_layer():
    table = {"table_id": "T9", "caption": "Table 9. Regression results", "text_chars": 0,
             "header_rows": [], "rows": []}
    result = ta.audit_table(table, RULES)
    assert result["audit_status"] == "MANUAL_CHECK_LAYOUT"
    assert result["layout_issues"] == ["SCANNED_NO_TEXT_LAYER"]


def test_single_column_text_blob():
    rows = [[f"Variable {k} 0.{k}1** 0.{k}3* 0.0{k}"] for k in range(1, 8)]
    table = {"table_id": "T8", "caption": "Table 8. Regression results", "header_rows": [["Variable Model 1 Model 2"]],
             "rows": rows}
    result = ta.audit_table(table, RULES)
    assert result["audit_status"] == "MANUAL_CHECK_LAYOUT"
    assert "SINGLE_COLUMN_TEXT" in result["layout_issues"]


# ---------------------------------------------------------------------------------------------
# Gate 2 / gate 3 edge cases
# ---------------------------------------------------------------------------------------------
def _reg_table(labels, caption="Table 3. Results of Study 2", header=("Variable", "Coefficient", "SE")):
    rows = [[lab, "0.21**", "0.05"] for lab in labels]
    return {"table_id": "TX", "caption": caption, "header_rows": [list(header)], "rows": rows}


def test_conservative_tie_prefers_regression_with_widened_band():
    # Generic caption and headers: only the stars hint at results. Scores stay low -> regression wins,
    # with a wider tolerance band.
    table = _reg_table(["Advice accuracy", "Interface transparency", "Explanation depth", "Feedback timing"])
    result = ta.audit_table(table, RULES)
    assert result["table_class"] == "REGRESSION_SEM"
    assert result["widened_tolerance"] is True
    assert result["expected_rows_min"] == max(1, math.floor((0.85 - 0.10) * 4))
    assert result["expected_rows_max"] == math.ceil((1.15 + 0.10) * 4)


def test_uncertain_controls_lower_the_minimum():
    labels = ["Advice accuracy", "Interface transparency", "Explanation depth", "Feedback timing",
              "Task difficulty", "Age", "Gender"]
    table = _reg_table(labels, caption="Table 4. OLS regression of reliance", header=("Variable", "Model 1", "Model 2"))
    result = ta.audit_table(table, RULES)
    assert result["widened_tolerance"] is False
    assert result["uncertain_control_rows"] == 2 and result["base_k"] == 7
    assert result["band_name"] == "REG_PANEL_1DV_UNCERTAIN_CONTROLS"
    assert result["expected_rows_min"] == math.floor(0.80 * (7 - 2))
    assert result["expected_rows_max"] == math.ceil(1.15 * 7)


def test_repeated_model_headers_split_into_dv_groups():
    header = ["Variable", "Model 1", "Model 2", "Model 1", "Model 2"]
    rows = [["Advice accuracy", "0.2*", "0.3*", "0.1*", "0.2*"], ["Explanation depth", "", "0.3*", "", ""]]
    table = {"table_id": "TY", "caption": "Table 5. Regression results", "header_rows": [header], "rows": rows}
    result = ta.audit_table(table, RULES)
    assert result["d_unique"] == 2
    assert result["base_k"] == 3             # accuracy x 2 DVs + depth x 1 DV


def test_stars_on_same_row_as_se_still_counted_once():
    rows = [["Advice accuracy", "0.34** (0.08)", "0.31** (0.07)"], ["Explanation depth", "0.12* (0.05)", "0.10 (0.06)"]]
    table = {"table_id": "TZ", "caption": "Table 2. OLS regression", "header_rows": [["Variable", "Model 1", "Model 2"]],
             "rows": rows}
    result = ta.audit_table(table, RULES)
    assert result["table_class"] == "REGRESSION_SEM" and result["base_k"] == 2


def test_over_extraction_flag_and_minor_shortfall():
    result = audit("F07_missing_then_retry")                    # band 10..14
    over = ta.judge(result, 22, 0, RULES)
    assert over["audit_status"] == "OK" and over["over_extraction_check"] is True
    assert not over["targeted_retry_allowed"]
    ok = ta.judge(result, 12, 0, RULES)
    assert ok["audit_status"] == "OK" and not ok["over_extraction_check"]
    minor = ta.judge(result, 9, 0, RULES)                       # short by 1 on a large table
    assert minor["audit_status"] == "OK" and minor["shortfall"] == 1


def test_audit_paper_adds_verdicts():
    tables = [copy.deepcopy(BY_ID[f]["table"]) for f in ("F06_appendix_zero_extracted", "F09_literature_review")]
    out = ta.audit_paper(tables, extracted_counts={"TA2": 0, "T1": 0}, rules=RULES)
    assert out[0]["verdict"]["audit_status"] == "ZERO_EXTRACTED_WARNING"
    assert out[1]["verdict"]["audit_status"] == "IGNORED_NON_REGRESSION"
    json.dumps(out)                          # plain data, ready for a queue table


# ---------------------------------------------------------------------------------------------
# Rules file
# ---------------------------------------------------------------------------------------------
def test_yaml_rules_match_builtin_defaults():
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load(ta.RULES_PATH.read_text(encoding="utf-8"))
    assert data == ta.DEFAULT_RULES


def test_rules_override_changes_policy():
    rules = ta.load_rules(overrides={"sync_extraction_policy": {"include_controls": True}})
    result = ta.audit_table(copy.deepcopy(BY_ID["F01_hier_1dv_controls"]["table"]), rules)
    assert result["base_k"] == 11
    assert ta.load_rules()["sync_extraction_policy"]["include_controls"] is False


def test_module_makes_no_api_calls():
    source = Path(ta.__file__).read_text(encoding="utf-8")
    for word in ("requests", "httpx", "urllib", "openai", "genai", "core.llm", "sqlite3"):
        assert f"import {word}" not in source and f"from {word}" not in source
