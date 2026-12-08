# Feedback backlog

Every UI or accuracy remark from the user is logged here first. The items are implemented together in
**one batch** (one plan, one round of tests, one commit), not one by one. When a batch is done, move its
items to "Done" with the date and the commit.

Status: `open` (logged, not planned) · `planned` (in the next batch) · `done`.

## Open

### Research EZ Scout (2026-12-04): ideas from Hân's external reviews, after Dec 15

Logged on 2026-12-04 while the Scout pivot was built (Hân approved the pivot the same day). Done in the
Scout batch: tiers, Key Paper Scout, reader, gap framing, OA PDF fetch, library proxy / DOI / Scholar
links, APA 7 copy, advisor packet (see the Handoff, section 2g). Pending-features batch (2026-12-04,
spec `docs/specs/pending-features.md`): FB-64, 65, 66, 67, 68, 71, 72 done; FB-63 was already done.
Remaining ideas, all free and local:

- **FB-63** `open` – keyboard shortcuts on the review cards (`K` keep, `N` next). Checked 2026-12-04:
  `st.button` in Streamlit 1.67 has a `shortcut` parameter; reserved keys still to check in the docs.
- **FB-64** `done 2026-12-04, pending batch` – reading streak in the sidebar ("4/8 read · 3-day streak") from `shortlist.read_status`
  and a new read-date column.
- **FB-65** `done 2026-12-04, pending batch` – Obsidian / Notion Markdown export: a .zip of one .md note per paper (YAML front
  matter, `[[wikilinks]]`, page-cited quotes).
- **FB-66** `done 2026-12-04, pending batch` – on-demand "new papers" check: re-run a saved topic with
  `from_publication_date:<last run>` (OpenAlex filter to verify in the docs), list only newer hits.
- **FB-67** `done 2026-12-04, pending batch` – advisor meeting `.ics` file (RFC 5545) with the shortlist and the draft RQ as agenda.
- **FB-68** `done 2026-12-04, pending batch` – Zotero push of kept papers + curiosity notes (Web API v3 write; needs the user's
  Zotero key; rate limits not verified). The local Zotero API is read-only.
- **FB-69** `after Dec 15` (Hân, 2026-12-04) – optional `streamlit-pdf-viewer` single-page mode (native text selection) as a toggle
  next to the PyMuPDF page images; its API (annotations, pages_to_render) must be checked first.
- **FB-70** `open` – optional Elsevier Serial Title API (free key, 20,000 calls a week) for SJR / CiteScore:
  checked 2026-12-04, the docs show SJR, SNIP and CiteScore fields but no quartile or percentile field,
  a new key has no data access until an entitlement is verified, and the "Academic Research" use case
  forbids showing Scopus data outside a published work. Parked.
- **FB-71** `done 2026-12-04, pending batch` – reuse `core/screening.py` (PRISMA 2020 diagram, frozen) to draw the flow in the
  advisor packet from the Search & Screening Log.
- **FB-72** `done 2026-12-04, pending batch` – wire the frozen read-only Zotero import (`core/zotero_*.py`) into Screen 1:
  "Import a Zotero collection into the shortlist". Found by the 2026-12-04 wiring check.
- **FB-73** `rule` (Hân, 2026-12-04) – a feature is done only when it is reachable in the UI in 3
  languages and covered by an AppTest; `tests/test_feature_wiring.py` + `docs/feature_wiring.md`.
- **FB-74** `rule` (Hân, 2026-12-04) – after each milestone, run the real app in a browser and walk the
  flow as a first-time PhD student (topic -> shortlist -> read -> table -> gap card -> export); fix the
  obvious issues and hand the rest to Hân with a ready-to-paste prompt for an external AI.
- **FB-75..79** `done` (external UX review of the 2026-12-04 browser walk, implemented the same day in its
  demo-impact order; tests in `tests/test_ux_review_0412.py`):
  - **FB-75** Reader above the fold: no stepper on Screen 2, one header row (paper picker | Key toggle |
    Unread / Skimmed / Read | "Cite / Links" popover | ?), the curiosity note on top of the left pane,
    PDF search in the viewer bar and the colour legend under the page, panes of 680 px.
  - **FB-76** Background AI jobs (`core/bg_jobs.py`, `ui/v2/bg_ui.py`): the Scout search, "Draft the next
    15" and the Reader ("Read with AI", "Read all unread PDFs") run in a thread; progress in the SQLite
    table `scout_jobs`; a card polls it every 1.5 s (progress, elapsed time, model being tried, Cancel);
    a sidebar line follows a running job from every screen. Only the top 10 get AI drafts before the review.
  - **FB-77** Compact master-detail review on Screen 1: a table (✓ | Tier | Year | Title | Journal | Score)
    with row selection, one detail card (Motivation / RQ draft, abstract, curiosity box), Keep (K) and
    Next (N) shortcuts, top 10 first + "Show the next 15", Save next to the snowball switch.
  - **FB-78** Weak-gap actions (no AI): browse the other key papers' limitations and add them to the card,
    Tier 2+ papers that cite the paper (OpenAlex `cites:`), "Scout this phrase" (Screen 1 prefilled).
  - **FB-79** Open-access PDF: every OpenAlex OA location, repositories before the publisher; when all
    refuse, a calm two-step row (1. Open PDF in browser / Open via library, 2. Drop the saved PDF here).
