<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/lockup_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/lockup_light.svg">
    <img src="assets/brand/lockup_light.svg" alt="Research EZ" width="360">
  </picture>
</p>

<h1 align="center">Research EZ</h1>

<p align="center">A local literature review assistant for PhD students: search with your approval, record evidence by PDF page, and export a comparison table.</p>

<p align="center">
  <img alt="Python 3.14" src="https://img.shields.io/badge/Python-3.14-3776AB">
  <img alt="Streamlit 1.67" src="https://img.shields.io/badge/Streamlit-1.67-FF4B4B">
  <img alt="LangGraph agents" src="https://img.shields.io/badge/LangGraph-agents-072F1F">
  <img alt="Licence AGPL-3.0" src="https://img.shields.io/badge/Licence-AGPL--3.0-blue">
  <img alt="Interface languages" src="https://img.shields.io/badge/UI-EN%20%7C%20VI%20%7C%20%E7%B9%81%E9%AB%94%E4%B8%AD%E6%96%87-B4F105">
</p>

<p align="center">
  <a href="#why-research-ez">Why</a> ·
  <a href="#four-step-tour">4-step tour</a> ·
  <a href="#quick-start-windows">Quick start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#cite">Cite</a> ·
  <a href="#course-context-ba5077">Course (BA5077)</a>
</p>

![The Scout agent team searching papers for a research idea](docs/images/scout-agents.png)

<p align="center"><em>A LangGraph agent team searches for papers and pauses twice: you choose the keywords, then you choose the papers.</em></p>

## Why Research EZ

- **Too much to read.** A first search returns far more papers than one student can check.
- **Different words for one idea.** A search for *quiet quitting* alone can miss studies that describe this behaviour in other words, such as work withdrawal or disengagement.
- **Summaries you cannot check.** A claim without a PDF page is hard to defend in front of an advisor.

For example, a PhD student may notice that many young employees in hybrid work do only what the job requires, yet do not resign. Research EZ turns that idea into search queries, lets the student choose the keywords and review the ranked papers, and saves the shortlist to a project. The student then records evidence from each PDF with its page and compares the papers in one table.

| | Research EZ | Cloud AI search tool | PDF reader and spreadsheet | Reference manager alone |
|---|---|---|---|---|
| PDFs and notes are stored | On your computer | Usually on the provider's servers | On your computer | Depends on sync settings |
| Read and export without an LLM key | Yes | Depends on the service | Yes | Yes |
| Table cells linked to PDF pages | Yes | Varies | Typed by hand | Varies |
| Journal tier labels in search | FT50, UTD24, AIS, ABDC, Norwegian register | Varies | Looked up by hand | Varies |
| Search waits for your approval | Twice, with LangGraph `interrupt()` and resume | Varies | No agent search | No agent search |

The other columns describe typical traits of a category, not any particular product.

## Four-step tour

### 1. Scout & Shortlist

Describe a research idea in plain words. The agents report each step; you choose the keywords and later the papers. The chat screenshots follow the quiet quitting example; the ranked list and later screenshots use a second topic, purchase intention.

![Ranked papers with journal tiers and the Keep selection](docs/images/scout.png)

<details>
<summary>More: the idea chat input</summary>

![Idea chat input with the four agents](docs/images/scout-chat.png)

</details>

### 2. Library

Selected papers are grouped into projects, with PDF status for each. You can also add your own PDFs.

![Two projects in the Library](docs/images/library.png)

### 3. Key Paper Reader

The Reader is manual: you select a passage in the PDF and assign it to a table column. Automatic reading is [frozen](docs/feature_wiring.md) for now.

![Passage selected in a PDF with the column menu open](docs/images/reader.png)

<details>
<summary>More: the note table</summary>

Each paper becomes one row of the note table.

![Note table with the six evidence columns](docs/images/matrix.png)

</details>

### 4. Refine & Export

Check empty cells and pages, then export to Excel, CSV (UTF-8), Markdown, BibTeX, RIS, JSON or a prompt pack.

