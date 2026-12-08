# Library Package 3 (FB-126)

Projects & Papers and Snowballing & Co-citation share the Library scope. Select a project
with papers and up to five seeds. Run the shared OpenAlex snowball search in either or both
directions. Report missing and unresolved identifiers and use the number of resolved seeds
as the overlap denominator. The backend forward limit applies per seed.

Group by normalized DOI with normalized title and year as the fallback key. Count each seed
once per candidate and sort by overlap, citations, then year, all descending. The session
cache is `ls_snowball_cache`, keyed by project ID, sorted shortlist seed IDs, and direction.
Each result has `rows`, `nodes`, and `edges`. Nodes have tagged tuple IDs. Edges point from
citing to cited and carry the seed ID and search direction. Filters and bulk keep use cached
results and current Library contents. Bulk keep inserts novel candidates directly into the
selected project in one transaction.

Acceptance covers the three languages, a scrollable table at 1366×768, project scope, overlap
and direction filters, duplicate status, skipped seeds, graph data, cached reruns, and saving
with Snowball provenance through the real Streamlit entry point and an offline fixture.
