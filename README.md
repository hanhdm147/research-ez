# Research EZ

A local literature review assistant that helps PhD students shortlist papers, record evidence by PDF page and export a comparison table.

![The Scout agent team searching papers for a research idea](docs/images/scout-agents.png)

## Course information

| Field | Details |
|---|---|
| Course number | BA5077 |
| Course name | 「AIoT產品發展實作」 AIoT Product Development |
| Instructors | 劉書銘, 陳炫碩 |
| Student | Huynh Dang Minh Han 黃鄧明欣, ID 115481602 |
| Programme | PhD student in Business Administration, National Central University |
| Assignment | Individual Assignment - AI Application Project |
| Proposal | [Download the proposal slides](docs/proposal/Research_EZ_Proposal-Huynh_Dang_Minh_Han.pptx) |

## What it does and why

A PhD student may notice that many young employees in hybrid work do only what the job requires, yet do not resign. A search for *quiet quitting* alone can miss studies that describe this behaviour in other words, such as work withdrawal or disengagement. Research EZ turns the idea into search queries, lets the student choose the keywords and review the ranked papers, and saves the shortlist to a project. In the Reader, the student selects evidence from each PDF and assigns it to a table column with a page reference. Matrix Studio brings those notes together so the student can spot missing evidence, compare findings and export a table for discussion with an advisor.

## AI in the app

| Part | Model or service | What it does |
|---|---|---|
| Human approval | LangGraph and SQLite | [Scout](core/scout_agent.py) pauses at query selection and shortlist review with `interrupt()`. Checkpoints let the workflow resume. The [gap agent](core/agent.py) and [research model](core/research_model.py) also request approval. The [Reader team graph](services/reader_team_graph.py) is [frozen](docs/feature_wiring.md). The current Reader is manual. |
| Language models | Gemini or OpenRouter | The [provider layer](core/llm.py) supports query refinement and structured extraction. Choose models in Settings or `.env`. Backup options include OpenAI, Anthropic, Groq and a custom endpoint. |
| Discovery | OpenAlex and Semantic Scholar | [Search](core/scout_search.py) retrieves candidates using services including [OpenAlex](core/openalex.py). [Journal tiers](core/journal_tiers.py) rank and label results. |
| Missing abstracts | Crossref, Semantic Scholar, Europe PMC and optional Tavily | The [enrichment service](core/abstract_enricher.py) checks alternative sources and distinguishes excerpts from abstracts. |
| PDF evidence | Language models and Python | The [relationship extraction tools](core/extract.py) draft structured rows. [Quote checks](core/verify.py) and [grounding](core/grounding.py) help verify the text and PDF page before approval. |
| Research gaps | Python and NetworkX | The [graph](core/graph.py) and [gap tools](core/gaps.py) use approved relationships and confirmed variables. The student decides whether a pattern justifies a research question. |
| Evaluation | Python and TF-IDF | The [harness](eval/run_eval.py) compares extractions with [answer keys](eval/gold/) (one of the three is still a draft). The [retrieval baseline](eval/baseline_rag.py) scores text in pure Python without a vector database. It has not been run against a real API for this comparison. |

## Architecture

```mermaid
flowchart TB
    W["OpenAlex, LLM providers,<br/>Crossref, Semantic Scholar,<br/>Europe PMC, Tavily"] <--> S
    C[("scout_checkpoints.db<br/>agent state")] <--> S

    S["1. Scout & Shortlist"] --> L["2. Library"]
    L --> R["3. Key Paper Reader"]
    R --> M["4. Refine & Export"]
    M --> X["Excel, CSV, Markdown,<br/>BibTeX, RIS, JSON,<br/>prompt pack"]

    Z["Zotero (optional),<br/>OpenAlex citations"] <--> L
    P["PDF files<br/>(upload or open access)"] --> R

    S --> D[("research_gap.db<br/>shortlist, projects, notes")]
    L <--> D
    R <--> D
    D --> M
```

## Evidence

### 1. Scout & Shortlist

The student describes a research idea in plain words.

![Idea chat input with the four agents](docs/images/scout-chat.png)

The agents then work through the LangGraph steps and report each one. The student chooses the keywords and later the papers (two human approval points).

![The agent team chat showing each LangGraph step](docs/images/scout-agents.png)

