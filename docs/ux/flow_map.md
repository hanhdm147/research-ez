# UX flow map: screens 1-3, Settings, sidebar

Derived from the code at commit cc43372 and checked in the running app on 2026-12-08. Screen 4
("Review & gaps") is not covered. Issue numbers (FB-xx) are in [../feedback_backlog.md](../feedback_backlog.md).

Result marks: **PASS** behaves as a user would expect, **FAIL** wrong or blocking, **WEAK** works but
confuses, **NOT RUN** not tried.

## 1. How it was tested

| Method | What it covered |
|---|---|
| Automatic crawl (Streamlit AppTest) | 417 cases: every distinct button, toggle and checkbox found once per screen x data state x language (VI, EN, zh-TW). 402 controls clicked, 15 disabled. Repeated rows of the same control family were clicked once. |
| Real browser (headless Edge, 1366 x 768) | Screenshots of each screen light / dark; field search, idea chat, running job, OpenAlex failure, open-access 403, Reader team, narrow window 1024 px; EN and zh-TW spot checks. |
| Code reading | State keys and conditions (appendix). |

Throw-away copy of the repository, fake OpenAlex client, synthetic PDFs, no API keys.

Crawl result: **no Python exception** in the 417 cases. The one crash (FB-138) needs a failed download,
which the crawl did not simulate; it was found in the browser.

**Not tested:** real OpenAlex / LLM / Tavily / Zotero calls, selecting text in the PDF (highlight and
translate), PDF upload and drag and drop, file downloads, opening folders, deleting projects or tables to
the end, hover previews, multi-step sequences beyond those listed, other browsers.

## 2. States

| Code | State |
|---|---|
| E | Empty library, no searches |
| S | Shortlist of 4 papers, 1 project, 2 PDFs, 1 synthesis table |
| H1 | Scout run waiting for query / criteria confirmation (popup) |
| H2 | Review table waiting for the user's picks |
| J | Background job running |
| X | API error / download refused |

## 3. Screen 1: Scout

