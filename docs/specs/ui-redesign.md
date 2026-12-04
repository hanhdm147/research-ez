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
