# Research Gap Copilot – Guidebook

This guidebook records the original design.
See the [Project Handoff](Research_Gap_Copilot_Handoff.md) for the current state.

*Version 0.2 · 14/11/2026 · based on Gemini's design report, checked and revised*
*(English translation, 01/12/2026. The project is now called **Research EZ**. For the current state, read `Research_Gap_Copilot_Handoff.md`; when they disagree: code > handoff > guidebook.)*

> **Changes from v0.1:** Graphify dropped; 3 creative features added: **Gap map** (Step 5), **Critic agent that checks novelty** and **From gap to research model** (Step 6); **"Time Machine"** added to the evaluation (section 9).

---

## 0. How to use this guidebook

**Working principles**

1. **Don't rush the code.** Each step has 4 parts: *goal → input/output → method → completion criteria*. Move to the next step only after the current step meets its criteria.
2. **Make it work first, make it pretty later.** Every step has a minimum version (MVP) and upgrades for later.
3. **Small, checkable data.** Always test on 2–3 papers you have read carefully, because you know the right answers yourself.
4. **Each step ends with a review:** you send results, screenshots or errors; I review them and update the guidebook.

**Symbols used in this document**
- ✅ Completion criteria
- ⚠️ Common trap
- 🎓 Skill you learn (useful for the USI project)
- ❓ Decision you need to make

---

## 1. Overview

### 1.1 What the app does (one sentence)

The user uploads papers → AI extracts a **literature review table** (like your Notion table) → the user reviews it → the system builds a **knowledge graph** from the table → the user **chats with the AI to find research gaps**; every gap has citations and must be approved before it is saved.

### 1.2 Core idea (what is different from existing tools)

Tools like Elicit or SciSpace treat **one paper as one row**. Your app treats **one tested relationship as the basic unit**:

> *Paper P tests X → Y (Y measured by ROA), positive result, System GMM, Vietnam sample 2010–2020, moderated by W.*

One paper can have 5–10 such relationships. Once variable names are normalized, we can count *which relationships nobody has tested, where they were tested, and what the results were*. Gaps are **computed from the data**, not "invented" by the AI.

### 1.2b The project's three creative features

| Feature | Question it answers | Step |
|---|---|---|
| 🗺️ **Gap map** | "Overall, where has nobody done research yet?" | 5 |
| 🕵️ **Critic agent (novelty check)** | "Is this gap really new, or has someone outside my set of papers already done it?" | 6 |
| 🧩 **From gap to research model** | "I have a gap; what do my model and hypotheses look like?" | 6 |

In addition, the **"Time Machine"** (section 9) is used to show that the system works: use only papers before a chosen year, then check whether the gaps found are what later papers actually did.

### 1.3 Six-step architecture

```
 [1] Load papers ──► [2] AI extraction ──► [3] Normalize variables ──► [4] User reviews table
   PDF / .bib          (2 passes + quote       (merge "FO" =                (edit cells, export Excel)
                        check)                  "Foreign Ownership")               │
                                                                                    ▼
                       [6] Chat for gaps ◄──────────────── [5] Build knowledge graph
                        Gap Agent ⇄ Critic agent               NetworkX, from the reviewed table
                        (checks OpenAlex) → reviewer approves   + 🗺️ Gap map
                        → 🧩 research model + hypotheses
```

**Most important principle:** the **probabilistic** part (the LLM reads papers) and the **deterministic** part (counting, querying the graph with Python) are kept apart. The LLM only reads and writes; gap finding is based on counts that you can check.

### 1.4 Technology (all in Python)

