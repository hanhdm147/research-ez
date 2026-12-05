# Spec: Screen 1 "Chat with the agents" batch (FB-93 to FB-96)

Status: **draft 2026-12-05, waiting for Hân's approval** (spec + test list in one approval, SDD steps 1-7).
Scope: **Screen 1 (Scout & Shortlist)** for the idea box, agents and chat. The look items of FB-93 / FB-94
(uppercase headings, sticky header, one "?" component) apply to **all three screens** (Hân, Q1, 2026-12-05).
Screens 2 and 3 must not change behaviour; their existing tests must pass unchanged.

## 1. Goal

A first-time PhD student writes an idea in plain words (Vietnamese, English or Chinese, up to 200 words) and
presses **"Let's chat!"**. A chat popup opens where four named AI agents talk to each other while the real
LangGraph steps run: the coordinator understands the idea, the trend finder checks that the phenomenon is
real and growing, the librarian searches OpenAlex, the ranker ranks by journal tier. The chat ends with
"here are N papers you should read" and the existing human review (LangGraph `interrupt()`). The advisor
sees the agent roles and the graph working; the student does not feel the wait.

## 2. What changes on screen

### 2.1 Headings and header (FB-93, FB-94), all three screens
- Every section heading on all three screens (page title, subheaders, section titles, dialog titles) in UPPERCASE via
  CSS `text-transform: uppercase`, slightly wider letter spacing, line height raised so stacked Vietnamese
  marks (Ấ, Ể, Ỗ) are not clipped. zh-TW has no letter case: unchanged. Body text, captions, buttons, table
  headers and paper titles stay as written.
- The page header card ("Scout & Shortlist", step pills, "?") is **sticky**: it stays at the top of the
  scroll area with its card background and a light shadow when the page scrolls.
- **One help component, app-wide** (Hân's screenshot: the "?" next to the step pills sits below the centre line and is
  a faint grey outline): every "?" in the app is the same 22 px round button, filled with the forest
  colour, white "?", vertically centred with the heading or label it explains. The Streamlit widget tooltips
  (`help=` on a widget label) get the same look via CSS. Text of the help popovers unchanged.

### 2.2 The idea box (FB-95)
Replaces the Topic input and the "Your own queries" expander.
- Section title **"CHAT WITH THE AI AGENTS ABOUT YOUR IDEA"** + "?".
- A text area (key `sc_idea`): placeholder with the two examples (motivation of young employees who neither
  work hard nor quit; AI for online selling); live counter "42 / 200 words" under it (red above 200).
- Two example chips under the box ("Example 1", "Example 2") fill the box with the examples.
- **"Your agent team"** strip: four small avatar cards (emoji, name, role, one line on what they do), so the
  roles are visible before running.
- An expander **"Search options"** (closed) keeps the year range and the minimum journal tier as today.
- Action row: primary **"💬 Let's chat!"** (key `sc_run` kept) on the left; "Import from Zotero" and
  "Check new" on the right as today.
- Validation: fewer than 3 words or more than 200 words: a warning, nothing starts.

### 2.3 The chat popup (FB-96)
- `st.dialog`, width "large", dismissible. Title "CHATTING WITH YOUR AGENT TEAM".
- Top: a small **graph strip** with the LangGraph nodes as pills (Alvin → MiMi → Leo → Bella → You); the
  running node is highlighted, done nodes ticked. This is the real node order from the stream.
