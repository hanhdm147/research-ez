# Unified interface plan (one interface instead of APP.py + APP_v2.py)

Source: an external UX review that Hân asked for on 02/12/2026, prompt in `Claude outputs/prompt_ux_unified_2026-12-02.md`.
This file is the condensed reference for the developer. Status per step is kept at the bottom.

## Target structure (st.navigation, 7 sidebar items)

Workspace:
1. **Home** – 4 progress cards (loaded, extracted, reviewed, normalized), ONE next-best-action, needs-attention list with deep links, background jobs.
2. **Library** – tabs *Papers* (list, status pills, detail panel: edit metadata, delete, run AI analysis) · *Import PDF* (upload, DOI lookup, title lookup, duplicate check) · *Discover* (OpenAlex keyword search + snowballing, score, reading list).
3. **Review** – paper picker with prev/next, status pills, research-model diagram (expander), mode *Focus* (list left, evidence card right, inline sign/page/main, "Edit details" dialog, "Approve & next") or *Table* (full `st.data_editor`), PDF dialog with prev/next page and "Set page & verify", ⋯ menu (add relationship, re-run analysis).
4. **Normalize** – tabs *Map variables* (constructs left, raw variables right, AI suggest, polarity, quote popover) · *Dictionary* (definitions, rename, merge with confirm dialog) · *Families* (AI suggest, confirm); Export Excel in the header.
5. **Map** – shared filter bar (year, main results only, estimator) · tabs *Gap matrix* and *Knowledge graph*, evidence panel on the right, empty cell → "Explore as gap candidate".
6. **Gaps** – tabs *Candidates* (Python gap finders, evidence chips) · *Gap chat* (agent, ≤ 3 Gap Cards reviewed one by one, critic, novelty) · *Approved & model* (research model, Excel/Word export).

System:
7. **Settings** – tabs *API & models* (OpenRouter, Gemini, OpenAlex keys and models, test buttons) · *Preferences* (language, local storage info).

Sidebar footer on every screen: language switch VI | EN | 繁中 and a fixed-height job monitor (`@st.fragment(run_every=...)`).
"Classic view" stayed at the bottom during the migration and was removed in step 8.

## Rules taken from the review

- At most one primary button per screen or focused card; rare or destructive actions in a `⋯` popover.
- Confirm dialogs: delete paper, delete relationship, re-run analysis of an analysed paper, merge constructs, delete approved gap.
- `st.toast` for light feedback, fixed `st.error` / `st.warning` for problems the user must read.
- One colour + icon set for verify status (✓ / ⚠ / ✕), sign (+ / − / ○ ns / ± mixed / — empty) and paper status, the same on Review, Map and Gaps.
- Short labels (1–2 words); long explanations go into `help=`.
- A background job never reruns the whole page: the monitor lives in a fragment and offers "Refresh view" + a toast when the job ends.
- Deep links: set `st.session_state` (paper, sub-tab, filter, gap pair) then `st.switch_page`.
- Next-best-action order: API keys → empty library → papers not analysed → relationships not reviewed → variables not normalized → no approved gap → no research model → add more papers.

## Technical approach

APP.py is one 3,200-line script. Instead of moving every tab into its own module at once, the new screens **embed** one section of APP.py at a time (no copy):

- `ui/classic_embed.py` runs APP.py with `st.session_state["_classic_embed"] = "<section>"` (`ingest`, `find`, `analyze`, `review`, `normalize`, `graph`, `chat`).
- In that mode APP.py draws no language bar, title, sidebar or tab bar, and only the `if _show("<section>"):` block of that section. It takes the language from `v2_lang` and the API keys and models from `.env` (`current_api_settings()`).
- An AI job (thread + queue in `st.session_state["job"]`) is followed only by the screen that owns it (analysis → Library › AI analysis, norm/fam → Normalize › Table & AI, agent → Gaps › Gap chat). `ui/v2/jobs.py` shows it on every other screen in a sidebar fragment (`run_every=3`) with an "Open" button.
- Deep links: `open_view(page, {view key: view})` / `open_tool(tool)` in `ui/v2/common.py`. A callback cannot switch pages, so it leaves `st.session_state["_pending_nav"]`; APP_v2.py applies it before the page runs.
- The API block moved from the APP.py sidebar to `ui/api_settings.py`, used by both the classic sidebar and the Settings screen.

APP.py still runs on its own (`streamlit run APP.py`). A later refactor can move a section into a module without changing the screens.

## Migration steps (each one shippable)

| # | Step | Done when | Status |
|---|---|---|---|
| 1 | Shell: Settings screen (API & models, preferences), job monitor in the sidebar, Classic view moved to the System group | keys and models can be saved from Settings; the running job is visible on every screen; no layout jump | done 02/12 – Settings (API & models · Preferences), sidebar job monitor, Workspace/System groups |
| 2 | Library: upload, DOI lookup, edit/delete dialogs, Discover (search, snowballing, reading list), Run AI analysis | the whole paper workflow works without the classic view | done 02/12 – views List · Import PDF · Find papers · AI analysis (classic sections embedded) |
| 3 | Review: own sidebar item, Focus/Table modes, inline quick edit, Edit details dialog, add relationship, PDF dialog with Set page & verify, re-run in ⋯ | every field can be reviewed and edited on one screen | done 02/12 – Focus (v2) + Full table (classic review table embedded). Inline quick edit inside Focus: later |
| 4 | Normalize: own sidebar item, Map variables / Dictionary / Families, AI suggest, rename/merge, Export Excel | normalization needs no classic view | done 02/12 – Construct groups (v2) + Table & AI (classic normalize section embedded) |
| 5 | Map: shared filters, gap matrix + graph, evidence panel with PDF, send empty cell to Gaps | filters update both views; every cell shows its quotes | partly 02/12 – Gap map · Graph · Explore (classic graph section embedded). Shared filter bar and "send empty cell to Gaps": later |
| 6 | Gaps: Candidates, Gap chat, Approved & model | candidate → chat → approve → model → export on one screen | done 02/12 – Candidates (v2) + Gap chat (classic chat embedded: Gap Cards, approval, research model) |
| 7 | Home: next-best-action chain, deep links, colour/badge/dialog/toast rules everywhere | every Home link opens the right screen, paper and filter | done 02/12 – next step, attention list and start cards are deep links; jobs panel. Colour/badge audit: later |
| 8 | 3-language check and removal of the Classic view | no route to the classic view; all features in one interface | done 02/12 – no Classic item in the menu; all new texts in VI/EN/繁中; APP.py still runs alone |

## Risks to test

Unsaved edits lost on a rerun; Vietnamese / Chinese labels breaking buttons at 1280–1440 px; unsaved Table edits when switching to Focus; dense model diagrams (> 10 relationships); slow PDF rendering (cache by paper, page, highlight); overwriting approved data on re-run or merge.
