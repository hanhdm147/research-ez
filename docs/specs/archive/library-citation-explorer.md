# Library Citation Explorer (FB-130)

- Default the project selector to the open workspace. A different project changes the available seeds and save destination. Preserve the document dialog's seed handoff.
- Ask OpenAlex for earlier and later works. Use the current publication year and the two prior years for the recent filter. Offer OA, core, saved and direction filters.
- The collapsible 230 px Plotly timeline uses publication year and log10(1 + citations). Reserve a distinct year slot for undated works. Show at most 28 nodes, keeping every selected seed and prioritizing overlap and citations. Use one static line between each pair and show metadata on hover.
- Reuse Scout review row styles and a native paper detail dialog. Display the original abstract and available DOI and OA links. All interactions use zero AI tokens. Keep discard and restore in session state.
- Save one candidate at a time through Library storage with source type snowball. Existing Library matches stay marked as saved. Undo is available for untouched Explorer saves in the selected project.
- Verify with offline AppTests and check the toolbar, timeline, filters, rows and popup together at 1366 × 768.