| Part | Tool | Role |
|---|---|---|
| Interface | **Streamlit** | Upload, editable table (`st.data_editor`), chat, approve button |
| PDF reading | **PyMuPDF** | Get the text page by page to check quotes |
| LLM | Gemini Flash or GPT mini (via API) | Read PDFs, structured extraction |
| Data schema | **Pydantic** | Force the LLM to return the right format |
| Quote check | **rapidfuzz** | Compare the quote with the real text on the page |
| Storage | **SQLite** | Data tables, review results |
| Graph | **NetworkX** (+ PyVis for drawing) | Build the graph, run gap queries |
| Agent | **LangGraph** (+ LangChain) | Orchestration, `interrupt()`, checkpointer |
| Metadata | bibtexparser / rispy | Read .bib/.ris files from Zotero |
| Novelty check | **OpenAlex API** (free; Semantic Scholar API as backup) | Find papers outside the user's data set |
| Charts | Plotly (heatmap) + Graphviz (model diagram) | Gap map, research-model diagram |

### 1.5 What I changed from Gemini's report

| Point | Gemini's report | My proposal | Reason |
|---|---|---|---|
| **Graphify** | Drop it, only borrow the idea | **Agree to drop** | The goal is creativity; Graphify is not required. We still borrow the EXTRACTED/INFERRED label idea (quote verified or not) |
| **Creativity** | None yet | Add the 3 features in section 1.2b | Makes the project different from existing tools |
| **4-week plan** | All 6 steps + evaluation | Plan **6 weeks**, or cut Step 3 to a simple version | You have basic Python; the report's 4-week plan is very tight |
| **Variable normalization** | Embedding + clustering + LLM + user | MVP: **LLM suggests + user confirms**. Embedding later | Fewer parts, same idea |
| **Model names and prices** | Gemini 2.5 Flash, 2026 prices | Check prices and model names again at the start | The report gives several different prices |
| **Pilot topic** | Corporate governance | ❓ You choose: corporate governance (Notion table) **or** algorithm aversion (course deck) | Affects the test papers and the variable dictionary |

---

## 2. Step 0 — Preparation

**Goal:** a working environment, a set of test papers and hand-written answer keys.

**Tasks**
1. Install Python 3.11+, create a virtual environment, install the libraries in section 1.4.
2. Get an API key (Gemini or OpenAI), keep it in a `.env` file, **never push it to GitHub**.
3. Create a GitHub repo with this structure:
   ```
   research-gap-copilot/
   ├── app.py                 # Streamlit, 4 tabs
   ├── core/
   │   ├── ingest.py          # Step 1
   │   ├── schema.py          # Pydantic models
   │   ├── extract.py         # Step 2
   │   ├── verify.py          # quote check
   │   ├── normalize.py       # Step 3
   │   ├── db.py              # SQLite
   │   ├── graph_builder.py   # Step 5
   │   ├── gap_queries.py     # 8 gap functions
   │   ├── gap_map.py         # 🗺️ gap map
   │   ├── novelty.py         # 🕵️ critic agent (OpenAlex)
   │   ├── model_builder.py   # 🧩 diagram + hypotheses
   │   └── agent.py           # Step 6, LangGraph
   ├── data/papers/           # test PDFs (do not push if copyrighted)
   ├── eval/gold/             # hand-written answer keys
   └── README.md
   ```
4. Pick **3 papers you have read carefully** and **fill in the table by hand** for them (using the schema in Step 2). This is the "gold answer" for testing.

✅ **Done when:** `smoke_test_langgraph.py` runs; you have 3 PDFs and 3 hand-written answer tables.
⚠️ For the first test, don't pick papers that are very long or have rotated regression tables.
🎓 Environment management, keeping API keys secret, project structure.

---

## 3. Step 1 — Load papers

**Goal:** each paper has a record with metadata + text page by page.

| Input | Output |
|---|---|
| PDF file, or a .bib/.ris file exported from Zotero | Table `papers` (id, citekey, title, authors, year, journal, doi) + `pages` (paper_id, page_number, text) |

**Method**
- Metadata comes from .bib/.ris (bibtexparser/rispy). If there is only a PDF, let the LLM read page 1 in Step 2.
- Use PyMuPDF to read **each page** and save the text with its page number. This is the "ground truth" for checking quotes later.

