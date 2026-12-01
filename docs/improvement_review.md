# Research EZ – Improvement review

*Review date: 2026-12-01 · code at commit `4af4213` · report only, no code was changed.*
*Scope: extraction accuracy, quote checking, normalization, graph / gap map, user experience, code quality, and the evaluation harness itself.*

## 0. How this review was made

- Read: `Research_Gap_Copilot_Handoff.md`, `Research_Gap_Copilot_Guidebook.md` (sections 4, 8, 9), `CLAUDE.md`, every module in `core/`, `eval/run_eval.py`, the latest harness result (`eval/results/20261114_234851_live_summary.csv`) and the structure of `APP.py`.
- Ran: `python -m pytest tests eval -q` on a fresh clone (Python 3.13, Linux, no `.env`, no database): **37 passed** in 45 s.
- Checked with small scripts: all 8 UI string dicts in `APP.py` have the same keys in the 3 languages (378 keys in total), and every event code sent with `emit()` in `core/` has an `ev_*` translation. Both are fine today, but nothing in the test suite guards them (see C1).
- Not done: no run against the real database, the real PDFs or the real APIs (none of them are in the repository). Statements about the real data come from the handoff.

## 1. How to read the ranking

- **Benefit** (H / M / L): how much the item moves the proposal targets (≥ 80 % top-3 accuracy, ≥ 90 % citation accuracy, 100 % complete Gap Card fields) or the guidebook targets (≥ 90 % relationships correct, ≥ 95 % quotes on the right page, 0 wrong merges).
- **Effort** (S ≤ half a day · M ≈ 1–2 days · L ≥ 3 days), for one Claude thread plus the user's review.
- **Measure**: the metric that should move, using the existing harness (`eval/run_eval.py`: `recall_core`, `precision`, `sign_acc`, quote labels, `unverified_why`, `hyp_quotes`) or the proposal harness being built in a separate thread (top-3 accuracy, citation accuracy, Gap Card completeness). New metrics are marked **(new)**.
- Every item should be done as "measure before → change → measure after", with the result written in the handoff.

## 2. Ranked summary

| Rank | ID | Area | Item | Benefit | Effort |
|---|---|---|---|---|---|
| 1 | E1 | Harness | Let the harness run on any database copy, in CI, and record the model per run | H | S |
| 2 | C1 | Code | Tests that guard the 3-language rule and event translations | H | S |
| 3 | A1 | Extraction | Stop losing rows silently; do not throw away a whole answer for one bad `paper_info` field | H | S |
| 4 | A2 | Extraction | Keep appendices that come after the reference list | H | S |
| 5 | G1 | Graph | Do not count mediation (indirect) effects as direct X → Y evidence | H | S |
| 6 | A3 | Quote check | Flag quotes that sit in the literature review / hypothesis section | H | S–M |
| 7 | G2 | Graph | Fewer "skipped" relationships when only the measure wording differs | M | S |
| 8 | C2 | Code | Pin `requirements.txt`, remove unused packages | M | S |
| 9 | C3 | Code | GitHub Actions: run the 37 tests on every push | M | S |
| 10 | E2 | Harness | Run-to-run stability (extract twice, compare) | M | S |
| 11 | A4 | Quote check | Deterministic quote ↔ row consistency (names and sign words in the quote) | H | M |
| 12 | E3 | Harness | More answer keys (2 → 5 papers), including the papers in today's library | H | M |
| 13 | N1 | Normalization | Answer key + metrics for construct mapping and polarity | H | M |
| 14 | U1 | UX | Pipeline status: show what each paper still needs before it reaches the gap map | H | M |
| 15 | U2 | UX | Keep approvals and edits when a paper is analyzed again | M | M |
| 16 | E4 | Harness | Log the user's review edits as a free, continuous accuracy signal | M | M |
| 17 | A5 | Extraction | Recover complete rows from a cut-off (truncated) JSON answer | M | M |
| 18 | U3 | UX | Review queue sorted by risk | M | S (after A3/A4) |
| 19 | U4 | UX | Gap map readable with 40+ constructs | M | S–M |
| 20 | A6 | Extraction | Better table text from the PDF | M | M |
| 21 | A7 | Extraction | Page numbers given by the model are often wrong | L–M | S |
| 22 | A8 | Extraction | "Pass 2" critic questions from the guidebook, only for flagged rows | M | M–L |
| 23 | C4 | Code | Split `APP.py` (2,603 lines, 168 KB) into i18n + one module per tab | M | L |
| 24 | C5 | Code | Small clean-ups: stale docstrings, unused schema classes, root scripts | L | S |

