# Library Citation Explorer B1 (FB-131)

- The breadcrumb supplies the project. The project picker appears only in a workspace without an open project. Unselected seed options include full metadata for search, and selected options show a compact author/year label.
- A search uses OpenAlex citation relationships and caches the result for the seed set and direction. Selected seeds, including unresolved ones, are the denominator for every link count.
- Weighted TF-IDF uses a corpus of the selected seeds and returned candidates. The map reserves 25 candidate places, prioritizes papers linked to at least two seeds, and uses the combined cosine score for distance. Angular slots preserve point separation. The ring captions indicate relative distance within the displayed set.
- The 330-pixel Altair map displays above the filters and starts enabled. A node selection reveals its year and the selected paper card. Candidate actions use Library's existing duplicate-safe SQLite save and session-scoped discard.
- The table sorts by relevance, citations, or year and builds 20 rows per rerun. Changing a filter, sort, or search resets pagination. Saving adds the Snowball source. The detail dialog shows the original abstract and available links.
- Test coverage includes sparse or missing metadata, one and five seeds, deterministic radial placement, localized chart rendering, 845 results, page reset, DOI-safe persistence and discard/restore. The tab makes no LLM calls.
