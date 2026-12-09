# UI redesign: four linear screens, study table, exception-only review (2026-12-04)

Backlog items: FB-54 to FB-62 in `docs/feedback_backlog.md`. Agreed by Hân with an external AI on
2026-12-04, after she found the batch A/B flow messy.

## Principle

Research EZ automates the researcher's **know-what**: finding papers, extracting tested relationships,
counting, summarising and formatting. It leaves the **know-why** to the researcher: judging quality,
choosing gaps, the theoretical argument and decisions on construct aliases.

| The AI may | The AI must not |
|---|---|
| assemble verified facts and quotes | write a critical appraisal |
| write APA citations | write theoretical rationales for hypotheses |
| give descriptive corpus tallies | frame a gap theoretically |
| backfill metadata from Crossref | merge cross-theory aliases automatically (EE ~ PEOU, ...) |
| merge trivial spelling variants | |

## Flow

1. **Papers**: import, analyse, scope fields (review topic, focal DV). An empty library shows the
   "Research EZ fits / does not fit" box. Home is removed.
2. **Audit & Harmonize**: exception-only review of rows (about 10–20 % of rows), variables → constructs.
3. **Lit Review Table & Gaps**: the 15-column study table (centre of the app), optional "group by
   theme" view, gaps.
4. **Model Studio**: research model from the approved gaps and the library evidence.

A stepper and a "Next" button lead from one screen to the next.

## Study table (one row per paper)

`study_id`, `citation_and_journal`, `theories_used`, `research_focus` (≤ 35 words), `antecedents`,
`mediators`, `moderators` ([Interaction] / [MGA]), `outcomes`, `results_summary`, `research_design`,
`analytic_method`, `sample_n_and_profile`, `context_geo_and_setting`, `author_gaps` (with [p.X]),
`theme`.

Columns 5–9 are **derived** in Python from the `relationships` table (the child table, one row per
path). The user edits child rows; the study row is rebuilt. Excel export: Sheet 1 = study table,
Sheet 2 = paths, plus a `.bib` file. Phase 2 (not now): theory_role, measurement_specs, controls,
critical_appraisal, R² / fsQCA.

## Dual role of attitude-type constructs ([M→O])

A construct that is predicted and also predicts something was always read as a mediator, so
consequences such as intention or attitude were missed against thesis Table 2.1 (18 of 26 on
2026-12-04). New rule:

- **Tier 1** (conative / behavioural: intention*, continuance*, willingness*, behaviour, WOM,
  recommendation, loyalty, brand love): always an outcome, even with outgoing edges.
- **Tier 2** (attitude, satisfaction, perceived value): outcome and [M→O] when every outgoing edge
  goes to a Tier-1 outcome and the construct has an upstream mediator or ≥ 2 antecedents.
- **Tier 3**: everything else keeps the current rule.

The user can override the role. The graph and the gap finders never count a [M→O] construct twice.
**Caveat:** the rule was derived from Table 2.1 itself, so the recall gain measured on that table is
optimistic; every report that shows it says so.

## Single source for counts

Every counter, badge and export reads one shared function, so screens can no longer disagree
(before: 269 / 256 / 0 of 20 for "rows to check" on different screens).

## Freeze

The modules of PRs #2–#18 that are not wired into the UI stay unwired until the 10-question
evaluation (FB-16).
