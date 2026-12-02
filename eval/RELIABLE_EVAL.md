# Reliable evaluation with few answer keys

`eval/run_reliable_eval.py` sits next to `eval/run_eval.py` (which is unchanged). It reads the same
inputs (`eval/gold/*.json`, snapshots in `eval/output/<label>/`, or `live` from `research_gap.db`) and
makes the numbers easier to trust when only 2–4 papers have an answer key.

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
python eval/reliable_keys.py                               # check answer keys + metadata
python eval/run_reliable_eval.py live                      # one run
python eval/run_reliable_eval.py --compare before_2a live  # is the new prompt really better?
python -m pytest tests/test_reliable_eval.py -q
```

## What is measured

| Part | How |
|---|---|
| Matching | Fuzzy names (rapidfuzz) after cleaning with `eval/synonyms.json` (abbreviations, spelling, equivalent phrases, plurals). Guards reject look-alike names with another meaning (negation, antonyms, different actors). Optimal one-to-one assignment (Hungarian algorithm). Optional local embedding layer (`--embed-model`, needs `sentence-transformers`; not installed by default). |
| Partial credit | Per gold row: pair found, sign, effect type (structural role / `effect_type`), grounding (quote on the stated page, via `core/verify.py`). |
| Strict vs fuzzy | Exact-name F1 is always printed next to fuzzy F1, so a loose threshold cannot hide. Matches close to the threshold are listed for a check by eye. |
| Uncertainty | 95% bootstrap CI (rows resampled within each paper, fixed seed) **and** the leave-one-paper-out range. Rows of one paper are correlated, so the CI is optimistic: read both. |
| Strata | By `paper_type`, by section (main / appendix) and by structural role. |
| Error taxonomy | Missed long-table row, missed appendix row, name below threshold, X/Y swapped, wrong sign, mediation as direct, wrong effect type, quote not found, wrong page, extra row. |
| Comparison | Paired bootstrap CI of B − A, exact McNemar test, change per paper type, list of regressions (A right, B wrong) and fixes. |
| History | Every run is saved as a new JSON file in `eval/runs/` (never overwritten): label, prompt version and model from `run_info`, content hash of the predictions and of the answer key, settings, metrics, CI and every row outcome. Reports go to `eval/reports/`. |

## Answer-key format (backward compatible)

All new fields are optional; old keys work unchanged and unknown fields (e.g. `study`,
`conditions`, `sample`, `effect_size`) are kept and ignored.

- Paper level (in the key or in `eval/gold_meta.json`): `paper_type`
  (`survey_sem` / `experiment` / `archival_econometric` / `qualitative` / `other`), `has_appendix`, `table_density`.
- Row level: `effect_type` (`direct` / `indirect` / `total`; default `indirect` for mediation rows),
  `section` (`main` / `appendix`; guessed from "Table B1" or "Appendix" in `evidence`), `table_id`
  (guessed from `evidence`).

## Limits

- Grounding needs the page text in `research_gap.db`; without it, grounding is left out (not counted as 0).
- Pages with fewer than 20 characters are skipped in the grounding check: `core/verify.py` joins two
  empty pages into `" "`, and `rapidfuzz.partial_ratio(quote, " ")` is 100, so any quote would be
  VERIFIED. This also affects the app's own quote check and should be fixed in `core/verify.py`.
- `run_info` has no prompt hash or chunker version yet; the run file stores them when they appear.
- Stress perturbations of the PDFs (cut table pages, appendix only) need new extraction runs (API calls)
  and are not part of this harness.
