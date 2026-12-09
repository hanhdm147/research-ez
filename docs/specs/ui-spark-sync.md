# Research EZ — Spark Admin UI & UX Specification (v2 — Final)

- **Product:** Research EZ (local Streamlit 1.67.0 literature-review app for PhD students)
- **Scope:** Screen 1 (Scout), Screen 2 (Library), Screen 3 (Reader), Settings, and Sidebar. **Screen 4 (Lit review & gaps) is explicitly out of scope and must not change.**
- **Viewport, Themes & Languages:** Target `1366 × 768` (graceful wrap at `1024 px`), Light & Dark themes, three UI languages (`vi`, `en`, `zh-TW` — **all UI text must exist in all three languages**).
- **Constraints:** Streamlit 1.67.0 only (`.streamlit/config.toml`, `ui/v2/theme_tokens.py`, CSS on `data-testid` / `.st-key-*` selectors, Python widget layout). No Bootstrap, no React, no custom JavaScript, no new libraries, no copied template files.
- **Visual References (Look Only):** Spark Admin v1.0.0 (base theme: forest green, warm grey-green canvas, dark sidebar, lime accent on dark surfaces) + `shadcn-labs/pin-ui` (concentric nested cards, tactile pressable controls, crisp inner bevels, restrained CSS micro-motion).
- **Accessibility:** Minimum WCAG 2.1 AA **4.5:1** for all text pairs (enforced by `tests/test_ui_theme.py`), minimum **3.0:1** for non-text interactive borders and graphical indicators. Lime (`#B4F105`) is **never** text on a light surface.

---

## 0. Repository check (2026-12-08)

Source: Gemini's "v2 final" document. Checked against the installed Streamlit 1.67.0 (signatures, config
options, front-end bundle), the running app in a browser, and a recomputation of every colour pair. Where this
section and the text below differ, this section wins.

### Removed or changed, and why