- **FB-80..84** `done` (stability review of 2026-12-04, Hân's external AI: "the same paper gave Verified quotes
  once and Paraphrased the next time"; tests in `tests/test_grounding.py`):
  - **FB-80** Sentence-ID grounding (`core/grounding.py`): the PDF pages are split into numbered sentences
    `[P{page}-S{n}]`; the model answers with ids only and Python puts in the exact sentence and its page, so
    a quote is the PDF text by construction. Reader prompt `r2-sentence-ids`.
  - **FB-81** Strict JSON: `response_format` `json_schema` (strict) with `provider.require_parameters` when
    the live model list says the model supports `structured_outputs`, else `json_object`; temperature 0;
    reasoning switched off where the model allows it; Pydantic check + 1 retry, then the next model.
  - **FB-82** Read cache: table `reader_cache` keyed by (PDF sha256, prompt version, model id); a paper
    read before loads from the cache, the AI is asked again only on an explicit "Re-extract".
  - **FB-83** Quote repair with rapidfuzz for answers that still carry a raw quote: >= 90 "Verified
    (repaired)", 75-89 "Likely - confirm", below 75 "Check". Title dedupe of search hits (>= 95, year +-1).
  - **FB-84** `eval/eval_models.py`: free models read live from OpenRouter (no model name in the code),
    scored on ids / on-page / completeness / seconds; the model id is stored with every reader field.
- **FB-85..86** `done` (knowledge-graph review of 2026-12-04; tests in `tests/test_kg_0412.py`):
  - **FB-85** Citation map on Screen 1 after the snowball round (`st.echarts_chart`, graph series on a
    year axis): your picks + at most 25 nodes of linked Tier 1-2 papers, only pick-to-neighbour edges;
    clicking a linked paper opens its card.
  - **FB-86** Tested-hypothesis lookup on Screen 3 (Hân: "pick two variables, no typing"): X and Y select
    boxes filled only with constructs from the key papers' hypotheses, Y narrowed to constructs tested
    with X, with paper counts; results with the result sign and a p.X button; when nothing was tested:
    "No key paper has tested X -> Y yet" (no gap claim, no AI text). Only reads made with the sentence-id
    reader carry X / Y; older reads are counted and the user is told to Re-extract them.
  - Not planned (KG review): a cross-paper construct map and GraphRAG (rejected in earlier reviews); a
    per-paper mini model only if the reader's X / Y stay clean (static graphviz, optional).
- **FB-87** `open` (library review 2026-12-04) – pySBD for sentence splitting is in `requirements.txt`
  and used when installed; until then `core/grounding.py` falls back to a regex splitter with an
  abbreviation guard ("et al.", "Fig.", "p."). Install on Hân's machine: `pip install pysbd`.
- **FB-88** `open` after Dec 15 (library review 2026-12-04) – libraries to evaluate later, not now:
  `pyalex` (the current OpenAlex client works and is tested; a rewrite adds risk), `marker` and `docling`
  (better PDF-to-Markdown, heavy models), GROBID (Java service), ASReview (active-learning screening),
  a `networkx` view for the Scout screens (networkx is already used by the frozen classic graph code).
- **FB-89** `done` (visual redesign, Hân 2026-12-04, spec `docs/specs/ui-redesign.md`) – look "Scholarly
  calm": white cards with a soft shadow on a tinted page, navy headings, a sidebar pill for the open screen, a
  2 px keyboard focus ring, captions at 4.5:1 or more (Streamlit's 0.6 caption fade removed), Reader text at
  most 75 characters per line, the step bar no longer hidden under the header. Palette from ui-ux-pro-max-skill
  "Research Lab" (MIT); layout idea from the Mazer and Sneat dashboards (MIT, via ThemeWagon); no code or
  assets copied. Tokens in `ui/v2/theme_tokens.py`; `tests/test_ui_theme.py` checks contrast in both themes.
- **FB-90** `done` (Hân 2026-12-04 evening: "the interface is ugly"; design by an external AI, applied after
  checking it against Streamlit 1.67, spec `docs/specs/ui-redesign.md` v2) – "Research Lab" dashboard look: header
  card with breadcrumb and step pills (no emoji H1), KPI tiles on Screens 1 and 3, tier badges with icons, Reader
  toolbar strip and pill hypothesis jumps, sidebar brand mark (`st.logo`), Nunito / Noto Sans TC web fonts with an
  offline fallback. Dropped from the proposal: dark primary #3B82F6 (contrast), st.markdown injection, moving
  the export buttons (layout change).
- Not planned (rejected in the reviews): drag-select on the PDF through a custom PDF.js component,
  freehand highlights, continuous scrolling, split view of two PDFs, AI-written Introduction /
  background prose, hosted share links, background e-mail alerts.

Design note for FB-01 and FB-05 to FB-08 (external AI proposal, adopt / change / to check):
`docs/design_extraction_v5_and_model_builder.md`.

### FB-01 · Duplicate relationships in one paper (mediation hypotheses drawn as extra direct edges) · done (batch 1)
- **FB-91** `done` (Hân 2026-12-04 night: redesign in the Spark Admin v1.0.0 look, detailed brief; spec `docs/specs/ui-spark.md`) – forest / lime palette with a dark sidebar in both themes, badge palette in `config.toml`, 4 stat cards with a dark featured card, step pills with a lime number, two-row Reader header with tier and step pills, result pills and `§` verified chips, serif quote frame, export buttons beside the review table title, language switch at the end of the sidebar. Contrast adjustments listed in the Handoff 2g.
- **FB-92** `done 2026-12-05` (Hân pasted an external AI's answers to the four design questions of the pending-features walk) – (a) PRISMA: keep the official layout; compact on-screen SVG (narrower boxes, zero "registers" / "other reasons" lines left out, database-only variant without other-methods records), **Expand** opens a large dialog with the full diagram, exports keep the full version; (b) Screen 1: "Import from Zotero" and "Check new" are secondary buttons on the Run Scout row that open right-side drawers (`st.dialog(position="right")`), "Check new" hidden until a saved search exists; (c) Screen 3 export bar: Excel, Advisor packet, an "Other files" popover (.bib, Markdown .zip) and Meeting (.ics) / Send to Zotero buttons that open dialogs; (d) sidebar: reading streak cut, "You read x/N · AI read n" with a thin bar; the Screen 3 card "Read in full" renamed "Read by AI" (same count and words as the Screen 1 card).
- **FB-93** `done 2026-12-05` (Hân 2026-12-05, Screen 1 walk) – all section headings in UPPERCASE. Reverses the 04/12 "no ALL CAPS" rule: check that stacked Vietnamese marks (Ấ, Ể, Ỗ) are not clipped and that zh-TW (no letter case) still looks right. Spec `docs/specs/scout-chat.md`.
- **FB-94** `done 2026-12-05` (Hân 2026-12-05) – the page header "Scout & Shortlist" stays fixed at the top while scrolling; the (?) help icons are misaligned and hard to see: one consistent, aligned, more visible help component everywhere. Spec `docs/specs/scout-chat.md`.
- **FB-95** `done 2026-12-05` (Hân 2026-12-05) – remove the Topic input and the "one query per line" box; one box "Chat with the AI agents about your idea" where the user writes the idea in plain words (about 200 words), e.g. young employees who neither work hard nor quit, or "AI for online selling". Redesign the LangGraph agent with named roles (coordinator, trend / evidence finder on web data, OpenAlex query builder, ranking); end goal: the papers the user should read. Keep the human review (interrupt) and the tiers / ranking. Spec `docs/specs/scout-chat.md`.
- **FB-96** `done 2026-12-05` (Hân 2026-12-05) – humanise and gamify: "Run Scout" becomes "Let's chat!"; a click opens a chat popup where named agents with roles (e.g. MiMi · Trend finder, Alvin · Coordinator) talk to each other while the real LangGraph steps run, so the wait feels short and LangGraph is visible (the advisor cares about it). Chat-bubble look from Hân's reference image. Spec `docs/specs/scout-chat.md`.
- **FB-97** `done 2026-12-05` (Hân 2026-12-05, Screen 1 walk, highest priority) – search relevance: the papers do not follow the idea. Idea "tôi muốn tìm hiểu về các hướng nghiên cứu mới trong du lịch tâm linh" (new research directions in spiritual tourism, run `Rfa3026b0da`) gave concepts `technology acceptance; sustainable tourism management; visitor experience; digital transformation`, first query bare `"technology acceptance"`, and 24 of 25 shown papers were generic TAM / UTAUT papers (1 on religious heritage sites). Diagnosis 2026-12-05: (1) the intake prompt pushes "established management / IS constructs" and invented a technology angle the idea never had, and "spiritual tourism" was not even a concept; (2) `clean_queries` puts concepts[0] alone as query 1 (no anchor to the core topic) and the Tier-1 basket pass reuses query 1; (3) relevance is normalised per query (best hit of every query = 1.0), so an off-topic query ranks as high as an on-topic one; (4) tier + citations (45 % of the score) then favour classic TAM papers; (5) the broaden step strips the quotes. MiMi's trend term is a symptom (it shows concepts[0]), not the cause. Done by Hân's external AI (prompt `exports/external_ai_search_relevance.md`), integrated and tested here. Spec `docs/specs/scout-ux-2.md`. Result: real check on 7 ideas, 7/7 at 100 % on-topic in the top 25 (`eval/results/scout_relevance_2026-12-05.md`).
- **FB-98** `done 2026-12-05` (Hân 2026-12-05) – the two example buttons go into a closed expander "Chat guide" ("Hướng dẫn trò chuyện"); "Example 1" becomes "Complex prompt" ("Câu lệnh phức tạp"), "Example 2" "Basic prompt" ("Câu lệnh cơ bản").
- **FB-99** `done 2026-12-05` (Hân 2026-12-05) – "Search options" renamed "Search settings" ("Thiết lập tìm kiếm"); the "Let's chat!" button and the settings move above the agent team strip.
- **FB-100** `done 2026-12-05` (Hân 2026-12-05) – "Check new" becomes "Chat history" ("Tra cứu lịch sử trò chuyện"): every run is named "Search of DD month MM year YYYY at HH:MM (1–2 keywords)" ("Lượt tìm ngày DD tháng MM năm YYYY lúc HH:MM (1–2 từ khóa)"); the button "Open history" ("Tra cứu lịch sử") reopens that run's review table; a date filter on top for when the history grows. Storage: none added (the LangGraph checkpoint already holds each run's shown rows). The new-since check now opens from a link at the bottom of this drawer.
- **FB-101** `done 2026-12-05` (Hân 2026-12-05) – remove the "Shortlist" strip at the bottom of Screen 1 (a Library screen is planned next week).
- **FB-102** `done 2026-12-05` (Hân 2026-12-05) – the (?) help icon is still off-centre: light green like the step number (1), centred.
- **FB-103** `done 2026-12-05` (Hân 2026-12-05) – chat dialog title "Chat with the Research EZ Scout Team".
- **FB-104** `done 2026-12-05` (Hân 2026-12-05) – MiMi drops the GDELT news source (often does not answer).
- **FB-105** `done 2026-12-05` (Hân 2026-12-05) – Tavily sources shown as clickable links in the chat, so the user can read them while waiting.
- **FB-106** `done 2026-12-05` (Hân 2026-12-05) – remove "(K)" / "(N)" from the Keep button and remove the "Next paper" button.
- **FB-107** `done 2026-12-05` (Hân 2026-12-05) – label "RQ" as "Research question".
- **FB-108** `done 2026-12-05` (Hân 2026-12-05) – a Translate button for Motivation and Research question (drafted in English): Vietnamese UI -> Vietnamese, English UI -> no button, 繁體中文 UI -> Traditional Chinese.
- **FB-109** `done 2026-12-05` (Hân 2026-12-05) – review table: no tick column; clicking a row opens a popup with the paper's information and its abstract summary; "Keep" and "Close" side by side; Keep closes the popup and greys out that row.
- **FB-110** `done 2026-12-05` (Hân 2026-12-05) – an expander "Filter data" ("Lọc dữ liệu") under the table (year, classic > 300 citations, recent, review, tier, with abstract) so the table itself needs fewer columns.
- **FB-111** `done 2026-12-05` (Hân 2026-12-05, screenshot) – remove the "What makes you curious about this RQ? (optional)" field from Screen 1.
- **FB-112** `done 2026-12-05` (Hân 2026-12-05) – chat dialog: soap bubbles float up from the bottom; sweeping the mouse over one pops it and shows "+1" with an emoji (+1 ❤, +1 🤣), no score; size, speed and opacity tuned so they never hide the chat text.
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

### FB-09 · The research-model builder is hard to find and needs an approved gap first · done (batch A/B, 2026-12-03) (screen 4 + model studio)
- **Logged:** 2026-12-03 (Hân: "why is there no model drawing and hypothesis building yet?").
- **What the user sees:** the builder (step 6d + batch 2) is only at the bottom of 5. Gaps › Gap chat,
  and only when at least one gap was approved in the chat. The real DB has 0 approved gaps, so the
  section never shows.
- **Fix direction:** its own entry point (e.g. a "Research model" view in 5. Gaps or its own screen)
  that also starts from variables the user picks (no gap needed); an interactive canvas where the user
  connects constructs (MVP: `st.data_editor` nodes / edges + Graphviz preview; a drag-and-drop component
  only after checking its docs); hypotheses drafted from the library rows of each edge, with the
  evidence / "needs citation" / OpenAlex search of batch 2; an empty state that says what is missing.

### FB-10 to FB-22 · From the external review of 2026-12-03 · done except FB-16 (evaluation, Hân's answer key first)
Sources: `docs/external_review_2026-12-03.md` (part 1: where the project is wrong) and
`docs/external_review_2026-12-03_part2.md` (part 2: the standard PhD process mapped onto the app), each
with our check against the code and the database. Priority: **P1** = needed for gap accuracy or a fair
evaluation, **P2** = UX / model builder, **P3** = clean-up. FB-09 (builder entry point) is folded into
FB-17 and FB-18.

**Decisions by Hân (2026-12-03):** (1) rows with a VERIFIED quote count without a click; only flagged
rows go to review (FB-11). (2) The UI keeps all three languages (VI / EN / zh-TW); the review's advice
to freeze translations is not followed.

**Plan (final order, after the external review of the plan, 2026-12-03):** step codes A1–A7 / B1–B4
are the ones used in the project chat.
1. **A7 = FB-10 first:** prompt v5.1, pilot on 3 papers, check the schema, then re-extract all 20
   papers (A3, A4 and A5 need the v5.1 fields; coding them on mixed v4 / v5 data means debugging
   twice). Cache the JSON of each PDF so a stopped run resumes; at most 2 days.
2. **A1 = FB-11**, **A2 = FB-12**, **A3 = FB-15**, **A4 = FB-21**, **A5 = FB-13 + FB-22**,
   **A6 = FB-14**.
3. **B4 = FB-19** right after A6, so screens 3 and 4 share one OpenAlex helper.
4. **B1 = FB-20**, **B2 = FB-17**, **B3 = FB-18**.
5. **Evaluation = FB-16.** Hân writes the 10 questions and their answer key before any run (can start
   now). The last 3 days are kept for B3 and the RAG benchmark.
- **Languages:** the UI keeps VI / EN / zh-TW, but new strings are written in English while a batch is
  being built and translated once at the end of each batch (before its commit).
- **Biggest risk:** free-model limits and latency in A7 (20 PDFs × 1–6 min) eat the days meant for B3
  and the evaluation. Mitigation: the 3-paper pilot, the per-PDF cache, the 2-day cap.

**Acceptance tests:**
| Step | Done when |
|---|---|
| A7 (FB-10) | 20 / 20 papers on v5.1; UNVERIFIED < 10%; 0 categorical moderators coded `linear_*`; ≥ 85% row recall on 3–5 hand-coded papers |
| A1 (FB-11) | 0% rows silently dropped; all 5 Seyfi barriers appear in the graph |
| A2 (FB-12) | 0 traits tagged `outcome`; use / purchase / WOM intention split; cross-theory aliases badged |
| A3 (FB-15) | "Enjoyment → Use Intention" returns the direct, mediated and moderated rows with PDF pages |
| A4 (FB-21) | TCCM counts sum to N = 20 for theory, design, outcome class, country |
| A5 (FB-13, FB-22) | 0 trait-as-DV gaps; 0 conflict cards at k < 3; ≥ 70% of author-stated gaps linked |
| A6 (FB-14) | 0 duplicate (X, Y) cards; 0 "untested" claims that contradict rows in the DB |
| B4 (FB-19) | one click returns ≥ 3 real OpenAlex DOIs in < 3 s |
| B1 (FB-20) | topic and focal DV are used in the OpenAlex queries |
| B2 (FB-17) | PDF → gap → model in 4 screens, no blocking gate |
| B3 (FB-18) | editing the edge table updates the DOT drawing and the evidence; 0 "?" edges; valid Word / Excel export |
| Eval (FB-16) | 10-question key committed before the run; citation accuracy ≥ 90% and 0 false gaps, better than the RAG baseline |

### FB-10 · P1 · Re-extract the whole library with one prompt version (v5.1) · done (batch A/B, 2026-12-03)
- **Why:** 4 of the 8 analyzed papers are on v4.1 / v4.2 (no design label, no hypothesis blueprint);
  12 of the 20 loaded papers are not analyzed. Mixed versions make any benchmark invalid.
- **Prompt v5.1:** multi-group / categorical moderators (Generation, Country, Customer type) get a
  group-difference result (`group_difference` significant / ns + a short direction note), not
  `linear_positive` / `linear_negative`; when the only sentence is an omnibus summary, take the value
  from the results table row (β, p) into `effect_size`; mediation rows never reuse the label of a direct
  path (Seyfi_2025 H1b / H3b / H5b); a structured `author_gaps` list in the same call (limitation or
  future-research sentence, verbatim, PDF page, kind, constructs it mentions), replacing the regex of
  gap type 8 (feeds FB-13); paper-level fields for FB-21 (country, sample N, data-collection year,
  outcome class: intention / behaviour / WOM / purchase).
- **Done when:** 20 / 20 papers on v5.1; UNVERIFIED < 10%; 0 categorical moderators with a linear sign.
  Cost: about 20 free calls (one per paper).

### FB-11 · P1 · No silent dropping of rows; exception-only review · done (batch A/B, 2026-12-03)
- **Why:** 33 of 117 rows (28%) vanished from the map and the gaps because 13 variables were still
  "suggested"; 100% of the rows were approved, so reviewing every row is not a real check.
- **Change:** rows with suggested variables enter the graph with a badge, and the pages show a banner
  with the count; Review shows only rows that need judgment (UNVERIFIED, PAGE_FIXED far from the
  stated page, omnibus summary without a table value, sign conflict with the hypothesis, cross-theory
  merge). **Decided (Hân, 2026-12-03):** a VERIFIED row counts without a click; flagged rows wait for
  the user's decision. **Refined the same day:** only VERIFIED rows with `quote_type = specific` count
  automatically; `omnibus_summary` rows go to review even when VERIFIED (Foroughi_2025 had 20 / 20
  VERIFIED summary quotes).
- **Done when:** 0 rows dropped without a visible count; the review queue holds only flagged rows.

### FB-12 · P1 · Normalization: outcome types, construct roles, cross-theory aliases · done (core in batch A/B; role override UI, alias badges and native / family toggle in redesign batch 2, 2026-12-04)
- **Why:** "Behavioral Intention" merges use, purchase and recommendation intention (fake replication of
  Trust → BI); "Generation" was merged into "Customer Type"; effort expectancy = perceived ease of use
  (UTAUT2 vs. TAM) was merged silently and produced the fake conflict of the approved gap PEU → BI.
- **Change:** keep use / purchase / recommendation intention as separate constructs (a family may group
  them); a `role` per construct (trait or context, antecedent, mediator state, outcome) suggested by the
  AI and editable; cross-theory synonyms stored as a flagged alias / family link, never as a silent merge;
  conflict and replication rules say when a pair rests on such a link.
- **Keep it simple (2026-12-03):** one `family` column for the cross-theory link plus one view toggle
  (native constructs / cross-theory families); no versioned merge / unmerge state machine.
- **Done when:** 0 traits proposed as outcomes; 0 unflagged cross-theory merges; a manual audit of the
  construct list ≥ 90% clean.

### FB-13 · P1 · Gap finders for a small library (10–30 papers) · done (batch A/B, 2026-12-03)
- **Why:** on 8 papers the count rules gave 11 "common untested" pairs that are mostly implausible,
  57 unlinked author statements, and none of the gaps a supervisor would name.
- **Change:** drop or hide 2b `common_untested` (at least: never with a trait as Y, never across
  unrelated models); add **thin evidence** (a pair tested by 1–2 papers, with direct / mediated /
  moderated tests side by side), **missing mechanism** (a replicated X → Y with no mediator tested),
  **method and outcome audit** (paper-level counts: design, cross-sectional, self-reported intention vs.
  behaviour, country), and **author-stated gaps** linked to constructs (fuzzy + LLM suggestion) and
  grouped. Mixed results report the theories and measures of each side and do not fire across an
  unconfirmed cross-theory alias.
- **Minimum counts (part 2, rules of thumb kept as constants):** method / outcome audit ≥ 5 papers and
  > 75% one design or outcome class; author-stated theme ≥ 2 papers; missing mechanism ≥ 2 papers on
  the pair; context dominance at corpus level, ≥ 8 coded papers, > 70% one country; conflict only with
  ≥ 3 papers on the same native pair (below that an "insufficient replications" note, not a gap card);
  untested-pair (2b) and bridge (2a) cards off below 30 papers, replaced by a "check a specific pair"
  lookup.
- **Done when:** on the 20-paper library at least 4 gap kinds have real candidates; author-stated link
  rate > 70% (today 6 / 63).

### FB-14 · P1 · Gap agent: provenance lock and de-duplication · done (batch A/B, 2026-12-03)
- **Why:** the same pair came back as type 1 and type 6; the card for "Enjoyment → Consumer
  Innovativeness" got a research question about a different model, which the library already tested
  (Foroughi_2025 H5, H8e). `check_draft()` checks citations only.
- **Change:** one card per (X, Y) per question (merge the reasons of several gap types); a Python check
  that the title and research question name the card's X and Y (and no other construct as the main
  pair); a check that a claim "not tested" is false when the library has a direct, mediated or moderated
  row for it; rewrite twice, then skip.
- **Done when:** 0 duplicate pairs per question; 0 cards whose question contradicts the library.

### FB-15 · P1 · Use mediation and moderation rows in the gap answers · done (batch A/B, 2026-12-03)
- **Why:** they are stored and shown in the Map evidence card, but every pair-based gap rule counts
  direct rows only, so the answer about enjoyment → intention missed AbouShouk_2025 (via attitude) and
  Foroughi_2025 (moderated by risk aversion and personal innovativeness).
- **Change:** the evidence pack of a pair = direct + mediated (with the mediator) + moderated (with the
  moderator) tests, counted apart; direct-only counting stays for sign conflicts.
- **Done when:** the question "gaps about enjoyment and intention" shows 1 direct, 1 mediated and the
  moderations, with citations.

### FB-16 · P1 · Honest evaluation on the 20-paper library · open
- **Change:** (a) extraction audit: Hân codes 5 papers by hand before looking at the output (precision,
  recall, sign, role, exact page, normalization errors); (b) 10 questions written before any run, from
  the papers' limitation sections (4), focal relationships (3) and method / context synthesis (3), with
  the answer key and citations; (c) vector-RAG baseline with the same free model; blind scoring of top-3
  recall, strict citation accuracy (paper + page + direction), false-gap rate. Time Machine: drop it for
  this library (2021–2025, mostly 2024–2025) and explain why in the report.
- Fits with: `eval/score_questions.py`, `eval/baseline_rag.py` (PR #3), `eval/run_eval.py`.

### FB-17 · P2 · Fewer screens: Papers → Fix flags → Evidence & gaps → Research model · done (batch A/B, 2026-12-03); timed walkthrough not done
- **Why:** 7 screens / 17 views and four mandatory gates before the first gap.
- **Change:** four working screens (Settings stays): 1. Papers & extraction, 2. Fix flags (FB-11, FB-12),
  3. Evidence & gaps (map, evidence matrix, gap cards), 4. Research model (always reachable, FB-09).
  Hide Find papers and the advanced tables behind "More". A status bar on every screen: PDFs, extracted,
  flags to check, relationships active (and hidden, which should be 0).
- **Done when:** a new user reaches cited gaps and a draft model without being blocked; timed walkthrough.

### FB-18 · P2 · Research model from a focal outcome and a theory, with vote breakdown · done (batch A/B, 2026-12-03) (model studio; LLM mechanism text not built)
- **Why:** the 3 saved models have direction "?" on every edge and start from one gap pair; two are
  duplicates; one is built on an implausible pair.
- **Change:** start from a gap or from a chosen DV + theory; show `+2 / ns1` with citations instead of
  "?"; a path with no library evidence is marked "new: needs theoretical justification"; do not save a
  second model for the same gap without asking. Includes FB-09.
- **HypothesisSpec (part 2):** each hypothesis stores id, role (direct / mediation / moderation),
  source, target, mediator or moderator + target hypothesis, direction (+ / − / group difference; never
  "?": with mixed evidence the user commits or adds a moderator), primary theory (chosen by the user),
  mechanism ("why", 2–3 sentences written by the LLM from that theory), evidence pack (supporting /
  contrasting rows with citekey, page, quote, sign, effect size; status replicated / thin / mixed / new),
  OpenAlex query + top 5 hits, external references the user attaches.
- **Model studio:** construct palette with roles (IV, mediator, moderator, DV, control), an edge table
  in `st.data_editor`, a control-variable picker from the corpus (each with a one-line reason), live
  Graphviz preview coloured by evidence status, one arrow = one hypothesis. No drag-and-drop component
  in this sprint (`streamlit-flow-component` not verified with Streamlit 1.67 / Python 3.14).
- **Needed for a defensible model (2026-12-03):** the controls extracted from the papers, each with a
  one-line justification, and the source of each construct's measurement scale (paper, page, number of
  items) in the model and in the Word / Excel export.

### FB-19 · P3 · Critic as a one-click OpenAlex check; freeze unwired modules · done (batch A/B, 2026-12-03) (module freeze not done)
- **Why:** all three cards came back "partly_done" (no signal); about a dozen back-end modules are not
  wired.
- **Change:** replace the automatic rewrite loop by a button that lists the top 5 OpenAlex hits (title,
  year, DOI, abstract) for the user to judge; stop work on discovery, screening, Zotero, queue, table
  auditor until the evaluation is done; keep LangGraph `interrupt()` only where a human approves (gap
  card, research model). The three UI languages stay (Hân, 2026-12-03).

### FB-20 · P2 · Project scope card · done (batch A/B, 2026-12-03) (two inputs in Settings)
- **Why:** gap claims need a bounded review question; today there is none (the pilot topic moved from
  algorithm aversion to GenAI in tourism without a record).
- **Change (cut down 2026-12-03):** two text inputs only, topic and focal DV, saved with the other
  settings and used in the OpenAlex queries (and the gap / model prompts); no new table or card.

### FB-21 · P1 · TCCM / concept matrix of the library · done (batch A/B, 2026-12-03)
- **Why:** the strongest gaps at 10–30 papers are method, outcome and context patterns ("8 / 8
  cross-sectional PLS-SEM, 0 actual behaviour"), and they need a paper-level table.
- **Change:** a deterministic table of papers × theory, context (country, platform), characteristics
  (sample N, respondents), methodology (design, estimator, cross-sectional or not), outcome class,
  controls; counts per column; a papers × constructs matrix. Reuse `papers.design / theories / controls`,
  `paper_info.country_or_context` and `core/lit_export.py` (concept matrix, not wired yet). Feeds the
  method / context gaps of FB-13.

### FB-22 · P1 · Corpus readiness strip · done (batch A/B, 2026-12-03)
- **Why:** show honestly which gap kinds the library can support.
- **Change:** a strip on the gaps screen, e.g. "Method and author-stated gaps: ready (20 papers) ·
  Mechanism and thin evidence: ready · Conflict and untested pairs: locked (needs ≥ 3 papers per pair or
  ≥ 30 papers; now 5 pairs have ≥ 2)", computed from the thresholds of FB-13.

### FB-30 · P1 · Hân's thesis Table 2.1 as a reference for A7, A4 and the evaluation · done for A7 (eval/compare_table_2_1.py)
- **Source:** Table 2.1 "The review of selected studies on AI applications in tourism" of Hân's thesis
  (sent 2026-12-03 as text; the thesis itself is never committed). Hân coded the library papers by hand,
  in three themes (generative AI, AI chatbot / ChatGPT, …): study, research background, sample and
  method, theory, antecedents, mediators, moderators, consequences, key findings.
- **Uses:** (1) A7 / FB-10: compare the v5.1 extraction per paper for theory, constructs by role
  (antecedent / mediator / moderator / outcome), sample N and method (recall of names, not of rows);
  (2) A4 / FB-21: the expected TCCM counts (theory, design, country, outcome class) for the 20 papers;
  (3) FB-16: a hand-made source for the answer key of the method / context and focal-construct
  questions, written before any run.
- **Limits:** no hypothesis labels, no sign or significance per hypothesis, no PDF pages, and the
  moderator column follows Hân's reading (e.g. multi-group analyses are listed as N/A), so it does not
  replace the relationship-level answer keys (`eval/gold/`, 3–5 hand-coded papers of FB-16).
- **Done 2026-12-03 (Hân agreed):** `eval/reference/thesis_table_2_1.csv` (19 papers, the 9 columns +
  citekey and theme; notes in `eval/reference/README.md`). Still to do in A7: a script that compares it
  with the extraction (theory, constructs by role, sample N, method).

### FB-31 · P2 · Show the gap agent at work (live LangGraph view) · done (batch A/B, 2026-12-03)
- **Logged:** 2026-12-03 (Hân: a screen that shows the process, so it feels like the AI is working and
  the advisor can see it).
- **Change:** on screen 3 (gap answers) and at the approval point of screen 4 (research model), draw the
  graph nodes (question → evidence → write card → check sources → critic → wait for approval) with the
  running node highlighted, plus a step log in words (`st.status`, fed by the graph's stream events).
  The core sends event codes + numbers only; the UI translates them (3 languages).
- **Plan:** batch B, after B3 and before the evaluation.

### FB-32 · P2 · "AI at work" panel on every AI step · done (batch A/B, 2026-12-03)
- **Logged:** 2026-12-03 (Hân: every step that uses AI shows its process).
- **Change:** extends FB-31 to extraction, normalization suggestions, the gap agent and hypothesis
  writing: one shared panel (steps with the running one highlighted + a log in words), fed by the
  event codes the core already emits.

### FB-33 · P2 · Journal ranking next to OpenAlex results · done (batch A/B, 2026-12-03) (ABDC + curated list; no SJR quartiles)
- **Logged:** 2026-12-03 (Hân: show SSCI / Q1 so the reader can judge the journal).
- **Facts to respect:** OpenAlex has no SSCI flag and no quartile. SJR quartiles come from the public
  Scimago Journal Rank CSV (check its terms; match by ISSN); the SSCI / JCR lists of Clarivate are
  licensed, so without a legal source the app shows "unknown" and lets Hân load her own list file.
  The UI names the source and the year of every ranking.
- **Refined by Hân (2026-12-03):** fully automatic, no manual file upload button at all: the app
  downloads the Scimago CSV itself (cached per year, matched by ISSN from OpenAlex) and ships a curated
  list of common journals (FT50, UTD24, AIS basket, top tourism / hospitality journals) with an SSCI
  flag only where it can be verified; everything else shows "unknown".

### FB-34 to FB-42 · Features borrowed from other tools · FB-36, 37, 38, 39, 40, 42 done (batch A/B); FB-41 in part (toggle, no alias badges); FB-34, FB-35 open
Source: `docs/borrowed_features.md` (Hân, 2026-12-03: do them in this batch where they fit).
- **FB-34 (Elicit):** quote + one-line AI rationale on every flagged row (prompt field `rationale`).
- **FB-35 (NotebookLM-style chips):** `[Citekey, p.X]` chips on gap cards and hypotheses open the PDF page
  with the quote boxed.
- **FB-36 (Consensus):** design + N badges on paper rows; a signed vote bar (+ / ns / −) on focal pairs.
- **FB-37 (scite):** Support / Contrast tallies on each hypothesis card (from the library rows).
- **FB-38 (Scholarcy):** limitations and future work block = prompt v5.1 `author_gaps` (part of FB-10).
- **FB-39 (Rayyan):** highlight IV, DV and statistics (β, p <, ns) in colour in the review quote.
- **FB-40 (ASReview):** one-click CSV / JSON export of the decision log (approvals, edits, merges).
- **FB-41 (metaBUS / TheoryOn):** native vs. family toggle with alias badges (part of FB-12).
- **FB-42 (ORKG / Zotero):** duplicate DOI / hash blocked on upload; model export as .bib + CSV + Word.
- **Avoid:** paper-level flattening, meters that hide k, silent dropping (keep showing exact k and badges).

### FB-43 · Launch · Windows installer for non-technical users · open (Launch group, not this batch)
- **Logged:** 2026-12-03 (Hân: Vietnamese business students should install it like any software).
- **Plan:** a `Setup.exe` (Inno Setup) that ships the Python embeddable package with the libraries
  pre-installed, Desktop / Start-menu shortcuts that open the app in the browser, a first-run screen to
  enter the API key with an illustrated guide, and an uninstaller. Fallback: PyInstaller (Streamlit
  apps are known to be fragile when frozen: verify first).
- **Not chosen:** stlite (Streamlit in the browser: PyMuPDF / LangGraph may not run in Pyodide, not
  verified); a hosted web app (against local-first, and the PDFs are copyrighted).

### FB-44 to FB-51 · Operations and first-run UX · FB-44 (file cache + resume) and FB-50 (AI-at-work diagram) done; the rest open
Source: `docs/ops_and_onboarding.md` (external AI, 2026-12-03). OpenRouter header / endpoint names
must be checked in the official docs first.
- **FB-44:** batch extraction cache keyed by (text hash, prompt version) with resume; background thread
  and ETA. (This batch: file cache in `eval/reextract_library.py`.)
- **FB-45:** 429 handling: back off on per-minute limits, pause the batch on a daily cap.
- **FB-46:** free-model fallback + provenance (actual model, prompt version, time) on papers and rows.
- **FB-47:** (WAL + busy timeout done 2026-12-04, pending batch) SQLite WAL + busy timeout + indexes; cached reads for 50-100 papers.
- **FB-48:** (Settings privacy notice done 2026-12-04, pending batch) privacy: keys only in `.env`, password inputs, no key / PDF text in logs, Settings notice
  "PDF text is sent to your chosen LLM API".
- **FB-49:** empty-library onboarding (demo DB without key: Launch group, FB-23).
- **FB-50:** empty states with one action, plain-language API errors, `st.status` stages + timer (with FB-32).
- **FB-51:** clickable stepper + "Next" button (with FB-17); short quotes in tables, full quote on click;
  icons always paired with text.

### FB-52 · Launch · Any provider's API key, models found from the key · open (discuss at packaging)
- **Logged:** 2026-12-03 (Hân: OpenRouter is only her own choice; users should bring any AI key).
- **Idea:** recognise the provider from the key format and call that provider's "list models" endpoint
  to pick a suitable model (check each provider's official docs; consider a thin layer such as
  LiteLLM). This batch only keeps the LLM calls separable from OpenRouter (`core/llm.py`,
  `core/extract.py`); no large refactor. Hân wants to discuss it when the app is packaged.

### FB-53 · P2 · Tell users where Research EZ works well · done (batch A/B, 2026-12-03) (spec v2; the page-1 design pre-check is open)
- **Logged:** 2026-12-03 (Hân: users must understand REZ works well only in some cases).
- **Status 2026-12-03:** briefly on hold, then reopened with the external AI spec below (replaces the first draft
  where they differ). Do with B2 if time allows.
- **Spec v2 (external AI, 2026-12-03; based on Microsoft HAX guidelines G1, G2, G9, G10, G11, Google PAIR, Model Cards):**
  - Classifier errors: store `design_confidence` (high / low) plus a one-line cue (e.g. "No hypothesis table found;
    interview coding detected"); low confidence goes to the Fix-flags screen (screen 2).
  - One-click override of any badge (✓ / ⚠ / ✗) inline; gap counts update at once.
  - Audit trail: log (auto_badge, user_badge, note, timestamp) in SQLite and include it in exports.
  - ✗ papers are excluded automatically from relationship gap counts, explicitly and one-click reversibly; they stay
    visible, and their author_gaps (limitations / future research) can still be viewed.
  - Consider a quick design check on the first page / abstract before the full extraction, so qualitative or review
    papers do not spend the free quota.
  - Wording (EN, translate to VI / zh-TW): onboarding box "Works best for: Quantitative papers testing hypotheses
    (surveys/SEM, regression, experiments). Partial support: Archival/panel and mixed-method papers, check flagged
    rows. Not for: Qualitative, conceptual, review, or math-only papers." Badges: "✓ Supported: Quantitative
    hypotheses found. Counted in gaps." / "⚠ Partial: Mixed or archival design. Counted; review flagged rows." /
    "✗ Excluded: No statistical hypothesis tests found. Not counted (click to change)." Gap-screen note, only when
    (⚠ + ✗) / N ≥ 25%: "Note: {X} of {N} papers are partial or excluded. Gap counts use {K} included studies.
    [Review labels]"
- **Acceptance (spec v2):** (1) a first-time user sorts 3 sample PDFs (SEM, mixed, review) correctly in < 30 s from
  the onboarding box; (2) a low-confidence paper lands in screen 2 with a one-line cue; changing ✗ → ✓ updates gap
  counts in < 1 s and is logged in SQLite; (3) 4 SEM + 1 review PDF: the review is tagged ✗ Excluded automatically
  (denominator 4) with a visible override; (4) the banner appears iff (⚠ + ✗) / N ≥ 25% and clears once resolved.
- **Change:** (1) a "Research EZ fits / does not fit" box on Home (3 languages); (2) a support badge per
  paper from the design label: ✓ good (survey / SEM / regression, experiment), ⚠ partial (archival /
  panel, configurational, meta-analysis), ✗ not suited (qualitative, conceptual, review) with a short
  reason; ✗ papers stay visible but do not count for gaps; (3) the readiness strip warns when the share
  of ⚠ / ✗ papers is high.

### FB-23 to FB-29 · Launch group (open source) · open, **after batches A, B and the evaluation**
Source: `docs/positioning_and_launch.md` (external advice of 2026-12-03, with our check). Tagline (A):
"Turn empirical PDFs into page-cited evidence, honest small-corpus gaps, and a draft SEM/hypothesis
model." Nothing here starts before FB-16 is done; the repository stays private until FB-29 is ticked.

### FB-23 · Launch · Demo database that needs no API key · open
- About 5 open-access papers under CC-BY (licence checked per paper), extracted and reviewed, shipped as
  a demo DB (or as extracted JSON / tables only, no PDFs); the app opens on it when no key is set.

### FB-24 · Launch · Mac launcher · open
- A double-click `.command` next to `Research EZ v2.bat`, plus `pip` / `uv` install steps; tested on a Mac
  before it is announced.

### FB-25 · Launch · LICENSE and CITATION.cff · done (CITATION.cff added 2026-12-04)
- Hân chooses the licence (the advice names Apache-2.0 or MIT); `CITATION.cff` with title, author, version.
- **Update 2026-12-04 (library review):** the app imports PyMuPDF, which is dual licensed: AGPL-3.0 or a
  paid Artifex commercial licence. Publishing the repository with PyMuPDF inside means the app itself must
  be released under the AGPL-3.0 (or a compatible licence that keeps the AGPL terms for the whole
  program), or a commercial licence must be bought. Apache-2.0 / MIT alone is therefore not enough while
  PyMuPDF is used.
- **Decided 2026-12-04 (Hân):** a free app for students, no commercial plans: AGPL-3.0, PyMuPDF kept.
  `LICENSE` = the official text from gnu.org; README section "License". Still open: `CITATION.cff`.

### FB-26 · Launch · Zenodo DOI for the first release · open
- Tag `v0.1` and archive it on Zenodo (needs the GitHub repository to be public and linked to Zenodo).

### FB-27 · Launch · Scrub check of the repository history · open
- Checked 2026-12-03: no `.env`, `*.db` or `*.pdf` ever committed, no OpenRouter / Google key pattern in
  any diff. Re-run the check right before going public, and decide what to do with the short quotes and
  answer keys of copyrighted papers in `eval/gold/` and `eval/output/`.

### FB-28 · Launch · README with GIF, install and benchmark · open
- A 30-second GIF (PDF → boxed quote → model export) above the fold, 3-line install, the Research EZ vs.
  RAG benchmark of FB-16, free-tier limits, and a clear note that PDF text is sent to OpenRouter / Gemini.

### FB-29 · Launch · Go-public checklist · open
- Stable 4-screen flow (FB-17), zero silent row drops (FB-11), benchmark published (FB-16), FB-23 to
  FB-28 done; then the 30-day plan of `docs/positioning_and_launch.md` (soft launch in VI / zh-TW PhD
  groups first). Posting anywhere is Hân's own step.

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

### FB-54 to FB-62 · UI redesign "know-what vs know-why" (2026-12-04) · batch 1 done (steps 1–3), batch 2 done (steps 4–6: FB-55 study table, prompt v5.2, FB-12 roles), batch 3 done (steps 7–9)
- **Batch 3 (2026-12-04, branch `claude/project-thread-yd1d26`):** step 7 = FB-54 four linear screens (Home
  removed, clickable stepper, "Next step →" button, scope on Screen 1, fits box only for an empty library, Find
  papers under "More", nothing locked); step 8 = one shared filter bar on Screen 3 (study table, TCCM counts, map),
  map cell → Gaps focused on that X, Y, one-click `[citekey, p.X]` PDF chips on gap cards, "In your N papers"
  on every gap card (FB-60); step 9 = FB-56 AI theme clustering (one JSON call, Python checks, preview → draft
  tags, rename / merge / move, theme → papers expanders), page-1 design pre-check ✓ / ⚠ / ✗ with a logged
  one-click override, FB-61 user rationale field in Model Studio, FB-62 freeze note below. Details in the
  handoff, section 2f.
- **FB-62 freeze note (2026-12-04):** the modules of cloud PRs #2–#18 that are not wired into the UI stay
  unwired and unchanged until the 10-question evaluation (FB-16) has run: `core/lit_export.py` beyond the study
  table export (#5), `core/md_export.py` (#6), `core/discovery.py` (#7), `core/screening.py` (#9),
  `core/effect_classifier*.py` / `effect_contradictions.py` / `effect_store.py` / `effect_rules.py` (#10, #15),
  `core/zotero_*.py` (#12), the Gap Card v2 modules `core/evidence_packer.py`, `citation_gate.py`,
  `gap_rubric.py`, `gap_card_schema.py`, `gap_prompts.py` (#13), `core/queue_*.py` (#17) and
  `core/table_auditor.py` (#18). Their tests keep running. Wiring any of them is a new backlog item decided
  after the evaluation, so the evaluation measures the app as the user sees it now.
- **Batch 1 (2026-12-04, branch `claude/project-thread-z04yw5`):** FB-57 rule + spot-check + Screen 2 declutter and inline
  edit, FB-59 `core/flags.corpus_counts()`, FB-58 `core/roles.assign_roles()` (consequences 18/26 → 23/26 on Table 2.1,
  optimistic). Details in the handoff, section 2d.
- **Batch 2 (2026-12-04, branch `claude/project-thread-dk5w0v`):** step 4 = FB-55 study table (`core/study_table.py`,
  Screen 3 tab 1, row selection → paths + View PDF, Excel 2 sheets + `.bib`, theme column editable, simple
  group-by-theme view); step 5 = prompt v5.2 (theories from intro / background, final sample N, sample profile,
  setting, research_focus, focal_dvs); step 6 = FB-12 role override + alias badges (Screen 2 › Roles & aliases)
  and native / family toggle on the map. Details in the handoff, section 2e. Open: AI theme clustering (FB-56,
  step 9), Phase-2 study-table fields.
- **Logged:** 2026-12-04 (Hân found the flow messy; redesign agreed with an external AI). Design note:
  `docs/design_ui_redesign_2026-12-04.md`. Principle: the app automates the researcher's *know-what*
  (finding, extracting, counting, summarising, formatting); the researcher keeps the *know-why*
  (judging quality, choosing gaps, theoretical argument, construct alias decisions).
- **FB-54 · four linear screens:** Papers → Audit & Harmonize → Lit Review Table & Gaps → Model Studio;
  stepper + "Next" button; Home removed (the fits / does-not-fit box moves to an empty Screen 1); scope
  fields (topic, focal DV) move to Screen 1. Supersedes the layout part of FB-17 / FB-51.
- **FB-55 · 15-column study table** (one row per paper): study_id, citation_and_journal, theories_used,
  research_focus (≤ 35 words), antecedents, mediators, moderators ([Interaction] / [MGA]), outcomes,
  results_summary, research_design, analytic_method, sample_n_and_profile, context_geo_and_setting,
  author_gaps (with [p.X]), theme. Columns 5–9 are derived deterministically from the relationships
  (child table, one row per path); users edit child rows only. Excel: Sheet 1 study table, Sheet 2
  paths, plus `.bib`. Phase 2 (not now): theory_role, measurement_specs, controls, critical_appraisal,
  R² / fsQCA.
- **FB-56 · themes:** a `theme` column + optional "group by theme" view (one `st.expander` per theme;
  the default stays a flat sortable table). One LLM JSON call after Screen 2 proposes 3–5
  concept-centric themes (≥ 2–3 papers each, singletons → Other) with a one-line justification;
  labels that only repeat the project scope (e.g. ChatGPT, Tourism) are banned. Themes are editable
  draft tags (rename / merge / move).
- **FB-57 · exception-only review, tighter:** auto-approve PAGE_FIXED rows whose quote was found with a
  high score and omnibus rows that have a `table_ref` and an effect size; "auto-approved" badge and a
  5-row random spot-check; target ≈ 10–20 % of rows to review. Inline edit on the card; one view bar
  + one filter row; diagram collapsed by default; compact moderator as a badge. Absorbs FB-02.
- **FB-58 · three-tier [M→O] dual-role rule:** Tier 1 conative / behavioural outcomes (intention*,
  continuance*, willingness*, behaviour, WOM, recommendation, loyalty, brand love) are always outcomes,
  even with outgoing edges; Tier 2 (attitude, satisfaction, perceived value) are outcomes + [M→O] when
  all their outgoing edges go to Tier-1 outcomes and they have an upstream mediator or ≥ 2 antecedents;
  Tier 3 the rest (current rule). User override. No double counting in the graph or the gaps. Reports
  must warn that the rule was derived from thesis Table 2.1, so its gain on that table is optimistic.
- **FB-59 · one shared count:** every counter, badge and export reads one shared query (fixes the
  contradicting 269 / 256 / 0 of 20 numbers on different screens).
- **FB-60 · citations everywhere:** every claim carries a clickable [citekey, p.X]; every gap starts
  with "In your N papers" and has the OpenAlex check.
- **FB-61 · what the AI must not write:** no critical appraisal, no theoretical rationale for
  hypotheses, no theoretical framing of gaps, no automatic merge of cross-theory aliases. Allowed:
  assembling verified facts / quotes, APA citations, descriptive corpus tallies, Crossref metadata
  backfill, trivial spelling merges.
- **FB-62 · freeze:** the unwired modules of PRs #2–#18 stay unwired until the 10-question evaluation.
- **Order (external AI plan; every number to be checked in the code first):** 1 flags + unified
  counters (S) · 2 declutter Screen 2 + inline edit (M) · 3 [M→O] rule + re-run
  `eval/compare_table_2_1.py` (S) · 4 15-column table + roll-up + Excel (M) · 5 prompt v5.2 for theory,
  sample N, research_focus, focal_dvs (M) · 6 roles + alias badges, FB-12 (M) · 7 fold Home + stepper +
  scope on Screen 1 (S) · 8 shared filter + map → gap + PDF chips (M) · 9 theme clustering + page-1
  pre-check + freeze note (M). Batch 1 = steps 1–3.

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

## Screen 1 final polish (06/12)

| ID | Feedback |
| --- | --- |
| FB-113 | Label the live chat dismissal Hide and restore reliable bubble hover. |
| FB-114 | Freeze review and history filters and move search metadata below the results. |
| FB-115 | Translate one paper within its dialog and reuse the SQLite translation. |
| FB-116 | Match the 2025 SJR import by normalized ISSN and title, and cap estimated quartiles at T3. |
| FB-117 | Compact the sidebar and remove repeated startup work when changing pages. |

Specification: [Scout final polish](specs/scout-final-polish.md).

## Scout layout and page scrolling (06/12)

| ID | Feedback |
| --- | --- |
| FB-118 | Keep the topic and chat replay above the five-column review table while scrolling through papers. |
| FB-119 | Vertically center the history introduction and the content of each chat card. |
| FB-120 | Space out the sidebar links and remove the reading summary, help icon, and progress bar. |
| FB-121 | Add localized page scroll buttons that hide near the corresponding edge. |
| FB-122 | Frame the chat Hide button and move the background-run notice below it. |
| FB-123 | Put equal-size subdued example buttons on the search-tip and character-count row. |

Specification: [Scout layout and page scrolling](specs/scout-layout-scroll.md).

## Library Package 1 (06/12)

| ID | Feedback |
| --- | --- |
| FB-124 | Build the SQLite and local PDF backend for Library Package 1. |

Specification: [Library backend](specs/library-backend.md).


## Library Package 2 (06/12)

| ID | Feedback |
| --- | --- |
| FB-125 | Add the Library screen with four KPIs, project and paper management, PDF actions, and a placeholder for Package 3. Fit the existing theme at 1366×768 across all three languages. |

Specification: [Library Package 2](specs/library-package-2.md).

## Library Package 3 (06/12/2026)

| ID | Feedback |
|---|---|
| FB-126 | Run project snowball searches, rank and filter by overlap, and keep selected papers in bulk. Prepare citation graph data for Package 4. |

## Library Package 4 (06/12/2026)

| ID | Feedback |
|---|---|
| FB-127 | Add a collapsible citation map above the Snowball results, ranked by overlap and citations and capped at 28 nodes. |


## Library workflow and compact layout (07/12/2026)

| ID | Feedback |
| --- | --- |
| FB-128 | Number the four workspace sidebar screens in order, compact the Library paper filters and selection controls, emphasize a populated Inbox, and pass up to five selected project papers to Snowballing. |

Specification: [Library workflow and compact layout](specs/library-compact-workflow.md).


## Library Project Dashboard and Reader handoff (07/12/2026)

| ID | Feedback |
| --- | --- |
| FB-129 | Add project cards, an Inbox banner, compact project workspaces, a paper detail dialog with notes and PDF acquisition, and one-click handoff to the Reader. |

Specification: [Library Project Dashboard and Reader handoff](specs/library-project-dashboard.md).

## Library Citation Explorer (07/12/2026)

| ID | Feedback |
| --- | --- |
| FB-130 | Add a project selector, replace the citation graph with a compact timeline, and review and save individual suggestions through a paper details dialog. Label Scout provenance “B1: Find and select papers.” |
| FB-131 | B1 Citation Explorer: keep the breadcrumb project, use compact searchable seed chips, show an interactive radial topic-similarity map, and paginate 20 results with inline save and discard. See specs/library-citation-explorer-b1.md. |
| FB-132 | B2 Library UX: simplify the dashboard, separate rank filtering from sorting, compact document rows, and refine the similarity map and its selected-paper action. See specs/library-ux-b2.md. |
| FB-133 | B2-Map: composite similarity scoring, square sector radar, and a persistent quick-inspection panel. See specs/library-sector-radar.md. |

Specification: [B1](specs/library-citation-explorer-b1.md).

Specification: [Library Citation Explorer](specs/library-citation-explorer.md).
