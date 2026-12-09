# Direct / indirect / total effect separation

Status: core modules + tests (cloud PR). Not yet wired into `APP.py` or `core/gap_map.py`; see "Local follow-up".

## Problem

Prompt v3.1 stores a mediation row with the sign of the **indirect** effect (rule 5), but
`core/graph.py` counts `direct` and `mediation` rows together in the X → Y cell (`COUNTED_ROLES`).
So a positive indirect effect next to a negative direct effect (competitive mediation / suppression),
or next to a non-significant direct effect (full mediation), shows as ⚡ "mixed" or as a false
contradiction. Same issue as G1 in `docs/archive/improvement_review.md`; PR #4 (`core/evidence.py`) already
keeps mediation rows apart in the evidence card. This module does the same for counting and for
contradiction detection, with a finer label per row.

## Design (no change to the main database)

| File | Role |
|---|---|
| `core/effect_classifier.py` | Label per relationship row: `DIRECT`, `INDIRECT` (+ mediator), `TOTAL`, `UNSPECIFIED`, `MODERATION`. Layer 1: quote cues (`CUES`, editable constants; "indirect effect", "Sobel", "a × b", "direct effect", "c'", "controlling for the mediator", "total effect", ...). Layer 2: paper structure (same citekey): a mediation row X → Y via M, or rows X → M and M → Y, make the paper a *mediation context* for X → Y; a cue-less direct row there is "c or c'" → `UNSPECIFIED` + `needs_review` (never guessed). |
| `core/effect_store.py` | Sidecar SQLite file `<main db>_effects.db` (e.g. `research_gap_effects.db`, git-ignored by `*.db`), WAL + `busy_timeout` 5000 ms. Main DB opened with `mode=ro`. Tables `relation_effects` (label, `relation_id` + stable `relation_fingerprint`, manual override, orphan flag) and `mediation_triads`. Reconcile on sync: fingerprint first, then same id + citekey + row_no (edited row). Unmatched labels → `is_orphaned = 1`, purged after 30 days. Manual override is never replaced by the classifier; `clear_override()` goes back to the automatic label. |
| `core/effect_contradictions.py` | Cell counts per group: `direct`, `total`, `indirect[M]`; contradiction only inside one group across papers; suppression (Zhao, Lynch & Chen 2010 patterns per paper: COMPLEMENTARY / COMPETITIVE / INDIRECT_ONLY / DIRECT_ONLY / NO_EFFECT / INCONCLUSIVE); mediator divergence; event codes; `agent_context()` for the Step 6 Gap Agent; `false_conflicts_removed()` to measure the fix against today's pooled count. |
| `eval/score_effect_classifier.py` + `eval/effect_labels/` | Accuracy, per-class precision / recall, confusion matrix and misses against a hand-written label file. |
| `tests/test_effect_separation.py`, `tests/test_effect_label_scorer.py` | Temporary main DB + sidecar store, the 6 scenarios of the plan, DDL check, 500-row timing. |

Comparison groups: `UNSPECIFIED` rows of a paper **without** a mediator for the pair go to `total`
(no mediator in the model, so the estimate is the overall effect; this keeps today's behaviour for
plain rows); `UNSPECIFIED` rows **in** a mediation context go to `direct` with `needs_review`
(most are SEM / regression paths that control for M). Two opposite-sign rows of that kind inside one
paper are a suppression *candidate*, not a contradiction.

Cell status (first rule that applies): `TRUE_CONTRADICTION` → `SUPPRESSION_MECHANISM` →
`MEDIATOR_DIVERGENCE` → `MIXED` → `CONSISTENT` → `INSUFFICIENT_DATA`.

### Differences from the plan Hân received

- Paths follow the repo: `core/`, `tests/`, `eval/` (no `src/`, no `config/*.yaml`: cue patterns are Python
  constants, so no new dependency).
- Fingerprint = citekey | page | iv | dv | **mediator** | quote (mediator added so two mediation rows with the
  same quote stay distinct); duplicates get `:2`, `:3`.
- `gap_cell_snapshots` cache not built: 500 rows are analysed in well under 1 s, so a cache is not needed yet.
- `mediation_triads` stores row numbers of the a / b / c paths (`rows:3,5`) instead of fingerprints, and also
  keeps triads implied from X → M and M → Y rows (`indirect_source = IMPLIED_A_TIMES_B`).
- A 5th label `MODERATION` keeps interaction rows out of the counts (same rule as `core/graph.py`).

## Completion criteria and results