Ranks 1–10 are all small and can be done in any order; E1 and C1 first, because they make every later change measurable and safe.

## 3. Evaluation harness (do these first)

### E1 · Run the harness on any database, in CI, and record the model · H / S
- **Finding:** `eval/run_eval.py:50` hard-codes `DB_PATH = ROOT / "research_gap.db"`. The harness cannot run on a copy of the database or on a fake database, so it cannot run in CI or in a cloud thread. In the latest summary, `model` and `prompt` are `?` for Kim_2023 and Knight_2026 (they were extracted before `run_info` existed), so those numbers cannot be tied to a model.
- **Proposal:** add `--db PATH` (default unchanged); write `model`, `prompt_version` and the database file name into every summary row; add one small fake database fixture so `eval/test_run_eval.py` can exercise the "live" path.
- **Measure:** the harness runs green in CI on the fixture; every row in `eval/results/*_summary.csv` has a model and a prompt version.

### E2 · Run-to-run stability · M / S
- **Finding:** the guidebook (section 9) asks to "run the extraction twice to see whether the results are stable", but nothing measures it. OpenRouter is sent a `models` fallback list, so two runs can even be answered by different models.
- **Proposal:** a small script that compares two snapshots of the same paper with the existing matcher (`match()` in `run_eval.py`), treating one snapshot as the "gold".
- **Measure (new):** `stability = matched rows / max(rows A, rows B)` and `sign agreement` per paper; report next to `recall_core`. Target: ≥ 0.9 before trusting any single-run improvement smaller than 0.1.

### E3 · More answer keys · H / M
- **Finding:** only 2 answer keys exist (`eval/gold/Kim_2023.json`, `Knight_2026.json`). Kim_2023 is not in today's library (handoff section 3), so the "live" run cannot re-measure it until it is analyzed again. With 2 papers, one changed row moves `recall_core` by 5–10 points.
- **Proposal:** add answer keys for 3 more papers (for example Liu_2025, Wang_2023, Basu_2026, which are already analyzed and reviewed), written in the same format and checked with `eval/check_gold.py`. The user writes or reviews them; keep "core" vs "optional" as now.
- **Measure:** number of gold core rows (today 32); report mean and minimum `recall_core` across papers, not just per paper.

### E4 · Log the user's review edits · M / M
- **Finding:** every edit the user makes in "✅ Review Relationships" is a correction of the AI, but it is only written over the row (`core/review.py` `review_changes`). The signal is lost.
- **Proposal:** a new `review_log` table (relationship id, field, old value, new value, time). No UI change needed.
- **Measure (new):** `edit rate = edited or deleted rows / extracted rows` per prompt version and model; field-level error counts (which column is wrong most often). This becomes a live accuracy number for every paper, not only papers with an answer key.

## 4. Extraction accuracy (`core/extract*.py`, `core/ingest.py`)

### A1 · Stop losing rows silently · H / S
- **Finding:** `parse_chunk()` (`core/extract_common.py:120`) drops every row that fails the Pydantic schema and returns a `dropped` count, but `core/extract.py:96` and `core/extract_openrouter.py:182` never report or store it. A row with `page: "12"` or `functional_form: "positive"` simply disappears. Also, if `paper_info` fails (for example `year` not an integer), the whole answer is rejected and the next model is called (`extract.py`: "answer had no valid paper_info"), so a good set of relationships is thrown away and a free call is spent.
- **Proposal:** (1) `emit(..., "dropped", n=...)` and store `dropped` in `run_info`; (2) before validation, coerce the obvious cases (page as a numeric string, sign synonyms) and keep the rest dropped; (3) if `paper_info` is invalid, keep the relationships and fill `paper_info` from `papers` (title, year are already known from the DOI step).
- **Measure:** `dropped` per run (new, target 0); `recall_core` on the answer-key papers; number of runs that needed a second model.

### A2 · Keep appendices that come after the reference list · H / S
- **Finding:** `drop_references()` (`core/extract_common.py:106`) cuts **everything** from the first "References" heading after page 3. In most journals the appendix comes after the references, but prompt rule 3 asks the model to extract appendix results. The model never sees them.
- **Proposal:** cut only the reference list: stop the cut at the next heading that looks like `Appendix`, `Online Appendix`, `Supplementary`, `Appendix A` etc., and keep the pages from there.
- **Measure:** `recall_core` on papers whose answer key has rows on pages after the reference list (add a `page > references_page` count to the harness, new); input tokens per paper (`input_stats`) to see the cost.

