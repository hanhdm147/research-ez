# Plan: Spark look everywhere, then UX fixes (screens 1-3, Settings, sidebar)

*Done as of 2026-12-09. The remaining UX follow-up is tracked in the [feedback backlog](../feedback_backlog.md). The phase instructions below record the original plan.*
Inputs: [../ux/flow_map.md](../ux/flow_map.md), FB-134 to FB-154 in [../feedback_backlog.md](../feedback_backlog.md),
`docs/specs/archive/ui-spark.md` (the existing Spark rules), pack `exports/gemini_pack_2026-12-08.zip` (not in git).

## 1. Rules for every phase

- Order: shared theme first, then screen by screen, then UX logic. One branch per phase, cut from the
  up-to-date `main`; merge before the next phase starts. **Only one agent writes in the folder at a time**
  (AGENTS.md). Do not use the old worktree `research-gap-copilot-p1`.
- Screen 4 is out of scope: never edit `ui/v2/page_litreview.py`. Shared theme changes will recolour it;
  its layout must stay the same (compare screenshots).
- A change is done only when it is wired in the UI in VI / EN / zh-TW and covered by an AppTest.
- Checks before every merge:

```powershell
cd research-ez   # the repository root
.\.venv\Scripts\Activate.ps1
python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
python -m pytest tests eval -q
```

## 2. Roles

| Agent | Repo access | Job |
|---|---|---|
| Gemini Pro | no | Design spec and tokens from Spark + screenshots; UX proposals from the flow map; writes no repo code |
| Claude thread | yes | Turns Gemini's output into a spec, writes the locked tests first, runs guards, integrates, updates the handoff |
| Antigravity Pro | yes | Implements the look (phases 2 and 3); reviews phase 4 |
| Codex Plus | yes | Reviews phases 2 and 3; implements the logic fixes (phase 4) |

## 3. Phases

| Phase | Branch | Scope | Writer / reviewer | Target |
|---|---|---|---|---|
| 0 (recommended, Hân decides) | `fix/demo-blockers` | FB-138 crash, FB-141 invisible buttons, FB-143 raw key | Claude / Codex | Dec 9 |
| 1 | none (documents only) | Design spec from Gemini, approved by Hân, saved as `docs/specs/ui-spark-sync.md` with the test list | Gemini, then Claude | Dec 9 |
| 2 | `ui/p2-theme` | Tokens, shared CSS, sidebar, page header, stepper (FB-137, FB-141) | Antigravity / Codex | Dec 10 |
| 3a | `ui/p3a-scout` | Screen 1 look and layout (FB-146, FB-147, FB-153, FB-154) | Antigravity / Codex | Dec 10 |
| 3b | `ui/p3b-library` | Screen 2 look (FB-152) | Antigravity / Codex | Dec 11 |
| 3c | `ui/p3c-reader` | Screen 3 look, fewer controls, page buttons at the bottom (FB-135, FB-149) | Antigravity / Codex | Dec 11 |
| 3d | `ui/p3d-settings` | Settings look (FB-150, FB-151) | Antigravity / Codex | Dec 11 |
| 4a | `ux/p4a-scout-state` | FB-134, 139, 140, 144, 145 | Codex / Antigravity | Dec 12 |
| 4b | `ux/p4b-keywords` | FB-136, FB-142 | Codex / Antigravity | Dec 13 |
| 4c | `ux/p4c-reader` | FB-148, rest of FB-134 | Codex / Antigravity | Dec 13 |
| 5 | `main` | Re-run the walk, screenshots, handoff, freeze | Claude | Dec 14 |

If time runs short, drop in this order: 3d, 3b, 4b. Keep 0, 2, 3c, 4a.

Open decisions for Hân: (1) run phase 0 first; (2) FB-136: when two keywords are picked, search each alone
as well as together (recommended), or together only; (3) a screenshot of the notice in FB-134.

## 4. Prompts

Paste one prompt per new chat. Replace nothing except the parts in <angle brackets>.

### Phase 0: Claude thread (hotfix)

```text
Run phase 0 of docs/archive/ui_spark_sync.md on branch fix/demo-blockers. Fix only FB-138 (st.warning has no help=
in ui/v2/page_scout_library.py), FB-141 (disabled primary buttons readable in light and dark) and FB-143 (progress
text for sc_node_confirm_keywords in 3 languages). Allowed files: ui/v2/page_scout_library.py, ui/v2/style_v2.css,
ui/v2/theme_tokens.py, ui/v2/i18n_scout.py, tests/test_scout_library_ui.py, tests/test_ui_theme.py.
Write the failing tests first. Do not push before I say so.
```

### Phase 0: Codex Plus (review, read only)