✅ **Done when:** you upload 3 PDFs and can see the text of any page in the app.
⚠️ The PDF page number can differ from the page number printed in the paper (because of a cover page). Rule: **always use the PDF page number**, and say so in the README.
🎓 File reading, basic SQLite.

---

## 4. Step 2 — AI extraction (the hardest and most important step)

**Goal:** each paper gives **1 row of general information + N rows of tested relationships**; every cell has a page number and a quote.

### 4.1 Data schema: two levels

**Paper level (`PaperInfo`)**: context, sample, country, period, method, base theory, control variables, limitations, future research directions.

**Relationship level (`TestedRelationship`, many rows per paper)**:

| Field | Example |
|---|---|
| iv (independent variable) | Board Size |
| iv_measure | Number of board members (log) |
| dv (dependent variable) | Firm Performance |
| dv_measure | ROA / Tobin's Q |
| mediator / moderator | — / CEO Duality |
| estimator | System GMM |
| result_sign | positive / negative / not_significant / nonlinear |
| is_main_or_robustness | main |
| hypothesis_id | H1 |

Each important field has the form `{value, page, quote}`.

### 4.2 Two-pass process

1. **Pass 1A:** extract general information (from the data, method and conclusion sections).
2. **Pass 1B:** extract the relationships (from the hypotheses and the **regression result tables**).
3. **Deterministic check:** use rapidfuzz to compare the quote with the text of that page (similarity ≥ 85). If it is one page off, fix it automatically; if it is not found, label it **UNVERIFIED** (yellow).
4. **Pass 2 (critic):** ask the LLM 2–3 check questions: *is this relationship from the literature review (another paper) rather than this paper's own results? Does the result sign match the stars in the table?*

✅ **Done when:** on 3 test papers, compared with the hand-written answers, **≥ 85% of relationships are correct** and **≥ 90% of quotes match the page**. Record each error in 5 types: missed / wrong column / invented / wrong level of detail / wrong sign.
⚠️ Biggest trap: the LLM takes results of a **cited paper** from the literature review and treats them as results of the paper being read.
⚠️ Regression tables with many columns (Model 1–6): decide whether to take the main model or all of them.
🎓 Structured output, prompt engineering, accuracy evaluation. This is a direct skill for USI phase 1 (extracting requirements from documents).

❓ **Decision:** Gemini or OpenAI? Gemini reads PDFs directly (including tables); OpenAI needs the PDF turned into text or images first.

---

## 5. Step 3 — Normalize variable names

**Goal:** each concept has only one standard name, but **different things are not merged by mistake**.

