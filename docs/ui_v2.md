# New interface: Home + 3 workspaces (APP_v2.py)

The classic `APP.py` (7 tabs) is **not changed**. `APP_v2.py` is a second entry point that you can
try side by side:

```powershell
cd C:\Users\hanhd\research-gap-copilot
.\.venv\Scripts\Activate.ps1
streamlit run APP_v2.py
```

It reads and writes the same `research_gap.db` through the existing `core/` functions. The classic
interface is one page of the new one ("Classic view"), so every tool stays reachable.

## Screens

| # | Screen (sidebar) | What it shows | What it does itself | What still opens the classic view |
|---|---|---|---|---|
| 0 | Home | 4 stage cards (loaded, extracted, reviewed, normalized), next best action, jobs panel, "needs attention" list; 3 start cards when the library is empty | picks the one next step from the data (`ui/v2/progress.next_action`) | upload, find papers, run the AI analysis |
| 1 | Library | segmented control: List & progress / Import PDF / Find papers; filter pills with counts, search, table with progress and warnings, detail panel | filters, detail of one paper, jump to its review | upload, edit/delete, keyword search, snowballing |
| 2 | Verify | 1 Review: paper picker + prev/next, relationship list (left), evidence card (right) with the original quote, X/Y/M in bold, verify status, "View PDF". 2 Normalize: constructs (left), their raw variables (right) | approve & next, not approved & next, approve all verified, confirm / reopen a construct's variables | editing cell values, AI construct suggestions, renaming / merging |
| 3 | Map & gaps | Gap map with the evidence card of the clicked cell, knowledge graph, deterministic gap candidates (core/gaps.py) with evidence chips and a chat anchor | all computed in Python, no LLM | gap chat, Gap Card writing, critic, research model |

**1-click evidence.** Every quote is a chip (`st.popover`, label `Kim_2024, p.12`) with the quote,
sign, role and verify status. "View PDF" opens an `st.dialog` with the PDF page rendered locally
by PyMuPDF (when `data/papers/<file>.pdf` or the original path exists) and the stored page text with
the quote marked. Page numbers are PDF page numbers.

**Sidebar counts.** Library = papers without PDF text + papers to analyze; Verify = relationships
not approved; Map & gaps = strong/medium gap candidates (cached until the database file changes).

## Wireframe items that are not built yet (shown as a note or disabled, never with made-up numbers)

- Background worker, queue and daily quota panel (Home, Library): there is no worker yet; the panel
  says where the analysis runs today. It is an `@st.fragment`, ready for `run_every` later.
- Zotero sync / import: disabled buttons "Coming soon".
- Missing-table-row audit, appendix PDFs, citekey conflicts: a note in the paper detail panel.
- Gap Card A/B/C rubric, OpenAlex novelty chips, gap chat on this screen: the chat column links to
  the classic chat. The sidebar Map & gaps count uses strong/medium candidates instead of A/B cards.
- Separate "gap output language" selector: needs the gap writer prompt to take a language.
- Editing sign / effect layer in the review card (`is_manual_override`): editing stays in the
  classic review table.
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
  confirming a construct is saved; switching language keeps the view and the paper; the classic
  APP.py still runs as a page and opens on the requested tab.

## Local follow-ups

1. Try `streamlit run APP_v2.py` on Windows (fonts, 1366 px width, PDF page images with real PDFs).
2. Done 02/12: `launcher.py` / `Research EZ v2.bat` start `APP_v2.py` (the old `Research EZ.bat` was removed).
3. Later: move the remaining classic-only tools into the screens one by one (analysis job, upload,
   AI normalization, gap chat), then retire `APP.py`.