- Body: chat bubbles in the style of Hân's reference image (2026-12-05): a soft sky-blue gradient
  background with faint clouds (pure CSS, no image files); the user's idea as right-aligned violet pill
  bubbles with white text; agent messages as left-aligned white rounded pill bubbles with dark text, a round
  avatar (the agent's emoji on its own pastel colour) and "Name · Role" in small text above; consecutive
  messages of one agent stack without repeating the avatar; a large emoji "sticker" (e.g. 🎉 when Bella
  finishes, 🤔 when Leo broadens) may sit between bubbles as in the reference. Contrast of bubble text stays
  at least 4.5:1 (existing contrast test). A "MiMi is typing…" bubble
  shows the node that is running. New bubbles appear one by one (at most 2 per 0.8 s tick) so the
  conversation reads naturally; nothing is invented, every bubble is one event of the real run.
- Bottom: **Cancel** while it runs; when the graph stops at the review: Alvin's last bubble ("I found N
  papers, 7 from T1 journals. Please pick the ones you want to keep.") and a primary button **"See the N
  papers"** that closes the popup and shows the review table below.
- Closing the popup early does not stop the run (it is a background job, as today); a button **"Open the
  chat"** in the job card reopens it.
- The results part (review table, snowball, shortlist strip) stays exactly as it is (Hân 2026-12-05: no
  feedback on it yet). Only one small button **"💬 Replay the chat"** beside the topic line reopens the popup,
  replayed from the graph state (so it also works after a restart).

### 2.4 The agent team (names and roles)

| Agent | Role (VI / EN / zh-TW) | LangGraph node(s) | Does |
|---|---|---|---|
| 🐨 **Alvin** (koala) | Điều phối / Coordinator / 協調者 | `coordinator` (router), `intake`, `human_review`, `persist_library` | Reads the idea (1 LLM call): short English title, the phenomenon in one sentence, 2-4 academic concepts, 3-5 OpenAlex queries. Decides who works next. Asks the user to pick papers. Saves the shortlist. |
| 🐱 **MiMi** (cat) | Săn xu hướng / Trend finder / 趨勢獵人 | `trend_finder` | Checks that the phenomenon is real and growing, from free sources (section 4): papers per year on OpenAlex, news volume (GDELT), optional web facts (Tavily). Python only. |
| 🐧 **Leo** (penguin) | Thủ thư / Librarian / 圖書館員 | `search_openalex`, `snowball` | Cleans the queries, searches OpenAlex (title, abstract, full text), dedupes; broadens the queries once when too few papers come back; snowball round. |
| 🐝 **Bella** (bee) | Xếp hạng / Ranker / 排名專家 | `score_and_draft` | Journal tiers, ranking score, abstracts, the one-line Motivation + RQ drafts (1 batched LLM call, as today). |
| 🐸 **You** (frog) | Bạn / You / 你 | `human_review` (interrupt) | Keep / curiosity, optional snowball. |

**Avatars (Hân 2026-12-05: cute animal icons, soft 3D clay look like her reference image).** The reference
image itself is not used. We use Microsoft **Fluent Emoji 3D** PNGs (github.com/microsoft/fluentui-emoji,
**MIT licence**, LICENSE file checked 2026-12-05): `koala_3d.png` 36 KB, `cat_face_3d.png` 38 KB,
`penguin_3d.png` 33 KB, `honeybee_3d.png` 33 KB, `frog_3d.png` 39 KB (about 180 KB in all), saved in
`static/agents/` with the MIT licence text and served by Streamlit static file serving
(`enableStaticServing`) or embedded as base64; the plain emoji is the offline fallback. The avatars appear in
the team strip, the chat bubbles and the graph strip.

Graph (supervisor pattern, routing is deterministic Python, never the LLM):

```
START -> intake -> coordinator --+--> trend_finder ----+
                       ^         +--> search_openalex --+   (each worker returns to coordinator)
                       |         +--> score_and_draft --+
                       +---------+--> human_review (interrupt) --> coordinator --> snowball / persist_library -> END
```
Rules of `coordinator.route(state)`: intake done -> trend_finder -> search_openalex; after search, if fewer
than 5 papers pass the tier filter and the queries were not broadened yet -> search_openalex again with
`broaden=True` (at most once); else -> score_and_draft -> human_review; after the review: snowball (round 1,
asked) -> score_and_draft -> human_review (round 2); else persist_library.
LLM calls per run: 2 (intake, drafts), was 2 (queries, drafts).

## 3. Messages: event codes, never UI text in `core/`
Every node appends events `{"node", "code", "params"}` to `state["log"]` as today. New codes (params are
numbers and terms from the data, translated by `ui/v2/i18n_scout.py` keys `ev_<code>` in 3 languages):
`sc_hand_off` (from, to, task), `sc_intake_done` (title, n_concepts, concepts), `sc_intake_fallback`,
`sc_trend_papers` (term, y0, n0, y1, n1, growth_pct), `sc_trend_papers_flat`, `sc_trend_news` (term, peak_month,
change_pct), `sc_trend_news_skip`, `sc_trend_web` (n, titles), `sc_trend_web_skip`, `sc_search_broaden` (n),
`sc_rank_done` (n, t1, t2, t3), `sc_ask_user` (n, t1), plus the existing codes. A speaker table in
`ui/v2/scout_chat.py` maps each node to its agent. A test checks that every code has 3 translations and a
speaker.

## 4. Data sources for the trend finder (checked 2026-12-05)
| Source | Key | Cost | Checked |
|---|---|---|---|
| OpenAlex `works?search=…&group_by=publication_year` | the existing OpenAlex key | 10 credits per call (search price) | live call OK today ("quiet quitting": 4,577 works, grouped by year) |
| GDELT DOC 2.0 `mode=timelinevol&timespan=1y` | none | free | live call answered with "one request every 5 seconds": one call per run, 8 s timeout, skipped on any error |
| Tavily Search (optional) | `TAVILY_API_KEY` in `.env` (free plan 1,000 credits / month, no card; student plan) | 1 credit per basic search | docs.tavily.com; only if Hân adds a key (question Q2) |
Not used: Gemini grounding with Google Search (quota rules for the free tier are unclear in Google's own
docs and forum), Google Trends (no official API), scraping search engines.

## 5. Files
| File | New / replaced | What |
|---|---|---|
| `core/scout_agent.py` | replaced | new nodes `intake`, `coordinator`, `trend_finder`; `plan_queries` folded into `intake`; broaden once; old pending reviews still resume (node `human_review` and state keys kept) |
| `core/scout_trends.py` | NEW | `paper_trend()`, `news_trend()`, `web_facts()`: Python only, fakes injectable for tests |
| `core/scout_store.py` | changed | `scout_runs.idea` column (added by `init_db()`), title = Alvin's short title |
| `core/bg_jobs.py` | changed | job log keeps 150 events instead of 40 (a chat is about 30) |
| `ui/v2/page_scout.py` | replaced | idea box, team strip, options expander, chat dialog wiring, transcript expander |
| `ui/v2/scout_chat.py` | NEW | `chat_messages(events, lang)` (pure: events -> bubbles), `render_chat(...)`, `team_strip()`, graph strip |
| `ui/v2/i18n_scout.py` | changed | new keys in 3 languages; `sc_run` renamed "💬 Trò chuyện nào!" / "💬 Let's chat!" / "💬 來聊聊吧！" |
| `ui/v2/style_v2.css` | changed | app-wide: uppercase headings (replaces the 04/12 "no ALL CAPS" rule), sticky `.st-key-page_head`, help icon; chat bubbles scoped to the chat dialog |
| `ui/v2/common.py` | changed | `help_tip` markup (one component for all screens) |
| `tests/test_scout_chat.py` | NEW | section 8 |
| `tests/test_scout.py` | changed | Topic / queries tests moved to the idea box |
| `Research_Gap_Copilot_Handoff.md`, `docs/feedback_backlog.md` | changed | FB-93..96 done |

## 6. Acceptance criteria
1. Screen 1 has no Topic input and no queries box; it has the idea box with a word counter, example chips,
   the team strip and "Let's chat!" in VI / EN / zh-TW.
2. A 3-200 word idea starts the run; outside that range a warning and no job.
3. The popup shows bubbles from at least 3 different agents for every run, in the order of the real
   graph stream, with the graph strip following the running node; no bubble text comes from `core/`.
4. With no LLM key or a failing LLM the run still ends at the review (fallback concepts from the idea, as today).
5. GDELT or Tavily failing never stops the run (a "skipped" bubble).
6. Too few papers (< 5 after the tier filter) triggers exactly one broadened search.
7. The review, snowball, saving, PRISMA log and Screens 2-3 behave as before; a review pending from the old
   graph still opens and saves.
8. Headings on all three screens are uppercase, readable in VI (no clipped marks) and zh-TW; the header stays
   on top when scrolling on each screen; all "?" in the app look and align the same.
9. Full test suite green (816 + new), `tests/test_feature_wiring.py` green.
10. Real-app walk as a first-time PhD student (Vietnamese idea -> chat -> review -> save -> Screen 2),
    screenshots in `exports/ux_2026-12-05_chat/`.

## 7. Not in this batch
- No change to the review table, snowball map, Zotero / Check-new drawers, Screens 2 and 3, Settings
  (except a Tavily key field if Q2 = yes).
- The LLM never decides the route and never invents statistics: every number in a bubble comes from an API answer.
- No free chat back and forth with the agents after the run (the user writes once; follow-up chat = later FB).
- No Google Trends, no Gemini Search grounding, no scraping.

## 8. Test list (locked after approval)
Core, no network (fake ask, fake OpenAlex client, fake HTTP):
1. `intake` with a fake LLM answer -> title, phenomenon, 2-4 concepts, 3-5 cleaned queries; event `sc_intake_done`.
2. `intake` without LLM, and with an LLM error -> fallback concepts from the idea; event `sc_intake_fallback`; run continues.
3. `idea_ok` / word count: 2 words no, 3 yes, 200 yes, 201 no; Vietnamese and Chinese text counted sensibly (CJK counted per character group).
4. `paper_trend` from a fake group_by answer -> first / last year counts and growth %; flat or empty -> `sc_trend_papers_flat`.
5. `news_trend` raising or timing out -> `sc_trend_news_skip`; the graph still reaches the review.
6. `web_facts` with no Tavily key -> `sc_trend_web_skip`, no HTTP call; with a key and a fake answer -> titles + URLs.
7. Node order of a full run (stream `on_node` list) = intake, coordinator, trend_finder, coordinator, search_openalex, coordinator, score_and_draft, coordinator, human_review.
8. Fewer than 5 papers after the tier filter -> exactly one broadened search, then the review (no loop).
9. Resume after the review: keep 2 -> persist, shortlist has 2; with snowball -> round 2 -> persist (existing tests adapted).
10. A thread interrupted at `human_review` and reopened from the SQLite checkpointer resumes and saves.
11. `new_run` stores the idea; `scout_runs.idea` exists after `init_db()` on an old DB.
12. Every event code the graph can emit has `ev_<code>` in all 3 languages and a speaker in the persona table.
13. `chat_messages(events, lang)`: hand-offs become two-agent exchanges, the user's idea is the first (right) bubble, unknown codes are dropped, not shown raw.

UI (Streamlit AppTest):
14. Screen 1 in VI / EN / zh-TW: no `sc_topic`, no `sc_queries`; `sc_idea`, counter, example chips, team strip with 4 agents, button label "Trò chuyện nào!" / "Let's chat!" / "來聊聊吧！".
15. Example chip fills the box; a 250-word idea shows the warning and starts no job.
16. Pressing "Let's chat!" with a fake graph starts the job and opens the chat dialog with persona names (if AppTest cannot see dialog content, the dialog body function is tested directly and the browser walk covers the popup).
17. Review page: table and save bar unchanged; the "Replay the chat" button opens the dialog with the run's messages from the graph state.
18. CSS: the uppercase, sticky-header and help-icon rules are present app-wide, the old `text-transform: none` rule is gone, the chat-bubble rules are scoped to the dialog; the existing contrast / token tests still pass.
19. All "?" on Screens 1-3 come from `help_tip` (no other popover labelled "?").
20. Screens 2 and 3 AppTests and `test_feature_wiring.py` pass unchanged; full suite green.

## 9. Plan (how) and who writes what
- Streamlit 1.67 (installed): `st.dialog(width="large", dismissible=True, on_dismiss="rerun")`, a fragment
  with `run_every` inside the dialog polls the job log (nested fragments are supported in 1.67, checked in
  `streamlit/runtime/fragment.py`); dialogs cannot be nested (the Zotero / Check-new drawers stay separate).
- LangGraph 1.2: supervisor = one `coordinator` node + `add_conditional_edges(coordinator, route)`;
  `interrupt()` stays in a pure `human_review` node (re-run on resume, as documented).
- Sticky header: CSS `position: sticky; top: 0` on `.st-key-page_head` on every screen; checked
  in the browser walk (sticky fails if a parent has `overflow: hidden`, then fall back to a fixed bar).
- **External AI (Hân's coder) gets two ready-to-paste prompts, saved in `exports/`:**
  (A) `ui/v2/scout_chat.py` render functions + the chat-bubble CSS block, with the exact `chat_messages`
  interface, persona table, CSS tokens and the reference image description;
  (B) the persona texts: all `ev_*` chat lines and new UI strings in VI / EN / zh-TW as `add(...)` lines.
  **I write** the graph nodes, `scout_trends.py`, the page wiring, the tests and the integration (they need
  the code context), then run everything, fix, walk the app and update the Handoff.

## 10. Questions (my default in brackets: answer only where you disagree)
- **Q1.** ~~Screen 1 only or all three screens?~~ **Answered 2026-12-05: all three screens.**
- **Q2.** Do you want to create a free Tavily key (1,000 searches / month, no card) so MiMi can also quote
  web facts with links? [Optional: built and tested with a fake; MiMi uses OpenAlex + GDELT without it.]
- **Q3.** Agent names: Alvin (coordinator), MiMi (trend finder), Leo (librarian), Bella (ranker). [These.]
- **Q4.** Year range and minimum tier move into a closed "Search options" expander. [Yes.]
- **Q5.** Ideas in Vietnamese need an LLM key (Alvin translates them into English academic terms); without a
  key the search uses the raw words and a warning says so. [Yes.]
