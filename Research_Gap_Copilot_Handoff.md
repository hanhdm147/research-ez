# Research EZ (Research Gap Copilot) – Project Handoff

*Current state only, updated 08/12/2026. Keep this file under 20 KB: put batch details in `docs/handoff_history.md` and change only the lines here that are no longer true.*
*Dated build notes (all former sections, including 2b–2u) are in `docs/handoff_history.md`; design in `Research_Gap_Copilot_Guidebook.md`.*
*Order of trust: **code > handoff > guidebook > proposal**.*

---

## 1. Summary

Local Streamlit app on Windows (`C:\Users\hanhd\research-gap-copilot`, `.venv`, Python 3.14, Streamlit 1.67) for PhD students doing a literature review. Course project (AIoT), demo on **Dec 15**. Pilot topic: algorithm aversion / human-algorithm collaboration. GitHub (private): `hanhdm147/research-ez`.

Since the 04/12 pivot the product is **Research EZ Scout**: a broad management / IS topic becomes a top-journal reading list and a page-verified Motivation / RQ / Hypotheses matrix, using a LangGraph scout agent with human approval. Core flow: Scout & Shortlist → Key Paper Reader → Lit Review & Gaps, with a Library workspace between Scout and Reader. The older relationship pipeline (X → Y extraction, normalization, knowledge graph, gap agent, research model) is kept on hidden pages.

**Last full check (09/12, phases 2 to 4c on `ui/p2-theme`):** `python -m pytest tests eval -q` → 1218 passed. No real API was called.
**License:** AGPL-3.0 (PyMuPDF); free app, no commercial plans.

---

## 2. Code map

- **Entry:** `APP_v2.py` (`launcher.py` / `Research EZ v2.bat`). `APP.py` holds the classic 7-tab tools, embedded through `ui/classic_embed.py`.
- **Screens:** `ui/v2/page_*.py`; UI text in `ui/v2/i18n*.py` (3 languages); theme in `ui/v2/theme_tokens.py`, `style_v2.css`, `.streamlit/config.toml`.
- **Scout:** `core/scout_agent.py` (LangGraph), `scout_search.py`, `scout_relevance.py`, `scout_field.py` (criteria parsing, journal radar), `scout_trends.py`, `scout_store.py`, `journal_tiers.py`, `journal_rank.py`, `abstract_enricher.py`, `bg_jobs.py`.
- **Library:** `core/library_storage.py`, `library_snowball.py`, `library_topic_map.py`, `ui/v2/page_scout_library.py`.
- **Reader:** `core/reader.py`, `grounding.py`, `pdf_view.py`, `reader_matrix_store.py`, `services/reader_team_graph.py`, `components/pdf_annotator/`.
- **Lit Review:** `core/framing.py`, `scout_prisma.py`, `screening.py`.
- **LLM:** `core/llm.py`, `llm_speed_guard.py`.
- **Older pipeline:** `core/extract*.py`, `verify.py`, `normalize.py`, `norm_*.py`, `graph.py`, `gap_map.py`, `gaps*.py`, `agent.py`, `novelty.py`, `research_model.py`.
- **Eval and tests:** `eval/` (harness, answer keys in `eval/gold/`, results), `tests/` (`test_repo_guards.py` holds the repository rules; its known exceptions are in `repo_guard_debt.json`, remove entries, never add). The guards do not detect English UI messages that `core/` returns or raises outside `emit()` / `on_status()`.
- Modules not reachable from the UI are listed with a reason in `docs/feature_wiring.md`.

**Not yet described in the build notes (committed 08/12, "library screen work in progress"):** the Reader team graph, synthesis matrix and PDF annotator, `scout_field.py` and `llm_speed_guard.py`. Read the code and `docs/specs/` before changing them.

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
- Reader: one call per paper with sentence ids; Python puts in the exact sentence and page, results cached by PDF hash, prompt version and model.
- Relationship extraction: prompt **v5.2** (`PROMPT_VERSION` in `core/extract_common.py`), self-check in `extract_check.py`. Harness results and earlier prompt versions: history, section 4.
- OpenAlex needs a free key and has a daily budget; `data/scout_cache/` is the fallback.

---

## 5. Interface

- Sidebar: Scout (sub-pages: idea chat, field search, history, locked), Library (`/scout-library`), Reader, Lit Review, Settings; VI | EN | 繁體 switch.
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

**Targets committed in the proposal:** on 10 test questions ≥ 80% top-3 accuracy, ≥ 90% citation accuracy, 100% complete Gap Card fields; compared with a Vector RAG baseline; answers written before running, based on gaps stated by the papers' own authors.

---

## 7. Next steps (in order)

**FB-148 / FB-151:** Wired in Reader and Settings with AppTest coverage. Reader labels local fallback excerpts as unverified and records skipping an empty cell as a skip. Settings disables key actions for blank inputs.

