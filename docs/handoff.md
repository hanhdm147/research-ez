# Research EZ (Research Gap Copilot) – Project Handoff

> Internal working notes; parts may be out of date. The [README](../README.md) is the source of truth.

*Current state only, updated 17/12/2026. Keep this file under 20 KB: put batch details in `docs/handoff_history.md` and change only the lines here that are no longer true.*
*Dated build notes (all former sections, including 2b–2u) are in `docs/handoff_history.md`; design in `docs/guidebook.md`.*
*Order of trust: **code > handoff > guidebook > proposal**.*

---

## 1. Summary

Local Streamlit app on Windows (run from the repository root, `.venv`, Python 3.14, Streamlit 1.67) for PhD students doing a literature review. Course project (AIoT), submission as a GitHub link, course ends **22/12**. Pilot topic: algorithm aversion / human-algorithm collaboration. GitHub (public): `hanhdm147/research-ez`.

Since the 04/12 pivot the product is **Research EZ**: a broad management / IS topic becomes a top-journal reading list and a page-verified Motivation / RQ / Hypotheses matrix, using a LangGraph scout agent with human approval. Core flow: Scout & Shortlist → Library → Key Paper Reader → Refine & Export (Matrix Studio). The older relationship pipeline (X → Y extraction, normalization, knowledge graph, gap agent, research model) is kept on hidden pages.

**Last full check (12-13/12):** 1506 passed on `codex/b8-i18n` (run by Codex); after the merge, only touched-area tests were run. No real API was called. At that time `main` was 14 commits ahead of `origin/main`, not pushed.
**Cleanup baseline (17/12, main at 1284ac1):** 27 guard tests and 1,510 full-suite tests passed. See [changes](CHANGES.md) for verification.
**License:** AGPL-3.0 (PyMuPDF); free app, no commercial plans.

---

## 2. Code map

- **Entry:** `streamlit_app.py` (`launcher.py` / `Research EZ v2.bat`). `ui/classic_tools.py` holds the classic 7-tab tools, embedded through `ui/classic_embed.py`.
- **Workspace:** `ui/v2/page_scout.py`, `page_scout_library.py`, `page_reader.py`, and `page_matrix_studio.py`. Additional tools are in `page_litreview.py`. `ui/v2/common.py` defines workflow order and step links.
- **Settings and appearance:** `ui/v2/page_settings.py` uses `ui/api_settings.py` for API keys and models. UI text is in `ui/v2/i18n*.py`. Theme files are `ui/v2/theme_tokens.py`, `ui/v2/style_v2.css`, and `.streamlit/config.toml`.
- **Scout:** `core/scout_agent.py` (LangGraph), `scout_search.py`, `scout_relevance.py`, `scout_field.py` (criteria parsing, journal radar), `scout_trends.py`, `scout_store.py`, `journal_tiers.py`, `journal_rank.py`, `abstract_enricher.py`, `bg_jobs.py`.
- **Library:** `core/library_storage.py`, `library_snowball.py`, `library_topic_map.py`, `ui/v2/page_scout_library.py`.
- **Reader:** `core/reader.py`, `grounding.py`, `pdf_view.py`, `reader_matrix_store.py`, `services/reader_matrix_store.py`, `services/reader_team_graph.py`, `components/pdf_annotator/`.
- **Lit Review:** `core/framing.py`, `scout_prisma.py`, `screening.py`.
- **LLM:** `core/llm.py`, `llm_speed_guard.py`.
- **Older pipeline:** `core/extract*.py`, `verify.py`, `normalize.py`, `norm_*.py`, `graph.py`, `gap_map.py`, `gaps*.py`, `agent.py`, `novelty.py`, `research_model.py`.
- **Eval and tests:** `eval/` (harness, answer keys in `eval/gold/`, results), `tests/` (`test_repo_guards.py` holds the repository rules; its known exceptions are in `repo_guard_debt.json`, remove entries, never add). The guards do not detect English UI messages that `core/` returns or raises outside `emit()` / `on_status()`.
- Modules not reachable from the UI are listed with a reason in `docs/feature_wiring.md`.

---

## 3. Database (`research_gap.db`)

- Tables are created and migrated by `init_db()` (`core/db.py`) and the store modules. `DB_PATH` is a module variable; tests point it at a temporary file.
- **Older pipeline:** `papers`, `pages`, `relationships`, `variables`, `constructs`, `families`, `candidates`, `approved_gaps`, `research_models`.
- **Scout / Library / Reader:** `scout_runs`, `shortlist`, `projects`, `reader_fields`, `reader_cache`, `framing_cards`, `scout_jobs`, `scout_prefs`, `project_matrix_*`, `pdf_annotations`, journal lists and caches.
- **Checkpoint files** next to the DB: `scout_checkpoints.db`, `agent_checkpoints.db`, `model_checkpoints.db`, reader checkpoints (all git-ignored).
- Page numbers are always PDF page numbers. Only `approved = 1` relationships and `confirmed` variables are counted.
- The library was emptied on 04/12 for a walkthrough from scratch; the old data (20 papers, 319 rows, PDFs) is in `data/backups/reset_20261204_1348/`.

