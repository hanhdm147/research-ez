# Spec: Screen 3 redesign (read and annotate) and new Screen 4 (Matrix Studio)

Status: DRAFT for Hân's approval. Based on Gemini's spec of 10/12 checked against the code on disk. Nothing is built yet.
Do not touch the repo tree until `feat/ux-f-sidebar` is merged into `main`. New branch chain starts from the new `main`.

## 0. Verified facts (code, 10/12)

- Screen 3 = `ui/v2/page_reader.py` (73 KB) + component `components/pdf_annotator/` (`reader.js` 39 KB, `st.components.v2`, `isolate_styles=False`). The component already returns one-rerun events `highlight` / `translate` with `column_id`, `quote_text`, `rects`, `page_num`; it already has an outline panel and thumbnails.
- The Reader team (AI chat) is only reachable through `rm_read_mode == "team"` (`_render_reader_team`, `_render_minimized_reader_team`, mode segmented control around line 1491, `rm_team_floating`). Backend `services/reader_team_graph.py` is imported only by `page_reader.py`.
- "Chữ của trang này" = `_page_text_card()` (`rd_drawer` expander, `rd_paste`, `rd_add`) in `page_reader.py`. Safe to delete together with its i18n keys `rd_drawer*`, `rd_pick_sentence`, `rd_paste`, `rd_add_to`, `rd_add*` if nothing else uses them.
- Back-to-project: `_open_library_for_project()` already exists. Library hooks exist: `ls_snowball_request = (scope, [item ids])`, `ls_tab_target in ("documents","snowball")`, `ls_detail_id`. Gemini's `open_view(..., {"ls_tab_target":...})` is not how `ls_tab_target` is read (it is popped from `session_state` in `page_scout_library.render`). Use `st.session_state[...] = ...` then `go("scout_library")`.
- Export code to reuse for Screen 4: `core/study_table.py` (`to_xlsx`, `to_bib`), `core/lit_export.py`, `core/framing.py` (`to_xlsx`, `to_bib`, `to_markdown_zip`), `core/md_export.py`. RIS exists in `core/lit_export.py` (check before writing a new one).
- Old Screen 4 = `ui/v2/page_litreview.py` (+ `page_thematic.py`, `core/thematic_map.py`). Hide by `visibility="hidden"` in `streamlit_app.py`, keep code and tests.
- LangGraph: still used by `core/scout_agent.py` (Screen 1 Scout team, human-in-the-loop interrupts) and `scripts/smoke_test_langgraph.py`. Removing the Reader team does NOT remove the course's LangGraph requirement. Side effect: `services/reader_team_graph.py` becomes unreachable, so it must be listed as FROZEN (with reason) in `docs/feature_wiring.md`, or `tests/test_feature_wiring.py` fails. Keep `tests/test_reader_team_graph.py`.

## 1. Corrections to Gemini's spec

1. `Ctrl+Shift+C` opens browser DevTools (Chromium); use `Alt+C` for "copy with citation" and `Alt+Shift+C` for "copy as AI prompt".
2. Single-letter hotkeys (1-9, A, H, Q, T, S, G, F, V, E) fire only when a PDF text selection exists and focus is not in an input/textarea; never while a dialog is open.
3. `st.data_editor` has no hook for a custom right-click menu. Table-cell right-click (A.2) is Level 2 (`components/matrix_grid`). Level 1 gives a cell action bar (popover) only if time remains; otherwise skip.
4. "Translate" and "Google Scholar" open an external site with the selected text. User-initiated, no API key, but the text leaves the machine: show it in the menu as "opens in browser".
5. Do not open DeepL/Google with a URL longer than ~1800 chars; truncate and warn.
6. Reading streak, milestones, Pomodoro need a new SQLite table and are Level 2.
7. `st.dataframe(selection_mode="single-cell")` must be checked on Streamlit 1.67 at build time before relying on it.

## 2. Screen 3: Level 1 (before 15/12)

R1 Remove AI chat and clean up (small, first):
- Remove the Read | Assistants segmented control, `_render_reader_team*`, `_render_minimized_reader_team`, `rm_team_*` CSS, `rm_read_mode*` state. Keep backend file; add to FROZEN list.
- Delete `_page_text_card` + its call + unused i18n keys (3 languages).
- Replace the static step pill in `rd_head_top` with `[← Project]` button (`rm_back_project_{pid}`, `:material/arrow_back:`) calling `_open_library_for_project(active_pid)` and landing on the Documents tab (`ls_tab_target = "documents"`).
- Unify wording "Mở rộng trích dẫn" / "Expand citations" / 「延伸引文」 in the sidebar and the Library tab (`ls_snowball_tab`, nav key).
- Two-row top bar. Row 1: Back, Project, Paper, Read | Notes-table switch, `?`. Row 2: page box, zoom, panel toggle, PDF search, expand; right side: table picker, active-column picker + Assign, progress pill `4/7`, `⋯` popover (read status, ⭐ key paper, margin note, DOI + APA 7, PDF background, project actions: open project overview, expand citations from this paper, manage/replace PDF).
- "Translate" button leaves the bar (moves to right-click + key T).

