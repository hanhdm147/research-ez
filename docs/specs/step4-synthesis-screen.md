# Spec: step 4 (Lit Review & Gaps) built on the Reader synthesis matrix

Status: proposed 2026-12-09, approved in outline by Hân the same day (MVP scope). Spec and test list wait for her
final approval; then the tests are written and locked. Source ideas: `docs/research/lecture_synthesis_method.md`.
Deadline: demo 15/12 (items 0 and 1), item 2 and 3 by about 19/12, course ends 22/12.

## 1. Goal

Step 4 turns the papers the user has read into (a) a **thematic map** (1 row = 1 paper, Characteristic 1 / 2,
sub-cluster, cluster) taken from the Reader matrix, (b) an **evidence explorer** (X to Y table, frequency and
recency per Y, outcome conflicts) taken from the Reader hypotheses, and (c) a **gap card** with contribution
pillars, a four-box problematization and a weak-claim linter. The user writes the claims; Python counts and
checks; no AI writes review prose or gap text (FB-61, backlog "not planned").

## 2. Not in scope

Any change to the Reader extraction schema or prompt (option C); AI clustering or AI-suggested variables;
AI-written review prose; domestic-paper toggle; two-coder diff; Scout 50 to 100 paper warning; theory frequency
and theory-pair list and the IV family tag (only if time remains after item 3, then a separate spec).

## 3. Items (one branch each, merged before the next starts)

### Item 0: project scope on step 4 (branch `step4/0-project-scope`)
- A project selector at the top of `ui/v2/page_litreview.py`: "All papers" or one project from
  `core.library_storage.list_projects()`. Session key `lr_scope`; default is the value of `ls_scope` when set, else
  "All papers". Widget key `lr_scope_pick`.
- Everything on the screen (log box counts excepted, they stay global) uses `items = [shortlist rows of that
  project]`: `framing.table_rows(items)`, `framing.gap_leads(items)`, `framing.tested_hypotheses(items)`.
- The PRISMA box gets one caption (3 languages): the search used OpenAlex only, not Scopus or Web of Science.
- `st.tabs` with key `lr_tab`: "Table and log" (log box, table), "Thematic map" (item 1), "Evidence" (hypothesis lookup
  now, explorer in item 2), "Gap cards" (leads, cards). Empty tabs show a one-line translated hint.
- Files: `ui/v2/page_litreview.py`, `ui/v2/i18n_scout.py`, `tests/test_step4_scope.py`.

### Item 1: thematic map (branch `step4/1-thematic-map`)
New pure module `core/thematic_map.py` (no UI text, no AI):
- `create_thematic_table(project_id, names: dict) -> table_id`: creates a matrix table through
  `reader_matrix_store.create_matrix_table` with six columns in this order: characteristic 1, characteristic 2,
  lens, sub-cluster, cluster, theory. Column names come from `names` (the UI passes translated text). Each column
  carries an English `ai_hint`. Roles are stored in `scout_prefs` under `lr_roles_<table_id>` (JSON role to column id), so
  any table of the user can be mapped by hand with a role mapper (selectbox per role, widget keys `lr_role_<role>`).
- `map_rows(table_id, project_id) -> list[dict]`: one dict per paper with `item_id, citation, year, char1, char2,
  lens, subcluster, cluster, theory, starred`. Empty cell is `""`.
- `taxonomy(rows) -> dict`: `{cluster: {subcluster: [item_id, ...]}}`; papers without sub-cluster go to
  `"(unassigned)"`; without cluster to `"(unassigned)"`.
- `set_subcluster(table_id, item_id, name)` and `assign_cluster(table_id, subcluster, cluster)`: both write matrix
  cells with `source="manual"` (`assign_cluster` writes the cluster cell of every paper of that sub-cluster). A
  sub-cluster name is trimmed and compared case-insensitively; typing a new name creates it.
- `health(rows) -> dict` with codes, not text: `n_clusters`, `n_subclusters`, `codes: [...]` from
  `few_clusters` (<4 clusters, only when at least 10 papers are assigned), `many_clusters` (>8),
  `big_subcluster` (a sub-cluster holds more than 25% of assigned papers, at least 5 papers; list its name),
  `variable_only` (the lens column is mapped, at least 5 papers have a lens and more than 80% of them are
  "Variable"), `unassigned` (count).
- `citation_skeleton(rows, taxonomy, cap_per_subcluster=0, view="char1") -> str`: Markdown, deterministic:
  `## <cluster> (N papers)`, `### <sub-cluster> (n)`, then one bullet per paper `<char text> (<Author, Year>)`;
  starred papers first; `cap_per_subcluster=0` means all; `view="char2"` uses characteristic 2.
