# Gap Card quality v2: evidence packet, citation gate, rubric, golden benchmark

*Added 02/12/2026 (cloud thread, part 3 of the upgrade plan). New files only: APP.py and the
existing `core/` files are unchanged. Wiring into the Step 6b agent graph is a local follow-up.*

## 1. Why

The Gap Agent must (a) never cite a paper that is not in the library, (b) never flip a sign or
fold an indirect effect into a direct one, and (c) separate valuable theoretical gaps from hollow
ones ("not yet studied in country X"). The design moves from "the LLM reasons freely over raw text"
to **closed-world Evidence Packet + hard Python gate + adversarial OpenAlex Critic + deterministic
rubric**. The LLM only writes text; every number that decides the rank is computed or capped by
Python.

## 2. Pipeline (at most 3 LLM calls per card)

```
gap candidate (core/gaps.py) or gap-map cell (core/effect_contradictions.py)
  -> Tier 0  core/evidence_packer.py   Evidence Packet: [E1..En], ALLOWED_CITEKEYS, mediation triads, flags
  -> Tier 1  Writer   (prompts/gap_writer_v2.yaml)       fields 1-6, field 7 = null          LLM call 1
  -> Tier 2  core/citation_gate.py  pre-critic CG-01..CG-06
             violations of CG-01..05 -> ONE repair (repair_prompt_template)                 LLM call 2 (only if needed)
             CG-01/02/03/04 still broken -> AUTO_FAIL: 0 points, tier C, stop (no OpenAlex, no Critic)
  -> Tier 3  Critic Stage A: 2-3 OpenAlex queries (Python fallback by default, 0 calls)
             OpenAlex works -> pack_openalex() -> [OA1..OA8] (+ abstract_status OK / MISSING)
             Critic Stage B (prompts/openalex_critic_v2.yaml): verdict + novelty_25,
             theoretical_20, actionability_15 only                                           LLM call 3
  -> post-critic gate: unknown [OA#] dropped, invented citations flagged, Python-only rubric
     keys removed, ALREADY_SOLVED from title only -> UNVERIFIED_MISSING_ABSTRACT
  -> core/gap_rubric.py: grounding_25 + evidence_strength_15 (Python), CG-06 / CG-07 caps, total, tier
```

Entry point: `core.gap_prompts.run_gap_card(packet, call_llm, search_openalex=None, oa_works=None,
lang="en")`. `call_llm` and `search_openalex` are injected, so tests and the benchmark need no
network. `make_llm_caller()` wraps `core.llm.ask_json` (OpenRouter `:free` -> Gemini; models from
the sidebar / `.env`, nothing hard-coded). **Not tested with real APIs yet.**

## 3. Files

| File | Role |
|---|---|
| `core/gap_card_schema.py` | 7-field JSON contract (enums), `shape_problems()`, `parse_json_text()` (strips fences), `to_export_card()` -> Guidebook 8.2 card for `core/md_export.py` and `eval/score_questions.py` |
| `core/evidence_packer.py` | `packet_from_rows / packet_from_gap / packet_from_cell`, `derive_triads()` (competitive suppression), `pack_openalex()`, `fallback_queries()` |
| `core/citation_gate.py` | `pre_critic()`, `needs_repair()`, `is_auto_fail()`, `repair_feedback()`, `post_critic()` |
| `core/gap_rubric.py` | `score_card()`, `rank_cards()` |
| `core/gap_prompts.py` | loads both YAML files + SHA-256 `prompt_hash`, renders prompts, runs the pipeline with the call budget |
| `prompts/gap_writer_v2.yaml`, `prompts/openalex_critic_v2.yaml` | Hân's prompt text (English instructions, prose language via `{output_language}`) |
| `eval/gap_benchmark/golden_10_cases.json` | 10 fixed cases: packet rows + mock OpenAlex + expected answer |
| `eval/gap_benchmark/mock_runs/reference_v2/`, `naive_v1/` | recorded model answers (made up) for replay and A/B |
| `eval/gap_benchmark/run_gap_eval.py` | runner: replay, `--compare`, `--consistency`, `--live` |
| `tests/test_gap_card_quality.py` | 28 tests |

PyYAML is needed to read the prompts; it is installed with `langchain-core` (already in
`requirements.txt`), so no new dependency.

## 4. Gate rules (pure Python, 0 API calls)

