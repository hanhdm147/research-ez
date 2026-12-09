# External review of Research EZ, part 2: the standard PhD process (2026-12-03)

Source: the same external AI's answer to a second prompt (the accepted literature-review → gap →
hypotheses → research-model process, mapped onto Research EZ), pasted by Hân on 2026-12-03. Part 1 of the
review: `docs/archive/external_review_2026-12-03.md`. Below: our check against the code, then the answer
verbatim. Backlog: FB-10 to FB-22 in `docs/feedback_backlog.md`.

## Part A. Check against the code

| Claim of the answer | Verdict | What the code says |
|---|---|---|
| No scope / protocol is stored | Correct | No table or field for the review question, focal outcome or inclusion rules. New item FB-20. |
| Author-stated limitations come from a brittle regex | Correct | `core/gaps.py::author_statements()` finds "future research / limitation" sentences by pattern; the extraction prompt does not ask for them. Folded into FB-10 (v5.1 `author_gaps`). |
| No TCCM / concept matrix | **Partly wrong** | `core/lit_export.py` (PR #5) already builds a concept matrix (Excel), but it is not wired into the UI and has no design / country / outcome-class counts. `papers.design`, `papers.theories`, `papers.controls` (v5 papers only), `paper_info.country_or_context` and the per-row `sample` already exist. New item FB-21 reuses them. |
| Mediation / moderation rows dropped from synthesis | Overstated (same as part 1) | They stay in the graph tests and the Map evidence card; only the pair-based gap rules count direct rows. FB-15. |
| Research model has no theory, no "why", direction "?" | Correct | `core/research_model.py` stores edges, evidence, measures and the library theories, and the LLM writes one sentence per edge; there is no chosen primary theory and no mechanism field. FB-18. |
| `streamlit-flow-component` v1.6.1 (Feb 2025), compatibility with Streamlit 1.67 / Python 3.14 unverified | Not checked by us | The answer itself recommends `st.data_editor` + Graphviz instead, which needs no new library. |
| Literature references (Webster & Watson 2002; Paul & Rosado-Serrano 2019; Paul & Criado 2020; Paul et al. 2021 SPAR-4-SLR; Page et al. 2021 PRISMA 2020; Hulland & Houston 2020; Larsen & Bong 2016; Müller-Bloch & Kranz 2015; Sandberg & Alvesson 2011; Whetten 1989; Sutton & Staw 1995; Zhao, Lynch & Chen 2010; Andersson, Cuervo-Cazurra & Nielsen 2014; Bernerth & Aguinis 2016; Schmidt & Hunter 2014; Borenstein et al. 2021) | Plausible, not checked one by one | They match well-known works; check the exact volume / pages before citing them in the course report. |
| The numeric thresholds (≥ 40 papers for an SLR, 20–40 for a dissertation chapter, k ≥ 3 for a conflict, > 75% for a method gap, ≥ 30 papers for untested-pair rules) | Opinion / rules of thumb | Only the "≥ 40 articles" figure is attributed to a source (SPAR-4-SLR). We use the others as adjustable constants, not as facts. |
| "10 days remaining" | Taken from Hân's input | – |
| English-only UI for the sprint | Conflicts with a project rule | Hân's decision (pending). |

## Part B. The answer, verbatim

## Part 1 — The Standard PhD Process (Method First, Software Second)

Below is the accepted workflow in top management and IS journals (e.g., *MISQ*, *ISR*, *JAMS*, *AMR*, *IBR*). All cited references are verified from published records; note two attribution corrections up front:

* **TCCM** (Theory, Context, Characteristics, Methodology) was introduced by **Paul & Rosado-Serrano (2019)** (*International Marketing Review*, doi:10.1108/IMR-10-2018-0280) and popularized in **Paul & Criado (2020)** (*International Business Review*, 29(4), 101717). Cite both.
* **Miles (2017)** (*A Taxonomy of Research Gaps*, Dallas Doctoral Student Workshop) is a non-peer-reviewed workshop handout adapting **Müller-Bloch & Kranz (2015)** and earlier work. Top IS/management journals prefer citing **Müller-Bloch & Kranz (2015)** or **Sandberg & Alvesson (2011)** directly.

---

### Stage 1 — Scoping

* **Purpose:** Bound the domain, phenomenon, and review question so subsequent gap claims apply to a clearly defined conversation rather than an arbitrary folder of PDFs.
* **Inputs:** Broad research interest, 3–5 anchor papers, target journal/discipline norms.
* **Concrete Steps:**
1. Draft a focused review question (e.g., using PICO/CIMO or TCCM domain boundaries).
2. Define conceptual scope (phenomenon, level of analysis: individual vs. firm, outcome family).
3. Write explicit inclusion/exclusion criteria (publication years, empirical vs. conceptual, peer-reviewed outlets, language) and a Boolean keyword string.


* **Outputs:** Written review protocol (RQ, Boolean strings, inclusion/exclusion checklist).
* **Quality Criteria:** Another PhD student reading the protocol would make the same inclusion decisions ($\ge 80\%$ agreement); boundaries match the theoretical conversation being joined.
* **Common Mistakes:** Mixing incompatible levels of analysis (firm adoption vs. consumer adoption) or incompatible technologies (rule-based FAQ bots vs. generative AI agents); changing scope mid-review to rationalize a random PDF batch.
* **Verified References:** **Paul et al. (2021)**, SPAR-4-SLR (*International Journal of Consumer Studies*, 45(4), doi:10.1111/ijcs.12695); **Page et al. (2021)**, PRISMA 2020 (*BMJ*, 372, n71).
* **Human vs. AI Split:**
* *Human must do:* Set the research question, theoretical domain, and inclusion/exclusion rules.
* *AI can do reliably:* Format Boolean queries across database syntaxes (Scopus/WoS/OpenAlex).
* *AI should only suggest:* Candidate synonyms, edge-case exclusion rules.



### Stage 2 — Search and Screening

* **Purpose:** Assemble a defensible, transparent corpus so "absent from my corpus" has a known relationship to "absent from the literature."
* **Inputs:** Review protocol from Stage 1; bibliographic databases (Scopus, WoS, OpenAlex, AISeL).
* **Concrete Steps:**
1. Execute database searches + backward/forward citation snowballing from anchor papers.
2. Deduplicate records; screen title/abstract against inclusion criteria.
3. Screen full texts, logging exclusion reasons in a PRISMA flow count.
4. **How many papers is "enough" for a gap claim?**
* *Standalone Systematic Literature Review (SLR):* **$\ge 40$ articles** (explicit benchmark in Paul et al., 2021, *SPAR-4-SLR*).
* *Empirical PhD paper / dissertation chapter justifying a research model:* **20–40 core empirical papers** in the focal stream (enough to reach thematic saturation on theories, constructs, and methods) plus targeted checks of adjacent streams.
* *Emerging phenomenon (e.g., GenAI travel delegation, 2024–2026):* **10–20 papers** is acceptable **only** if you prove those 10–20 represent nearly the entire published empirical population in top journals — and you explicitly frame claims as *"emerging-stream patterns"*, never statistical meta-generalizations. **8 convenience-picked papers is never enough** to claim a field-wide knowledge void.




* **Outputs:** Final included corpus (PDFs + metadata), PRISMA screening log.
* **Quality Criteria:** Search is reproducible (databases, date, strings reported); exclusion reasons documented; no cherry-picking of papers that confirm a pet hypothesis.
* **Common Mistakes:** Relying on a single seed paper or one journal; treating 8–10 downloaded PDFs as the whole field; excluding non-significant or contradictory studies.
* **Verified References:** **Page et al. (2021)**, PRISMA 2020 (*BMJ*, 372, n71); **Webster & Watson (2002)** (*MIS Quarterly*, 26(2), xiii–xxiii — backward/forward snowballing); **Paul et al. (2021)**, SPAR-4-SLR.
* **Human vs. AI Split:**
* *Human must do:* Approve final full-text inclusion/exclusion and judge whether the corpus covers the relevant literature.
* *AI can do reliably:* Deduplication, metadata/DOI lookup, citation-graph retrieval.
* *AI should only suggest:* Title/abstract relevance rankings and candidate snowball papers.



### Stage 3 — Data Extraction (Structured Coding)

* **Purpose:** Convert unstructured PDFs into standardized, traceable evidence records at both the **study level** and the **relationship level**.
* **Inputs:** Final included PDFs, a predefined coding schema.
* **Concrete Steps:** Extract two layers per paper, grounded to exact page numbers/tables:
1. **Study-level (TCCM):** Theory/theories used; Context (country, industry, platform, data-collection year); Sample ($N$, respondent type, sampling method); Research design & estimator (cross-sectional survey/PLS-SEM, longitudinal, experiment, archival, fsQCA/NCA); Outcome class (intention vs. actual usage vs. WOM vs. purchase); Control variables; **Author-stated limitations & future research** (verbatim + page).
2. **Relationship-level:** Exact hypothesis ID, IV (name + operational measure), DV (name + measure), Mediator, Moderator, Structural role (direct / indirect / interaction / multi-group), Result (effect size $\beta$/$r$, $p$-value, supported/not supported, group direction for categorical moderators), Table/page reference + verbatim results quote.


* **Outputs:** Clean, verified coding sheet (one study table + one relationship table).
* **Quality Criteria:** Every extracted number/claim traces to a specific table or results sentence; inter-coder reliability checked on a subset (e.g., 15–20% of papers) before trusting automated or solo coding.
* **Common Mistakes:** Dropping mediation/moderation rows; coding multi-group moderators as positive/negative linear slopes; extracting literature-review claims as if they were the paper's own empirical results; copying omnibus summary prose instead of exact hypothesis-level results.
* **Verified References:** **Paul & Rosado-Serrano (2019)** (*International Marketing Review*); **Paul & Criado (2020)** (*International Business Review*, 29(4), 101717); **Hulland & Houston (2020)** (*Journal of the Academy of Marketing Science*, 48(3), 351–359).
* **Human vs. AI Split:**
* *Human must do:* Define the coding schema; audit a validation sample; adjudicate ambiguous tables, multi-group splits, and unverified extractions.
* *AI can do reliably:* Extract bibliographic metadata, verbatim limitations/future-work passages, and clean numbered hypotheses from structured results tables (with deterministic page/quote verification).
* *AI should only suggest:* Subtle experimental interactions, complex indirect paths, and paper design classifications when prose is ambiguous.



### Stage 4 — Synthesis

* **Purpose:** Move from author-by-author summaries to **concept-centric synthesis** that reveals what the literature collectively knows, where it disagrees, and how constructs relate.
* **Inputs:** Verified study-level and relationship-level tables from Stage 3.
* **Concrete Steps:**
1. **Construct harmonization:** Inspect definitions and measurement items to resolve **jingle fallacies** (same label, different meaning — e.g., merging purchase intention, use intention, and recommendation intention) and **jangle fallacies** (different labels, equivalent meaning — e.g., TAM PEU vs. UTAUT2 Effort Expectancy). Keep native construct + theory tags; link cross-theory equivalents at a **family/alias layer**, not via destructive merges.
2. **Concept matrix & TCCM audit:** Tabulate papers $\times$ constructs, theories, contexts, and methods (Webster & Watson, 2002).
3. **Evidence aggregation:**
* *Vote counting* (`+ / - / ns`) is acceptable **only as a descriptive map** with explicit caveats (sample size, estimator, covariates); it is statistically flawed for hypothesis testing because it ignores power and effect magnitudes (Schmidt & Hunter, 2014; Borenstein et al., 2021).
* *Meta-analysis / MASEM* requires effect sizes ($r$ or standardized $\beta$), sample sizes $N$, and sufficient replications ($k \ge 3\text{–}5$ independent samples per pair minimum; typically much higher for moderator tests).




* **Outputs:** Concept matrix, construct dictionary (with native labels + family mappings), TCCM summary tables, evidence summary per focal relationship (direct + mediated + moderated).
* **Quality Criteria:** Zero destructive jingle merges; cross-theory aliases explicitly flagged; synthesis distinguishes *well-established* paths from *single-study* findings and *contradictions*.
* **Common Mistakes:** Treating vote counts across 2 papers as statistical conflict; dropping mediators/moderators during synthesis; silently omitting uncoded variables from summary tables; writing paper-by-paper summaries instead of concept-centric synthesis.
* **Verified References:** **Webster & Watson (2002)** (*MIS Quarterly*, 26(2), xiii–xxiii); **Larsen & Bong (2016)** (*MIS Quarterly*, 40(3), 529–551 — construct identity / jingle-jangle); **Schmidt & Hunter (2014)** (*Methods of Meta-Analysis*, 3rd ed., SAGE) / **Borenstein et al. (2021)** (*Introduction to Meta-Analysis*, 2nd ed., Wiley — pitfalls of vote counting).
* **Human vs. AI Split:**
* *Human must do:* Make final construct-identity decisions (merge vs. separate vs. cross-theory family), interpret theoretical contradictions, and judge methodological homogeneity.
* *AI can do reliably:* Build concept matrices, TCCM distribution counts, and per-relationship evidence roll-ups deterministically from coded tables.
* *AI should only suggest:* Candidate synonym pairs, construct roles (trait vs. belief vs. outcome), and clusters of author-stated limitations.



### Stage 5 — Gap Identification

* **Purpose:** Identify **significant, defensible** gaps worth a PhD paper — distinguishing trivial "unstudied pairs" from gaps that actually advance theory or practice.
* **Inputs:** Synthesis matrices (Stage 4), author-stated limitations, targeted external search to verify field-wide novelty.
* **Concrete Steps:**
1. Screen across recognized gap types (**Müller-Bloch & Kranz, 2015**; adapted in **Miles, 2017**):
* *Evidence / Contradictory gap:* Substantive disagreement across comparable studies (requires ruling out measurement/theory artifacts first).
* *Knowledge void / Mechanism / Boundary-condition gap:* Missing mediating process ("why") or moderator ("when/for whom") that theory predicts should matter.
* *Theoretical gap:* Dominant theory fails to explain a phenomenon's novel features (or competing theories are never integrated/tested head-to-head).
* *Methodological / Empirical gap:* Entire stream relies on one flawed design (e.g., cross-sectional self-report PLS-SEM measuring intention, zero experiments or actual behavior).
* *Population / Context gap:* Evidence concentrated in one geography/segment where theoretical mechanisms should differ (not merely "never tested in Vietnam").
* *Practical-knowledge gap:* Real-world usage/practice diverges from academic assumptions.


2. Apply **Sandberg & Alvesson's (2011)** sanity check: move beyond shallow *neglect spotting* ("nobody correlated X and Y yet") toward *confusion spotting*, *mechanism/boundary synthesis*, or *problematization* (challenging an underlying assumption — e.g., assuming GenAI delegation works like passive tool adoption).
3. **Verify externally** (Scopus/Scholar/OpenAlex) that a gap in your 15–30 papers is not already thoroughly answered in an adjacent stream.


* **Outputs:** Ranked shortlist of 2–4 candidate gaps, each with gap type, exact corpus evidence (`[citekey, p. X]`), external novelty check, and "so what?" theoretical stakes.
* **Quality Criteria:** Gap is grounded in verifiable corpus patterns, passes an external novelty check, is causally plausible (no traits as DVs), and answers *"why does filling this gap change what we understand?"*
* **Common Mistakes:** Confusing "absent from my PDFs" with "absent from science"; proposing Cartesian-product untested pairs with no theoretical link; treating a single `+` vs. `ns` across two different theories as a "major conflict"; claiming a country gap without theoretical justification for why that country changes the mechanism.
* **Verified References:** **Müller-Bloch & Kranz (2015)** (*ICIS 2015 Proceedings*); **Sandberg & Alvesson (2011)** (*Organization*, 18(1), 23–44); **Miles (2017)** (workshop taxonomy; secondary to Müller-Bloch & Kranz).
* **Human vs. AI Split:**
* *Human must do:* Judge theoretical importance ("so what?"), select the focal gap, and verify novelty against external literature.
* *AI can do reliably:* Run deterministic audits over study metadata (method/context/outcome distributions), surface thin/mixed/unmediated paths, and retrieve/cluster verbatim author-stated limitations with page numbers.
* *AI should only suggest:* Candidate gap formulations, external search queries, and possible theoretical tensions.



### Stage 6 — From Gap to Hypotheses

* **Purpose:** Translate the chosen gap into falsifiable hypotheses anchored in **explanatory theory**, not just empirical vote counts.
* **Inputs:** Selected gap (Stage 5), corpus evidence table, foundational theory papers.
* **Concrete Steps:**
1. Select one primary overarching theory (or a tightly justified theoretical integration) that explains the **Why** (underlying psychological/behavioral mechanism — **Whetten, 1989**).
2. Choose a parsimonious set of constructs matching the theory's logic (antecedents, focal mediator(s), focal moderator(s), clearly defined DV).
3. Draft each hypothesis with **three required ingredients** (**Sutton & Staw, 1995**):
* *Theoretical mechanism ("Why"):* Logical chain derived from the chosen theory explaining *why* $X$ causes $Y$ (or *why* $M$ amplifies/attenuates $X \to Y$).
* *Empirical anchoring:* Prior supporting/contrasting studies (with citations/quotes) — or explicit rationale if novel.
* *Formal directional statement:* Precise, testable claim (`H1: X positively influences Y`).




* **Outputs:** Numbered hypothesis set ($H_1 \dots H_k$) with theoretical rationale paragraphs, construct definitions, and cited evidence map.
* **Quality Criteria:** Every hypothesis states a direction and causal logic (not just "prior studies found X $\to$ Y, therefore H1"); hypotheses are logically consistent with each other and non-redundant.
* **Common Mistakes:** Writing "data-driven" hypotheses ("Paper A found +, so we hypothesize +") without theoretical explanation (Sutton & Staw's #2 fallacy); "kitchen-sink" models stitching 3 incompatible theories together; leaving direction as `"?"` because prior studies were mixed instead of theorizing a moderator to resolve the mix.
* **Verified References:** **Whetten (1989)** (*Academy of Management Review*, 14(4), 490–495); **Sutton & Staw (1995)** (*Administrative Science Quarterly*, 40(3), 371–384).
* **Human vs. AI Split:**
* *Human must do:* Choose the overarching theory, commit to directional predictions, and ensure the theoretical logic is original and defensible.
* *AI can do reliably:* Assemble the exact supporting/contrasting evidence pack (`[citekey, p. X]`) per proposed edge and flag edges that have zero library citations (generating targeted OpenAlex/Scholar queries).
* *AI should only suggest:* Draft hypothesis wording, candidate mediating/moderating constructs from the corpus, and counter-arguments a reviewer might raise.



### Stage 7 — Drawing and Justifying the Research Model

* **Purpose:** Present a coherent, parsimonious visual and conceptual nomological model showing **What, How, Why, and Who/Where/When** (Whetten, 1989) ready for empirical operationalization.
* **Inputs:** Hypotheses and construct roles (Stage 6), measurement scales and control variables from prior studies (Stage 3).
* **Concrete Steps:**
1. Lay out the structural path diagram: left-to-right flow (Antecedents $\to$ Mediators $\to$ Outcome), with Moderators pointing cleanly onto specific paths (never floating ambiguously) and every arrow labeled (`H1 (+)`, `H2 (-)`).
2. Justify **mediators** explicitly as the causal mechanism explaining *how* $X \to Y$ works (recognizing indirect-only, complementary, and competitive mediation — **Zhao, Lynch, & Chen, 2010**).
3. Justify **moderators** theoretically (why $Z$ strengthens/weakens $X \to Y$, ruling out reverse interaction — **Andersson, Cuervo-Cazurra, & Nielsen, 2014**).
4. Select **control variables** strictly by theoretical/empirical confounding logic (never dump demographics blindly — **Bernerth & Aguinis, 2016**).
5. Map each construct to validated measurement scales (source paper + number of items).


* **Outputs:** Publication-ready conceptual model diagram, hypothesis-evidence summary table, construct operationalization & control-variable justification table.
* **Quality Criteria:** Visual parsimony (typically 5–9 constructs, 6–12 hypotheses); every arrow matches one numbered hypothesis; mediators, moderators, and controls each have explicit justification.
* **Common Mistakes:** Spaghetti diagrams with 20 arrows and no unifying theory; missing signs (`"?"`) on hypothesized paths; including moderators without explaining the interaction mechanism; adding unmotivated control variables; starting a model from a single isolated pair rather than a theoretical backbone.
* **Verified References:** **Zhao, Lynch, & Chen (2010)** (*Journal of Consumer Research*, 37(2), 197–206 — mediation); **Andersson, Cuervo-Cazurra, & Nielsen (2014)** (*Journal of International Business Studies*, 45(9), 1063–1071 — moderation); **Bernerth & Aguinis (2016)** (*Personnel Psychology*, 69(1), 229–283 — control variables).
* **Human vs. AI Split:**
* *Human must do:* Finalize model parsimony, causal arrows, theoretical coherence, and control-variable rationale.
* *AI can do reliably:* Render the diagram deterministically from the structured edge list, enforce 1-to-1 consistency between arrows and numbered hypotheses, and export Word/Excel tables.
* *AI should only suggest:* Candidate controls commonly used in the corpus, measurement scale citations from extracted papers, and alternative mediator/moderator placements.



---

## Part 2 — Mapping the Standard Process onto Research EZ

### 1. Stage-by-Stage Gap Analysis & Fix Table

| Standard Stage | What Research EZ Does Today | Gap or Error | Concrete Fix | Priority | Effort |
| --- | --- | --- | --- | --- | --- |
| **1. Scoping** | Implicit — user drops PDFs into `Library`; no protocol fields stored | No explicit RQ, domain scope, or inclusion criteria; pilot topic drifted from algorithm aversion to GenAI tourism without tracking | Add a lightweight 1-card "Project Scope" header (Topic, Focal DV, Inclusion rules) stored in SQLite and injected into gap/model prompts | **Should** | **S** |
| **2. Search & Screening** | OpenAlex backward/forward snowballing (`candidates` table); unwired PRISMA/Zotero modules | Scope sprawl — duplicates ResearchRabbit/Rayyan while core synthesis is broken; user analyzed only 8 of 20 loaded PDFs | **Freeze/remove** discovery & PRISMA UI from main flow; instruct user to import curated PDFs and extract all 20 loaded papers | **Must** | **S** |
| **3. Data Extraction** | Single full-text LLM call (Prompt v5.0) extracting design, hypotheses, rows + self-check & PyMuPDF quote check | 4 of 8 papers on old v4.x prompts; 17% `UNVERIFIED` quotes; heavy `omnibus_summary` cop-out; categorical moderators forced into `linear_+/-`; author-stated limitations extracted only by brittle regex (`core/gaps.py` Rule 8) | Upgrade to **Prompt v5.1**: add categorical moderation enum (`group_diff_sig/ns`), extract structured `author_gaps` (limitation/future work + page + mentioned constructs) during the same pass, require table values when prose is omnibus; re-extract all 20 PDFs | **Must** | **M** |
| **4. Synthesis (Matrix & Normalization)** | Mandatory approval of all 117 rows; mandatory confirmation of every variable; destructive merges (`BI` merges use/buy/WOM; `PEU` silently merges `Effort Expectancy`); graph counts direct rows only | 100% rubber-stamping; **28% (33/117) of rows silently dropped** because 13 variables weren't confirmed; jingle/jangle errors create fake conflicts & fake replications; mediation/moderation rows dropped from graph counts; no TCCM matrix | (a) Stop silent dropping — include `suggested` rows with a badge; switch to **exception-only review** (`UNVERIFIED` + flagged merges). (b) Add `construct_role` (`trait/context`, `antecedent`, `mediator`, `outcome`), split outcome types, keep cross-theory links at `family` level (flagged, reversible). (c) Add deterministic **TCCM & Evidence Matrix** including direct + mediated + moderated rows | **Must** | **M** |
| **5. Gap Identification** | Deterministic count rules (Types 1, 2a/b/c, 3, 5, 6, 8) + LangGraph Router/Card Writer + 3-query OpenAlex Critic | Naive `common_untested` (2b) emits absurd pairs (trait as DV); count rules starve at $N=8$ (4 rules returned 0); Type 1 & Type 6 duplicate the same artifact (`PEU -> BI`); Card Writer hallucinated an RQ contradicting DB evidence; 57/63 author gaps unlinked; Critic marked all 3 cards `partly_done` | Redesign for small corpora ($N=8\text{–}30$) per Section 2.3 below: disable naive 2b; add **Method/Outcome Audit**, **Thin-Evidence & Missing-Mechanism**, and **Linked Author-Stated Gaps**; enforce min-count gates with honest "Insufficient Evidence" labels; add deduplication + strict provenance lock; replace Critic loop with 1-click OpenAlex top-5 inspection | **Must** | **M** |
| **6. From Gap to Hypotheses** | Starts from one approved gap pair; LLM writes 1 sentence per planned edge; edges show `"?"` when evidence is mixed | No overarching theory selection; hypotheses lack "Why" (theoretical mechanism); `"?"` directions violate academic hypothesis format; missing citations give only a raw Boolean string | Upgrade hypothesis schema to require `{theory, mechanism_why, direction (+/-), evidence_pack, gap_rationale}`; add 1-click OpenAlex query button on `needs_citation` edges showing top 5 matching papers with DOIs | **Must** | **S–M** |
| **7. Research Model Drawing** | Graphviz DOT generated only from bottom of Gap Chat after approving a gap; exports Excel/Word | Hidden behind Gap Chat; starts from 1 pair instead of a theoretical backbone; user cannot interactively wire/rewire constructs, mediators, moderators, and controls | Promote to top-level Screen 4 (**Model Builder**); provide structured interactive canvas (construct picker + edge/mediator/moderator/control editor + live Graphviz DOT preview) with 1-to-1 arrow-to-hypothesis sync and clean Word/Excel export | **Must** | **M** |

---

### 2. Redesigned User Flow (4 Screens Matching the Standard Process)

Replace the current 7 screens / 17 sub-views with **4 linear, top-tabbed screens** (named in plain PhD language, zero programmer jargon). The student can always see a persistent top status bar: `20 PDFs | 20 Extracted | 14 Flags to Check | 186 Relationships Active (0 Hidden)`.

#### Screen 1: **1. Corpus & Extract** *(Stages 1–3)*

* **What the user sees:**
* Compact top card: **Project Scope** (Topic, Focal Outcome, Inclusion criteria — editable inline).
* Drag-and-drop PDF uploader + clean table of papers (`Citekey`, `Year`, `Theory`, `Design/Method`, `Sample N`, `Country`, `Rows Extracted`, `Flags`, `Status`).


* **What the user decides:** Which PDFs belong in the study; clicks **"Extract Unprocessed Papers"** (all papers run on the same v5.1 prompt).

#### Screen 2: **2. Audit & Harmonize** *(Stages 3–4 — Exception-Only)*

* **What the user sees (3 compact sub-tabs, no silent drops):**
1. **Flagged Rows (`14` items):** Shows *only* `UNVERIFIED` quotes, `omnibus_summary` rows, and multi-group moderators alongside the yellow-boxed PDF page. Verified direct rows are auto-active and collapsed under an optional "View all" toggle.
2. **Construct Check:** Grouped list showing `Construct Name`, `Role Tag` (`Antecedent / Mediator / Outcome / Trait-Context`), `Raw Variables`, and a warning badge on any **Cross-Theory Alias** (e.g., `PEU [TAM] ↔ Effort Expectancy [UTAUT2]`).
3. **TCCM Concept Matrix (Read-Only Preview):** Instant gratification — user immediately sees their corpus summary (`18/20 PLS-SEM`, `16/20 Intention DV`, `0 Experiments`, construct frequency heatmap) *before* touching gap chat.


* **What the user decides:** Fix or delete flagged extraction errors; approve/reject cross-theory family links; confirm outcome splits (e.g., keep *Use Intention* separate from *Recommendation Intention*).

#### Screen 3: **3. Evidence & Gaps** *(Stage 5)*

* **What the user sees:**
* **Left pane — Evidence Explorer (Deterministic):** Pick any focal construct or pair (e.g., `Perceived Enjoyment` + `Use Intention`) to see *all* Direct, Mediated, and Moderated tests with exact `[citekey, p. X]` quotes, plus three automatic deterministic panels: (a) **Method/Context/Outcome Gaps**, (b) **Linked Author-Stated Future Research**, (c) **Evidence Strength & Mechanism/Boundary Gaps** (honestly flagging *"Not enough papers"* where thresholds aren't met).
* **Right pane — Grounded Gap Assistant:** Ask a focused question (or click "Draft Gap Card" on any deterministic finding). Shows a structured Gap Card with **Evidence Strength badge**, exact quotes, a **"Check OpenAlex (Top 5 External Papers)"** button, and **Approve / Edit / Reject**.


* **What the user decides:** Which 1–3 gaps are theoretically meaningful and survive the external OpenAlex sanity check.

#### Screen 4: **4. Research Model & Hypotheses** *(Stages 6–7)*

* **What the user sees:**
* Accessible anytime (seeded from an Approved Gap OR built from scratch by choosing a Focal DV + Primary Theory).
* **Left pane — Interactive Model Builder:** Select **Primary Theory**, add/remove constructs by role (`IV`, `Mediator`, `Moderator`, `DV`, `Control`), and wire directed edges (`From`, `To`, `Type: Direct / Med / Mod`, `Target Path` for moderators, `Direction: + / -`, `Hypothesis ID`).
* **Right pane — Live Diagram & Hypothesis Cards:** Live Graphviz DOT diagram (auto-updating on every edit) + per-hypothesis cards showing **Library Evidence (`+2, ns1` + quotes)**, **"Find Missing Citations (OpenAlex)"** button for unsupported paths, and LLM-drafted **Theoretical Argument ("Why") + Formal Hypothesis Statement**.


* **What the user decides:** Causal structure, chosen theory, directional commitment (`+` or `-`, never `"?"`), control variables, and final edits before clicking **Export to Word (`.docx`) / Excel (`.xlsx`)**.

---

### 3. Redesigning Gap Finding for a Small Library ($N = 8\text{–}30$ Papers)

Stop treating an 8–30 paper folder as a meta-analytic graph. Split gap rules into **three tiers by corpus size** and enforce explicit **"Not Enough Evidence"** gates:

| Gap Type (Müller-Bloch & Kranz, 2015) | Valid at $N = 8\text{–}30$? | Minimum Requirement to Fire | Deterministic Logic & Honest Guardrail |
| --- | --- | --- | --- |
| **A. Methodological / Design / Outcome Gap** | **Yes (Strongest at small $N$)** | $\ge 5$ papers | Paper-level TCCM audit: fires if $>75\%$ share one design/estimator (e.g., cross-sectional PLS-SEM) or one outcome class (self-reported intention, $0\%$ actual behavior). Always labels scope: *"Within your $N=20$ corpus..."* |
| **B. Author-Stated Limitations & Future Research** | **Yes (Strongest at small $N$)** | $\ge 2$ papers mentioning same theme/construct | Extracted cleanly in Prompt v5.1 (not brittle regex) + linked to constructs/families via fuzzy + alias match + grouped by theme with verbatim quotes and PDF pages. |
| **C. Thin Evidence / Under-Replicated Focal Path** | **Yes (Descriptive)** | $1\text{–}2$ direct tests on a user's focal pair | Replaces false "knowledge void" claims: reports *"Thin evidence ($k=1$ direct, $k=1$ mediated via Attitude, $k=1$ moderated by Risk Aversion)"* instead of pretending it's untested or well-established. |
| **D. Missing Mechanism (Unmediated) / Unstudied Moderator** | **Yes (Conditional)** | $\ge 2$ papers test $X \to Y$, $0$ test a mediator (or $0$ test moderators) | Includes **mediation and moderation rows** (currently ignored!). Fires only on pairs actually established in the corpus; never proposes traits/demographics as DVs. |
| **E. Context / Population Dominance** | **Conditional** | $\ge 8$ papers with country/segment coded, $>70\%$ in 1 country/segment | Computed at **corpus level** (not per $X \to Y$ pair, which returned 0 candidates at $N=8$). Prompt explicitly warns user: *"Geographic absence alone is not a theoretical gap — explain why context changes the mechanism."* |
| **F. Conflicting Evidence** | **Only with strict guardrails** | $\ge 3$ papers on the **exact same native construct pair** (or $\ge 4$ across flagged cross-theory aliases) with $\ge 2$ opposing signs | **Below threshold ($k < 3$):** Do NOT emit a "Conflicting Evidence Gap Card." Display an honest info card: **`Insufficient Replications (k=2: 1+, 1ns; cross-theory TAM vs. UTAUT2)` — Cannot claim empirical conflict yet; investigate measurement/theory differences instead.** |
| **G. Untested Pair (`common_untested` 2b) & Graph Bridge (`2a`)** | **NO at $N < 30$** | $\ge 30$ topically homogeneous papers + valid `construct_role` filter (`antecedent -> outcome` only) | **Disable automatic 2b gap cards below 30 papers.** Replace with a manual *"Check a Specific Pair"* lookup where the user picks $X$ and $Y$, and the app honestly reports: *"0 direct tests in your 20 papers — verify externally via OpenAlex before claiming a gap."* |

**How to display "Not Enough Evidence" honestly in UI:**
Show a compact **Corpus Readiness Strip** at the top of Screen 3:

* `Method & Author-Stated Gaps: Ready (20 papers)`
* `Mechanism & Thin-Evidence Synthesis: Ready (20 papers)`
* `Empirical Conflict & Untested-Pair Graph Rules: Locked / Low-Power (need ≥3 replications per pair or ≥30 papers; currently only 5 pairs have ≥2 papers)`

This immediately transforms a fatal methodological weakness into a **methodologically rigorous feature** that PhD committees will respect.

---

### 4. Redesigning Hypothesis Writing & Interactive Model Building

#### Required Data Record per Hypothesis (`HypothesisSpec`)

Stop generating hypotheses from a bare `(X, Y)` tuple. Every hypothesis in `research_models` must store:

1. **`id` & `role`:** `H1`, `direct | mediation | moderation`.
2. **`nodes`:** `source_construct`, `target_construct`, optional `mediator` or `moderator` + `target_hypothesis_id`.
3. **`direction`:** `+` or `-` (or `group_difference` for categorical moderators) — **never `"?"**`. If library evidence is mixed, force the user to either commit to a direction justified by theory OR add a moderator hypothesis explaining the split.
4. **`primary_theory`:** Named theory (e.g., *Behavioral Reasoning Theory*, *UTAUT2*, *Cognitive Appraisal Theory*) selected by the user.
5. **`theoretical_mechanism` ("Why"):** 2–3 sentences explaining the causal logic from `primary_theory` (Sutton & Staw, 1995).
6. **`evidence_pack`:** Structured list from SQLite:
* `supporting`: `[{citekey, page, quote, sign, effect_size, native_label}]`
* `contrasting`: `[{citekey, page, quote, sign, theory_note}]`
* `evidence_status`: `replicated (≥2)` | `thin (1)` | `mixed` | `novel_in_corpus (0)`


7. **`external_search_suggestion`:** Auto-generated OpenAlex query (`"perceived enjoyment" AND "innovation resistance" AND ("generative AI" OR chatbot)`) + cached top-5 OpenAlex hits (`title, year, citations, doi, abstract_snippet`).

#### Suggesting Missing Papers (Practical, Zero-Hallucination)

Whenever a planned edge has `evidence_status == "novel_in_corpus"` or `"thin (1)"`:

1. Display an amber badge: **`Needs Supporting Literature (0–1 papers in library)`**.
2. Provide a 1-click **"Search OpenAlex for this Edge"** button that runs 1 deterministic query using `source_construct` aliases + `target_construct` aliases + domain keywords (from Project Scope).
3. Render the **top 5 real OpenAlex papers** (title, year, journal, citation count, DOI link, abstract snippet) directly inside the hypothesis card.
4. Let the user click **"Attach as External Reference"** (saving title/year/DOI into the hypothesis's `external_refs` list) or **"Download PDF & Add to Corpus"**. The LLM never invents citations.

#### Interactive Model Canvas (Realistic for Streamlit + 10 Days Left)

* **Safe, Zero-Dependency Path (Recommended for 10-day deadline):** Build a responsive two-column **Interactive Model Studio** using native Streamlit (`st.data_editor` + quick-add popover) + your existing **Graphviz DOT** renderer (`st.graphviz_chart`):
* *Left column:*
1. **Construct Palette** (multi-select from library constructs + "Add Custom Construct", each tagged `IV / Mediator / Moderator / DV / Control`).
2. **Interactive Edge Table (`st.data_editor`)**: User adds/edits/deletes rows (`ID`, `From`, `To`, `Role`, `Mod Target`, `Sign (+/-)`, `Include?`). Changing any row immediately re-renders the diagram and recalculates the attached SQLite evidence pack.
3. **Control Variables Picker:** Multi-select pre-populated with controls extracted from the corpus (`age`, `gender`, `AI experience`, `travel frequency`), each with a 1-line theoretical justification field (Bernerth & Aguinis, 2016).


* *Right column:* Live **Graphviz DOT** diagram color-coded by evidence strength (solid green = replicated, dashed amber = thin/mixed, dotted blue = novel/proposed gap) with rank alignment (`IVs` left $\to$ `Mediators` middle $\to$ `DV` right; `Moderators` top; `Controls` bottom) + hypothesis cards underneath.


* **Post-deadline Drag-and-Drop Option (Do NOT attempt in 10 days):** `streamlit-flow-component` (verified on PyPI, v1.6.1, Feb 2025, React Flow wrapper) allows drag-and-drop node/edge wiring in Streamlit, **but compatibility with Streamlit 1.67 + Python 3.14 is unverified** and debugging custom JS components can easily burn 3 days. Stick to native `st.data_editor` + live Graphviz DOT for your submission.

---

### 5. Prioritized 10-Day Plan (Using Remaining ~1.5 Weeks)

Anchored on the **10 days remaining** you stated in the first turn. Every item has an acceptance criterion tied directly to your existing eval harness or the 10 proposal test questions.

| # | Change | Effort | Target Days | Measurable Acceptance Criterion |
| --- | --- | --- | --- | --- |
| **1** | **Upgrade Extraction to Prompt v5.1 + Re-extract All 20 Loaded PDFs** (add `group_diff_sig/ns` enum for categorical moderators; extract structured `author_gaps` with page + constructs; require table values on omnibus prose; unify all 20 papers onto v5.1) | **M** | Days 1–2 | `20/20` papers on v5.1 in SQLite; `UNVERIFIED` quote rate $< 10\%$ across corpus; `0` categorical moderators coded as `linear_*`; eval harness run on 5 hand-coded tourism papers achieves $\ge 85\%$ row recall and $\ge 90\%$ exact-or-fixed page grounding. |
| **2** | **Eliminate Silent Dropping + Switch to Exception-Only Audit UI** (include `suggested` rows in graph/gaps with warning badges; show only `UNVERIFIED` / `omnibus_summary` rows in Screen 2 triage) | **S** | Day 2 | `0%` of extracted rows silently excluded from graph/gaps (recovers all 33 previously dropped rows); all 5 Seyfi barrier replications appear in the evidence matrix. |
| **3** | **Fix Construct Taxonomy & Normalization** (add `construct_role` enum; split `Use Intention`, `Purchase Intention`, `Recommendation Intention`; separate native `construct` from flagged `cross_theory_family`; fix `Customer Type` vs `Generation` bug) | **S–M** | Day 3 | `0` traits/demographics tagged as `outcome`; `0` unflagged cross-theory merges (`PEU`/`Effort Expectancy`); manual audit of all constructs across 20 papers shows $\ge 90\%$ clean mapping. |
| **4** | **Add Deterministic TCCM Matrix + Full Direct/Mediated/Moderated Evidence Roll-up** (stop discarding the ~32% mediation/moderation rows from synthesis queries) | **S** | Day 4 | TCCM table renders paper counts for Theory, Context/Country, Design/Estimator, and Outcome class; querying `Enjoyment -> Use Intention` deterministically returns direct (`Foroughi_2025`), mediated (`AbouShouk_2025`), and moderated (`Foroughi_2025`) rows with exact pages. |
| **5** | **Rebuild Small-Corpus Gap Finders & Min-Count Gates** (disable naive `2b common_untested` when $N < 30$; implement Method/Outcome Audit, Thin-Evidence/Unmediated finder, Linked Author-Stated Gaps, and honest `Insufficient Evidence` gate for Conflict when $k < 3$) | **M** | Days 4–5 | On 20 papers: `0` absurd trait-as-DV gap candidates; `0` false conflict cards on $k=2$ cross-theory pairs; author-stated construct link rate rises from `10%` (6/63) to $\ge 70\%$; Corpus Readiness Strip accurately displays locked vs. active rules. |
| **6** | **Enforce Gap Agent Provenance Lock & Deduplication** (deduplicate by `(X, Y, family)` before card writing; deterministic post-check verifying card constructs/claims match retrieved evidence pack and do not claim "untested" when an edge exists in DB) | **S** | Day 6 | `0` duplicate `(X, Y)` cards per query; `0` hallucinated RQ rewrites (re-running *"enjoyment and intention to use"* produces an accurate thin-evidence/mechanism/barrier-integration answer matching the DB). |
| **7** | **Replace Multi-Loop OpenAlex Critic with 1-Click External Sanity Check** (deterministic query $\to$ display top 5 OpenAlex papers with DOIs/abstracts directly on Gap Card and Hypothesis Card) | **S** | Day 6 | External check executes in $< 3$ seconds per card without extra LLM loops; displays $\ge 3$ real clickable OpenAlex DOIs on 10/10 test queries. |
| **8** | **Collapse UI to 4-Screen Standard Flow + Upgrade Model Builder Canvas** (4 top screens; unhide Model Builder; add `st.data_editor` edge wiring + Primary Theory + Control picker + live evidence-colored Graphviz DOT + `direction` required without `"?"`) | **M** | Days 7–8 | End-to-end walkthrough from loaded PDFs $\to$ cited Gap Cards $\to$ exported Word/Excel Research Model takes $\le 4$ screens; `0` `"?"` edges in saved models; every hypothesis card includes `theory`, `mechanism_why`, `direction`, and cited evidence (or OpenAlex suggestions). |
| **9** | **Build Unbiased 10-Question Answer Key & Vector-RAG Baseline** (write 10 gold questions + `[citekey, p. X]` answers *before* running systems: 4 author-stated, 3 focal-path synthesis, 3 method/context audit; build 50-line chunked vector-RAG baseline using the **same free LLM** and **same 20 PDFs**) | **M** | Day 9 | 10-question benchmark JSON committed before run; vector-RAG baseline runs end-to-end on all 10 questions with logged outputs. |
| **10** | **Run Blind Evaluation, Compare vs. Baseline & Package Report** (score Research EZ vs. Vector-RAG on top-3 accuracy, strict citation accuracy, hallucination/false-gap rate, and schema completeness; document Time Machine descoping honestly) | **S** | Day 10 | Completed evaluation table ready for defense: targets $\ge 80\%$ top-3 accuracy, $\ge 90\%$ strict citation accuracy (exact page + direction match), `0%` false/hallucinated gaps, beating vector-RAG on citation fidelity and structured evidence recall. |

---

### 6. What Should Be REMOVED or Simplified Immediately

Cut aggressively — every hour spent maintaining dead weight steals from gap accuracy and your 10-day evaluation:

1. **REMOVE from UI & Demo Scope — Paper Discovery / OpenAlex Snowballing (`Step 1b`, `candidates` table):** ResearchRabbit, Litmaps, and Elicit already win here. Keep OpenAlex strictly as a lightweight **novelty/citation lookup helper** inside Screens 3–4.
2. **REMOVE / ARCHIVE — All ~12 Unwired Backend Modules:** Zotero sync, PRISMA screening, background job queue, table auditor, effect classifier, and duplicate `APP.py` legacy tab embeds. Move them to an `_archive/` folder (or leave untouched and unreferenced) so they stop bloating the mental model and codebase.


3. **REMOVE — Naive `common_untested` (Rule 2b) on Small Corpora ($N < 30$):** It is the single biggest producer of laughable, causally nonsensical gaps (`Enjoyment -> Consumer Innovativeness`). Disable it by default below 30 papers.


4. **REMOVE — Automated 3-Loop OpenAlex Critic Rewriter (`Step 6c`):** Burned LLM calls only to stamp every single card `partly_done`. Replace with a 1-click deterministic OpenAlex preview for the human researcher.


5. **REMOVE — Mandatory Per-Row & Per-Variable Gating:** Stop forcing 117 row approvals and 71 variable confirmations before showing synthesis. Replace with **exception-only triage** + active-by-default verified rows.
6. **SIMPLIFY — Trilingual UI (VI / EN / zh-TW):** Freeze the UI in **English only** for the next 10 days (academic papers, constructs, Gap Cards, and OpenAlex queries are already in English). Do not spend a single minute synchronizing 3 language dictionaries while refactoring screens.


7. **SIMPLIFY — Time Machine Evaluation:** Drop implementation for this 10-day course submission because your 20-paper GenAI-tourism corpus is temporally clustered in 2024–2025; replace it in the report with an explicit methodological explanation + your 5-paper gold extraction audit and 10-question RAG comparison.


8. **SIMPLIFY — LangGraph Orchestration Complexity:** Keep LangGraph `interrupt()` only where you actually need human approval (Gap Card approval & Model export) — do not wrap simple deterministic queries or 1-click OpenAlex lookups in multi-node LLM agent loops.

---

### Final Verdict

**Keep the structured extraction-to-evidence core, but replace the gap-finding philosophy and collapse the UI.** Your project went astray because it built **software-first** (17 views, 60 modules, naive graph-counting rules) instead of following the **standard PhD research method** (TCCM audit $\to$ construct harmonization without jingle/jangle errors $\to$ small-corpus gap synthesis combining method gaps, author-stated limitations, and full direct/mediated/moderated evidence $\to$ theory-driven hypotheses on an interactive model canvas). With 10 days left, ruthlessly cutting the commodity clutter, re-extracting all 20 papers cleanly on v5.1, enforcing honest small-sample evidence gates, and running a clean 10-question benchmark against vector-RAG will turn Research EZ from an over-engineered prototype into a methodologically defensible PhD tool.
