# Zotero import and sync (upgrade 1)

Import a Zotero collection (metadata, DOI, Better BibTeX citekey, local PDF paths) into Research EZ
and keep it in sync without ever deleting reviewed work. Back-end only: the 📑 Manage Papers UI
(connection badge, collection picker, preview dialog, decision buttons) and the `ev_zotero_*`
strings are a local follow-up in `ui/classic_tools.py`.

## Files (all new)

| File | Role |
|---|---|
| `core/zotero_models.py` | `ZoteroItem` / `ZoteroAttachment` / `ZoteroCollection`, DOI + title normalization, `file://` URL → Windows path, primary/supplement PDF rules, citekey source |
| `core/zotero_local_api.py` | Reads a running Zotero: local API `http://127.0.0.1:23119/api/users/0/...` + Better BibTeX JSON-RPC. GET only (plus the read-only BBT lookup) |
| `core/zotero_snapshot.py` | Offline fallback when Zotero is closed: copies `zotero.sqlite` (+ `-wal`) and `better-bibtex.sqlite` to a temp folder and reads the copy |
| `core/zotero_dedup.py` | 3-tier duplicate check |
| `core/zotero_sync.py` | `queue_state.db` tables, `plan_sync` / `apply_sync` / `sync_collection`, citekey drift, multi-database rename, user actions |
| `tests/zotero_fixtures.py` | Fake Zotero: mock local API server on 127.0.0.1 + matching fake `zotero.sqlite`, generated at test time |
| `tests/test_zotero_sync.py`, `tests/test_zotero_contract.py` | 24 tests |

## Facts checked in the official documentation (2026-12-02)

