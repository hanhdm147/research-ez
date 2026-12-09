# Research EZ Scout

A local Streamlit app for PhD literature reviews. It is an AIoT Product Development Practice
course project at National Central University. The pilot topic is algorithm aversion and
human-algorithm collaboration.

## Four steps

1. **Scout & Shortlist** — Search OpenAlex with a LangGraph agent, rank results by journal tier,
   and choose which papers to keep.
2. **Library** — Organize saved papers into projects, attach PDFs, and find related papers through
   their citations.
3. **Key Paper Reader** — Read the PDF and review draft extractions of motivation, research
   questions, and hypotheses alongside their source pages.
4. **Lit Review & Gaps** — Build a literature table, review gaps identified by paper authors,
   draft a Gap Framing Card, and export the review.

## Setup and run on Windows

In PowerShell with Python 3.14:

```powershell
cd C:\path\to\research-gap-copilot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run APP_v2.py
```

Under **System** in the sidebar, open **Settings → API & models**. Add an **OpenAlex** key
for paper search and an **OpenRouter** or **Gemini** key for AI features. Settings saves keys
locally in `.env`. Use the language switch at the bottom of the sidebar to choose Vietnamese,
English, or Traditional Chinese.

## Tests

```powershell
python -m pytest tests/test_repo_guards.py -q
python -m pytest tests eval -q
python smoke_test_langgraph.py
```

The extraction evaluation uses `eval/run_eval.py` and hand-checked answer keys in `eval/gold/`.

## Project structure

- `APP_v2.py` and `ui/v2/` — Main entry point, pages, and translations. `APP.py` holds the classic tools.
- `core/` — Search, reading, evidence checks, gap analysis, and SQLite storage.
- `tests/` and `eval/` — pytest and Streamlit AppTest coverage, plus the evaluation harness.

See the [project handoff](Research_Gap_Copilot_Handoff.md) for the current state.
The project is licensed under [AGPL-3.0](LICENSE).

Huynh Dang Minh Han, PhD student in Business Administration, National Central University.
