# Screen 1 final polish

FB-113 through FB-117 apply to Scout, Chat history, and the sidebar at 1366 × 768 in Vietnamese, English, and Traditional Chinese.

- The title-bar Hide control dismisses the chat and leaves the background job running. Bubble hit areas respond to pointer entry while chat links and controls remain interactive.
- The review toolbar and column headings stay together at the top of the results scroll area. Search counts and query details follow the result rows. Chat history keeps its date filter visible while scrolling.
- The paper dialog sends one translation request on a cache miss. It uses the fast task and renders the result within the dialog. Reopening reuses SQLite. An error preserves the paper and exposes Retry.
- Imported SJR records match normalized ISSNs first and normalized titles second. Official SJR suppresses estimated quartiles. An OpenAlex estimated Q1 or Q2 alone gives Tier 3.
- Each page loads its own dependencies on demand. Stylesheets and static journal data are cached by modification time. The sidebar uses compact navigation and indented Scout subpages.
