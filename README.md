# Research EZ

A local Streamlit app that helps PhD students do a literature review and find research gaps, with a citation for every claim.

Most literature tools treat **one paper as one row**. Research EZ treats **one tested relationship (X → Y) as the basic unit**: which paper tested it, how each variable was measured, what the result was, and the exact quote and page. Once variable names are normalized into standard constructs, gaps are **counted from the data in Python**, not invented by the AI. Every AI output is checked against the PDF text and approved by the user.

Course project for *AIoT產品發展實作* (AIoT Product Development Practice, NCU, Fall 2026). Pilot topic: algorithm aversion / human-algorithm collaboration.

## Status

| Step | Feature | Status |
|---|---|---|
| 1 | Load papers (PDF, DOI required) and find more papers with OpenAlex citation snowballing | ✅ |
| 2 | AI extraction of tested relationships + automatic quote check against the PDF page | ✅ |
| 3 | Variable normalization: raw variable → standard construct, with polarity and construct families | ✅ |
| 4 | Review table: edit, approve, see the quote highlighted on its page | ✅ |
| 5 | Knowledge graph (NetworkX) + **gap map** (Plotly grid of construct pairs) | ✅ |
| 6 | Gap-finding chat agent (LangGraph, reviewer approval with `interrupt()`), critic agent, gap → research model | ⏳ in progress |

Details: `Research_Gap_Copilot_Handoff.md` (current state) and `Research_Gap_Copilot_Guidebook.md` (design).

## Setup (Windows, PowerShell)

```powershell
cd C:\path\to\research-gap-copilot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env    # then fill in your API keys in .env
```

If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.

API keys (all can be entered in the app's sidebar, which saves them to `.env`):
- **OpenRouter** (main LLM provider; only free `:free` models are used)
- **Gemini** (fallback LLM provider)
- **OpenAlex** (free key, for finding papers)

## Run

```powershell
streamlit run APP.py
```

The interface is available in Vietnamese, English and Traditional Chinese (language bar at the top).

## Tests

```powershell
python -m pytest tests eval -q
python smoke_test_langgraph.py
```

Extraction quality is measured with `eval/run_eval.py` against hand-checked answer keys in `eval/gold/`.

## Project structure

```
APP.py          Streamlit interface (7 tabs)
core/           extraction, quote check, database, normalization, OpenAlex, graph, gap map
eval/           evaluation harness, answer keys, results
tests/          automated tests (pytest + Streamlit AppTest)
```

## Not in this repository

- `.env` (API keys), the SQLite database (`*.db`) and the PDFs in `data/papers/` are kept local only (see `.gitignore`). The database stores page text from copyrighted papers.

## License

Research EZ Scout is free software for students and researchers, released under the
**GNU Affero General Public License v3.0** (AGPL-3.0); the full text is in [`LICENSE`](LICENSE).
The app uses PyMuPDF, which is licensed under the AGPL-3.0 (or a paid Artifex licence), so the app
keeps the same licence: you may use, change and share it for free, and anyone who shares a changed
version, or runs one as a web service for others, must publish its source code under the AGPL-3.0 too.
There are no commercial plans.

## Author

Huynh Dang Minh Han, PhD student in Business Administration, National Central University (Taiwan).
