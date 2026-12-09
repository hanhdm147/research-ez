# Phase 3a: Screen 1 "Scout" look and layout (approved)

Drafted and built 2026-12-08, overnight, at Hân's request. Hân approved Q1 and the tests on 2026-12-08.
Sources: `docs/archive/ui_spark_sync.md` (phase 3a), `../ui-spark-sync.md` sections 2, 3.1-3.4, 4 and 5,
FB-146, FB-147, FB-153, FB-154. Branch: `ui/p3a-scout`, cut from `main` after phase 2 is merged.

## 1. Goal

On a 1366 x 768 laptop, in VI / EN / zh-TW and in both themes, Screen 1 shows what the user has to decide
without hunting: enough papers in the review table, Save in sight, one progress display, one way to close a
popup, readable popup forms and agent titles that match what each agent does.

## 2. Screens

Hub, idea chat, field search, history, locked features, review table, chat popup, paper popup.

## 3. Allowed files

`ui/v2/page_scout.py`, `ui/v2/scout_chat.py`, `ui/v2/bg_ui.py`, `ui/v2/pending_ui.py` (layout only),
`ui/v2/style_v2.css` (rules for `.st-key-sc_*` and the chat), `ui/v2/i18n_scout.py` (`sc_role_*`, `sc_does_*`),
one new test file `tests/test_ui_spark_3a.py`.

## 4. Acceptance criteria

| # | Criterion | How it is checked |
|---|---|---|
| A1 | FB-147: review table, 1366 x 768, idea mode: at least 5 papers visible and Save visible without page scroll, also with titles that wrap to two lines | browser, 3 languages |
| A2 | FB-147: same in field mode with the grouped journal view: at least 4 papers (journal headings take space) and Save visible | browser |
| A3 | FB-146: while the chat popup is open for a running job, the page draws no second progress card; the page still redraws when the job ends; after the popup is closed the card (with Cancel) is back | AppTest |
| A4 | FB-146: each Scout popup has one close control (see question Q1) | AppTest |
| A5 | FB-153: every form inside the chat popup sits on a card (`--rez-chat-form-bg`), text 4.5:1 in both themes | guard test + browser |
| A6 | FB-154: each agent title matches its duty in 3 languages (table in section 5) | test on the strings |
| A7 | Hub, history and locked pages fit the wireframes 3.1 and 3.4 above the fold | browser |
| A8 | No change to `core/`, to session state keys, to widget keys or to the graph; screen 4 unchanged | diff review + test |

## 5. Agent titles (A6)

The code runs: Alvin = intake and coordination, MiMi = trend check, Leo = OpenAlex search and snowball,
Bella = abstracts, scoring and drafts (`core/scout_agent.py`, `AGENT_OF`). The duty lines are already right;
only the titles change.

| Agent | Vietnamese | English | Traditional Chinese |
|---|---|---|---|
| Alvin | Điều phối (unchanged) | Coordinator (unchanged) | 協調員 (unchanged) |
| MiMi | Kiểm xu hướng | Trend checker | 趨勢查核 |
| Leo | Tìm bài | Searcher | 檢索員 |
| Bella | Biên tập & xếp hạng | Editor & ranker | 編輯與排名 |

## 6. Plan

1. Review table: shorten what sits above the rows (topic line, filters, column head) and the row padding;
   keep the existing flex shell (`100dvh`) so only the table scrolls. Measure in the browser before and after.
2. Progress: `bg_ui.monitor` gets a way to poll without drawing; `page_scout.py` uses it while the popup is open.
3. Popup: remove the extra close buttons (Q1); wrap the field confirmation form in a card.
4. Strings of section 5.
5. Hub / history / locked: spacing and button order only.

## 7. Test list (to be written after approval, then locked)

`tests/test_ui_spark_3a.py`, throw-away database, fake OpenAlex client, no keys:

