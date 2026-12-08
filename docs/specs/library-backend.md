# Library backend (FB-124)

Package 1 extends Scout's existing shortlist in the shared SQLite database. Existing Reader
statuses and history remain available. Library reads map a null status to unread and skimmed to
reading. New Scout saves default to Inbox and keep an existing paper's assignment when saved again.
Legacy duplicates remain visible. New duplicate saves and assignments are blocked using DOI, with
normalized title and year as a fallback when either DOI is unavailable.

Use the functions in `core/library_storage.py` with shortlist `item_id` values. Filesystem methods
accept a shared `base_dir` override. `attach_pdf` accepts bytes or a local path and returns the managed
path. A valid attachment can be replaced after the stored file goes missing. A renamed project keeps
its existing directory. Deleting a project keeps the directory and PDF paths available in Inbox.
Deleting a paper moves its managed PDF to _Trash and removes its library and Reader rows.

`list_library_papers` accepts has_pdf or missing_pdf and sorts by newest, oldest, title, year, journal,
tier, or citations. Quartiles use Scout's stored official and estimated badges. Missing PDF counts include
paths whose files disappeared. Ready to read counts papers with an existing PDF and a status other
than read. Both counts span the active library, including Inbox.

Package 2 exposes these operations through the three-language Streamlit interface. Translate
`LibraryError.code` and interpolate its optional `detail` value. File mutations compensate on
transaction errors. An abrupt process exit during a file mutation can require manual reconciliation.


Package A adds `project_note` to the shortlist through the existing idempotent schema
migration. `update_project_paper` saves assignment, key-paper flag, read status and note
in a single transaction. `get_project_stats` includes empty projects. Reader and Library
share `starred` and the Reader's canonical `skimmed` value. The Library accepts its
earlier `reading` spelling for callers that still use it. When explicitly requested,
`attach_pdf(..., replace=True)` uses the existing trash and rollback mechanisms to
replace a managed PDF.
