# Spec: visual redesign "Scholarly calm" (FB-89)

*Approved by Hân on 04/12/2026 ("Đồng ý tất cả"). Branch `claude/project-thread-jc7fex`, built on top of `claude/project-thread-upcque`.*

## 1. Goal

Give the three Research EZ Scout screens a calm look that is easy to read. This is a visual change only: no layout logic, flow, or text changes. The demo is on Dec 15, so the change must stay low-risk.

## 2. References (look only, no code or assets copied)

| Reference | Licence | What we take |
|---|---|---|
| ui-ux-pro-max-skill (nextlevelbuilder) | MIT | The "Research Lab" palette (navy #1E3A5F, primary #2563EB, gold accent #A16207, background #F8FAFC, text #0F172A, border #CBD5E1). Text contrast of at least 4.5:1. Line height 1.5-1.75. Lines of 65-75 characters. An 8 px spacing scale. Colour never carries meaning alone. |
| Mazer (zuramai/mazer, via ThemeWagon) | MIT | The layout idea: white cards on a very light blue-grey page, with soft radii. |
| Sneat free (themeselection, via ThemeWagon) | MIT | The active sidebar item drawn as a light pill in the primary colour. |

KaiAdmin was dropped because its licence could not be checked. Corona and DarkPan are dark themes and DashUI is Next.js, so they do not fit.

## 3. Screens affected

All pages of `APP_v2.py`: Scout & Shortlist, Key Paper Reader, Lit Review & Gaps, and Settings. The hidden older pages change only through the shared theme.

## 4. Files

- `.streamlit/config.toml` (REPLACED): light and dark palettes.
- `ui/v2/style_v2.css` (REPLACED): cards, sidebar pill, focus ring, reading width, quote frame.
- `ui/v2/theme_tokens.py` (NEW): one Python dict of the palette, used by the tests and by `APP.py`'s sticky bars.
- `APP.py` (one line): the sticky-bar background reads the theme background instead of hard-coded `#ffffff`.
- `tests/test_ui_theme.py` (NEW).

## 5. Acceptance criteria

1. **AC1 Palette in config.** `config.toml` light and dark sections use the token values; every key exists in Streamlit 1.67.
2. **AC2 Contrast.** Every text / background pair in both themes reaches at least 4.5:1 (WCAG 2.x formula): text on page, text on card, text on sidebar, primary on page (links), and white on primary (button text).
3. **AC3 Cards.** Bordered containers are white (dark theme: the secondary colour), have a radius of 10 px and a soft shadow, and sit on the tinted page.
4. **AC4 Sidebar pill.** The current page link in the sidebar has a light primary-tint background and the primary text colour.
5. **AC5 Focus ring.** Buttons, inputs and links show a visible 2 px outline in the primary colour on keyboard focus (`:focus-visible`).
6. **AC6 Reading width.** Markdown paragraphs in the Reader's text pane are at most 75ch wide. The 42/58 split (`PANE_H`, column ratios) is unchanged.
7. **AC7 No new UI text.** There are no new strings. If one is needed, it gets all 3 languages.
8. **AC8 Nothing breaks.** The full suite passes (758 tests before this change). AppTest still renders the 3 screens in 3 languages.
9. **AC9 Browser check.** The real app runs on a throw-away copy. Before and after screenshots of the 3 screens at 1366 x 768 go in `exports/ux_2026-12-04d/` (git-ignored).

## 6. Test list (`tests/test_ui_theme.py`)

- `test_config_matches_tokens` (AC1): parse `config.toml` with `tomllib` and compare it with `theme_tokens`.
- `test_text_contrast[light|dark]` (AC2): WCAG relative-luminance ratio of at least 4.5 for each pair; `test_contrast_formula` checks the formula.
- `test_css_has_rules` (AC3-AC6): `style_v2.css` contains the card, sidebar pill, `:focus-visible`, `75ch` and caption `opacity: 1` rules. It also contains no style tags, because `st.html` drops them.
- `test_css_vars_cover_css`, `test_style_block_has_vars`: every `var(--rez-*)` is defined in both themes.
- `test_every_bordered_container_is_a_card` (AC3): every `st.container(border=True, key=...)` on a visible screen has a styled key prefix.
- `test_reader_split_unchanged` (AC6).
- `test_css_injected` (AC8): AppTest of `APP_v2.py` shows the style block in the page.
- Existing `tests/test_scout.py` AppTests in 3 languages (AC7, AC8).

## 7. Out of scope

- Web fonts. Segoe UI and Microsoft JhengHei stay: they work offline and cover Vietnamese and Traditional Chinese.
- New components, icons, or a layout change.
- The classic 7-tab interface beyond the shared theme.

---

# Spec v2: "Research Lab" dashboard look (FB-90)

*04/12/2026, evening. Hân found v1 still plain and asked an external AI for a design. Its answer is the direction for v2: a Mazer-style sidebar with a brand mark, Sneat-style white cards on a slate canvas, a compact page header with a breadcrumb and a step indicator, KPI strips, and pills that use an icon, text and colour. Hân approved applying it, with no logic changes. v1 criteria AC1-AC9 still hold, with the new hex values.*

## v2.1 What we took, and what we dropped after checking

| External AI proposal | Decision | Reason (checked 04/12 against Streamlit 1.67 in `.venv`) |
|---|---|---|
| Palette: canvas `#F8FAFC`, secondary `#F1F5F9`, border `#CBD5E1`, muted `#475569`, navy `#1E3A5F`, amber `#A16207`; dark canvas `#0F172A`, surface `#1E293B`, sidebar `#111827` | Taken | Contrast checked by `test_text_contrast`. |
| Dark primary `#3B82F6` | **Dropped**, `#2563EB` kept | White button text on `#3B82F6` is 3.7:1, below 4.5:1. |
| Inject the CSS with `st.markdown(unsafe_allow_html=True)` instead of `st.html` | **Not taken** | `st.html` has injected our style block since FB-56 (AppTest `test_css_injected_in_app`). We keep CSS free of the `>` combinator, as before. |
| `body.rl-dark` class switched by string replace | Replaced | `css_vars(st.context.theme.type)` already emits the right `:root` values per theme (`st.context.theme` exists in 1.67, used since FB-56). |
| Google Fonts `@import` (Nunito, Noto Sans TC) | Taken, first line of the style block | It needs internet. The offline fallback is Segoe UI / Microsoft JhengHei, which is the v1 look. |
| Brand header with `st.sidebar.html` | Replaced by `st.logo` (an SVG mark in `assets/`) | `st.navigation` draws the menu first, so `st.sidebar` content would land below the menu. `st.logo` sits above it. |
| HTML stepper (not clickable) | Replaced | The existing clickable step buttons (`stepper_*`, AppTest `test_stepper_and_next_step_button`) are restyled as a compact pill bar inside the header. |
| `stHeader` height 2.75rem, page padding 1.5rem | Not taken | The 60 px Streamlit header holds the app menu. A smaller padding hid the step bar in v1. |
| Export button row moved next to the table | Out of scope | It is a layout change. |

## v2.2 Acceptance criteria

1. **AC10 Header.** Screens 1, 3 and Settings show one header card instead of the large emoji H1. The card holds a breadcrumb ("Research EZ · Step n/3"), the screen title without its number, the caption, and on the right the step pills plus "?". The step pills keep the keys `stepper_scout|reader|litreview`. Their labels are short and new in 3 languages: `step_short_*`.
2. **AC11 KPI strip.** The one-line status caption on the Scout screens becomes 5 KPI tiles: shortlisted, with PDF, read, key papers and gap cards. The labels `kpi_*` are new, in 3 languages. On Screen 3, the screening flow line in `lr_log_box` becomes 6 tiles with the existing `lr_log_*` labels.
3. **AC12 Pills.** Tier badges carry an icon as well as colour: T1 ★ orange, T2 ◆ blue, T3 ● gray (native `:color-badge[]`). The hypothesis jump buttons and evidence chips are rounded pills.
4. **AC13 Reader toolbar.** The page / zoom / search bar of the PDF pane (`rd_bar_*`) is a tinted strip. The Reader's header row (`rd_head`) is a white header card. The 42/58 split and `PANE_H` are unchanged.
5. **AC14 Brand.** The sidebar shows the Research EZ mark (`assets/research_ez_logo.svg`, via `st.logo`) above the menu.
6. **AC15 Tokens in sync.** `theme_tokens.py`, `config.toml` and the CSS use the v2 hex values. Every text pair, including the KPI value and label on a card, reaches 4.5:1 in both themes.

## v2.3 Test list

- `tests/test_ui_theme.py` (updated): config equals tokens; contrast for both themes (new pairs for KPI values, KPI labels and the pill text); CSS has the header, KPI, stepper, toolbar and pill rules; the font `@import` is the first rule of the style block; the CSS has no `>`; the logo file is a valid SVG and `APP_v2.py` calls `st.logo`.
- New: an AppTest of Scout and Lit Review in 3 languages shows the header card, a KPI grid with 5 tiles, and no `st.title`. It also checks that no text key is missing.
- Existing: `test_stepper_and_next_step_button` (step pills still navigate), `test_ux_review_0412` (Reader has no stepper), `test_every_used_key_is_translated`, and the label-budget test.