```text
Review branch fix/demo-blockers against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 0) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
the fixes change behaviour only where the three items say; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 1: Gemini Pro (design spec; attach the zip)

```text
You are a senior product designer. Attached: gemini_pack_2026-12-08.zip. Read its README.md first.
Product: Research EZ, a local Streamlit 1.67 app for PhD students doing a literature review, three UI languages
(Vietnamese, English, Traditional Chinese), laptop screen 1366 x 768, light and dark.
Goal: one consistent "Spark Admin" look on Scout, Library, Reader, Settings and the sidebar. Do not redesign
screen 4.

Constraints: Streamlit only. We can change theme config (config.toml), colour tokens, CSS on data-testid /
.st-key-* selectors, and the arrangement of Streamlit widgets in Python. No Bootstrap, no custom JavaScript, no
new libraries, no template files copied. Text contrast at least 4.5:1. Lime is never text on a light surface.

Deliver one Markdown document:
1. Tokens: a table of name, light value, dark value, use. Reuse the names in theme_tokens.py; list new ones.
2. Components: page header, step bar, cards, KPI tiles, tables, buttons (primary, secondary, tertiary,
   DISABLED, danger), inputs, badges, notices (with how they are dismissed), dialogs, progress, empty state,
   sidebar. For each: size, radius, spacing, states.
3. Per screen: a text wireframe at 1366 x 768 saying what is visible without scrolling. For the Reader, cut the
   controls above the PDF to at most two rows and put page buttons below the page too.
4. Icon rule (one icon family) and writing rules for button labels in the three languages (Vietnamese is long).
5. UX proposals for FB-134 to FB-153 based on flow_map.md: problem, proposed behaviour, effort S/M/L. Mark
   which need a product decision.
6. Acceptance checklist per screen that can be verified from a screenshot or a test.
Say when you are unsure whether Streamlit can do something. Do not invent Streamlit parameters.
```

### Phase 1: Claude thread (tests first, then integration)

```text
Phase 1 of docs/archive/ui_spark_sync.md. First, on branch ui/p2-theme, write failing AppTests / guard tests for:
- save Gemini's document (attached) as docs/specs/ui-spark-sync.md after checking every Streamlit claim against the
  installed 1.67 and every colour pair for contrast; list what you removed and why
- config.toml equals the tokens; contrast of all pairs including disabled buttons
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 2: Antigravity Pro (implement)

```text
You implement phase 2 of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Apply the shared Spark theme of docs/specs/ui-spark-sync.md: tokens, shared CSS, sidebar, page header, step bar.

Allowed files (nothing else):
- .streamlit/config.toml
- ui/v2/theme_tokens.py, ui/v2/style_v2.css, ui/v2/style_v2.py, ui/style.css
- ui/v2/common.py (only page_header, the stepper, kpi_row, next_step_button, empty state)
- APP_v2.py (only the sidebar block)
- assets/research_ez_logo.svg, assets/research_ez_logo_dark.svg
- ui/v2/i18n*.py (new or changed labels only)

Acceptance criteria:
- no hex colour added outside theme_tokens.py and config.toml
- one step numbering everywhere, matching the sidebar; "Next step" on screen 1 goes to the Library
- disabled buttons readable in both themes
- no page logic changed; screen 4 keeps its layout

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ui/p2-theme cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 2: Codex Plus (review, read only)

```text
Review branch ui/p2-theme against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 2) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
CSS selectors exist in Streamlit 1.67 and do not hide controls; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 3a: Claude thread (tests first, then integration)

```text
Phase 3a of docs/archive/ui_spark_sync.md. First, on branch ui/p3a-scout, write failing AppTests / guard tests for:
- at 1366 x 768 at least 5 papers of the review table are visible and Save stays visible (FB-147)
- one progress display per job, one close control per dialog (FB-146)
- popup forms readable in dark theme (FB-153)
- agent role titles match their duties in three languages; ui/v2/i18n_scout.py may change only sc_role_* (FB-154)
- no change to core/, to state keys or to the graph
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 3a: Antigravity Pro (implement)

```text
You implement phase 3a of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Screen 1 (hub, idea chat, field search, history, locked, review table, popups): apply the spec. Layout and look only.

Allowed files (nothing else):
- ui/v2/page_scout.py, ui/v2/scout_chat.py, ui/v2/bg_ui.py, ui/v2/pending_ui.py (layout only)
- ui/v2/style_v2.css (rules for .st-key-sc_* and the chat), ui/v2/i18n_scout.py

Acceptance criteria:
- at 1366 x 768 at least 5 papers of the review table are visible and Save stays visible (FB-147)
- one progress display per job, one close control per dialog (FB-146)
- popup forms readable in dark theme (FB-153)
- agent role titles match their duties in three languages; ui/v2/i18n_scout.py may change only sc_role_* (FB-154)
- no change to core/, to state keys or to the graph

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ui/p3a-scout cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 3a: Codex Plus (review, read only)

