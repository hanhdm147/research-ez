# Feedback backlog

Every UI or accuracy remark from the user is logged here first. The items are implemented together in
**one batch** (one plan, one round of tests, one commit), not one by one. When a batch is done, move its
items to "Done" with the date and the commit.

Status: `open` (logged, not planned) · `planned` (in the next batch) · `done`.

Finished items are in [feedback_archive.md](feedback_archive.md).

## Open

### UI Spark sync and UX walk (2026-12-08): screens 1-3, Settings, sidebar

Plan: [archive/ui_spark_sync.md](archive/ui_spark_sync.md). Flow map and test matrix: [ux/flow_map.md](ux/flow_map.md).
Screen 4 "Review & gaps" is out of scope. Items are open unless marked otherwise. "Walk" = reproduced in the real app
or in AppTest on a throw-away database with a fake OpenAlex client and no API keys; "code" = read in the
code only. Priority: **P0** breaks or blocks the demo, **P1** wrong behaviour, **P2** polish.

Reported by Hân:

- **FB-134** `partly done` (2026-12-09, phases 4a and 4c) P1 – While the Field search table is showing and no paper is picked yet, an idea search
  can still be started; it fails because it cannot replace the table, the failure notice has no close button
  and the paper table becomes very small. The exact notice was **not reproduced** (a screenshot of the notice
  from Hân is needed). Related defects found: FB-139, FB-140.
  Update: the failure path is fixed (phase 4a: no second search, a dismissible translated notice) and the
  Reader's no-table notice no longer pushes the PDF down (phase 4c). Open: compare with the screenshot.
- **FB-135** `done` (2026-12-09, phase 5 leftovers) P1 – The PDF reader has too many buttons, and "next page" exists only at the top.
  Walk (1366 x 768): about 20 controls in five rows above the page, the page starts near y = 325, and after
  scrolling down no page button is visible. Phase 5 groups the controls into two desktop rows and keeps
  page navigation at the bottom of the PDF.
- **FB-136** `done` (2026-12-09, phase 4b; not measured with the real API) P1 – Idea chat merges keywords, so the search returns too few results. Code: OpenAlex
  ANDs the words of one query; a pair anchor "k1 + k2" puts both in every query
  (`core/scout_relevance.py` `_pair_queries`); confirmed queries set `exact_queries`, which switches off the
  automatic broadening (`core/scout_agent.py`). Not measured with the real OpenAlex API.
- **FB-137** `partly done` P1 – The UI is inconsistent and ugly. Walk: the sidebar numbers four steps but the page
  header shows three; the Reader is titled "3." with the pill "2/3"; "Next step" on screen 1 jumps to the
  Reader and skips the Library; Library headers differ from the other screens; emoji and Material icons are
  mixed; hex colours are hard-coded outside `ui/v2/theme_tokens.py`.
  Phase 2 (2026-12-08, `ui/p2-theme`): four-step bar, shared Spark tokens, Material icons in the sidebar and
  no hex colours in `style_v2.css`. Still open: the Library keeps its own header with the step bar in a
  separate row above it, and now has two ways forward (phase 3b).

Found in the walk:

- **FB-138** `done` (2026-12-08, `fix/demo-blockers`) P0 – "Download open-access copy" that fails (for example HTTP 403) crashes the paper
  dialog with a traceback: `st.warning(..., help=)` does not exist (`ui/v2/page_scout_library.py:345`). Walk.
- **FB-139** `done` (2026-12-09, phase 4a) P1 – "Save 0 picks" is enabled; it reports success, saves nothing and closes the review
  table. Walk.
- **FB-140** `done` (2026-12-09, phase 4a) P1 – Opening Idea chat while a Field search table waits for review (or the reverse)
  silently drops the table and its ticks (`_render_run` in `ui/v2/page_scout.py`). Walk. By code, a job of
  the other mode is also no longer followed, so a second search can start while one is running.
  Fix (phase 4a): each search page keeps its own waiting run; a second search cannot start while one runs.
  "New search" still discards without a question: the table stays reachable in the history.
- **FB-141** `done` (2026-12-08, `fix/demo-blockers`) P0 – Disabled primary buttons are unreadable: white label on a white surface in light
  (keyword confirm button in Idea chat; "Read N ready papers" in the Library); in dark the disabled Library
  button looks enabled. Walk.
- **FB-142** `done` (2026-12-09, phase 4b; English sentences only) P1 – Idea chat without an AI key: an English sentence gave 0 suggested queries; a
  Vietnamese idea gave the single word "employees" and asked for the meaning of "AI". The box says "choose
  1-2 keywords" while up to 5 queries are accepted. Walk.