R2 Component upgrades in `pdf_annotator` (JS only, no new component):
- Right-click menu on a selection, 10 commands from Gemini A.1, keys 1-9 (assign to the n-th custom column), Enter = assign to last used column (sticky column), Shift+A assign + note.
- Python text cleanup on assign: join `-\n` hyphenation, collapse whitespace, no duplicate `(p.X)` in one cell. Pure Python, unit-tested, no UI text in `core/`.
- Commands that stay client-side (0 rerun): copy with citation, copy as AI prompt, translate, Scholar. Commands that need Python: assign, highlight only, key quote, remove highlight. Event actions added: `highlight_only`, `key_quote`, `unlink`; DB change for "highlight only / key quote" must be a flag on `pdf_annotations` (migration in `init_db`-style, tested).
- Section-aware suggestion chip (Method/Sample -> Sample column etc.) uses visible page vs outline; chip only, never auto-switches.

R3 Left panel "Reading map" (Gemini option 1):
- Tab 1 section map from outline with coloured dots per assigned column and empty-section hint; tab 2 highlight list with column filter chips and jump + flash; thumbnails behind a small toggle; "Empty columns" shortcut list (click selects that column). Progress bar `n/N columns`.
- N/A marker for a cell counts as done (no punishment).

R4 Gamification, only the calm ones: progress pill (R1/R3), 220 ms micro-feedback on assign (respects `prefers-reduced-motion`), Paper warmth switch (White / Warm / Dim) via CSS filter on the canvas.

## 3. Screen 3: Level 2 (after 15/12)
Cell right-click grid (`components/matrix_grid`), Pomodoro, weekly reading goal (`reading_sessions` table), milestones toast, Copy-as-AI-snippet history.

## 4. Screen 4 new: "Refine and export" (zero AI)

Level 1 (before 15/12), file `ui/v2/page_matrix_studio.py`, i18n in a new `i18n_studio.py` (vi/en/zh-TW), route `matrix-studio`; `page_litreview` route hidden; sidebar step 4 label updated; `common.py` workflow order updated; feature-wiring and AppTest updated.
- Project + table picker, health bar chips (empty cells, cells without page, flagged, duplicates by case) that filter the table.
- Filter, search, sort; choose columns to export; page-reference mode (inline `(p.X)`, separate column, hidden).
- Edit tools with Preview and one-step Undo (JSON snapshot in SQLite): Find and replace; Harmonize values (list unique values with counts, merge selected into one name).
- Export (all keep `(p.X)`): XLSX, CSV UTF-8 BOM, Prompt-Pack (copy + .md download), Markdown table, BibTeX + RIS (notes in `annote` / `N1`), JSON (case/attribute with `page_refs`).
Level 2: merge/split columns, rename/reorder, row tags, export presets, DOCX (APA, 3-line), LaTeX booktabs, Obsidian zip with YAML frontmatter.

## 5. Delivery plan (one branch each, chained from new `main`, one Codex prompt each, touched-area tests only, full `pytest tests eval` once at the end)

| Batch | Branch | Files allowed | Notes |
|---|---|---|---|
| R1 | `feat/r1-reader-clean` | `ui/v2/page_reader.py`, `ui/v2/i18n*.py`, `ui/v2/style_v2.css`, `docs/feature_wiring.md`, `streamlit_app.py` (nav wording), `tests/test_reader*`, `tests/test_feature_wiring.py` | removal + back button + 2-row bar |
| R2 | `feat/r2-annotator-menu` | `components/pdf_annotator/**`, `ui/v2/page_reader.py` (event handler), `core/reader_matrix_store.py` / `services/reader_matrix_store.py`, new `core/pdf_text_clean.py` | right-click, hotkeys, cleanup |
| R3 | `feat/r3-reading-map` | `components/pdf_annotator/**`, `page_reader.py` | left panel |
| M4 | `feat/m4-studio` | new `ui/v2/page_matrix_studio.py`, `ui/v2/i18n_studio.py`, new `core/matrix_export.py`, `streamlit_app.py`, `ui/v2/common.py` | new screen 4 |
| R4 | `feat/r4-polish` | CSS + component | warmth, micro-feedback |
Order: R1, M4 can run in parallel only if different agents write different folders (R1 in `ui/v2/page_reader.py`; M4 in new files, but both touch `streamlit_app.py`/`common.py`/i18n, so run sequentially). After the last batch: walk the real app (VI/EN/zh-TW, 1366x768, light/dark) as a first-time user.

## 6. Acceptance (summary)
- No AI call remains reachable on Screen 3; `rm_team_*` keys absent from the UI; LangGraph still demonstrable on Screen 1.
- `[← Project]` returns to the project in Library Documents tab; switching project in the picker first then pressing it opens the new project.
- Selecting text and pressing 1-9 or choosing from the right-click menu stores a clean quote with the right PDF page; hyphenation joined.
- Screen 4 exports open without errors in Excel (Vietnamese diacritics intact via BOM) and keep `(p.X)`.
- Every new UI text has vi/en/zh-TW; each feature has an AppTest or is FROZEN in `docs/feature_wiring.md`.
