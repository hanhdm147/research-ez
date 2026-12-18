# Repository changes

> Internal working notes; parts may be out of date. The [README](../README.md) is the source of truth.

Local cleanup based on main at 1284ac1 (17 December 2026).

## 1. Local files

- `.vscode/settings.json` -> local copy only. Removed from the index to keep editor preferences private. Extended `.gitignore` for editors, agent tools, test caches, backups and SQLite files. No other tracked files matched.
- Baseline on main before edits was 27 guard tests and 1,510 full-suite tests. The original LangGraph smoke test passed.

## 2. One application entry point

- `APP.py` -> `ui/classic_tools.py`. Keep embedded sections available through the same runpy mechanism in `ui/classic_embed.py`. Only entry-name comments changed inside the moved script.
- `APP_v2.py` -> `streamlit_app.py`. Updated the launcher, batch launch comment, agent instructions, live references, guard anchors, import checks, wiring roots, source inspections and AppTest paths.
- Removed the standalone `--classic` option, its help and `CLASSIC_FILE`. In `tests/test_launcher.py`, removed the classic command assertion and checked the new main path.
- Removed the Classic Settings expander and command. Removed its unused labels `set_optional_classic`, `set_classic_body` and `set_classic_title` in all locales. In `tests/test_ui_p5_leftovers.py`, replaced its presence, collapsed state and command checks with a check that Preferences no longer advertises a Streamlit command.
- Kept both launcher names for existing shortcuts. The shortcut script does not refer to a Python entry. The positioning document has no old entry path.
- In `tests/test_app_v2.py`, import V2_TEXT from ui.v2.common so isolated runs see the same merged translation tables as the app. The first isolated check failed with 93 passes and one missing-key failure. No translation assertion was weakened.
- Checks passed after the classic move (94), Settings removal (97 including three Preferences cases) and entry rename (94). Both direct and launcher startup returned HTTP 200 and finished a Streamlit session on a temporary database without a traceback.
- No test functions removed. Files below cover paths or reference comments unless noted above. The repository guards also inspect the moved classic language tables.

- `tests/conftest.py`
- `tests/test_agent_tab.py`
- `tests/test_app_v2.py`
- `tests/test_edit_delete.py`
- `tests/test_families.py`
- `tests/test_feature_wiring.py`
- `tests/test_graph.py`
- `tests/test_launcher.py`
- `tests/test_matrix_studio_app.py`
- `tests/test_model_diagram.py`
- `tests/test_normalize.py`
- `tests/test_openalex.py`
- `tests/test_prompt_v4.py`
- `tests/test_reader_matrix_store.py`
- `tests/test_repo_guards.py`
- `tests/test_research_model.py`
- `tests/test_review_tab.py`
- `tests/test_scout.py`
- `tests/test_scout_library_ui.py`
- `tests/test_step4_scope.py`
- `tests/test_ui_p5_leftovers.py`
- `tests/test_ui_spark_3c.py`
- `tests/test_ui_theme.py`
- `tests/test_ui_theme_switch.py`
- `tests/test_upload_doi.py`
- `tests/test_zotero_sync.py`

## 3. Root layout

- `Research_Gap_Copilot_Handoff.md` -> `docs/handoff.md`. Group current project notes with docs. Updated agent instructions, README and relative links.
- `Research_Gap_Copilot_Guidebook.md` -> `docs/guidebook.md`. Keep design guidance beside the handoff and fix its links and smoke command.
- `Research_Gap_Copilot_Proposal-Huynh_Dang_Minh_Han.pptx` -> `docs/proposal/Research_Gap_Copilot_Proposal-Huynh_Dang_Minh_Han.pptx`. Group course slides under docs and redirect the README link.
- `smoke_test_langgraph.py` -> `scripts/smoke_test_langgraph.py`. Group executable checks under scripts and update run commands.
- `screening_text.py` -> `ui/screening_text.py`. Keep translated labels in the UI. Updated the import in tests/test_screening.py and the core/screening.py reference.

Archives, historical logs and exports retain their original paths. CLAUDE.md follows AGENTS.md.

## 4. Configuration

Expanded the empty template from application lookups, including the Google alias and the three launcher overrides. Windows installation paths and locale fallbacks are system inputs. The launcher reads process variables before Streamlit starts.

## 5. English documentation

Translated the REZC wireframes, sidebar labels and December Scout report. Consolidated duplicate translations into the existing English wording in the REZC, Spark, effect separation, effect pattern and gap card label tables. Kept keys and placeholders. The original seven Vietnamese ideas in eval/scout_relevance.py drive query creation and scoring, so the executable inputs and test fixtures remain unchanged. Report numbers are unchanged.

## 6. Course README

Reworked the draft for BA5077. Kept the five original PNGs and proposal unchanged. Distinguished manual Reader work, frozen automation and the offline TF-IDF baseline. Demo video, personal reflection and AI disclosure remain author edits.

No archive, history, export, prompt, test fixture, runtime translation value or core algorithm was rewritten. The language preference translations still mention the old filename because translation values are protected. No features were activated or frozen.
