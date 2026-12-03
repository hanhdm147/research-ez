# Design note: design-aware extraction (v5) and the research-model builder

Status: **partly built** in feedback batch 1 (prompt v5.0, self-check, drawing, counting) and batch 2
(theory gaps, research-model evidence / suggestions / OpenAlex search) on 2026-12-03; what was done and
left out is listed under "Done" in `docs/feedback_backlog.md`. Originally: Source: an external AI's answer (2026-12-03) to the user's two prompts
about FB-05 / FB-06 (extraction) and FB-07 / FB-08 (moderators, theory, research model), pasted by the
user. Below: a summary of the proposal, then how it maps onto the current code, what we adopt, what we
change, and what still has to be checked. Backlog items: `docs/feedback_backlog.md` FB-01, FB-05–FB-08.

## 1. Summary of the proposal

### Part 1 – extraction
- **Classify the paper design first**, 7 types, with `primary_design` + `secondary_designs`:
  `SURVEY_SEM`, `SURVEY_REGRESSION`, `EXPERIMENT`, `ARCHIVAL_ECONOMETRIC`, `CONFIGURATIONAL_QCA_NCA`,
  `META_ANALYSIS`, `QUALITATIVE_PROPOSITION`. Each design defines what one row is and where the
  "anchors" are (hypothesis list, model figure, results table; for experiments the study design and
  per-study contrasts; manipulation checks never become rows; robustness models are a flag, not rows;
  propositions are tagged and excluded from effect counts).
- **Experiments:** extra fields `study_id`, `x_contrast` ("Algorithm vs. Human", so the sign is
  unambiguous), `simple_effects` (JSON inside the moderation row) and `manipulation_check` (study
  metadata). Worked example: 2×2 algorithm-aversion vignette + a mediation study.
- **Root causes of the Foroughi_2025 figure:** moderation stored as flat (X, Y, moderator) rows;
  hypothesis ids not anchored (H8a / H10a instead of H7a–f / H8a–f); an omnibus prose sentence used
  instead of the results-table row.
- **Storage:** split into `direct_hypotheses`, `moderation_hypotheses` (pointing to a target direct
  hypothesis), `mediation_hypotheses` (path a / path b), `paper_metadata` (theories, controls).
- **Drawing:** a fixed "swimlane" layout (IVs left, mediators centre, DVs right, moderators in top and
  bottom bands, one anchor point per moderated edge) and a toggle *Compact* (badges on each direct edge)
  / *Full arrows*.
- **Pipeline:** 1. classify (title + abstract + start of Method) → 2. locate anchors (regex for `H\d+[a-z]?`,
  figure and table captions; a light LLM call only when the regex finds too many or no pages) →
  3a. **blueprint** (only the hypothesis pages + figure: the locked list of hypotheses with exact labels,
  role, target / mediator, plus paper-level theories and controls; no results) → 3b. **populate** (fill
  each locked hypothesis from the results table first, then a quote; `table_ref`; an omnibus sentence is
  marked `quote_type = OMNIBUS_SUMMARY` and needs a `table_ref`) → 4. **deterministic self-check**
  (every blueprint label populated; missing label in a sequence; p vs supported conflict; the same quote
  on ≥ 2 rows without `table_ref` → targeted retry; quote grounding on the page).
- **Risks:** unnumbered hypotheses (send the figure to a vision model), scrambled tables in PDF text,
  free-model context limits (anchors shrink the input).
- **Evaluation:** a 15–20 paper gold set across designs; 5 metrics: design accuracy, blueprint
  precision / recall, sign and significance accuracy, target-link accuracy, grounded-evidence rate.

### Part A – moderators, controls, theory and gaps
- Controls are never hypotheses or gaps. Direct X → Y matters, but mediators (mechanism) and theory-driven
  moderators (boundary conditions) are often the core of a PhD contribution; a 7-type gap table ranks
  them (contradictory findings, new mediator, new moderator, new theoretical lens, untested direct link,
  method gap, new context).
- **Pushback on "notes only":** plain-text notes lose cross-paper aggregation, contradiction detection by
  moderator, correct figures and theory-gap detection. Store them **structured**, but keep the **UI**
  simple: direct backbone rows with pill counters (`+4 / −2 / ns 1 · 3 mediators · 5 moderators · 2 theories`).
- **Theory gaps, deterministic:** a construct-pair × theory matrix with 4 rules: atheoretical cluster,
  single-theory monopoly, unresolved theoretical conflict, unconnected theory bridge (2-hop).

### Part B – from gap to research model (5 steps)
1. Pick a gap → main variables (dropdowns from normalized constructs; typed ones tagged new).
2. Draft hypotheses: Python passes only the matching row ids; the LLM returns
   `{statement, rationale, support_row_ids, contra_row_ids}`; Python renders the citations from the
   database; a path with no rows is stamped "needs citation".