```text
Review branch ui/p3a-scout against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 3a) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
no state key or callback changed; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 3b: Claude thread (tests first, then integration)

```text
Phase 3b of docs/archive/ui_spark_sync.md. First, on branch ui/p3b-library, write failing AppTests / guard tests for:
- same page header style as the other screens
- filter labels fully visible at 1366 px in 3 languages; selected tab readable in dark (FB-152)
- hard-coded colours in page_scout_library.py replaced by CSS variables
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 3b: Antigravity Pro (implement)

```text
You implement phase 3b of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Screen 2 (Library dashboard, project view, paper dialog, citation expansion): apply the spec.

Allowed files (nothing else):
- ui/v2/page_scout_library.py (layout only)
- ui/v2/style_v2.css (rules for .st-key-ls_*), ui/v2/i18n*.py

Acceptance criteria:
- same page header style as the other screens
- filter labels fully visible at 1366 px in 3 languages; selected tab readable in dark (FB-152)
- hard-coded colours in page_scout_library.py replaced by CSS variables

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ui/p3b-library cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 3b: Codex Plus (review, read only)

```text
Review branch ui/p3b-library against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 3b) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
no change to what each button does; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 3c: Claude thread (tests first, then integration)

```text
Phase 3c of docs/archive/ui_spark_sync.md. First, on branch ui/p3c-reader, write failing AppTests / guard tests for:
- at 1366 x 768 at most two control rows above the page; less used controls move into one menu
- previous / next page also below the page (FB-135)
- columns in order 1, 2, 3; no internal names; the hint names only controls that exist (FB-149)
- highlight, translate, annotations and page memory keep working
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 3c: Antigravity Pro (implement)

```text
You implement phase 3c of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Screen 3 (Reader, PDF annotator, team dialog, synthesis table): apply the spec and cut the controls above the PDF.

Allowed files (nothing else):
- ui/v2/page_reader.py (layout only)
- components/pdf_annotator/frontend/index.html, reader.css, reader.js, components/pdf_annotator/__init__.py
- ui/v2/style_v2.css (rules for .st-key-rd_*, .st-key-rm_*), ui/v2/i18n*.py

Acceptance criteria:
- at 1366 x 768 at most two control rows above the page; less used controls move into one menu
- previous / next page also below the page (FB-135)
- columns in order 1, 2, 3; no internal names; the hint names only controls that exist (FB-149)
- highlight, translate, annotations and page memory keep working

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ui/p3c-reader cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 3c: Codex Plus (review, read only)

```text
Review branch ui/p3c-reader against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 3c) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
the component events and `last_handled_pdf_event_id` still work; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 3d: Claude thread (tests first, then integration)

```text
Phase 3d of docs/archive/ui_spark_sync.md. First, on branch ui/p3d-settings, write failing AppTests / guard tests for:
- Save / Check disabled while the field is empty (FB-151)
- Streamlit default placeholders replaced where Streamlit allows it; list the ones it does not (FB-150)
- keys are never displayed, logged or changed by the restyle
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 3d: Antigravity Pro (implement)

```text
You implement phase 3d of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Settings: apply the spec.

Allowed files (nothing else):
- ui/v2/page_settings.py, ui/api_settings.py (layout and button states only)
- ui/v2/style_v2.css, ui/v2/i18n*.py

Acceptance criteria:
- Save / Check disabled while the field is empty (FB-151)
- Streamlit default placeholders replaced where Streamlit allows it; list the ones it does not (FB-150)
- keys are never displayed, logged or changed by the restyle

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ui/p3d-settings cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 3d: Codex Plus (review, read only)

```text
Review branch ui/p3d-settings against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 3d) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
no change to how keys are read or saved; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 4a: Claude thread (tests first, then integration)

```text
Phase 4a of docs/archive/ui_spark_sync.md. First, on branch ux/p4a-scout-state, write failing AppTests / guard tests for:
- Save is disabled with zero ticks
- each search page keeps its own pending table; nothing is dropped without a question
- no second search starts while one runs
- an API failure shows a translated, dismissible message and keeps the criteria
- field search asks for the criteria once
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 4a: Codex Plus (implement)

```text
You implement phase 4a of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Fix FB-134, FB-139, FB-140, FB-144, FB-145 (Scout state and errors).

Allowed files (nothing else):
- ui/v2/page_scout.py, ui/v2/bg_ui.py, ui/v2/scout_chat.py, ui/v2/i18n_scout.py
- core/bg_jobs.py (only if a running-job check is needed)

Acceptance criteria:
- Save is disabled with zero ticks
- each search page keeps its own pending table; nothing is dropped without a question
- no second search starts while one runs
- an API failure shows a translated, dismissible message and keeps the criteria
- field search asks for the criteria once

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ux/p4a-scout-state cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 4a: Antigravity Pro (review, read only)