**Two errors to avoid** (Larsen & Bong, 2016):
- **Jangle:** two different names for the same thing ("FO" = "Foreign Ownership") → must be **merged**.
- **Jingle:** the same name for different things ("performance" measured by ROA is different from "performance" measured by Tobin's Q) → keep them apart at the **measure** level.

**Two-level model:** `Construct` (concept: Firm Performance) ← `Measure` (measure: ROA, ROE, Tobin's Q).

**Method (MVP)**
1. Prepare a **base dictionary** of about 30–50 concepts for the pilot topic (you write it yourself; this is also your expert knowledge).
2. The LLM suggests which concept in the dictionary a variable belongs to, or whether it is a new concept.
3. Show a confirmation table: `[Original name in the paper] → [Standard concept] → [Measure]`. The user ticks to agree, renames or splits.
4. *(Later upgrade)* Use embeddings + clustering to suggest merges when there are many papers.

✅ **Done when:** on 3 papers, every variable has a concept; ROA, ROE and Tobin's Q are **not merged** into one.
🎓 Ontology, entity resolution. This is the core problem of every knowledge-graph system.

---

## 6. Step 4 — User reviews the table

**Goal:** a Notion-like editable table that is the **official data source** for all later steps.

**Method**
- "Papers" tab: one row per paper (like your Notion table), with a reading-status column.
- "Relationships" tab: one row per relationship, filtered by paper. The `result_sign` column is a dropdown.
- UNVERIFIED cells are yellow. Clicking one shows the quote and the text of that page.
- "Approved" column (checkbox). **Only approved rows go into the graph.**
- Button to export a multi-sheet Excel file.

✅ **Done when:** you edit a cell, reload the page and the change is still there; you can export an Excel file.
⚠️ `st.data_editor` does not save by itself: you must write the changes to SQLite yourself.
🎓 Human-in-the-loop design.

---

## 7. Step 5 — Build the knowledge graph

### 5A. Main graph (NetworkX, from the reviewed table)

**Two layers:**
- **Detailed layer:** each approved relationship is a `Test` node, linked to Paper, Construct (IV/DV/mediator/moderator), Measure, Context (country, period), Method.
- **Summary layer:** an `X → Y` edge between two Constructs, with the number of positive / negative / non-significant tests and the list of source tests.

Save the graph to a file (JSON) and rebuild it whenever the table changes. Draw it with PyVis in Streamlit.

### 5B. 🗺️ Gap map (creative feature #1)

**Idea:** a matrix with independent variables as rows and dependent variables as columns. Each cell is an X → Y pair, taken directly from the summary layer of the graph.

| What the cell looks like | Meaning |
|---|---|
| Empty (light grey) | No paper has tested this pair → **possible gap** |
| Green | Mostly positive results |
| Red | Mostly negative results |
| Orange / with ⚡ | **Conflicting** results (both positive and negative/non-significant) |
| Number in the cell | Number of tests (color strength by number of tests) |

**Interaction:**
- Filters at the top: measure (ROA / Tobin's Q / all), country, method, year range. Example: filter "Vietnam only" to see right away which cells are still empty in Vietnam.
- Click a cell → show the list of tests with quotes, and an **"Ask the agent about this cell"** button that moves to Step 6 with the question filled in.

**Method:** summary layer of the graph → pandas table (pivot) → Plotly heatmap in Streamlit. No LLM, no cost.

⚠️ An empty cell is not always a gap: the two variables may be unrelated in theory. So an empty cell is only a *hint*; the agent in Step 6 judges whether it is worth researching.

✅ **Done when:** you can open the graph and the map in the app; for an X → Y pair you see the correct number of tests and source papers; the measure filter changes the cell colors exactly as the data says.
🎓 Graph modeling, n-ary relationships, data visualization.

---

## 8. Step 6 — Chat for gaps (LangGraph)

### 8.1 Eight gap types = eight Python functions

Based on Müller-Bloch & Kranz (2015) and Miles (2017), plus gaps stated by the authors:

| # | Gap type | Query function (idea) |
|---|---|---|
| 1 | Conflicting evidence | X→Y pair has both positive and negative/non-significant results → group by measure, country, moderator |
| 2 | Knowledge void | Two common concepts never tested together; or X→Z and Z→Y exist, but X→Y does not |
| 3 | Context / population | > 75% of the tests of an X→Y pair come from one country, or there is no data after 2020 |
| 4 | Methodological | X→Y pair has ≥ 3 tests but only OLS/FE, no GMM/2SLS/DID |
| 5 | Empirical (measurement) | X→Y measured only by ROA/ROE, not yet by Tobin's Q |
| 6 | Theoretical | Every test uses the same theory (e.g. Agency Theory) |
| 7 | Practice vs. research | Practice recommends it but most results are non-significant |
| 8 | Author-stated | Future research directions that no later paper has done |

**MVP:** build functions **1, 2, 3, 5, 8** first (easiest and most valuable).

### 8.2 Agent flow (7 nodes, 2 agents that debate)

```
question ─► [router] picks a function ─► [query] runs the Python function ─► [Gap Agent] writes a Gap Card
                                                                                   │
                                  ┌────────────────────────────────────────────────┘
                                  ▼
                       [🕵️ Critic agent] searches OpenAlex ──► adds a novelty label
                                  │  (if "already done" → back to the Gap Agent to revise, at most once)
                                  ▼
                [interrupt: reviewer approves / edits / rejects] ─► [save] stores approved_gaps
                                  │
                                  ▼  (when the user clicks "Build model")
                       [🧩 Model Builder] diagram + hypotheses + suggested measures
```

A **Gap Card** has: title, gap type, description, suggested research question, list of citations (citekey, page, quote), **novelty label** and related outside papers.

**Golden rule:** the LLM **must not create relationships by itself**. It only rewrites the results returned by the Python function.

### 8.3 🕵️ Critic agent: novelty check (creative feature #2)

**Problem it solves:** the system only knows the 10–15 papers you uploaded. A "gap" in that set may already have been studied by someone else. This is the first question every lecturer asks.

**Method**
1. From the Gap Card, the agent writes 2–3 search queries (for example: `"foreign ownership" "ESG performance" Vietnam`).
2. Call the **OpenAlex API** (free, no key needed; send your email in the parameters for priority), get about 10 results per query, and use only title + abstract + year.
3. The LLM reads the abstracts and judges: does this paper **test exactly that relationship, in exactly that context**?
4. Label the Gap Card:
   - 🟢 **Looks new**: no paper found that tests exactly this relationship
   - 🟡 **Partly done**: similar papers exist (different context or measure); show them
   - 🔴 **May already be done**: show the specific papers; the gap goes back to the Gap Agent to be narrowed (for example by adding a context)
5. The user can click "Add this paper to my set" to download and extract it.

⚠️ It reads only abstracts, so it can be wrong. The label always says "based on the abstracts of N papers, searched on …"; it never claims for sure that "nobody has done it".
⚠️ Many papers have no abstract on OpenAlex. Then use the Semantic Scholar API as backup.

> *Note 01/12/2026: OpenAlex now needs a free API key (checked 17/11/2026); see the handoff.*

### 8.4 🧩 From gap to research model (creative feature #3)

**Problem it solves:** with a gap in hand, a PhD student still has to draw the model, write the hypotheses and choose the measures. This feature makes the first draft.

**Output for each approved gap**
1. **Model diagram** (Graphviz): X → Y, with moderator/mediator if any, like the model figure in a paper.
2. **Hypotheses** H1, H2… in academic style, with a suggested base theory (taken from the theories that appear in the set of papers).
3. **Suggested measurement table**: for each variable, which measures were used in the set of papers, and which paper used them (for example: Board Size = log of the number of board members [Paper 3, p. 9]).
4. **Suggested method**: if the gap is a methodological gap, suggest the missing method (for example System GMM).

All outputs can be exported to Word/Excel, and **still have to be approved** by the user.

⚠️ This is a draft to discuss with your advisor, not a final model. The app says so clearly.

✅ **Done when:** ask "what gaps are there about Board Size → Firm Performance?" → get a Gap Card with correct citations and a novelty label → click approve → click "Build model" → see the diagram, hypotheses and measurement table → all of them appear in the Excel/Word file.
🎓 Multi-agent (two agents check each other), calling an outside API, human-in-the-loop with `interrupt()`. This is exactly the architecture you need for USI.

---

## 9. Evaluation

| Part | How to measure | MVP target |
|---|---|---|
| Extraction | Compare with hand-written answers on 3 → 10 papers; count the 5 error types | ≥ 90% of relationships correct |
| Quotes | % of quotes matching the correct page | ≥ 95% |
| Normalization | Are synonyms merged correctly? Are different measures merged by mistake? | 0 wrong merges of ROA/Tobin's Q |
| Gap finding | **"Time Machine"** (see below) | Finds ≥ 1/3 of the gaps of the newer papers |
| Critic agent | Take 5 gaps you *know for sure* have been done → does the agent label them 🟡/🔴? | ≥ 4/5 |
| Research model | Are the suggested measures from the right paper and the right page? | 100% |
| Users | 2–3 PhD students rate 10 gaps (1–5 points): is it real, is it meaningful, is it doable | Average ≥ 3.5 |

Run the extraction twice to see whether the results are stable.

### ⏳ "Time Machine": both an evaluation method and a demo screen

1. Sort the papers by year and pick a cut-off year (for example 2022).
2. The app builds the graph **only from papers before the cut-off year**, then the agent lists 10 gaps.
3. For each paper **after the cut-off year**, you write down the gap that the paper itself states in its introduction (written before running, to avoid bias).
4. Measure: how many of the gaps that later papers actually studied did the agent "predict"?

In the app, this is a slider for choosing the year: move the slider and the gap map changes over time, and cells that were once empty get an outline when a later paper fills them. This is the most visual proof that the gap-finding system is meaningful.

---

## 10. Roadmap, risks and open items

### 10.1 Suggested roadmap (6 weeks, one milestone per week)

| Week | Milestone | Step |
|---|---|---|
| 1 | Environment + 3 papers + hand-written answers; read PDF by page | 0, 1 |
| 2 | 2-pass extraction + quote check, meets the criteria on 3 papers | 2 |
| 3 | Variable normalization + review table + Excel export | 3, 4 |
| 4 | NetworkX graph + 🗺️ gap map + 5 gap functions | 5, 8.1 |
| 5 | LangGraph agent + 🕵️ critic agent + approval; 🧩 research model | 6 |
| 6 | Grow to 10–15 papers, ⏳ Time Machine, README, demo video | 9 |

**If you only have 4 weeks:** merge weeks 1+2, make Step 3 minimal, build only 3 gap functions (1, 3, 8). Keep the gap map (cheap, impressive) and the critic agent (the main creative point); for the research model, do only the diagram + hypotheses and skip the measurement table.

### 10.2 Main risks

| Risk | How to reduce it |
|---|---|
| The LLM takes results of a cited paper by mistake | Critic pass + quotes must come from the results section |
| Regression tables are hard to read | Let the LLM read the PDF directly; in the MVP take only the main model |
| Variables merged by mistake | The user must confirm; keep Construct and Measure apart |
| A gap that "sounds good but is wrong" | Gaps come only from Python functions; every gap must be approved |
| PDF copyright | Do not put PDFs on GitHub; keep them only locally |
| The critic agent wrongly says "nobody has done it" | Use only soft labels (🟢 "looks new"), always state how many papers were read and the search date |
| OpenAlex blocks too many calls | Send your email in the parameters, cache results, at most 3 queries per gap |
| Running out of time | Follow the milestones in order; make the UI pretty last |

### 10.3 ❓ Decisions to make before starting

1. **Pilot topic:** corporate governance or algorithm aversion?
2. **LLM provider:** Gemini or OpenAI (depending on which key you have and current prices)?
3. **Time:** 4 or 6 weeks? When is the course deadline?
4. **Course deck:** update the deck for this new architecture (NetworkX instead of Graphify + 3 creative features)?

*(Status 01/12/2026: the pilot topic is algorithm aversion; providers are OpenRouter free models + Gemini; see the handoff.)*

---

## Main sources

- Gemini's design report: *System Design Report: Nomological Literature Review and Research-Gap Discovery Web Application* (the file you sent).
- Müller-Bloch, C. & Kranz, J. (2015). A Framework for Rigorously Identifying Research Gaps in Qualitative Literature Reviews. ICIS.
- Miles, D. A. (2017). A Taxonomy of Research Gaps: Identifying and Defining the Seven Research Gaps.
- Larsen, K. R. & Bong, C. H. (2016). A Tool for Addressing Construct Identity in Literature Reviews and Meta-Analyses. MIS Quarterly.
- OpenAlex API: https://docs.openalex.org

*The accuracy figures and API prices come from Gemini's report; I have not checked each source. I will check each number again when we reach the related step.*