3. Missing evidence → suggest papers from OpenAlex only (never from the model's memory), plus copyable
   Boolean queries.
4. Model canvas + suggestion drawer, every suggestion "backed by N library papers"; MVP with
   `st.data_editor` (nodes / edges) + Graphviz preview, later a drag-and-drop component.
5. Export: figure (SVG / PNG), hypothesis table (.docx), literature defense matrix (.xlsx), no LLM.
- Build order: 4 sprints (schema + extractor; swimlane + theory matrix; hypothesis drafter + OpenAlex +
  export; interactive canvas).

## 2. Mapping onto the current code (checked 2026-12-03)

| Proposal | Already in the code | Gap |
|---|---|---|
| Separate direct / moderation / mediation | One `relationships` table with `structural_role` (direct / mediation / moderation / author_statement), `mediator`, `moderator`, `study_id`, `conditions`, `sample`, `effect_size`, `is_main_or_robustness` | No link from a moderation row to its target direct hypothesis; no `table_ref`, no quote type |
| Paper-level theories | The extraction JSON already asks for `paper_info.base_theories` (`core/extract_common.py`), kept in `papers.extraction_json` | Not a column, not normalized, not used by the gap finders |
| Controls kept out | Prompt v4.2 already skips control variables as rows | Not stored anywhere |
| Experiments | Prompt section 11 "experiments and group comparisons" (AP1, v4.1) | No `x_contrast`, no simple effects, no design label |
| Mediation not counted as a direct test | `core/gaps.py::counted_tests` counts **direct and mediation** rows | This is one cause of the inflated counts (FB-01) |
| Moderator gaps | `core/gaps.py::find_moderator_coverage` exists (not in `MVP_TYPES`) | — |
| Quote grounding | `core/verify.py` (VERIFIED / PAGE_FIXED / UNVERIFIED) | No duplicate-quote / omnibus check |
| Hypothesis drafting from row ids, export | Step 6d `core/research_model.py` (gap → research model, Excel / Word) | No canvas, no suggestions, no OpenAlex lookup for weak paths |
| Gold set | 3 papers in `eval/gold/` (Kim_2023, Knight_2026, Li_2026) | 15–20 papers is manual work for the user |

## 3. What we adopt, what we change

**Adopt as proposed**
- Design classification first (one short `ask_json()` call with a Pydantic schema), stored on `papers`.
- Two passes: **blueprint** (locked hypothesis list with the paper's own labels, roles, targets,
  mediators, theories, controls) then **populate** (results table first, then quote). This is the main
  fix for label drift and extra rows.
- The deterministic self-check (missing / extra labels, the same quote on several rows, p-value vs
  supported, rankings or importance results turned into rows).
- Only direct rows count as tests of X → Y; mediation and moderation are counted separately.
- Drawing: edge labels for direct hypotheses only; moderators grouped; a *Compact / Full* toggle.
- Card and list: "X → [M] → Y" and "X → Y, moderated by W" with their own badge.
- Theory gaps from a construct-pair × theory matrix (rules computed in Python, the LLM only writes text).
- Research-model builder: row-id grounding for citations, OpenAlex-only suggestions, MVP canvas with
  `st.data_editor` + Graphviz preview.

**Change**
- **No 4-table split.** Keep the one `relationships` table and add a few columns (`init_db()` adds them):
  `target_hypothesis` (the direct hypothesis a moderation row moderates), `table_ref`, `quote_type`,
  `x_contrast`, `simple_effects` (JSON); and on `papers`: `design`, `secondary_designs`, `theories`,
  `controls`. The graph, gap map, gap finders, Review, Normalize and the eval harness all read
  `relationships`; a split would mean rewriting all of them for the same result.
- **Start with 3 extraction routes, not 7:** survey (SEM + regression), experiment, other (archival,
  QCA/NCA, meta-analysis, qualitative: classified and labelled, extracted with the current route).
  The classifier still returns all 7 labels so we can see how often the others occur.
- **Swimlane layout with Graphviz** (`rank=same` subgraphs) instead of a new component.
- **Gold set:** grow from 3 to about 6 papers first (add Foroughi_2025, Chauhan_2025 and one experiment).

## 4. To check before relying on it (not verified from official docs)
- `streamlit-flow-component`: its API (`StreamlitFlowState`, layouts, callbacks) and whether it works
  with Streamlit 1.67.
- OpenAlex parameters named in the answer: `search.title_abstract_keywords`, `rerank=true`,
  `search.semantic`, and the claim that a free API key gives a 10× daily budget.
  **Checked 2026-12-03 (help.openalex.org, "Search works"):** `search=` (title, abstract, full text,
  keywords; upper-case AND / OR / NOT, "quoted phrases"), `search.title_abstract_keywords`,
  `search.semantic` (cannot be combined with another search) and `rerank=true` (+10 credits per page)
  are documented. Batch 2 uses only the plain `search` parameter. The "10× budget" claim was not
  checked.
- `pdfplumber` (not in `requirements.txt`) vs PyMuPDF's own table finder for results tables.
- Which free OpenRouter / Gemini models accept images (for the figure / table fallback).
