# Effect-type rules v2 (`config/effect_patterns.yaml`)

Status: core module + rules file + tests + eval script (cloud PR). Builds on PR #10
(`docs/effect_separation.md`); v1 files are not changed. Not yet wired into `APP.py`; see "Local follow-up".

## Why

PR #10 separates direct / indirect / total effects so that suppression and full mediation no longer show
as contradictions. Its quote cues are Python constants and match some phrases too easily: "total sample"
or "a total of 300 participants" look like a total effect, "direct comparison" or "directly measured" look
like a direct effect, "did not mediate" looks like mediation. And when one paper reports two X → Y rows
with opposite signs and no keyword, v1 can only say "suppression candidate".

## Files (all new)

| File | Role |
|---|---|
| `config/effect_patterns.yaml` | All tunable rules: thresholds, false-positive guards, class patterns and weights, mediator extraction, disambiguation confidences, pattern → gap-map signal, reconciliation bonus, gap-map conflict policy. Commented; edit without touching Python. |
| `core/effect_rules.py` | Loads the YAML (`yaml.safe_load`), checks every key and compiles every regex; a typo stops early with `RulesError` naming the key. PyYAML is already installed as a dependency of `langchain-core`. |
| `core/effect_classifier_v2.py` | `classify_rows_v2()` / `labels_for_rows_v2()` (same label keys as v1 + `decision`, `scores`, `guards`, `dual_mention`), `analyze_cells_v2()` (v1 cells + YAML policy), `analyze_db_v2()` (main DB read-only, manual overrides from the sidecar store, triads saved to the store). |
| `eval/compare_effect_classifiers.py` | v1 vs v2 accuracy on Hân's hand labels (`eval/effect_labels/labels.json`), with the rows each version fixes or breaks. |
| `tests/test_effect_classifier_v2.py` | 51 tests on made-up rows (see below). |

## Decision order for one row

| Tier | Step (`decision`) | Rule |
|---|---|---|
| 0 | `MANUAL_OVERRIDE` | The user's label from the Review tab (`effect_store.set_override`) is never changed; confidence 1.0. |
| 1 | quote score | Guards first: `ignore_for_direct` / `ignore_for_total` blank the matched words for that class; negated mediation subtracts 5.0 from INDIRECT. Then each pattern group adds its weight once. A class wins with score ≥ 3.0 and a margin ≥ 1.5. Quote confidence goes from 0.70 (score 3.0) to 0.90 (score ≥ 6.0). |
| 1b | dual mention | Quote names both the direct and the indirect effect (both ≥ 3.0): confidence − 0.25, `needs_review`; the row's own sign is compared with sign(a × b) of the paper's single significant triad (same sign → INDIRECT, opposite → DIRECT); without a triad the extraction role decides (prompt rule 5: a mediation row holds the indirect sign). |
| 2 | `TRIANGLE_GRAPH_INFERENCE` | Exactly two cue-less X → Y rows in one paper + exactly one significant triad X → M (a), M → Y (b): one + and one − row → the row with sign(a × b) is INDIRECT via M, the other DIRECT (0.80); one significant row with sign(a × b) and one ns row → INDIRECT + DIRECT (0.78). Always `needs_review`. Two mediators, a non-significant triad, or a sign that matches neither → no guess. |
| 3 | `COMBINED_AGREEMENT` | Quote and structure agree (e.g. quote says DIRECT and the paper tests a mediator for X → Y; a mediation row whose quote names the indirect effect): + 0.15, cap 0.98. |
| 3 | `STRONG_QUOTE_RULE` | Quote score ≥ 4.0 but the structure disagrees (e.g. "indirect effect" in a paper with no mediator for the pair): quote kept, `needs_review`, reason `quote_vs_structure`. |
| 3 | `QUOTE_RULE` | Weak quote (3.0–4.0) with no conflict: kept; `needs_review` when confidence < 0.75. |
| 3 | `FALLBACK_UNSPECIFIED` | Weak quote in conflict, or nothing decides: UNSPECIFIED (a cue-less row in a mediation paper stays "c or c'", never forced to DIRECT). |

