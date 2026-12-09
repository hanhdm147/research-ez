# Spec: visual redesign "Spark" (FB-91)

*Requested by Hân on 04/12/2026 with a detailed design brief (thread "Spark Admin redesign"). Built on top of "Research Lab" v2 (FB-90, commit 19e9a36). Look only: no app logic, flow or data changes.*

## 1. Goal

Switch the visual language of Research EZ Scout (`APP_v2.py`) from the blue "Research Lab" look to the forest-green / lime look of the Spark Admin template, while keeping the three-screen layout, the Reader's 42/58 split and `PANE_H`, and the three UI languages.

## 2. Reference (look only, no files copied)

| Reference | Licence | What we take |
|---|---|---|
| Spark Admin v1.0.0 (Spark Admin Dev, distributed by ThemeWagon) | MIT (README of the template) | Canvas `#F4F6F5`, dark forest sidebar `#051C12`, forest `#072F1F` primary and featured card, lime `#B4F105` accent on dark surfaces, 4 px lime bar on the active menu item, 24 px card radius with a soft `0 10px 30px` shadow, stat cards (small label, large 800-weight value), pill badges, Plus Jakarta Sans. |

Nothing from the template (CSS, JS, images, Bootstrap) is copied into the repository. The look is rebuilt with our own CSS on Streamlit's `data-testid` / `.st-key-*` selectors.

## 3. Screens and files

| File | Change |
|---|---|
| `.streamlit/config.toml` | REPLACED colours: Spark light / dark palettes, a dark forest sidebar in both themes (full sidebar colour set), badge palette (yellow = Tier 1, blue = forest Tier 2 / verified, gray = Tier 3, green = supported, red = not supported, orange = partial / warning), 12 px radius. |
| `ui/v2/theme_tokens.py` | REPLACED values + new tokens (sidebar, forest, lime, featured card, table header, badge colours). |
| `ui/v2/style_v2.css` | REPLACED: Spark sidebar, page header, step pills, KPI cards with a dark featured card, 20 px cards, 18 px tables, pills, Reader quote frame, toolbar strip, gap rails, language switch. |
| `ui/v2/style_v2.py` | Font import (Hân's choice, 04/12): Oswald for headings, page titles and stat numbers; Be Vietnam Pro for text (free stand-in for the proprietary Spotify Mix UI); Noto Sans TC for Traditional Chinese. |
| `ui/v2/common.py` | Step pills show the number in a lime dot; `kpi_row` gets a "feature" tone (dark card + badge); the Scout KPI strip becomes 4 cards (Shortlisted, With PDF, Read, featured Key papers with the next action). |
| `ui/v2/page_scout.py` | Tier 1 badge uses the amber (`yellow`) palette. |
| `ui/v2/page_reader.py` | Header in two rows (picker, Key toggle, step pill / read status, Cite & Links, tier pill); hypothesis result pills `✓ / ✕ / ◐ / ?` with text; verbatim quotes in a serif frame. |
| `ui/v2/page_litreview.py` | PRISMA strip ends with a dark featured card ("Read in full"); Excel / BibTeX / Advisor packet buttons beside the "Review table" title. |
| `APP_v2.py` | Language switch moved to the bottom of the sidebar; one Spark logo. |
| `assets/research_ez_logo*.svg` | Spark brand block (square `#1A3E30`, lime mark, white name, `#A3B8AE` "Scout"). |
| `ui/v2/i18n_scout.py` | New strings in 3 languages (next-action hints, step pill, result pills); verified chip uses `§`. |

## 4. Acceptance criteria

1. **AC1 Palette.** `config.toml` light / dark / sidebar sections equal the tokens (test). Light: canvas `#F4F6F5`, card `#FFFFFF`, sidebar `#051C12`, primary `#072F1F`. Dark: canvas `#081410`, card `#0E2119`, sidebar `#05120C`, config primary `#15803D` (white button text stays readable); custom CSS paints primary buttons lime `#B4F105` with `#051C12` text in dark.
2. **AC2 Contrast.** Every text / background pair in both themes, including all badge pairs, the sidebar texts and the featured card, reaches 4.5:1. Lime is never a text colour on a light surface. Captions have `opacity: 1`.
3. **AC3 Sidebar.** Dark forest, 260 px wide on screens of at least 900 px; brand block on top; active link: white bold text, `rgba(255,255,255,.07)` background, 4 px lime bar on the left edge; inactive links `#A3B8AE`; the VI / EN / 繁體 switch is the last item of the sidebar (lime pill = current language).
4. **AC4 Header.** Breadcrumb, title without emoji, one-line caption; step pills on the right with the number in a lime dot on the current (forest) step. No duplicated nav buttons.
5. **AC5 KPI cards.** Screen 1: exactly 4 cards, the 4th a dark forest featured card (key papers ★ + a next-action badge). Screen 3: the PRISMA strip ends with one featured card ("Read in full").
6. **AC6 Cards and shapes.** Bordered containers 20 px radius and Spark shadow; tables 18 px with a `#F8FAF9` header; inputs / buttons / expanders 12 px; pills 999 px. No `text-transform: uppercase` anywhere. Focus ring 2 px forest (light) / lime (dark).
7. **AC7 Pills.** Tier T1 `★` amber, T2 `◆` forest, T3 `●` neutral; supported `✓`, not supported `✕`, partial `◐`; verified `§ … p.X`. Every pill has icon + text + colour.
8. **AC8 Reader.** 42/58 split and `PANE_H = 680` unchanged; header at most 2 rows; tier pill in the header; quotes in a serif frame with a 3 px forest left border; PDF toolbar strip `#F8FAF9`.
9. **AC9 Lit Review.** Export buttons sit on the same row as the "Review table" title; gap leads / cards have a 4 px forest left rail (weak-gap box: amber `#D97706`) and `§` verified chips.
10. **AC10 Languages.** Every new string exists in VI / EN / 繁體; AppTest renders the three screens in all three languages without an exception.
11. **AC11 Nothing breaks.** Full suite passes (775 before this change); no `>` combinator in `style_v2.css` (st.html keeps the block).

## 5. Test list

| Test | Covers |
|---|---|
| `test_config_matches_tokens` (extended: badge colours, sidebar text) | AC1 |
| `test_text_contrast[light/dark]` (new pairs: sidebar, featured card, badges) | AC2 |
| `test_spark_rules` (sidebar width 260, lime bar `::before`, 20px cards, 18px tables, no uppercase) | AC3, AC6 |
| `test_header_and_kpis_in_app[3 languages]` (4 KPI cards, 1 featured, stepper keys) | AC4, AC5, AC10 |
| `test_tier_badge_has_icon` (T1 = `yellow-badge`) | AC7 |
| `test_result_pill` (✓ / ✕ / ◐ / ? with text) | AC7 |
| `test_reader_split_unchanged` + `test_reader_header_two_rows` | AC8 |
| `test_litreview_exports_beside_title` (AppTest: download buttons inside `lr_table_head`) | AC9 |
| `test_lang_switch_last_in_sidebar` | AC3 |
| full suite | AC11 |

## 6. Not in scope

No logic or data changes; no new libraries or JS; the hidden older pages change only through the shared theme; no charts.
