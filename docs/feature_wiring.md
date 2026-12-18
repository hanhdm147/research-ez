# Feature wiring: which `core/` modules the app uses

Rule (Hân, 2026-12-04): a feature counts as **done** only when it is reachable in the UI, in all
three languages, and covered by a Streamlit AppTest. Earlier cloud PRs (discovery, PRISMA, Zotero,
journal_rank, gap card gate) were written as "new files only" and their UI wiring was left as a
"local follow-up" that was never scheduled. This file and `tests/test_feature_wiring.py` stop that
from happening again.

How the test works: it follows every `import` (also imports inside functions) starting from
`streamlit_app.py` and `ui/classic_tools.py` (ui/classic_tools.py is run by `ui/classic_embed.py` through `runpy`). Every
`core/*.py` module must either be reached that way ("wired") or be listed in the FROZEN table
below with a reason. A new core module that is neither wired nor listed fails the test.

To unfreeze a module: wire it into a screen, add the UI strings in 3 languages and an AppTest,
then delete its row here.

## Matrix Studio

Screen 4 (`/matrix-studio`) wires `matrix_tools` and `matrix_export`. Its
AppTest covers project selection, health and key-paper filters, edit previews,
apply, undo, and the download controls in all three languages. The previous
Lit Review screen remains available at its hidden route.

## FROZEN

One row per module: `| module | reason |`. The test reads the first column.

| module | reason |
|---|---|
| citation_gate | Gap Card pipeline v2 (cloud PR): quote gate for AI-written gap cards. Used only by eval/gap_benchmark. The Scout pivot (2026-12-04) cut AI-written gap cards; the Gap Framing Card keeps the gap in the user's hands. |
| evidence_packer | Gap Card pipeline v2: builds the evidence packet for the Writer. Eval only, same reason as citation_gate. |
| gap_card_schema | Gap Card pipeline v2: Pydantic schema of an AI gap card. Eval only, same reason as citation_gate. |
| gap_prompts | Gap Card pipeline v2: Writer / Critic prompts. Eval only, same reason as citation_gate. |
| gap_rubric | Gap Card pipeline v2: 100-point rubric. Eval only, same reason as citation_gate. |
| effect_classifier | Direct / indirect / total effect labels (cloud PR). Works on the relationship graph, which the Scout pivot hid (old Audit & Harmonize / map screens). Eval and tests only. |
| effect_classifier_v2 | Rule-based v2 of effect_classifier. Eval only, same reason. |
| effect_contradictions | Contradiction rules per effect type for the old gap map. Frozen with the map. |
| effect_rules | Loads config/effect_patterns.yaml for effect_classifier_v2. Frozen with it. |
| effect_store | Sidecar DB for effect labels. Frozen with effect_classifier. |
| queue_config | Background extraction queue (cloud PR) for bulk relationship extraction. The Scout reads only a few key papers, one LLM call each, so a queue is not needed before Dec 15. |
| queue_errors | Background extraction queue: error classes. Frozen with queue_worker. |
| queue_store | Background extraction queue: state DB. Frozen with queue_worker. |
| queue_worker | Background extraction queue: the worker itself. Frozen (see queue_config). |
| table_auditor | Counts how many relationships a results table should yield (extraction QA). Extraction of relationships is hidden in the Scout. Tests only. |
| zotero_sync | Zotero sync into the OLD relationship library (papers table, PDFs, citekey renames). That library was cut in the 2026-12-04 pivot; the Scout imports Zotero collections into the shortlist with core/scout_zotero.py instead (FB-72), which reuses zotero_local_api / zotero_snapshot / zotero_models / zotero_dedup. |

Unfrozen on 2026-12-04 (pending-features batch, `docs/specs/archive/pending-features.md`): `screening` (PRISMA 2020
diagram in Lit Review, FB-71, via `core/scout_prisma.py`), `zotero_local_api`,
`zotero_snapshot`, `zotero_models`, `zotero_dedup` ("Import from Zotero" in the Library, FB-72).

The Lit Review & Gaps Thematic map tab reaches `core/thematic_map.py` through its matrix controls.

## Frozen outside `core/`

| module | reason |
|---|---|
| services/reader_team_graph | AI chat removed from Screen 3 on 10/12 (users should read themselves); LangGraph stays in core/scout_agent.py. Its tests (`tests/test_reader_team_graph.py`) are kept. |

Batch 5 (N-01) — **FROZEN**: adding a visible Reader title and four-step pill row to the
populated Reader is outside the approved Reader file scope. The localized Reader name is
wired in the sidebar, browser page title, and Reader empty state.

## Wired only through the hidden classic pages

Modules reached only through `ui/classic_tools.py` or the hidden pages (Library, Fix, Evidence, Model, Review,
Normalize, Map, Gaps) count as wired: they still open by their links and are covered by the older
AppTests. `tests/test_feature_wiring.py::test_scout_screens_reach` lists the modules reached from Scout & Shortlist, Key Paper Reader, Lit Review & Gaps, Settings, and shared navigation.
The Library is the second workspace step and is included in the full entry-point wiring check.
