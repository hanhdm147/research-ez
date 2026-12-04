# Research EZ (Research Gap Copilot) – Project Handoff

*Updated: 03/12/2026 night (feedback batches A / B: prompt v5.1, exception-only review, small-library gaps, four screens, model studio; section 2c) · rewritten from the code of 17/11 and the real data in `research_gap.db`*
*Read together with: `Research_Gap_Copilot_Guidebook.md` (v0.2, overall design) and `Research_Gap_Copilot_Proposal-Huynh_Dang_Minh_Han.pptx` (AIoT course proposal, with the committed targets).*
*Order of trust when they disagree: **code > handoff > guidebook > proposal**.*

---

## 1. Summary

A Streamlit web app that runs locally on Windows (`C:\Users\hanhd\research-gap-copilot`, with `.venv`, Python 3.14, Streamlit 1.67). It helps PhD students do a literature review and find research gaps. Project name: **Research EZ** (earlier names: Research Gap Copilot, Research IZ; the folder keeps the name `research-gap-copilot`).

Main flow: find papers (OpenAlex) → upload PDFs (a DOI is required) → AI extracts the "tested relationships" X → Y (**prompt v3.1**) → automatic quote check (rapidfuzz) → the user **reviews** → **variable normalization** into standard constructs (with polarity and construct families) → **knowledge graph** (NetworkX) + **gap map** (Plotly) → **gap-finding chat agent** (step 6b) with a novelty check (6c) → **research model** (6d).

**Progress:** Steps 0–5 and 6a–6d (gap finders, agent + 💬 Chat for Gaps tab, critic, research model) are in the code and have tests; step 6 has only run with fake LLMs so far. Cloud PRs #2–#18 (02/12) added many back-end modules (section 2b); **most of them are not wired into `APP.py` yet**. AP1 (prompt v4.1 for experimental papers) is done in part. **Not built yet:** the run file of 6b-3 (real-LLM answers to the 10 test questions), the "Time Machine" evaluation, README polish and the demo video. Check on 02/12 (night, after the unified interface): `python -m pytest tests eval -q` → **581 passed**; 03/12 after the PDF quote marking: **587 passed**; after feedback batches 1 + 2 (prompt v5, theory gaps, model builder): **621 passed**; after batches A / B: **641 passed**.

**Pilot topic:** algorithm aversion / human-algorithm collaboration.

**Check on 01/12 (on a copy of the code, Python 3.13, Linux):** `python -m pytest tests eval -q` → **37 passed**; `python smoke_test_langgraph.py` → OK (interrupt, reject loop, resume, checkpointer).

**Check on 01/12 (Windows machine, Python 3.14, real folder):** `python -m pytest tests eval -q` -> **37 passed**, with `.env` and `research_gap.db` unchanged (same hash). Before the fix, `test_families.py::test_ai_jobs` failed because `APP.py` loads the real `.env` with `override=True`, so the real keys replaced the fake ones. `smoke_test_langgraph.py` re-run on Windows on 01/12: OK. After 6a–6d: **186 passed** (same command).

