# CLAUDE.md – Research EZ

Instructions for Claude when working in this repository. Keep this file short; the full current state is in `Research_Gap_Copilot_Handoff.md`, the design in `Research_Gap_Copilot_Guidebook.md`.

## Start of every session

1. Read `Research_Gap_Copilot_Handoff.md` (section 7 = next steps).
2. Order of trust when sources disagree: **code > handoff > guidebook > proposal (.pptx)**.

## What this is

Research EZ Scout (since 04/12/2026; earlier names: Research EZ, Research Gap Copilot, Research IZ) is a local Streamlit app on Windows. It opens on three screens: **Scout & Shortlist** (LangGraph scout agent over OpenAlex, journal tiers, human review), **Key Paper Reader** (one LLM call per paper, page-verified Motivation / RQ / Hypotheses / Limitations / Future research) and **Lit Review & Gaps** (table, author-stated gap leads, Gap Framing Card, exports). The older pipeline, still in the code behind hidden pages, turns papers into **tested relationships (X → Y)**, checks every quote against the PDF page, lets the user review and normalize variables, then builds a knowledge graph and a gap map. Step 6 (gap-finding agent with LangGraph) is in progress. Course project: working and measurable beats perfect.

## Commands (Windows PowerShell)

A new PowerShell window opens in `C:\WINDOWS\system32`, so always start with `cd`:

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -r requirements.txt
python -m pytest tests eval -q        # all tests (currently 816)
python smoke_test_langgraph.py        # LangGraph interrupt/resume check, no API needed
streamlit run APP_v2.py               # run the app (APP.py alone: the classic 7-tab interface)
python eval/run_eval.py               # extraction harness against eval/gold/
```

## Code map

- `APP_v2.py` + `ui/v2/` – the interface: `page_scout.py`, `page_reader.py`, `page_litreview.py`, `page_settings.py` (older screens are hidden pages); texts in `ui/v2/i18n.py` and `ui/v2/i18n_scout.py`.
- Scout core: `core/scout_agent.py` (LangGraph), `core/scout_search.py` (OpenAlex search, ranking, snowball), `core/journal_tiers.py` (tiers, SJR upload, quartile estimate), `core/scout_store.py` (tables), `core/reader.py`, `core/grounding.py` (sentence ids, quote repair), `core/pdf_view.py`, `core/framing.py` (gap framing, exports).
- `APP.py` – the classic 7-tab UI and its strings; its sections are embedded in the screens by `ui/classic_embed.py` (`_show(section)`). `ui/api_settings.py` – API keys and models.
- `core/db.py` – every SQLite table (`papers`, `pages`, `relationships`, `variables`, `constructs`, `families`, `candidates`, `approved_gaps`, `research_models`); `init_db()` adds missing tables/columns. `DB_PATH` is a module variable.
- `core/extract*.py` – extraction: prompt v5.0 (`PROMPT_VERSION` in `extract_common.py`: design → hypothesis list → rows), OpenRouter `:free` models first, then Gemini; `core/extract_check.py` = deterministic self-check before saving.
- `core/llm.py` – `ask_json()` for short JSON questions, same provider chain, answer checked with a Pydantic schema.
- `core/verify.py` – quote check: VERIFIED / PAGE_FIXED / UNVERIFIED.
- `core/normalize.py` – variable → construct + polarity; construct families. `core/norm_review.py` (baskets, synonym pairs), `core/norm_store.py` (side DB `<db>_norm.db`, keep-apart pairs), `core/norm_jobs.py` (AI job worker), `core/cleanup.py` (orphans, backups in `data/backups/`).
- `core/graph.py`, `core/gap_map.py` – graph from approved relationships and confirmed variables; gap map grid.
- `core/gaps.py` – deterministic gap finders (types 1, 2, 3, 5, 6 theoretical, 8); `core/theory.py` merges theory names across papers. `core/research_model.py` – approved gap → research model (evidence per hypothesis, suggestions, add / drop, Excel / Word).
- `core/openalex.py` – citation snowballing from a DOI.
- `eval/` – harness, answer keys (`eval/gold/`), results. `tests/` – pytest + Streamlit AppTest.

## Rules

- **English in the repository:** docs, code comments, docstrings, commit messages and the handoff are written in English (the advisor reads English). Replies to the user in chat are in Vietnamese, with technical terms in English.
- **Three UI languages:** every text shown in the UI must exist in all 3 language dicts in `APP.py` (`"🇻🇳 Tiếng Việt"`, `"🇬🇧 English"`, `"🇹🇼 繁體中文"`). New groups of strings go in a `*_TEXT` dict that is merged into `LANGUAGES`.
- **No UI text in `core/`:** processing code only sends event codes + numbers with `emit(on_status, "code", **params)`; `APP.py` translates them (keys `ev_*`).
- **Streamlit:** every widget needs a `key` (labels change with the language); `st.tabs` keeps `key="main_tab"`; keep the layout stable while a job runs.
- **Deterministic gaps:** the LLM only reads papers and writes text. Gaps must come from Python functions over the graph, and every gap needs user approval (`interrupt()`). Only `approved = 1` relationships and `confirmed` variables are used.
- **Page numbers** are always PDF page numbers.
- **No hard-coded model names:** models are chosen in the sidebar and saved to `.env`. Never invent model names, prices or library usage; check the official docs first.
- **Secrets and data:** never print or copy `.env`; never commit `.env`, `*.db` or PDFs (see `.gitignore`).
- Keep CRLF line endings in existing files.

## Definition of done (Hân, 04/12/2026)

- A feature is done only when it is **reachable in the UI** (3 languages) and **covered by an AppTest**. Never leave UI wiring as a "follow-up". `tests/test_feature_wiring.py` fails when a `core/*.py` module is neither imported from `APP_v2.py` / `APP.py` nor listed with a reason in the FROZEN table of `docs/feature_wiring.md`. Each batch summary has a "wired vs frozen" table.
- After each milestone and at the end: **run the real app in a browser** on a throw-away DB and walk the flow as a first-time PhD student (topic → shortlist → read → table → gap card → export). Fix the obvious issues; for real design questions give Hân a ready-to-paste prompt for an external AI, with screenshots in `exports/` (git-ignored).

## How to work with the user

- **Feedback backlog:** log every UI or accuracy remark from the user in `docs/feedback_backlog.md` (FB-xx), then implement the open items together in one batch, not one by one.
- One small step at a time: say what the step does and its completion criteria, then wait for approval before coding.
- Deliver complete, runnable code; say which files are NEW and which are REPLACED.
- Test before delivering: pytest, Streamlit AppTest, a temporary DB (set `db.DB_PATH` to a temp file, as the tests do) or a copy of `research_gap.db`. Say clearly what was not tested with the real APIs.
- When the user sends an error, explain the cause in simple words first, then fix it.
- Prefer improving the extraction prompt over adding manual steps for the user.
- After each finished step: update `Research_Gap_Copilot_Handoff.md` (in English) and give the git commands with an English commit message:
  ```powershell
  git add .
  git commit -m "Step 6a: gap query functions"
  git push
  ```