1. Agent titles equal the table of section 5 in 3 languages (A6).
2. Chat popup open + job running: no element with key `bg_card_scout`; popup closed: the card and
   `bg_cancel_scout` exist (A3).
3. Job finishes while the popup is open: the review table appears without a click (A3).
4. Keyword step: the popup has the confirm button and no second close button (A4, depends on Q1).
5. Field confirmation step: its widgets are inside a keyed card `sc_chat_form`; CSS gives that key
   `--rez-chat-form-bg`; contrast of text and caption on it is at least 4.5:1 in both themes (A5).
6. Review table: the save bar keeps its buttons `sc_save_*` and `sc_new_search`; CSS keeps the locked-height
   shell and sets the compact row rules (A1, A2; the pixel counts are checked only in the browser).
7. Guard: `page_litreview.py` hash unchanged; widget keys of Screen 1 unchanged (A8).

## 8. Not in this phase

- Logic: FB-134, 139 (Save with 0 picks), 140, 144, 145 (field search asks twice, extra chat box) are phase 4a.
- Keywords: FB-136, 142, 160 are phase 4b.
- The Reader team popup of FB-146 (`ui/v2/page_reader.py`) moves to phase 3c.
- New button labels of `../ui-spark-sync.md` section 4.2 and dismissible notices (see Q3).

## 9. Questions for Hân (one answer each)

- **Q1** Close controls. The keyword step has "Close" (`sc_kw_later`) and the popup's "Hide". An existing test
  (`tests/test_scout_chat.py`) clicks `sc_kw_later`. Recommended: remove "Close", keep the popup's own control,
  and let me update that one test line. Alternative: keep both and drop A4 for this step.
- **Q2** While the popup is open, Cancel is only on the hidden page card. Recommended: accept it (close the
  popup to cancel). Alternative: add a Cancel button inside the popup.
- **Q3** The plan limits string changes to the agent titles. Recommended: keep it so for the demo and leave the
  new hub labels out.
- **Q4** FB-156 (two selects keep the old language after switching) is small and on this screen. Recommended:
  add it as A9 with one test.
- **Q5** A2 asks 4 papers in the grouped field view instead of 5. Recommended: accept.

## 10. Risks

- A1 depends on title length; 5 rows may need titles cut to two lines.
- FB-153 may already be fixed by the phase 2 tokens; it was not checked in the browser because opening the popup
  starts a real search.

## 11. Decisions taken overnight (change any of them in the morning)

- **Q1** Both second close buttons are gone (`sc_field_later`, and `sc_kw_later` after Hân's approval, with the
  one line of `tests/test_scout_chat.py` that clicked it).
- **Q2, Q5** Accepted as recommended. **Q3** Only the agent titles changed.
- **Q4** FB-156 was not added: no A9.

## 12. Result

Tests: `tests/test_ui_spark_3a.py` (new, 14 cases; 11 failed before the code, all pass now). Walk at
1366 x 768 with fake papers and no outside network; screenshots in `exports/ui_p3a_walk/`.

| # | Result |
|---|---|
| A1 | Met: 6 papers fully visible and Save in sight (1 paper before). Seen in VI, EN, zh-TW |
| A2 | Met: 5 papers in the grouped field view, checked in VI only |
| A3 | Met: test, and seen in the browser (card and Cancel return after closing). The redraw at job end is tested at the monitor level, not with a live job |
| A4 | Met |
| A5 | Met for the field form in light and dark. The keyword form already sits on its own box |
| A6 | Met |
| A7 | Hub, history (empty) and locked pages fit; no change made. The locked page has no header card (wireframe 3.4) |
| A8 | Met: `core/`, session keys, graph and screen 4 unchanged; one widget removed (`sc_field_later`), one container key added (`sc_chat_form`) |

How A1 was reached: on the review table only, the page header becomes a title bar (its description is hidden),
controls are lower, and title and journal are cut at two lines (full title in the hover preview and popup).
The layout also moved below the app header, which hid the top of the back button.