**Check on 02/12 (Windows, after PRs #4–#18 and AP1):** **563 passed**. Two cloud tests written on Linux failed on Windows and were fixed (tests only): `test_queue_state_machine.py` used PID 1 as an "alive" process (it does not exist on Windows; now the parent process), and `test_release_gate.py` read the CLI output as UTF-8 while the Windows console writes cp1252 (now `PYTHONIOENCODING=utf-8` for the subprocess). Earlier the same day `test_lit_export.py` / `test_md_export.py` were adapted to the AP1 columns and the step-6 tables.

**Test safety net:** `tests/conftest.py` (pytest only) removes keys/models from the environment, replaces `load_dotenv` / `set_key` / `unset_key` with no-ops, blocks every connection outside localhost (8 attempts with fake keys are blocked and listed at the end of the run), and makes a test fail when a `check()` fails (before, `check()` only printed FAIL). Running a file directly (`python tests/test_x.py`) or only `pytest eval` does **not** use it: run `python -m pytest tests eval -q`.

**GitHub:** private repository `hanhdm147/research-ez` (first commit `681d756`, 01/12/2026). `.gitignore` keeps `.env`, `.venv`, `*.db`, `data/papers/` and `*.bak*` out of the repository.

---

## 2. File structure (from the current code)

```
research-gap-copilot/
├── APP.py                    # Streamlit: 7 tabs + sidebar, 3 languages (VN/EN/TW)
├── .env                      # OPENROUTER_API_KEY, OPENROUTER_MODELS, GEMINI_API_KEY (or GOOGLE_API_KEY),
│                             # GEMINI_USE_VERTEX, GEMINI_MODEL, GEMINI_FALLBACK_MODEL, OPENALEX_API_KEY,
│                             # PAPER_SOURCE_DIRS (written by the app). NEVER copy this file's content anywhere.
├── .env.example              # variable names only, no values
├── .gitignore
├── requirements.txt
├── research_gap.db           # SQLite (+ copies research_gap.db.bak_*)
├── smoke_test_langgraph.py   # tests LangGraph interrupt/resume/checkpointer, no API needed
├── check_relationships.py    # prints the number of relationships per paper
├── check_verify.py           # prints the quote-check labels
├── Research_Gap_Copilot_Handoff.md / _Guidebook.md / _Proposal-...pptx / New_Chat_Prompt.md
├── data/papers/<ID>.pdf      # copies of the PDFs
├── data/run_times.json       # last analysis time per paper (for the timer)
├── eval/
│   ├── run_eval.py           # harness: compares extraction with the answer keys
│   ├── check_gold.py         # checks the answer-key files
│   ├── snapshot.py           # python eval/snapshot.py <label> → eval/output/<label>/<citekey>.json
│   ├── show_run_info.py
│   ├── gold/                 # Kim_2023.json, Knight_2026.json (+ *_review.csv)
│   ├── output/               # v1_baseline, before_v3, v3, before_2a
│   ├── results/              # <time>_<label>_summary.csv / _matches.csv
│   └── test_run_eval.py, test_step2a.py
├── tests/                    # conftest (blocks .env + network), test_edit_delete, test_families, test_graph, test_normalize,
│                             # test_openalex, test_review_tab, test_upload_doi
└── core/
    ├── db.py                 # all SQLite tables; init_db adds missing columns/tables
    ├── ingest.py             # PyMuPDF reads each page → pages
    ├── paper_id.py           # detects author/year/journal/DOI, makes the ID
    ├── local_files.py        # Windows file picker, open folder
    ├── schema.py             # Pydantic: PaperInfo, TestedRelationship, ConstructSuggestionList, FamilySuggestionList…
    ├── extract_common.py     # PROMPT v3.1 (PROMPT_VERSION), build_prompt, drop_references, parse_chunk, dedupe, emit
    ├── extract_openrouter.py # OpenRouter (main): SSE streaming, sends ":free" models only
    ├── openrouter_models.py  # checks the key, free calls left, lists :free models (context ≥100K)
    ├── extract.py            # chain OpenRouter → Gemini (main → fallback), streaming
    ├── gemini_client.py      # Gemini client (Developer API / Vertex), is_daily_quota()
    ├── gemini_models.py      # lists Gemini models
    ├── llm.py                # ask_json(): one short JSON question, OpenRouter :free → Gemini, checked with Pydantic
    ├── verify.py             # quote check: VERIFIED / PAGE_FIXED / UNVERIFIED
    ├── review.py             # review-tab helpers: find edited cells, mark the quote on the page
    ├── normalize.py          # Step 3 v2: variable → standard construct + polarity; group constructs into families
    ├── norm_review.py        # Normalize screen logic: baskets A/B (5 checks), synonym pairs, progress numbers
    ├── norm_store.py         # side DB <db>_norm.db: distinct_pairs ("keep apart" pairs)
    ├── norm_jobs.py          # background worker for AI construct / family suggestions (APP.py + APP_v2.py)
    ├── cleanup.py            # orphan variables/constructs/families, DB backup to data/backups/, delete preview
    ├── pdf_mark.py           # finds the quote on the PDF page and boxes it in yellow (in memory)
    ├── openalex.py           # Step 1b: snowballing from one DOI (backward + forward), scoring, cost count
    ├── graph.py              # Step 5A: graph from APPROVED relationships + CONFIRMED variables; signs turned by polarity
    ├── gap_map.py            # Step 5B: X × Y grid, cell status, Plotly figure
    ├── gaps.py               # Step 6a: deterministic gap finders (types 1, 2, 3, 5, 8), no LLM
    ├── agent.py              # Step 6b: LangGraph agent (router → query → Gap Card → critic → review)
    ├── novelty.py            # Step 6c: critic, searches OpenAlex and labels each card before the review
    └── research_model.py     # Step 6d: approved gap → research model (own LangGraph), Excel / Word export
```

`*.bak*` files are backups made before each file replacement; they can be deleted once things are stable (Git history now does this job). Groq was removed completely. The `Claude outputs/` folder holds only old drafts.

---

## 2b. Added by cloud PRs #2–#18 (02/12/2026)

All merged into `main`. Each PR added new files only (plus small test fixes made locally on Windows). "Wired" = reachable from the classic `APP.py`; most modules are back-end only and wait for a local follow-up. Details are in each `docs/*.md`.

| PR | What | Main files | Wired into the UI? |
|---|---|---|---|
| #2 | Improvement review (report, 24 items ranked by benefit / effort) | `docs/improvement_review.md` | – (document) |
| #3 | Scoring of the 10 proposal questions (top-3, citation accuracy, complete Gap Card fields) + Vector RAG baseline | `eval/score_questions.py`, `eval/baseline_rag.py`, `eval/questions/answer_key_template.json` | no (CLI); the answer key must be written by Hân before any run |
| #4 | Evidence card for each X → Y pair (mediation rows kept apart) | `core/evidence.py` | `APP_v2.py` only |
| #5 | Literature-review exports: concept matrix (Excel), RIS, BibTeX | `core/lit_export.py` | no |
| #6 | Approved Gap Cards and research models to Markdown | `core/md_export.py` | no |
| #7 | Paper discovery: keyword search, several seeds, open-access PDF download | `core/discovery.py`, `eval/discovery_recall.py` | no |
| #8 | One-click launcher, Desktop shortcut, UI theme | `Research EZ.bat`, `Create Desktop Shortcut.bat`, `launcher.py`, `ui/style.*`, `.streamlit/config.toml` | yes (start-up + theme) |
| #9 | Paper screening with reasons + PRISMA 2020 flow diagram | `core/screening.py`, `screening_text.py` | no |
| #10 | Direct / indirect / total effects counted apart in the gap map (sidecar `research_gap_effects.db`) | `core/effect_classifier.py`, `core/effect_contradictions.py`, `core/effect_store.py` | no (`core/gap_map.py` unchanged) |
| #11 | Reliable harness for few answer keys: fuzzy 1-1 matching, partial credit, bootstrap CI, leave-one-paper-out, paired comparison | `eval/run_reliable_eval.py`, `eval/reliable_*.py`, `eval/synonyms.json` | – (CLI) |
| #12 | Zotero import with non-destructive incremental sync (local API + offline snapshot) | `core/zotero_*.py` | no (UI in 📑 Manage Papers is a follow-up) |
| #13 | Gap Card quality v2: evidence packet, citation gate, rubric, golden benchmark of 10 cases | `core/evidence_packer.py`, `core/citation_gate.py`, `core/gap_rubric.py`, `core/gap_card_schema.py`, `core/gap_prompts.py`, `eval/gap_benchmark/` | no (not yet in the 6b agent graph) |
| #14 | New 4-screen interface: Home, Library, Verify, Map & gaps; the classic app is one page of it | `APP_v2.py`, `ui/v2/` | yes: `streamlit run APP_v2.py` |
| #15 | Effect-type rules v2 in YAML, false-positive guards, sign(a×b) | `config/effect_patterns.yaml`, `core/effect_classifier_v2.py`, `core/effect_rules.py` | no |
| #16 | Stratified answer keys, schema validator, SHIP/REJECT release gate | `eval/release_gate.py`, `eval/schema_validator.py`, `eval/stratified_keys.py`, `eval/answer_keys/` | – (CLI) |
| #17 | Background extraction queue (overnight runs): two-level state machine, OpenRouter error handling, PID lock, separate `queue_state.db` | `core/queue_*.py`, `config/queue_limits.yaml` | no |
| #18 | Table auditor: expected number of rows per results table (warns when the LLM missed rows) | `core/table_auditor.py`, `config/table_auditor_rules.yaml` | no (meant for the queue worker) |

New SQLite side files (all git-ignored by `*.db`): `research_gap_effects.db` (#10, #15), `queue_state.db` (#12, #17). They never change `research_gap.db`.

**Wiring backlog (local, one small step each):** Zotero UI (#12), exports buttons (#5, #6), discovery + screening in 🔎 Find Papers (#7, #9), effect separation in the gap map (#10/#15), Gap Card v2 in the agent (#13), queue + table auditor for batch analysis (#17, #18).

---

## 2c. Feedback batches A / B (03/12 night, FB-10 to FB-53)

Done in one run on branch `claude/project-thread-m5k9lv` with Hân's approval of the whole plan. Every new UI text is in `ui/v2/i18n_ab.py` (`AB_TEXT`, 3 languages, merged into `V2_TEXT` and into the classic `APP.py` texts). New core modules carry no UI text.

- **A7 / FB-10 – prompt v5.1** (`core/extract_common.py`, `core/schema.py`, rules 16–20): categorical moderators → `functional_form = "group_difference"` + `group_note`; table value in `effect_size` for omnibus rows; a mediation row never reuses a direct hypothesis label; `author_gaps` (limitation / future research, quote, page, constructs, theme) written last; paper-level TCCM fields `country`, `sample_n`, `data_collection_year`, `cross_sectional`, `outcome_classes`. Deterministic self-check (`core/extract_check.py`): `parse_dropped`, `mediation_label_cleared`, `categorical_fixed`. New paper columns (`country`, `sample_n`, `data_year`, `cross_sectional`, `outcome_class`, `author_gaps`, `prompt_version`, `support_override`), `relationships.group_note`. Re-extraction script `eval/reextract_library.py` (cache `data/extract_cache/<citekey>__<prompt>__<text hash>.json`, git-ignored; `--apply` backs up the DB first; `--recheck` runs the self-check again on cached answers). Comparison with the thesis table: `eval/compare_table_2_1.py` (name recall per role, theory, sample N, method).
- **A1 / FB-11 – exception-only review** (`core/flags.py`): a row is flagged when its quote is not VERIFIED, the page was corrected (or moved > 1 page), or it is an omnibus summary (and has no table value). Unflagged rows are approved automatically right after extraction (`db.mark_extracted` → `flags.auto_approve`). Review shows the flagged rows by default; a status bar on every workspace screen counts papers, extracted, rows to check, rows active, provisional, hidden.
- **FB-17 provisional rows** (`core/graph.build_tests(include_provisional=True)`): a row whose variable is not confirmed yet still counts, with the suggested construct and a `provisional` mark; the classic gap map and `effect_contradictions` stay strict.
- **A2 / FB-12 – roles and aliases** (`core/roles.py`): one role per construct (trait, antecedent, mediator, moderator, outcome; a trait is never an outcome), outcome kinds kept apart (purchase / recommendation / continuance / revisit intention, use behaviour), cross-theory aliases (EE~PEOU, PE~PU, SI~SN, FC~PBC, ...) are never merged by the normalizer and never produce a conflict.
- **A3 / A5 / FB-13 / FB-15 / FB-22 – small-library gaps** (`core/gaps_small.py`, wired in `core/gaps.find_gaps` when `n_library` is given): evidence pack per pair (direct / mediated / moderated / legs), `pair_lookup` for a named pair, thin evidence, missing mechanism, conflicts only with ≥ 3 papers on a native pair, method audit (gap **type 4**: design dominance, cross-sectional, intention only), corpus country, v5.1 author-stated gaps linked to constructs, readiness per gap kind. Gaps whose Y is a trait are dropped.
- **A6 / FB-14 – provenance lock** (`core/agent.py`, `PROVENANCE_LOCK`): one card per (X, Y) with merged reasons and the evidence pack; a draft must name X and Y and may not call a tested pair "untested".
- **A4 / FB-21 – TCCM** (`core/tccm.py`): one row per analyzed paper, counts that sum to N ("unknown" included), construct matrix (A / M / W / O). Screen 3 › TCCM table with CSV / JSON download.
- **B4 / FB-19 + FB-33**: the automatic critic rewrite loop is off in the chat; each card has **🔎 Check OpenAlex (top 5)** (`core/novelty.quick_check`, one search, no LLM) and the evidence pack table. Journal badges (`core/journal_rank.py`): ABDC from OpenAlex `listed_in` (live), FT50 / UTD24 / AIS basket / tourism journals and SSCI from a small curated list; SSCI is never claimed when unsure ("unknown"). Scimago quartiles: the download answers automated requests with a browser challenge (HTTP 403), so no quartiles (not bypassed). No manual upload button (Hân).
- **B1 / FB-20 – scope** (`core/scope.py`, Settings › Preferences): review topic + focal DV in `data/project_scope.json` (git-ignored); used by the quick OpenAlex check and in the gap-card prompt.
- **B2 / FB-17 – four screens** (`APP_v2.py`): 1 Papers · 2 Fix flags (`ui/v2/page_fix.py`: flagged rows | group variables) · 3 Evidence & gaps (`ui/v2/page_evidence.py`: readiness strip, map | gaps | TCCM) · 4 Research model (`ui/v2/page_model.py`). The old Review / Normalize / Map / Gaps pages are hidden pages (old links work); `ui/v2/common.ALIASES` routes `go()` / `open_view()` to the new screens. `STEPS = 4`. The research-model section of `APP.py` is its own embedded section `model`.
- **FB-53 – support labels (spec v2)** (`core/support.py`, `ui/v2/support_ui.py`): ✓ Supported / ⚠ Partial / ✗ Excluded from the design label, with confidence (low when label and rows disagree) and a one-line cue; low-confidence papers are listed on screen 2; one-click override, logged in table `support_log`; ✗ papers stay visible but are left out of the gap inputs (`core/gaps.load_inputs`); a note on screen 3 only when (⚠ + ✗) / N ≥ 25 %; "fits / does not fit" box on an empty Home. Not built: the quick design check on page 1 before a full extraction.
- **B3 / FB-18 – model studio** (`core/model_studio.py`, screen 4 › Model studio): focal DV + theory → starting edges from the library; edge table (`st.data_editor`) → Graphviz drawing coloured by evidence status (replicated / thin / mixed / new) and Support / Contrast / ns votes per hypothesis (FB-37); direction is never "?"; controls from the corpus with a one-line reason; measurement sources (paper, page; number of items not extracted); Excel / Word (extra sheets: controls, evidence votes) and `.bib`.
- **FB-31 / FB-32 – "AI at work"** (`core/ai_flow.py`): every AI job (extraction, normalization, families, gap agent, research model) shows its steps as a small diagram with the running step highlighted, from the event codes it already emits.
- **Borrowed features:** FB-36 design · N column in Papers; FB-37 votes (studio); FB-39 IV blue / DV green / mediator violet / statistics orange in the review quote; FB-40 decision log CSV / JSON + library `.bib` (Settings › Preferences, `core/decision_log.py`); FB-42 duplicate hash / DOI were already blocked on upload. Not done: FB-34 (needs a prompt field `rationale`), FB-35 chips on gap cards.
- **Bug found and fixed:** the categorical-moderator regex of `core/extract_check.py` held backspace characters instead of `\b`, so `categorical_fixed` never fired; fixed, and `--recheck` re-applies the check to the cached answers.
- **Results on the real library (04/12 00:53):** all 20 papers re-extracted with prompt v5.1 (OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free`, about 4 min per paper; DB backup `data/backups/research_gap_before_v5_1_20261203_233322.db`; report `eval/results/20261204_005312_reextract_v5.1.json`). 319 rows: 148 VERIFIED, 141 PAGE_FIXED, 30 UNVERIFIED (9.4 %, target < 10 %); 0 categorical moderators left with a linear sign. Against thesis Table 2.1 (`eval/results/20261204_005332_table21.json`, 19 papers): theory 20/28, antecedents 62/63, mediators 33/38, moderators 12/12, consequences 18/26 (outcomes such as attitude / intention are read as mediators when they also predict something), any role 130/139, sample N 14/19 equal, method 17/17. Many rows carry `omnibus_quote` (table summary quote) and go to review.

## 2d. UI redesign, batch 1 (04/12, FB-54 to FB-62, steps 1–3)

Batch A/B was merged into `main` (fast-forward to ef55629) on 04/12. Hân then agreed a redesign with an external AI: the app automates the researcher's *know-what* and leaves the *know-why* to the researcher. Decisions and the 9-step plan: FB-54 to FB-62 in `docs/feedback_backlog.md`, design note `docs/design_ui_redesign_2026-12-04.md`. Batch 1 = steps 1–3, on branch `claude/project-thread-z04yw5`.

- **Step 1 – FB-57 rule + FB-59 one shared count (`core/flags.py`).** New rule: VERIFIED → no flag; PAGE_FIXED with `verify_score ≥ AUTO_SCORE` (90) → no flag whatever the page distance (the quote is in the PDF); omnibus summary with `table_ref` **and** `effect_size` → no flag. New column `relationships.review_source` (`auto` = approved by the rule, `user` = a human click, never overwritten by the rule, NULL = nobody yet); `db.update_relationships` / `approve_verified` write `user`, `db.set_auto_approved` writes `auto`. `auto_approve()` runs after every extraction and once per session at app start (rows saved before the rule changed). Note helpers (`is_note`, `notes_of`, `loose_notes`) moved from `ui/v2/page_extract.py` to `core/flags.py`; `review_items()` = direct rows that are flagged or carry a flagged note, plus flagged loose notes. **`corpus_counts()`** is the one source of every count (status bar, menu count, Screen 2 label, Library stages via `paper_stage()`, `progress.collect_stats`); `status_counts()` is kept as an alias. `spot_check()` = 5 random auto-approved rows. On a copy of the real DB (20 papers, 319 rows): 205 rows approved by the rule, **51 flagged rows (16 %)**, shown as **46 review items** (attached notes follow their direct row) on every screen. The "269" of the sidebar was 256 flagged rows + 13 open variables; the menu count of Screen 2 is now the same number as the status bar (rows to check only).
- **Step 2 – Screen 2 declutter (`ui/v2/page_fix.py`, `page_extract.py`, `page_review.py`).** One view bar: ⚑ To check (N) · 🎲 Spot-check · All rows · Full table · Group variables (the old filter pills and the inner focus / table bar are gone on this screen). One filter row: paper picker (only papers with something to check in "To check") with ← →. The research model is a collapsed expander. Card: compact badges for moderator (W) and mediator (M), 🤖 auto-approved badge, flags of the attached notes, and **✏️ Edit this row** (form: X, Y, result, role, page, mediator, moderator; saved with `db.update_relationships`, a page change re-checks the quote). The hidden old Review page shows "All rows". Strings in `ui/v2/i18n_ab.py` (section "redesign batch 1"), 3 languages.
- **Step 3 – FB-58 three-tier [M→O] rule (`core/roles.py`: `tier_of`, `assign_roles`).** Tier 1 (intention*, continuance, willingness, behaviour, WOM, loyalty, brand love; not "perceived behavioral control") is always an outcome; Tier 2 (attitude, satisfaction, perceived / customer / expected value) is outcome **and** mediator (`dual`) when every outgoing edge goes to Tier 1 and it has an upstream mediator or ≥ 2 antecedents; Tier 3 keeps the old rule. `overrides` lets a user choice win (the role-override UI is step 6, FB-12). Used by `core/tccm.py` (TCCM rows get a `dual` list) and `eval/compare_table_2_1.py` (`--no-dual` = the old rule). Graph and gap finders count X → Y tests, not roles, so nothing is counted twice. **Result on the real DB (04/12):** consequences 18/26 → **23/26**, mediators 33/38 → 33/38, any role 130/139 (reports `eval/results/20261204_no_dual_table21.json` and `20261204_dual_rule_table21.json`). **Caveat (printed by the script):** the word lists were derived from Table 2.1 itself, so this gain is optimistic. The 3 consequences still missed are name mismatches ("GAI" vs "generative AI", "Behavioral intention" vs "Intention to use gen AI ..."), not roles.
- **Tests:** `tests/test_redesign_batch1.py` (rule table, auto vs human, review items, spot-check, one count across screens, tiers, eval, Screen 2 views in 3 languages, inline edit). Not tested with real APIs (no API call in this batch).
- **Reset for a fresh walkthrough (Hân, 04/12):** after the batch the library was emptied; the old DB and PDFs are kept in `data/backups/` (see section 7).

---

## 3. Database (`research_gap.db`)

| Table | Main content |
|---|---|
| `papers` | citekey (PK), pdf_filename, first_author, year, title, journal, authors, doi, sha256, meta_source, original_path, extracted_at, extraction_json |
| `pages` | (citekey, page_number) PK, text — **page numbers are always PDF page numbers** |
| `relationships` | id, citekey, row_no, hypothesis_id, iv, iv_measure, dv, dv_measure, mediator, moderator, relation_type, functional_form, structural_role, estimator, is_main_or_robustness, page, quote, source, approved, created_at, verify_status, verify_score, verified_page, study_id, conditions, sample, effect_size (last 4 from prompt v4; NULL for older rows). UNIQUE(citekey, row_no). Stores the **original** names and measures |
| `variables` | var_key, raw_name, measure, construct, polarity (+1/−1), status (`suggested`/`confirmed`), source, ai_definition, updated_at. One variable = one (original name, measure) pair |
| `constructs` | name, definition, family, family_polarity, family_status, family_source, merge_into |
| `families` | name, definition (construct families) |
| `approved_gaps` | Gap Cards approved or edited by the reviewer (step 6b): gap_id (PK, stable id from `core/gaps.py`), gap_type, x, y, title, description, research_question, novelty_label, status (`approved`/`edited`), question, card_json (citations included). The first saved version is kept, never overwritten |
| `research_models` | Research models approved by the reviewer (step 6d): thread_id (PK), gap_id, model_json, created_at |
| `candidates` | reading list from OpenAlex: openalex_id, doi, title, year, journal, cited_by_count, work_type, direction, seed_doi, score, oa_pdf_url… |

- `mark_extracted()` saves the JSON and replaces the paper's relationships in one write, then checks the quotes.
- No ON DELETE CASCADE; `delete_paper()` / `rename_paper()` handle pages, relationships and the PDF file themselves (approval marks are kept when the ID changes).
- Only relationships with `approved = 1` go into normalization and the graph; only `confirmed` variables are counted.

**Real data on 01/12:**
- 7 papers in the library. Analyzed: Knight_2026, Liu_2026, Wang_2023, Liu_2025, Basu_2026. **Not analyzed:** Kim_2023, Taudien_2026.
- 74 relationships (Basu 14, Knight 22, Liu_2025 16, Liu_2026 9, Wang 13); 73 approved; only 1 UNVERIFIED (Liu_2026).
- 80 variables (60 confirmed, 20 suggested); 44 constructs; **no construct families yet** (the `families` table is empty).
- 3 papers on the reading list (classic algorithm-aversion papers: Dietvorst 2015, 2018; the ridesharing paper).
- `data/papers/` still has PDFs not loaded yet: Arora_2024, Jussupow_2024, Lalicic_2021, Park_2019, and 3 duplicate files `Paper1/2/3.pdf` (should be deleted).

---

## 4. LLM and extraction

**Providers:** OpenRouter (main, `:free` models only) → Gemini (fallback: main model → fallback model). Model names are not hard-coded; they are chosen in the sidebar and saved to `.env`. `core/llm.py` uses the same chain for short questions (normalization, grouping).
- OpenRouter (noted 14/11): `nvidia/nemotron-3-ultra-550b-a55b:free`, `nvidia/nemotron-3.5-super-vl:free`, `google/gemma-4-26b-a4b-it:free`; 50 calls/day, 20 calls/minute (a one-time 10 USD top-up → 1,000 calls/day). Sends `models` = fallback list; only `:free` IDs, so nothing is charged.
- Gemini (noted 14/11): `gemini-3.8-flash` (20 calls/day) + `gemini-3.5-flash-lite` (500 calls/day). Daily quota error → switch model; each model is tried twice.
- OpenAlex (checked 17/11): needs a free API key, budget 1 USD/day; fetching one work = free, a list call = 0.0001 USD.
- Tried and dropped: Groq, Mistral, NVIDIA build, Cerebras/SambaNova/GitHub Models.
- ⚠️ The model names, limits and prices above may have changed: check the official documentation before relying on them.

**Prompt v5.0** (03/12, batch 1 of `docs/feedback_backlog.md`: FB-01, FB-05, FB-06; design note `docs/design_extraction_v5_and_model_builder.md`). Still ONE call per paper, but the answer is written in three steps, in this key order: **A. `paper_design`** (7 labels: SURVEY_SEM, SURVEY_REGRESSION, EXPERIMENT, ARCHIVAL_ECONOMETRIC, CONFIGURATIONAL_QCA_NCA, META_ANALYSIS, QUALITATIVE_PROPOSITION; + secondary designs, has numbered hypotheses) → **B. `hypotheses`** (the paper's hypothesis list with its EXACT labels, never renumbered; a moderation names its `target_hypothesis`; no results) → **C. `tested_relationships`** (rows keep the labels of B). New rules 12–14: a mediation path only as a mediation row (never again as a direct row); no rows from rankings / importance-performance / ANN importance / R², f², fit, reliability; with numbered hypotheses, one row per hypothesis; evidence from the results table first (`table_ref`), a summary sentence for several tests is marked `quote_type = omnibus_summary`; control variables go to `paper_info.control_variables`. Then **`core/extract_check.py`** (Python, no LLM) cleans the answer before it is saved: wrong labels → the matching blueprint label (`label_fixed`, e.g. H8a → H7a), moderation targets filled (`target_filled`), unlabelled main direct rows that repeat a labelled X → Y dropped (`duplicate_dropped`), the same quote on different tests flagged (`omnibus_quote`), blueprint hypotheses without a row listed (`missing_label`). The checks are saved in `extraction_json["checks"]` and shown as one progress event (`ev_self_check`). New columns: `relationships.target_hypothesis`, `table_ref`, `quote_type`; `papers.design`, `theories`, `controls` (JSON lists; `backfill_paper_meta()` fills theories of older papers at start-up). The Gemini response schema keeps the key order (checked offline with `google.genai` `t_schema`). Not done from the design note: the two-call blueprint → populate split, anchor-page localisation, `x_contrast` / `simple_effects` for experiments, vision fallback (see the note, section 3–4).

**Real re-run of prompt v5 (03/12, on a COPY of `research_gap.db`, Gemini `gemini-3.5-flash-lite`; the OpenRouter models were not set, so none was tried).** Foroughi_2025 (UTAUT2 + two moderators): 20 rows instead of 25, design SURVEY_SEM, labels H1–H7, H8a–f, H9, H10a–f exactly as in the paper's text and Table 4 (the conceptual-framework image labels the moderations H7a–f / H8a–f; the PDF text has no such labels, so the extraction follows the text and the table), every moderation row has its `target_hypothesis`, every row a `table_ref`, no ranking rows; 11 rows marked `omnibus_summary`. Chauhan_2025 (TPB, mediation): 19 rows = H1–H19 one row each (10 direct, 9 mediation), no duplicate X → Y rows; 18 rows reuse the caption of Table 1 as quote (`omnibus_summary`, all with a `table_ref`). The first Chauhan try failed with a connection reset (WinError 10054), the retry worked (31 s). `summary()` of the self-check now flags a summary sentence only when its row has no `table_ref`. **Hân's real DB was not changed:** the papers must be analyzed again in the app to get v5 rows. The extraction harness (`eval/run_eval.py`) was **not** re-run with v5 (API budget); the unit tests and the two real runs are the only checks so far.

**Prompt v4.2** (02/12, evening): v4.1 + one sentence in rule 1: do NOT extract effects of control variables / covariates (age, gender, income, education, usage frequency, firm size, industry or year dummies) unless the paper states a hypothesis or research question about them. Reason: on Bui_2025 (ChatGPT travel survey) v4.1 returned 3 control-variable rows (usage frequency, usage confidence, gender) with VERIFIED quotes, although the paper's Fig. 1 puts the controls in a separate box without H labels. Check with `nvidia/nemotron-3-ultra-550b-a55b:free`: Bui_2025 → exactly the 9 hypothesis rows H1a–H4; AbouShouk_2025 → H1–H10 only; Knight_2026 (run on a copy of the old DB, since Knight was deleted from the library) → recall 100% (22/22), precision 100%, sign 100% (snapshots `eval/output/v4_2_new`, `eval/output/v4_2_knight`).

**Prompt v4.1** (`core/extract_common.py`, AP1, 02/12): rules 1–9 of v3.1 plus rule 10 (every row: `study_id`, `sample`, `effect_size` as printed), rule 11 (experiments and group comparisons: iv = "Factor (level A vs. level B)", same name in every study, linear_positive = higher in level A; one row per study × dv for each main effect, interaction, simple effect (level in `conditions`) and mediation; a factor with > 2 groups gives one row per group vs. the reference group; groups compared on several outcomes give one row per outcome; interaction sign with a factor moderator = larger iv effect in the moderator's FIRST level, whatever dummy coding the paper used; no manipulation checks / pretests) and rule 12 (no tested relationship → empty list). The 4 new fields are optional in `TestedRelationship`, are stored in 4 new `relationships` columns (added by `init_db()`), can be edited in the ✅ Review tab (labels in 3 languages) and take part in `dedupe()`.

**Prompt v3.1** (previous version): 9 rules. One row = 1 IV → 1 DV; also extract moderation/heterogeneity/mediation/subgroup/appendix results; split significant / non-significant results; functional_form is the result found (for moderation rows, the sign of the interaction term); moderator written as "Name (measure)"; quote taken from the results section, not from the hypothesis sentence; PDF page numbers; length limits (variable name ≤ 8 words, measure ≤ 15 words, quote ≤ 40 words) but moderator names are never shortened.

**Harness (`eval/run_eval.py`, run of 14/11):**
- Knight_2026: core recall 1.0, precision 1.0, sign accuracy 1.0 (27 rows: 15 VERIFIED, 11 PAGE_FIXED, 1 UNVERIFIED).
- Kim_2023: core recall 0.6, precision 1.0, sign accuracy 0.875 (4 core relationships missed).

**AP1 runs (02/12, all with `nvidia/nemotron-3.5-super-vl:free`, snapshots in `eval/output/`, made with the new `eval/extract_to_snapshot.py`, which never writes to the database; table in `eval/results/20261202_115340_*`):**

| paper (core rows) | v3.1 | v4 run 1 | v4.1 run 1 | v4.1 run 2 |
|---|---|---|---|---|
| Li_2026 (16, new experimental key) | 69% | 94% | 81% | 94% |
| Kim_2023 (10, field pilot) | 40% | 30% | 40% | 40% |
| Knight_2026 (22, field experiment) | 82% (live) / 100% (`before_2a`) | 100% | 82% | 82% |
| all three: precision / sign accuracy | – | 94% / 98% | 93% / 95% | 100% / 96% |

- Li_2026 reaches the ≥ 0.8 target in every v4 run; the new design fields are filled on 100% of its rows and the study label is right on 100% of matched rows.
- Kim_2023 does **not** improve: the model returns only 3–7 rows (the key has 10 core rows), so the problem is too few rows, not the experiment rules. Next idea: a second pass that asks only for the result tables, or a stronger model.
- Knight_2026 varies between runs: the 4 three-way interactions (K22–K25, p.14) are missed in 3 of 5 runs, with v3.1 as well, so this is run-to-run variance of the free model, not a v4 regression.
- Harness changes: names are compared with and without the text in brackets (v4 puts the compared levels there), new columns `design` (share of rows with study_id, sample, effect_size) and `study ok` (same study label as the key). For a single-study paper `study_id` is null, so `design` is at most 67% there.
- Answer key `eval/gold/Li_2026.json` (MISQ 2026, 3 studies, 21 rows: 16 core, 5 optional) is still **draft**: Hân should review it (`eval/gold/Li_2026_review.csv`). L01 (Study 1, Uti-Hed index, negative) is matched to the model's "Experience type (utilitarian vs. hedonic)" with a positive sign: both are right, the index simply runs the other way, so it shows as a sign error.
- Li_2026 was added to the library from the PDF Hân sent (DOI 10.25300/MISQ/2025/19133); it is **not analyzed** in the app. A copy of the database before this step: `research_gap.db.bak_before_ap1`.

---

## 5. Interface (`APP_v2.py`, one menu; the tools come from `APP.py`, 7 tabs)

- **One interface (02/12 night, `docs/ui_unified_plan.md` steps 1–8, details in `docs/ui_v2.md`):** `APP_v2.py` has a *Workspace* group (0 Home · 1 Library · 2 Review · 3 Normalize · 4 Map · 5 Gaps) and a *System* group (Settings). Each screen has views in a segmented control; the views that need a classic tool **embed one section of `APP.py`** (`ui/classic_embed.py` sets `st.session_state["_classic_embed"]`; APP.py then draws only `if _show("<section>"):` without language bar, title, sidebar or tabs). Library › Import PDF / Find papers / AI analysis = `ingest` / `find` / `analyze`; Review › Full table = `review`; Normalize › Table & AI = `normalize`; Map › Explore = `graph`; Gaps › Gap chat = `chat`. API keys and models moved to `ui/api_settings.py` (Settings › API & models and the classic sidebar use the same block). An AI job is followed only on the view that owns it; the sidebar job monitor (`ui/v2/jobs.py`, fragment `run_every=3`) shows it everywhere else and opens the owner when it has finished. Deep links: `open_view` / `open_tool` and `st.session_state["_pending_nav"]` for callbacks (`ui/v2/common.py`). The "Classic view" menu item is gone; `APP.py` still runs alone (`streamlit run APP.py`, `launcher.py --classic`). Not built yet: inline quick edit in Review › One at a time, a shared filter bar for Map, "send empty cell to Gaps", a colour/badge audit.
- **Quote marked on the PDF page image (03/12):** the evidence dialog ("View PDF") boxes the quote in yellow on the page image and shows a zoom of that area above the whole page (`core/pdf_mark.py`, `tests/test_pdf_mark.py`). Exact `page.search_for` first, then a fuzzy word alignment (rapidfuzz, same threshold as the text highlight) for line breaks, hyphens, β and minus signs. Drawn on the page in memory only; the PDF file is never written. The dialog header now shows the page that is displayed (where the quote was found). On the real DB (03/12): 17 of 17 VERIFIED / PAGE_FIXED quotes were found on their page. A scanned PDF without a text layer cannot be marked (a note says so).
- **Normalize redesign (03/12, night):** 3. Normalize now has the views *1. Assign · 2. Merge & terms · 3. Families · Advanced table* (`ui/v2/page_normalize.py`; logic in `core/norm_review.py`, no UI text).
  - *Header:* a 3-line progress checklist (variables confirmed, synonym pairs left, constructs with a family) with a bar, a "💡 Quick explanation" popover, and a ⋯ menu with **Clean up orphan data**.
  - *1. Assign:* "Suggest with AI" (background job, `core/norm_jobs.py`, shared with APP.py). Every suggestion goes to **basket A** (quick confirm in one table) only if all 5 checks pass: (1) it has an AI suggestion, (2) polarity +1, (3) no negative/reverse word in the raw name (`NEGATIVE_WORDS`: limited, lack, low, risk, cost, anxiety, …), (4) the construct is in the dictionary or `token_set_ratio(construct, raw) >= 80`, (5) one concept (no ×, x, *, &, /, "and"). Otherwise **basket B**: one focus card at a time with the measure, the reasons, a "View quotes" popover (with View PDF), a construct picker that accepts a new name, polarity buttons and a sentence that says what the polarity means ("higher *Limited knowledge* = LESS **Knowledge**"); "Confirm & next", previous, skip. Confirmed variables can be reopened.
  - *2. Merge & terms:* pairs of constructs that may be synonyms (AI `merge_into` hint, or `token_set_ratio >= 88`), side by side with their variables and definitions: **Merge into A / Merge into B / Keep apart / Skip**. Merging opens a dialog that asks the direction (same meaning, or opposite: then the polarity of the moved variables flips; `db.merge_constructs(source, target, flip)`). "Keep apart" is saved in the side database `<db name>_norm.db` (`core/norm_store.py`, table `distinct_pairs`) and the pair is never proposed again. The dictionary expander has manual merge, rename and definitions (the old "type the same name to merge" hint is gone).
  - *3. Families (optional):* family cards in a 2-column grid: rename, members in a multiselect, "advanced direction" popover, save, confirm one or all; a new family; "Go to 4. Map" works without families.
  - *Jobs:* while any AI job runs, only the AI buttons are locked; cards, merge and dictionary keep working (the job is followed by a fragment, `ui/v2/jobs.py::follow_norm_job`).
- **Cascade delete and orphan clean-up (03/12):** `db.delete_paper(..., cascade=True)` first copies the DB to `data/backups/<db>_before_delete_<time>.db` (SQLite backup API, `core/cleanup.py`), then deletes the paper and every variable / construct / family that no remaining relationship uses. The confirm dialog shows these counts (`cleanup.delete_preview`). "Clean up orphan data" (Normalize ⋯) removes orphans already in the DB, also after a backup. **Real DB note (03/12, on a copy):** all 141 saved variable rows, 87 constructs and 9 families are orphans today (the 19 variables of the approved relationships were never saved), so the clean-up would empty the old dictionary; the backup keeps it.
- **Research model and row titles (03/12, batch 1, FB-01 / FB-05):** edge labels are the direct hypotheses only, so they match the row list. A mediation row no longer labels the X → M and M → Y edges: the mediator is drawn, an untested leg is a thin dotted line, and the indirect paths are listed under the drawing (`model_notes`). Moderators: **Compact** toggle (default on) = one brown dashed arrow per moderator into the DV with short labels (`H7a–f`), the per-path results listed under the drawing; off = the old junction on every moderated edge. Review list and card: "X → [M] → Y", "X → Y · moderated by W", the hypothesis label in the list, badges for the target hypothesis and for a summary sentence, and the results-table reference.
- **Counting (03/12, batch 1, FB-01):** `core.graph.COUNTED_ROLES = ("direct",)`: the graph, the gap map and the gap finders count direct rows only as tests of X → Y; mediation rows stay in the edge's test list and the evidence card (section "mediated"). `core/effect_contradictions.py` keeps its own direct + mediation set, since it splits indirect effects itself.
- **Moderation / mediation rows are notes (03/12, batch 2, FB-07, Hân's request):** Review › One at a time lists direct rows only. A moderation or mediation row is shown on the card of its direct row ("Notes of this row": same target hypothesis, or same X and Y) and gets that row's decision (approve / not approve); notes that match no direct row are in "Other notes of this paper" with one approve button. They stay structured rows in `relationships` (no new table) because the model drawing, the moderator-coverage gap (type 2c) and the research-model builder read them; the gap map and the gap finders count direct rows only (`COUNTED_ROLES`). The classic full table still shows every row for editing.
- **Theory gaps (03/12, batch 2, FB-07):** `core/theory.py` merges theory spellings across the library (an acronym in brackets links "TAM" and "Technology Acceptance Model (TAM)"; "behaviour" = "behavior"; a full name seen with two acronyms, UTAUT / UTAUT2, is not merged). Gap **type 6 "theoretical"** (`core/gaps.py::find_theory_gaps`, in `MVP_TYPES`, so the agent uses it): over direct pairs with ≥ 2 papers, `atheoretical` (no paper names a theory), `single_theory` (every paper that names a theory names the same one, ≥ 2 papers), `theory_conflict` (papers disagree on the sign and each side uses different theories). `load_inputs()` returns `theories` ({citekey: [names]}). Shown on the Gaps page with 📚 and three `gapr_*` sentences. Limit: an analyzed paper whose extraction names no theory counts as "no theory" (the AI may have missed it); a paper without a saved extraction is unknown and blocks `atheoretical`.
- **Research model builder (03/12, batch 2, FB-08):** every hypothesis of a model carries `support` (library papers that test it, + / − / ns, the theories of those papers, up to 3 citations; mediation without a mediation row but with both legs tested = `legs_only`; nothing = `needs_citation`) and a Boolean `search_query` (`"X" AND "Y"`). In the review card: the evidence line, a warning + the query for paths without papers, and **🔎 Search OpenAlex** (with a key; `core/openalex.py::search_works`, the documented `search` parameter, library DOIs left out, results listed with DOI links, nothing is added automatically). **✏️ Edit the model:** suggestions from approved rows (other antecedents of Y, other outcomes of X, mediators with both legs tested, moderators tested on these paths, each "N papers") and a list of hypotheses to drop; **Rebuild** starts a new model run with `extra` / `drop` (Python rebuilds diagram + evidence, the AI writes the sentences again). Excel / Word: two new columns (library evidence, search query). Not built: a drag-and-drop canvas and SVG / PNG export of the figure.
- **"?" help (03/12):** every page title has a small "?" popover that explains the page, its views and buttons (`help_page_<page>`); the Home, Gaps and Normalize sections have one too (`section_title`), and the main buttons have a tooltip (`tip_*`). All in 3 languages; `tests/test_normalize_v2.py` checks every page in every language.
- The bullets below describe the sections of `APP.py` (the same code is shown inside the screens above).

- **Sidebar (classic) / Settings › API & models:** OpenRouter (key, up to 3 models in priority order, free calls left); Gemini (key, main and fallback models); OpenAlex key; language switch VN/EN/TW.
- **📑 Manage Papers:** file picker (Windows dialog) or drag-and-drop; DOI → Crossref → Gemini reads page 1; **every paper must have a DOI** ("Find DOI by title" button via Crossref, filled in automatically only when the title is ≥ 90% similar); library with **Edit / Delete** (changing the ID updates it everywhere; warning if the paper has an answer key).
- **🔎 Find Papers:** enter a seed DOI (or pick one from the library) + keywords → backward/forward citations from OpenAlex; score 0–100 = 50% topic fit + 30% impact + 20% recency; filters for direction, year, score, open PDF, hide papers already in the library; save to the **reading list** (CSV export).
- **🧪 Analyze Paper:** confirmation pop-up before overwriting; buttons locked while running; the job lives in `session_state.job`; timer + previous run time; streaming count of characters / relationships.
- **✅ Review Relationships:** first a **🧭 research model** drawing of the selected paper (`core/model_diagram.py` builds Graphviz DOT from the rows, `ui/model_view.py` shows it; IV left, mediator middle, DV right, H labels on the arrows, green = positive, red = negative, grey dashed = not significant, orange = mixed, moderator = dashed arrow into a junction on the IV → DV arrow; robustness rows left out; toggle "approved rows only"). The same drawing is on Review › One at a time of `APP_v2.py`. Then `st.data_editor` writes to the DB; labels 🟢 VERIFIED / 🔵 PAGE_FIXED / 🟡 UNVERIFIED; filters; "Approve all matched rows"; view the quote highlighted on the PDF page; warning when edited cells are not saved.
- **🔀 Normalize Variables:** table of variables from approved relationships; AI suggests construct + polarity in batches (only new variables are sent); the user ticks to confirm; **construct dictionary** (rename, type an existing name to merge, definitions); **🧩 Construct families** section; Excel export.
- **🕸️ Knowledge Graph:** **🗺️ Gap map** (rows X, columns Y; + / − / ⚡ mixed / ○ not significant / ∿ nonlinear / empty cell = possible gap); filters for year, main results only, estimator, relation type; view at construct or family level; click a cell to see its tests with quotes; network view; graph JSON download.
- **💬 Chat for Gaps:** ask a question, review up to 3 Gap Cards one by one, see the approved gaps (step 6b; each card shows the novelty label of the critic, step 6c); build a research model from an approved gap and download it as Excel or Word (6d).
- **One language:** when `APP.py` runs alone, its language bar (`key="classic_lang"`) starts from `st.session_state["v2_lang"]` and writes back to it, so switching the language in either place changes both. Start: double-click **`Research EZ v2.bat`** (or `streamlit run APP_v2.py`); the old `Research EZ.bat` was removed on 02/12 and `launcher.py` now starts `APP_v2.py` (`launcher.py --classic` or `streamlit run APP.py` start the classic interface alone). An old Desktop shortcut points at the removed .bat: run `Create Desktop Shortcut.bat` once again.
- **Conventions:** every UI text has all 3 languages. Processing code only sends **event codes + numbers** (`emit`); `APP.py` translates them. The tab stays the same after a rerun (`st.tabs(key="main_tab", on_change="rerun")`); widgets must have a `key`.

---

## 6. Decisions made

- No Graphify (the first proposal used Graphify; guidebook v0.2 dropped it). The graph is built with NetworkX from **approved** relationships.
- Three creative features: Gap map (done), Critic agent (OpenAlex), From gap to research model; evaluation with the "Time Machine".
- The LLM only reads and writes text; gaps must come from Python functions that query the graph; every gap must be approved by the user (`interrupt()`).
- Course project: "missing is better than wrong"; **improve the prompt** rather than ask the user to fix things by hand. The "Import JSON" button was dropped.
- Quality is measured with the harness and the test questions, not by feeling.
- Everything in the GitHub repository (docs, comments, commit messages) is written in **English**, because the advisor reads English. The app's UI keeps all 3 languages.

**Targets committed in the proposal (AIoT course):** on 10 test questions: ≥ 80% top-3 accuracy, ≥ 90% citation accuracy, 100% complete Gap Card fields; compared with a Vector RAG baseline; answers written before running, based on gaps stated by the papers' own authors.

---

## 7. Next steps (in order)

**Now (04/12): UI redesign FB-54 to FB-62.** Batch 1 (steps 1–3) is done (section 2d). Next: batch 2 = step 4 (15-column study table + roll-up from the paths + Excel / `.bib`), step 5 (prompt v5.2: theories, sample N, research_focus, focal DVs) and step 6 (role override UI + alias badges, FB-12); then batch 3 = steps 7–9 (fold Home + stepper + scope on Screen 1; shared filter + map → gap + PDF chips; theme clustering + page-1 pre-check + freeze note). The unwired modules of PRs #2–#18 stay frozen until the 10-question evaluation (FB-62). **The library was emptied on 04/12 for Hân's walkthrough from scratch:** folder `data/backups/reset_20261204_1348/` holds the old `research_gap.db` (20 papers, 319 rows), `agent_checkpoints.db`, `model_checkpoints.db`, the 25 PDFs (`papers/`) and `deleted/`; restore by copying them back. Kept as they were: `eval/` (Table 2.1 reference, answer keys, results), `data/extract_cache/` (used only by the eval scripts, not by the app), the older `research_gap.db.bak_*` files.

**External review (03/12, after the first full run on 8 papers):** a project dossier (PDF, kept outside the repository in `Claude outputs/`) was reviewed by an external AI; its answer and our check against the code and the DB are in `docs/external_review_2026-12-03.md`. Real-data facts from that check: 117 rows (all approved), 33 rows (28%) left out of the graph because 13 variables are still `suggested`, 53 X → Y pairs of which only 5 are seen in ≥ 2 papers (4 of them rest on a cross-theory or near-synonym mapping), 4 of 8 papers still on prompt v4.1 / v4.2, and the 3 approved gaps are weak (two duplicates on PEU → BI, one implausible pair). A second answer (the standard PhD process: scoping → search → TCCM coding → synthesis → gap → hypotheses → model, mapped onto the app) is in `docs/external_review_2026-12-03_part2.md`. The changes we take are **FB-10 to FB-22** in `docs/feedback_backlog.md`; they come before the older items below. **Decisions by Hân (03/12):** rows with a VERIFIED quote count without a click (only flagged rows are reviewed); the UI keeps all three languages. **Plan (final, after an external review of the plan on 03/12):** A7 = FB-10 first (prompt v5.1 with `author_gaps`, categorical-moderator results and paper-level TCCM fields; pilot on 3 papers, then re-extract all 20, per-PDF cache, at most 2 days), then A1 = FB-11 (no silent dropping; only VERIFIED rows with a specific quote count without a click, omnibus summaries go to review), A2 = FB-12 (construct roles, split outcomes, one `family` column + a native / family toggle), A3 = FB-15 (mediation + moderation in gap answers), A4 = FB-21 (TCCM matrix), A5 = FB-13 + FB-22 (small-library gap finders with minimum counts, readiness strip), A6 = FB-14 (provenance lock), B4 = FB-19 (one-click OpenAlex check), B1 = FB-20 (topic + focal DV inputs only), B2 = FB-17 (four screens), B3 = FB-18 (HypothesisSpec, model studio, controls with justification, scale sources), then the evaluation FB-16 (Hân writes the 10 questions and answer key before any run; Time Machine dropped for this library). New UI strings are written in English during a batch and translated to VI / zh-TW once at the end of each batch. Acceptance tests per step: table in `docs/feedback_backlog.md`. **Reference data (03/12):** Hân's thesis Table 2.1 (her own coding of the library papers: theory, sample and method, antecedents, mediators, moderators, consequences, key findings) is the reference for A7 (construct / theory / method recall), A4 (TCCM counts) and the FB-16 answer key; it has no hypothesis labels, signs or pages, so it does not replace relationship-level keys (FB-30). Copied with Hân's consent to `eval/reference/thesis_table_2_1.csv` (19 papers; `Hu_2025` is not in it); the thesis itself is not committed.

**Positioning (03/12):** tagline "Turn empirical PDFs into page-cited evidence, honest small-corpus gaps, and a draft SEM/hypothesis model." An open-source launch (demo DB without keys, Mac launcher, LICENSE, `CITATION.cff`, Zenodo DOI, history scrub, README with GIF and benchmark) is planned as the Launch group FB-23 to FB-29, after batches A, B and the evaluation; advice and check in `docs/positioning_and_launch.md`.

1. **Prepare data for Step 6:** analyze Kim_2023, Taudien_2026 (and if time allows: Jussupow_2024, Arora_2024); review; confirm the 20 suggested variables; run construct grouping. Delete `Paper1/2/3.pdf`.
2. **Step 6a – Python gap functions: DONE** (PR #1 merged 01/12, `core/gaps.py`, `tests/test_gaps.py`). Types 1, 2 (bridge, common_untested, moderator_coverage), 3, 5, 8; **type 6 (theoretical) added 03/12 (batch 2)**. On the real DB (01/12, read-only copy): 22 gaps = type 1: 1, moderator_coverage: 4, type 8: 17 (15 of them mention no construct), types 3 and 5: 0. A pair seen in one paper does not count for types 2, 3, 5.
3. **Step 6b – LangGraph agent** (design approved 01/12): `router` → `query` → `fill` / `write_card` → `citation_check` → `critic` (6c) → `approval` = `interrupt()` → `save` (`approved_gaps`) or `reject`.
   - At most 3 cards per question, reviewed one by one; reject takes the next gap until none is left. Router asks back once only when neither X nor Y is found; types 4 and 7 are reported as not supported (type 6 has a finder since 03/12).
   - The LLM writes only title, description and research question. Type, X, Y and citations are copied by Python (`novelty_label` comes from the critic, 6c). A paper named in the text must be in the citations: 2 rewrites, then the gap is skipped; 3 skipped gaps stop the run.
   - Pending reviews survive a restart: SQLite checkpointer in its own file `agent_checkpoints.db` (library `langgraph-checkpoint-sqlite`). Decisions carry the `gap_id` of the card, so a double click never approves the next one.
   - **6b-1 core (`core/agent.py`, `tests/test_agent.py`): DONE.** Tested with a fake LLM and on a copy of the real DB; not tested with a real LLM.
   - **6b-2 tab 💬 Chat for Gaps (`APP.py`, `tests/test_agent_tab.py`): DONE.** Question → cards → approve (an edited text is saved as `edited`) / reject; unfinished reviews are listed and the newest one reopens after a restart; list of approved gaps; button "Ask the agent about this cell" on the gap map (fills in the question, calls no AI). Same thread + queue + BUSY pattern as the other AI jobs. Tested with AppTest (fake LLM, 3 languages) and by hand in a browser on a copy of the app and DB without keys. **Not tested with a real LLM: the quality of the card texts is unknown.**
   - **6b-3 (not done):** write the cards of the 10 test questions as a run file for `eval/score_questions.py` (PR #3). Needs PR #3 merged, the answer key and free calls, so ask the user first.
4. **Step 6c – Critic agent: DONE** (`core/novelty.py`, `tests/test_novelty.py`). Runs in the `critic` node, before `interrupt()`.
   - Plan and done criteria: at most 3 searches per check; about 10 results each; the LLM only classifies title + abstract (same / similar / unrelated), Python makes the label; 🟢 looks_new / 🟡 partly_done / 🔴 maybe_done / ⚪ not_checked; the card states how many abstracts were read and the search date; 🔴 is rewritten once, narrower, and the first card is kept if the rewrite fails; every API problem gives ⚪ with a reason instead of an error.
   - 🟢 needs at least 3 abstracts read and a complete search (`meta.timed_out` false). Papers of the library are left out. Related papers can be added to the reading list.
   - The search words are written together with the card (no extra LLM call). LLM calls per question: 1 router + 2 per card (write, judge), up to 4 when a card is rewritten. OpenAlex: a search costs $0.001, so at most about $0.018 per question of the $1 daily budget (docs read 01/12 on help.openalex.org).
   - Not done: Semantic Scholar as backup for missing abstracts, a cache of search results. Not tested with the real OpenAlex search or a real LLM.
5. **Step 6d – From gap to model: DONE** (`core/research_model.py`, `tests/test_research_model.py`, section at the bottom of the chat tab). Own LangGraph and own checkpoint file (`model_checkpoints.db`): `load` → `write` → `check` → `approval` (`interrupt()`) → `save` (table `research_models`).
   - Plan and done criteria: from one approved gap, Python builds the diagram (Graphviz DOT, shown by `st.graphviz_chart`), the edges and directions, the measures with paper and PDF page, the theories (`base_theories` of the approved papers) and the methods used; the LLM writes only the hypothesis sentences and may pick a theory from that list; a sentence that misses a construct, goes against the direction or names an unknown paper is asked again (2 retries), then a template sentence is used; nothing is saved before approval; Excel and Word export.
   - A direction is given only when every direct test of the pair has the same sign. Author-stated gaps without X and Y ask the user for the pair.
   - **Batch 2 (03/12):** library evidence per hypothesis, search query + OpenAlex search for paths without papers, suggestions and add / drop + rebuild (section 5, "Research model builder"). Tested with AppTest and a fake LLM / fake OpenAlex session only.
   - Limits: the page of a measure is the page of the result that uses it; "methods" are facts, not a recommendation (gap type 4 has no finder); the Word file holds the model as text lines, not as a picture, and was checked as valid XML but not opened in Word. Not tested with a real LLM.
6. **Improvement plan (doc "Research EZ – improvement proposals", order 1→3→4→5→2→6→7→8):**
   - **AP1 – experimental papers: DONE in part (02/12, branch `claude/project-thread-8jjm8x`).** Prompt v4.1, 4 design fields, key Li_2026, `eval/extract_to_snapshot.py`, `tests/test_prompt_v4.py`. Target met for Li_2026, not for Kim_2023 (see section 4). Open: review the Li_2026 key; Hou 2025 and von Zahn 2025 keys once their PDFs are in `data/papers/`; a fix for papers where the model returns too few rows (Kim_2023).
   - **02/12 evening:** Hân found experimental papers too hard to check by hand, deleted them from the library and switched to survey / SEM papers with a research model (AbouShouk_2025, Bui_2025, ...). AP1 is parked; the v4.x experiment rules stay in the prompt. Known open prompt bug: for moderated mediation (Li_2026 Study 2/3) the model copied the paper's dummy-coded sign instead of the rule-11 "first level" sign.
   - Ding 2026 (research agenda) and Jussupow 2024 (research note) have no experiments: use them for the "no tested relationships" check (AP4, prompt rule 12).
7. **Evaluation:** 10 test questions from the proposal + Vector RAG baseline; "Time Machine" (year slider).
8. README, clean up `.bak` files, demo video.

---

## 8. Working lessons

- Claude **writes files directly into the project folder**, keeps CRLF, and says clearly which files are NEW / REPLACED. Before Git: a `.bak` copy before overwriting; with Git: one commit per finished step (commit messages in English).
- Before coding: say what the step does and its completion criteria, then wait for approval. After each step: update the handoff (in English).
- Test with fake data or a copy of the DB (pytest, AppTest for Streamlit); say clearly what could not be tested with the real API.
- Never guess model names, prices or API usage: read the official documentation first.
- PowerShell commands must start with `cd C:\Users\hanhd\research-gap-copilot` (a new PowerShell window opens in `C:\WINDOWS\system32`), then activate `.venv`.
- `google-genai` must be installed directly (the code has `from google.genai import ...`); before, it was only installed indirectly.
- Downloading a file from the browser into a folder that already has a file with the same name gives `db-1.py`: delete the old file first, then rename.
- The Gemini client must be kept in a variable while calling the API.
- `st.rerun()` jumps back to the first tab if `st.tabs` has no `key`. A widget without a `key` loses its value when the language changes; while a loop is running, the layout must stay stable so that elements are redrawn in the right place.