* **Zotero local API** (<https://www.zotero.org/support/dev/web_api/v3/local_api>): base URL
  `http://localhost:23119/api/`, user ID `0`; must be enabled in **Settings → Advanced → "Allow other
  applications on this computer to communicate with Zotero"**, otherwise every request answers
  **403**. Same JSON as Web API v3, not paginated by default (`limit`/`start` work).
  `<prefix>/items/<key>/file/view/url` returns the attachment's `file://` URL as plain text. Read-only
  since Zotero 7; writes only in Zotero 10+ with a user-approved key (never used here).
* **Better BibTeX JSON-RPC** (<https://retorque.re/zotero-better-bibtex/exporting/json-rpc/>):
  `POST http://localhost:23119/better-bibtex/json-rpc`, JSON-RPC 2.0. Used: `api.ready()` (is BBT
  there?) and `item.citationkey(["[libraryID:]itemKey", ...])`. `item.attachments` is **not** used
  because its return value is undocumented; PDF paths come from the Zotero `file/view/url` endpoint.

**Not verified (no real Zotero in the cloud session):** whether GET answers carry
`Last-Modified-Version` (stored when present, never required); the exact local attachment JSON;
the internal `zotero.sqlite` / `better-bibtex.sqlite` table layout of Zotero 7/8 (the snapshot reader
uses the long-standing tables `items`, `itemData`, `itemAttachments`, `collections`, ... and BBT's
`citationkey` table; if BBT's table is missing, keys fall back to Extra / the app rule). Docs also say
that local library versions in Zotero 10+ have no relation to Web API versions, so versions are only
compared with earlier local syncs.

Changed from the plan after checking:
* the snapshot copy is opened normally + `PRAGMA query_only = ON`, **not** `mode=ro&immutable=1`:
  `immutable=1` makes SQLite ignore the `-wal` file, so the newest Zotero changes would be missed
  (test `test_snapshot_reads_uncheckpointed_wal`);
* a 403 does **not** silently fall back to the snapshot (Zotero is running, so its database may be
  mid-write): `zotero_source()` raises `ZoteroUnavailable("zotero_forbidden")`; the UI shows the 3-step
  guide and a button that calls it again with `snapshot_when_forbidden=True`.

## Storage

The main database schema is never changed (tested with `effect_store.schema_signature` before/after
every scenario). New papers are written only through the existing functions used by a manual
upload: copy to `data/papers/<citekey>.pdf` → `ingest_pdf` → `save_paper_meta(meta_source="zotero",
original_path=<Zotero PDF path>)`. Updates use `update_paper_info`; renames use `rename_paper`.

`queue_state.db` (next to the main database, WAL, `busy_timeout = 5000`, git-ignored as `*.db`):

* `zotero_sync_runs` — exactly the contract columns (run_id, zotero_library_id, zotero_collection_key,
  collection_name_snapshot, include_subcollections, connector_mode `LOCAL_API_BBT | LOCAL_API_NO_BBT |
  SQLITE_SHADOW_COPY`, since/new_library_version, status `RUNNING | COMPLETED | PARTIAL_WITH_CONFLICTS |
  FAILED`, counters, error_summary, started_at/finished_at).
* `zotero_sync_map` — the contract columns, `UNIQUE (zotero_library_id, zotero_item_key)`,
  `app_citekey UNIQUE`, `last_sync_run_id → zotero_sync_runs.run_id` (real FK). Two extra columns:
  `fuzzy_candidate_citekey`, `fuzzy_score` (what a FUZZY_PENDING_CONFIRM item would merge into).
* `citekey_renames` — write-ahead intent of a multi-database rename (`pending_rename_intent` of the
  contract), kept afterwards as rename history.

**Deferred (the background queue does not exist yet):** `paper_jobs`, `chunk_tasks` and the FK
`zotero_sync_map.job_id → paper_jobs.job_id` (`job_id` stays NULL); the EXTRACTING lifecycle stage;
the combined `paper_jobs.file_sha256` (function `combined_file_sha256()` is ready); the "extract only
the new appendix" run (`pending_supplements()` lists exactly the supplement files to send). The
lifecycle stage is read from the main DB: a paper is "extracted" when it has `extracted_at` or any
relationship row.

## Behaviour

* **Connection** (`zotero_source`): local API (`LOCAL_API_BBT` / `LOCAL_API_NO_BBT`), else the shadow
  copy (`SQLITE_SHADOW_COPY`). Status event codes: `zotero_ready_bbt`, `zotero_ready_no_bbt`,
  `zotero_forbidden`, `zotero_offline`, `zotero_no_data_dir`.
* **Collections**: `list_collections()` + `collection_tree()` for an indented 1-click picker;
  sub-collections included by default; membership is stored under the collection the user synced.
* **Items**: academic item types only (notes, attachments, web pages ... are skipped and counted).
* **Citekey** of a new paper: BBT key (JSON-RPC or `better-bibtex.sqlite`), else the native
  `citationKey` field, else `Citation Key:` in Extra, else the app rule `Surname_Year` (`_2`, `_3` on
  clashes, same as `core/paper_id.make_citekey`). `citekey_source`: BBT_PINNED (key written on the
  item or `pinned` in BBT's table) / BBT_DYNAMIC / ZOTERO_EXTRA / APP_GENERATED.
* **3-tier dedup**: TIER1_ZOTERO_KEY, TIER1_DOI → TIER2_PDF_HASH, TIER2_CITEKEY (not when both DOIs
  exist and differ) → TIER3_FUZZY (title ratio ≥ 0.92 + first-author surname + year), applied only with
  a user decision `merge | new | skip`. Duplicates inside the same Zotero run are caught too.
  Papers that existed before Zotero keep their Research EZ citekey (protects `eval/gold/` keys):
  `PINNED_LOCAL` when the keys differ; only empty metadata fields are filled.
* **PDFs** (contract 5B): only `application/pdf` files present on disk; supplement = file name /
  attachment title contains supplement, appendix, online/internet/web appendix, additional file,
  robustness, supporting information, or ends with `_si`/`_sm`, or tag `appendix`/`supplement`;
  primary = the only non-supplement; several → drop preprint/working paper/SSRN/arXiv/accepted
  manuscript; still several → newest file + `AMBIGUOUS_PRIMARY`; `swap_primary()` = 1-click swap
  (`MANUAL_USER_SWAP`, never auto-promoted again). Supplement JSON has the 7 contract keys.
* **Incremental sync** (non-destructive):

| Zotero change | Result |
|---|---|
| new item | imported, pages loaded, **no AI call** (ready to analyze) |
| no PDF yet | `NO_PDF_ATTACHED`, citekey reserved in the map, not in `papers` until a PDF appears |
| first PDF attached later | imported under the reserved citekey, flag `OK` |
| removed from the collection | key removed from `active_collection_keys_json`; empty → `UNLINKED_FROM_COLLECTION` (`ZOTERO_TRASHED` if in Zotero's trash). Nothing deleted |
| metadata / DOI edited | title, authors, year, journal, DOI updated (DOI skipped if another paper owns it) |
| primary PDF replaced, paper extracted | path + hash updated in the map, `PRIMARY_PDF_CHANGED` (sticky until `clear_pdf_flag`), old pages and results kept |
| primary PDF replaced, not extracted | re-ingested automatically |
| supplement added, paper extracted | `SUPPLEMENT_ADDED`, `extracted_flag = false`; body pages untouched |
| file missing on disk (deleted / OneDrive online-only / linked base dir not set) | `FILE_MISSING_ON_DISK`, no crash, earlier results kept |
| citekey changed, imported paper not extracted | renamed everywhere automatically (`SYNCED`) |
| citekey changed, paper extracted (or new key taken) | `DRIFT_NEEDS_DECISION` + `pending_zotero_citekey`; UI buttons `keep_local_citekey()` (→ `PINNED_LOCAL`) or `rename_citekey_everywhere()` |

* **Multi-database rename** (`rename_citekey_everywhere`): 1 pre-check + intent row → 2 main DB
  (`rename_paper`, one transaction: papers, pages, relationships with approvals, PDF copy) → 3 effect
  labels sidecar (`relation_effects` / `mediation_triads` citekey moved, then
  `effect_store.sync_from_db` recomputes `relation_fingerprint` by relation_id + row_no, keeping every
  `is_manual_override` and note) → 4 map row `SYNCED`, intent closed. `resume_open_renames()` finishes an
  interrupted rename (call it at app start). Step 5 (notes on old Gap Cards): there is no stored
  Gap Card history yet; `renamed_citekeys()` returns `{old: new}` for it.
* **Events for ui/classic_tools.py** (`on_status(code, params)`): `zotero_items_read(n, skipped)`,
  `zotero_item_planned(i, n)`, `zotero_item_applied(i, n)`, `zotero_sync_done(status, items_*)`.

## Completion criteria and results (fake data, Linux, Python 3.13)

| Criterion | Result |
|---|---|
| Zotero files never touched | SHA-256 **and** mtime of `zotero.sqlite`, `-wal`, `-shm`, `better-bibtex.sqlite` identical before/after (with an un-checkpointed WAL too); the client sends only GET + the BBT lookup |
| 100 items imported + dedup-checked < 5 s via local API | 0.9 s (`test_100_items_under_5_seconds`, includes copying + ingesting 100 small PDFs) |
| Dedup tier 1 & 2 = 100%, tier 3 ≥ 95% | 15-item collection + 4 preloaded papers: exactly 3 caught at the right tier (DOI, PDF hash, fuzzy), 12 new (11 imported + 1 metadata-only); 20 fuzzy pairs: 20/20 |
| 0 approved relationships deleted | sync delta test: +2 items, −1 item with approved rows, DOI edit, PDF swap → relationship and approval counts unchanged |
| One Zotero item in 2 collections = 1 paper | A (10) + B (6, 3 shared) → 13 map rows / 13 papers, 3 rows list both collections |
| Manual effect labels survive a rename | 2 manual overrides kept with new fingerprints, approvals kept |
| 0 body re-extraction when a supplement is added | body pages, `sha256`, `extracted_at` unchanged; only the new supplement listed as pending |
| Main DB schema unchanged | `schema_signature` identical in every scenario |

Full suite: `python -m pytest tests eval -q` → **219 passed** (195 before + 24 new).

## Local follow-up (needs ui/classic_tools.py, run on Windows)

1. 📑 Manage Papers: "Import from Zotero" box — status badge from `zotero_source`/`status()`, the
   403 guide (Settings → Advanced → "Allow other applications on this computer to communicate with
   Zotero") + "use the offline copy" button, collection picker from `collection_tree()`, preview of
   `plan_sync()` (new / linked by tier / fuzzy with merge-new-skip / no PDF / missing), then
   `apply_sync()`. Sidebar or settings: Zotero data folder (default `%USERPROFILE%\Zotero`) and the
   Linked Attachment Base Directory (Zotero Settings → Advanced → Files and Folders).
2. Decision buttons: keep / rename citekey, swap primary PDF, clear `PRIMARY_PDF_CHANGED` after a
   re-extract. Call `resume_open_renames()` at start-up.
3. `ev_zotero_*` strings in the 3 languages.
4. First real test: Zotero open with the setting on, one small collection; then Zotero closed (snapshot).
   Check the SHA-256 of the real `zotero.sqlite` before/after.

## Handoff entry (to add to section 7 / 1 when merged)

> **Zotero import (back-end, PR "Zotero import and non-destructive sync")**: new `core/zotero_*.py` +
> `queue_state.db` (`zotero_sync_runs`, `zotero_sync_map`, `citekey_renames`). Local API + BBT JSON-RPC,
> offline shadow-copy fallback, 3-tier dedup, incremental sync that never deletes, citekey drift policy,
> primary/supplement PDF rules. 24 tests with a mock Zotero. Untested with a real Zotero. UI pending (local).
