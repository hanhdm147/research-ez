# Library Package 2 (FB-125)

Expose the Scout shortlist as the visible Library page at `/scout-library`. Keep the classic
`/library` route for existing tools and retain Scout, Reader, and Lit Review navigation.
Use the existing header and theme across Vietnamese, English, and Traditional Chinese.

- Render the four backend KPI counts. The Inbox, missing PDF, and ready-to-read buttons set a
  library-wide quick filter. Clicking a selected KPI clears the quick filter.
- Projects & Papers shows scope counts and project actions, then search, PDF, reading, source,
  and rank/sort controls. Q1 and Q2 filter the stored badges. Year and citation count sort the
  results. Bulk assignment applies to checked papers in the current list.
- The scrollable list contains row actions for PDF upload, opening a managed PDF, changing
  reading status, and deleting with confirmation. Inbox papers must be assigned before upload.
  Missing files can be replaced. Project deletion retains PDFs in Inbox. Paper deletion moves
  the managed PDF to `_Trash`.
- Snowballing & Co-citation has a placeholder for Package 3.

Acceptance uses the real Streamlit entry point and a temporary SQLite database and projects
directory. Cover all three languages, KPI transitions, project creation and assignment, PDF and
reading filters, reading updates, paper deletion, and the upload/replacement workflow.