| Rule | When | Check | On violation |
|---|---|---|---|
| CG-01 | pre + post | citation patterns (`Author_YYYY`, `(Author, YYYY)`, `Author et al. (YYYY)`, `grounded_evidence.citekeys`) must be in ALLOWED_CITEKEYS; `[E#]` must exist; no `[OA#]` in fields 1-6; field 7 may only use `[OA#]` of the packet (or their author-year) | one repair, then AUTO_FAIL |
| CG-02 | pre | every claim has >= 1 `[E#]`; its citekeys equal exactly the papers of those `[E#]` | one repair, then AUTO_FAIL |
| CG-03 | pre | direction and effect type equal the `[E#]` (different directions -> `MIXED_BY_CONTEXT`); no INDIRECT as DIRECT, no TOTAL/DIRECT swap; one claim = one effect type and one X -> Y path | one repair, then AUTO_FAIL |
| CG-04 | pre | packet has COMPETITIVE_SUPPRESSION but gap_type is TRUE_CONTRADICTION | one repair, then AUTO_FAIL |
| CG-05 | pre | x / y are packet constructs; title and each hypothesis name >= 2 target constructs; banned cliches only with named constructs + scope boundary | one repair, then -4 actionability |
| CG-06 | pre | MEASUREMENT_GAP on an all cross-sectional self-report packet and the design repeats it (EN / VI / zh-TW cue words, negations allowed) | -5 actionability, cap 10 |
| CG-07 | post | caps below | applied by the rubric |

Design choices made here (not in the plan text, please check):
- persisting CG-04 is an AUTO_FAIL (a contradiction label on a suppression pattern is a sign error);
- the gate also flags schema problems (missing fields, bad enums) for the single repair; if they
  remain, -3 actionability;
- a locked tier also caps `total_score` (C -> 64, B -> 79) so total and tier never disagree;
- a single-source packet can be at most tier B; a pure-replication gap that OpenAlex partly
  covers is tier C (CG-07.5, needed for golden case 3).

## 5. Rubric (100 points)

| Pillar | Points | Scored by | Caps / penalties |
|---|---|---|---|
| grounding_25 | 25 | Python | 0 on AUTO_FAIL; -5 if < 50% of packet papers cited; -5 if the packet has + and - on the target pair but only one side is cited |
| novelty_25 | 25 | Critic, clamped to the verdict band (CONFIRMED 20-25, PARTIAL 12-19, UNVERIFIED 10-15, SOLVED 0-5) | CG-07.4: <= 15 if OpenAlex returned works but none was checked; band minimum if refinement advice is missing |
| theoretical_20 | 20 | Critic | CG-07.3: <= 8 for pure context replication (writer flag OR critic override) |
| actionability_15 | 15 | Critic | CG-06 -5 (cap 10), CG-05 -4, schema -3 |
| evidence_strength_15 | 15 | Python: papers (1->5, 2->8, 3->10, 4+->12), +2 for >= 2 countries, +1 if all reviewed, -2 marginal p / N < 50 | CG-07.1: <= 6 and PRELIMINARY_SINGLE_SOURCE for one paper |

Tiers: A >= 80, B 65-79, C < 65; ALREADY_SOLVED and AUTO_FAIL are always C and are shown at the
end of the list, never dropped (`rank_cards`).