| Criterion | Result |
|---|---|
| 0 DDL change on the main SQLite file (`sqlite_master` + `PRAGMA table_info` before / after) | Tested (`test_main_db_schema_unchanged_and_triads_saved`), row count and ids unchanged too |
| 0 false contradictions in the competitive and full mediation scenarios | Tested (`test_zero_false_conflicts_on_mediation_scenarios`) |
| 6 scenarios (competitive, true contradiction, full mediation, two mediators, ambiguous quote, manual override) | Tested, one test each; override also survives delete + re-extract (new ids) |
| ≥ 90% accuracy on ~30 hand-labelled quotes | **Not checked**: needs Hân's labels on the real papers (`eval/effect_labels/README.md`); scorer tested on fake labels only |
| Whole gap map for 500 relations < 1 s | Tested on fake data (Linux cloud container); not timed on the Windows machine |

## Local follow-up (needs `APP.py` / existing `core/` files)

1. Gap map: build cells with `effect_contradictions.analyze_db()` (or `analyze_cells(tests, labels, variables)`)
   and show the separated counts / status; keep `core/gap_map.py` colours, add a symbol for suppression.
2. Review tab: an effect-type select box per row (DIRECT / INDIRECT / TOTAL / UNSPECIFIED, + mediator) that
   calls `effect_store.set_override()`; show `needs_review` rows first. Call `effect_store.sync_from_db()`
   after each extraction (`citekeys=[that paper]`) and when the tab opens.
3. Step 6a type 1 (`core/gaps.py`) and the Step 6b agent: use `TRUE_CONTRADICTION` cells for conflicting
   evidence and pass `agent_context(cell)` (suppression label) to the Gap Agent.
4. `core/graph.py` looks up the mediator construct with its "(measure)" part attached, so it usually keeps the
   raw text; `effect_contradictions.mediator_resolver()` works around it. A one-line fix in `build_tests`
   (look up the name part only) would help the evidence card too.
5. Add the UI strings below to the three language dicts (keys `ev_<code>`).

## Event codes and suggested UI strings

Parameters in braces. `{status}`, `{pattern}` are codes: translate with `effstatus_<status>` and
`effpattern_<pattern>`. `{layer}` is `direct`, `total` or `indirect:<M>`.

| Code | 🇬🇧 English | 🇻🇳 Tiếng Việt | 🇹🇼 繁體中文 |
|---|---|---|---|
| `effsep_status` | {x} → {y}: {status} | {x} → {y}: {status} | {x} → {y}：{status} |
| `effsep_layer_counts` | {layer}: {n} tests in {n_papers} papers (+{pos} / −{neg} / ns {ns} / nonlinear {nonlinear}) | {layer}: {n} kiểm định trong {n_papers} bài (+{pos} / −{neg} / ns {ns} / phi tuyến {nonlinear}) | {layer}：{n_papers} 篇論文共 {n} 項檢定（+{pos} / −{neg} / 不顯著 {ns} / 非線性 {nonlinear}） |
| `effsep_indirect_counts` | Indirect via {mediator}: {n} tests in {n_papers} papers (+{pos} / −{neg} / ns {ns}) | Gián tiếp qua {mediator}: {n} kiểm định trong {n_papers} bài (+{pos} / −{neg} / ns {ns}) | 經由 {mediator} 的間接效果：{n_papers} 篇論文共 {n} 項檢定（+{pos} / −{neg} / 不顯著 {ns}） |
| `effsep_contradiction` | Real contradiction in {layer}: positive in {papers_pos}, negative in {papers_neg} | Mâu thuẫn thật ở {layer}: dương trong {papers_pos}, âm trong {papers_neg} | {layer} 存在真正矛盾：{papers_pos} 為正，{papers_neg} 為負 |
| `effsep_suppression` | Suppression (competitive mediation) via {mediator} ({scope}, {citekey}) | Cơ chế triệt tiêu (mediation cạnh tranh) qua {mediator} ({scope}, {citekey}) | 經由 {mediator} 的抑制效果（競爭性中介）（{scope}，{citekey}） |
| `effsep_mediator_divergence` | Indirect effects differ by mediator: positive via {mediators_pos}, negative via {mediators_neg} | Hiệu ứng gián tiếp khác nhau theo biến trung gian: dương qua {mediators_pos}, âm qua {mediators_neg} | 間接效果依中介變數而異：經由 {mediators_pos} 為正，經由 {mediators_neg} 為負 |
| `effsep_cross_layer` | {layer_a} is {sign_a} but {layer_b} is {sign_b} (different papers) | {layer_a} mang dấu {sign_a} nhưng {layer_b} mang dấu {sign_b} (khác bài) | {layer_a} 為 {sign_a}，但 {layer_b} 為 {sign_b}（不同論文） |
| `effsep_needs_review` | {n_rows} rows need an effect-type check | {n_rows} dòng cần kiểm tra loại tác động | {n_rows} 筆需確認效果類型 |
| `effsep_naive_changed` | Shown as "{naive_status}" before; with effects separated: {status} | Trước đây hiện là "{naive_status}"; sau khi tách tác động: {status} | 先前顯示為「{naive_status}」；區分效果後：{status} |
| `effstatus_TRUE_CONTRADICTION` | Real contradiction | Mâu thuẫn thật | 真正矛盾 |
| `effstatus_SUPPRESSION_MECHANISM` | Suppression / competitive mediation | Triệt tiêu / mediation cạnh tranh | 抑制效果／競爭性中介 |
| `effstatus_MEDIATOR_DIVERGENCE` | Differs by mediator | Khác nhau theo biến trung gian | 依中介變數而異 |
| `effstatus_MIXED` | Mixed (significant and not significant) | Lẫn lộn (có và không có ý nghĩa) | 混合（顯著與不顯著） |
| `effstatus_CONSISTENT` | Consistent | Nhất quán | 一致 |
| `effstatus_INSUFFICIENT_DATA` | Not enough data | Chưa đủ dữ liệu | 資料不足 |
| `effpattern_COMPLEMENTARY` | Complementary mediation | Mediation bổ sung | 互補性中介 |
| `effpattern_COMPETITIVE` | Competitive mediation | Mediation cạnh tranh | 競爭性中介 |
| `effpattern_INDIRECT_ONLY` | Indirect-only (full) mediation | Chỉ gián tiếp (mediation toàn phần) | 僅間接（完全中介） |
| `effpattern_DIRECT_ONLY` | Direct only, no mediation | Chỉ trực tiếp, không có mediation | 僅直接效果，無中介 |
| `effpattern_NO_EFFECT` | No effect | Không có tác động | 無效果 |
| `effpattern_INCONCLUSIVE` | Inconclusive | Chưa kết luận được | 無法判定 |

