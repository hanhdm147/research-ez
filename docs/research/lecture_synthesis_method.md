# Lecture notes: building a synthesis table and turning it into research gaps

Source: a lecturer's three recordings on literature synthesis, summarized by Gemini from the audio
(2026-12-09). The lecturer's workbook has two halves:

- **Left half, thematic map (1 row = 1 paper):** recordings "1 part1" (building it) and "1 part2" (writing it up).
- **Right half, gap mining (atomic rows):** recording "2" (variables, triplets, contradictions, problematization).

Design input, not a specification. Nothing here is built yet. Timestamps are in Gemini's extraction.

## A. Left half: systematic review and thematic map

### Table fields
- Corpus: paper ID (matches the numbered PDF), title, database source, year, language, subject area, document
  type, title/abstract screening status. Source database must include both Scopus and Web of Science for a
  systematic review (one database is accepted only for bibliometrics).
- **Characteristic 1:** the one thing that makes the paper stand out (a new variable, a theory test, a new
  sample, a context, a method). **Characteristic 2:** a reserve angle, used only to re-cluster later.
- **Sub-cluster** (from an extensible dropdown list) then **Cluster** (4 to 8 top-level groups). About 70 to 90
  characteristics reduce to 15 to 20 sub-clusters.
- Representative-paper flag and citation key; cluster gap note linked to the proposed model or hypothesis.
- Coder 1 / Coder 2 assignment and conflict note.

### Workflow
1. Funnel: broad topic, then one focal stream, then a full-text review of **50 to 100 papers** (up to about 150).
2. Search both databases, deduplicate, hard-filter (time window, language, subject area, document type; an
   industry keyword only if the thesis is industry-specific), then screen title and abstract, then read.
3. Code Characteristic 1 / 2 per paper. Seed a starter list of sub-clusters from prior reviews or a quick scan;
   add new sub-clusters while coding. Group sub-clusters into clusters; split an oversized sub-theme.
4. Position the study: pin it on one cluster or sub-cluster to find the directly competing papers.
5. Write up: figure or table of the taxonomy first. Per cluster: a lead-in with the paper count and the
   sub-clusters, then sub-cluster paragraphs in "continuous inline citation" style (concept, then citation), never
   study by study. In a journal article cite about 5 to 10 representative papers of a large sub-cluster.
6. End each cluster with its gap, linked to the proposed model.
7. Domestic (non-English) papers are slotted into the existing sub-clusters after the international taxonomy is
   locked, so the thesis and the journal article share one structure.
8. Two coders classify independently and reconcile; this documents objectivity.

### Mistakes
- A summary list instead of a thematic synthesis; treating bibliometric clustering or an AI metadata dump as a
  systematic review.
- One database only; Google Scholar as the main database; a corpus of 200+ papers or too few.
- **Filtering by citation count or by journal** (drops new papers, breaks coverage); an industry filter the thesis
  does not need; a rigid recent-year cutoff on a historically anchored topic.
- Coding by variable names only (the default bias of novices and of AI); a single coder.
- A separate "domestic studies" cluster; merging Scopus and WoS blindly before bibliometrics.

## B. Right half: atomic coding and gap mining

### Table design
- **One variable per row (atomic).** A paper has many rows: one IV, one DV, or one linked triplet.
- Mediation triplet `From (X) | Mediator (M) | To (Y)`; moderation triplet `From (X) | Moderator (W) | To (Y)`.
- Result: direction (positive / negative) and significance (significant / not significant).
- Context: country, industry, target sample, year. Theories: up to three columns.
- Operationalization: scale and dimensions (primary data) or proxy and formula (secondary data).

### Workflow
1. Fix the focal outcome Y; code every paper into atomic rows.
2. Structural gaps by filtering. Theory novelty: a theory absent, or two theories never combined. Contradictions:
   for one X to Y path split studies by sign and significance; read the conflict as room for a mediator,
   moderator or boundary condition.
3. Count and cluster: for a target Y (new IVs) or a pair (X, Y) (new M or W) list variables with frequency and
   latest year; cluster into conceptual families.
4. Candidate variable. Path A: rare and recently appearing (emerging trend, weaker novelty). Path B (stronger): a
   new variable from the same family as a cluster that works. A significant result gives a new link; a
   non-significant one gives the story of why it differs from its family.
5. Constrained AI suggestion: one close variable per cluster, tested empirically with a validated scale or formula,
   as a table (cluster, variable, rationale, source paper). Then verify every source paper by hand, because AI tools
   often read titles and abstracts only.
6. Combine 2 to 3 contributions (theory, new variable or path, measurement, context, method).
7. Move from gap-spotting to problematization: map the domain, find the taken-for-granted assumption in the
   dominant pattern, challenge it with a real-world tension, propose an alternative lens (upstream, downstream
   or construct split), cross-check the table, then write the gap as a critique of the assumption.

### Mistakes
- One paper per row; mediators or moderators without X and Y; a new variable without clustering the existing ones.
- A construct with no validated scale or formula.
- Deleting non-significant moderators in a panic; being suspicious only of failures.
- Trusting AI-suggested variables and citations without reading the papers.
- Claiming statistical software (SmartPLS, AMOS, Stata, EViews) as a methodological contribution.
- "First study in country or industry X" as the only gap; confusing a gap ("not studied") with a contribution
  ("why it matters").

## C. Feature ideas from the extraction (not decided)

Left half: seed-and-grow sub-cluster tagger (inline "add new"); two-level consolidator with paper counts, a
4-to-8 cluster health meter and a split suggestion; "pin my study" selector that scopes later checks; variable-only
bias warning; continuous-citation prose drafter with a representative-paper picker; cluster-to-gap-to-model
alignment; journal / dissertation switch for domestic papers; corpus guardrail strip (two databases, 50 to 100
band, no citation-count filter, PRISMA counts); two-coder diff view.

Right half: column-role mapper with an atomic view; theory frequency and theory x theory co-occurrence (zero cells
highlighted); contradiction scanner per (X, Y); frequency and recency table with editable clustering; constrained AI
neighbor-variable generator behind a verification checklist; contribution composer with guardrails; two-stage gap
statement (evidence draft, then problematization wizard) with a weak-claim linter.

## D. Tensions with current product rules (decide before building)

- AI-written review prose: `docs/feedback_backlog.md` lists an AI-written Introduction / background prose as "not
  planned", and FB-61 says the AI does not write the theoretical framing of gaps. A continuous-citation prose
  drafter needs a rule such as "drafts only from approved cells, every sentence carries its citation, the user
  edits and owns the text".
- Journal tiers: the app ranks and badges by tier; the lecturer warns against filtering by journal or citations.
  The app keeps search broad and only ranks, which is compatible. Keep "no hard tier filter" visible.
- Databases: the lecturer expects Scopus + Web of Science; the app searches OpenAlex. Say so in the PRISMA text.