- `cleanup_plan(table_id, project_id) -> list[dict]` (FB-162, deterministic, format only): for each mapped cell
  proposes `{item_id, column_id, before, after, rules}` when `after != before`. Rules: trim and collapse
  whitespace; unify list separators (`;`, newline, ` | `) to `; ` in the theory column only;
  remove trailing punctuation; for the sub-cluster and cluster columns, a value that equals an existing name when
  case, spaces, hyphens and a trailing "s" are ignored takes that name's spelling (the most used one). The letters
  and digits of `after` must equal those of `before` (case ignored) except for the spelling-unification rule; a
  proposal that breaks this is dropped. `apply_cleanup(table_id, plan)` writes the cells with
  `source="manual"` and stores the previous values in `scout_prefs` under `lr_undo_<table_id>`; `undo_cleanup`
  restores them. Nothing is applied without the user pressing the apply button after seeing the before / after
  list; no AI call.
UI in the "Thematic map" tab (`ui/v2/page_litreview.py` or a new `ui/v2/page_thematic.py` imported by it):
table picker; "Create thematic table" button when the project has none; role mapper (collapsed once mapped);
paper list with a sub-cluster selectbox that offers the starter list plus every used name plus "+ new" (text input);
starter list text area (one name per line, saved in `scout_prefs` `lr_seed_<table_id>`); consolidation table
(sub-cluster, count, cluster selectbox); health strip with one translated message per code; view switch
Characteristic 1 / 2; "Pin my study" selector (session key `lr_pin`, a cluster or "none"); per-cluster gap note
(saved in `scout_prefs` `lr_gapnotes_<project>` JSON); button "Start a gap card" that creates a framing card whose
title is the cluster and whose `cluster` field is set (field added in item 3; until then the title only);
download of the skeleton as `.md`. All widgets have keys; all text in 3 languages.
- Files: `core/thematic_map.py` (new), `ui/v2/page_litreview.py`, `ui/v2/i18n_scout.py`, `docs/feature_wiring.md`
  (nothing to freeze), `tests/test_step4_thematic.py`, `tests/test_step4_ui.py`.

### Item 2: evidence explorer (branch `step4/2-evidence`)
New pure module `core/evidence_explorer.py`, built on `framing.tested_hypotheses(items)` plus the year of each paper:
- `hypothesis_rows(items) -> list[dict]`: `item_id, citation, year, x, y, xk, yk, result, quote, page, citekey`.
- `y_table(rows) -> list[dict]`: per Y key: `name` (most used spelling), `papers`, `hyps`, `first_year`,
  `latest_year`, `emerging` (papers <= 2 and latest_year >= corpus max year - 1), sorted by papers descending.
- `x_for_y(rows, yk) -> list[dict]`: the same columns for the X of one chosen Y.
- `outcome_conflicts(rows) -> list[dict]`: group by (xk, yk); keep a group when at least 2 distinct papers report
  and at least 2 distinct values appear among `supported`, `not_supported`, `partial` (`unclear` is ignored). Each
  group: `x, y, camps: {result: [{citation, year, quote, page, citekey}]}`.
- Pin filter: the UI passes only the items of the pinned cluster (via `thematic_map.taxonomy`) when `lr_pin` is set.
UI in the "Evidence" tab: Y table (emerging rows marked), a selectbox for Y that fills the X table, the conflicts
list titled "Outcome conflicts (check the quote for the +/- sign)" with the page button that opens the PDF as the
existing leads do, and a caption that names only match when two papers use the same construct name.
- Files: `core/evidence_explorer.py` (new), `ui/v2/page_litreview.py`, `ui/v2/i18n_scout.py`,
  `tests/test_step4_evidence.py`, `tests/test_step4_ui.py`.

### Item 3: gap card upgrade and linter (branch `step4/3-gap-card`)
- `core/scout_store.py`: `framing_cards` gets three new columns through the existing migration pattern:
  `cluster TEXT`, `pillars TEXT` (JSON list), `problem TEXT` (JSON with keys `pattern`, `assumption`, `tension`,
  `alternative`). `save_card` and `list_cards` read and write them; old cards keep working (empty values).
- New `core/gap_lint.py`: `lint(card: dict) -> list[dict]` returning `{code, field, span}`. Codes:
  `first_study` ("first study", "first to", "first in", "nghiên cứu đầu tiên"), `rarely_studied` ("rarely studied",
  "little is known", "scarce", "chưa được nghiên cứu"), `simple_addition` ("simply add", "we add", "adds variable"),
  `integrates_no_reason` ("integrate"/"combine" theories with no "because" / "since" / "whereas" / "unlike" in
  the same sentence), `context_only` (pillars contain only `context`), `software_as_method` (SmartPLS, AMOS, Stata,
  EViews, SPSS, R, Python, NVivo in the contribution text, or the pillar `method` ticked with such a name).
  Text and pillar names are matched case-insensitively; the function reads only the card fields
  `rq_scope`, `contribution`, `known` and the four `problem` boxes.
