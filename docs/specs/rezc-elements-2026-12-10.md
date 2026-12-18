# REZC custom UI element spec (Gemini, 2026-12-10)

English edition of the original design. Each label table gives the English wording for the three UI locales. Reviewed in docs/specs/ux-audit-2026-12-10.md.

Research EZ (REZC) — Custom UI Element Specification (2026-12-10)

Target runtime: Streamlit 1.67 (streamlit_app.py, ui/v2/style_v2.css, ui/v2/theme_tokens.py, ui/v2/i18n_scout.py)

Target viewport: 1366 × 768 desktop · Sidebar 260px + horizontal padding/scroll gutter ~96px = ~1010px usable main width · Streamlit chrome 60px = ~700px above-the-fold height   Themes & Locales: Light & Dark (--rez-* tokens only; zero hard-coded hex) · VI / EN / zh-TW

Core invariants: Human approves before saving (HITL); AI never writes RQ or Contribution; page references stay PDF page numbers; LangGraph terms (State, Node, Tool Node, HITL, interrupt, Command(resume)) remain visible by default; The printable HTML export is removed (R1); Zotero import moves to Library (Z1).

## 1. Agent Trace Strip & Quiet LangGraph Trace Row (Decision 1)

**Purpose**

Show the live LangGraph state machine (State, Node, Tool Node, Conditional Loop, HITL, interrupt(), Command(resume)) clearly enough for academic/professor verification across both Screen 1 (Scout Team dialog) and Screen 3 (Reader Team dialog), while keeping plain-language user tasks visually dominant and removing visual clutter at 1366 × 768.   ASCII Wireframe (1366 × 768 — inside st.dialog(width="large"), usable width ~860px)