Flow: hub -> Idea chat or Field search -> popup (HITL #1: confirm queries or criteria) -> job -> review
table (HITL #2) -> "Save n picks" -> Library.

Main state: `sc_thread` (current run), `sc_values` (graph snapshot), `sc_job`, `sc_chat` (popup open),
`sc_kept_<thread>_<round>` / `sc_disc_...` (ticks), history id.

| Action | Precondition | Reads -> writes | Outcome | State | Result |
|---|---|---|---|---|---|
| Hub cards (4) | none | -> page switch | Opens the sub-page | E, S | PASS |
| "Next step" on the hub | none | -> page switch | Goes to the Reader, skipping the Library | E, S | WEAK FB-137 |
| "Let's chat!" | idea of 3+ words | `sc_idea` -> `sc_thread`, `sc_job`, `sc_chat` | Starts a run, opens popup | E | PASS (short idea: warning) |
| "Let's chat!" without AI key | idea is a sentence | as above | 0 or 1 weak query suggested | H1 | FAIL FB-142 |
| Confirm queries | 1-5 queries | `sc_query_*` -> `sc_job` | Searches OpenAlex | H1 | FAIL when disabled (invisible label) FB-141; WEAK FB-136 |
| Field "Review criteria" | none (empty criteria allowed) | form -> new run | Popup repeats the same form | E | WEAK FB-145 |
| Field chat box | text | -> new run | Second way to start, below the fold | E | WEAK FB-145 |
| Read the popup form in dark theme | popup open | - | Field labels invisible on the light-blue background | H1 | FAIL FB-153 |
| Close popup ("Hide" / Esc) | popup open | pops `sc_chat` | Banner with "Pick keywords" and "New search" | H1 | PASS (wording FB-145) |
| Watch a running search | job | `sc_job` | Popup and progress card; raw key in the card | J | WEAK FB-143, FB-146 |
| OpenAlex fails | job | -> `sc_thread` popped | Popup silent; raw error behind it; form reset | X | FAIL FB-144 |
| Open a paper title | table | -> popup key | Paper popup with keep / discard | H2 | PASS |
| Filters, group by journal | table | `sc_f_*` | Table filtered; "no match" message when empty | H2 | PASS |
| Save picks, nothing ticked | table | `sc_kept_*` -> run closed | "Saved 0 papers", table gone | H2 | FAIL FB-139 |
| New search | table | pops `sc_thread`, `sc_values` | Ticks discarded without a question | H2 | WEAK |
| Open the other search page | table of the other mode | `_render_run` pops `sc_thread`, `sc_job` | Table silently dropped | H2, J | FAIL FB-140 |
| History "open" | saved run | -> `sc_thread` / history id | Reopens table | S | PASS (empty state only in the crawl) |
| Locked features / Settings links | none | page switch | Opens Settings | E | PASS |

## 4. Screen 2: Library

Flow: dashboard (KPI tiles, Inbox, project cards) -> project view (filters, paper rows) -> paper dialog
(note, status, PDF) -> "Read in screen 3".

Main state: `ls_scope` (project / inbox), selected rows, open paper id, citation-map run.

| Action | Precondition | Outcome | State | Result |
|---|---|---|---|---|
| Create project, empty name | none | Warning "enter a name" | E, S | PASS |
| KPI tiles with value 0 | no project | "Choose a project" message | E | WEAK |
| "Organize now" | papers in Inbox | Opens the Inbox | S | PASS |
| Open project | project exists | Project view | S | PASS (filter labels cut FB-152) |
| "Read N ready papers" with N = 0 | nothing ticked | Disabled; unreadable (light) / looks enabled (dark) | S | FAIL FB-141 |
| "Get PDF / Note" | paper without PDF | Paper dialog | S | PASS |
| Download open-access copy, refused | `oa_pdf_url` set | Traceback in the dialog | X | **FAIL FB-138** |
| Save note without change | dialog | No visible change in the crawl | S | NOT RUN (toast not captured) |
| Rename / open folder | project | No visible change in the crawl | S | NOT RUN |
| Delete paper / project, bulk actions, citation expansion | ticks / key | not executed | - | NOT RUN |

## 5. Screen 3: Reader

Flow: project -> paper -> manual reading (PDF with column pills) or REZC Team (HITL per cell) ->
synthesis table -> export.

Main state: `rd_library_project`, `rd_current` / `rd_pick`, `rm_active_table_*`, `rd_pg_<paper>`,
`rm_read_mode`, `rm_top_tab`, `last_handled_pdf_event_id`.

| Action | Precondition | Outcome | State | Result |
|---|---|---|---|---|
| Open without project | none | Empty state with button to the Library | E | PASS |
| Paper / table / status / key / mode pickers | S | Update at once | S | PASS (too many FB-135) |
| Previous / next page | PDF | Works from the top toolbar only | S | FAIL FB-135 |
| Highlight / translate without selection | PDF | Disabled | S | PASS |
| Highlight / translate with selection | text selected | - | - | NOT RUN |
| Column pill "Save" unchanged | table | No visible change | S | NOT RUN (toast not captured) |
| "Chat with REZC Team" without AI key | table | Fallback draft marked verified | X | FAIL FB-148 |
| Close team dialog | dialog | Back to manual reading | S | PASS (two close buttons FB-146) |
| Synthesis table tab | table | Grid, export buttons | S | WEAK FB-149 |
| Window 1024 px | S | Header and toolbar wrap to more rows | S | WEAK FB-135 |

## 6. Settings and sidebar

| Action | Precondition | Outcome | Result |
|---|---|---|---|
| Save / check an empty key | none | "Invalid key" | WEAK FB-151 |
| Remove key | no key | Disabled | PASS |
| Save Zotero empty | none | Clear error | PASS |
| Language VI / EN / zh-TW | any | Screen redraws; some Streamlit defaults stay English | WEAK FB-150 |
| Sidebar links, collapse Scout group | any | Switches page | PASS |

## 7. Dead ends and traps

| Pattern | Where |
|---|---|
| Notice with no way to dismiss or recover | FB-138, FB-144, FB-134 (not reproduced) |
| Action allowed without the required selection | FB-139, FB-151 |
| Work lost without a question | FB-139, FB-140, "New search" |
| Control far from where it is needed | FB-135 (page buttons), FB-147 (Save bar) |
| Duplicate controls | FB-145, FB-146 |
| Control that cannot be seen | FB-141, FB-153 |

## 8. AppTest scenarios to add (when the fixes are built)

1. Failed open-access download shows a warning and no exception (FB-138).
2. "Save picks" is disabled with zero ticks (FB-139).
3. Field table survives a visit to Idea chat and back, and the reverse (FB-140).
4. No second search can start while a job runs (FB-140).
5. Every graph node has progress text in three languages (FB-143).
6. OpenAlex failure keeps the criteria and shows a translated message (FB-144).
7. A sentence idea without an AI key yields at least two editable queries (FB-142).
8. Two keywords picked in the chat also produce a query for each keyword alone, or the user is told
   they are combined (FB-136; the rule needs Hân's decision).
9. The no-key fallback never marks a cell as verified (FB-148).

## Appendix: widget and state inventory (generated from the code)

Generated with a small AST script on 2026-12-08 (commit cc43372). Keys are shown as the code writes them.

### `ui/v2/page_scout.py`

| function (line) | widgets: kind `key` | session_state read | written | notices |
|---|---|---|---|---|
| `_start_job` (200) |  |  | `'sc_values'`<br>`JOB_KEY` |  |
| `_start_drafts` (237) |  |  | `DRAFT_JOB_KEY` |  |
| `_kept` (257) |  | `f'sc_kept_{thread_id}_{rnd}'` | `f'sc_kept_{thread_id}_{rnd}'` |  |
| `_discarded` (261) |  | `f'sc_disc_{thread_id}_{rnd}'` | `f'sc_disc_{thread_id}_{rnd}'` |  |
| `_close_pop` (267) |  |  | `'sc_pop_abstract_job'`<br>`'sc_pop_abstract_key'`<br>`POP_KEY` |  |
| `_open_pop` (275) |  |  | `POP_KEY` |  |
| `_reset_filters` (328) |  |  | `_fkey(thread_id, rnd, n)` |  |
| `_tier_pick` (333) |  |  | `key` |  |
| `_tier_picker` (337) | button `f'tierpk_{name}_btn{n}'` | `key` | `key` |  |
| `_filter_box` (355) | popover `f'sc_filter_pop_{thread_id}_{rnd}'`<br>checkbox `_fkey(thread_id, rnd, 'seminal')`<br>checkbox `_fkey(thread_id, rnd, 'recent')`<br>checkbox `_fkey(thread_id, rnd, 'review')`<br>checkbox `_fkey(thread_id, rnd, 'abstract')`<br>button `f'sc_f_reset_{thread_id}_{rnd}'`<br>slider `_fkey(thread_id, rnd, 'years')`<br>checkbox `_fkey(thread_id, rnd, 'on_topic')` |  |  |  |
| `_field_toolbar` (376) | selectbox `key('field')`<br>selectbox `key('journal')`<br>selectbox `key('exact_tier')`<br>toggle `key('group')`<br>checkbox `key(name)` |  |  |  |
| `_rows_table` (539) | button `f'sc_open_{_safe_id(iid)}'` |  |  |  |
| `_keep_click` (559) |  |  |  | toast(t('sc_hist_removed', title=(row.get('title') or '')<br>toast(t('sc_hist_added', title=(row.get('title') or '')[) |
| `_discard_click` (580) |  |  |  | toast(t('sc_hist_discarded' if on else 'sc_hist_restored) |
| `_translate_controls` (604) | button `f'sc_tr_off_{iid}'`<br>button `f'sc_tr_{iid}'` | `err_key`<br>`on_key` | `err_key`<br>`on_key` |  |
| `_draft_motivation` (656) | button `f'sc_draft_one_{iid}'` disabled-if |  |  | warning(t('llm_err_' + llm_errors.classify_error(exc))) |
| `_prepare_popup` (682) |  | `'sc_popup_motivations'` | `'sc_popup_motivations'` |  |
| `_pop_body` (718) | button `'sc_pop_close'`<br>button `'sc_pop_restore'`<br>button `'sc_pop_keep'`<br>link_button `f'sc_pop_doi_{iid}'`<br>button `'sc_pop_discard'`<br>button `'sc_pop_locked'` |  |  | warning(t('sc_off_topic_note')) |
| `_popup` (796) |  | `'sc_pop_abstract_job'`<br>`'sc_pop_abstract_key'`<br>`CHAT_KEY`<br>`POP_KEY`<br>`pending_ui.DIALOG_KEY` | `'sc_pop_abstract_job'`<br>`'sc_pop_abstract_key'` |  |
| `_on_map_pick` (867) |  | `chart_key` | `POP_KEY`<br>`more_key`<br>`note_key`<br>`sel_key` |  |
| `_citation_map` (889) | expander `f'sc_map_exp_{thread_id}'` | `note_key` |  |  |
| `_review_topic` (931) | button `'sc_chat_replay'` |  |  |  |
| `_review` (946) | button `f'sc_save_{thread_id}_{rnd}'`<br>button `'sc_new_search'`<br>expander `f'sc_queries_{thread_id}_{rnd}'`<br>toggle `more_key` | `'sc_popup_motivations'`<br>`DRAFT_JOB_KEY` | `DRAFT_JOB_KEY` | info(t('sc_hist_view', name=pending_ui.history_name(run)<br>info(t('sc_nothing_shown'))<br>info(t('sc_from_cache'))<br>info(t('sc_f_empty')) |
| `_done` (1068) | button `'sc_go_reader'` |  |  | success(t('sc_done', kept=(run.get('n_kept') or 0) + (run.) |
| `_close_chat` (1082) |  |  | `CHAT_KEY` |  |
| `_open_chat` (1086) |  |  | `CHAT_KEY` |  |
| `_chat_state` (1090) |  | `'sc_values'`<br>`THREAD_KEY` | `'sc_values'` |  |
| `_keyword_picker` (1122) | button `'sc_field_confirm'`<br>button `'sc_field_later'`<br>text_area `f'sc_query_custom_{thread_id}'`<br>button `'sc_kw_confirm'` disabled-if<br>button `'sc_kw_later'`<br>text_input `f'sc_acronym_{thread_id}_{acronym}'`<br>checkbox `f'sc_query_{thread_id}_{i}'` | `'sc_values'`<br>`JOB_KEY` | `CHAT_KEY` | warning(t('sc_kw_too_many', n=len(combined), max=ss.MAX_QU) |
| `_chat_body` (1166) | button `'sc_chat_see'` | `CHAT_KEY`<br>`THREAD_KEY` | `CHAT_KEY` |  |
| `_chat_dialog` (1221) |  | `CHAT_KEY` |  |  |
| `_fill_example` (1232) |  |  | `'sc_idea'` |  |
| `_launch` (1236) |  | `JOB_KEY` | `'sc_values'`<br>`HIST_KEY`<br>`THREAD_KEY` |  |
| `_form` (1248) | text_area `'sc_idea'`<br>button `'sc_run'`<br>button `f'sc_example_{i}'`<br>popover `'sc_options_pop'`<br>slider `'sc_years'` | `'sc_idea'`<br>`'sc_min_tier'`<br>`'sc_years'` |  | warning(t('sc_idea_too_short', min=sa.IDEA_MIN_WORDS))<br>warning(t('sc_idea_too_long', max=sa.IDEA_MAX_CHARS)) |
| `open_history` (1288) |  |  | `'sc_pop_abstract_job'`<br>`'sc_pop_abstract_key'`<br>`'sc_values'`<br>`CHAT_KEY`<br>`HIST_KEY`<br>`POP_KEY`<br>`THREAD_KEY` |  |
| `_new_search` (1312) |  |  | `k` |  |
| `_follow_job` (1317) |  | `DRAFT_JOB_KEY`<br>`JOB_KEY`<br>`THREAD_KEY` | `'sc_values'`<br>`DRAFT_JOB_KEY`<br>`JOB_KEY`<br>`THREAD_KEY` |  |
| `render_idea` (1349) | button `'sc_local_notice_open'` |  |  |  |
| `_render_run` (1362) | button `'sc_edit_queries'`<br>button `'sc_new_search2'`<br>button `'sc_kw_reopen'`<br>button `'sc_new_search_kw'`<br>button `'sc_hist_back'` | `'sc_values'`<br>`HIST_KEY`<br>`THREAD_KEY` | `'sc_values'`<br>`JOB_KEY`<br>`THREAD_KEY` | info(t('sc_query_no_matches'))<br>info(t('sc_kw_banner'))<br>info(t('pf_hist_missing')) |
| `_hub_back` (1427) | button `f'sc_hub_back_{view}'` |  |  |  |
| `render` (1438) | button `'sc_hub_limit_link'`<br>button `f'sc_hub_open_{route}'` |  |  |  |
| `_field_inputs` (1481) | multiselect `f'{key}_fields'`<br>text_input `f'{key}_journal'`<br>selectbox `f'{key}_mode'`<br>selectbox `f'{key}_tier'`<br>slider `f'{key}_years_{scan_mode}'`<br>text_input `f'{key}_keywords'` |  |  |  |
| `_field_form` (1505) | chat_input `'sc_field_chat'`<br>button `'sc_field_review'` | `JOB_KEY` | `THREAD_KEY` |  |
| `render_locked` (1523) | button `f'sc_locked_settings_{name}'` |  |  |  |

### `ui/v2/page_scout_library.py`

| function (line) | widgets: kind `key` | session_state read | written | notices |
|---|---|---|---|---|
| `_action` (40) |  |  | `'ls_notice'` | warning(_error(exc)) |
| `_project_form` (51) | popover `f'ls_project_new{suffix}'`<br>text_input `f'ls_project_name_new{suffix}'` |  |  |  |
| `_header` (61) | popover `'ls_dashboard_help'` |  |  |  |
| `_quick_filter` (73) |  |  | `'ls_pdf'`<br>`'ls_quick'`<br>`'ls_scope'`<br>`'ls_tabs'`<br>`ls_key_only` |  |
| `_clear_quick_marker` (85) |  |  | `'ls_quick'` |  |
| `_kpis` (98) | button `f'ls_kpi_{code}'` | `'ls_quick'` |  |  |
| `_set_scope` (111) |  |  | `'ls_scope'`<br>`'ls_tabs'`<br>`f'ls_sb_project_{scope}'` |  |
| `_delete_project` (120) |  | `'ls_scope'` |  |  |
| `_project_actions` (126) | popover `f'ls_project_actions_{pid}'`<br>button `f'ls_open_folder_{pid}'`<br>button `f'ls_confirm_project_{pid}'`<br>text_input `f'ls_project_name_{pid}'` |  |  |  |
| `_dashboard` (142) | button `'ls_classify_now'`<br>button `f'ls_open_project_{pid}'` |  |  |  |
| `_workspace_nav` (169) | button `'ls_back_projects'` |  |  |  |
| `_filters` (180) | text_input `'ls_search'`<br>checkbox `'ls_key_only'`<br>selectbox `key` |  |  |  |
| `_check_rows` (209) |  |  | `f'ls_pick_{paper_id}'` |  |
| `_assign` (214) |  |  | `'ls_assigned_ids'` |  |
| `_select_all` (220) |  | `'ls_select_all'` |  |  |
| `_prepare_snowball` (224) |  |  | `'ls_snowball_request'` |  |
| `_bulk_bar` (228) | selectbox `'ls_destination'` disabled-if<br>button `'ls_assign'` disabled-if<br>button `'ls_clear_selection'`<br>button `'ls_sb_transfer'` disabled-if | `'ls_destination'` | `'ls_destination'` |  |
| `_open_reader` (250) |  |  | `'rd_current'`<br>`'rd_library_project'` |  |
| `_open_paper` (257) |  |  | `'ls_detail_id'` |  |
| `_close_paper` (261) |  |  | `'ls_detail_id'`<br>`'ls_dialog_notice'` |  |
| `_paper_row` (283) | checkbox `f'ls_pick_{paper_id}'`<br>button `f'ls_star_{paper_id}'`<br>button `f'ls_title_{paper_id}'`<br>popover `f'ls_delete_{paper_id}'`<br>button `f'ls_confirm_paper_{paper_id}'`<br>button `f'ls_reader_{paper_id}'`<br>button `f'ls_details_{paper_id}'`<br>button `f'ls_details_{paper_id}'` |  |  |  |
| `_dialog_pdf` (325) | file_uploader `f"ls_file_{iid}_{paper['pdf_sha256'] or 'new'`<br>button `f'ls_open_pdf_{iid}'`<br>button `f'ls_dialog_reader_{iid}'`<br>button `f'ls_fetch_oa_{iid}'` disabled-if | `upload_key` | `upload_key` | info(t('ls_pdf_needs_project'))<br>warning(t('rd_blocked')) |
| `_paper_dialog` (361) | selectbox `f'ls_edit_project_{iid}'`<br>toggle `f'ls_edit_star_{iid}'`<br>segmented_control `f'ls_edit_status_{iid}'`<br>text_area `f'ls_edit_note_{iid}'`<br>button `f'ls_fallback_snowball_{iid}'` |  | `'ls_dialog_notice'` | success(notice)<br>warning(_error(exc)) |
| `_citation_map` (430) |  | `'ls_sb_chart_version'`<br>`'ls_sb_map_preset'` |  |  |
| `_close_snowball_paper` (514) |  |  | `'ls_sb_detail'` |  |
| `_save_citation` (518) |  |  | `'ls_notice'`<br>`'ls_sb_error'` |  |
| `_citation_actions` (538) | button `f'ls_sb_save_{key}'` disabled-if<br>button `f'ls_sb_discard_{key}'` disabled-if |  |  |  |
| `_snowball_paper_dialog` (563) | button `'ls_sb_discard'` disabled-if<br>button `'ls_sb_close'`<br>button `'ls_sb_unkeep'`<br>link_button `'ls_sb_doi'`<br>link_button `'ls_sb_oa_link'`<br>button `'ls_sb_save'` disabled-if |  | `'ls_sb_error'` | warning(st.session_state.pop('ls_sb_error'))<br>warning(_error(exc)) |
| `_clear_map_selection` (615) |  | `'ls_sb_chart_version'` | `'ls_sb_chart_version'`<br>`'ls_sb_map_preset'` |  |
| `_pick_map_paper` (620) |  |  | `'ls_sb_map_preset'` |  |
| `_selected_citation` (634) | button `'ls_sb_map_details'`<br>button `'ls_sb_map_close'`<br>link_button `'ls_sb_map_doi'` |  | `'ls_sb_detail'` |  |
| `_map_overview` (651) | button `f'ls_map_pick_{index}'` |  |  |  |
| `_set_snowball_page` (667) |  |  | `'ls_sb_page'` |  |
| `_snowball_results` (671) | checkbox `'ls_sb_oa_only'`<br>checkbox `'ls_sb_overlap_only'`<br>checkbox `'ls_sb_recent_only'`<br>checkbox `'ls_sb_hide_saved'`<br>selectbox `'ls_sb_order'`<br>toggle `'ls_map_toggle'`<br>button `'ls_sb_prev'` disabled-if<br>button `'ls_sb_next'` disabled-if<br>button `f'ls_sb_open_{row_id}'` | `'ls_detail_id'`<br>`'ls_sb_detail'`<br>`'ls_sb_discarded_projects'`<br>`'ls_sb_page'`<br>`'ls_sb_page_filters'` | `'ls_sb_detail'`<br>`'ls_sb_discarded_projects'`<br>`'ls_sb_error'`<br>`'ls_sb_page_filters'` | warning(error) |
| `_sync_seed_options` (781) |  | `picker_key` | `seed_key` |  |
| `_snowball_tab` (785) | multiselect `picker_key`<br>selectbox `'ls_sb_mode'`<br>button `'ls_sb_run'` disabled-if<br>selectbox `target_key`<br>popover `'ls_sb_help'` | `'ls_sb_inbox_seed'`<br>`'ls_snowball_cache'`<br>`seed_key`<br>`target_key` | `'ls_snowball_cache'`<br>`target_key` | warning(t('ls_sb_skipped', names=' · '.join(run['skipped'])<br>info(t('ls_sb_empty_project' if target else 'ls_sb_inbo)<br>warning(t('ls_sb_no_key' if error == 'no_key' else 'ls_sb_) |
| `render` (859) | tabs `'ls_tabs'` | `'ls_detail_id'`<br>`'ls_order'`<br>`'ls_quick'`<br>`'ls_rendered_locale'`<br>`'ls_scope'`<br>`'ls_tabs'`<br>`key` | `'ls_notice'`<br>`'ls_order'`<br>`'ls_rank'`<br>`'ls_rendered_locale'`<br>`'ls_sb_inbox_seed'`<br>`'ls_scope'`<br>`'ls_snowball_request'`<br>`'ls_tabs'`<br>`f'ls_sb_project_{scope}'`<br>`f'ls_sb_seeds_{scope}'`<br>`key` | toast(notice) |
| `_documents` (914) | button `'ls_read_ready'` disabled-if<br>checkbox `'ls_select_all'` | `'ls_quick'`<br>`f'ls_pick_{pid}'` | `'ls_assigned_ids'`<br>`'ls_select_all'` |  |

### `ui/v2/page_reader.py`

| function (line) | widgets: kind `key` | session_state read | written | notices |
|---|---|---|---|---|
| `pdf_browser_links` (185) | link_button `f"rd_pdf_browser_{item['item_id']}"`<br>link_button `f"rd_pdf_proxy_{item['item_id']}"` |  |  |  |
| `links_row` (201) | link_button `f'rd_scholar_btn_{key}'`<br>link_button `f'rd_doi_btn_{key}'`<br>link_button `f'rd_proxy_btn_{key}'` |  |  |  |
| `_goto_page` (226) |  |  | `_pg_key(item_id)` |  |
| `_step_page` (231) |  | `_pg_key(item_id)` | `_pg_key(item_id)` |  |
| `_viewer` (243) | button `f'rd_prev_{iid}'`<br>number_input `pk`<br>button `f'rd_next_{iid}'`<br>segmented_control `zk`<br>text_input `f'rd_search_{iid}'`<br>button `f"rd_hit_{iid}_{h['page']}"` | `pk`<br>`zk` | `pk`<br>`zk` | info(t('ev_no_pdf_file')) |
| `_sync_active_table` (374) |  | `_active_table_key(project_id)` | `_active_table_key(project_id)` |  |
| `_open_library_for_project` (386) |  |  | `'ls_scope'` |  |
| `_init_builder_state` (400) |  |  | `f'rm_b_ccolor_{pid}_{idx}'`<br>`f'rm_b_chint_{pid}_{idx}'`<br>`f'rm_b_cid_{pid}_{idx}'`<br>`f'rm_b_cname_{pid}_{idx}'`<br>`f'rm_b_mode_{pid}'`<br>`f'rm_b_n_{pid}'`<br>`f'rm_b_name_{pid}'`<br>`f'rm_b_table_id_{pid}'`<br>`f'rm_builder_err_{pid}'`<br>`f'rm_builder_open_{pid}'` |  |
| `_apply_mode_preset_on_change` (449) |  | `f'rm_b_mode_{pid}'` | `f'rm_b_ccolor_{pid}_{idx}'`<br>`f'rm_b_chint_{pid}_{idx}'`<br>`f'rm_b_cname_{pid}_{idx}'`<br>`f'rm_b_n_{pid}'` |  |
| `_render_matrix_builder` (459) | button `f'rm_b_cancel_top_{pid}'`<br>text_input `f'rm_b_name_{pid}'`<br>selectbox `f'rm_b_mode_{pid}'`<br>number_input `f'rm_b_n_{pid}'`<br>button `f'rm_b_save_{pid}'`<br>button `f'rm_b_cancel_{pid}'`<br>text_input `f'rm_b_cname_{pid}_{idx}'`<br>text_input `f'rm_b_chint_{pid}_{idx}'` | `f'rm_b_ccolor_{pid}_{idx}'`<br>`f'rm_b_chint_{pid}_{idx}'`<br>`f'rm_b_cid_{pid}_{idx}'`<br>`f'rm_b_cname_{pid}_{idx}'`<br>`f'rm_b_mode_{pid}'`<br>`f'rm_b_n_{pid}'`<br>`f'rm_b_name_{pid}'`<br>`f'rm_b_table_id_{pid}'`<br>`f'rm_builder_err_{pid}'`<br>`f'rm_builder_open_{pid}'` | `'rm_toast'`<br>`_active_table_key(pid)`<br>`f'rm_b_cname_{pid}_{idx}'`<br>`f'rm_b_mode_{pid}'`<br>`f'rm_builder_err_{pid}'`<br>`f'rm_builder_open_{pid}'` | warning(err_msg) |
| `_render_matrix_tab` (581) | selectbox `pick_key`<br>button `f'rm_btn_new_{pid}'`<br>button `f'rm_btn_edit_{pid}'`<br>button `f'rm_btn_del_{pid}'`<br>download_button `f'rm_dl_csv_{pid}_{active_tid}'`<br>checkbox `starred_key`<br>data_editor `editor_key` disabled-if<br>button `f'rm_save_cells_{pid}_{active_tid}'`<br>download_button `f'rm_dl_xlsx_{pid}_{active_tid}'`<br>button `f'rm_q_tccm_{pid}'`<br>button `f'rm_q_quant_{pid}'`<br>button `f'rm_q_custom_{pid}'`<br>button `f'rm_btn_del_yes_{pid}'`<br>button `f'rm_btn_del_no_{pid}'` | `del_confirm_key`<br>`f'rm_builder_open_{pid}'`<br>`pick_key`<br>`starred_key` | `'rm_toast'`<br>`_active_table_key(pid)`<br>`del_confirm_key`<br>`f'rm_del_confirm_{pid}'`<br>`pick_key` | info(t('rm_starred_empty'))<br>toast(t('rm_toast_cells_saved', n=changed))<br>toast(t('rm_toast_no_cell_changes')) |
| `_translate_pdf_quote` (824) |  |  | `'rm_toast'` |  |
| `_render_thin_column_pill_bar` (882) | button `f'rm_c2_go_matrix_{pid}'`<br>popover `f'rm_pill_pop_{active_tid}_{cid}_{iid}'`<br>text_area `txt_key`<br>button `f'rm_qf_save_{active_tid}_{cid}_{iid}'`<br>button `f'rm_qf_clear_{active_tid}_{cid}_{iid}'` disabled-if | `_pg_key(iid)`<br>`sync_sig_key`<br>`txt_key` | `'rm_toast'`<br>`rm_top_tab`<br>`sync_sig_key`<br>`txt_key` |  |
| `_handle_pdf_annotator_event` (985) |  | `'last_handled_pdf_event_id'` | `'last_handled_pdf_event_id'`<br>`'rm_toast'`<br>`_pg_key(paper_id)` | toast(msg) |
| `_collapse_reader_team` (1085) |  |  | `'rm_read_mode_request'`<br>`'rm_team_minimized'`<br>`focus_key` |  |
| `_render_reader_team` (1117) | button `'rm_team_hide'`<br>button `f'{thread_id}:retry'`<br>text_area `f'{draft_key}:draft'`<br>button `f'{draft_key}:approve'` disabled-if<br>button `f'{draft_key}:skip'`<br>chat_input `f'{draft_key}:refine'`<br>button `f'{draft_key}:pdf'` | `'rm_team_minimized'`<br>`pending_key`<br>`save_key` | `'rm_team_minimized'`<br>`pending_key`<br>`save_key` | error(t('rm_team_error')) |
| `_render_minimized_reader_team` (1293) | button `f'{thread_id}:reopen'` | `'rm_team_minimized'` | `'rm_read_mode_request'` |  |
| `_render_read_tab` (1313) | selectbox `'rd_pick'`<br>segmented_control `sk`<br>toggle `star_key`<br>selectbox `tpick_key`<br>selectbox `f'rm_read_no_table_{pid}'` disabled-if<br>popover `f'rd_cite_{iid}'`<br>popover `f'rd_note_pop_{iid}'`<br>text_area `nk`<br>button `f'rd_note_save_{iid}'`<br>segmented_control `mode_key` | `'rd_current'`<br>`'rd_pick'`<br>`'rm_pdf_focus_request'`<br>`_pg_key(iid)`<br>`f'rm_pdf_focus_{iid}'`<br>`mode_key`<br>`nk`<br>`sk`<br>`star_key`<br>`tpick_key` | `'rd_current'`<br>`'rd_pick'`<br>`'rm_read_mode_request'`<br>`_active_table_key(pid)`<br>`focus_key`<br>`mode_key`<br>`nk`<br>`rd_current`<br>`sk`<br>`star_key`<br>`tpick_key` | info(t('rm_manual_no_table'))<br>toast(t('lr_saved')) |
| `_resolve_active_project` (1494) |  | `'rd_current'`<br>`state_key` |  |  |
| `render` (1511) | selectbox `'rm_project_select'`<br>segmented_control `tab_key` | `'rm_project_select'`<br>`tab_key` | `'ls_scope'`<br>`'rd_current'`<br>`'rd_library_project'`<br>`'rm_project_select'`<br>`'rm_toast'`<br>`tab_key` | toast(toast_msg) |

### `ui/v2/bg_ui.py`

| function (line) | widgets: kind `key` | session_state read | written | notices |
|---|---|---|---|---|
| `monitor` (49) | button `f'bg_cancel_{key}'` | `_seen_key(job_id)` | `_seen_key(job_id)` |  |
| `result_note` (87) |  |  |  | error(t('bg_failed', err=job.get('error') or '?'))<br>warning(t('bg_' + status, done=job.get('done') or 0, total) |
| `sidebar` (96) | button `f"bg_side_{j['job_id']}"` |  |  |  |