![Export dialog with formats and columns](docs/images/export.png)

## Quick start (Windows)

1. Install Python 3.14 (the tested version):
   - Open [Python downloads for Windows](https://www.python.org/downloads/windows/), find the newest **Python 3.14** release and choose **Windows installer (64-bit)**. The large download button at the top of python.org may offer a newer version, so pick 3.14 from the list.
   - Run the installer, tick **Add python.exe to PATH** at the bottom of the first window, then choose **Install Now**.
2. On the GitHub page choose **Code → Download ZIP**. In your Downloads folder, right-click the ZIP and choose **Extract All**. Git is not needed for this.
3. Double-click **Install Research EZ.bat**. It creates `.venv`, installs the packages and opens the app. If Windows shows "Windows protected your PC", choose **More info → Run anyway**.

**No LLM API key is needed to read local PDFs and export tables.** No key at all is needed to open the app. Add keys later in **Settings** to use live search and AI assistance. If PowerShell blocks a script during manual setup, use the `Set-ExecutionPolicy` line below.

### Manual setup

Use these steps if you prefer typing commands.

1. Install Python 3.14 as in step 1 of the Quick start.
2. Get the code, in one of two ways:
   - **With Git:** install [Git for Windows](https://git-scm.com/install/windows), keeping the default options. The `git clone` command below downloads the code.
   - **Without Git:** download and extract the ZIP as in the Quick start, and skip the `git clone` and `cd` lines.
3. Open PowerShell. With the ZIP, open the extracted folder (the one that contains `requirements.txt`) in File Explorer, click the address bar, type `powershell` and press Enter. With Git, press the Windows key, type `PowerShell` and press Enter.
4. Check Python with the command below. It should print `Python 3.14` followed by a number. If it does not, close PowerShell and open it again, or run the Python installer again and tick **Add python.exe to PATH**.

```powershell
python --version
```

5. Run these lines one at a time:

```powershell
git clone https://github.com/hanhdm147/research-ez.git
cd research-ez
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run streamlit_app.py
```

If PowerShell still blocks `Activate.ps1`, skip that line and use `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then `.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py`.

After installing dependencies, you can also double-click **Research EZ v2.bat**. Run **Create Desktop Shortcut.bat** once if you want a desktop icon. The app opens in English; the sidebar language switch selects Vietnamese or Traditional Chinese. The `Set-ExecutionPolicy` line applies to that PowerShell window only and lets it run the activation script.

Open **Settings → API & models** to enter keys. The app saves them to a local `.env`. Keep this file private.

- Step 1 needs a free OpenAlex API key ([how to get one](https://help.openalex.org/api/authentication/)). Without it, live search and citation expansion stop.
- Use a Gemini or OpenRouter key for AI assistance. You can read a local PDF and fill the matrix manually without an LLM key.
- Tavily and Semantic Scholar keys are optional. Zotero web access requires a user ID and API key with permissions for the requested action.

## Configuration

[.env.example](.env.example) lists the application settings with blank values. Set the three `RESEARCH_EZ_*` overrides in PowerShell before launching. The launcher reads the process environment directly.

<details>
<summary>All settings</summary>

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

</details>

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

### Scout agent graph (LangGraph)

```mermaid
flowchart TB
    START((start)) --> intake
    intake --> K{{"confirm_keywords<br/>student approval 1"}}
    K --> C{{coordinator}}
    C <--> T[trend_finder]
    C <--> O[search_openalex]
    C <--> B[score_and_draft]
    C <--> H["human_review<br/>student approval 2"]
    C <--> N[snowball]
    C --> P[persist_library]
    P --> END((end))
```

The coordinator routes with plain Python, not the language model. Both approval nodes pause the graph with `interrupt()` and resume with `Command(resume=...)`. A SQLite checkpointer keeps a pending review after the app is closed ([code](core/scout_agent.py), [tests](tests/test_scout.py)). Without a Gemini or OpenRouter key the first approval is skipped, because there are no suggested keywords to choose from.

### AI in the app

| Part | Model or service | What it does |
|---|---|---|
| Human approval | LangGraph and SQLite | [Scout](core/scout_agent.py) pauses at keyword selection and shortlist review with `interrupt()`. Checkpoints let the workflow resume. |
| Language models | Gemini or OpenRouter | The [provider layer](core/llm.py) supports query refinement, short paper summaries and, in the older pipeline, structured extraction. Choose models in Settings or `.env`. Backup options include OpenAI, Anthropic, Groq and a custom endpoint. |
| Discovery | OpenAlex and Semantic Scholar | [Search](core/scout_search.py) retrieves candidates using services including [OpenAlex](core/openalex.py). [Journal tiers](core/journal_tiers.py) rank and label results. |
| Missing abstracts | Crossref, Semantic Scholar, Europe PMC, publisher page metadata and optional Tavily | The [enrichment service](core/abstract_enricher.py) checks alternative sources and distinguishes excerpts from abstracts. |
| Key Paper Reader | No language model | The student selects each passage and assigns it to a column. The [Reader team graph](services/reader_team_graph.py) is [frozen](docs/feature_wiring.md). |
| Older pipeline (hidden pages `/review`, `/gaps`, `/model`) | Language models, Python and NetworkX | [Relationship extraction](core/extract.py) with [quote checks](core/verify.py), [gap tools](core/gaps.py), and a [gap agent](core/agent.py) and [research model](core/research_model.py) that also ask for approval. Not part of the four steps. |
| Evaluation | Python and TF-IDF | The [harness](eval/run_eval.py) compares extractions with [answer keys](eval/gold/) (one of the three is still a draft). The [retrieval baseline](eval/baseline_rag.py) scores text in pure Python without a vector database. It has not been run against a real API for this comparison. |

## Local-first and privacy

- Your library, notes and PDFs are stored on your computer. API keys stay in a local `.env` file.
- Search queries go to the search services. When you use a language model, your idea text and paper abstracts go to the provider you configured, and the older extraction pages also send paper text.
- Zotero receives data only if you connect it and send papers.
- The official SCImago ranking file is never included or redistributed.

## Evaluation and limitations

| Check | Status |
|---|---|
| 10 test questions (targets: top-3 gap accuracy 80%, citation accuracy 90%, all card fields filled) | Not written or run, so the targets are unmeasured |
| Extraction answer keys | Three papers; two reviewed, one draft |
| TF-IDF retrieval baseline | Not run against a real API |
| Automated tests | Offline; real API calls are not exercised |
| Scout relevance check | Measures coverage of the search terms, not expert judgement |

In the [December Scout check](eval/results/scout_relevance_2026-12-05.md), all 25 top results for each of seven topics contained the anchor or a synonym in the title or OpenAlex abstract. This measures term coverage.

### Tests

Run these commands from the root in the activated environment.

```powershell
python -m pytest tests/test_repo_guards.py -q
python -m pytest tests eval -q
python scripts/smoke_test_langgraph.py
python eval/run_eval.py
```

The first two commands check repository rules and run the full offline suite, including Streamlit AppTests. The smoke test builds a small standalone LangGraph graph with a fake model to exercise rejection, revision and approval. The last command needs matching extracted papers and page text in the local database. It compares relationship rows with JSON answer keys in [eval/gold](eval/gold/), which also contains review CSVs. It reports core recall, precision, effect sign agreement and quote verification. These checks cannot establish whether a proposed gap is novel across the wider literature.

### Known limitations

- PDF.js loads from a CDN, so opening a PDF for the first time needs internet access.
- A missing first author can produce a generic BibTeX citation key.
- Some controls can retain the previous language after a language switch.
- Search quality depends on OpenAlex coverage.
- The 10 test questions have not been run, so accuracy is not measured.
- Fonts load from Google Fonts, so offline screens use fallback fonts.

See the [handoff](docs/handoff.md) for current checks and the [wiring inventory](docs/feature_wiring.md) for inactive features.

## Folder structure

```text
Research EZ/
├── streamlit_app.py             Streamlit entry point
├── launcher.py                  Windows startup and shortcuts
├── Install Research EZ.bat      First-time install and start
├── Research EZ v2.bat           Start the app
├── Create Desktop Shortcut.bat  Install the shortcut
├── requirements.txt             Python dependencies
├── .env.example                 Empty configuration template
├── .gitignore                   Local and private file exclusions
├── .gitattributes               Checkout and line ending rules
├── README.md                    Project overview and setup
├── CONTRIBUTING.md              How to contribute
├── .github/                     Issue and pull request templates, CI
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
│   ├── images/                  Demo screenshots
│   ├── proposal/                Course slides
│   └── specs/                   Feature specifications
├── eval/                        Evaluation scripts
│   ├── answer_keys/             Reference answers
│   ├── discovery/               Search evaluation inputs
│   ├── effect_labels/           Effect classification checks
│   ├── gap_benchmark/           Gap evaluation
│   ├── gold/                    Relationship answer keys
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

## Cite

```bibtex
@software{huynh_research_ez_2026,
  author  = {Huynh, Dang Minh Han},
  title   = {Research EZ},
  year    = {2026},
  date    = {2026-12-15},
  version = {0.1.0},
  license = {AGPL-3.0-only},
  url     = {https://github.com/hanhdm147/research-ez}
}
```

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). If Research EZ helps your review, a star or an issue with your feedback is appreciated.

## Course context (BA5077)

| Field | Details |
|---|---|
| Course number | BA5077 |
| Course name | 「AIoT產品發展實作」 AIoT Product Development |
| Instructors | 劉書銘, 陳炫碩 |
| Student | Huynh Dang Minh Han 黃鄧明欣, ID 115481602 |
| Programme | PhD student in Business Administration, National Central University |
| Assignment | Individual Assignment - AI Application Project |
| Proposal | [Original proposal (Nov 2026)](docs/proposal/Research_Gap_Copilot_Proposal-Huynh_Dang_Minh_Han.pptx), [updated proposal slides (18 Dec 2026)](docs/proposal/Research_EZ_Proposal-Huynh_Dang_Minh_Han.pptx) |

### Proposal vs delivery

| Original proposal | What was delivered |
|---|---|
| Chat copilot returning the top 3 gaps | Four-step review workflow. The gap agent remains on a hidden page. |
| Knowledge graph built with Graphify | NetworkX over approved rows |
| Orchestrator with Intake, Gap and Evidence agents | Scout coordinator with intake, trend, search, drafting, review and snowball nodes |
| Citation check with up to two retries | Kept in the older gap agent only |
| EXTRACTED and INFERRED edge labels, weakest-link rule | Not built |
| LangChain and pyvis | Not used; the app calls the model APIs directly |
| 6 to 10 preloaded papers | Live OpenAlex search and a personal library |
| Reviewer approves a gap note | The student approves keywords, papers and evidence |
| Demo video | Not made |

### Reflection

#### Problems I met and how I solved them

- I needed to catch drafts that cited the wrong page. I added quote checks and a side-by-side PDF view.
- A model could become unavailable during a review. I added backup providers and model settings.
- Missing references were hard to spot in a large table. I added filters for empty cells and missing pages.

#### What I learned

- I learned to test what happens when a user rejects an AI suggestion and resumes a workflow.
- I learned why a matching keyword alone cannot tell me whether a paper answers my question.

### How I used AI coding assistants

I used AI assistants for design, implementation and review. I chose the features, approved the specifications and test lists, and checked the app. [AGENTS.md](AGENTS.md) defines their roles. The answer keys in `eval/gold/` were drafted with AI from the PDF text; two are marked as reviewed and one is still a draft.

## Credits and licence

Huynh Dang Minh Han developed Research EZ as an individual BA5077 project at National Central University. See [LICENSE](LICENSE) for AGPL-3.0 terms and [CITATION.cff](CITATION.cff) for citation details. Agent artwork is credited in the [asset licence](static/agents/LICENSE-fluentui-emoji.txt). The official SCImago ranking file is never included.
