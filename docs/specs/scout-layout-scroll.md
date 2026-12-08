# Scout layout and page scrolling (FB-118 to FB-123)

- The Scout review keeps the topic, chat replay button, filter controls, and five column headings together at the top of the paper list, and fits the Screen 1 review layout cleanly inside the 1366 x 768 viewport so only the inner table scrolls without pushing the header or column headings off screen. The first row begins below the sticky group.
- On Chat history, the introduction has symmetric vertical padding. Each run groups the title and summary in a clean vertical column (`gap: 4px`, no negative markdown margin overlap) beside its vertically centered reopen button.
- Primary and nested sidebar links have additional vertical padding. The reading summary, its help icon, and its progress bar are removed from the sidebar.
- Page scroll buttons sit in the right gutter and support the main Streamlit scroll area and window scrolling. Each button is hidden within 28 px of its destination. Their accessible labels and tooltips follow the selected language, and reduced motion skips smooth scrolling.

- The chat Hide control matches the primary Keep button style. The live-run notice appears immediately below the dialog header.
- On Screen 1, the `(?)` help icons on the `page_head` card and the idea form card align on the same vertical axis at the right outer edge of both cards.
- The two equally sized example buttons share the tip and character-count row. Chat and search settings stay on their own row.

## Verification

Use the Scout history and sidebar AppTests, the three-language theme AppTest, and a 1366 x 768 browser session with a disposable database to check the sticky group, the history layout, the sidebar, and the page scroll buttons.