- Pillars (`theory`, `contradiction`, `new_variable`, `measurement`, `context`, `method`): 2 to 3 expected; a hint
  (code `pillar_count`) when 0, 1 or more than 3 are ticked.
- UI in `_card`: pillar checkboxes, the four problematization boxes, linter messages under the card (one translated
  line per code), and the cluster shown when set. The AI "What is known" draft stays as it is.
- Files: `core/scout_store.py`, `core/gap_lint.py` (new), `ui/v2/page_litreview.py`, `ui/v2/i18n_scout.py`,
  `tests/test_step4_lint.py`, `tests/test_step4_ui.py`.

## 4. Acceptance criteria (summary)
1. Step 4 shows the selector, four tabs, and works for "All papers" and for one project.
2. A user can create the thematic table, fill sub-clusters, group them into clusters, see the warnings, pin a
   cluster, write a gap note and download the Markdown skeleton, with no AI call.
3. The Evidence tab lists Y with frequency and years, X for a chosen Y, and outcome conflicts with quotes and pages.
4. A gap card stores cluster, pillars and the four boxes; the linter flags the listed phrases and software names.
5. Every text exists in Vietnamese, English and Traditional Chinese; every widget has a key; `core/` holds no UI text.
6. `python -m pytest tests eval -q` is green (baseline 1234 passed) and the Reader extraction code is unchanged.

## 5. Test list (written first, then locked)

`tests/test_step4_scope.py` (AppTest, temporary DB)
1. selector default is `ls_scope` when set, else "All papers".
2. choosing a project removes the other project's papers from the table, leads and hypothesis lookup.
3. the four tabs exist with key `lr_tab`; an empty project shows the hint, no exception.
4. the OpenAlex-only caption appears in VI, EN and ZH.

`tests/test_step4_thematic.py` (core)
5. `create_thematic_table` makes six columns in order and stores the roles.
6. `map_rows` returns one row per project paper; empty cells are `""`.
7. `taxonomy` groups sub-clusters under clusters and puts missing values under "(unassigned)".
8. `set_subcluster` is case-insensitive on names and writes a manual cell; a new name is accepted.
9. `assign_cluster` writes the cluster cell for every paper of the sub-cluster and no other.
10. `health` codes: `few_clusters`, `many_clusters`, `big_subcluster` (25% and the 5-paper floor),
    `variable_only` (80%, 5-paper floor, needs the lens role), `unassigned`.
11. `citation_skeleton` is deterministic, starred first, honours the cap and the char2 view, uses "Author, Year".
12. a table with fewer than six columns or unmapped roles still works (roles optional, no exception).

26. `cleanup_plan` proposes each rule once on its example and nothing for an already clean cell.
27. a proposal that would change letters or digits (other than the spelling-unification rule) is dropped.
28. `apply_cleanup` writes only the planned cells; `undo_cleanup` restores the old values; the UI shows the
    before / after list and does not write before the apply button.

`tests/test_step4_evidence.py` (core)
13. `y_table` counts papers and hypotheses, first and latest year, `emerging` rule.
14. `x_for_y` lists only the X tested with that Y.
15. `outcome_conflicts`: one paper twice is not a conflict; `unclear` is ignored; supported vs not_supported across
    two papers is a conflict; construct keys merge case and trailing "s".
16. rows without X or Y are left out.

`tests/test_step4_lint.py` (core)
17. each code fires on its example and not on a neutral sentence; `integrates_no_reason` is silent when a reason word
    is in the same sentence; Vietnamese examples work.
18. `context_only` and `pillar_count` follow the pillar list.
19. `software_as_method` fires for each named tool and not for "Stata" inside a longer word.
20. `save_card` / `list_cards` round-trip the new fields; a card saved without them reads back with empty values.

`tests/test_step4_ui.py` (AppTest)
21. create the thematic table, set a sub-cluster and a cluster through the widgets; the consolidation table shows the
    count; warnings appear for the right codes.
22. pin a cluster, then the Evidence tab shows only its papers.
23. the Markdown download button exists and its text matches `citation_skeleton`.
24. gap card: tick pillars, fill boxes, save, reload; linter lines show in the page; no AI call is made (network guard).
25. the three languages render the tabs, the warnings and the linter lines without a missing key (existing i18n guard
    also passes).

