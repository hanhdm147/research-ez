# AGENTS.md - Research EZ Scout

Rules for any AI coding agent working in this repository. Full state: `Research_Gap_Copilot_Handoff.md`
(read section 2i and section 7 first). Order of trust: code > handoff > guidebook > proposal.

## Run

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
python -m pytest tests eval -q        # 874 tests, about 7 min; must stay green before handing over
streamlit run APP_v2.py               # the app (3 screens: Scout, Reader, Lit Review)
python eval/scout_relevance.py        # real-API search relevance check (uses .env keys, costs cents)
```

## Rules

- **Three UI languages** (Vietnamese, English, Traditional Chinese). Every UI string lives in the i18n dicts
  (`ui/v2/i18n.py`, `ui/v2/i18n_scout.py`, `ui/v2/i18n_pending.py`, added with `add(key, vi, en, zh)`).
  `tests/test_app_v2.py` fails on a missing key.
- **No UI text in `core/`**: core code emits event codes + numbers (`ev_<code>` / `chat_<code>` keys translate them).
- **Done = wired in the UI + covered by a Streamlit AppTest.** `tests/test_feature_wiring.py` fails when a
  `core/*.py` module is neither imported by the app nor listed as FROZEN in `docs/feature_wiring.md`.
- **Every widget has a `key`.** Inside `st.dialog` (a fragment) use `if st.button(...): ...; st.rerun()`,
  not an `on_click` callback, to close or switch a dialog. Only one dialog may open per script run.
- **CRLF line endings** in every existing file (shell tools like `sed -i` may silently convert to LF).
- **Never commit** `.env`, `*.db`, PDFs or `exports/` (screenshots). Never print `.env`. Stage files by name,
  not `git add .`.
- **English** in the repository (code, comments, docs, commit messages). The user (Hân) reads Vietnamese in chat.
- **No invented model names, prices or APIs**; models come from `.env` via the Settings page.
- **Scope**: change only the files of the screen you work on; log user remarks in `docs/feedback_backlog.md`
  (FB-xx) and build them in one batch with a spec in `docs/specs/`.
- After each batch: update the handoff, run the full test suite, walk the real app on a throw-away DB.
- Post-Dec-15 ideas only (do not build now): `docs/roadmap_multidomain.md`.
