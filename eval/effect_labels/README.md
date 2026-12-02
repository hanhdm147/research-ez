# Effect-type labels (direct / indirect / total)

Answer key for `eval/score_effect_classifier.py`, which scores `core/effect_classifier.py`.

1. Copy `labels_template.json` to `labels.json`.
2. Pick about 30 relationship rows from the loaded papers, with as many mediation papers as possible
   (take `citekey` and `row_no` from the Review tab). Delete the two example entries.
3. For each row write `expected`:
   - `DIRECT`: the quote reports the effect of X on Y controlling for the mediator (c').
   - `INDIRECT`: the effect of X on Y through a mediator (a x b, Sobel, bootstrap of the indirect effect).
   - `TOTAL`: the overall effect of X on Y (c), when the paper reports it as such.
   - `UNSPECIFIED`: the quote and the paper do not say which (e.g. a plain "X increased Y" in a paper without
     a mediator for this pair).
   - `MODERATION`: an interaction term (never counted as X -> Y).
4. Run (the main database is opened read-only):

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
python eval/score_effect_classifier.py eval/effect_labels/labels.json --db research_gap.db
```

Target: accuracy >= 0.90. Every miss is printed with the rule that fired (`reason_code`), so the cue list in
`core/effect_classifier.py` (`CUES`) can be improved; change `CLASSIFIER_VERSION` when it changes.
