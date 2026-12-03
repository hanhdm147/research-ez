# Feedback backlog

Every UI or accuracy remark from the user is logged here first. The items are implemented together in
**one batch** (one plan, one round of tests, one commit), not one by one. When a batch is done, move its
items to "Done" with the date and the commit.

Status: `open` (logged, not planned) · `planned` (in the next batch) · `done`.

## Open

Design note for FB-01 and FB-05 to FB-08 (external AI proposal, adopt / change / to check):
`docs/design_extraction_v5_and_model_builder.md`.

### FB-01 · Duplicate relationships in one paper (mediation hypotheses drawn as extra direct edges) · done (batch 1)
- **Logged:** 2026-12-03, from a screenshot of 2. Review › One at a time, paper `Chauhan_2025`.
- **What the user sees:** the research model has many labels on the same edge, e.g.
  AI Anthropomorphism → Attitude carries H3, H11 (and H14/H16 are drawn on other segments),
  AI Anthropomorphism → Data Privacy Concern carries H1, H14, H15. The paper looks like it has far more
  relationships than it really tests.
- **What the database holds (read-only check on `research_gap.db`, 2026-12-03):** 19 rows. H1–H10 are
  `direct`; **H11–H19 are 9 `mediation` rows** stored as plain X → Y pairs (for example H14
  "AI Anthropomorphism → Attitude, mediation", H15 and H17 "AI Anthropomorphism → Behavioral Intentions,
  mediation"). The mediator **is** stored (`relationships.mediator`, e.g. H11 = AI Anthropomorphism →
  [Attitude] → Behavioral Intentions). `core/model_diagram.py` draws every mediation row as two legs,
  X → M and M → Y, each labelled with the hypothesis id, so the indirect paths pile their labels on the
  direct edges (Attitude → Behavioral Intentions shows H5, H11, H12, H13: only H5 is a direct test).
- **Why it matters beyond the drawing:** the graph and the gap map count every approved row as a test,
  so indirect-effect rows inflate the number of tests on direct edges and can hide or invent gaps.
- **Direction for the fix (to decide in the batch):**
  1. Research model drawing: label each edge with its direct hypotheses only; show an indirect path
     in another way (for example a separate "indirect effects" list under the drawing, or a thin dotted
     X → M → Y overlay with its own legend), so the edge labels match the row list.
  2. Row list in Review: show a mediation row as "X → [M] → Y" so it reads the same as the drawing.
  3. Extraction prompt: keep one row per indirect path with the mediator field filled (it already is for
     Chauhan_2025); check that the AI does not also write the same path as an extra direct row.
  4. Graph / gap map: count `direct` rows as tests of X → Y; count mediation rows separately (they can
     feed a "mediator" gap type later).
  5. Re-run the eval harness and the paper `Chauhan_2025` to check the duplicates are gone.

- **Follow-up remark (2026-12-03, second screenshot):** "the drawn model does not follow the row list:
  Attitude → Behavioral Intentions has H5, H11, H12… but the list has no such rows". Same cause: the
  list shows H11 as AI Anthropomorphism → Behavioral Intentions (X → Y), while the drawing puts H11 on
  the legs AI Anthropomorphism → Attitude and Attitude → Behavioral Intentions. Fixed by points 1–2.

### FB-05 · Too many rows and wrong H labels in a moderation paper (Foroughi_2025, UTAUT2) · done (batch 1)
- **Logged:** 2026-12-03, three screenshots of 2. Review for `Foroughi_2025` (research model, row list,
  evidence card) and the paper's Fig. 1.
- **What the user sees:**
  1. The research model is unreadable: 12 moderation arrows into junctions on the 6 UTAUT2 edges.
  2. The H labels differ from the paper: Fig. 1 has the moderations of personal innovativeness as
     **H7a–f** and of risk aversion as **H8a–f**; the app shows H8a–f and H10a–f (and H7 / H9 as direct
     effects of the two moderators).
  3. A card titled "Habit → Intention to use ChatGPT" shows the quote "Personal innovativeness does not
     moderate the impacts of other predictors…": it reads like evidence for a direct effect.
  4. Far too many rows overall.