~~~text
+-- Dialog Header (48px) ------------------------------------------------------------+
| CHAT WITH THE ASSISTANT TEAM                                              [  Hide  ]  |
+------------------------------------------------------------------------------------+
| AGENT TRACE · LangGraph (54px, 5 equal chips, 1 single row, no horizontal scroll)  |
| +---------------+ +---------------+ +---------------+ +---------------+ +--------+ |
| | [✓] Alvin     | | [✓] MiMi      | | [●] Leo       | | [ ] Bella     | | [ ] You| |
| | Understand idea  | | Check trends  | | Search papers       | | Summarize       | | Review  | |
| | State·HITL #1 | | Tool Node     | | Cond. Loop    | | Context·10    | | HITL #2| |
| +---------------+ +---------------+ +---------------+ +---------------+ +--------+ |
+------------------------------------------------------------------------------------+
| Chat Canvas (--rez-chat-canvas, height: 120px in HITL #1 / 380px otherwise)        |
|   [Av] Alvin · Coordinator                                                           |
|        +-----------------------------------------------------------------------+   |
|        | I prepared five English queries. Select or edit them before searching.     |   |
|        +-----------------------------------------------------------------------+   |
|        [ Node: confirm_keywords · HITL #1 · interrupt() · SQLite checkpoint ]      |
|                                                                                    |
|        +-----------------------------------------------------------------------+   |
|        | I chose three search queries.                                     [Av] |   |
|        +-----------------------------------------------------------------------+   |
|                        [ Command(resume) · HITL #1 -> build_anchored_queries(3) ]  |
+------------------------------------------------------------------------------------+
  ↑ Above-the-fold dialog budget: 48 + 54 + 120 (HITL #1) = 222px; leaves ~380px
    below for the Keyword Picker so Confirm button stays visible without scrolling.
~~~



| Key | English label |
|---|---|
| `sc_trace_heading` | LangGraph agent trace |
| `sc_chat_title` | Chat with the Assistant Team |
| `sc_role_alvin` | Understand idea |
| `sc_role_mimi` | Check trend |
| `sc_role_leo` | Search papers |
| `sc_role_bella` | Summarize & rank |
| `sc_role_user` | You choose |
| `sc_layer_intake` | State · HITL #1 |
| `sc_layer_trend_finder` | Tool Node |
| `sc_layer_search_openalex` | Conditional Loop |
| `sc_layer_score_and_draft` | Context · 10 |
| `sc_layer_human_review` | HITL #2 · interrupt() |
| `rm_team_role_alvin` | Coordinator |
| `rm_team_role_mimi` | Inspect PDF |
| `rm_team_role_bella` | Draft cell |
| `rm_team_role_leo` | Verify quote |
| `rm_team_role_user` | You approve |
| `chat_sc_hand_off_search` | Leo, search papers with these {n} queries. |

**States**

Waiting (rez-node-todo): Neutral surface --rez-surface-subtle, muted text --rez-caption, border --rez-border-soft, quiet monospace LangGraph tag at 0.625rem (10px) using --rez-caption.Running (rez-node-on): Solid --rez-feature-bg surface, --rez-feature-text text, subtle --rez-feature-border, quiet single-ring pulse (@keyframes rez-pulse, disabled under prefers-reduced-motion). Inline LangGraph tag uses --rez-feature-muted on color-mix(in srgb, var(--rez-feature-text) 14%, transparent).Done (rez-node-done): Crisp --rez-card surface, --rez-heading text, small checkmark badge (✓) coloured --rez-ok-text on --rez-ok-bg, LangGraph tag returns to quiet --rez-caption.Needs approval (rez-node-hitl): --rez-feature-bg surface with 2px solid var(--rez-lime) border and subtle glow; LangGraph tag (State · HITL #1 or HITL #2 · interrupt()) renders as a high-contrast pill (--rez-lime bg, --rez-on-lime bold text) so the human checkpoint stands out immediately.Inline message trace (.rez-trace): Remains always visible under each bubble, styled quieter than body text: 0.6875rem monospace, --rez-caption text, --rez-chat-trace-bg background, 1px solid var(--rez-border-soft), max 1 wrapped line.

**CSS tokens**

--rez-card, --rez-surface-subtle, --rez-border-soft, --rez-heading, --rez-caption, --rez-feature-bg, --rez-feature-text, --rez-feature-muted, --rez-feature-border, --rez-lime, --rez-on-lime, --rez-ok-bg, --rez-ok-text, --rez-chat-canvas, --rez-chat-trace-bg.

**Streamlit components and keys**

Rendered via st.html(chat.graph_strip_html(...)) inside _chat_body() (ui/v2/page_scout.py) and _render_reader_team_strip() (ui/v2/page_reader.py).Update .rez-strip in ui/v2/style_v2.css from minmax(150px, 1fr) to grid-template-columns: repeat(5, minmax(0, 1fr)) so all 5 chips fit cleanly inside an 860px dialog at 1366 × 768 with zero horizontal scrollbar.   Keep st.container(key="sc_chat_scroll") and st.container(key="rm_team_chat_scroll") with .rez-trace always rendered; fix search_openalex speaker attribution to leo (QW2).

**One-minute acceptance check**

Run one Idea search in 1366 × 768 (Light & Dark): verify all 5 chips sit in one unclipped row (no horizontal scrollbar), State · HITL #1 lights up in lime when waiting for keywords, Node: ... and Command(resume) traces remain readable yet quieter than bubble text, and Leo (not MiMi) handles search_openalex.

## 2. Keyword Picker Dialog (QW4)

**Purpose**

Eliminate vertical scrolling and dual-textarea confusion at HITL #1 by merging the "custom keywords" box and the "final queries" box into one single editable box synced with compact checkbox rows, ensuring the primary Confirm & search button is always visible above the fold inside the dialog at 1366 × 768.   ASCII Wireframe (1366 × 768 — inside st.dialog, total dialog height ~640px)

~~~text
+-- Dialog top: Title (48px) + Agent Trace Strip (54px) -----------------------------+
+-- Compact Chat Preview (st.container height=116px, autoscroll=True) ---------------+
| [Av] Alvin: I suggested five queries. Select or edit them before searching.    |
|      [ Node: confirm_keywords · HITL #1 · interrupt() · SQLite checkpoint ]        |
+------------------------------------------------------------------------------------+
+-- st.container(border=True, key="sc_kw_box_<tid>") (~360px total) -----------------+
| CHOOSE ENGLISH SEARCH QUERIES (HITL #1)                                         |
| Main topic: quiet quitting · Select suggestions on the left. Edit or add queries on the right.    |
|                                                                                    |
| +- Left col (0.48) -------------------+ +- Right col (0.52) ---------------------+ |
| | [x] Search only for "quiet quitting"        | | Queries (1–5 editable lines)| |
| |     (broadest)                     | | +------------------------------------+ | |
| | [x] + "Gen Z employees"             | | | "quiet quitting"                   | | |
| | [ ] + "hybrid work"                 | | | "quiet quitting" "Gen Z employees" | | |
| | [ ] + "leadership style"            | | |                                    | | |
| | [ ] "work withdrawal" "hybrid work" | | +------------------------------------+ | |
| |                                     | | (One compact row for acronyms like OIA)  | |
| |                                     | | Meaning of OIA: [Office of Intl. Affairs ]  | |
| +-------------------------------------+ +----------------------------------------+ |
| ---------------------------------------------------------------------------------- |
| 2 / 5 queries ready                                  [  Confirm & search  ]    |
+------------------------------------------------------------------------------------+
  ↑ Everything fits inside 640px dialog height on a 768px screen -> zero dialog scroll.
~~~



| Key | English label |
|---|---|
| `sc_kw_title` | Choose English search queries (HITL #1) |
| `sc_confirm_query_help` | Tick suggestions on the left or edit/type directly on the right (1 query per line, max {max}). |
| `sc_kw_final` | Queries to run (1–{max} lines, edit or add freely) |
| `sc_kw_count_ready` | {n} / {max} queries ready |
| `sc_kw_confirm` | Confirm & search |
| `sc_kw_none` | No automatic suggestions (no AI key). Type 1–5 English queries in the box on the right. |
| `sc_acronym_meaning` | Meaning of {acronym} |

**States**

Default (AI suggestions ready): Left column lists up to 5 compact checkboxes (remove redundant 2-line captions under every item; keep a short inline parenthetical only on the core item); right column st.text_area (height 128px) pre-fills with selected queries.0-key / Tier-3 fallback (options empty): Left column shows compact st.info(t("sc_kw_none")); right column st.text_area is focused with placeholder sc_query_placeholder; Confirm button stays disabled until ≥ 1 non-empty line exists.Acronym detected (e.g., OIA): One compact st.text_input appears directly beneath the right textarea (max 2 acronyms inline; overflow folded into an expander).Validation error (> 5 lines or 0 lines): Inline warning caption in the footer (--rez-warn-rail / --rez-accent) + Confirm button disabled (--rez-btn-disabled-*).Field Search confirmation (field_criteria in pending): Same compact footer rule — summary line + collapsed Edit criteria expander (when launched from Quick Form) + primary Confirm & search button always visible above the fold.

**CSS tokens**

--rez-card, --rez-border-soft, --rez-heading, --rez-caption, --rez-btn-primary-bg, --rez-btn-primary-text, --rez-btn-disabled-bg, --rez-btn-disabled-text, --rez-warn-rail.

**Streamlit components and keys**

st.container(height=116, key="sc_chat_scroll", autoscroll=True) when hitl == "keywords" (reduced from 160px to guarantee dialog fits in 768px).st.container(border=True, key=f"sc_kw_box_{thread_id}") containing left, right = st.columns([0.48, 0.52], gap="medium", vertical_alignment="top").Left: st.checkbox(..., key=f"sc_query_{thread_id}_{i}") with tight vertical spacing (gap="xxsmall").Right: Single st.text_area(..., height=128, key=f"sc_query_final_{thread_id}_{digest}") (remove sc_query_custom_{thread_id} entirely) + conditional st.text_input(..., key=f"sc_acronym_{thread_id}_{acronym}").Footer: st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key=f"sc_kw_bar_{thread_id}") with count caption left + st.button(t("sc_kw_confirm"), key="sc_kw_confirm", type="primary").

**One-minute acceptance check**

At 1366 × 768, submit an idea with 5 generated queries (e.g., the Gen Z quiet quitting example): verify there is only 1 text box, ticking a checkbox updates that box, typing a new line directly works, and Confirm & search is completely visible without scrolling the dialog.

## 3. Results Table Save Bar & Idea Form Examples (QW5 + DU1 Preview Slot)

**Purpose**

Make the paper selection mechanic self-explanatory on first glance (no mystery disabled Save 0 button), clearly highlight the primary Save action once papers are kept, fix the post-save redirect to Library (QW1), rename the two opaque Idea Form example buttons (QW5), and reserve a clean slot for the post-Dec 15 project chooser (DU1).ASCII Wireframe (1366 × 768 — Screen 1 Results Table viewport, 1010px × 700px)

~~~text
+-----------------------------------------------------------------------------------+
| [<- Workspace]                                                                |
| Research EZ · Step 1/4 · SCOUT & SHORTLIST         [(1) Scout] (2) Library (3) Read (?) |
+-----------------------------------------------------------------------------------+
| [Edit keywords & search again]                                                           |
| +-------------------------------------------------------------------------------+ |
| | Topic: Quiet quitting among Gen Z in hybrid work   [Review chat] | |
| | [Filter v] (o) Show 15 more papers   ℹ Click a title to review it and choose Keep. | |
| |-------------------------------------------------------------------------------| |
| | Match    Year   Paper title                                 Journal          Tier   | |
| | 100%    2026  The Disquiet of Quiet Quitting...       Human Resource.. [★ T1] | |
| | 100%    2025  ✓ More Than a Personal Decision...      Human Resource.. [★ T1] | |
| | 100%    2025  Expanding Our Understanding...          Human Resource.. [★ T1] | |
| +-------------------------------------------------------------------------------+ |
| Showing 10 of 118 Tier 1–2 papers (303 total) · 12.04 seconds · $0.0041        |
| > Queries used (3)                                                            |
| +-- Save Bar (st.container key="sc_savebar_<tid>_<rnd>") -----------------------+ |
| | 1 paper selected · (DU1 preview slot: [Save to: Unsorted v])               | |
| | [   Save 1 paper to Library   ]   [ Start a new chat ]              | |
| +-------------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------------+
~~~

Note on Idea Form (_form, QW5): Below the idea st.text_area, replace Complex prompt / Basic prompt with topic-named chips: [Example: Quiet quitting] and [Example: Retail AI chatbot].

| Key | English label |
|---|---|
| `sc_table_pick_hint` | Click a paper title to inspect and mark Keep. |
| `sc_save_picks` | Save {n} papers to Library |
| `sc_save_none_hint` | No papers selected yet — click any title above and press Keep. |
| `sc_go_library_after_save` | Organize & add PDFs in Library → |
| `sc_example_1` | Example: Quiet quitting |
| `sc_example_2` | Example: Retail AI chatbot |
| `sc_du1_save_target` | Save into project (DU1 post-Dec 15 only) |

**States**

0 papers kept: Hint caption visible inline inside sc_table_toolbar (sc_table_pick_hint); Save button disabled=True (--rez-btn-disabled-*) paired with inline sc_save_none_hint caption (not hidden in a disabled tooltip!).≥ 1 paper kept: Kept rows display ✓  prefix and muted row tint; Save button switches to solid primary (--rez-btn-primary-bg, --rez-btn-primary-text) with bold count (Save 3 papers to Library).Saved (_done, QW1): Success banner + single primary CTA Organize & add PDFs in Library → calling open_view("scout_library", {"ls_scope": "inbox"}) (no longer jumps to reader).DU1 preview slot (DO NOT wire before Dec 15 unless explicitly scheduled): Layout reserves a 200px st.selectbox immediately to the left of the Save button inside sc_savebar so DU1 can plug in later without redesigning the bar.

**CSS tokens**

--rez-card, --rez-border-soft, --rez-caption, --rez-btn-primary-bg, --rez-btn-primary-hover, --rez-btn-primary-text, --rez-btn-disabled-bg, --rez-btn-disabled-border, --rez-btn-disabled-text, --rez-surface-subtle.

**Streamlit components and keys**

Inside st.container(key="sc_table_toolbar", horizontal=True, vertical_alignment="center"): _filter_box(...), optional st.toggle(...), plus st.caption(t("sc_table_pick_hint")) on the right (horizontal_alignment="distribute" or flex gap).Inside st.container(horizontal=True, vertical_alignment="center", key=f"sc_savebar_{thread_id}_{rnd}"): primary st.button(t("sc_save_picks", n=len(keep)), type="primary", disabled=not keep) + secondary st.button(t("sc_new_search")) + inline caption t("sc_save_none_hint") when not keep.In _done(): replace go("reader") with open_view("scout_library", {"ls_scope": "inbox"}).

**One-minute acceptance check**

Open Screen 1 results table at 1366 × 768: confirm the hint line is visible above the rows; keep 1 paper and confirm the Save button turns solid forest green; save and click the primary next button to confirm it lands on Library → Unsorted with that paper visible.

## 4. Library: Project Header, 1-Row Filter Bar, "Add Papers" Area & Unsorted Row Action (QW6, QW7, Z1)

**Purpose**

Fix the wrapped (?) button and competing primary buttons on the Dashboard (QW6), collapse the 2-row 7-filter tray into 1 clean row (QW7), house Upload PDF / Add by DOI or title / Import from Zotero inside one tidy "Add papers" entry point (Z1 / Decision 3), and replace the misleading Get PDF / Notes button in Unsorted with an honest Move to project action (QW6).   ASCII Wireframe (1366 × 768 — Screen 2 Project Workspace, 1010px × 700px)

~~~text
+-- Stepper (top, 38px) ------------------------------------------------------------+
| (1) Scout & Shortlist   [(2) Library]   (3) Read   (4) Lit Review & Gaps            [ ? ]  |
+-----------------------------------------------------------------------------------+
| Workspace Bar + Tabs (single aligned row, 46px)                                   |
| [<- All projects]  Human-AI collaboration  [+ Add papers v] [⋯ Actions v]          |
|                                            [Projects & Papers]  Citation expansion  |
+-----------------------------------------------------------------------------------+
| 1-Row Filter Tray (st.container key="ls_filter_tray", 46px — saves ~50px!)        |
| [ 🔍 Search title, author, journal or DOI        ] [PDF: All v] [x] ⭐ Key paper |
|                                                                [ More filters v ]  |
+-----------------------------------------------------------------------------------+
| Paper List (st.container height=390px, key="ls_papers")                           |
| [ ] ⭐Key Year  Paper                                         Actions         |
| [ ]  ⭐     2026 Impact of perfectionism on consumer...          [Read in Step 3 ->] |
|                  Chen et al. · J. Consumer Mktg · Tier 1 · 0 citations  [Details] [🗑v] |
| [ ]  ☆      2025 The effects of tactile kinesics...              [Add PDF / Notes] |
|                  Peng et al. · Decision Support Sys. · Tier 1    (or in Unsorted: |
|                                                                   [Move to project])|
+-----------------------------------------------------------------------------------+
| Single bottom navigation bar (streamlit_app.py next_step_button ONLY — no duplicate CTA) |
| You can proceed at any time.           [Next step -> 3. Read paper] |
+-----------------------------------------------------------------------------------+
~~~

Dashboard Header (scope == "dashboard"): [LIBRARY] left | [Stepper] + [+ New project] + [+ Add papers v] + [?] (32px standard help_tip) right — all on 1 row (shorten Dashboard title column from 0.4 to 0.28 and tools column to 0.72 so nothing wraps at 1010px).+ Add papers v Popover (3 entries):

~~~text
+--- [+ Add papers v] (st.popover, key="ls_add_papers") ---+
| Choose how to add papers to this project:                     |
| [ :material/upload_file:   Upload PDF       ] |
| [ :material/link:          Add by DOI or title] |
| [ :material/library_add:   Import from Zotero            ] |
+--------------------------------------------------------+
~~~

Clicking an entry opens its dedicated st.dialog (Upload PDF → attach/create paper in current project; Add by DOI or title → resolve via OpenAlex & add to project; Import from Zotero → existing pending_ui.zotero_import flow migrated out of Screen 1).

| Key | English label |
|---|---|
| `ls_inbox_count` | Unsorted |
| `ls_move_to_project` | Move to project |
| `ls_more_filters` | More filters |
| `ls_more_filters_active` | More filters ({n}) |
| `ls_add_papers` | Add papers |
| `ls_add_upload_pdf` | Upload PDF |
| `ls_add_doi_title` | Add by DOI or title |
| `ls_add_zotero` | Import from Zotero |
| `ls_add_target_project` | Target project (optional) |
| `ls_add_doi_ph` | Paste a DOI (e.g., 10.1016/...) or paper title |
| `ls_add_pdf_help` | Upload one or more PDFs. Titles are extracted automatically into the selected project. |
| `ls_unsorted_assign_hint` | Assign a project and click Save to unlock PDF attachment. |

**States**

Dashboard button hierarchy (QW6): When inbox_count > 0, only Organize now is type="primary"; project card Open project → buttons downgrade to type="secondary". When inbox_count == 0, the first/most-recent project card's Open project → may be primary (or all project cards secondary with + New project secondary).Filter bar active count (QW7): When any filter inside More filters (Reading status, Source, Tier, or non-default Sort) is active, popover label updates to More filters ({n}) and includes a tertiary Clear filters button inside.Unsorted (scope == "inbox") row (QW6): Row action button shows Move to project (secondary). Clicking opens _paper_dialog with the project dropdown focused and the PDF uploader replaced by a 1-line st.caption(t("ls_unsorted_assign_hint")) until assigned (zero disabled-uploader trap).Duplicate next-step removal (QW6): Remove the bottom ls_read_ready button inside _documents() when scope == "inbox", and keep only ONE next_step_button("scout_library") at the page footer (which checks ready count in _step_ready("scout_library")).Zotero Import dialog (Z1): Reuses existing pending_ui / core/zotero_* read-only Zotero 7 API + zotero.sqlite snapshot preview; adds a Target project selector (default: current project or Unsorted). Remove hidden Zotero routes/strings from Screen 1.

**CSS tokens**

--rez-card, --rez-surface-subtle, --rez-border-soft, --rez-heading, --rez-caption, --rez-btn-primary-bg, --rez-btn-secondary-bg, --rez-accent-soft, --rez-warn-rail, --rez-ok-bg, --rez-ok-text.

**Streamlit components and keys**

Dashboard header: left, right = st.columns([0.28, 0.72], vertical_alignment="center") + help_tip("ls_help", "page_scout_library") (replaces st.popover(t("ls_sb_help"))).Workspace nav (st.container(key="ls_workspace_nav")): add st.popover(t("ls_add_papers"), key="ls_add_papers", icon=":material/add:") with 3 st.button(..., width="stretch") triggers setting st.session_state["ls_add_dialog"] = "pdf" | "doi" | "zotero".1-row filter bar (st.container(key="ls_filter_tray")): single st.columns([3.8, 2.2, 1.5, 1.8], gap="xsmall", vertical_alignment="center") → ls_search, ls_pdf, ls_key_only, and st.popover(t("ls_more_filters"), key="ls_more_filters_pop", icon=":material/tune:") holding ls_read, ls_source, ls_rank, ls_order.

**One-minute acceptance check**

At 1366 × 768: open Library Dashboard (verify ? circle stays on row 1, never wraps); click Organize now (verify 1-row filter bar, row button reads Move to project, and only one next-step button exists at the bottom); open + Add papers and confirm all 3 entries (Upload PDF, Add by DOI or title, Import from Zotero) open cleanly.

## 5. Reader Top Bar, Empty "Create Note Table" Cards & Floating Assistant Bar (QW8, QW9)

**Purpose**

Eliminate all clipped labels (Human-AI collabo..., Xixian Peng et al. (2..., No tab..., Table 1: Ma...) at 1366 × 768, cut 4 stacked bars down to 2 crisp rows, give immediate 1-click table creation when a project has 0 tables, show column lists on the 3 table template cards (QW9), and prevent the floating assistant bar from overlapping #rez-page-scroll.   ASCII Wireframe (1366 × 768 — Screen 3 Read Tab, 1010px × 700px)

~~~text
+-- Row 1: Context & View (st.container key="rd_head", sticky, 48px) ----------------+
| [(3) Read · 3/4]  [Human-AI collaboration v]  [⭐ Chen et al. (2026) · Impact... v] |
|                                          [ Read paper | Note tables (1) ]     [ ? ]  |
|  Widths (~1010px): 105px + 195px + 330px + 235px + 36px (+ gaps ~60px) = ~961px    |
+------------------------------------------------------------------------------------+
+-- Row 2: PDF & Table Controls (st.container key="rd_bar_merged", 44px) ------------+
| [ 1 ]/14 [- 100% +] [⤢] [☰] [🔍 v] [⛶]  | [Table 1: Matrix (4+7) v] [Column (7) v]    |
|                                         | [Paper info v]  [ Read | Assistant team ]     |
|  (When 0 tables: replace table dropdown + Column(0) with primary [+ Create note table])|
+------------------------------------------------------------------------------------+
| Slim Highlight Bar (PDF component internal toolbar, 38px — full width, NO overlay) |
| [ 5. Hypotheses (200px) v ]  [ Assign column ]  [ Translate ]                                 |
+------------------------------------------------------------------------------------+
| PDF Canvas (height: ~540px above the fold at 1366x768)                             |
|                                                                                    |
|                    Impact of perfectionism on consumer...                          |
|                                                                                    |
|                                                                                    |
|                                 +----------------------------------------+   [↑]   |
|                                 | Assistant team · Awaiting review Column 7 [Reopen] |   [↓]   |
|                                 +----------------------------------------+  (56px) |
+------------------------------------------------------------------------------------+
  ↑ Floating bar offset: right: 3.75rem (60px), bottom: 0.75rem -> clears #rez-page-scroll.
Empty State — Matrix Tab (0 tables, QW9):
~~~


~~~text
+-- st.container(border=True, key="empty_rm_tables_<pid>") --------------------------+
| NO NOTE TABLES IN THIS PROJECT                                                     |
| Choose a template (all include number, title, author and year,    |
| and journal), or design columns for your own outline.                             |
|                                                                                    |
| +-------------------------+ +-------------------------+ +------------------------+ |
| | Theory review | | Quantitative review          | | Custom columns            | |
| | 6 preset columns               | | 7 preset columns               | | 1–16 custom columns         | |
| | Theory · Context ·  | | Hypotheses · IV ·  | | Name columns and set    | |
| | Variables · Method · | | Mediator/Moderator ·  | | extraction hints for    | |
| | Findings · Limitations     | | DV · Sample · Analysis  | | your topic. | |
| | [ Use template (Pri)  ] | | [ Use template (Sec)  ] | | [ Design my own (Sec)  ] | |
| +-------------------------+ +-------------------------+ +------------------------+ |
+------------------------------------------------------------------------------------+
~~~



| Key | English label |
|---|---|
| `rm_tab_matrix` | Note tables ({n}) |
| `rm_create_table_inline` | Create note table |
| `rm_more_menu` | Paper info |
| `rm_mode_team` | Assistant team |
| `rm_team_waiting` | Assistant team · Waiting on Col {order} |
| `rm_team_approve` | Save to Column {order} → |
| `rm_team_unverified_hint` | Click View on PDF to check before saving. |
| `rm_tpl_tccm_title` | Theory & Context Review |
| `rm_tpl_tccm_cols` | 6 columns: Theory · Context · Characteristics/Variables · Method · Findings · Limitations & Future |
| `rm_tpl_quant_title` | Quantitative & Hypotheses |
| `rm_tpl_quant_cols` | 7 columns: Hypotheses · IV · Mediator/Moderator · DV · Sample & Data · Analysis · Limitations |
| `rm_tpl_custom_title` | Custom columns |
| `rm_tpl_custom_cols` | Define 1 to 16 columns tailored to your paper or thesis outline. |
| `rm_tpl_use_btn` | Use this template |

**States**

0 tables in project (Read tab): In Row 2 right cluster, hide the disabled No tables selectbox and Column (0) popover; show one primary button + Create note table (icon=":material/add:") switching to rm_top_tab = "matrix". Disable Assistant team segment or show an inline toast pointing to + Create note table.≥ 1 table in project: Row 2 right shows [Table selectbox 180px] + [Column (n) v] + [Paper info v] + [Read | Assistant team]. Legacy rd_evidence_cards expander is rendered only if fields is non-empty AND hidden under Paper info popover so it never adds a 3rd/4th bar above the PDF.PDF controls compacting: Convert Fit width and PDF navigation text toggles into compact icon buttons with tooltips (:material/fit_width:, :material/dock_to_left:), and put Find in PDF inside a :material/search: popover (showing hit count badge when active). This frees ~340px on Row 2 so PDF + Table controls fit together on 1 row at 1010px.Floating assistant bar (rm_team_floating): Positioned fixed; bottom: 0.75rem; right: 3.75rem; z-index: 100; with background: var(--rez-card); border: 1px solid var(--rez-border); box-shadow: var(--rez-card-shadow-hover); — cleanly clears #rez-page-scroll (which occupies right: 10px; width: 30px).   Project-aware next-step button (QW9): _step_ready("reader") checks whether the currently active project (rd_library_project) has ≥ 1 filled matrix cell in reader_matrix_store OR ≥ 1 paper with read_at.

**CSS tokens**

--rez-card, --rez-surface-subtle, --rez-border, --rez-border-soft, --rez-heading, --rez-caption, --rez-text, --rez-btn-primary-bg, --rez-btn-primary-text, --rez-card-shadow, --rez-card-shadow-hover, --rez-ok-bg, --rez-ok-text, --rez-warn-rail.(Remove hard-coded #0F172A, #365338, #579466, #0003 from page_reader.py inline <style> blocks.)

**Streamlit components and keys**

Row 1 (st.container(key="rd_head")): rd_head_top horizontal container: step pill + rm_project_select (width=195) + rd_pick (width=330) + rm_top_tab (st.segmented_control) + help_tip("rm_help_short", "page_reader").Row 2 (st.container(key="rd_bar_merged")): left, right = st.columns([0.44, 0.56], vertical_alignment="center", gap="small") — remove the fragile @container (min-width: 925px) grid overlay of rd_head_bottom onto .rezc-pdf-toolbar in style_v2.css, and increase .rezc-pdf-toolbar select max-width to 200px.   Empty Matrix cards: st.columns(3, gap="small"), each with st.container(border=True, height="stretch"), title, st.caption(t("rm_tpl_*_cols")), and 1 button (only Card 1 is type="primary").

**One-minute acceptance check**

At 1366 × 768: (1) Open a project with 0 tables → verify + Create note table stands out on Row 2 and no text is clipped; click it to verify 3 template cards list their columns. (2) Open a project with 1 table → verify Project name, Paper title, Table name, and PDF column name are readable without truncation, and minimizing Assistant team places the floating bar to the left of the ↑/↓ scroll buttons.

## 6. Lit Review: Collapsed Search Log, Single "More Exports" Menu, Note Table Bridge & Folded Gap Card (QW10, QW11, R1)

**Purpose**

Make the Overview Table immediately visible above the fold at 1366 × 768 by collapsing the 6-card search log, remove the printable HTML export (R1), consolidate secondary exports into one "More exports" popover (QW11), bridge Reader's 4+n note table into Screen 4 (QW10), and reduce Gap Card form overload from 11 fields down to 4 core boxes + 1 folded optional section (QW11).   ASCII Wireframe (1366 × 768 — Screen 4 Table Tab & Gap Card Tab, 1010px × 700px)Tab 1 — Table and log (above the fold):

~~~text
+-- Page Header (compact, 68px) ----------------------------------------------------+
| Research EZ · Step 4/4 · LIT REVIEW & GAPS   [(1)(2)(3)(4) Review] [?]  |
+-----------------------------------------------------------------------------------+
| Project scope: [ Human-AI collaboration v ]   Note tables: [ Table 1 (4+7) v ]    |
| [Table and log]   Thematic map   Evidence   Gap cards                 |
+-----------------------------------------------------------------------------------+
| > Search and screening log · 17 kept · 5 read (st.expander, expanded=False) |
+-----------------------------------------------------------------------------------+
| OVERVIEW TABLE                         [ :material/download: Export Excel ] [More exports v]
| +-------------------------------------------------------------------------------+ |
| | Key paper | Citation          | Journal            | Theory / Motivation... | |
| | ⭐        | Chen et al. (2026) | J. Consumer Mktg   | ... (from M3 table!)    | |
| |           | Afiouni (2026)     | JAIS               | ...                     | |
| |           | Stelmaszak (2025)  | MIS Quarterly      | ...                     | |
| +-------------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------------+
  ↑ Table sits comfortably inside the first 700px viewport; only 2 export buttons.
~~~

More exports v Popover: .bib (BibTeX), Markdown notes (.zip), Meeting calendar (.ics), Send to Zotero.

Tab 4 — Gap cards (one card):

~~~text
+-- Gap leads from papers (from Step 3 Limitations / Future Research and legacy data)+
| [x] Chen et al. (2026) · Limitations & Future Research · "Future work should..." [p.4]      |
| 2 sentences selected (ideally 2–3 from different papers)         [ + Create gap card ]  |
+-----------------------------------------------------------------------------------+
+-- st.container(border=True, key="lr_card_<cid>") ---------------------------------+
| Card title: [ Trust gap in human–AI collaboration                       ] |
| 1. What is known                     [ :material/auto_awesome: Draft two sentences from quotes]|
|    [ Textarea (height=76px)                                                     ] |
| 2. Evidence from papers (exact quote with PDF page)                               |
|    “Future research should examine...” (Chen et al., 2026) [✓ Verified p.4] [p.4]  |
| 3. Research question and scope (write your own)                                     |
|    [ Textarea (height=68px)                                                     ] |
| 4. Contribution (write your own)                                                     |
|    [ Text input                                                                 ] |
| > Deep argument check (optional · six pillars and problem framing)            |
| --------------------------------------------------------------------------------- |
| [ Save card (Primary) ]   [ Delete card (Danger-outline) ]                              |
+-----------------------------------------------------------------------------------+
~~~



| Key | English label |
|---|---|
| `nav_litreview4` | 4. Lit Review & Gaps |
| `s4_log_expander` | Search & screening log · {kept} kept · {read} read |
| `s4_matrix_pick` | Note table source (Step 3) |
| `s4_matrix_legacy` | Default overview table |
| `lr_dl_xlsx` | Export Excel (.xlsx) |
| `s4_more_exports` | More exports |
| `lr_leads_title` | Gap leads from papers |
| `lr_no_leads` | No limitation quotes yet. Open Step 3, choose a note table, and fill a Limitations or Future Research column. |
| `s4_card_deep_check` | Deep argument check (optional) |
| `s4_card_deep_check_count` | Deep argument check ({n} filled) |
| `lr_user_only` | You write sections 3 and 4. AI never writes your research question or contribution. |

**States**

Project with Reader note table (QW10): Scope selector pairs with a compact s4_matrix_pick dropdown on the same row. Selecting a Step 3 table renders its columns directly in Overview table and exports that same table to .xlsx; in Tab 4 (Gap cards), any non-empty cell in columns whose normalized name matches limitation/future keywords (limitation, future and their Vietnamese and Chinese equivalents) appears as a tickable quote with its saved page_refs (p.X).Project with legacy reader_fields only (or All papers): Falls back seamlessly to existing framing.table_rows(items) and framing.gap_leads(items) so existing demo data never breaks.Empty project (0 papers): Inline empty state with single primary button Open Step 1: Scout & Shortlist.Weak gap (all selected quotes from 1 paper): Keeps the existing amber-rail warning box (--rez-warn-rail) with the 3 non-AI recovery actions.Remove the printable HTML export and its implementation, tests, and documentation (R1).

**CSS tokens**

--rez-card, --rez-border-soft, --rez-heading, --rez-caption, --rez-forest, --rez-warn-rail, --rez-btn-primary-bg, --rez-btn-secondary-bg, --rez-btn-danger-outline-bg, --rez-btn-danger-outline-border, --rez-btn-danger-outline-text, --rez-verified-bg, --rez-verified-text.

**Streamlit components and keys**

Scope & table source row: st.columns([0.5, 0.5], gap="small") → lr_scope_pick + lr_matrix_pick.Collapsed log: st.expander(t("s4_log_expander", ...), expanded=False, key="lr_log_exp") wrapping the existing kpi_row, runs list, and pending_ui.prisma_box().Exports row (st.container(key="lr_table_head")): st.download_button(t("lr_dl_xlsx"), type="primary") + st.popover(t("s4_more_exports"), key="lr_more_exports", icon=":material/more_horiz:") containing .bib, Markdown .zip, Meeting calendar (.ics), Send to Zotero.Gap Card (st.container(border=True, key=f"lr_card_{cid}")): 4 core fields directly visible + st.expander(t("s4_card_deep_check"), expanded=False, key=f"lr_deep_{cid}") wrapping PILLARS, _PROBLEM_BOXES, and gap_lint captions.

**One-minute acceptance check**

At 1366 × 768: open Screen 4 → confirm the Search Log starts collapsed and Overview table is visible immediately with only Export Excel (.xlsx) + More exports; select a project with a filled Step 3 table and verify its cells appear in the table and its Limitations cells appear as tickable leads in Gap cards; open a Gap Card and confirm only 4 core boxes show until expanding Deep argument check.

## 7. Shared Component Sheet (Buttons, ? Help Button, Card Hover, Icons & Hub/Settings Cleanup — QW12)

**Purpose**

Enforce one disciplined visual grammar across all 4 screens, Settings, and Light/Dark modes: one primary button per viewport, accessible ≥ 32px ? hit area, honest hover physics, Material icons replacing decorative emoji in UI chrome, calmer Hub Card 4 naming, and collapsed optional blocks in Settings.   ASCII Spec Sheet


1. BUTTON HIERARCHY (max 1 Primary CTA per screen viewport)
   [  Primary Action  ]  type="primary"   -> --rez-btn-primary-bg / --rez-btn-primary-text
   [ Secondary Action ]  type="secondary" -> --rez-btn-secondary-bg / --rez-border / --rez-text
     Quiet Action        type="tertiary"  -> transparent / --rez-btn-tertiary-text (hover: --rez-btn-tertiary-hover)
   [  Delete / Danger ]  *_danger_trigger -> --rez-btn-danger-outline-*  (confirm: --rez-btn-danger-bg)


2. "?" HELP BUTTON (unified everywhere — replaces 22px dot & Library's "(?) v")
   +--- 32px x 32px clickable button hit box ---+
   |        ╭────╮                              |  Outer hit box: 32px x 32px (min-height: 32px)
   |        │ ?  │  <- 24px visual lime circle  |  Visual pill: --rez-lime + --rez-on-lime + --rez-forest border
   |        ╰────╯                              |  No chevron icon; centered cleanly on every header row.
   +--------------------------------------------+

3. CARD HOVER RULE
   Clickable cards (e.g., Hub cards with whole-card link, interactive KPI filter buttons):
     -> subtle border highlight (--rez-border -> --rez-focus) + optional 1px lift.
   Read-only containers (lr_lead_, lr_card_, rez-kpi static tiles, Settings boxes, Hub bordered cards with inner button):
     -> ZERO translateY lift (remove transform: translateY(-2px) from style_v2.css!).

4. ICON RULE (Chrome vs. Domain Markers)
   - UI chrome (buttons, headings, menus, tabs, alerts): Material icons ONLY (`:material/...:`).
     REMOVE decorative emojis: 💬 ⚡ 📊 🧾 🤖 🗑 👁 ➕ 📎 🔎 📝 🕸️ 📡 🔭 🕘 ⚙️ 📈 🏛️ 🌐 🗄️ 🗂️
   - KEEP ONLY TWO EXCEPTIONS:
     (a) `⭐` / `☆` for Key Papers (`Key paper`) across Library, Reader, and Lit Review.
     (b) Agent avatars (Alvin, MiMi, Leo, Bella, You) inside the Assistant Team strip & chat.


| Key | English label |
|---|---|
| `sc_hub_locked` | Free mode & connections |
| `sc_hub_locked_help` | See what runs free locally and which optional API keys are connected. |
| `sc_hub_idea_tag` | Best for getting started |
| `sc_hub_field_tag` | When exploring a field |
| `set_optional_sjr` | Optional · SCImago SJR journal rankings (.csv) |
| `set_optional_proxy` | Optional · University library link (EZproxy) |
| `set_optional_zotero` | Optional · Zotero connection |
| `set_optional_classic` | Legacy · Classic 7-tab interface |

**States**

Hub Screen 1 (render() in page_scout.py): Only Card 1 (Idea chat) uses type="primary"; Cards 2, 3, and 4 use type="secondary". Card 4 uses :material/tune: instead of :material/lock:.Settings (page_settings.py): API & model stays open at top; SJR, Library proxy, and Zotero wrap in st.expander(..., expanded=False) (auto-expanding only if a validation error occurs). In Preferences, Classic 7-tab interface wraps in a collapsed expander.? Help Button (help_tip in common.py + style_v2.css): Exact 32px × 32px hit area (min-width: 32px; min-height: 32px; background: transparent; border: none;) with an inner 24px × 24px circle rendered via ::before or styled <p> using --rez-lime, --rez-on-lime, and --rez-forest border; keyboard :focus-visible outlines the full 32px circle with --rez-focus.Hard-coded hex removal (page_reader.py): Replace inline color:#0F172A on legend chips with color:var(--rez-heading) + soft border var(--rez-border-soft) (or dark-safe color-mix), replace #365338 primary button override with var(--rez-btn-primary-bg) / var(--rez-btn-primary-text), and replace #579466 with var(--rez-lime).

**CSS tokens**

--rez-btn-primary-*, --rez-btn-secondary-*, --rez-btn-tertiary-*, --rez-btn-danger-*, --rez-btn-disabled-*, --rez-lime, --rez-on-lime, --rez-forest, --rez-focus, --rez-focus-glow, --rez-border, --rez-border-soft, --rez-heading, --rez-card.

**Streamlit components and keys**

help_tip(text_key, key) in ui/v2/common.py (used on all 4 screens + Settings, replacing ls_dashboard_help popover in page_scout_library.py).st.button(..., icon=":material/...:") across page_scout.py, page_scout_library.py, page_reader.py, page_litreview.py, page_settings.py.st.expander(..., expanded=False) in page_settings.py for _sjr_box, _proxy_box, zotero_settings_box, and _classic_box.Remove .rez-kpi, sc_hub_card_scout_*, lr_lead_*, lr_card_* from the translateY(-2px) selector in ui/v2/style_v2.css.

**One-minute acceptance check**

Switch between Light and Dark mode at 1366 × 768: (1) Hover over a Gap Card, KPI tile, and Hub card — none of the read-only containers jump upward; (2) Check ? button on all 4 screens — identical 32px hit area, never wraps; (3) Open Hub Screen 1 (1 primary button, Card 4 reads Free mode & connections) and Settings (optional blocks start collapsed); (4) Scan primary buttons and headings — zero decorative emoji except ⭐ for Key Papers.Revisions to My Original Audit (After Seeing Your 4 Decisions)Hiding LangGraph terms in P3 and QW3 was wrong for your demo context. Treating State, Node, Tool Node, HITL, interrupt(), and Command(resume) as noise ignored your grading constraint. Keeping them visible in a uniform, quieter trace strip + inline monospace trace row solves both audiences at once: beginners read the bold plain-language step, while your professor verifies the LangGraph execution graph at a glance.With R1, Export Excel (.xlsx) becomes the single clear primary deliverable on Screen 4 (carrying the overview table, screening log, and gap cards), which actually simplifies the export row from 3 buttons down to 2 (Export Excel + More exports).Moving Zotero into Library (Z1) + adding a 3-entry "Add papers" menu requires caution on scope for "Add by DOI or title". In the current page_scout_library.py, there is no standalone "Add by DOI or title" dialog yet (papers currently enter via Screen 1, Snowball, or Zotero, and PDFs attach per-paper inside the detail dialog). Placing all 3 inside one + Add papers v popover preserves the clean 1366 × 768 layout, but Claude should confirm before coding Z1 whether "Add by DOI or title" should be wired now using core/openalex.py + core/library_storage.py, or kept to Upload PDF + Import from Zotero before Dec 15 so no unscheduled feature risk slips in.   QW10 (Reader table → Lit Review) should merge with, not replace, legacy reader_fields. In my audit I framed Screen 4 as completely broken without the Step 3 matrix bridge; however, existing demo records (like Chen et al. 2026 in your screenshots) already populate Evidence (X → Y) from reader_fields. Keeping the legacy fallback alongside the new Step 3 table selector ensures zero demo regressions before Dec 15 while DU2 unifies the schema afterward.   My emoji cleanup rule in P15 was slightly too broad. Stripping emojis from UI chrome (buttons, headings, tabs, menus) is right, but explicitly preserving both ⭐ (Key Papers) and the 5 agent animal avatars protects the clearest visual anchors in the app.