### A3 · Flag quotes from the literature review or the hypothesis section · H / S–M
- **Finding:** the guidebook calls "results of a cited paper taken as this paper's results" the biggest trap. Prompt rules 1 and 7 forbid it, but `core/verify.py` only checks that the quote exists on the page; a word-for-word quote from the literature review is labelled 🟢 VERIFIED. The harness only counts quotes that *look like* hypothesis statements (`hyp_quotes`).
- **Proposal:** deterministic section finder: from the page text, find the first heading that looks like Results / Findings / Analysis / Empirical results; a quote found before it (or inside a heading such as "Literature review", "Hypothesis development") gets a new flag `EARLY_SECTION` stored next to `verify_status`. Shown in the review tab as a warning, not an automatic rejection.
- **Measure:** `precision` on the answer-key papers; new count `early_section_quotes` per run; share of flagged rows the user then deletes or edits (from E4) shows whether the flag is useful.

### A4 · Quote ↔ row consistency check · H / M
- **Finding:** a VERIFIED quote proves the sentence exists, not that it supports the row. A quote about another variable, or a quote saying "not significant" on a row marked `linear_positive`, passes.
- **Proposal:** a pure-Python check in a new module (no LLM): (1) the quote, or the sentence around it on the page, should mention the IV and DV by name or by one of their main words (rapidfuzz `partial_ratio` per name); (2) sign words: "not significant", "no effect", "insignificant", "p > 0.05" vs `not_significant`; "negative", "decrease", "lower" vs `linear_negative`, etc. Disagreement → flag `CHECK_SIGN` / `CHECK_NAMES`.
- **Measure:** `sign_acc` and `precision` on the answer keys; a confusion count of flags vs the harness's `sign_wrong` rows (how many wrong signs the flag catches, how many false alarms).

### A5 · Recover rows from a truncated answer · M / M
- **Finding:** each provider reads the whole paper in one call and returns one JSON object. If the output limit is reached, `json.loads` fails and the whole attempt counts as failed (`extract_openrouter.py:183`, `extract.py:118`), even if 25 complete rows arrived. Long papers with many models (e.g. Knight_2026 has 27 rows) are the most exposed.
- **Proposal:** when parsing fails, cut the text after the last complete `}` inside `tested_relationships`, close the brackets and parse again; mark the run `truncated: true` in `run_info`.
- **Measure (new):** failed runs per 10 analyses; `truncated` runs; `recall_core` of truncated vs full runs.

### A6 · Better table text · M / M
- **Finding:** `core/ingest.py:45` uses `page.get_text("text")`. Regression tables come out as one number per line, and two-column layouts may be read in the wrong order. The harness already shows the effect: `unverified_why = table_numbers` (Kim_2023) and quotes the model "stitched" together.
- **Proposal:** try PyMuPDF's reading-order sort and table finder on the 4 papers in `eval/output/` (both exist in recent PyMuPDF versions, but check the official documentation for the installed version first). Store the improved text in `pages`; keep the PDF page numbers.
- **Measure:** `unverified_why` counts (`table_numbers`, `stitched`); share of VERIFIED + PAGE_FIXED; `recall_core` for gold rows that come only from tables.

### A7 · The model's page numbers are often wrong · L–M / S
- **Finding:** in the 14/11 run, 11 of 27 Knight_2026 rows and 5 of 6 Park_2019 rows were PAGE_FIXED. `verify.py` repairs them, so the final citation is right, but a wrong page forces the whole-paper search, where short quotes can match the wrong place.
- **Proposal:** prompt change only: repeat the marker at the end of each page (`--- End of page N ---`) and remind the model in rule 7 to take the nearest marker *above* the sentence. Bump `PROMPT_VERSION`.
- **Measure (new):** `raw page accuracy = VERIFIED / (VERIFIED + PAGE_FIXED)` per prompt version. Report citation accuracy for the proposal on the *corrected* page, and raw page accuracy separately.

### A8 · "Pass 2" critic questions, only for flagged rows · M / M–L
- **Finding:** guidebook 4.2 step 4 (ask the LLM "is this from the literature review? does the sign match the stars?") is not implemented. Asking for every row would spend the free daily quota.
- **Proposal:** after A3/A4, send only flagged rows, in one `ask_json()` batch per paper, with the page text around the quote. The answer is a suggestion shown in the review tab; it never changes a row by itself.
- **Measure:** `precision` and `sign_acc` with and without pass 2; LLM calls per paper (cost).

## 5. Quote check thresholds (`core/verify.py`)