- **What the database holds (read-only check, 2026-12-03):** 25 rows. 8 direct rows with ids (H1–H7, H9);
  12 `moderation` rows (H8a–f moderator = personal innovativeness, H10a–f moderator = risk aversion) whose
  quotes are one or two summary sentences shared by all six; and **5 extra `direct` rows with
  hypothesis "NA" (rows 21–25)** that come from a ranking sentence ("…hedonic motivation at 99.29%,
  personal innovativeness…", an importance/ANN result), duplicating direct edges that already exist.
  The card in point 3 is the moderation row H8f (Habit × personal innovativeness): the moderation is
  stored, but the card title and the list show it as a plain X → Y, like a direct row.
- **Direction for the fix (to decide in the batch, together with FB-01 and FB-06):**
  1. Card and list: show a moderation row as "X → Y, moderated by W" (and a mediation row as
     "X → [M] → Y"), with its own badge, so it never looks like a direct test.
  2. Research model drawing: draw moderators once per moderator (one dashed arrow into a box listing the
     moderated edges), or collapse them into a legend; keep direct edges readable.
  3. Extraction prompt: copy hypothesis ids exactly as the paper's hypothesis table / model figure numbers
     them (no renumbering); do not turn rankings (importance-performance, ANN, relative importance %)
     into extra direct rows; one row per tested hypothesis.
  4. Graph / gap map: count direct rows only as tests of X → Y (same as FB-01 point 4).

### FB-06 · Idea: identify the paper design first, then extract with a design-specific route · done (batch 1, one-call version)
- **Logged:** 2026-12-03 (user idea, after FB-01 and FB-05).
- **Idea:** before extracting relationships, classify the paper:
  - **Survey / linear model** (regression, t-test, CB-SEM, PLS-SEM…): these papers almost always have a
    hypothesis list or table and a research-model figure. Extract that list first (ids, X, Y, role,
    moderator/mediator), then fill each hypothesis with its result and quote from the results table.
    The hypothesis list becomes the anchor: no row without a hypothesis id unless it is clearly an extra
    tested path, ids are never renumbered, and the count of rows is bounded by the paper's own model.
  - **Experiment** (manipulated factors, conditions, ANOVA, contrasts): sometimes a model and hypotheses,
    often not. The user is not familiar with this design and will ask an external AI for an extraction
    route (for example building a causal tree / analysis scenario of factors → conditions → outcomes
    first, then asking the extraction model to fill it). Add its proposal here when it arrives.
  - **Other** (qualitative, review, meta-analysis): keep the current route or skip.
- **Fits with:** `PROMPT_VERSION` in `core/extract_common.py` (v4.2 already skips control variables;
  AP1 added an experimental-paper prompt v4.1), the eval harness (`eval/run_eval.py`, `eval/gold/`) to
  measure the gain on the gold papers, and the proposal's 10 test questions.
- **First step when the batch starts:** a small `paper_design` classifier (one short `ask_json()` call
  on the abstract + method section, Pydantic schema) stored on `papers`, then route the prompt by design.

### FB-07 · Idea: direct X → Y as the main rows; moderators, controls, mediators and theory as notes · done (batch 2)
- **Logged:** 2026-12-03 (user idea; the user is asking an external AI for details).
- **Idea:** research gaps are mainly about X → Y relationships; a moderator adds a boundary condition and
  matters less for finding gaps. So:
  - extraction keeps **direct X → Y** as the main rows (the ones the graph, the gap map and the gap finders use);
  - moderators, control variables, mediators and the **theory** used by each paper are stored as notes
    attached to the paper / relationship (not as extra X → Y rows), and are used later, when a research
    model is being built (FB-08);
  - a **theory gap** is a gap type of its own: a relationship explained so far only with one theory, or
    one that a new theory could explain.
- **Fits with:** FB-01 / FB-05 (the duplicates come from mediation and moderation rows), FB-06 (design
  route), `core/gaps.py` (deterministic gap finders: a theory gap would be a new finder over the notes).
- **Open questions for the batch:** where to store the notes (columns on `relationships` vs a new table),
  whether moderation rows stay visible in Review as "notes", and how the theory names are normalized
  (same dictionary approach as constructs?). Waiting for the external AI's proposal.

### FB-08 · Idea: the app's outcome is a research model (after a gap is chosen) · done (batch 2, MVP)
- **Logged:** 2026-12-03 (user idea; the user is asking an external AI for details).
- **Flow:** pick an approved gap → choose the main variables of the model → the app drafts hypotheses,
  each supported by citations from papers already in the library → when evidence is missing, it suggests
  which papers to add to the library (e.g. OpenAlex snowballing from the gap's papers) → a **dynamic
  research-model canvas** where the user connects variables and gets suggestions for more input variables
  (antecedents, moderators from FB-07 notes, theory).
- **Fits with:** step 6d `core/research_model.py` (gap → research model, Excel / Word export),
  `core/model_diagram.py` (drawing), `core/openalex.py` (paper suggestions), the gap agent (LangGraph,
  every gap approved by the user).
- **Design details pending** (external AI proposal).

### FB-02 · Quick edit inside the relationship card (Review › One at a time) · open
- **Logged:** 2026-12-02 (unified interface plan, not built yet).
- Edit X, Y, sign and role directly on the card instead of opening the full table.

### FB-03 · Shared filter bar for 4. Map · open
- **Logged:** 2026-12-02 (unified interface plan, not built yet).
- One filter bar (year, main results only, estimator, relation type, construct/family level) used by the
  gap map, the graph and the explore view.

### FB-04 · Send an empty map cell to 5. Gaps · open
- **Logged:** 2026-12-02 (unified interface plan, not built yet).
- Clicking an empty cell of the gap map offers "ask the gap agent about this pair", which opens
  5. Gaps with that X → Y pinned.

## Done

Batch 1 (2026-12-03, prompt v5.0):
- **FB-01** – mediation rows are drawn as one indirect path (dotted legs, no H label on the legs) and
  listed under the diagram; only direct rows count as tests of X → Y (`COUNTED_ROLES = ("direct",)`).
  Real re-run of Chauhan_2025 (copy of the DB): 19 rows, one per hypothesis H1–H19, no duplicates.
- **FB-05** – prompt v5 writes a locked hypothesis list first; the deterministic self-check
  (`core/extract_check.py`) fixes labels, fills the target hypothesis of moderation rows, drops NA
  rows that repeat a labelled row and flags summary sentences. Real re-run of Foroughi_2025: 20 rows
  (was 25), labels H8a–f / H10a–f exactly as the paper's text and Table 4 (the figure image uses
  H7a–f / H8a–f, which the text extraction cannot see), no ranking rows, every row has a `table_ref`.
- **FB-06** – the design is classified in the same call (`paper_design`, 7 labels) and stored in
  `papers.design`; theories and control variables are stored too. Not done: separate extraction
  routes per design and the two-call blueprint / populate split (one call is enough so far).

Batch 2 (2026-12-03):
- **FB-07** – theory names are merged across papers (`core/theory.py`: acronyms in brackets, no
  guessing) and a new gap type 6 "theoretical" finds `atheoretical`, `single_theory` and
  `theory_conflict` pairs (`core/gaps.py::find_theory_gaps`). Moderators and mediators stay
  structured rows (not free notes) so they still feed the diagram, the gaps and the model builder.
  Follow-up the same day (Hân: "why do I still review moderation rows?"): Review lists direct rows only;
  moderation / mediation rows are notes on the card of their direct row and follow its decision
  (loose notes: one approve button); the Map counts direct rows only.
  Not done: the 2-hop "unconnected theory bridge" rule.
- **FB-08** – the research-model builder (step 6d) now shows the library evidence of every
  hypothesis (papers, signs, their theories) or "needs citation", a Boolean search query for paths
  without papers and a direct OpenAlex search (`search` parameter, checked in the docs), suggestions
  from the library (antecedents, outcomes, mediators, moderators, each backed by N papers), and lets
  the reviewer add suggestions / drop hypotheses and rebuild. Not done: a drag-and-drop canvas
  (the `streamlit-flow-component` API was not verified), figure export as SVG / PNG.