---

## 4. LLM and extraction

- Providers: OpenRouter (`:free` models first), then Gemini. Models are chosen in Settings and saved to `.env`; names are never hard-coded. Model names, limits and prices change: check the official documentation.
- `core/llm.py` `ask_json()`: strict JSON when the model supports it, Pydantic check, one retry. `llm_speed_guard.py`: 30-second budget with a backup model and a zero-token fallback.
- Manual Reader by default. The frozen Reader team uses one call per paper with sentence ids; Python puts in the exact sentence and page, results cached by PDF hash, prompt version and model.
- Relationship extraction: prompt **v5.2** (`PROMPT_VERSION` in `core/extract_common.py`), self-check in `extract_check.py`. Harness results and earlier prompt versions: history, section 4.
- OpenAlex needs a free key and has a daily budget; `data/scout_cache/` is the fallback.

---

## 5. Interface

- Sidebar: four named steps (only the open step shows its sub-pages; a Start badge on a fresh database), then Settings; VI | EN | 繁體 switch at the bottom of the sidebar.
- Hidden pages, reachable by link: classic library, fix, evidence, model, review, normalize, map, gaps.
- Target viewport for layout checks: 1366 × 768.
- Long AI jobs run in a background thread (`core/bg_jobs.py`); tests set `bg_jobs.SYNC = True`.

---

## 6. Decisions made

Product rules shared by all agents are in `AGENTS.md`. Further decisions:

- Journal tiers: T1 = FT50 / UTD24 / AIS basket; T2 = Norwegian level 2, ABDC A*/A, uploaded SJR Q1; T3 = lower lists and SJR Q2. An estimated quartile is labelled "(est.)" and counts at most as Tier 3. Details: `core/journal_tiers.py`.
- The graph is NetworkX over approved relationships (no Graphify).
- The AI must not write critical appraisal, the theoretical rationale of hypotheses or the theoretical framing of gaps, the Contribution field, or merge cross-theory aliases by itself (FB-61).
- Unwired modules of the early cloud PRs stay frozen until the 10-question evaluation, FB-16 (FB-62).
- "Missing is better than wrong"; improve the prompt rather than ask the user to fix things by hand.
- Quality is measured with the harness and the test questions.

**Targets committed in the proposal:** on 10 test questions ≥ 80% top-3 accuracy, ≥ 90% citation accuracy, 100% complete Gap Card fields; compared with a TF-IDF retrieval baseline; answers written before running, based on gaps stated by the papers' own authors.

---

## 7. Next steps (in order)

**Now (18/12):** repo tidy, new screenshots (paper text blurred) and README are pushed to `main` as one commit (no demo video; entry `streamlit_app.py`). The small commits are kept only locally in `backup/pre-squash-1812`; do not push that branch or `chore/repo-tidy` (they hold the unblurred images). Next: check the GitHub page and submit the link; make sure the graders can open the repository. Course ends 22/12.

**17 December.** See [repository changes](CHANGES.md) for the single entry point, file moves and verification. Use [the README](../README.md) for setup. Paths in code spans are relative to the repository root. The older batch notes below describe earlier builds.

**Merged (11/12):** Screen 3 R1–R4 and Matrix Studio are in `main` (`bd2236a`, pushed); the "not pushed or merged" notes about them below are out of date.

**Matrix Studio redesign from Claude Duet (11/12):** batch 1 (one toolbar, check chips and column, empty states) batch 2 (M-05 Edit tools dialog with preview, M-06 Export dialog) and batch 3 (N-07 global top padding, English singulars, Apply above a capped preview) are merged into `main` (`afce40e`, `9974c21`, `cd6bc14`). Walked on a temporary DB at 1366 × 768 (VI / EN / 繁體, light / dark). The first Matrix Studio row is at y 306 px with 13 rows (the spec asked 14; 13 is accepted because the stepper is kept). Branch `rename/research-ez` (product renamed to Research EZ; logo in `assets/brand/`, text outlined) is merged into `main` (`432ee79`), not pushed. Still open: `feat/post15-batch1` will conflict in `ui/v2/page_matrix_studio.py` and `core/matrix_export.py`.

**Duet batch 4 (12/12, merged into `main`, not pushed):** Reader one-row header, C1..Cn column numbers (also in Matrix Studio), assign row, one-line notes toolbar, three empty states; PDF margin tags, text pager, 232 px reading map; Library one-row header, status chips, 50 px rows, empty state. New text in `ui/v2/i18n_b4.py`, new CSS in `ui/v2/style_b4.css`. Walked on a temporary DB at 1366 x 768 (VI / EN / zh-TW, light / dark, zoom 75-150% emulated by viewport size). Not tried: highlighting and assigning with the mouse, real API calls. Open: C-tags cover text at 150% with the reading map open; the row menu dots touch the chevron; switching Papers / Expand citations clears the selection.