1. **UI Spark sync, then UX fixes** (screens 1-3, Settings, sidebar): `docs/plans/ui_spark_sync.md`, proposed 08/12, phase 0 built on `fix/demo-blockers` (FB-138, FB-141, FB-143, FB-155). Phase 1 on `ui/p2-theme`: spec `docs/specs/ui-spark-sync.md` and failing tests `tests/test_ui_spark_sync.py`, approved by Hân on 08/12 and locked (four-step bar; `page_reader.py` step-pill lines allowed). Phase 2 built on 08/12 (Codex) and checked by Claude (browser walk VI / EN / zh-TW, light and dark, 1366 x 768): shared tokens, four-step bar Scout → Library → Reader → Lit Review, no changes to screen 4 code. Next: merge `fix/demo-blockers` and `ui/p2-theme` into main, then phases 3a to 3d. Review fixes (08/12): dialogs and popovers follow a live theme change, download button labels, reduced motion, slider labels, sidebar sub-items. Phase 3a (Screen 1 layout, `docs/specs/ui-spark-3a.md`) built overnight on 08/12, waiting for Hân's review: compact review table (6 papers at 1366 x 768), one progress display while the chat popup is open, field form on a card, agent titles. Findings FB-134 to FB-161; flow map and test matrix in `docs/ux/flow_map.md`. Theme colours must follow the browser through `light-dark()` on `.stApp` (`ui/v2/theme_tokens.py`), not only `st.context.theme.type`; dialogs and popovers follow through `body[data-rez-theme]`, set by `page_scroll_controls()`. Phase 3b (Library): step bar inside the dashboard header, filters in a two-row tray, map colours from the theme tokens (APP_v2.py lost its separate step bar call). Phase 3c (Reader): header and paper bar on one line each, status / star / note in one "Details" menu, page arrows below the PDF too, No. column pinned before the title, team popup with one close control and theme colours. Still above the page: header, paper bar, column pills and the PDF toolbar (the wireframe wanted two rows). Phase 3d: only the English "Choose options" placeholders of screens 1 and 2; Settings was left to fix/fb148-fb151, and the file uploader texts cannot be translated. Phase 4a (FB-139, 140, 144, 145) built overnight on 09/12, tests in `tests/test_ux_p4a.py`: Save needs a pick; Idea chat and Field search keep their own waiting runs and one search runs at a time; a failed search shows a translated message and keeps the input; Field search asks for the criteria once (the popup shows a summary, editable on request, and still asks to confirm before any request is sent). Phase 4b (FB-136, 142, 160, 161), tests in `tests/test_ux_p4b.py`. Choices taken for Hân (change if wrong): two ticked suggestions are searched alone and together, typed queries exactly as typed; only the first suggestion starts ticked (the user's own queries stay all ticked); fewer than 5 papers offers broader queries that the user confirms first; without an AI key an English sentence is cut into phrases of its own words (nothing for Vietnamese or Chinese beyond the built-in phrase list). Result counts before / after were not measured (no real OpenAlex calls). Phase 4c: the Reader's no-table notice sits in the column row and can be hidden (`tests/test_ux_p4c.py`); FB-148 and FB-151 are on branch `fix/fb148-fb151`, not here. Phase 5 leftovers (2026-12-09, `ui/p5-leftovers`): the keyword picker groups suggestions under a shared phrase and labels the editable 1–5 query limit (FB-160); the Reader has two desktop rows with column and metadata menus plus bottom PDF paging (FB-135); Settings uses the Spark surface, view selector, persistent privacy callout, and primary key card. All three are wired and covered by `tests/test_ui_p5_leftovers.py`. Remarks from new walks go to `docs/feedback_backlog.md`.
2. Open checks: sector radar labels and two-column fit at 1366 × 768 (FB-133); a real Tavily key; "Send to Zotero" with a real write key on a test collection; `pip install pysbd` (not installed on 08/12, a regex splitter is used).
3. Evaluation (FB-16): Hân writes the 10 questions and the answer key first (reference: `eval/reference/thesis_table_2_1.csv`), then run them with the Vector RAG baseline. The "Time Machine" was dropped for this library (03/12).
4. Step 6b-3 (real-LLM run file for `eval/score_questions.py`): not done; ask before spending calls.
5. README polish and demo video.
6. Later: Launch group FB-23 to FB-29; ideas after Dec 15 in `docs/roadmap_multidomain.md`.

---

## 8. Working lessons

- PowerShell commands start with `cd C:\Users\hanhd\research-gap-copilot`, then activate `.venv`.
- `google-genai` must be installed directly; keep the Gemini client in a variable while calling the API.
- A widget without a `key` loses its value when the language changes; `st.rerun()` returns to the first tab if `st.tabs` has no `key`; keep the layout stable while a loop is running.
- A dialog is a fragment: close or switch it with `st.rerun()` inside the button branch.
- `tests/conftest.py` removes keys and blocks the network; run tests through `pytest tests eval`.
