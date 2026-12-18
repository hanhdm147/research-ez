# Release gate: is prompt B good enough to replace prompt A?

`eval/release_gate.py` compares two extraction runs on the answer keys and returns **SHIP** or
**REJECT** with a fixed 6-block report. It builds on the reliable harness
(`eval/run_reliable_eval.py`, unchanged) and reads both answer-key formats
(`eval/gold/*.json` and the stratified `eval/answer_keys/*`, see `eval/answer_keys/README.md`).
No AI call: scoring costs 0 API requests, and the same inputs and seed give the same report.

```powershell
cd research-ez   # the repository root
.\.venv\Scripts\Activate.ps1
python eval/schema_validator.py                         # answer keys OK?
python eval/release_gate.py --compare v3 live           # A = snapshot eval/output/v3, B = current DB
python eval/release_gate.py --compare eval/runs/<A>.json live
python eval/release_gate.py --compare v3 v4 --slice appendix_only
python -m pytest tests/test_release_gate.py -q
```

Options: `--seed 42` (default), `--boot 1000`, `--name-min 75` (sim 0.75), `--band 10` (audit band
0.75–0.85), `--max-core-regressions 2`, `--min-grounding 0.90`, `--max-cost-increase 0.20`,
`--p-max 0.05`, `--papers`, `--no-save`. Exit code 0 = SHIP, 1 = REJECT.
Runs are saved in `eval/runs/` (never overwritten), the report in `eval/reports/<time>_gate_A_vs_B.md`.

## Scoring rules

- **Matching**: one-to-one optimal assignment (Hungarian) as in the reliable harness, with the
  threshold at sim 0.75. Matches with 0.75 ≤ sim < 0.85 still count, but are listed in block 6.
- **Forbidden confusions**: a model name that equals (≥ 0.90) or is closer to a term in the
  construct's `forbidden_confusions` than to the construct and its aliases is refused for that row,
  whatever the fuzzy or embedding score. Forbidden terms are compared lexically only, so a generous
  embedding model cannot block a correct name. The existing guards (dis-, non-, lack of, antonyms,
  different actors) still apply.
- **Partial credit** per gold row: pair found, direction, effect type, grounding.
- **Grounding** (stratified keys): the model page must be one of `page_numbers`, and the quote must
  be found on the PDF page by `core/verify.py` (needs `research_gap.db`) or, without page text,
  contain one of the `grounding_anchors`. Old keys: as in the reliable harness.
- **Uncertainty**: 95% bootstrap CI and leave-one-paper-out range for B; paired bootstrap B − A,
  exact McNemar on found / full-credit rows, and McNemar for direction / effect type / grounding on
  rows matched in both runs.

## Gate (SHIP only when all four pass)

| Rule | Requirement |
|---|---|
| 1 | Fuzzy F1 of B > A, **and** (paired bootstrap p < 0.05, or exact McNemar p < 0.05 on full-credit rows, or a clear gain in one paper-type stratum — bootstrap CI above 0 — with no other stratum down by more than 3 F1 points) |
| 2 | At most 2 regressions (A fully right → B not) among CORE_HYPOTHESIS rows |
| 3 | Grounding validity of B ≥ 90%; "not measured" fails (cannot certify) |
| 4 | Mean API calls per paper up by at most 20% (from `run_info.api_calls`; skipped with a note when not recorded) |

Warnings (do not block): LOPO range of B's F1 wider than 15 points (one paper drives the result),
fewer than 30 core gold rows.

## Report blocks

1. Snapshot (labels, prompt version and SHA-256, model, chunker, prediction hash, API calls, seed) and the gate table.
2. Global metrics: fuzzy vs strict F1, recall, precision, partial credit, direction, effect type, grounding; A, B, Δ, CI, LOPO, paired p.
3. Strata: paper type, MAIN / APPENDIX, long-table rows, importance tier (recall A/B, accuracy of B).
4. Error taxonomy A vs B: MISSING_LONG_TABLE_ROW, MISSED_APPENDIX, MEDIATION_MERGED_TO_DIRECT, FLIPPED_DIRECTION, VARIABLE_NAME_DRIFT, BAD_GROUNDING_OR_PAGE, EXTRA_HALLUCINATED_RELATION (+ EFFECT_TYPE_MISMATCH, SWAPPED_X_Y, MISSED_OTHER), and the number of refused forbidden pairs.
5. Row diff: 2×2 (both right / fixed / regression / both wrong) and every regression and fix as `citekey::gold_id` with a diagnosis.
6. Borderline fuzzy audit (0.75–0.85) with a suggested action (add to `accepted_aliases` or `forbidden_confusions`).

## Limits

- `run_info` does not record `api_calls`, `prompt_sha256` or `chunker_version` yet; the report shows
  "not recorded" and rule 4 is skipped until the extraction code writes them (local step).
- Perturbation slices need new extraction runs on the sliced PDFs (API calls); this file only scores them.
- "Right" in the diff and in rule 2 means full credit (found, sign, effect type and grounding when known).