**Batch 5, Scout & Shortlist and sidebar (12/12, built by Codex, checked by Claude, merged into `main`, not pushed):** Scout mode switch with sidebar sub-links, free-mode button, Save on top, 12-row table with a Picked column, one-row filters, saved screen with Open Library, first-use cards, one step name everywhere, no Next-step footers. Search settings are asked again only in a new conversation. The four-pill step bar is kept (spec item N-01 asked to remove it). Walked on a temporary DB with mocked search at 1366 x 768 (VI / EN / zh-TW, light / dark). Not tried: real OpenAlex / AI / Tavily / Zotero calls, the Reader with a PDF, a field scan through to results. Known, also on the earlier build: the Library shows "Chờ phân loại" where the sidebar says "Chưa xếp dự án".

**Batch 7, one header card (12/12, built by Codex, checked by Claude, merged into `main`, not pushed):** every step page uses `page_header_card` in `ui/v2/common.py` (title, back button on sub-pages, step bar, one "?"), with one toolbar row under it; the Reader keeps its own header. Tonal secondary buttons, amber check pills; Field scan now opens at the top. Walked on a temporary DB with mocked search at 1366 x 768 (VI / EN / zh-TW, light / dark). New text in `ui/v2/i18n_b7.py`, CSS in `ui/v2/style_b7.css`.

**UI text review (batch 8, merged, not pushed):** the Gemini-reviewed VI / EN / zh-TW strings are applied in `ui/v2/i18n*.py` and `ui/api_settings.py` (made from the batch 5 code, so batch 7 strings were not reviewed). `rd_read` keeps its old text (a test uses it). The saved-paper note says "already in Library"; the outdated scope note is gone from Settings. The Library note also appears for a paper later removed from the Library (`known_ids` includes removed rows).

**Known issues after batch 7:** FB-156 (the Field scan "Scan mode" keeps the previous language); a paper without `first_author` gets the citekey `Paper_2019` once opened in the Reader (affects BibTeX export; fix before Dec 15); in Vietnamese the idea character counter wraps to its own line; the header card sits 11 px higher on the results table screen.

**Post-15 batch 1 (11/12, prompts in `exports/codex/post15/`):** Codex works in `rez-codex` on `feat/post15-batch1`: add by DOI or title (FB-180), save into a project (FB-181), LaTeX and Obsidian export (part of FB-177). Antigravity reviews. Not verified yet; do not merge before the Dec 15 demo without a Claude check.

**Screen 3 redesign R1–R4 (11/12, branches `feat/r1-reader-clean` → `feat/r4-polish`, local commits, not pushed or merged):** spec `docs/specs/screen3-4-redesign.md`, FB-170..179. Manual reading only (`services/reader_team_graph.py` FROZEN), two-row top bar with back-to-project, right-click menu and hotkeys on the PDF, reading map panel, paper tone. Walked on a temporary DB at 1366 × 768 (VI / EN / 繁體, light / dark, not every screen in every combination). Not tried: real academic PDFs, clipboard copy, opening Translate / Scholar, the thumbnail toggle in a browser. Screen 4 M4 is merged on top, see below.

**Screen 4 Matrix Studio (11/12, branch `integrate/m4-studio` = Screen 3 chain + `feat/s4-m4-studio`, local, not pushed or merged into `main`):** step 4 is now "Refine & export" (`/matrix-studio`): health chips, filters, find & replace and value harmonizer with preview and one-step undo, XLSX / CSV / prompt pack / Markdown / BibTeX / RIS / JSON. The old Lit Review page (thematic map, evidence explorer, gap cards, PRISMA, meeting file, Zotero push) is only reachable by `/litreview`. Walked on a temporary DB at 1366 × 768. Not tried: opening the exported files in Excel / Zotero, real data. Known: Streamlit's own "Select all" stays in English (FB-150).

**UX audit batches A–F (10/12, branch `feat/ux-f-sidebar`, local commits, not pushed or merged):** done, spec `docs/specs/ux-audit-2026-12-10.md`. Walked on a temporary DB at 1366 × 768 in VI / EN / 繁體, light and dark (not every screen in every combination); sidebar alignment and the clipped Library step bar fixed. Not tried: real AI / Tavily / Zotero calls, real PDFs. FB-166 to FB-169 from the walk are fixed (touched-area tests only, full suite not re-run since). Older open items: FB-134, FB-137, FB-150, FB-156, FB-157 (no overlap seen in this walk), FB-162 part 2.

