# Spec: Screen 1 UX, batch 2 (FB-97 to FB-110)

Status: draft 2026-12-05, waiting for Hân's approval (spec + test list in one message).
Follows `docs/specs/archive/scout-chat.md` (FB-93..96, commit 49b87c6). Scope: **Screen 1 only** (Scout & Shortlist,
the chat dialog, MiMi's trend sources). Screens 2 and 3 must not change, except that their tests keep passing.

## 1. Goals

1. **Search relevance (FB-97, the most important feature).** The papers shown must be about the user's idea.
   Done by Hân's external AI from `exports/external_ai_search_relevance.md`; this thread integrates and tests it.
2. **A calmer idea form (FB-98, FB-99).** Examples in a "Chat guide" expander; "Let's chat!" and "Search
   settings" above the agent team strip.
3. **Chat history instead of "Check new" (FB-100, FB-101).** Reopen any earlier run's review table.
4. **Small look fixes (FB-102, FB-103, FB-106, FB-107).**
5. **MiMi (FB-104, FB-105).** No GDELT; Tavily sources as links.
6. **Review table with a popup (FB-109, FB-110) and translation (FB-108).**

## 2. Diagnosis of FB-97 (checked on the real run `Rfa3026b0da`, read-only)

Idea: "tôi muốn tìm hiểu về các hướng nghiên cứu mới trong du lịch tâm linh". Alvin's intake answered
title "Digital Transformation in Spiritual Tourism Research", concepts `technology acceptance; sustainable
tourism management; visitor experience; digital transformation`, queries `"technology acceptance"` (alone,
first), `"spiritual tourism" "digital transformation"`, `"sacred sites" "technology acceptance"`, ...
Result: 24 of the 25 shown papers are generic TAM / UTAUT papers (healthcare, teachers, hydrogen...).

| # | Cause | Where |
|---|---|---|
| 1 | The intake prompt asks for "established management / IS construct names"; the model invented a technology angle and left the real subject ("spiritual tourism") out of the concepts | `intake_prompt` |
| 2 | Query 1 is concepts[0] alone, with no anchor to the subject; the Tier-1 basket pass (50 FT50 / UTD24 papers) reuses query 1 | `clean_queries`, `run_queries` |
| 3 | Relevance is normalised per query (the best hit of every query = 1.0): an off-topic query ranks as high as an on-topic one | `_search` |
| 4 | 45 % of the score is tier + citations, which favours old, highly cited TAM papers | `score` |
| 5 | The broaden step strips the quotes (looser still) | `broaden_queries` |
| – | MiMi's trend term is concepts[0]: it **shows** the wrong concept but does not feed the search (symptom, not cause) | `trend_finder` |

## 3. Screens and behaviour

### 3.1 Idea form (top to bottom)
Idea box + word counter → expander **"Chat guide"** (closed; buttons "Complex prompt" = old example 1 text,
"Basic prompt" = old example 2 text) → row: **"Let's chat!"** (primary) · **"Search settings"** popover/expander
(years, minimum tier) · on the right "Import from Zotero" and **"Chat history"** → agent team strip (caption
"Your agent team" + the 4 avatars). The "Shortlist" strip at the bottom is removed (FB-101).

### 3.2 Chat history (FB-100), replaces "Check new" and the "pending review" picker
- Button "Chat history" (shown once at least one run exists) opens the right-side drawer.
- Date filter on top (`st.date_input` range, default: last 30 days).
- One row per run, newest first: **"Search of 05 Dec 2026 at 16:28 (spiritual tourism)"** (vi: "Lượt tìm ngày
  05 tháng 12 năm 2026 lúc 16:28 (spiritual tourism)"; zh-TW: "2026年12月05日 16:28 的搜尋（spiritual tourism）");
  Hân 05/12: the brackets hold 1–2 keywords of the run = the anchor of FB-97 (older runs without an anchor:
  the first 1–2 concepts, else the first words of the title). Under it: status chip (waiting for review /
  done), counts (shown, kept).
- Button **"Open history"** ("Tra cứu lịch sử") on a row: closes the drawer and shows that run's review table.
  A run still waiting for review resumes the normal review (Save → snowball / save as today). A finished run
  opens the same table read-only for the AI's choice but **Keep** still works: it adds the paper to the
  shortlist directly (`scout_store.save_kept`) and greys the row.
- Storage: nothing new. Every run's rows are already in the LangGraph checkpoint (`scout_checkpoints.db`,
  about 25 rows × 2 KB per run). If a checkpoint is missing, the row says "results not kept" and the button
  is disabled.
- The "new papers since" check (FB-66) leaves the Run row; it opens from a small "Check new" link at the bottom of the history drawer (changed during the build so the feature is not lost).

### 3.3 Chat dialog
Title "Chat with the Research EZ Scout Team" (FB-103). MiMi: OpenAlex year counts + Tavily only (FB-104).
The Tavily bubble lists the sources as clickable links that open in a new tab (FB-105).

### 3.3b Soap bubbles in the chat (FB-112, Hân 05/12)
Soap bubbles float up from the bottom of the chat area; sweeping the mouse over one pops it and shows "+1" with
a random emoji (+1 ❤, +1 🤣, +1 🎉 ...), no score kept. Layer behind the chat bubbles (z-index below the text,
so text is never hidden), at most 6 at a time, 28–56 px, 9–15 s to rise, 25–35 % opacity, thin outline;
off when the OS asks for reduced motion (`prefers-reduced-motion`). Built with `st.html(...,
unsafe_allow_javascript=True)` (parameter present in the installed Streamlit 1.67), drawn once per dialog
open outside the 0.8 s chat fragment so the animation does not restart on every tick. Not outsourced: small.

### 3.4 Review table (FB-106, FB-107, FB-109, FB-110)
- Table columns: Tier · Year · Title · Journal (no tick column, no score column; the score is in the popup).
  Kept rows are greyed (pandas Styler) and their title gets a "✓ " prefix (colour is never the only signal).
- Clicking a row opens a popup (`st.dialog`, large): title, authors, year, journal, tier badges, citations,
  score, DOI link, **Motivation** and **Research question** (drafts), the abstract, buttons **Keep** and **Close** side by side. Keep = keep + close the popup
  + grey the row. On a kept paper the button is "Remove from kept". No "(K)", no "Next paper".
- Under the table: expander **"Filter data"**: year range, classic (> 300 citations), recent, review,
  minimum tier, has abstract. The counter "Showing x of y" follows the filter. "Draft the next 15" stays.
- **Translate** (FB-108) in the popup next to Motivation / Research question: only when the UI language is
  Vietnamese or 繁體中文. One LLM call (`core.llm.ask_json`, same provider chain) translates both lines;
  the result is cached in a new table `scout_translations(item_id, lang, motivation, rq)`; a second click
  shows the original. The English text is the source.

### 3.4b Curiosity note removed (FB-111, Hân 05/12)
The field "What makes you curious about this RQ? (optional)" is removed from Screen 1. Kept papers are saved with an
empty note; the `curiosity` column stays in the database (older notes still show on Screens 2 and 3).

### 3.5 Help icon (FB-102)
The (?) is a light-green circle (the same colour as the step number dot) with a dark "?", centred on its
line on every screen (CSS in `style_v2.css`; checked in the browser at 100 % and 125 % zoom).

### 3.6 Found in Hân's screenshots (not a remark of hers)
The sticky page header (FB-94) covers the first heading under it ("CHỌN BÀI ĐỂ ĐỌC KỸ" is cut in half when
the review opens). Fix: scroll offset / top padding so the first section starts below the header.

## 4. Files

| File | Change |
|---|---|
| `core/scout_agent.py`, `core/scout_search.py`, new `core/scout_relevance.py` (if the external AI makes it) | FB-97 (external AI) |
| `core/scout_trends.py` | FB-104: `news_trend` no longer called (function kept, FROZEN note) |
| `core/scout_store.py` | `run_label` data (date parts), `scout_translations` table, `keep_from_history` |
| `ui/v2/page_scout.py` | form order, review table + popup + filter, history drawer, no shortlist strip |
| `ui/v2/scout_chat.py` | links in the Tavily bubble, chat title |
| `ui/v2/pending_ui.py` | "Check new" button / dialog replaced by "Chat history" |
| `ui/v2/i18n_scout.py` | all new / renamed strings in 3 languages |
| `ui/v2/style_v2.css` | help icon |
| `tests/test_scout_ux2.py` (NEW), existing Scout tests adjusted | |

## 5. Not in this batch
Library screen (next week); changes to Screens 2 and 3; new paid APIs; an LLM summary of the abstract
(the popup shows the abstract and the existing drafts).

## 6. Acceptance tests (locked after approval)

| # | Test | Kind |
|---|---|---|
| T1 | FB-97: with a fake LLM that answers like the failing run, every query sent to OpenAlex contains the anchor phrase or one of its synonyms; the basket pass uses an anchored query | pytest |
| T2 | FB-97: relevance re-rank: a fake result set of 20 TAM papers + 5 spiritual-tourism papers → the 5 on-topic papers rank in the top 5 | pytest |
| T3 | FB-97: the intake keeps the user's subject: the anchor of "du lịch tâm linh" fake plan is "spiritual tourism"; MiMi's trend term = the anchor | pytest |
| T4 | FB-97 real check (not in CI): the 6 ideas of `scout_runs` re-run with real APIs; ≥ 80 % of the top 25 mention the anchor or a synonym in title / abstract (report in `eval/results/`) | script |
| T5 | FB-98 / FB-99: AppTest: expander "Chat guide" holds 2 buttons with the new labels in 3 languages; "Let's chat!" and the settings come before the team strip; label "Search settings" | AppTest |
| T6 | FB-100: run label in 3 languages from a fixed timestamp, with 1–2 keywords in brackets (anchor, else concepts, else title words); date filter keeps only runs in range | pytest |
| T7 | FB-100: AppTest: "Chat history" opens the drawer, "Open history" on a done run shows its table; Keep adds to the shortlist | AppTest |
| T8 | FB-101: no shortlist strip on Screen 1 | AppTest |
| T9 | FB-103 / FB-104 / FB-105: chat title text; MiMi makes no GDELT call; the Tavily bubble holds `[title](url)` links | pytest |
| T10 | FB-106 / FB-107: no "(K)", "(N)", no Next button; label "Research question" in 3 languages | AppTest |
| T11 | FB-109 / FB-111: no curiosity field anywhere on Screen 1; table has no tick column; selecting a row opens the popup with Keep and Close; Keep closes it and the row is greyed / prefixed ✓ | AppTest |
| T12 | FB-110: filters (year, classic, recent, review, tier, abstract) on fake rows give the expected counts | pytest + AppTest |
| T13 | FB-108: translate with a fake LLM: vi → stored in `scout_translations`, en → no button, zh-TW → asks for Traditional Chinese; second click shows the original | pytest + AppTest |
| T14 | FB-102: CSS rule present (light-green fill, centred) | pytest (CSS text) + browser screenshot |
| T15 | All i18n keys in 3 languages; `test_feature_wiring.py` green; full suite green | pytest |
| T17 | FB-112: the chat dialog HTML holds the bubble layer (behind the text, reduced-motion rule, pop handler); browser check that a sweep pops a bubble and shows +1 | pytest + browser |
| T18 | Hân point 1: after Keep or Close the table key changes (selection cleared); changing a filter afterwards does not reopen the popup | AppTest |
| T19 | Hân point 2: pending run: Keep only ticks (nothing saved until Save / snowball resumes the graph); finished run from the history: Keep saves at once (no duplicate row), a paper already in the shortlist shows "Kept · remove", which soft-deletes it | AppTest |
| T20 | Hân point 3: the popup shows topic match + matched terms and a light warning when off-topic; rows from an older checkpoint without these fields open without error; `scout_runs.anchor` exists after `ensure_tables()` | AppTest |
| T21 | Hân point 4: a translation error (e.g. 429) shows a short note inside the popup; the popup stays open, nothing is cached | AppTest |
| T16 | Browser walk on a throw-away DB as a first-time PhD student, VI / EN / 繁體, screenshots in `exports/ux_2026-12-05_batch2/` | manual |

## 7. Open questions for Hân (defaults used if no answer)

**Answered 05/12:** Q1–Q5 all "yes"; Q5 with `PRIMARY KEY (item_id, lang)`, `item_id` = the OpenAlex id, so a translation is shared across runs. Four technical points added as T18–T21.

- Q1. "Check new" (new papers since a run) disappears from the screen. Default: yes, code kept.
- Q2. A finished run reopened from history: Keep adds the paper straight to the shortlist. Default: yes.
- Q3. Table columns: Tier · Year · Title · Journal (score moves to the popup). Default: yes.
- Q4. "Abstract summary" in the popup = the Motivation / Research question drafts + the full abstract
  (no extra AI summary). Default: yes.
- Q5. Translation cached in the database so a second open costs nothing. Default: yes.