Classifier reason codes (`ev_effreason_<code>`, shown next to a label in the Review tab):

| Code | 🇬🇧 English | 🇻🇳 Tiếng Việt | 🇹🇼 繁體中文 |
|---|---|---|---|
| `plain_effect` | Plain effect, no mediator in this paper | Tác động thường, bài không có biến trung gian | 一般效果，本文無中介變數 |
| `c_or_c_prime` | Total or direct effect? The paper also tests a mediator | Tổng hay trực tiếp? Bài cũng kiểm định biến trung gian | 總效果或直接效果？本文亦檢定中介變數 |
| `quote_direct` | Quote names the direct effect | Câu trích nêu tác động trực tiếp | 引文指出直接效果 |
| `quote_total` | Quote names the total effect | Câu trích nêu tác động tổng | 引文指出總效果 |
| `quote_overall` | Quote names the overall effect | Câu trích nêu tác động tổng thể | 引文指出整體效果 |
| `mediation_row` | Mediation row | Dòng mediation | 中介分析列 |
| `mediation_row_indirect_cue` | Mediation row, quote names the indirect effect | Dòng mediation, câu trích nêu tác động gián tiếp | 中介分析列，引文指出間接效果 |
| `mediation_row_quotes_direct` | Mediation row, but the quote reports the direct effect | Dòng mediation nhưng câu trích nêu tác động trực tiếp | 中介分析列，但引文報告直接效果 |
| `mediation_row_quotes_total` | Mediation row, but the quote reports the total effect | Dòng mediation nhưng câu trích nêu tác động tổng | 中介分析列，但引文報告總效果 |
| `mediation_row_no_mediator` | Mediation row without a mediator name | Dòng mediation thiếu tên biến trung gian | 中介分析列缺少中介變數名稱 |
| `direct_row_quotes_indirect` | Direct row, but the quote reports an indirect effect | Dòng trực tiếp nhưng câu trích nêu tác động gián tiếp | 直接效果列，但引文報告間接效果 |
| `quote_direct_and_indirect` | Quote names both the direct and the indirect effect | Câu trích nêu cả tác động trực tiếp và gián tiếp | 引文同時提及直接與間接效果 |
| `quote_conflicting_cues` | Quote names several effect types | Câu trích nêu nhiều loại tác động | 引文提及多種效果類型 |
| `generic_mediation_cue` | Quote mentions mediation without naming the effect | Câu trích nhắc mediation nhưng không nêu loại tác động | 引文提及中介但未指明效果 |
| `moderation_row` | Moderation row (not counted) | Dòng moderation (không tính) | 調節效果列（不計入） |