Signs are compared on the raw rows (`functional_form`) before polarity: raw(a) × raw(b) carries the same
pol(X) × pol(Y) factor as raw(c), so the comparison holds.

## Gap-map policy (`analyze_cells_v2`)

v1 cells are re-judged with `gap_map_conflict_policy`; `status_v1` keeps the v1 answer.

1. `TRUE_CONTRADICTION`: + and − in the same group (direct vs direct, total vs total, indirect via the same M)
   with at least `min_papers_each_side_for_true_contradiction` papers on each side. A "contradiction" made
   only of unreviewed "c or c'" rows is moved to `contradictions_unreviewed` and does not count.
2. `SUPPRESSION_MECHANISM`: any competitive triad or suppression candidate
   (`treat_suppression_as_contradiction: false` keeps it apart from contradictions).
3. `MEDIATOR_DIVERGENCE` (kept from v1).
4. `INSUFFICIENT_DATA`: fewer than `min_papers_for_status` (2) papers, or only unreviewed UNSPECIFIED rows.
5. `MIXED`, then `CONSISTENT` (kept from v1).

Each per-paper pattern gets a `gap_map_signal` from the YAML: COMPETITIVE → SUPPRESSION_MECHANISM,
COMPLEMENTARY → CONSISTENT_MEDIATION, INDIRECT_ONLY → FULL_MEDIATION, DIRECT_ONLY → NO_MEDIATION_DIRECT_ONLY,
NO_EFFECT → NO_EFFECT, INCONCLUSIVE → INCONCLUSIVE.

## Differences from the plan Hân received

- `config/db_adapter.yaml` is not built: Research EZ has one fixed schema (`core/db.py`), so a column-mapping
  layer would add code without a use. The read-only main DB + sidecar store of PR #10 already gives "0 schema change".
- Pattern codes stay those of PR #10 (`COMPETITIVE`, `INDIRECT_ONLY`, `NO_EFFECT`; UI strings exist already);
  the plan's names (`COMPETITIVE_SUPPRESSION`, `INDIRECT_ONLY_FULL`) appear as gap-map signals instead.
- Regex fixes in the plan's patterns: `arorian` → `aroian`; `\b` after `=` or `→` never matches, so those
  patterns were rewritten; "do/does/did not mediate", "not mediated through", "no evidence of mediation",
  "lack of" added to the negations; "direct experience", "directly assessed / elicited" added to the guards.
- `controlling for <anything>` is NOT a direct-effect cue (only "controlling for the mediator"): "controlling for
  age and gender" is an ordinary regression and was a false positive (trap test).
- Pattern groups add their weight once per group (not once per regex), so a long quote cannot pile up points.
- Mediator extraction uses rapidfuzz `token_set_ratio` ≥ 80 against the paper's own variable names.
- v2 labels are computed in memory (`analyze_db_v2`); the sidecar store still saves v1 labels, because
  `effect_store.sync()` calls the v1 classifier and existing `core/` files are not changed in cloud PRs.
  Manual overrides from the store ARE read and win (tier 0).

## Completion criteria and results

| Criterion | Result |
|---|---|
| 0 trap quotes labelled DIRECT / INDIRECT / TOTAL (total sample, a total of, in total, direct comparison, directly measured, did not mediate, no significant indirect effect, not mediated by, controlling for age) | 9 / 9 traps stay UNSPECIFIED (`test_trap_quotes_are_never_labelled`) |
| 5 Zhao–Lynch–Chen patterns detected; competitive → SUPPRESSION_MECHANISM; 0 TRUE_CONTRADICTION | Tested (`test_zhao_lynch_chen_five_patterns`) |
| Two cue-less opposite-sign X → Y rows + triad → one INDIRECT + one DIRECT, `needs_review` | Tested, plus sign flip, sig + ns, and 3 "no guess" cases |
| Dual mention lowers confidence below 0.75 and flags review | Tested |
| Reconciliation order (override > agreement > strong quote > triangle > UNSPECIFIED) | One test per step |
| PR #10 scenarios unchanged with a v1-like policy (`min_papers_for_status = 1`) | Same labels and same cell statuses (`test_v1_scenarios_keep_their_status_with_v1_like_policy`) |
| 0 DDL change on the main database | Tested (`test_analyze_db_v2_leaves_main_db_schema_unchanged`) |
| 500 relations < 500 ms | ~30 ms on the Linux cloud container (test limit 1 s); not timed on Windows |
| ≥ 90% accuracy on ~30 real hand-labelled quotes | **Not checked**: needs Hân's `eval/effect_labels/labels.json`; run `eval/compare_effect_classifiers.py`. The 22 made-up trap + clear quotes score 100%, but they were written together with the rules, so they are not an independent measure. |