| # | Gemini said | Finding | Result |
|---|---|---|---|
| 1 | A theme change triggers a rerun, so `:root` tokens update at once | False: no rerun, `st.context.theme.type` stays stale (Streamlit issue #11920, FB-155) | §1.0 rewritten: `light-dark()` on `.stApp` |
| 2 | `st.html` strips or alters `>` child combinators; forbid `>` | False: 16 `>` rules of `style_v2.css` are live in the browser | Rule and its checklist line removed |
| 3 | tags | `st.context.theme.type`, `st.html`, `placeholder=`, `stFileUploaderDropzone`, `stSidebar`, `stSidebarHeader` all exist in 1.67.0 | Tags removed |
| 4 | One universal `[data-testid^="stBaseButton-"]:disabled` rule | Also hits Streamlit header buttons and screen 4 | Rules per button type, keys `lr_*` excluded |
| 5 | New `btnDisabled*` values | Both sets pass 4.5:1 (light 5.88 vs 5.35, dark 5.44 vs 5.50). In dark, Gemini's fill is 1.01:1 against a card (invisible shape); phase 0's is 1.36:1 | Phase 0 values kept |
| 6 | Dark card shadow with other offsets than light | `light-dark()` switches colours only | Light offsets in both themes |
| 7 | Table frame radius 16 px | Locked test of the Spark spec requires 18 px | 18 px kept |
| 8 | Ratios 3.26 / 3.72 / 14.3 / "lime at least 10:1" | Recomputed: 3.25 / 3.71 / 14.63 / 8.74 in dark | Numbers corrected |

Contrast result: every text pair passes 4.5:1. Below 3:1 and accepted, because they are not the only cue:
disabled borders (exempt in WCAG), sidebar dividers (1.55 to 1.81), light warning-banner border on its own
tint (2.86; 3.19 on a card), and the new dark control border against an input fill (2.90; 3.32 against the card).

Confirmed as written: `[theme.light.sidebar]` / `[theme.dark.sidebar]` keys, `st.dialog` (`width` as int,
`dismissible`, `on_dismiss`), `st.logo(size="large")` = 32 px, `st.toast` 4 s by default,
`st.dataframe(row_height=)`, button types (no "danger"), alerts without `help` or dismissal (they do accept
`title=`), `st.file_uploader` has no parameter for its internal English text.

Not verified: how the Reader's bottom page bar should be built (phase 3c), and the pixel heights of the
wireframes (screenshots of phases 3a to 3d decide).

### Scope of phase 2 (branch `ui/p2-theme`)

Tokens of §1.1 to §1.3, shared CSS (buttons, cards, inputs, motion, no hex literals), sidebar, page header and
the four-step bar. Everything else in §2 to §6 belongs to phases 3 and 4.

Allowed files: `.streamlit/config.toml`, `ui/v2/theme_tokens.py`, `ui/v2/style_v2.css`, `ui/v2/style_v2.py`,
`ui/style.css`, `ui/v2/common.py` (header, stepper, KPI row, next step, empty state), `APP_v2.py` (sidebar,
page icons, workflow), `assets/research_ez_logo*.svg`, `ui/v2/i18n*.py`, and in `ui/v2/page_reader.py` only
the two step-pill lines. `ui/v2/page_litreview.py` is never edited: `common.py` must show it as step 4.

Locked tests: `tests/test_ui_spark_sync.py`, plus the existing tests. The step keys are `stepper_scout`,
`stepper_scout_library`, `stepper_reader`, `stepper_litreview`.

---

## Changes from v1

1. **Sidebar `config.toml` keys corrected:** Mapped Python token names (`sidebarBackgroundColor`, etc.) cleanly to valid Streamlit 1.67 `[theme.sidebar]` / `[theme.light.sidebar]` / `[theme.dark.sidebar]` keys (`backgroundColor`, `textColor`, `secondaryBackgroundColor`, `borderColor`, `primaryColor`, `linkColor`).
2. **Dialog API updated for Streamlit 1.67:** Specified `@st.dialog(..., width=860 | 620, dismissible=True, on_dismiss=...)` using integer pixel widths and `on_dismiss` to keep background jobs running when closed, removing the duplicate `"Hide"` button hack.
3. **`st.logo` sizing corrected:** Documented `size="large"` (`32 px` max) as native Streamlit behaviour, with `40 px` explicitly marked as a CSS override.
4. **Non-text contrast raised to ≥ 3.0:1:** Updated interactive `borderColor` to `#7D8C85` (Light: `3.52:1` on `#FFFFFF`, `3.25:1` on `#F4F6F5`) and `#537666` (Dark: `3.32:1` on `#0E2119`, `3.71:1` on `#081410`). Restricted lime (`#B4F105`) dots/bars to dark forest surfaces, or paired with a `1.5px solid #072F1F` (`14.63:1`) outline on light surfaces (e.g., `?` help circle).
5. **Text contrast numbers removed from prose:** Removed hard-coded text contrast claims (some were slightly overstated in v1); `tests/test_ui_theme.py` (`TEXT_PAIRS`) owns exact verification against ≥ 4.5:1.
6. **Runtime CSS variable selection documented:** Added Section 1.0 on runtime selection (rewritten by the repository check, §0 item 1).
7. **`st.html` `>` combinator note reframed:** Withdrawn by the repository check (§0 item 2).
8. **Verification tagging added:** Every Streamlit parameter, config key, or CSS selector not in `spec_check_ui_spark_2026-12-08.md`'s "Confirmed OK" list was marked unverified; the repository check (§0 item 3) verified them and removed the tags.

---

## 1. Design Tokens & Runtime Theming

### 1.0 How `--rez-*` Light/Dark CSS Variables Are Selected at Runtime

Streamlit 1.67 applies `.streamlit/config.toml` (`[theme.light]` / `[theme.dark]`) natively, while custom CSS variables (`--rez-*`) are selected at runtime in `ui/v2/style_v2.py`:

1. `active_theme()` reads `st.context.theme.type` (`"light"` or `"dark"`; `None` in `AppTest` means light).
2. `theme_tokens.css_vars(theme_type)` writes a `:root` block for that theme (dialogs and popovers drawn outside `.stApp` use it).
3. The same call writes a `.stApp` block where each value is `light-dark(light, dark)`. Streamlit sets `color-scheme` on `.stApp` in the browser at once, so colours follow a theme change without a rerun. The sidebar takes `color-scheme: inherit`. A new token must work in this block too: `light-dark()` takes colours only, so shadows keep the same offsets in both themes and wrap only their colours.

**Zero raw hex colours** may remain in `ui/v2/style_v2.css` or page Python files (resolving FB-137).

### 1.1 Existing Tokens Reused from `ui/v2/theme_tokens.py`

> **Config Mapping Rule:** `sidebarBackgroundColor`, `sidebarTextColor`, etc. are **Python dict keys** in `ui/v2/theme_tokens.py`. In `.streamlit/config.toml`, they map to `backgroundColor`, `textColor`, `secondaryBackgroundColor`, `borderColor`, `primaryColor`, and `linkColor` under `[theme.light.sidebar]` and `[theme.dark.sidebar]` (or `[theme.sidebar]`).

| Token Name (`theme_tokens.py`) | `config.toml` Key / CSS Var | Light Value | Dark Value | Use |
|---|---|---|---|---|
| `primaryColor` | `[theme.*]` `primaryColor` / `--rez-primary` | `#072F1F` | `#15803D` | Streamlit theme primary (dark uses `#15803D` for white default labels; CSS paints enabled primary buttons lime) |
| `backgroundColor` | `[theme.*]` `backgroundColor` / `--rez-bg` | `#F4F6F5` | `#081410` | Main app canvas background |
| `secondaryBackgroundColor` | `[theme.*]` `secondaryBackgroundColor` | `#EEF2F0` | `#152D23` | Secondary Streamlit surfaces (inputs, popovers, code blocks) |
| `textColor` | `[theme.*]` `textColor` / `--rez-text` | `#0B130F` | `#EDF3F0` | Default body text |
| `linkColor` | `[theme.*]` `linkColor` | `#166534` | `#B4F105` | Inline hyperlinks (lime only on dark canvas) |
| `borderColor` *(UPDATED)* | `[theme.*]` `borderColor` / `--rez-border` | `#7D8C85` | `#537666` | **Interactive control borders** (`3.52:1` on `#FFFFFF`, `3.25:1` on `#F4F6F5`; Dark: `3.32:1` on `#0E2119`, `3.71:1` on `#081410`) |
| `dataframeHeaderBackgroundColor` | `[theme.*]` `dataframeHeaderBackgroundColor` / `--rez-table-head` | `#F8FAF9` | `#12281F` | `st.dataframe` / `st.data_editor` / `st.table` header fill |
| `sidebarBackgroundColor` | `[theme.*.sidebar]` `backgroundColor` / `--rez-sidebar-bg` | `#051C12` | `#05120C` | Persistent dark-forest sidebar canvas |
| `sidebarSecondaryBackgroundColor` | `[theme.*.sidebar]` `secondaryBackgroundColor` / `--rez-sidebar-2` | `#1A3E30` | `#152D23` | Sidebar widget fills and inactive controls |
| `sidebarTextColor` | `[theme.*.sidebar]` `textColor` / `--rez-sidebar-text` | `#D1DFD8` | `#D1DFD8` | Sidebar body text and job status lines |
| `sidebarBorderColor` | `[theme.*.sidebar]` `borderColor` | `#2A4A3C` | `#1F3A2E` | Sidebar dividers and input strokes |
| `sidebarPrimaryColor` | `[theme.*.sidebar]` `primaryColor` | `#B4F105` | `#B4F105` | Sidebar accent highlight |
| `sidebarLinkColor` | `[theme.*.sidebar]` `linkColor` | `#C1F824` | `#C1F824` | Sidebar interactive links |
| `sidebarMuted` | `--rez-sidebar-muted` | `#A3B8AE` | `#A3B8AE` | Inactive nav links and section captions |
| `sidebarActive` | `--rez-sidebar-active` | `#FFFFFF` | `#FFFFFF` | Active nav link text |
| `badge_yellow_bg` / `badge_yellow_text` | `yellowBackgroundColor` / `yellowTextColor` | `#FEF3C7` / `#854D0E` | `#3A2F0B` / `#FCD34D` | Tier 1 (`T1`) & amber warning pills |
| `badge_blue_bg` / `badge_blue_text` | `blueBackgroundColor` / `blueTextColor` | `#E6F4EE` / `#072F1F` | `#12352A` / `#A7E8C9` | Tier 2 (`T2`), verified citations, info badges |
| `badge_gray_bg` / `badge_gray_text` | `grayBackgroundColor` / `grayTextColor` | `#EEF2F0` / `#3F5249` | `#1F3A2E` / `#C5D3CC` | Tier 3 (`T3`), neutral metadata counts |
| `badge_green_bg` / `badge_green_text` | `greenBackgroundColor` / `greenTextColor` | `#DCFCE7` / `#166534` | `#0F3A24` / `#86EFAC` | Ready / supported / saved status badges |
| `badge_red_bg` / `badge_red_text` | `redBackgroundColor` / `redTextColor` | `#FEE2E2` / `#991B1B` | `#3F1515` / `#FCA5A5` | Error / missing / destructive badges |
| `badge_orange_bg` / `badge_orange_text` | `orangeBackgroundColor` / `orangeTextColor` | `#FFEDD5` / `#9A3412` | `#3B2210` / `#FDBA74` | Partial / fallback (`Free-Local`) / needs-action badges |
| `card` | `--rez-card` | `#FFFFFF` | `#0E2119` | Primary elevated card surface |
| `cardShadow` / `cardShadowHover` | `--rez-card-shadow` / `-hover` | `0 10px 30px rgba(11,19,15,0.04)` / `0 20px 50px rgba(11,19,15,0.08)` | `0 10px 30px rgba(0,0,0,0.30)` / `0 20px 50px rgba(0,0,0,0.40)` | Default & hover card elevation |
| `borderSoft` | `--rez-border-soft` | `#E4ECE8` | `#1F3A2E` | Decorative card outlines and internal hairlines only (not for interactive input strokes) |
| `surfaceSubtle` | `--rez-surface-subtle` | `#F8FAF9` | `#12281F` | Recessed action trays, step-bar track, subtle card insets |
| `heading` / `caption` | `--rez-heading` / `--rez-caption` | `#0B130F` / `#4F6359` | `#EDF3F0` / `#9DB2A8` | Headings, KPI values, and captions (`opacity: 1`) |
| `accent` / `accentSoft` | `--rez-accent` / `--rez-accent-soft` | `#854D0E` / `#FEF3C7` | `#FCD34D` / `#3A2F0B` | Amber star / warning KPI icon fill |
| `warnRail` | `--rez-warn-rail` | `#D97706` | `#F59E0B` | Left accent rail on warning / locked-feature cards (`3.19:1` on `#FFFFFF`) |
| `pillBackground` / `pillText` | `--rez-pill-bg` / `--rez-pill-text` | `#E6F4EE` / `#072F1F` | `#12352A` / `#A7E8C9` | Selected segmented control pill |
| `okBackground` / `okText` | `--rez-ok-bg` / `--rez-ok-text` | `#DCFCE7` / `#166534` | `#0F3A24` / `#86EFAC` | Ready / success KPI icon fill and notice tint |
| `quoteBackground` | `--rez-quote-bg` | `#F8FAF9` | `#12281F` | Verbatim PDF quote block fill |
| `focus` | `--rez-focus` | `#072F1F` | `#B4F105` | `2 px` `:focus-visible` ring on main canvas |
| `forest` / `forestDark` / `forestLight` | `--rez-forest*` | `#072F1F` / `#051C12` / `#1A3E30` | `#B4F105` / `#05120C` / `#1A3E30` | Brand forest surfaces, rails, and hover borders |
| `lime` / `limeHover` / `limeSoft` | `--rez-lime*` | `#B4F105` / `#C1F824` / `rgba(180,241,5,0.15)` | `#B4F105` / `#C1F824` / `rgba(180,241,5,0.15)` | Accent fills on dark forest surfaces only (or with `#072F1F` outline on light) |
| `rowHover` / `onLime` | `--rez-row-hover` / `--rez-on-lime` | `rgba(180,241,5,0.06)` / `#051C12` | `rgba(180,241,5,0.08)` / `#051C12` | Row hover tint; dark text/icons seated on `#B4F105` |
| `featureBackground` / `featureText` / `featureMuted` / `featureBorder` | `--rez-feature-*` | `#072F1F` / `#FFFFFF` / `#C9D8D0` / `#072F1F` | `#1A3E30` / `#FFFFFF` / `#C9D8D0` / `#3B6B55` | Featured KPI card, active step pill, dark header pills |
| `btnPrimaryBg` / `btnPrimaryText` / `btnPrimaryHover` | `--rez-btn-primary-*` | `#072F1F` / `#FFFFFF` / `#051C12` | `#B4F105` / `#051C12` / `#C1F824` | Enabled primary buttons (shared lime primary in dark mode) |
| `btnSecondaryBg` | `--rez-btn-secondary-bg` | `#F8FAF9` | `#152D23` | Secondary button resting fill |
| `tierOnBg` / `tierOnBorder` | `--rez-tier-on-*` | `#DCE3DF` / `#7D8C85` | `#254537` / `#537666` | Active cumulative journal-tier picker segments |

### 1.2 New Colour Tokens (`ui/v2/theme_tokens.py`)

Add all foreground/background pairs below to `TEXT_PAIRS` in `ui/v2/theme_tokens.py` so `tests/test_ui_theme.py` enforces ≥ 4.5:1 in CI.

| Token Name (**NEW**) | CSS Variable | Light Value | Dark Value | Use |
|---|---|---|---|---|
| `btnSecondaryHoverBg` | `--rez-btn-secondary-hover` | `#EEF2F0` | `#1D3B2E` | Secondary button hover background |
| `btnTertiaryText` | `--rez-btn-tertiary-text` | `#072F1F` | `#D1DFD8` | Tertiary/ghost button label & icon |
| `btnTertiaryHoverBg` | `--rez-btn-tertiary-hover` | `rgba(7,47,31,0.06)` | `rgba(180,241,5,0.10)` | Tertiary button hover pill tint |
| `btnDisabledBg` | `--rez-btn-disabled-bg` | `#E4ECE8` | `#1F3A2E` | **Fixes FB-141:** Disabled primary/secondary/danger fill |
| `btnDisabledText` | `--rez-btn-disabled-text` | `#4F6359` | `#9DB2A8` | **Fixes FB-141:** Legible muted disabled label |
| `btnDisabledBorder` | `--rez-btn-disabled-border` | `#CBD5D0` | `#2A4A3C` | Disabled button outline |
| `btnDangerBg` / `btnDangerHover` / `btnDangerText` | `--rez-btn-danger-*` | `#B91C1C` / `#991B1B` / `#FFFFFF` | `#C81E1E` / `#A61B1B` / `#FFFFFF` | Solid destructive confirm button |
| `btnDangerOutlineText` / `Bg` / `Border` | `--rez-btn-danger-outline-*` | `#991B1B` / `#FEF2F2` / `#B91C1C` | `#FCA5A5` / `#2E1414` / `#F87171` | Outlined danger trigger button (border ≥ 3:1) |
| `tabActiveBg` / `Text` / `Border` | `--rez-tab-active-*` | `#E6F4EE` / `#072F1F` / `#072F1F` | `#1E4635` / `#EDF3F0` / `#B4F105` | **Fixes FB-152:** Selected `st.tabs` surface & indicator |
| `tableHeaderDarkBg` / `Text` | `--rez-table-head-dark-*` | `#072F1F` / `#FFFFFF` | `#152D23` / `#EDF3F0` | Replaces hardcoded `#0B2E22` on Scout review table header |
| `chatCanvasBg` | `--rez-chat-canvas` | `#EAF3EF` | `#0B1B14` | **Fixes FB-153:** Theme-aware agent chat scroll area |
| `chatFormBg` | `--rez-chat-form-bg` | `#FFFFFF` | `#0E2119` | **Fixes FB-153:** Solid card wrapper around HITL forms in chat dialogs |
| `chatBubbleBotBg` | `--rez-chat-bot-bg` | `#FFFFFF` | `#132B21` | Agent speech bubble surface |
| `chatBubbleUserBg` / `Text` | `--rez-chat-user-*` | `#072F1F` / `#FFFFFF` | `#1A3E30` / `#FFFFFF` | User speech bubble (replaces off-brand `#7C5CE0`) |
| `chatTraceBg` | `--rez-chat-trace-bg` | `#DCE8E2` | `#173227` | Monospace LangGraph node trace chip |
| `noticeInfoBg` / `Border` | `--rez-notice-info-*` | `#E6F4EE` / `#4E7A68` | `#12352A` / `#4D8A73` | Informational banner surface & border |
| `noticeWarnBg` / `Border` | `--rez-notice-warn-*` | `#FEF3C7` / `#D97706` | `#3A2F0B` / `#F59E0B` | Warning / fallback limit notice |
| `noticeErrorBg` / `Border` | `--rez-notice-err-*` | `#FEE2E2` / `#DC2626` | `#3F1515` / `#F87171` | Error / failed-action banner |
| `noticeOkBg` / `Border` | `--rez-notice-ok-*` | `#DCFCE7` / `#16A34A` | `#0F3A24` / `#4ADE80` | Success confirmation banner |
| `railPrimary` / `Secondary` / `Neutral` | `--rez-rail-*` | `#072F1F` / `#166534` / `#4F6359` | `#B4F105` / `#4ADE80` / `#9DB2A8` | Hub card left rails (replaces raw blues/purples) |
| `progressTrack` / `Fill` | `--rez-prog-*` | `#E4ECE8` / `#072F1F` | `#1F3A2E` / `#B4F105` | Background job progress track & bar |
| `tooltipBg` / `Border` | `--rez-tooltip-*` | `#FFFFFF` / `#7D8C85` | `#152D23` / `#537666` | Hover preview bubble |

### 1.3 New Structural & Motion Tokens (Pin UI Craft Layer)

| Token Name (**NEW**) | CSS Variable | Light Value | Dark Value | Use |
|---|---|---|---|---|
| `spaceXs` / `spaceSm` / `spaceMd` / `spaceLg` / `spaceXl` | `--rez-sp-1` .. `--rez-sp-5` | `4px` / `8px` / `12px` / `16px` / `20px` | Same | Consistent optical rhythm |
| `radiusOuter` / `radiusInner` / `radiusChip` / `radiusPill` | `--rez-rad-outer` / `-inner` / `-chip` / `-pill` | `20px` / `12px` / `8px` / `999px` | Same | Concentric framing (`20px − 8px = 12px`) |
| `cardInnerBevel` | `--rez-card-bevel` | `inset 0 1px 0 rgba(255,255,255,0.85)` | `inset 0 1px 0 rgba(255,255,255,0.06)` | Crisp top hairline highlight on elevated cards |
| `cardLayerShadow` | `--rez-card-layer` | `0 1px 2px rgba(11,19,15,0.05), 0 8px 24px rgba(11,19,15,0.04)` | `0 1px 2px rgba(0,0,0,0.45), 0 8px 24px rgba(0,0,0,0.32)` | Two-layer contact + ambient shadow |
| `btnPressShadow` / `btnActiveShadow` | `--rez-btn-bevel` / `--rez-btn-active` | `inset 0 1px 0 rgba(255,255,255,0.16), 0 1px 2px rgba(5,28,18,0.16)` / `inset 0 2px 4px rgba(5,28,18,0.22)` | `inset 0 1px 0 rgba(255,255,255,0.22), 0 1px 2px rgba(0,0,0,0.35)` / `inset 0 2px 4px rgba(0,0,0,0.35)` | Tactile button lip & depressed `:active` state |
| `focusRingGlow` | `--rez-focus-glow` | `0 0 0 3px rgba(7,47,31,0.16)` | `0 0 0 3px rgba(180,241,5,0.22)` | Outer focus halo paired with `2px` outline |
| `durFast` / `durBase` / `durSlow` | `--rez-dur-fast` / `-base` / `-slow` | `120ms` / `180ms` / `260ms` | Same | Motion timing scale |
| `easeSpring` | `--rez-ease-spring` | `cubic-bezier(0.22, 1, 0.36, 1)` | Same | Snappy ease-out (Pin UI–inspired, no text jitter) |

---

## 2. Component System

> CSS rules target `data-testid` and `.st-key-*` selectors; `>` combinators work and are allowed.

### 2.1 Page Header (`.st-key-page_head`)
- **Structure (Unified on Scout, Library, Reader, Settings):**
  - Left: Eyebrow breadcrumb (`Research EZ · Step X/4` on workflow screens; `Research EZ` on Settings), Oswald uppercase H1 (`1.75rem`, `line-height: 1.35`, no emoji), optional 1-line subtitle (`0.875rem`, `--rez-caption`, max `72ch`).
  - Right: 4-step workflow bar (`.st-key-stepper`) on Scout & Library; compact step pill + tab toggle on Reader; single `22 × 22 px` `?` help circle flush right.
- **Help Circle Contrast Rule:** On light surfaces, the `22 × 22 px` `?` circle uses `--rez-lime` fill + `--rez-on-lime` `?` + **`1.5px solid var(--rez-forest)`** (`14.63:1` against `#FFFFFF`) so its graphical boundary exceeds 3.0:1.
- **Size / Radius / Spacing:** Min-height `74 px` (compact `56 px` on review-table & Reader); radius `var(--rez-rad-outer)` (`20px`); padding `14px 18px`; margin-bottom `10px`; surface `--rez-card`, border `1px solid var(--rez-border-soft)`, shadow `var(--rez-card-bevel), var(--rez-card-layer)`.

### 2.2 Step Bar (`.st-key-stepper`)
- **4-Step Alignment (Fixes FB-137):** `1 Scout` → `2 Library` → `3 Reader` → `4 Review & gaps` (matching sidebar). Reader pill reads `3/4`.
- **Size / Radius / Spacing:** Pill track (`var(--rez-rad-pill)`), height `38 px`, padding `4px`, gap `4px`, surface `--rez-surface-subtle`, border `1px solid var(--rez-border-soft)`. Each step button: `min-height: 30px`, padding `0 12px 0 4px`, number dot `22 × 22 px`.
- **States:**
  - *Current:* Fill `--rez-feature-bg` (`#072F1F` L / `#1A3E30` D), label `--rez-feature-text`, dot `--rez-lime` with `--rez-on-lime` numeral (lime sits on dark forest, ≥ 8:1).
  - *Inactive:* Transparent fill, `--rez-caption` label, `--rez-border-soft` dot with `--rez-heading` numeral.
  - *Hover:* Fill `--rez-row-hover`, text `--rez-heading` (`var(--rez-dur-fast)`).
  - *Focus-visible:* `2px solid var(--rez-focus)`, `box-shadow: var(--rez-focus-glow)`.
  - *Narrow (`≤ 1100 px`):* Active step label + numerals only for other steps (or compact `.rez-step-pill` `3/4` on Reader).

### 2.3 Cards (Spark Base + Pin UI Concentric Framing)
- **Variants:**
  1. *Standard card* (`st.container(border=True, key=...)`): Surface `--rez-card`, border `1px solid var(--rez-border-soft)`, radius `var(--rez-rad-outer)` (`20px`), padding `16px 18px`, shadow `var(--rez-card-bevel), var(--rez-card-layer)`.
  2. *Recessed inner well* (Idea Composer footer tray, Library filter tray, Reader Row 2): Surface `--rez-surface-subtle`, border `1px solid var(--rez-border-soft)`, radius `var(--rez-rad-inner)` (`12px`), padding `8px 12px`.
  3. *Featured dark card* (`.rez-kpi-feature`): Surface `--rez-feature-bg`, border `1px solid var(--rez-feature-border)`, text `--rez-feature-text`, muted `--rez-feature-muted`, radius `20px`.
  4. *Accent-rail card* (`.st-key-sc_hub_card_*`, warning/locked cards): Standard card + `4px solid` left rail (`--rez-rail-primary`, `--rez-rail-secondary`, `--rez-rail-neutral`, or `--rez-warn-rail`).
- **States:** Only **clickable** cards (Hub cards, Library project cards, clickable KPI tiles) lift on hover (`translateY(-2px)`, `--rez-card-shadow-hover`, `180ms var(--rez-ease-spring)`) and press slightly on `:active` (`scale(0.992)`). Static cards never lift.

### 2.4 KPI Tiles (`.rez-kpi-grid` & Library `.st-key-ls_kpi_*`)
- **Structure:** 4-column CSS grid (`repeat(4, minmax(0, 1fr))` on ≥ 1100 px; `2 × 2` at `1024 px`), gap `12px`. Icon tile `38 × 38 px` (`radius: 12px`), Oswald tabular numeral (`1.75rem`, weight `600`, `--rez-heading`), 1-line label (`0.8rem`, `--rez-caption`).
- **States:** Default (`--rez-card`), Hover (clickable lift + border `--rez-forest`), Active filter (`2px solid var(--rez-forest)`, `--rez-pill-bg` tint), Zero-value (non-clickable muted state; no dead-end "Choose a project" notice).

### 2.5 Tables
- **Outer Frame:** Radius `18px`, border `1px solid var(--rez-border-soft)`, surface `--rez-card`, shadow `var(--rez-card-layer)`, `overflow: hidden`.
- **A. Scout Review Table (`.st-key-sc_rtable_*`):** Sticky header (`36px`, `--rez-table-head-dark-bg` / `--rez-table-head-dark-text`); inset rows (`min-height: 44px`, `padding: 6px 12px`, `margin: 2px 6px`, `border-radius: 10px`). Hover: `--rez-row-hover`. *Kept:* `--rez-ok-bg` tint + `3px` `--rez-forest` rail (full contrast, no `opacity: 0.6`). *Discarded:* `--rez-surface-subtle` fill, strikethrough `--rez-caption` (no `opacity: 0.52`).
- **B. Library Paper List (`.st-key-ls_papers`):** Header (`--rez-table-head`), 2-line paper rows (`min-height: 54px`): checkbox | star | year | 2-line title + 1-line metadata | 1 action button (`Read` / `Add PDF`) + compact `⋮` popover (`Details`, `Delete`).
- **C. Synthesis Matrix (`st.data_editor` / `st.dataframe`):** Uses `dataframeHeaderBackgroundColor`, `width="stretch"`, `row_height=38`.

### 2.6 Buttons (All 5 Variants)
- **Shared Geometry:** Standard height `36 px` (`min-height: 2.25rem`), compact `30 px`, radius `12 px` (`buttonRadius = "0.75rem"`), padding `12px–14px` (compact `8px–10px`), font `0.875rem` weight `600` (primary `700`), `white-space: nowrap` for short actions.
- **Tactile Press (Pin UI):** Enabled primary/secondary/danger buttons carry `box-shadow: var(--rez-btn-bevel)`, hover `-1px`, and `:active:not(:disabled)` `transform: translateY(0) scale(0.98)` + `box-shadow: var(--rez-btn-active)` (`75ms`). Disabled buttons have `box-shadow: none` and `transform: none !important`.

| Variant | Streamlit Implementation | Default | Hover | Focus-Visible |
|---|---|---|---|---|
| **Primary** | `st.button(..., type="primary")` | `--rez-btn-primary-bg` (`#072F1F` L / `#B4F105` D) + `--rez-btn-primary-text` | `--rez-btn-primary-hover`, `-1px` lift | `2px solid var(--rez-focus)` + `--rez-focus-glow` |
| **Secondary** | `st.button(..., type="secondary")` | `--rez-btn-secondary-bg`, `1px solid var(--rez-border)`, `--rez-text` | `--rez-btn-secondary-hover`, border `--rez-forest` | `2px solid var(--rez-focus)` + `--rez-focus-glow` |
| **Tertiary** | `st.button(..., type="tertiary")` | Transparent, no border, `--rez-btn-tertiary-text` | `--rez-btn-tertiary-hover`, radius `10px` | `2px solid var(--rez-focus)` |
| **DISABLED** *(FB-141)* | `disabled=True` on any button type | `--rez-btn-disabled-bg`, `1px solid var(--rez-btn-disabled-border)`, `--rez-btn-disabled-text`, **`opacity: 1 !important`**, `cursor: not-allowed` | None | Not focusable |
| **Danger** | No native `type="danger"`. Use key suffix `.st-key-*_danger_trigger` (outlined) & `.st-key-*_danger_confirm` (solid) | *Trigger:* `--rez-btn-danger-outline-*`. *Confirm:* `--rez-btn-danger-bg` + `--rez-btn-danger-text` | *Trigger:* border `--rez-btn-danger-bg`. *Confirm:* `--rez-btn-danger-hover` | `2px solid var(--rez-btn-danger-bg)` |

> **FB-141 CSS rule:** active fills must not apply to disabled buttons; each button type (`stBaseButton-primary`, `-secondary`, `-tertiary`) gets a `:disabled` rule with `--rez-btn-disabled-*` and `opacity: 1`, excluding the `lr_*` keys of screen 4.

### 2.7 Inputs & Selection Controls
- **Size / Radius / Spacing:** Height `38 px`, radius `12 px` (`baseRadius = "0.75rem"`), horizontal padding `12px`, label `0.82rem` weight `600` (`--rez-heading`), label-to-input gap `4px`, field gap `10px`.
- **States:** Default (`--rez-card`, **`1px solid var(--rez-border)`** ≥ 3:1), Hover (border `--rez-forest`), Focus (`2px solid var(--rez-focus)` + `--rez-focus-glow`), Disabled (`--rez-btn-disabled-*`).
- **Tab Strips (`st.tabs`) & Segmented Controls:** Recessed track (`--rez-surface-subtle`, `padding: 4px`, `gap: 4px`), elevated active pill (`--rez-tab-active-bg` / `--rez-pill-bg`, `160ms var(--rez-ease-spring)`). *(Note: Streamlit reruns do not support Motion's cross-tab `layoutId` sliding without JS.)*
- **File Uploader (`[data-testid="stFileUploaderDropzone"]`):** `1.5px dashed var(--rez-border)`, radius `var(--rez-rad-inner)`, `--rez-surface-subtle`; `:hover` / `:focus-within` highlights border to `--rez-forest`.
- **Localization Note (FB-150):** Pass translated `placeholder=t(...)` on `st.multiselect` / `st.selectbox`. Internal `st.file_uploader` dropzone copy ("Drag and drop file here", "Limit 200MB per file", "Browse files") has no confirmed Streamlit 1.67 Python translation parameter — keep a translated helper caption above it.

### 2.8 Badges & Pills
- **Rule:** Icon + text + colour via Streamlit `:color-badge[...]` (`yellow`, `blue`, `gray`, `green`, `red`, `orange`).
- **Size / Radius / Spacing:** Height `22–24 px`, radius `999 px`, padding `2px 9px`, font `0.75rem` weight `600`.
- **Mapping:** `T1` (`yellow`), `T2` / Verified (`blue`), `T3` / Neutral (`gray`), Ready / Supported (`green`), Partial / `Free-Local` (`orange`), Error / Missing PDF (`red`).

### 2.9 Notices & Alerts (With Dismissal Rules)
Native `st.info` / `st.warning` / `st.error` / `st.success` have **no** `dismissible` or `help` parameter in Streamlit 1.67 (fixes FB-138).

| Tier | When to Use | Visual Style | Dismissal |
|---|---|---|---|
| **1. Transient Toast** (`st.toast`) | Short confirmations (`Saved 3 papers`, `Note saved`) | Native Streamlit toast | Auto-dismisses (4 s default) or native `×`. |
| **2. Dismissible Inline Banner** (`st.container(key="rez_notice_*")` with message + `:material/close:` tertiary button) | Recoverable API errors (FB-144), HTTP 403 PDF download failures (FB-138), Field search conflicts (FB-134), Free-Local notice | Radius `14px`, padding `10px 14px`, `4px` left rail, `--rez-notice-*-bg/border` | Clicking `:material/close:` pops the notice's `st.session_state` key and reruns. Auto-clears on next success or task switch. |
| **3. Persistent Callout** (`st.info` / `st.warning`) | Permanent invariants (e.g., Settings privacy note) | Radius `14px`, padding `10px 14px` | Not dismissed; never used for transient errors or tracebacks. |

### 2.10 Dialogs (`@st.dialog`)
- **Streamlit 1.67 Parameters:** Use integer pixel widths (`width=860` for Scout/Reader Team Chats; `width=620` for Paper Detail & Paper Preview), `dismissible=True`, and `on_dismiss=<callback>` to preserve background jobs or clear dialog state when closed.
- **Single Close Mechanism (Fixes FB-146):** Rely solely on `@st.dialog`'s native `×` / `Esc` + `on_dismiss`. **Remove** the duplicate `"Hide"` button (`rm_team_hide`) and `button[data-rez-hide]` hack. Add a 1-line translated subtitle when a job is active: *"Closing this window keeps the search/draft running in the background."*
- **Theme-Safe Form Inset (Fixes FB-153):** Inside Scout Team Chat, messages sit in `.st-key-sc_chat_scroll` (`--rez-chat-canvas`), while HITL forms sit in `.st-key-sc_chat_form` (`--rez-chat-form-bg`, border `1px solid var(--rez-border-soft)`, radius `16px`, padding `14px 16px`).

### 2.11 Progress Indicators
- **Rule of One Active View (Fixes FB-146):** When a Team Chat dialog is open, progress lives *only* inside the dialog. When closed while a job runs, show **one** inline `.st-key-bg_card_*` card (translated node label — never raw `sc_node_confirm_keywords` (FB-143), `st.progress`, timer, `Open`, `Cancel` danger-outline). Show the compact sidebar job pill only when the user is on a *different* screen.

### 2.12 Empty States (`.st-key-empty_*`)
- Max `640 px`, padding `28px 24px`, radius `20px`, `1.5px dashed var(--rez-border)`, surface `--rez-card`, shadow `none`. Contains: `40 × 40 px` Material icon tile, 1 concise title, 1 explanatory sentence, and **1 Primary CTA**.

### 2.13 Sidebar (`[data-testid="stSidebar"]`)
- **Geometry:** `260 px` wide on `≥ 900 px`, dark forest (`--rez-sidebar-bg`).
- **Logo (`st.logo`):** Native `st.logo(..., size="large")` renders at `32 px` max. To display at `40 px`, apply CSS override on `[data-testid="stSidebarHeader"] img`.
- **Structure:** Brand block → `Workspace` (`1. Scout` with collapsible 4 sub-links, `2. Library`, `3. Reader`, `4. Review & gaps`) → divider → `System` (`Settings`) → conditional background job pill → bottom-pinned `Interface` (`VI | EN | 繁體` pills, active `--rez-lime` with `--rez-on-lime`).
- **Active Link:** `4px` left `--rez-lime` bar, `rgba(255,255,255,0.08)` fill, `--rez-sidebar-active` bold text.

### 2.14 Motion & Reduced-Motion Guardrail
- State-driven CSS transitions only (`:hover`, `:active`, `:focus-visible`, `75ms–180ms`). Do **not** attach `@keyframes` entrance animations to inner cards (they replay on Streamlit reruns).
- Mandatory `@media (prefers-reduced-motion: reduce)` rule in `ui/v2/style_v2.css` setting `animation-duration: 0.01ms !important` and `transition-duration: 0.01ms !important`.

---

## 3. Per-Screen Wireframes (`1366 × 768`)

**Usable above-the-fold area:** `~1010 px` wide (`1366 − 260` sidebar − gutters) × `~714 px` tall (`768 − 54` top bar).

### 3.1 Screen 1A — Scout Hub
```text
+--------------------+----------------------------------------------------------------------+
| Sidebar (260px)    | [Page Header ~82px]                                                  |
| [Logo 32/40px]     | Research EZ · Step 1/4               [(1) Scout][ 2 Library][3][4] ? |
| WORKSPACE          | SCOUT & SHORTLIST — Discover papers from an idea or target field.    |
| | 1. Scout     [v] +----------------------------------------------------------------------+
|   | Idea chat      | [Dismissible Notice ~44px, if keys missing]                          |
|   | Field search   | [!] Free-Local mode: No AI key, public OpenAlex limits. [Details][x] |
|   | History        +----------------------------------+-----------------------------------+
|   | Locked         | [= Rail Primary]                 | [= Rail Secondary]                |
| 2. Library         | Idea chat [Free-Local]           | Field search [Free-Local]         |
| 3. Reader          | Turn an idea into search queries | Scan top journals by field/year.  |
| 4. Review & gaps   | [ Start idea chat ] (Primary)    | [ Scan by field ] (Primary)       |
| SYSTEM             +----------------------------------+-----------------------------------+
|   Settings         | [= Rail Neutral]                 | [= Rail Warn]                     |
| INTERFACE          | History [4]                      | Locked features [0/4]             |
| [VI] [EN] [繁體]   | Reopen saved searches            | See which features need API keys. |
|                    | [ Open history ] (Secondary)     | [ View details ] (Secondary)      |
|                    +----------------------------------+-----------------------------------+
|                    | 4 papers in Library · 1 in Inbox        [ Next: 2. Library -> ] (Sec)|
+--------------------+----------------------------------------------------------------------+
```
- **Visible without scrolling (`~580 px`):** Header (4-step bar), dismissible notice, all 4 hub cards (`2 × 2`), and bottom bar pointing to `2. Library` (FB-137).

### 3.2 Screen 1B — Scout: Idea Chat
- **Visible without scrolling (`~520 px`):** `[<- Hub]` (`30 px`), `.st-key-page_head` (`76 px`), optional dismissible notice (`40 px`), Idea Composer card (`270 px`: `text_area` on `--rez-card` + recessed `--rez-surface-subtle` footer tray with example pills, counter, `Build queries` Primary CTA, `Options` popover), and complete 4-agent strip (`76 px`).

### 3.3 Screen 1C — Scout: Field Search (Form & Review Table)
- **Form State (`~515 px` visible):** `[<- Hub]`, `.st-key-page_head` (`72 px`), Criteria Card (`320 px`: fields multiselect, journal, scan mode, min tier, year slider, optional keywords, `[ Search papers ]` Primary CTA that runs directly without duplicate popup — FB-145, `[ Reset ]` Tertiary), and 4-agent strip (`72 px`). Remove below-the-fold `sc_field_chat`.
- **Review Table / HITL #2 (`714 px` locked flex shell):**
  - Compact header (`54 px`) + 2-row filter tray (`68 px`) + scrollable `.st-key-sc_rtable_*` (`~480 px`, showing **5–6 papers**, fixing FB-147) + pinned bottom Save bar (`52 px`, `[ Save (0) ]` **disabled** with readable contrast when 0 selected — FB-139, FB-141).

### 3.4 Screen 1D (History) & Screen 1E (Locked Features)
- **History (`~620 px`):** `[<- Hub]`, `.st-key-page_head`, card with sticky date filter + 4–5 saved run cards visible.
- **Locked Features (`~640 px`):** `[<- Hub]`, `.st-key-page_head`, 4 service cards in 1 row (`170 px`) + Spark-bordered fallback matrix table (`280 px`).

### 3.5 Screen 2A — Library Dashboard
- **Visible without scrolling (`~460–650 px`):** Unified `.st-key-page_head` (`82 px`, 4-step bar + `[ + New project ]` popover), 4 Spark KPI cards (`84 px`, dark featured `Ready to read`), conditional Inbox strip (`54 px`), and first 1–2 rows of project cards (`2` columns).

### 3.6 Screen 2B — Library Project Workspace & Paper Detail Dialog
- **Visible without scrolling (`~640 px`):** Workspace header card (`64 px`: `[<- Projects]`, project name, `[Actions v]`, `[+ New]`, high-contrast tabs `Papers & PDFs` | `Citation expansion` — FB-152), **2-row recessed filter tray** (`96 px`: Row 1 = Search `40%` + PDF `30%` + Status `30%`; Row 2 = Source + Tier + Sort + Key checkbox — zero clipped labels at `1366 px`, FB-152), 4–5 paper rows (`410 px`), and bottom action bar (`48 px`: `[ Read selected (0) ]` disabled with high contrast — FB-141, plus bulk move).
- **Paper Detail Dialog (`width=620`, `dismissible=True`):** Native `×` only; `Project & Reading Status` + `PDF` (open-access download with **dismissible warning banner on HTTP 403**, never a traceback — FB-138; browser/proxy links; `file_uploader`).

### 3.7 Screen 3A — Reader: Read Paper Tab (≤ 2 Control Rows Above PDF + Bottom Page Controls)
```text
+--------------------+----------------------------------------------------------------------+
| Sidebar (260px)    | [ROW 1 — Reader Header Capsule ~48px, sticky]                        |
|                    | [3/4] [Project v] [Paper v] [ *Read paper* | Synthesis (1) ] [2/3] ? |
|                    +----------------------------------------------------------------------+
|                    | [ROW 2 — Reading & PDF Bar ~48px, sticky]                            |
|                    | [<][ 1 ]/8 [>] | [Table v] [Columns (4) v] [Assign][Trans]           |
|                    |                | [Meta & Notes v]  [ :material/smart_toy: AI Team ]   |
|                    +----------------------------------------------------------------------+
|                    | [PDF Canvas — ~545px visible above the fold (y ≈ 160 to 705)]        |
|                    |  Algorithm aversion in forecasting decisions - page 1                |
|                    |  ...                                                                 |
|                    +----------------------------------------------------------------------+
|                    | [BOTTOM PAGE BAR ~42px — directly below PDF page (fixes FB-135)]     |
|                    | Page 1 of 8       [ <- Previous page ]  [ Next page -> ]   [^ Top]   |
+--------------------+----------------------------------------------------------------------+
```
- **Visible without scrolling:** Both compact rows (`≤ 106 px`), `~545 px` of PDF content (up from `~365 px`), and bottom page buttons directly beneath the PDF page when scrolled (FB-135).
- **Consolidation:** Reading status, Key toggle, Tier badge, Cite & Links, and Paper Note move into the **`Meta & Notes`** popover; extraction column pills move into the **`Columns (N)`** popover.
- **Implementation Note:** Confirm with engineering whether the Bottom Page Bar is added inside `components/pdf_annotator/frontend/index.html` (reusing existing prev/next bindings, zero rerun flicker) or rendered as pure Streamlit buttons immediately below the component.

### 3.8 Screen 3B — Reader: Synthesis Table Tab
- **Visible without scrolling (`~620 px`):** Row 1 header (`48 px`), table toolbar (`48 px`: table picker, `+ New`, `Edit`, `Delete`, `CSV`, `Excel`, `Key only`, `"Column colors"` legend — renamed from `"Package C2"` / FB-149), `st.data_editor` (`430 px`, with **`1. No.` before `2. Paper title`** — FB-149), and bottom Save + `Next: 4. Review & gaps` bar (`48 px`).

### 3.9 Settings
- **Visible without scrolling (`~530 px`):** Unified `.st-key-page_head` (`76 px`), high-contrast tabs (`API & models` | `Preferences`), persistent privacy callout (`42 px`), and Primary AI Key card (`290 px`, with `Verify key`, `Save`, `Remove` **disabled when input is empty** — FB-151).

---

## 4. Icon Rule & Multilingual Button Label Rules (`vi`, `en`, `zh-TW`)

### 4.1 One Icon Family
- Use **Google Material Symbols Rounded** (`:material/<name>:`) exclusively across all buttons, nav links, popovers, notices, and badges. **Zero Unicode emoji** in UI chrome (agent 3D avatars remain only in the agent strip and chat bubbles).

### 4.2 Writing Rules for Button Labels
1. **Formula:** `Verb + short noun` (1–3 words in `vi`/`en`; 2–4 chars in `zh-TW`). Sentence case only (never `ALL CAPS` on buttons).
2. **Counts:** Use compact parentheses: `Lưu (3)` / `Save (3)` / `儲存 (3)`.
3. **Slot Budgets (`1366 px`):** Primary CTA (`18 vi / 16 en / 6 zh-TW`), Table Row Action (`10 / 10 / 4`), Toolbar (`12 / 12 / 5`), Segmented Option (`11 / 11 / 4`), Sidebar Nav (`20 / 18 / 8`), Dialog Footer (`15 / 14 / 6`).

| Context | `vi` | `en` | `zh-TW` |
|---|---|---|---|
| Scout hub: Idea CTA | `Tìm từ ý tưởng` | `Start idea chat` | `探索研究點子` |
| Scout hub: Field CTA | `Quét lĩnh vực` | `Scan by field` | `依領域搜尋` |
| Scout hub: Next step | `Sang 2. Thư viện` | `Next: 2. Library` | `前往 2. 文獻庫` |
| Idea chat submit | `Tạo truy vấn` | `Build queries` | `產生查詢` |
| Review table save | `Lưu (0)` / `Lưu 3 bài` | `Save (0)` / `Save 3` | `儲存 (0)` / `儲存 3 篇` |
| Library row: open PDF | `Đọc bài` | `Read` | `閱讀` |
| Library row: no PDF | `Thêm PDF` | `Add PDF` | `加入 PDF` |
| Library bulk read | `Đọc bài đã chọn (0)` | `Read selected (0)` | `閱讀已選 (0)` |
| Reader: highlight / translate | `Gán cột` / `Dịch` | `Assign` / `Translate` | `標註欄位` / `翻譯` |
| Reader: AI team | `Đội ngũ AI` | `AI Team` | `AI 團隊` |
| Settings: verify key | `Kiểm tra` | `Verify key` | `驗證金鑰` |

---

## 5. UX Proposals for FB-134 to FB-153

Effort: **S** (≤ 0.5 d), **M** (1–2 d), **L** (3+ d).

| ID | Pri | Problem | Proposed Behaviour | Effort | Product Decision? |
|---|---|---|---|---|---|
| **FB-134** | P1 | Field search runs with unreviewed shortlist open, fails to overwrite, un-dismissible notice squeezes Reader (not yet reproduced). | Guard submission when `H2` or `J` is active; route all errors to Dismissible Inline Banner (§2.9) scoped to active screen. Request screenshot from Hân. | **M** | **Yes** — Need screenshot from Hân. |
| **FB-135** | P1 | Reader has ~20 controls in 5 rows (`y ≈ 325 px`) above PDF and no bottom page buttons. | Collapse to **≤ 2 rows** (`≤ 106 px`, §3.7) via `Meta & Notes` and `Columns` popovers; add **Bottom Page Bar** below PDF. | **M** | No. |
| **FB-136** | P1 | Idea chat merges keywords (`k1 + k2` ANDed) and sets `exact_queries`, returning too few results. | Show individual and combined queries separately in HITL #1 checkboxes with short note; keep auto-broadening available when hits < threshold. | **M** | **Yes** — Hân to choose default broadening rule. |
| **FB-137** | P1 | 4 steps in sidebar vs 3 in header; Reader `2/3`; Hub skips Library; inconsistent Library headers; mixed icons; raw hexes. | Standardize on **4 steps** (`1 Scout → 2 Library → 3 Reader → 4 Review & gaps`), unified `.st-key-page_head`, Material icons only, zero raw hexes. | **M** | **Yes** — Confirm Library is Step 2/4. |
| **FB-138** | **P0** | Failed open-access PDF download crashes dialog (`st.warning(..., help=)` invalid kwarg). | Remove `help=`; catch HTTP/network errors and render Dismissible Warning Banner in dialog. | **S** | No. |
| **FB-139** | P1 | `"Save 0 picks"` enabled; closes table without saving. | Disable Save when `n_kept == 0`; keep table open until `n_kept >= 1` and DB write succeeds. | **S** | No. |
| **FB-140** | P1 | Switching Idea ↔ Field silently drops other mode's table/ticks and allows concurrent searches. | Store run state per mode (`sc_thread_idea` / `sc_thread_field`); block launching a second job while `sc_job` runs. | **M** | **Yes** — Per-mode drafts vs confirm-discard modal. |
| **FB-141** | **P0** | Disabled primary buttons unreadable in Light (white-on-white) and look enabled in Dark. | Scope active fills with `:not(:disabled)`; add a `:disabled` rule per button type (§0 item 4) using `--rez-btn-disabled-*` (`opacity: 1`). | **S** | No. |
| **FB-142** | P1 | No-key Idea chat gives 0–1 weak query, asks meaning of `"AI"`, says `"1-2 keywords"` when 5 accepted. | Improve no-key heuristic extractor (≥ 2 starter queries, ignore common acronyms like `AI`); update copy to `1–5 queries` in `vi`/`en`/`zh-TW`. | **M** | No. |
| **FB-143** | P2 | Progress card renders raw `sc_node_confirm_keywords`. | Translate all LangGraph node keys in `vi`/`en`/`zh-TW` + add fallback formatter in `bg_ui.py`. | **S** | No. |
| **FB-144** | P1 | OpenAlex failure leaves popup silent, shows raw English exception behind, wipes criteria. | Preserve criteria in session state; map errors to translated Dismissible Error Banner inside active view + `[ Retry ]`. | **M** | No. |
| **FB-145** | P1 | Field search asks criteria twice, banner mentions `"1-2 keywords"`, redundant `sc_field_chat` below fold. | Single-step submit (skip duplicate HITL #1 popup); fix banner copy; remove `sc_field_chat`. | **M** | **Yes** — Confirm single-step Field submit. |
| **FB-146** | P2 | Duplicate progress card + popup; Reader Team dialog has both `"Hide"` and `×`. | Suppress page progress card while dialog is open; remove `"Hide"` and use `@st.dialog(..., dismissible=True, on_dismiss=...)`. | **S** | No. |
| **FB-147** | P2 | Review table shows ~2 papers at `1366 × 768`; Save button below fold. | Compact header (`54 px`) + 2-row filter (`68 px`) + `100dvh` flex shell pinning Save bar (`52 px`) so **5–6 rows + Save** fit. | **M** | No. |
| **FB-148** | P1 | No-key Reader Team copies p.1 sentence 1 into `"Theory"` and marks `"Verified p.1"`; skip says `"Already filled by hand"` on empty cell. | Never mark no-key fallback as `Verified`; require AI key for auto-draft (or label strictly `"Unverified excerpt"`). Fix skip label to `"Skip cell"` when empty. | **M** | **Yes** — Disable auto-draft without key vs unverified mode. |
| **FB-149** | P2 | Synthesis table puts `2. Paper title` before `1. No.`, shows `"Package C2"`, hints at missing `"Read with AI"`. | Reorder `1. No.` → `2. Paper title`; rename to `"Column colors"` (`vi`/`en`/`zh-TW`); match hint to `AI Team`. | **S** | No. |
| **FB-150** | P2 | English Streamlit defaults in `vi`/`zh-TW` (`"Choose options"`, `"Upload"`, `"200MB per file"`). | Pass localized `placeholder=t(...)` on selects; add translated helper caption above `st.file_uploader` (platform limit). | **S** | No. |
| **FB-151** | P2 | Settings `Save` / `Check key` enabled on empty input and reply `"Invalid key"`. | Disable `Verify key` and `Save` when `not key_input.strip()`. | **S** | No. |
| **FB-152** | P2 | Library filters clip at `1366 px`; selected tab low contrast in Dark. | Split filter bar into 2 rows (§3.6); style active tab with `--rez-tab-active-*`. | **S** | No. |
| **FB-153** | P1 | Dark theme: Scout chat popup places criteria form on light-blue gradient (invisible labels). | Replace hardcoded gradient with `--rez-chat-canvas` and wrap HITL forms in `.st-key-sc_chat_form` (`--rez-chat-form-bg`). | **S** | No. |

---

## 6. Acceptance Checklist (Per Screen)

### Global
- [ ] `[Token/CSS Test]` `.streamlit/config.toml` uses `[theme.light.sidebar]` / `[theme.dark.sidebar]` with valid keys (`backgroundColor`, `textColor`, `secondaryBackgroundColor`, `borderColor`, `primaryColor`, `linkColor`) matching `theme_tokens.py`.
- [ ] `[Token/CSS Test]` Zero raw `#RGB`/`#RRGGBB` literals in `ui/v2/style_v2.css`; `@media (prefers-reduced-motion: reduce)` present.
- [ ] `[Token/CSS Test]` Every pair in `TEXT_PAIRS` ≥ **4.5:1** in Light & Dark; interactive borders (`#7D8C85` L / `#537666` D) ≥ **3.0:1**; lime `#B4F105` never text on light surfaces and never un-outlined on light surfaces.
- [ ] `[Token/CSS Test]` All new UI strings exist in `vi`, `en`, and `zh-TW`.
- [ ] `[Screenshot]` Disabled buttons readable in Light and clearly disabled in Dark (FB-141); enabled primary buttons use lime `#B4F105` in Dark; zero Unicode emoji in UI chrome (FB-137).

### Sidebar
- [ ] `[Screenshot]` `260 px` dark forest sidebar; `st.logo(size="large")` (or `40 px` CSS override); 4 numbered workflow links matching step bar; active link has `4 px` lime bar; `VI | EN | 繁體` at bottom.

### Screen 1 — Scout
- [ ] `[Screenshot]` **Hub (`1366 × 768`):** Header (4-step bar), dismissible notice, 4 hub cards (Spark rails), and bottom bar pointing to `2. Library` fit without scrolling (FB-137).
- [ ] `[Screenshot]` **Idea Chat & Popup (Light & Dark):** Composer + 4-agent strip fit above fold; popup (`width=860`, `dismissible=True`) has single `×`, solid `--rez-chat-form-bg` form card, readable Dark labels (FB-146, FB-153).
- [ ] `[Screenshot]` **Field Search & Review Table (`1366 × 768`):** Single-step form with no `sc_field_chat` (FB-145); review table shows **≥ 5 rows + pinned Save bar** without page scroll; `Save (0)` disabled (FB-139, FB-141, FB-147).
- [ ] `[AppTest]` No-key Idea chat returns ≥ 2 editable queries (FB-142); Idea ↔ Field switch preserves ticks and blocks concurrent jobs (FB-140); all node labels translated (FB-143); OpenAlex error preserves criteria and shows dismissible banner (FB-144).

### Screen 2 — Library
- [ ] `[Screenshot]` **Dashboard (`1366 × 768`):** Unified `.st-key-page_head` (4-step bar), 4 Spark KPI cards, and first project cards fit above fold (FB-137).
- [ ] `[Screenshot]` **Workspace (`1366 × 768`, Light & Dark):** High-contrast active tab in Dark; zero truncated filter labels in `vi`/`en`/`zh-TW`; `Read selected (0)` disabled and readable (FB-141, FB-152).
- [ ] `[AppTest]` **Paper Detail (`width=620`):** HTTP 403 download renders dismissible warning banner with zero traceback (FB-138).

### Screen 3 — Reader
- [ ] `[Screenshot]` **Read Paper (`1366 × 768`, `vi`/`en`/`zh-TW`):** ≤ 2 control rows (`≤ 106 px`) above PDF; PDF starts at `y ≤ 175 px`; step pill reads `3/4`; bottom `Previous` / `Next` page buttons visible after scrolling to page bottom (FB-135, FB-137).
- [ ] `[Screenshot]` **REZC Team Dialog (`width=860`):** Single native `×` close button (FB-146).
- [ ] `[AppTest]` **No-key REZC Team:** Never marks fallback as `Verified`; empty cell skip does not say `"Already filled by hand"` (FB-148).
- [ ] `[Screenshot]` **Synthesis Table:** `1. No.` before `2. Paper title`; no `"Package C2"` / `"Gói C2"`; hint matches `AI Team` (FB-149).

### Settings
- [ ] `[Screenshot / AppTest]` Unified `.st-key-page_head`, high-contrast tabs, privacy callout, and Primary AI Key card fit above fold; `Verify key`, `Save`, and `Remove` disabled when input is empty (FB-141, FB-151).