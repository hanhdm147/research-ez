# Library workflow and compact layout (FB-128)

- Number the workspace links Scout, Library, Reader, and Lit Review from 1 to 4 in all three locales. Keep the Scout child links nested.
- Collapse the five filter labels. Use the search placeholder for text entry and localized prefixes for each dropdown option.
- Put the select-all checkbox in the table header. It checks or clears the visible paper rows. Display the bulk toolbar only when at least one visible row is selected.
- Mark a nonempty Inbox KPI with an inline badge. Show folder, rename, and delete controls only for a specific project.
- Send one to five checked papers from a specific project to that project's seed picker and open the Snowballing tab. Replace the seed selection without starting a search. Disable the action above five and show the limit in its tooltip.
- At 1366 × 768, reserve 300 px for the scrollable paper list with no bulk selection. Cover the filters, numbered navigation, selection behavior, and seed transfer with Library AppTests.