## Local follow-up (needs `APP.py` / existing `core/` files)

1. `core/effect_store.py`: let `sync()` take a `classifier` argument (default v1) and pass `classify_rows_v2`, so
   v2 labels are stored and shown in the Review tab (two-line change).
2. Gap map: use `analyze_db_v2()` instead of `effect_contradictions.analyze_db()`; show `gap_map_signal` and
   `status` (translate `effstatus_<status>`).
3. Review tab: show `decision`, `reason_code` and the dual-mention flag; rows with `needs_review` first.
4. Add the strings below to the three language dicts.

## New UI strings

Reason codes (`ev_effreason_<code>`; v1 codes keep their strings from `docs/effect_separation.md`):

| Code | 🇬🇧 English | 🇻🇳 Tiếng Việt | 🇹🇼 繁體中文 |
|---|---|---|---|
| `manual_override` | Set by you | Do bạn đặt | 由您設定 |
| `guard_blocked` | "Total" / "direct" here does not mean an effect type (e.g. total sample) | Chữ "total" / "direct" ở đây không chỉ loại tác động (ví dụ total sample) | 此處的 "total" / "direct" 並非效果類型（如 total sample） |
| `negated_mediation` | The quote says there is no mediation | Câu trích nói không có mediation | 引文指出沒有中介效果 |
| `dual_mention` | Quote names both the direct and the indirect effect: check which one this row is | Câu trích nêu cả tác động trực tiếp và gián tiếp: kiểm tra dòng này là loại nào | 引文同時提及直接與間接效果：請確認本列屬於哪一種 |
| `triangle_indirect` | Paper has X → M → Y; this row's sign matches a × b, so it is likely the indirect effect | Bài có X → M → Y; dấu của dòng này trùng a × b nên có thể là tác động gián tiếp | 本文有 X → M → Y；本列符號與 a × b 相同，可能為間接效果 |
| `triangle_direct` | Paper has X → M → Y; this row's sign differs from a × b, so it is likely the direct effect | Bài có X → M → Y; dấu của dòng này khác a × b nên có thể là tác động trực tiếp | 本文有 X → M → Y；本列符號與 a × b 不同，可能為直接效果 |
| `quote_vs_structure` | Quote and paper structure disagree | Câu trích và cấu trúc bài không khớp | 引文與論文結構不一致 |
| `weak_quote` | Weak cue in the quote | Dấu hiệu trong câu trích còn yếu | 引文線索較弱 |

Gap-map signals (`effsignal_<code>`):

| Code | 🇬🇧 English | 🇻🇳 Tiếng Việt | 🇹🇼 繁體中文 |
|---|---|---|---|
| `SUPPRESSION_MECHANISM` | Suppression mechanism | Cơ chế triệt tiêu | 抑制機制 |
| `CONSISTENT_MEDIATION` | Consistent mediation | Mediation nhất quán | 一致的中介效果 |
| `FULL_MEDIATION` | Full mediation | Mediation toàn phần | 完全中介 |
| `NO_MEDIATION_DIRECT_ONLY` | Direct effect only, no mediation | Chỉ có tác động trực tiếp, không có mediation | 僅直接效果，無中介 |
| `NO_EFFECT` | No effect | Không có tác động | 無效果 |
| `INCONCLUSIVE` | Inconclusive | Chưa kết luận được | 無法判定 |