![Ranked papers with journal tiers and the Keep selection](docs/images/scout.png)

### 2. Library

Selected papers are grouped into projects, with PDF status for each.

![Two projects in the Library](docs/images/library.png)

### 3. Key Paper Reader

The student selects a passage in the PDF and assigns it to a table column.

![Passage selected in a PDF with the column menu open](docs/images/reader.png)

Each paper becomes one row of the note table.

![Note table with the six evidence columns](docs/images/matrix.png)

### 4. Refine & Export

The table can be exported to Excel, CSV, Markdown, BibTeX, RIS, JSON or a prompt pack.

![Export dialog with formats and columns](docs/images/export.png)

### Proposal and evaluation

| Resource | What to look for |
|---|---|
| Proposal | [Course proposal (.pptx)](docs/proposal/Research_EZ_Proposal-Huynh_Dang_Minh_Han.pptx) |
| [Evaluation reports](eval/results/) | In the [December Scout check](eval/results/scout_relevance_2026-12-05.md), all 25 top results for each of seven topics contained the anchor or a synonym in the title or OpenAlex abstract. This measures term coverage. |

## Setup and run on Windows

Open PowerShell in the repository root with Python 3.14 installed.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run streamlit_app.py
```

After installing dependencies, you can also double-click **Research EZ v2.bat**. Run **Create Desktop Shortcut.bat** once if you want a desktop icon. Use the sidebar language switch to select English, Vietnamese or Traditional Chinese.

Open **Settings → API & models** to enter keys. The app saves them to a local `.env`. Keep this file private.

- Use an OpenAlex key for live paper searches and citation expansion.
- Use a Gemini or OpenRouter key for AI assistance. You can read a local PDF and fill the matrix manually without an LLM key.
- Tavily and Semantic Scholar keys are optional. Zotero web access requires a user ID and API key with permissions for the requested action.

## Configuration

[.env.example](.env.example) lists the application settings with blank values. Set the three `RESEARCH_EZ_*` overrides in PowerShell before launching. The launcher reads the process environment directly.

| Variable | Default | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | Unset | Key for OpenRouter requests. |
| `OPENROUTER_MODELS` | Automatic | Comma-separated model IDs. When empty, the app selects free models from the live API list. |
| `GEMINI_API_KEY` | Unset | Key for Gemini requests. |
| `GOOGLE_API_KEY` | Unset | Alias used when GEMINI_API_KEY is absent. |
| `GEMINI_MODEL` | Automatic | Preferred Gemini model. |
| `GEMINI_FALLBACK_MODEL` | Unset | Second Gemini model to try. |
| `GEMINI_USE_VERTEX` | 0 | Use 1 for Vertex AI and 0 for the Gemini Developer API. |
| `LLM_PRIMARY_PROVIDER` | Automatic | gemini or openrouter. The LLM layer uses Gemini when only its key is present and OpenRouter otherwise. |
| `LLM_BACKUP_PROVIDER` | Off | Optional backup service (openai, anthropic, groq, gemini, openrouter or custom). |
| `LLM_BACKUP_API_KEY` | Unset | Key for the selected backup service. |
| `CUSTOM_LLM_BASE_URL` | Unset | Base URL for a custom backup endpoint. |
| `CUSTOM_LLM_MODEL` | Unset | Model ID for that endpoint. |
| `OPENALEX_API_KEY` | Unset | Key for live OpenAlex searches and citation expansion. |
| `TAVILY_API_KEY` | Unset | Optional web search for trends and abstract enrichment. |
| `SEMANTIC_SCHOLAR_API_KEY` | Unset | Optional key for Semantic Scholar search. |
| `ZOTERO_USER_ID` | Unset | User ID for the optional Zotero web connection. |
| `ZOTERO_API_KEY` | Unset | Zotero web API key. Sending items needs write access. |
| `PAPER_SOURCE_DIRS` | Existing Downloads, Desktop and Documents folders | Folders to scan for papers, separated by semicolons. |
| `RESEARCH_EZ_WINDOW` | App window | Set to browser to open a browser tab. |
| `RESEARCH_EZ_PORT` | 8765 | Preferred launcher port. |
| `RESEARCH_EZ_LANG` | System language | Launcher messages in vi, en or zh. |

## Tests and evaluation

Run these commands from the root in the activated environment.

```powershell
python -m pytest tests/test_repo_guards.py -q
python -m pytest tests eval -q
python scripts/smoke_test_langgraph.py
python eval/run_eval.py
```

The first two commands check repository rules and run the full offline suite, including Streamlit AppTests. The smoke test uses a fake model to exercise rejection, revision and approval. The last command needs matching extracted papers and page text in the local database. It compares relationship rows with JSON answer keys in [eval/gold](eval/gold/), which also contains review CSVs. It reports core recall, precision, effect sign agreement and quote verification. These checks cannot establish whether a proposed gap is novel across the wider literature.

## Folder structure

```text
Research EZ/
├── streamlit_app.py             Streamlit entry point
├── launcher.py                  Windows startup and shortcuts
├── Research EZ v2.bat           Start the app
├── Create Desktop Shortcut.bat  Install the shortcut
├── requirements.txt             Python dependencies
├── .env.example                 Empty configuration template
├── .gitignore                   Local and private file exclusions
├── .gitattributes               Checkout and line ending rules
├── README.md                    Course overview and setup
├── LICENSE                      AGPL-3.0 terms
├── CITATION.cff                 Citation metadata
├── AGENTS.md                    Project rules and AI roles
├── CLAUDE.md                    Additional assistant instructions
├── .streamlit/                  Local interface configuration
├── assets/                      Icons and artwork
│   └── brand/                   Research EZ identity
├── components/                  Browser components
│   └── pdf_annotator/           PDF display and selection
├── config/                      Effect, queue and table rules
├── core/                        Search, storage, extraction and gap analysis
├── data/                        Journal ranks and local runtime data
├── docs/                        Handoff, guidebook and change log
│   ├── archive/                 Earlier documents
│   ├── images/                  Demo screenshots
│   ├── proposal/                Course slides
│   ├── research/                Research notes
│   ├── specs/                   Feature specifications
│   └── ux/                      Usability notes
├── eval/                        Evaluation scripts
│   ├── answer_keys/             Reference answers
│   ├── discovery/               Search evaluation inputs
│   ├── effect_labels/           Effect classification checks
│   ├── gap_benchmark/           Gap evaluation
│   ├── gold/                    Relationship answer keys
│   ├── output/                  Extraction snapshots
│   ├── questions/               Evaluation questions
│   ├── reference/               Reference tables
│   └── results/                 Saved reports
├── prompts/                     Model instructions
├── scripts/                     Maintenance and smoke tests
├── services/                    Reader workflows and matrix storage
├── static/                      Static resources
│   └── agents/                  Agent images and attribution
├── tests/                       Unit and Streamlit AppTests
│   └── fixtures/                Test data
└── ui/                          Shared widgets and embedded classic tools
    └── v2/                      Pages, styles and translations
