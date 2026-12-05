# Spec: pending features batch (2026-12-04)

Status: **implemented 2026-12-04** (approved by Hân the same day; 814 tests pass). Deadline of the demo: 2026-12-15.
Flow optimisation is out of scope (Hân, 2026-12-04).
**Amended 2026-12-05 (FB-92, design review):** the layout of sections 3-4 changed: PRISMA has a compact on-screen
version and an Expand dialog; Zotero import and "Check new" open right-side drawers from the Run Scout row ("Check
new" only once a saved search exists); Screen 3 shows Excel, Advisor packet, an "Other files" popover (.bib, Markdown)
and Meeting / Send to Zotero dialogs; the sidebar shows "You read x/N · AI read n" without the streak. Details in the
Handoff, section 2g.

## 1. Goal

Finish every open feature that is still in scope after the Scout pivot, so that each one is reachable in
the UI in three languages (VI / EN / zh-TW) and covered by an AppTest (definition of done, FB-73).
Items cut by an earlier decision stay cut and are listed in section 6 so nobody revives them by accident.

## 2. Inventory and recommended order (demo value first)

| # | Item | Screen | Size | Notes |
|---|---|---|---|---|
| 1 | **FB-71** PRISMA 2020 diagram from the Search & Screening Log | 3 + advisor packet | M | Unfreezes `core/screening.py` (diagram only). |
| 2 | **FB-64** Reading progress + streak in the sidebar | sidebar | S | "4/8 read · 3-day streak". |
| 3 | **FB-65** Obsidian / Markdown export (.zip, one note per paper) | 3, export row | S | YAML front matter, `[[wikilinks]]`, page-cited quotes. |
| 4 | **FB-67** Advisor meeting `.ics` file | 3, export row | S | RFC 5545; agenda = key papers + gap cards. |
| 5 | **FB-66** "New papers since my last search" check | 1 | M | OpenAlex `from_publication_date` (verified in the docs). |
| 6 | **FB-72** Import a Zotero collection into the shortlist (read-only) | 1 | M | Unfreezes `zotero_local_api`, `zotero_snapshot`, `zotero_models`, `zotero_dedup`. |
| 7 | **FB-68** Push kept papers + curiosity notes to Zotero (Web API v3) | 1 + Settings | M | Needs the user's Zotero key + user id; not testable without them. |
| 8 | **FB-47** SQLite WAL + busy timeout | core | XS | Background jobs write while the page reads. |
| 9 | **FB-48** Privacy notice in Settings | Settings | XS | "PDF text is sent to the AI provider you choose". |
| 10 | **FB-25** `CITATION.cff` | repo | XS | Title, author, version, AGPL-3.0. |
| 11 | **FB-63** Keyboard shortcuts | – | 0 | Already built (K / N, FB-77): only mark `done`. |

Optional, only if Hân wants it in this batch (see question Q2): **FB-69** `streamlit-pdf-viewer` single-page
mode as a toggle (new dependency; its API must be checked first).

## 3. Behaviour and screens

### 3.1 FB-71 PRISMA 2020 diagram
- New `core/scout_prisma.py`: `counts_from_log()` maps the Scout log to the `screening.prisma_counts()`
  shape, then `screening.prisma_svg(counts, labels)` draws it. Mapping:
  - Databases column (OpenAlex search): identified = `n_returned`; duplicates removed = `n_returned - n_unique`;
    removed by automation = `n_unique - n_shown` (tier filter + ranking cut-off); screened = `n_shown`;
    excluded = `n_shown - n_kept`; sought = kept items with origin `search`.
  - Other methods column (citation searching = snowball): identified = `n_snow_found`; removed by automation =
    `n_snow_found - n_snow_shown`; not sought = `n_snow_shown - n_snow_kept`; sought = kept items with origin
    `snowball`.
  - Both columns: not retrieved = kept without a PDF; assessed = with a PDF; included = read (reader fields
    saved); awaiting full text = PDF but not read yet.
  - Items added by hand or from Zotero count as "other methods" with source "Zotero" / "Manual".
- `screening.check_counts()` must return `[]` for the mapped counts; if not, the diagram is not drawn and a
  caption says the counts do not add up (no wrong diagram is shown).
- Screen 3: an expander "PRISMA 2020 flow diagram" under the PRISMA strip, with the SVG and a download
  button (.svg). The advisor packet embeds the same SVG. Labels in 3 languages (`prisma_*` keys).

### 3.2 FB-64 Reading progress + streak
- New table `read_log(item_id, status, day)` (one row per item per day per status), written by
  `scout_store.set_item(read_status=...)` when the status becomes Skimmed or Read.
- `scout_store.reading_progress()` → `{n_read, n_total, streak_days}`; streak = consecutive days up to
  today (or up to yesterday, so the streak does not drop before the user's first read of the day) with at
  least one Skimmed / Read mark.
- Sidebar line under the job line: "📖 4/8 read · 🔥 3-day streak"; streak part hidden when 0; whole line
  hidden when the shortlist is empty.

### 3.3 FB-65 Markdown / Obsidian export
- `framing.to_markdown_zip()` → bytes of a .zip: one `<citekey>.md` per shortlist paper (YAML front matter:
  title, authors, year, journal, doi, tier, status, key; sections Motivation / RQ / Hypotheses / Limitations /
  Future research with `> quote` + `(p.X, verified)`; the curiosity note), one `Gap cards.md` linking papers as
  `[[citekey]]`, one `Index.md`. File names made safe for Windows.
- Button "Markdown (Obsidian)" in the export row on Screen 3.

### 3.4 FB-67 Advisor meeting `.ics`
- `framing.to_ics(start, minutes, title, agenda_labels)` → RFC 5545 text: CRLF line ends, lines folded at
  75 octets, `UID`, `DTSTAMP` (UTC), `DTSTART` / `DTEND` as floating local time, `SUMMARY`, `DESCRIPTION`
  (key papers with their RQ, gap cards with RQ & scope), text escaped (`\\`, `;`, `,`, newline).
- Screen 3, export row: a popover "Advisor meeting (.ics)" with date, time, length (30/45/60/90 min) and a
  download button.

### 3.5 FB-66 New papers since the last search
- `scout_search.new_since(run, since_date)`: re-runs the saved queries of a finished run with the extra filter
  `from_publication_date:<date of that run>` (OpenAlex docs, "Filter works"), the same year / tier rules,
  and returns only hits whose id is not in `known_ids()` and not in that run's results. The docs warn that
  publication dates are set by publishers, so the caption says "published on or after", not "added since".
- Screen 1: an expander "New since my last search" with the run picker (topic + date), a button "Check now",
  the cost estimate (same as a search), and the hits in the same compact table with a Keep checkbox + Save.
  Runs as a background job (`bg_jobs`), like the Scout search.

### 3.6 FB-72 Zotero import into the shortlist (read-only)
- `core/scout_zotero.py`: source = Zotero local API (Zotero 7 running, "allow other applications" on) or,
  when that is off, a copy of `zotero.sqlite` (`zotero_snapshot`, never the live file). Lists collections;
  maps the items of one collection to shortlist rows (origin `zotero`, tier from `journal_tiers` by ISSN /
  journal name when known, else 0); `zotero_dedup` skips papers already on the shortlist (DOI, then title).
- Screen 1: expander "Import from Zotero" → status line (local API / snapshot / not found), collection picker,
  preview table (new / already there), button "Add N papers to my shortlist".
- `zotero_sync` (sync into the old relationship library) stays FROZEN: the old library was cut.

### 3.7 FB-68 Zotero push (Web API v3)
- Settings: Zotero user id + API key (password input, saved in `.env` like the other keys).
- `core/zotero_push.py`: `POST https://api.zotero.org/users/<id>/items` with header `Zotero-API-Key`, at most
  50 items per request (to verify in the docs during Plan), item type `journalArticle` with title, creators,
  date, publication, DOI, and a child note with the curiosity note and the reader's RQ (page-cited). Items
  already pushed (DOI recorded in `scout_prefs`) are skipped. Errors 403 / 429 become a plain message;
  `Backoff` / `Retry-After` honoured.
- Screen 1 (shortlist actions) or Screen 3 export row: button "Send to Zotero (N papers)" with a confirm
  step showing the count, since it writes to the user's online library.

### 3.8 Small items
- **FB-47:** `db.get_connection()` sets `PRAGMA journal_mode=WAL` (once) and `busy_timeout=5000`.
- **FB-48:** Settings caption above the API keys: PDF text of the pages you read is sent to the AI provider
  you choose; keys stay in `.env` on this computer.
- **FB-25:** `CITATION.cff` (cff-version 1.2.0, title "Research EZ Scout", author Hân, version 0.1.0,
  license AGPL-3.0-only, repository URL), checked with the CFF schema keys only (no network).

## 4. Files

New: `core/scout_prisma.py`, `core/scout_zotero.py`, `core/zotero_push.py`, `CITATION.cff`,
`tests/test_pending_batch.py`, this spec. Changed: `core/scout_store.py`, `core/framing.py`,
`core/scout_search.py`, `core/db.py`, `ui/v2/page_scout.py`, `ui/v2/page_litreview.py`, `ui/v2/page_settings.py`,
`ui/v2/common.py` (sidebar line), `ui/v2/i18n_scout.py`, `docs/feature_wiring.md` (5 rows removed),
`docs/feedback_backlog.md`, `Research_Gap_Copilot_Handoff.md`, `requirements.txt` only if FB-69 is taken.

## 5. Acceptance criteria and test list (locked after Hân's OK)

1. `counts_from_log()` on a fake log (search + snowball + manual) passes `screening.check_counts()`; the SVG
   contains the numbers; a broken log shows the "do not add up" caption, no SVG.
2. AppTest Screen 3 in 3 languages: the PRISMA expander renders; the advisor packet contains `<svg`.
3. `read_log`: marking Read on three consecutive days gives streak 3; a gap day resets it; nothing read today
   but yesterday keeps it; sidebar text appears in all 3 languages and hides for an empty shortlist.
4. Markdown zip: one .md per paper, YAML parses (`yaml.safe_load`), quotes carry `p.X`, gap card links
   `[[citekey]]` to existing notes, Windows-unsafe characters removed from file names.
5. `.ics`: every line ends with CRLF, no line over 75 octets, BEGIN/END pairs, escaped `,;`, DTSTART <
   DTEND; AppTest finds the download button in 3 languages.
6. `new_since()` with a fake OpenAlex session: the request carries `from_publication_date:<run date>`, known
   ids are dropped, the result keeps tier rules; AppTest: button runs the job (SYNC) and shows the table.
7. Zotero import with a fake local client and a fake snapshot: duplicates by DOI / title skipped, new rows
   saved with origin `zotero`; "not found" status when neither source exists; AppTest in 3 languages.
8. Zotero push with a fake HTTP session: header `Zotero-API-Key`, JSON array of `journalArticle` items with a
   child note, already pushed DOIs skipped, 403 → readable message event; AppTest: button hidden without a
   key, confirm step with a key.
9. WAL: a new DB reports `journal_mode = wal`; the whole suite still passes.
10. Settings shows the privacy caption in 3 languages.
11. `CITATION.cff` parses as YAML with the required keys.
12. `tests/test_feature_wiring.py` passes with the 5 rows removed from FROZEN (screening, zotero_local_api,
    zotero_snapshot, zotero_models, zotero_dedup).
13. Full suite green (`python -m pytest tests eval -q`); browser walk as a first-time PhD student with
    screenshots in `exports/` (local).

Not tested with real services unless Hân provides them: Zotero (desktop app and Web API key), the OpenAlex
"new since" call (costs the same as one search; run once in the walk if the key has budget).

## 6. Not in this batch

**Cut by decision (04/12 pivot, do not revive):** Audit & Harmonize, gap map / TCCM, Model Studio, the old
LangGraph gap agent and critic (Step 6b-3 run file), Gap Card pipeline v2 (`citation_gate`, `evidence_packer`,
`gap_card_schema`, `gap_prompts`, `gap_rubric`), effect classifiers (`effect_*`), the background extraction
queue (`queue_*`), `table_auditor`, `zotero_sync` (old library), FB-02 / FB-03 / FB-04 (classic Review and Map
screens), FB-34 / FB-35 (classic review and gap cards), FB-53 page-1 design pre-check (old extraction).

**Parked by decision:** FB-70 Elsevier API (terms forbid showing Scopus data), FB-88 libraries after Dec 15,
FB-52 any-provider keys (discuss at packaging), launch group FB-23, FB-24, FB-26 to FB-29 and FB-43 (after the
evaluation; FB-24 needs a Mac to test).

**Hân's own steps:** FB-87 `pip install pysbd`; FB-16 the 10 evaluation questions and answer key.