## 6. Golden benchmark

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
python eval/gap_benchmark/run_gap_eval.py --outputs reference_v2
python eval/gap_benchmark/run_gap_eval.py --compare reference_v2 naive_v1
python eval/gap_benchmark/run_gap_eval.py --live --lang vi --save live_v2_vi     # real models, ~3 calls x 10 cases
python eval/gap_benchmark/run_gap_eval.py --consistency live_v2_vi live_v2_vi_2 live_v2_vi_3
```

Acceptance (in the golden file): >= 9/10 cases, cases 06 and 07 always, 0% citekeys outside
ALLOWED_CITEKEYS in published cards, <= 3 LLM calls per card, mean score deviation < 5 over 3 runs
at temperature <= 0.2. Every run stores the SHA-256 of both prompt files for A/B comparison.

Results on the recorded answers (02/12): `reference_v2` 10/10 (accepted); `naive_v1` 4/10
(case 02 contradiction label kept -> AUTO_FAIL, 03 hidden replication -> tier A, 05 repeats the
cross-sectional survey -> CG-06, 06 critic misses the 2025 paper, 07 Davis_1989 kept -> AUTO_FAIL,
10 false rejection). These answer sets are made up to test the scoring; they say nothing yet about
how real free models behave: that needs the `--live` run.

## 7. Local follow-up (Hân's machine)

1. Step 6b agent graph: build the packet with `packet_from_gap(gap, labels_by_row(store), paper_info)`
   or `packet_from_cell(analyze_db(...)[(x, y)], paper_info)`, call `run_gap_card(...,
   make_llm_caller(models...), search_openalex=...)`, show `rubric.tier` / `total_score`, then
   `interrupt()` for approval as now. Save `to_export_card(card, packet)` so Markdown export and
   the 10-question scorer keep working.
2. `search_openalex`: wrap `core.discovery.search_keywords` (from 2021, OpenAlex key from `.env`).
3. Run `--live` once per output language and record the results in the Handoff.
4. Add the UI strings below to APP.py (3 languages).

### UI strings (keys for APP.py)

| Key | 🇻🇳 Tiếng Việt | 🇬🇧 English | 🇹🇼 繁體中文 |
|---|---|---|---|
| `gc_tier_A` | Hạng A – sẵn sàng thành đề cương | Tier A – ready for a proposal | A 級 – 可轉為研究計畫 |
| `gc_tier_B` | Hạng B – cần thu hẹp hoặc thêm bài | Tier B – needs a narrower angle or more papers | B 級 – 需聚焦或補充文獻 |
| `gc_tier_C` | Hạng C – tham khảo / trùng ý tưởng | Tier C – reference only / idea already taken | C 級 – 僅供參考／已有研究 |
| `gc_score` | Điểm: {total}/100 | Score: {total}/100 | 分數：{total}/100 |
| `gc_auto_fail` | Bị chặn: trích dẫn hoặc dấu tác động sai sau 1 lần sửa | Blocked: wrong citation or effect sign after one repair | 已阻擋：修正一次後引用或效果方向仍錯誤 |
| `gc_verdict_CONFIRMED_NOVEL` | Mới – chưa thấy bài giải quyết | Novel – no paper solves it yet | 新穎 – 尚無研究解決 |
| `gc_verdict_PARTIALLY_ADDRESSED` | Đã có bài gần – cần xoay hướng | Partly addressed – pivot needed | 部分已研究 – 需調整切入點 |
| `gc_verdict_ALREADY_SOLVED` | Đã có bài giải quyết | Already solved | 已有研究解決 |
| `gc_verdict_UNVERIFIED_MISSING_ABSTRACT` | Chỉ đối chiếu theo tiêu đề – cần kiểm tra thủ công | Title-only check – verify by hand | 僅比對標題 – 需人工確認 |
| `gc_flag_preliminary` | Bằng chứng sơ khởi (1 bài) | Preliminary evidence (one paper) | 初步證據（單一文獻） |
| `gc_type_TRUE_CONTRADICTION` | Mâu thuẫn thật | True contradiction | 真實矛盾 |
| `gc_type_SUPPRESSION_MECHANISM` | Cơ chế triệt tiêu | Suppression mechanism | 抑制機制 |
| `gc_type_CONTEXT_BOUNDARY` | Điều kiện biên bối cảnh | Context boundary | 情境邊界 |
| `gc_type_MEASUREMENT_GAP` | Khoảng trống đo lường | Measurement gap | 測量缺口 |
| `gc_type_MODERATOR_GAP` | Khoảng trống biến điều tiết | Moderator gap | 調節變數缺口 |
| `gc_type_MEDIATION_BRIDGE` | Cầu nối trung gian | Mediation bridge | 中介橋接 |
| `gc_type_AUTHOR_STATED_GAP` | Tác giả tự nêu | Author-stated gap | 作者自述缺口 |
| `gc_rule_CG-01` | Trích dẫn ngoài danh sách cho phép | Citation outside the allowed list | 引用不在允許清單內 |
| `gc_rule_CG-02` | Mã bằng chứng không khớp bài báo | Evidence id does not match the paper | 證據編號與文獻不符 |
| `gc_rule_CG-03` | Sai dấu hoặc sai loại hiệu ứng | Wrong sign or effect type | 效果方向或類型錯誤 |
| `gc_rule_CG-04` | Gọi cơ chế triệt tiêu là mâu thuẫn | Suppression labelled as contradiction | 將抑制效果誤標為矛盾 |
| `gc_rule_CG-05` | Chung chung, thiếu tên construct | Vague, constructs not named | 過於籠統，未點名構念 |
| `gc_rule_CG-06` | Thiết kế lặp lại hạn chế cũ (−5) | Design repeats the old limitation (−5) | 設計重複既有限制（−5） |
| `gc_rule_CG-07` | Áp trần điểm tự động | Automatic score cap | 自動分數上限 |

## 8. Limits

- Not tested with real LLMs or the real OpenAlex API (no `.env` in the cloud); `make_llm_caller`
  passes a loose Pydantic model to `ask_json`, which Gemini's `response_schema` may reject: check
  on the first live run.
- Citation detection is regex-based: unusual formats (numeric `[12]`, "Davis 1989" without
  brackets) are not caught. Numeric claims are not checked against the packet.
- `method_design` is guessed from `paper_info.main_method` (missing -> UNKNOWN, then CG-06 does not fire).
- In the real database every graph row is approved; "reviewed" in the packet therefore means a
  trusted quote (VERIFIED / PAGE_FIXED).
- SUPPRESSION_MECHANISM maps to legacy type 1 and MODERATOR_GAP / MEDIATION_BRIDGE to type 2 for
  `eval/score_questions.py`; adjust the answer key if Hân prefers other numbers.