Repo guards (`tests/test_repo_guards.py`) and `tests/test_feature_wiring.py` stay green; new `core/` modules must be
reachable from the UI.

## 6. API and widget keys locked by the tests (this section is exact; the sections above describe intent)

`core/thematic_map.py`: `ROLES = ("char1", "char2", "lens", "subcluster", "cluster", "theory")`,
`UNASSIGNED = "(unassigned)"`, `create_thematic_table(project_id, names) -> table_id` (`names` maps role to column
name), `get_roles(table_id) -> {role: column_id}`, `set_roles(table_id, roles)`,
`map_rows(table_id, project_id) -> list[dict]` (keys `item_id, citation, author, year, char1, char2, lens, subcluster,
cluster, theory, starred`; only papers with a local PDF, because the matrix grid has only those),
`taxonomy(rows) -> {cluster: {subcluster: [item_id]}}`, `set_subcluster(table_id, item_id, name)`,
`assign_cluster(table_id, subcluster, cluster)`, `health(rows) -> {n_clusters, n_subclusters, n_unassigned,
big_subclusters: [name], codes: [str]}`, `citation_skeleton(rows, tax, cap_per_subcluster=0, view="char1") -> str`,
`slug(name) -> str` (casefold, every run of non-alphanumeric characters becomes `_`, stripped),
`same_content(before, after) -> bool` (letters and digits equal, case ignored), `cleanup_plan(table_id, project_id)`,
`apply_cleanup(table_id, plan) -> int`, `undo_cleanup(table_id) -> int`. A plan entry has `item_id, column_id, role,
before, after, rules`; rule codes are `whitespace`, `separators`, `punctuation`, `unify`.
Counting rules: an assigned paper has a non-empty cluster; `n_clusters` and `n_subclusters` count distinct non-empty
names ignoring case; `few_clusters` needs at least 10 assigned papers and fewer than 4 clusters; `many_clusters` is
more than 8; `big_subcluster` is a sub-cluster with at least 5 papers holding strictly more than 25% of the papers
that have a sub-cluster; `variable_only` needs at least 5 papers with a lens and strictly more than 80% of them
"Variable" (case ignored). Skeleton order: clusters alphabetical (case ignored) with `(unassigned)` last, the same
for sub-clusters, papers starred first, then author, year, item_id. Headings are `## <cluster> (N paper|papers)` and
`### <sub-cluster> (n)`; a bullet is `- <text> (<author>, <year>)`; papers with empty text are counted but get no bullet.

`core/evidence_explorer.py`: `hypothesis_rows(items)`, `y_table(rows)`, `x_for_y(rows, yk)`, `outcome_conflicts(rows)`.
Row keys `item_id, citation, year, x, y, xk, yk, result, quote, page, citekey`. `y_table` rows: `yk, name, papers, hyps,
first_year, latest_year, emerging`, sorted by papers (descending) then name. `x_for_y` rows: `xk, name, papers, hyps,
first_year, latest_year`. Conflict: `{x, y, xk, yk, camps: {result: [{item_id, citation, year, quote, page, citekey}]}}`.

`core/gap_lint.py`: `lint(card) -> list[{"code", "field"}]` over `rq_scope, contribution, known, problem` (dict of
`pattern, assumption, tension, alternative`) and `pillars` (list). Codes as in Item 3 plus `pillar_count`.
`core/scout_store.py`: `save_card` / `list_cards` carry `cluster` (str), `pillars` (list), `problem` (dict with the
four keys, empty strings by default).

Widget keys: `lr_scope_pick` (selectbox; index 0 = all papers, then `list_projects()` order; session key `lr_scope` holds
0 or the project id), `lr_tab` (tabs, 4 tabs), `lr_th_create` (button), `lr_th_sub_<item_id>` (selectbox with
`accept_new_options=True`, writes the sub-cluster cell), `lr_th_cluster_<slug>` (selectbox with
`accept_new_options=True`, writes the cluster of every paper in that sub-cluster), `lr_th_cleanup_apply`,
`lr_th_cleanup_undo` (buttons, shown only when there is something to apply or undo), `lr_th_skeleton` (download
button), `lr_pin_pick` (selectbox, first option = none, then clusters; session key `lr_pin`), `lr_ev_y` (selectbox of Y),
`lr_ev_pdf_<n>` (page buttons of the conflicts list), `lr_pillar_<card_id>_<pillar>` (checkboxes; pillars `theory,
contradiction, new_variable, measurement, context, method`), `lr_prob_<card_id>_<box>` (text areas; boxes `pattern,
assumption, tension, alternative`). Translation key for the OpenAlex caption: `s4_openalex_only`.
