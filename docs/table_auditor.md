# Table auditor (`core/table_auditor.py`)

Counts how many relationships a results table **should** give, so that the queue worker can warn when the
LLM extraction missed rows. It runs fully locally (0 API calls, about 1–2 ms per table) and returns plain
dicts. It does not write to any database: storing results in `queue_state.db::table_audits` is the job of
the queue worker (module 4).

Files:

| File | Role |
|---|---|
| `core/table_auditor.py` | 3 gates + `judge()` verdict, `audit_paper()` helper |
| `config/table_auditor_rules.yaml` | all keywords, weights, thresholds, tolerance bands (same content as `DEFAULT_RULES`) |
| `tests/fixtures/mock_tables_auditor.json` | 10 mock tables with known answers |
| `tests/test_table_auditor.py` | 34 tests |

PyYAML is optional. If it is installed, the YAML file is loaded over the built-in rules; if not, the
built-in `DEFAULT_RULES` (identical, checked by a test) are used. To make the YAML the active source on
Windows, add `PyYAML` to `requirements.txt`.

## Input: table object (contract for the future `table_extractor.py`)

```json
{
  "table_id": "T4", "paper_id": "Kim_2023", "page_start": 7, "page_end": 8,
  "caption": "Table 4. Hierarchical regression results", "notes": "Note: ...",
  "source_section": "RESULTS",
  "text_chars": 1234,
  "header_rows": [["", "Trust", "Trust", "Loyalty", "Loyalty"], ["Variable", "(1)", "(2)", "(3)", "(4)"]],
  "rows": [["Accuracy", "0.31**", "0.28**", "0.12", "0.10"],
           {"cells": ["", "(0.05)", "(0.06)", "(0.07)", "(0.07)"], "y": 412.0, "height": 11.0}],
  "parts": [ ... ]
}
```

- `header_rows`: the **last** row is the column header; earlier rows are super headers (DV groups).
  A super-header label is filled to the right over empty cells.
- `rows`: body rows, either a list of cells or `{"cells", "y", "height", "merged"}`. The first cell is
  the label column. `y`/`height` (PDF points) are optional and only used for wrapped labels.
- `parts`: optional, instead of `rows`, for tables split across pages; rows that repeat the header are dropped.
- `text_chars`: optional count of characters in the table region (`0` = scanned image).

## Gates

1. **Layout integrity** → `MANUAL_CHECK_LAYOUT` (no counting, no retry) when: more than 40% of body rows
   have a different number of cells than the header (sub-headers and merged note rows excluded), fewer than
   2 columns, more than 80% of numeric cells glued to a label, or no text layer.
2. **Weighted classification.** Scores for REG_PANEL, SEM_PATH, EXP_ANOVA, DESCRIPTIVE_CORR,
   MEASUREMENT_CFA, OTHER on layers A (caption + notes), B (column headers), C (cell shapes, footer),
   D (vetoes). REGRESSION_SEM = best of its three sub-classes. Winner needs ≥ 5 points and ≥ 2 points
   margin. Vetoes: correlation triangle (+6 DESCRIPTIVE_CORR, −8 on regression, and never regression),
   ANOVA block (only Mean/SD, no F/t/p/stars → DESCRIPTIVE_CORR), conservative tie (no clear winner,
   regression in the top two with OTHER or under 5 points, stars/p present → REGRESSION_SEM with the
   band widened by ±0.10). Every other class → `IGNORED_NON_REGRESSION`.
3. **Row filtering + band.** Row types in order: STAT_SUBROW, NOTE_ROW, SECTION_SUBHEADER /
   WRAPPED_LABEL_ROW (label with no values), FOOTER_STAT_ROW (after Observations / N / R² every valued
   row is footer until the next sub-header), CONTROL_VAR_ROW, SUBSTANTIVE_ROW.
   K and the band per sub-class follow `tolerance_bands` (`min = max(1, floor(r_min·K))`,
   `max = ceil(r_max·K)`); multi-DV tables count one per (row, DV group with a value).

## Output fields (proposed `table_audits` columns)

`table_id, paper_id, page_start, page_end, source_section, auditor_version, include_controls,
layout_issues, table_class, table_subclass, class_scores, classification_confident,
classification_reason, widened_tolerance, base_k, expected_rows_min, expected_rows_max, band_name,
d_unique, dv_groups, substantive_rows, control_rows_detected, uncertain_control_rows, row_type_counts,
notes_memory, audit_status, targeted_retry_eligible`.

`judge(audit, extracted_rows_count, targeted_retry_used)` adds: `audit_status, shortfall,
over_extraction_check, audit_warning_increment, targeted_retry_allowed, targeted_retry_used` (already
incremented when a retry is allowed; never above `max_targeted_retries_per_table`).

## audit_status values

| Status | When |
|---|---|
| `MANUAL_CHECK_LAYOUT` | gate 1 failed |
| `IGNORED_NON_REGRESSION` | DESCRIPTIVE_CORR, MEASUREMENT_CFA or OTHER |
| `MANUAL_CHECK_COUNT` | regression table but 0 countable rows (not in the spec; avoids a fake band of 1) |
| `PENDING_EXTRACTION` | band computed, waiting for `extracted_rows_count` |
| `ZERO_EXTRACTED_WARNING` | band min ≥ 1 and 0 rows extracted; 1 retry if none used |
| `MISSING_ROWS_WARNING` | 0 < extracted < min and shortfall ≥ 1 (K < 6) or ≥ 2 (K ≥ 6); 1 retry if none used |
| `OK` (+ `over_extraction_check`) | otherwise; the flag is set when extracted > ceil(1.5 × max) |

## Interpretation choices (spec was open here)

- Control rows found only by name (Age, Gender, …) outside a Control section are **uncertain**: they stay in K
  but lower the minimum (`floor(0.80 × (K − U))`). Controls under a Control heading, or present only in the
  first model column of a hierarchical table, are **certain** and leave K unless `include_controls` is true.
- A shortfall of 1 on a large table (K ≥ 6) is reported as `OK` with `shortfall = 1`.
- Extracted counts between `max` and `ceil(1.5 × max)` are `OK` without the flag.
- Wrapped labels: with coordinates, gap < 1.15 × row height; without coordinates, the next label starts in
  lower case or the first part ends with an arrow, a hyphen, a comma or a joining word.
- Standard errors attached to the row above are not stored (only counted out).

## Local follow-ups

- Validate on ≥ 15 real tables once `table_extractor.py` exists (spec targets: F1 ≥ 95%, 0 false alarms on
  correlation/CFA tables, K within ±15% on ≥ 90% of regression/SEM tables).
- Add the `table_audits` table in `queue_state.db` with the fields above, and wire `judge()` into the worker.
- Keep `include_controls` in the YAML equal to the extraction prompt rule.