**FB-165 Reader speed (10/12, branch `claude/project-thread-c7jv79`):** The Reader page drops the `stMainBlockContainer:has()` rules (`reader_css` in `ui/v2/style_v2.py`); never add a `:has()` anchored on a page-wide container that can reach the Reader. The PDF bytes are sent once (`pdf_id` / `pdf_cached`). The sidebar and top bar stay visible; the `rd_expand` button hides and restores them (replaces FB-164 focus mode). Open: PDF.js still comes from a CDN, so the first PDF needs the internet.

**Calm motion (10/12, `feat/motion`):** Wired hover and press feedback across v2 and the Reader component, with reduced-motion handling. Scout preview and Reader selection popup entrances were omitted because reruns can recreate them. Spec: `docs/specs/motion.md`.

**FB-163 (09/12):** Reader scrolls with a seven-page render window and a live page box, 50–200% zoom, and Fit width. The collapsible PDF navigation panel opens on Outline by default, using PDF bookmarks or saved H1–Hn records; Thumbnails renders cached, low-resolution previews on demand. The panel is closed by default so the PDF keeps the full width; when open it is 220–280 px with 14–15 px text, and the duplicate arrows/page total in the component toolbar are hidden (page box and bottom bar remain). Zoom, panel visibility, and selected tab are saved per paper for the session.

**Step 4 built (09/12, branch `step4/all`, spec `docs/specs/step4-synthesis-screen.md`):** project selector and four tabs (`lr_tab`) on Lit Review; thematic map from the Reader matrix (`core/thematic_map.py`, `ui/v2/page_thematic.py`: sub-cluster / cluster tagging, health warnings, pin, Markdown skeleton, format-only Clean table with undo, FB-162); evidence explorer (`core/evidence_explorer.py`: Y table, X for Y, outcome conflicts); gap card pillars, four-box problematization and weak-claim linter (`core/gap_lint.py`, new `framing_cards` columns). No AI call in any of it. Not tried: real PDFs and real API runs; AI table normalization (FB-162 part 2) is later.

**Screen 3 / 4 review fixes (11/12, branch `fix/s34-review`, local commits, not pushed or merged):** 14 findings of the Antigravity review fixed (item 8 only needed translated export headers; its BibTeX claim was not a bug). Edit tools change single quotes, keep notes and sync `page_refs`; a typed cell only claims the pages written as `(p.X)`; formula-like text is quoted in CSV. Walked on a temporary DB (dark popover, chips and unsaved edits across VI / EN / 繁體). Not tried: Excel, Zotero, real PDFs. After merging Codex batch 1, pass `labels` to its LaTeX / Obsidian exports.

**FB-148 / FB-151:** Wired in Reader and Settings with AppTest coverage. Reader labels local fallback excerpts as unverified and records skipping an empty cell as a skip. Settings disables key actions for blank inputs.

1. **UI follow-up.** Spark sync is implemented across Scout, Library, Reader, Settings, and the sidebar. The four-step navigation, grouped query picker, two-row Reader controls, bottom PDF paging, and Settings refresh have AppTest coverage. Open items are in [the feedback backlog](feedback_backlog.md):
   - **FB-134:** Compare the original failure notice with Hân's screenshot.
   - **FB-137:** Recheck visual consistency and the Library handoff after the step bar moved into its header.
   - **FB-150:** English file-uploader defaults still appear in Vietnamese and Traditional Chinese.
   - **FB-156:** Field search scan mode and minimum journal tier values can retain the previous language.
   - **FB-157:** Vietnamese export buttons can overlap the Lit Review table heading.
2. Open checks: sector radar labels and two-column fit at 1366 × 768 (FB-133); a real Tavily key; "Send to Zotero" with a real write key on a test collection; `pip install pysbd` (not installed on 08/12, a regex splitter is used).
3. Evaluation (FB-16): Hân writes the 10 questions and the answer key first (reference: `eval/reference/thesis_table_2_1.csv`), then run them with the TF-IDF retrieval baseline. The "Time Machine" was dropped for this library (03/12).
4. Step 6b-3 (real-LLM run file for `eval/score_questions.py`): not done; ask before spending calls.
5. Demo video.
6. Later: Launch group FB-23 to FB-29; ideas after Dec 15 in `docs/roadmap_multidomain.md`.

---

## 8. Working lessons

- PowerShell commands start with `cd research-ez   # the repository root`, then activate `.venv`.
- `google-genai` must be installed directly; keep the Gemini client in a variable while calling the API.
- A widget without a `key` loses its value when the language changes; `st.rerun()` returns to the first tab if `st.tabs` has no `key`; keep the layout stable while a loop is running.
- A dialog is a fragment: close or switch it with `st.rerun()` inside the button branch.
- `tests/conftest.py` removes keys and blocks the network; run tests through `pytest tests eval`.