Covered by A3, A4 and A7. One more note: `THRESHOLD = 85` with `partial_ratio` and `MIN_QUOTE_LEN = 20` (lines 19–20) can label a short, generic quote ("the coefficient is positive and significant") VERIFIED on the wrong page. Before changing the thresholds, add the harness count of VERIFIED quotes shorter than 60 characters (new) and check them by hand on the answer-key papers; change the numbers only if errors show up.

## 6. Normalization and graph (`core/normalize.py`, `core/graph.py`, `core/gap_map.py`)

### G1 · Mediation effects counted as direct X → Y evidence · H / S
- **Finding:** `COUNTED_ROLES = ("direct", "mediation")` (`core/graph.py:33`). A mediation row reports the sign of the **indirect** effect X → M → Y, but it is counted in the X → Y cell like a direct test. A positive indirect effect next to a non-significant direct effect is normal in full mediation, yet the cell turns ⚡ "mixed" and would become a false "conflicting evidence" gap (type 1) in Step 6a.
- **Proposal:** count only `direct` in the X → Y cell; keep mediation tests on the edge as `mediators tested` (like moderators today), or as their own layer. Step 6a's type-1 finder should only look at direct tests.
- **Measure:** number of ⚡ cells before / after on the real data; in the proposal harness, citation accuracy and top-3 accuracy on questions about conflicting evidence.

### G2 · Relationships skipped when only the measure wording differs · M / S
- **Finding:** for a plain IV/DV, `_construct()` looks up the exact `(name, measure)` key (`core/graph.py:89–90`); the "same name, one construct" fallback is only used for interaction parts and moderators. A variable whose measure was edited slightly in review, or written differently by a second run, makes its relationship "skipped" until the user confirms it again.
- **Proposal:** use the same fallback for IV and DV (accept the name when all its confirmed variables share one construct and polarity), and keep listing the row in "skipped" when the fallback is ambiguous.
- **Measure:** the `skipped` number already shown in the gap-map summary (`gm_summary`); new harness-free metric `graph coverage = tests / approved relationships`.

### N1 · Answer key and metrics for normalization · H / M
- **Finding:** the guidebook target "0 wrong merges of ROA / Tobin's Q" has no measurement. Polarity is suggested by the AI and multiplies every sign in the graph (`sign = raw × pol_x × pol_y`), so one wrong polarity silently flips a whole cell.
- **Proposal:** `eval/gold/normalization.json`: for the variables of the answer-key papers, the expected construct (or group of acceptable constructs) and polarity. A small script compares it with the `variables` table (suggested and confirmed).
- **Measure (new):** construct agreement, wrong merges (two gold-different constructs given the same name), polarity accuracy; and the number of graph cells whose status changes when the gold polarity is used.

## 7. User experience (`APP.py`)

### U1 · Show what each paper still needs · H / M
- **Finding:** only `approved = 1` relationships with `confirmed` variables reach the graph. The user sees the effect (a "skipped" count in the gap-map tab) but not the cause, and has to move across 4 tabs (Analyze → Review → Normalize → Graph) to find it. Today 20 variables are still "suggested" and no families exist (handoff section 3).
- **Proposal:** one status table in "📑 Manage Papers" (or at the top of the graph tab): per paper, analyzed? · rows approved / total · variables confirmed / total · rows in the graph. Each cell links to the tab that fixes it. Texts in the 3 languages.
- **Measure:** `graph coverage` (G2); in the user test from guidebook section 9, time from "PDF uploaded" to "first gap map" and the number of questions the tester asks.

### U2 · Keep approvals when a paper is analyzed again · M / M
- **Finding:** `_replace_relationships()` (`core/db.py`) deletes all rows of the paper before inserting the new ones. A re-analysis after a prompt improvement wipes every approval and every manual fix (there is a confirmation pop-up, but no way to keep work). This makes users avoid re-running papers after the prompt improves.
- **Proposal:** match the new rows to the old ones with the harness matcher (`match()` in `run_eval.py`, moved to a shared module); keep `approved` for rows that match with the same sign; show "N kept, M new, K removed" before saving.
- **Measure (new):** rows that need review again after a re-analysis; `edit rate` (E4) stays comparable across prompt versions.

### U3 · Review queue sorted by risk · M / S (after A3/A4)
- **Finding:** the review tab filters by all / unverified / unapproved. Rows that are VERIFIED but suspicious are mixed with the safe ones.
- **Proposal:** a "needs attention first" order: UNVERIFIED, then rows flagged by A3/A4, then PAGE_FIXED, then the rest. "Approve all matched rows" only for unflagged VERIFIED rows.
- **Measure:** review time per paper (user test); share of edits found in the first screen of rows.