- **FB-143** `done` (2026-12-08, `fix/demo-blockers`) P2 – The progress card shows the raw key `sc_node_confirm_keywords` (no text in any
  language). Walk.
- **FB-144** `done` (2026-12-09, phase 4a) P1 – When OpenAlex fails, the chat popup says nothing; the page behind it shows the raw
  English exception, and the entered criteria are reset. Walk.
- **FB-145** `done` (2026-12-09, phase 4a) P1 – Field search asks for the criteria twice (the form, then the same form inside the
  popup); the banner talks about "1-2 English keywords"; a second input (chat box) sits below the fold. Walk.
- **FB-146** `done` (2026-12-09, phases 3a and 3c) P2 – Duplicate controls: the popup and a progress card show the same job; the Reader
  team dialog has both "Hide" and "x". Walk.
  Update (2026-12-08, phase 3a): Scout shows one progress display and the field confirmation one close
  control, and so does the keyword step. Open: the Reader team dialog (phase 3c).
- **FB-147** `done` (2026-12-08, phase 3a) P2 – At 1366 x 768 the review table scrolls inside a 430 px box and shows about two
  papers; the Save button is below it. Walk.
- **FB-148** `done` (fix/fb148-fb151) P1 – Reader team without an AI key: the fallback copies the first sentence of page 1 into
  the "Theory" cell and marks it "verified p.1"; the skip button says "already filled by hand" although the
  cell is empty. Walk. Accuracy risk.
- **FB-149** `done` (2026-12-09, phase 3c) P2 – Synthesis table: column "2. Paper title" comes before "1. No."; the internal name
  "Package C2" is visible; the hint refers to a "Read with AI" button that the screen does not show. Walk.
- **FB-150** `partly done` (2026-12-09, phase 3d) P2 – English Streamlit defaults inside VI / zh-TW screens ("Choose options", "Upload",
  "200MB per file"). Walk.
- **FB-151** `done` (fix/fb148-fb151) P2 – Settings: "Save" / "Check key" are enabled on empty fields and answer "Invalid key".
  Walk.
- **FB-152** `done` (2026-12-09, phase 3b) P2 – Library project view: filter labels are cut off at 1366 px ("PDF: ...",
  "Key only..."); in dark the selected tab has low contrast. Walk.
- **FB-153** `done` (2026-12-08, phase 3a) P1 – Dark theme: inside the Scout chat popup the criteria form sits on the light-blue chat
  background, so its field labels are practically invisible. Walk.
- **FB-154** `done` (2026-12-08, phase 3a) P2 – Agent cards: role titles do not match the duties under them (MiMi "Searcher" checks the
  trend, Leo "Ranker" searches OpenAlex, Bella "Editor" ranks). Strings `sc_role_*` / `sc_does_*`. Seen in Hân's
  screenshot, confirmed in code.
