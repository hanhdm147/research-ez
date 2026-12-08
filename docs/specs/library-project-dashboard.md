# Library Project Dashboard and Reader handoff (FB-129)

The Library opens to the existing header and four KPIs, a banner for a populated Inbox,
and three project cards per row on a laptop. Cards display managed PDF, key-paper and
read counts. Open a project or organize the Inbox to reach the document workspace.
The project count KPI also provides access to the unfiltered paper list.

- Compact filters and table headers use the three existing locales. A key-paper
  checkbox filters the visible list. Selection actions apply to visible rows.
- Titles and row actions open a native dialog. A single save applies project assignment,
  the shared key-paper and read status fields, and the separate project note. Existing
  Reader margin notes stay in `shortlist.note`. The migration adds
  `shortlist.project_note TEXT NOT NULL DEFAULT ''` if needed. Reader's stored
  `skimmed` denotes the same state as older Library values of `reading`.
- The dialog uses the Reader's OA-only chain and EZproxy preference. Inbox papers
  require a project for attachments. The existing managed PDF filename and SHA-256
  checks apply to OA downloads and dropped PDFs. Replacing an attachment sends the
  earlier file to `_Trash`.
- Both the row and dialog open the registered Reader page with the selected paper.
  The footer picks the first starred ready paper, then the first ready paper.
  Reader indexes managed PDFs from their project path for its viewer and page text.
- The dialog escape opens the [Citation Explorer](library-citation-explorer.md)
  with the paper selected as a seed. Save recommendations through a project scope.

Acceptance uses offline AppTests with temporary SQLite databases and project folders.
At 1366 × 768, inspect cards, the workspace navigation and tabs, the scrollable paper
list and Reader footer, and the attachment and Citation Explorer controls in the dialog.