```text
Review branch ux/p4a-scout-state against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 4a) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
LangGraph interrupt / resume still works after an app restart; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 4b: Claude thread (tests first, then integration)

```text
Phase 4b of docs/archive/ui_spark_sync.md. First, on branch ux/p4b-keywords, write failing AppTests / guard tests for:
- the user sees the exact queries and can edit them before the search
- two keywords follow Hân's rule; a search that finds fewer than the minimum offers a broader one
- a sentence idea without an AI key gives at least two editable queries
- no UI text in core/ (event codes only)
- report result counts before / after for 3 example ideas (real OpenAlex only if Han allows it)
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 4b: Codex Plus (implement)

```text
You implement phase 4b of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Fix FB-136 and FB-142 (queries from the idea chat). Hân's decision on combined keywords: <paste>.

Allowed files (nothing else):
- core/scout_relevance.py, core/scout_agent.py, core/llm_speed_guard.py
- ui/v2/page_scout.py (keyword picker only), ui/v2/i18n_scout.py

Acceptance criteria:
- the user sees the exact queries and can edit them before the search
- two keywords follow Hân's rule; a search that finds fewer than the minimum offers a broader one
- a sentence idea without an AI key gives at least two editable queries
- no UI text in core/ (event codes only)
- report result counts before / after for 3 example ideas (real OpenAlex only if Han allows it)

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ux/p4b-keywords cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 4b: Antigravity Pro (review, read only)

```text
Review branch ux/p4b-keywords against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 4b) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
search stays broad and journal tiers still only rank; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 4c: Claude thread (tests first, then integration)

```text
Phase 4c of docs/archive/ui_spark_sync.md. First, on branch ux/p4c-reader, write failing AppTests / guard tests for:
- the no-key fallback is labelled as a raw excerpt, never "verified", and is not saved without approval
- the skip button text matches the state of the cell
- every Reader notice can be dismissed and does not shrink the PDF
Show me the test list and wait for my approval; then the tests are locked. After the implementer and reviewer
finish: check the diff stays inside the allowed files, run all tests, walk the screen in a real browser on a
throw-away database in VI / EN / zh-TW at 1366 x 768 (light and dark), update the handoff and the backlog,
and give me one set of PowerShell git commands.
```

### Phase 4c: Codex Plus (implement)

```text
You implement phase 4c of docs/archive/ui_spark_sync.md in the Research EZ repository (Streamlit 1.67, Python 3.14).

Task: Fix FB-148 and, once Han sends the screenshot, the rest of FB-134 on the Reader.

Allowed files (nothing else):
- services/reader_team_graph.py, core/llm_speed_guard.py (fallback only)
- ui/v2/page_reader.py, ui/v2/i18n*.py

Acceptance criteria:
- the no-key fallback is labelled as a raw excerpt, never "verified", and is not saved without approval
- the skip button text matches the state of the cell
- every Reader notice can be dismissed and does not shrink the PDF

Rules: read AGENTS.md and Research_Gap_Copilot_Handoff.md first. Work only on branch ux/p4c-reader cut from the
up-to-date main. Edit ONLY the allowed files; if you need another file, stop and say why. Never edit
ui/v2/page_litreview.py. Every UI text exists in Vietnamese, English and Traditional Chinese
(ui/v2/i18n*.py); no UI text in core/ or services/. Every widget has a key. Keep CRLF. Never read or print
.env; never commit .env, *.db, PDFs or exports/. Do not change or delete existing tests to make them pass;
if a test contradicts the spec, stop and report it. Do not push or merge. Commit message in English; stage
files by name.

Before you report: run  python -m pytest tests/test_repo_guards.py tests/test_ui_theme.py tests/test_ui_spark.py -q
and  python -m pytest tests eval -q  (a temporary database is used by the tests). Report: files changed, each
acceptance criterion met / not met, test output, what you did not try.
```

### Phase 4c: Antigravity Pro (review, read only)

```text
Review branch ux/p4c-reader against main in the Research EZ repository. Read AGENTS.md, docs/archive/ui_spark_sync.md
(phase 4c) and docs/specs/ui-spark-sync.md. Do not edit, commit or push.

Check: only the allowed files of the phase changed; each acceptance criterion, with file:line evidence;
a manual cell is never overwritten; all new text in 3 languages; every widget has a key; no screen 4 change.
Run  python -m pytest tests eval -q.

Report findings ordered by severity, each with a concrete way to reproduce. Say clearly: merge or do not merge.
```

### Phase 5: Claude thread (converge)

```text
Run phase 5 of docs/archive/ui_spark_sync.md: compare main with every acceptance criterion of phases 0-4 (met / not
met), re-run the click walk of docs/ux/flow_map.md in 3 languages, take light and dark screenshots, update the
flow map, backlog and handoff. Fix nothing without asking; list what is left for after Dec 15.
```
