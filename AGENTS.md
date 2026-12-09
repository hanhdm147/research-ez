# AGENTS.md - Research EZ Scout

The one rule file for every coding agent. Local Streamlit app on Windows (`.venv`, Python 3.14) for PhD
students doing a literature review. Course project: working and measurable beats perfect.
Before working, read `Research_Gap_Copilot_Handoff.md` (section 7 = next steps).
Order of trust: code > handoff > guidebook > proposal.
Only when needed: `docs/handoff_history.md`, `docs/feedback_archive.md` (finished work).

## Run (PowerShell)

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
python -m pytest tests/test_repo_guards.py -q   # repo rules, seconds
python -m pytest tests eval -q                  # all tests; green before handing over
python eval/run_eval.py                         # extraction accuracy against eval/gold/
python smoke_test_langgraph.py                  # LangGraph interrupt/resume, no API
streamlit run APP_v2.py                         # APP.py = classic tools, embedded by APP_v2
```

## Product decisions (change only if Hân says so)

- Core workflow has four steps: Scout & Shortlist, Library, Key Paper Reader, and Lit Review & Gaps.
- Agent flows use LangGraph; human approval before anything is accepted.
- Search stays broad; journal tiers rank and badge results (`core/journal_tiers.py`).
- The official SCImago (SJR) file is never committed or redistributed.
- The LLM reads and writes text; gaps come from Python over `approved = 1` rows and confirmed variables.
- Page numbers are PDF page numbers. Prefer a better prompt to more manual steps for the user.

## Agent roles

- Gemini handles specifications and design. It has no repository write access.
- Codex implements the approved work.
- Antigravity performs read-only review.
- Claude owns locked tests, prompts, verification, and integration.
- One agent may write to a folder at a time.

## Code rules

- Every UI text exists in Vietnamese, English and Traditional Chinese.
- No UI text in `core/`: emit event codes + numbers, the UI translates them.
- Every widget has a `key`. In `st.dialog` close with `if st.button(...): ...; st.rerun()`; one dialog per run.
- `st.tabs` keeps its `key` (`main_tab`); keep the layout stable while a job runs.
- Done = reachable in the UI + covered by a Streamlit AppTest, else FROZEN in `docs/feature_wiring.md`.
- No invented model names, prices or APIs (check official docs); models come from `.env` via Settings.
- Never print `.env` or copy its content anywhere; never commit `.env`, `*.db`, PDFs or `exports/`.
- Everything in the repository is in English. Chat with Hân in Vietnamese, technical terms in English.

## Working with Hân (PhD student, basic Python)

- A new chat with no task yet: read the handoff, compare it with the code, summarize the state in 5 lines,
  propose the first item of section 7; no code in that message.
- One small step: state it and its completion criteria, wait for approval, then code.
- UI / accuracy remarks go to `docs/feedback_backlog.md` (FB-xx), built later as one batch with a spec in
  `docs/specs/`; Hân approves spec and test list together before coding.
- Change only what the task needs.
- Test on a temporary DB (`db.DB_PATH`); say what was not tried with real APIs. For errors, explain the
  cause in plain words first.
- After each milestone and at the end of a batch: walk the real app in a browser on a throw-away DB as a
  first-time PhD student (topic, shortlist, read, table, gap card, export) and fix the obvious issues.
- After a step or batch: update the handoff, report files NEW / REPLACED and "wired vs frozen".
- Real UI design questions: give Hân a ready-to-paste prompt for an external AI, screenshots in `exports/`.
- Post-Dec-15 ideas are not built now: `docs/roadmap_multidomain.md`.
- One commit per finished step or batch, English message. Give PowerShell commands (start with the `cd`
  above); stage files by name, never `git add .`.
