# The interface: one menu for the whole workflow (APP_v2.py)

`APP_v2.py` is the interface: every tool of the classic `APP.py` is inside its screens, so there is
no "Classic view" to switch to any more (unified-interface plan: `docs/archive/ui_unified_plan.md`).

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
streamlit run APP_v2.py
```

(or double-click `Research EZ v2.bat`). It reads and writes the same `research_gap.db` through the
existing `core/` functions. `APP.py` still runs on its own (`streamlit run APP.py`).

## Screens

| # | Screen (sidebar) | Views (segmented control) | Built in the new interface | Embedded from APP.py |
|---|---|---|---|---|
| 0 | Home | – | 4 stage cards, next best action (deep link to the screen and view), AI-jobs panel, "needs attention" list; 3 start cards when the library is empty | – |
| 1 | Library | List & progress · Import PDF · Find papers · AI analysis | filter pills with counts, search, table with progress and warnings, detail panel | upload + metadata + edit/delete (`ingest`), OpenAlex search and snowballing (`find`), AI extraction with live progress (`analyze`) |
| 2 | Review | One at a time · Full table | paper picker + prev/next, research model, relationship list, evidence card, approve & next, approve all verified | the editable review table (`review`) |
| 3 | Normalize | 1. Assign · 2. Merge & terms · 3. Families · Advanced table | progress checklist, quick explanation, orphan clean-up; AI suggestions (background), basket A quick confirm, basket B focus card, reopen; synonym pairs (merge A/B with direction, keep apart), dictionary; family cards | the old variable table, dictionary, families, Excel (`normalize`) |
| 4 | Map | Gap map · Graph · Explore | gap map with the evidence card of the clicked cell, knowledge graph | filters, tables, JSON export, "ask the agent about this cell" (`graph`) |
| 5 | Gaps | Gap candidates · Gap chat | deterministic gap candidates (core/gaps.py) with evidence chips, pin a gap | the gap-finding agent: Gap Cards, critic, approval, research model, Excel/Word (`chat`) |
| – | Settings (System group) | API & models · Preferences | language note, where the data is, how to start APP.py alone | API keys and models (`ui/api_settings.py`, shared with the classic sidebar) |

**How the embedding works.** `ui/classic_embed.py` runs `APP.py` with
`st.session_state["_classic_embed"]` set to one section code. APP.py then draws only that section
(`if _show("<section>"):`), without its language bar, title, sidebar or tab bar, in the language of
the new interface and with the keys and models saved in `.env`. Nothing is copied, so a fix in
APP.py shows up in both.

**AI jobs.** A job (thread + queue in `st.session_state["job"]`) is followed only on the view that
owns it: analysis → Library › AI analysis, construct suggestions and families → Normalize › 1. Assign /
3. Families, agent → Gaps › Gap chat. On every other screen the sidebar job monitor (`ui/v2/jobs.py`, a
fragment refreshed every 3 s) shows the job and its time; when the thread has finished, "Open" goes
to the owner, which saves the result and unlocks the buttons.

**Deep links.** `open_view(page, {view key: view})` and `open_tool(tool)` (`ui/v2/common.py`) open a
screen on the right view. A widget callback cannot switch pages, so it leaves
`st.session_state["_pending_nav"]`, which `APP_v2.py` applies before the page runs.

**1-click evidence.** Every quote is a chip (`st.popover`, label `Kim_2024, p.12`) with the quote,
sign, role and verify status. "View PDF" opens an `st.dialog` with the PDF page rendered locally
by PyMuPDF (when `data/papers/<file>.pdf` or the original path exists) and the stored page text with
the quote marked. Page numbers are PDF page numbers.

**"?" help.** `page_header(..., help_page=...)` puts a "?" popover next to every page title
(`help_page_<page>`), `section_title(title, help_key, key)` does the same for a section, and the main
buttons have `help=t("tip_...")`.

**Sidebar counts.** Library = papers without PDF text + papers to analyze; Review = relationships
not approved; Normalize = variables not confirmed; Gaps = strong/medium gap candidates (cached until
the database file changes).

## Wireframe items that are not built yet (shown as a note or disabled, never with made-up numbers)

- A queue of several AI jobs: one job runs at a time (the classic thread + queue); the OpenRouter
  quota is shown in Settings › API & models.
- Zotero sync / import: disabled buttons "Coming soon".
- Missing-table-row audit, appendix PDFs, citekey conflicts: a note in the paper detail panel.
- A shared filter bar for Gap map and Graph, and "send this empty cell to Gaps": the Explore view
  has the classic filters. The sidebar Gaps count uses strong/medium candidates instead of A/B cards.
- Separate "gap output language" selector: needs the gap writer prompt to take a language.
- Editing sign / effect layer inside the review card (`is_manual_override`): editing is in the
  Full table view.
- Sample papers on the empty Home: no bundled sample set; the start cards offer upload and search.

## Languages and the label budget

UI text lives in `ui/v2/i18n.py` as one dict per language, keyed with the same language names as
`APP.py`'s `LANGUAGES`, so a later merge is a plain `dict.update` (no YAML loader needed). The
interface switch is `[VI | EN | 繁體]`; quotes and variable names are never translated and carry the
label "Original text of the paper".

Visual width units (WU): Latin letter or digit 1.0, Vietnamese letter with marks 1.05, full-width
CJK 1.9, space or thin punctuation 0.5, emoji 2.0. Budgets (`LABEL_BUDGETS`):

| Slot | Budget |
|---|---|
| sidebar menu item | 20 |
| segmented-control option | 18 |
| main buttons | 24 |
| inline / secondary buttons | 16 |
| metric card title | 16 |
| table column title | 14 |
| badge (stage, verify status, sign, role, strength) | 14 |
| filter pill (count not included) | 15 |
| evidence chip | 18 (citekey cut with … after 16 characters) |
| empty-state title | 42 |

Fonts: Segoe UI, Microsoft JhengHei, Noto Sans TC (never the serif PMingLiU). Line height 1.5, and
1.65 when the interface is Traditional Chinese. No ALL CAPS.

## Tests (`tests/test_app_v2.py`, no API, temporary database)

- same keys and the same `{params}` in the 3 languages, no empty text, every key used in the code
  and every code from `core/evidence.py` / `core/gaps.py` has a text;
- no label over its WU budget; no hard-coded text given to a Streamlit call;
- AppTest of every screen and view on an empty and on a populated made-up database, in all 3
  languages, with no exception and no missing-text marker `⟦key⟧`;
- review decisions and "approve all verified" are saved; the evidence dialog shows the marked page;
  confirming a construct is saved; switching language keeps the view and the paper;
- every embedded APP.py section runs without its tab bar or language radio; the Home next step, a
  pending navigation request and the job monitor open the right screen and view; a finished job is
  saved by its owner view; Settings shows the API block.
- `tests/test_normalize_v2.py`: cascade delete and orphan clean-up (with backup), baskets, merge with
  polarity flip, keep apart in the side DB, focus card, merge dialog, family card, orphan button, an AI
  job that does not lock the cards, and the "?" help of every page in every language.

## Local follow-ups

1. Try `streamlit run APP_v2.py` on Windows (fonts, 1366 px width, PDF page images with real PDFs).
2. Done 02/12: `launcher.py` / `Research EZ v2.bat` start `APP_v2.py` (the old `Research EZ.bat` was removed).
3. Done 02/12: all classic tools are inside the screens (embedded sections); no Classic menu item.
4. Later: move each embedded section of APP.py into its own module (`render()`), then retire `APP.py`.