- **FB-155** `done` (2026-12-08, `fix/demo-blockers`) P0 – After the theme changes while the app is open (OS
  switch or app menu), secondary buttons and cards keep the old theme's colours: white pills with pale text
  in dark. Cause: `st.context.theme.type` is stale until a rerun (Streamlit issue #11920). Fix: `.stApp` takes
  its colours from `light-dark()` in `ui/v2/theme_tokens.py`. Still server-chosen: dialogs and popovers drawn
  outside `.stApp` (right after any rerun) and the graph and classic-tools colours. Hân's screenshot.
  Update (2026-12-08, `ui/p2-theme`): dialogs and popovers now follow too (`body[data-rez-theme]`), checked in
  the browser in both directions; the graph and classic-tools colours are still server-chosen.

Found in the phase 2 check (2026-12-08, 1366 x 768); the first three are also in the version before phase 2:

- **FB-156** `open` P2 – Field search: after switching VI to EN, "Scan mode" and "Minimum journal tier" keep
  the Vietnamese values. Walk.
- **FB-157** `open` P2 – Screen 4 in Vietnamese: the export buttons overlap the table heading. Out of scope of
  the UI sync. Walk.
- **FB-158** `done` (2026-12-09, phase 3c) P2 – Reader header: the "?" button wraps to a line of its own (seen in EN and VI). Walk.
- **FB-159** `done` (2026-12-08, `ui/p2-theme`) P2 – The reduced-motion rule covered `.stApp` only, not dialogs and
  popovers drawn outside it. Code.

From the phase 2 review (Antigravity) and Hân (2026-12-08):

- **FB-160** `done` (2026-12-09, phase 5 leftovers) P1 – Keyword step of Idea chat (HITL #1), linked to FB-136 and FB-142: all 5 suggested
  queries start ticked (`value=True`, `ui/v2/page_scout.py`) although the title asks for 1-2, and 4 of 5 repeat
  "quiet quitting", so the user cannot tell which to pick. Hân's screenshot. Direction for phase 4: start with
  none or one ticked, group by core term + modifier without repeats, say why each option differs, and make the
  stated limit match the behaviour.
  Phase 5 shows the root once per group, lists each modifier and its effect, and displays the accepted
  limit of 1–5 editable search lines. The confirmed lines still contain the complete queries.
- **FB-161** `done` (2026-12-09, phase 4b) P2 – Chat popup: at the keyword step the chat scrolls to the bottom, so the title and the
  explanation of the choice are out of view at 1366 x 768. Walk (phase 3a); handle with FB-160.

Step 4 (2026-12-09, spec `docs/specs/step4-synthesis-screen.md`):

- **FB-162** `open` (Hân, 2026-12-09) P2 – Users paste messy content into the Reader synthesis matrix (mixed
  separators, casing, spacing, different spellings of the same label). Wanted: normalize the table by
  presentation only, never by content, so the table is uniform. Direction: (1) deterministic cleanup first
  (whitespace, separators, casing, trailing punctuation, splitting multi-value cells, unifying labels against the
  sub-cluster list), shown as a before / after preview the user applies, with one undo; (2) optional AI
  suggestions later, shown as a per-cell before / after diff, never auto-applied, and rejected when the letters
  and digits of the text differ from the original (a Python check makes "format only" enforceable). Step 4 MVP
  takes (1) only, as part of the thematic map item; (2) waits until after Dec 22.

- **FB-165** `done` (Hân, 2026-12-10) P1 – The Reader was slow and the page greyed out. Causes: page-wide `:has()` rules of other screens were re-checked for every node PDF.js added (10–30 s per drawing), and the whole PDF was resent on every rerun. Fixed: the Reader page is served without those rules, the PDF is sent once, the current page is drawn first, no stale dimming, and one expand button replaces the auto-collapse.
- **FB-164** `replaced by FB-165` (Hân, 2026-12-10) P2 – Reader focus mode with the sidebar and controls revealed on hover. Removed the same day: it felt slow.
- **FB-163** `done` (Hân, 2026-12-09) P2 – Reader PDF viewer: continuous scrolling with a seven-page render window, a live page box, 50–200% zoom, and Fit width. The collapsible navigation panel defaults to Outline, shows the current section, and jumps to PDF bookmarks or saved hypotheses. Thumbnails renders cached previews on demand. View settings persist per paper for the session. AppTests cover the component state, and Chrome at 1366 × 768 was used to verify the panel with a 45-page fixture.

UX walk after batches A–F (2026-12-10, no API keys, temporary DB):

- **FB-166** `done` (2026-12-10) P1 – The "With PDF" card counted citekeys; it now counts attached PDF files, the
  same test as the Library.
- **FB-167** `done` (2026-12-10) P2 – The Lit Review scope and note-table boxes redraw their text after a language
  switch.
- **FB-168** `done` (2026-12-10) P2 – Without an AI key the results table and popup say "Not scored (needs an AI key)"
  instead of a topic percentage; the order of results is unchanged.
- **FB-169** `done` (2026-12-10) P2 – The "how this keyword suggestion differs" text (FB-160) is back as a tooltip.

### Research EZ Scout (2026-12-04): ideas from Hân's external reviews, after Dec 15

Logged on 2026-12-04 while the Scout pivot was built (Hân approved the pivot the same day). Done in the
Scout batch: tiers, Key Paper Scout, reader, gap framing, OA PDF fetch, library proxy / DOI / Scholar
links and APA 7 copy. Pending-features batch (2026-12-04,
spec `docs/specs/archive/pending-features.md`): FB-64, 65, 66, 67, 68, 71, 72 done; FB-63 was already done.
Remaining ideas, all free and local:

- **FB-63** `open` – keyboard shortcuts on the review cards (`K` keep, `N` next). Checked 2026-12-04:
  `st.button` in Streamlit 1.67 has a `shortcut` parameter; reserved keys still to check in the docs.
- **FB-69** `after Dec 15` (Hân, 2026-12-04) – optional `streamlit-pdf-viewer` single-page mode (native text selection) as a toggle
  next to the PyMuPDF page images; its API (annotations, pages_to_render) must be checked first.
- **FB-70** `open` – optional Elsevier Serial Title API (free key, 20,000 calls a week) for SJR / CiteScore:
  checked 2026-12-04, the docs show SJR, SNIP and CiteScore fields but no quartile or percentile field,
  a new key has no data access until an entitlement is verified, and the "Academic Research" use case
  forbids showing Scopus data outside a published work. Parked.
- **FB-73** `rule` (Hân, 2026-12-04) – a feature is done only when it is reachable in the UI in 3
  languages and covered by an AppTest; `tests/test_feature_wiring.py` + `docs/feature_wiring.md`.
- **FB-74** `rule` (Hân, 2026-12-04) – after each milestone, run the real app in a browser and walk the
  flow as a first-time PhD student (topic -> shortlist -> read -> table -> gap card -> export); fix the
  obvious issues and hand the rest to Hân with a ready-to-paste prompt for an external AI.
- **FB-87** `open` (library review 2026-12-04) – pySBD for sentence splitting is in `requirements.txt`
  and used when installed; until then `core/grounding.py` falls back to a regex splitter with an
  abbreviation guard ("et al.", "Fig.", "p."). Install on Hân's machine: `pip install pysbd`.
- **FB-88** `open` after Dec 15 (library review 2026-12-04) – libraries to evaluate later, not now:
  `pyalex` (the current OpenAlex client works and is tested; a rewrite adds risk), `marker` and `docling`
  (better PDF-to-Markdown, heavy models), GROBID (Java service), ASReview (active-learning screening),
  a `networkx` view for the Scout screens (networkx is already used by the frozen classic graph code).
- Not planned (rejected in the reviews): drag-select on the PDF through a custom PDF.js component,
  freehand highlights, continuous scrolling, split view of two PDFs, AI-written Introduction /
  background prose, hosted share links, background e-mail alerts.


### FB-10 to FB-22 · From the external review of 2026-12-03 · done except FB-16 (evaluation, Hân's answer key first)
Sources: `docs/archive/external_review_2026-12-03.md` (part 1: where the project is wrong) and
`docs/archive/external_review_2026-12-03_part2.md` (part 2: the standard PhD process mapped onto the app), each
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

### FB-34 to FB-42 · Features borrowed from other tools · FB-36, 37, 38, 39, 40, 42 done (batch A/B); FB-41 in part (toggle, no alias badges); FB-34, FB-35 open
Source: `docs/archive/borrowed_features.md` (Hân, 2026-12-03: do them in this batch where they fit).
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

## Screen 3 / Screen 4 redesign: items after 15/12

- FB-170 Screen 3 right-click menu on table cells (7 actions: jump to PDF page, edit in dialog, copy with APA cite, clean line breaks, flag for review, pick existing column value, clear). Needs custom component components/matrix_grid (HTML table + contextmenu + contenteditable + undo stack); st.data_editor cannot do it.
- FB-171 Reading Pomodoro timer (25/50 min, minutes only, no per-second countdown, quiet chime off by default).
- FB-172 Weekly reading goal instead of a hard streak (table reading_sessions: date, paper_id, cells_added).
- FB-173 Quiet milestones as a single toast (first paper done, 5 quantitative papers, 100% cells with page); academic wording, mono icons, no medals.
- FB-174 Screen 4: merge columns, split columns (with preview diff), rename/reorder columns.
- FB-175 Screen 4: row tags (table project_paper_tags) and tag-based filter; flag cells for review.
- FB-176 Screen 4: export presets per target app (Excel / ChatGPT / NVivo).
- FB-177 Screen 4: Word .docx (APA 3-line table + APA 7 reference list), LaTeX .tex (booktabs/longtable), Obsidian/Notion .zip (Index_Matrix.md + one .md per paper with YAML frontmatter, [[AuthorYear]] links).
- FB-178 Screen 4: NVivo/ATLAS.ti/MAXQDA case-attribute CSV layouts beyond the Level-1 JSON.
- FB-179 Screen 3 Peek: "Wow" left-panel option 3 (page heat-map strip from stored rects) and option 2 (live column checklist).

Added 2026-12-11 (Library request and the deep upgrades of `docs/specs/ux-audit-2026-12-10.md`):

- FB-180 Library: add a paper by DOI or title (OpenAlex lookup, user confirms before saving). Post-15 batch 1.
- FB-181 (DU1) Scout: save kept papers straight into a project. Post-15 batch 1.
- FB-182 (DU2) One data source for screens 3 and 4 (unify `reader_fields` with the project matrix).
- FB-183 (DU3) Simpler thematic map.
- FB-184 (DU4) Bulk open-access PDF fetch.
- FB-185 (DU5) Basic / advanced mode.
- FB-186 (DU6) Dark-mode contrast pass.