### U4 · Gap map readable with 40+ constructs · M / S–M
- **Finding:** with 44 constructs and no families yet, the X × Y grid is mostly empty cells, and every empty cell is labelled "possible gap", which hides the useful ones.
- **Proposal:** default to the family level once families exist; otherwise a "top N most tested constructs" control; and once Step 6a exists, highlight only cells returned by a gap finder instead of every empty cell.
- **Measure:** number of cells shown vs number of candidate gaps; top-3 accuracy on the 10 proposal questions with the map as the entry point.

## 8. Code quality

### C1 · Guard the 3-language rule and event translations · H / S
- **Finding:** rule 6 (every UI text in 3 languages) and the `emit` → `ev_*` convention are only checked by hand. They hold today (checked for this review), but a missing key shows a raw key or falls back to `"code: {params}"` (`APP.py` `event_line`).
- **Proposal:** one new test file that parses `APP.py` with `ast` (no Streamlit run): same keys in the 3 languages for `LANGUAGES` and every `*_TEXT` dict; every code passed to `emit(...)` / `on_status(...)` in `core/` has an `ev_` key; every `{placeholder}` appears in all 3 translations of a key.
- **Measure:** the test exists and runs in < 1 s; number of language bugs found later (target 0).

### C2 · Pin `requirements.txt`, remove unused packages · M / S
- **Finding:** no version is pinned, so a new Streamlit release can break `st.tabs(key=..., on_change=...)` or AppTest behaviour without any code change. `pyvis`, `bibtexparser`, `rispy`, `langchain-google-genai` and `langchain-openai` are not imported anywhere; `graphviz` is not used yet (Step 6d will need it); `langgraph` is only used by `smoke_test_langgraph.py`.
- **Proposal:** pin the versions that work on the Windows `.venv` today (`pip freeze` there), remove unused packages, keep `graphviz` and `langgraph` for Step 6.
- **Measure:** a fresh install + `pytest` passes on the Windows machine and in CI with the same versions.

### C3 · Run the tests on every push · M / S
- **Finding:** the 37 tests need no API, no `.env` and no real database, and pass on Linux in 45 s, but they are only run by hand.
- **Proposal:** a GitHub Actions workflow running `python -m pytest tests eval -q` and `python smoke_test_langgraph.py` on push and pull request (Windows runner, to match the real machine).
- **Measure:** every pull request shows a green or red check.

### C4 · Split `APP.py` · M / L
- **Finding:** `APP.py` has 2,603 lines (168 KB). Lines 79–1060 (about 1,000 lines, 40 %) are the UI string dicts; the 7 tabs are top-level `with tab:` blocks that share globals (`text`, `BUSY`, session keys), so a change in one tab needs the whole file in context and every test reruns the whole app.
- **Proposal, in two safe steps:** (1) move the string dicts unchanged into `ui/i18n.py` (APP.py imports them; C1's test points to the new file); (2) later, move each tab into `ui/tab_<name>.py` with one `render(text, busy)` function, one tab per pull request, with the existing AppTest tests as the safety net. Do this after Step 6b, so the new chat tab is written as a module from the start.
- **Measure:** all AppTest tests still pass after each move; `APP.py` line count; diff size of later UI changes.

### C5 · Small clean-ups · L / S
- `core/extract_common.py:4` still says it is used by `core/extract_mistral.py`; `core/schema.py:1` says "force Gemini" (both providers use it).
- `NormalizedVariable` and `NormalizationList` (`core/schema.py:72–80`) are not used anywhere (Step 3 v1 leftovers).
- `check_relationships.py`, `check_verify.py`, `smoke_test_langgraph.py` could move to `scripts/` (update the commands in `CLAUDE.md` and the handoff).
- `eval/test_step2a.py` imports `TestedRelationship`, and pytest warns that it tries to collect it as a test class; import it under another name (`from core.schema import TestedRelationship as Rel`).

## 9. Suggested order with the Step 6 queue

1. **Before or next to Step 6a:** E1, C1, G1, A1, A2 (all S). G1 matters most for 6a, because it changes what "conflicting evidence" means.
2. **With Step 6b:** C2, C3, E2, G2, A3.
3. **Before the final evaluation (10 questions + Vector RAG):** E3, N1, A4, U1, E4.
4. **If time allows:** U2, A5, U3, U4, A6, A7, A8, C4, C5.

## 10. Limits of this review

- No run with the real database, PDFs or APIs; numbers about the real data are from the handoff (01/12) and the 14/11 harness run.
- Effort estimates assume the current test style (temporary database, fake data) and one small step per thread.
- PyMuPDF features named in A6 must be checked in the official documentation for the installed version before use.