```

## Reflection

### Problems I met and how I solved them

- I needed to catch drafts that cited the wrong page. I added quote checks and a side-by-side PDF view.
- A model could become unavailable during a review. I added backup providers and model settings.
- Missing references were hard to spot in a large table. I added filters for empty cells and missing pages.

### What I learned

- I learned to test what happens when a user rejects an AI suggestion and resumes a workflow.
- I learned why a matching keyword alone cannot tell me whether a paper answers my question.

## How I used AI coding assistants

I used AI assistants for design, implementation and review. [AGENTS.md](AGENTS.md) defines their roles. The answer keys in `eval/gold/` were drafted with AI from the PDF text; two are marked as reviewed and one is still a draft.

## Known limitations

- PDF.js loads from a CDN, so opening a PDF for the first time needs internet access.
- A missing first author can produce a generic BibTeX citation key.
- Some controls can retain the previous language after a language switch.

See the [handoff](docs/handoff.md) for current checks and the [wiring inventory](docs/feature_wiring.md) for inactive features.

## Credits and licence

Huynh Dang Minh Han developed Research EZ as an individual BA5077 project at National Central University. See [LICENSE](LICENSE) for AGPL-3.0 terms and [CITATION.cff](CITATION.cff) for citation details. Agent artwork is credited in the [asset licence](static/agents/LICENSE-fluentui-emoji.txt). The official SCImago ranking file is never included.
