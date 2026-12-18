# Stratified answer keys (format 1.0)

One file per benchmark paper: `eval/answer_keys/<citekey>.yaml` (or `.json` with the same
structure). Files in sub-folders (`_examples/`, `drafts/`) are **not** loaded.
The old keys in `eval/gold/<citekey>.json` keep working; when both exist for one citekey,
the stratified key is used. `python eval/stratified_keys.py list` shows which one is used.

```powershell
cd research-ez   # the repository root
.\.venv\Scripts\Activate.ps1
python eval/schema_validator.py                     # check every key here (run before scoring)
python eval/stratified_keys.py convert Kim_2023     # draft from the old key -> drafts/Kim_2023.yaml
python eval/stratified_keys.py list                 # which key is used per citekey
```

Examples with every field: `_examples/MockSurveyA_2024.yaml` (survey_sem) and
`_examples/MockExpA_2025.yaml` (experiment). Page numbers are always **PDF page numbers**.

## The four blocks

| Block | Field | Values | Used for |
|---|---|---|---|
| `paper_metadata` | `citekey`*, `paper_type`*, `has_appendix`*, `table_density`*, `sub_method`, `appendix_start_page`, `include_controls_policy` (default false), `annotator_notes`, `last_verified_at` | `paper_type`: survey_sem / experiment / archival_econometric / qualitative / other; `table_density`: LOW / MEDIUM / HIGH | strata in the report; same control-variable policy as the extraction prompt |
| `construct_aliases` | per canonical name: `accepted_aliases`, `forbidden_confusions` | lists of strings | aliases add to `eval/synonyms.json`; a forbidden term can **never** be matched to that construct (e.g. "distrust in AI" for Algorithmic Trust) |
| `expected_relations` | `gold_id`*, `x_canonical`*, `y_canonical`*, `m_or_mod_canonical`, `relationship_role`, `effect_type`*, `direction`*, `source_section`*, `table_id`, `is_long_table_row`, `page_numbers`*, `grounding_anchors`, `importance_tier`*, `priority`, `design_specific` | `relationship_role`: DIRECT / MAIN_EFFECT / PLANNED_CONTRAST / TOTAL / MEDIATION / MODERATION; `effect_type`: DIRECT / INDIRECT / TOTAL / UNSPECIFIED; `direction`: POSITIVE / NEGATIVE / NON_SIGNIFICANT / NONLINEAR; `source_section`: MAIN / APPENDIX; `importance_tier`: CORE_HYPOTHESIS / ROBUSTNESS_APPENDIX / SECONDARY_PATH; `priority`: core (default) / optional | `gold_id` is the stable key for paired tests and the row diff |
| `perturbation_slices` | `slice_id`, `keep_pages`, `expected_gold_ids` | known ids: long_table_only, appendix_only, noise_padded | score a run made from only those pages (`--slice`) |

`*` = required. `m_or_mod_canonical` is the mediator when the role is MEDIATION (or effect_type
INDIRECT) and the moderator when the role is MODERATION; any other role with a third variable is an error.

### `design_specific` (required for two paper types)

| paper_type | Required | Optional | Why |
|---|---|---|---|
| survey_sem | `hypothesis_label`, `stat_anchor.p_band`; `mediation_triad_group` for indirect / suppression paths | `is_competitive_suppression`, `stat_anchor.beta`, `stat_anchor.ci_excludes_zero` | measure whether indirect paths are kept apart from direct ones |
| experiment | `study_number`, `manipulation_x`, `baseline_condition`, `contrast_type`, `stat_anchor.p_band` | `stat_anchor.f_or_t_value` | keep studies of one PDF apart; the sign depends on the baseline condition |

`contrast_type`: MAIN_EFFECT / INTERACTION_2WAY / INTERACTION_3WAY / PLANNED_CONTRAST / MEDIATION_PROCESS.
`p_band`: lt_0.001 / lt_0.01 / lt_0.05 / lt_0.10 / ns.

## Checks (schema_validator.py)

Errors stop the run before scoring and name the gold_id and field: missing required field, value
outside its list, duplicate `gold_id`, mediation without mediator, moderation without moderator,
a third variable on a direct row, APPENDIX row when `has_appendix` is false, slice ids that are not
in `expected_relations`, alias listed as both accepted and forbidden.
Warnings: beta sign vs direction, p_band vs direction, page before/after `appendix_start_page`
that contradicts `source_section`, construct without a `construct_aliases` entry, no grounding anchors.

## From an old key

`convert` copies every row (names, aliases, role, sign, page, quote → first grounding anchor,
table id, section) and keeps fields the new format has no place for under `legacy_extra`.
Aliases of one construct are merged across rows. What the old key does not have (e.g.
`baseline_condition`, `p_band`) is left as null and listed as TODO; fill it in, run the validator,
then move the file from `drafts/` up into this folder.

YAML is read with PyYAML (installed with langchain-core from requirements.txt). Without PyYAML,
save the same structure as `.json`.
