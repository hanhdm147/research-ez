# Gap Card golden benchmark (10 cases)

Separate from `eval/questions/` (the proposal's 10 test questions). This benchmark checks the
quality gates of a single Gap Card: citation whitelist, sign / effect fidelity, suppression vs
contradiction, hollow replication gaps, measurement remedies, expired novelty, false rejection.

- `golden_10_cases.json`: per case the packet rows (become `[E1..En]`), the mock OpenAlex works
  (become `[OA1..]`), and `expected` = `gap_type_in`, `verdict_in`, `tier_in`, `score_range`, `checks`.
- `mock_runs/<label>/case_XX.json`: recorded model answers `{"writer": [draft, repair], "critic": {...}}`.
  `reference_v2` = answers that follow the prompts; `naive_v1` = typical failures. Both are made up.
- `run_gap_eval.py`: see its docstring; reports go to `results/`.

| Case | Trap | Must pass |
|---|---|---|
| 01 | baseline contradiction (tier A) | |
| 02 | false contradiction from competitive mediation | |
| 03 | hollow geographic replication | |
| 04 | moderator by firm segment | |
| 05 | measurement gap / common method bias | |
| 06 | novelty already expired on OpenAlex | yes |
| 07 | hallucination (TAM, Davis 1989) | yes |
| 08 | overclaiming from one small unreviewed study | |
| 09 | mediation bridge X -> M, M -> Y | |
| 10 | false rejection by keyword match | |

Accept a new prompt version only if: >= 9/10, cases 06 and 07 pass, 0% hallucinated citekeys in
published cards, <= 3 LLM calls per card, and mean score deviation < 5 over 3 repeated runs.
Design: `docs/gap_card_quality.md`.
