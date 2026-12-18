"""Design tokens of the "Spark" look (FB-91, docs/specs/archive/ui-spark.md; earlier: "Scholarly calm" FB-89,
"Research Lab" FB-90).

One place for every colour of the light and dark themes:
- .streamlit/config.toml repeats the Streamlit theme keys, the sidebar keys and the badge palette
  (tests/test_ui_theme.py checks they match);
- css_vars() turns the extra tokens (card, sidebar, forest, lime, featured card...) into CSS variables
  that ui/v2/style_v2.css uses, for the theme that is active in the browser;
- ui/classic_tools.py paints its sticky bars with page_background().

Palette: Spark Admin v1.0.0 (MIT, Spark Admin Dev / ThemeWagon), look only, rebuilt here; captions and
badge texts darkened where the template's colours fell below WCAG 4.5:1. No text here.
"""

from __future__ import annotations

import re

# Streamlit theme keys that config.toml must repeat for [theme.light] / [theme.dark]
THEME_KEYS = ["primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor", "linkColor",
              "borderColor", "dataframeHeaderBackgroundColor"]
# Streamlit badge palette (":yellow-badge[...]" etc.): config key -> token
BADGE_KEYS = {f"{c}{part}Color": f"badge_{c}_{'bg' if part == 'Background' else 'text'}"
              for c in ("yellow", "blue", "gray", "green", "red", "orange") for part in ("Background", "Text")}
# [theme.<x>.sidebar] keys -> token
SIDEBAR_KEYS = {"backgroundColor": "sidebarBackgroundColor",
                "secondaryBackgroundColor": "sidebarSecondaryBackgroundColor",
                "textColor": "sidebarTextColor", "borderColor": "sidebarBorderColor",
                "primaryColor": "sidebarPrimaryColor", "linkColor": "sidebarLinkColor",
                "codeTextColor": "sidebarTextColor", "codeBackgroundColor": "sidebarSecondaryBackgroundColor"}

LIGHT = {
    # Streamlit theme keys (config.toml [theme.light])
    "primaryColor": "#072F1F",
    "backgroundColor": "#F4F6F5",
    "secondaryBackgroundColor": "#EEF2F0",
    "textColor": "#0B130F",
    "linkColor": "#166534",
    "borderColor": "#7D8C85",
    "dataframeHeaderBackgroundColor": "#F8FAF9",
    # sidebar (config.toml [theme.light.sidebar]): Spark's dark forest in both themes
    "sidebarBackgroundColor": "#051C12",
    "sidebarSecondaryBackgroundColor": "#1A3E30",
    "sidebarTextColor": "#D1DFD8",
    "sidebarBorderColor": "#2A4A3C",
    "sidebarPrimaryColor": "#B4F105",
    "sidebarLinkColor": "#C1F824",
    "sidebarMuted": "#A3B8AE",
    "sidebarActive": "#FFFFFF",
    # badge palette (pills: always icon + text + colour)
    "badge_yellow_bg": "#FEF3C7", "badge_yellow_text": "#854D0E",     # Tier 1 (amber)
    "badge_blue_bg": "#E6F4EE", "badge_blue_text": "#072F1F",         # Tier 2 / verified (forest)
    "badge_gray_bg": "#EEF2F0", "badge_gray_text": "#3F5249",         # Tier 3 / neutral
    "badge_green_bg": "#DCFCE7", "badge_green_text": "#166534",       # supported
    "badge_red_bg": "#FEE2E2", "badge_red_text": "#991B1B",           # not supported
    "badge_orange_bg": "#FFEDD5", "badge_orange_text": "#9A3412",     # partial / warning
    # extra tokens (CSS variables)
    "avatarBackground": "#FFFFFF",
    "card": "#FFFFFF",
    "cardShadow": "0 10px 30px rgba(11, 19, 15, 0.04)",
    "cardShadowHover": "0 20px 50px rgba(11, 19, 15, 0.08)",
    "borderSoft": "#E4ECE8",
    "surfaceSubtle": "#F8FAF9",
    "heading": "#0B130F",
    "caption": "#4F6359",
    "accent": "#854D0E",
    "accentSoft": "#FEF3C7",
    "warnRail": "#D97706",
    "pillBackground": "#E6F4EE",
    "pillText": "#072F1F",
    "okBackground": "#DCFCE7",
    "okText": "#166534",
    "quoteBackground": "#F8FAF9",
    "focus": "#072F1F",
    "forest": "#072F1F",
    "forestDark": "#051C12",
    "forestLight": "#1A3E30",
    "lime": "#B4F105",
    "limeHover": "#C1F824",
    "limeSoft": "rgba(180, 241, 5, 0.15)",
    "rowHover": "rgba(180, 241, 5, 0.06)",
    "onLime": "#051C12",
    "featureBackground": "#072F1F",
    "featureText": "#FFFFFF",
    "featureMuted": "#C9D8D0",
    "featureBorder": "#072F1F",
    "btnPrimaryBg": "#072F1F",
    "btnPrimaryText": "#FFFFFF",
    "btnPrimaryHover": "#051C12",
    "btnTonalBg": "#E3EEE7",
    "btnTonalBorder": "#668976",
    "btnTonalText": "#153D2A",
    "btnTonalHover": "#CFDFD4",
    "btnOutlineBorder": "#657F70",
    "btnSecondaryBg": "#F8FAF9",
    "btnDisabledBg": "#E4ECE8",
    "btnDisabledText": "#4F6359",
    "btnDisabledBorder": "#CBD5D0",
    "tierOnBg": "#DCE3DF",
    "tierOnBorder": "#7D8C85",
    "btnSecondaryHoverBg": "#EEF2F0",
    "btnTertiaryText": "#072F1F",
    "btnTertiaryHoverBg": "rgba(7,47,31,0.06)",
    "btnDangerBg": "#B91C1C",
    "btnDangerHover": "#991B1B",
    "btnDangerText": "#FFFFFF",
    "btnDangerOutlineText": "#991B1B",
    "btnDangerOutlineBg": "#FEF2F2",
    "btnDangerOutlineBorder": "#B91C1C",
    "tabActiveBg": "#E6F4EE",
    "tabActiveText": "#072F1F",
    "tabActiveBorder": "#072F1F",
    "tableHeaderDarkBg": "#072F1F",
    "tableHeaderDarkText": "#FFFFFF",
    "chatCanvasBg": "#EAF3EF",
    "chatFormBg": "#FFFFFF",
    "chatBubbleBotBg": "#FFFFFF",
    "chatBubbleUserBg": "#072F1F",
    "chatBubbleUserText": "#FFFFFF",
    "chatTraceBg": "#DCE8E2",
    "noticeInfoBg": "#E6F4EE",
    "noticeInfoBorder": "#4E7A68",
    "noticeWarnBg": "#FEF3C7",
    "noticeWarnBorder": "#D97706",
    "noticeErrorBg": "#FEE2E2",
    "noticeErrorBorder": "#DC2626",
    "noticeOkBg": "#DCFCE7",
    "noticeOkBorder": "#16A34A",
    "railPrimary": "#072F1F",
    "railSecondary": "#166534",
    "railNeutral": "#4F6359",
    "progressTrack": "#E4ECE8",
    "progressFill": "#072F1F",
    "tooltipBg": "#FFFFFF",
    "tooltipBorder": "#7D8C85",
}

DARK = {
    "primaryColor": "#15803D",   # Streamlit draws white text on it (5.0:1); our CSS paints primary buttons lime
    "backgroundColor": "#081410",
    "secondaryBackgroundColor": "#152D23",
    "textColor": "#EDF3F0",
    "linkColor": "#B4F105",
    "borderColor": "#537666",
    "dataframeHeaderBackgroundColor": "#12281F",
    "sidebarBackgroundColor": "#05120C",
    "sidebarSecondaryBackgroundColor": "#152D23",
    "sidebarTextColor": "#D1DFD8",
    "sidebarBorderColor": "#1F3A2E",
    "sidebarPrimaryColor": "#B4F105",
    "sidebarLinkColor": "#C1F824",
    "sidebarMuted": "#A3B8AE",
    "sidebarActive": "#FFFFFF",
    "badge_yellow_bg": "#3A2F0B", "badge_yellow_text": "#FCD34D",
    "badge_blue_bg": "#12352A", "badge_blue_text": "#A7E8C9",
    "badge_gray_bg": "#1F3A2E", "badge_gray_text": "#C5D3CC",
    "badge_green_bg": "#0F3A24", "badge_green_text": "#86EFAC",
    "badge_red_bg": "#3F1515", "badge_red_text": "#FCA5A5",
    "badge_orange_bg": "#3B2210", "badge_orange_text": "#FDBA74",
    "avatarBackground": "#FFFFFF",
    "card": "#0E2119",
    "cardShadow": "0 10px 30px rgba(0, 0, 0, 0.30)",
    "cardShadowHover": "0 20px 50px rgba(0, 0, 0, 0.40)",
    "borderSoft": "#1F3A2E",
    "surfaceSubtle": "#12281F",
    "heading": "#EDF3F0",
    "caption": "#9DB2A8",
    "accent": "#FCD34D",
    "accentSoft": "#3A2F0B",
    "warnRail": "#F59E0B",
    "pillBackground": "#12352A",
    "pillText": "#A7E8C9",
    "okBackground": "#0F3A24",
    "okText": "#86EFAC",
    "quoteBackground": "#12281F",
    "focus": "#B4F105",
    "forest": "#B4F105",          # the rails / step dot use lime on dark surfaces
    "forestDark": "#05120C",
    "forestLight": "#1A3E30",
    "lime": "#B4F105",
    "limeHover": "#C1F824",
    "limeSoft": "rgba(180, 241, 5, 0.15)",
    "rowHover": "rgba(180, 241, 5, 0.08)",
    "onLime": "#051C12",
    "featureBackground": "#1A3E30",   # #072F1F almost vanished on the dark canvas (browser walk 04/12)
    "featureText": "#FFFFFF",
    "featureMuted": "#C9D8D0",
    "featureBorder": "#3B6B55",
    "btnPrimaryBg": "#B4F105",
    "btnPrimaryText": "#051C12",
    "btnPrimaryHover": "#C1F824",
    "btnTonalBg": "#244839",
    "btnTonalBorder": "#7FA492",
    "btnTonalText": "#F4F6E9",
    "btnTonalHover": "#305644",
    "btnOutlineBorder": "#7B9688",
    "btnSecondaryBg": "#152D23",
    "btnDisabledBg": "#1F3A2E",
    "btnDisabledText": "#9DB2A8",
    "btnDisabledBorder": "#2A4A3C",
    "tierOnBg": "#254537",
    "tierOnBorder": "#537666",
    "btnSecondaryHoverBg": "#1D3B2E",
    "btnTertiaryText": "#D1DFD8",
    "btnTertiaryHoverBg": "rgba(180,241,5,0.10)",
    "btnDangerBg": "#C81E1E",
    "btnDangerHover": "#A61B1B",
    "btnDangerText": "#FFFFFF",
    "btnDangerOutlineText": "#FCA5A5",
    "btnDangerOutlineBg": "#2E1414",
    "btnDangerOutlineBorder": "#F87171",
    "tabActiveBg": "#1E4635",
    "tabActiveText": "#EDF3F0",
    "tabActiveBorder": "#B4F105",
    "tableHeaderDarkBg": "#152D23",
    "tableHeaderDarkText": "#EDF3F0",
    "chatCanvasBg": "#0B1B14",
    "chatFormBg": "#0E2119",
    "chatBubbleBotBg": "#132B21",
    "chatBubbleUserBg": "#1A3E30",
    "chatBubbleUserText": "#FFFFFF",
    "chatTraceBg": "#173227",
    "noticeInfoBg": "#12352A",
    "noticeInfoBorder": "#4D8A73",
    "noticeWarnBg": "#3A2F0B",
    "noticeWarnBorder": "#F59E0B",
    "noticeErrorBg": "#3F1515",
    "noticeErrorBorder": "#F87171",
    "noticeOkBg": "#0F3A24",
    "noticeOkBorder": "#4ADE80",
    "railPrimary": "#B4F105",
    "railSecondary": "#4ADE80",
    "railNeutral": "#9DB2A8",
    "progressTrack": "#1F3A2E",
    "progressFill": "#B4F105",
    "tooltipBg": "#152D23",
    "tooltipBorder": "#537666",
}

THEMES = {"light": LIGHT, "dark": DARK}

# (foreground token, background token) pairs that carry text: each must reach WCAG 4.5:1.
# "#FFFFFF" stands for the white label Streamlit draws on primary buttons.
TEXT_PAIRS = [
    ("textColor", "backgroundColor"),
    ("textColor", "card"),
    ("textColor", "secondaryBackgroundColor"),
    ("heading", "backgroundColor"),
    ("heading", "card"),
    ("caption", "backgroundColor"),
    ("caption", "card"),
    ("caption", "surfaceSubtle"),
    ("linkColor", "backgroundColor"),
    ("linkColor", "card"),
    ("accent", "card"),
    ("accent", "accentSoft"),
    ("pillText", "pillBackground"),
    ("okText", "okBackground"),
    ("textColor", "quoteBackground"),
    ("textColor", "surfaceSubtle"),
    ("textColor", "dataframeHeaderBackgroundColor"),
    ("#FFFFFF", "primaryColor"),
    ("btnTonalText", "btnTonalBg"),
    ("btnTonalText", "btnTonalHover"),
    ("accent", "noticeWarnBg"),
    ("btnPrimaryText", "btnPrimaryBg"),
    ("btnPrimaryText", "btnPrimaryHover"),
    ("textColor", "btnSecondaryBg"),
    ("btnDisabledText", "btnDisabledBg"),
    ("textColor", "tierOnBg"),
    ("textColor", "btnSecondaryHoverBg"),
    ("btnTertiaryText", "backgroundColor"),
    ("btnTertiaryText", "card"),
    ("btnDangerText", "btnDangerBg"),
    ("btnDangerText", "btnDangerHover"),
    ("btnDangerOutlineText", "btnDangerOutlineBg"),
    ("tabActiveText", "tabActiveBg"),
    ("tableHeaderDarkText", "tableHeaderDarkBg"),
    ("textColor", "chatCanvasBg"),
    ("caption", "chatCanvasBg"),
    ("textColor", "chatFormBg"),
    ("caption", "chatFormBg"),
    ("textColor", "chatBubbleBotBg"),
    ("chatBubbleUserText", "chatBubbleUserBg"),
    ("textColor", "chatTraceBg"),
    ("caption", "chatTraceBg"),
    ("textColor", "noticeInfoBg"),
    ("textColor", "noticeWarnBg"),
    ("textColor", "noticeErrorBg"),
    ("textColor", "noticeOkBg"),
    ("textColor", "tooltipBg"),
    ("linkColor", "chatBubbleBotBg"),
    # sidebar
    ("sidebarTextColor", "sidebarBackgroundColor"),
    ("sidebarMuted", "sidebarBackgroundColor"),
    ("sidebarActive", "sidebarBackgroundColor"),
    ("sidebarTextColor", "sidebarSecondaryBackgroundColor"),
    ("sidebarPrimaryColor", "sidebarBackgroundColor"),
    ("onLime", "lime"),
    # featured (dark forest) card
    ("featureText", "featureBackground"),
    ("featureMuted", "featureBackground"),
    ("lime", "featureBackground"),
    # badges
    ("badge_yellow_text", "badge_yellow_bg"),
    ("badge_blue_text", "badge_blue_bg"),
    ("badge_gray_text", "badge_gray_bg"),
    ("badge_green_text", "badge_green_bg"),
    ("badge_red_text", "badge_red_bg"),
    ("badge_orange_text", "badge_orange_bg"),
]

# Dialogs, popovers and menus: Streamlit adds them to <body>, outside .stApp, with no color-scheme of their own.
# page_scroll_controls() (style_v2.py) copies the scheme of .stApp to body[data-rez-theme].
PORTALS = "body[data-rez-theme] > div:not(#root)"

# CSS variable name -> token
CSS_VARS = {
    "--rez-bg": "backgroundColor",
    "--rez-avatar-bg": "avatarBackground",
    "--rez-link": "linkColor",
    "--rez-card": "card",
    "--rez-card-shadow": "cardShadow",
    "--rez-card-shadow-hover": "cardShadowHover",
    "--rez-heading": "heading",
    "--rez-caption": "caption",
    "--rez-accent": "accent",
    "--rez-accent-soft": "accentSoft",
    "--rez-warn-rail": "warnRail",
    "--rez-pill-bg": "pillBackground",
    "--rez-pill-text": "pillText",
    "--rez-quote-bg": "quoteBackground",
    "--rez-focus": "focus",
    "--rez-border": "borderColor",
    "--rez-border-soft": "borderSoft",
    "--rez-primary": "primaryColor",
    "--rez-surface-subtle": "surfaceSubtle",
    "--rez-ok-bg": "okBackground",
    "--rez-ok-text": "okText",
    "--rez-text": "textColor",
    "--rez-table-head": "dataframeHeaderBackgroundColor",
    "--rez-sidebar-bg": "sidebarBackgroundColor",
    "--rez-sidebar-2": "sidebarSecondaryBackgroundColor",
    "--rez-sidebar-text": "sidebarTextColor",
    "--rez-sidebar-muted": "sidebarMuted",
    "--rez-sidebar-active": "sidebarActive",
    "--rez-forest": "forest",
    "--rez-forest-dark": "forestDark",
    "--rez-forest-light": "forestLight",
    "--rez-lime": "lime",
    "--rez-lime-hover": "limeHover",
    "--rez-lime-soft": "limeSoft",
    "--rez-row-hover": "rowHover",
    "--rez-on-lime": "onLime",
    "--rez-feature-bg": "featureBackground",
    "--rez-feature-text": "featureText",
    "--rez-feature-muted": "featureMuted",
    "--rez-feature-border": "featureBorder",
    "--rez-btn-tonal-bg": "btnTonalBg",
    "--rez-btn-tonal-border": "btnTonalBorder",
    "--rez-btn-tonal-text": "btnTonalText",
    "--rez-btn-tonal-hover": "btnTonalHover",
    "--rez-btn-outline-border": "btnOutlineBorder",
    "--rez-pill-warn-bg": "noticeWarnBg",
    "--rez-pill-warn-border": "noticeWarnBorder",
    "--rez-pill-warn-text": "accent",
    "--rez-help-bg": "lime",
    "--rez-help-border": "forest",
    "--rez-btn-primary-bg": "btnPrimaryBg",
    "--rez-btn-primary-text": "btnPrimaryText",
    "--rez-btn-primary-hover": "btnPrimaryHover",
    "--rez-btn-secondary-bg": "btnSecondaryBg",
    "--rez-btn-disabled-bg": "btnDisabledBg",
    "--rez-btn-disabled-text": "btnDisabledText",
    "--rez-btn-disabled-border": "btnDisabledBorder",
    "--rez-verified-bg": "badge_blue_bg",
    "--rez-verified-text": "badge_blue_text",
    "--rez-tier-on-bg": "tierOnBg",
    "--rez-tier-on-border": "tierOnBorder",
    "--rez-btn-secondary-hover": "btnSecondaryHoverBg",
    "--rez-btn-tertiary-text": "btnTertiaryText",
    "--rez-btn-tertiary-hover": "btnTertiaryHoverBg",
    "--rez-btn-danger-bg": "btnDangerBg",
    "--rez-btn-danger-hover": "btnDangerHover",
    "--rez-btn-danger-text": "btnDangerText",
    "--rez-btn-danger-outline-text": "btnDangerOutlineText",
    "--rez-btn-danger-outline-bg": "btnDangerOutlineBg",
    "--rez-btn-danger-outline-border": "btnDangerOutlineBorder",
    "--rez-tab-active-bg": "tabActiveBg",
    "--rez-tab-active-text": "tabActiveText",
    "--rez-tab-active-border": "tabActiveBorder",
    "--rez-table-head-dark-bg": "tableHeaderDarkBg",
    "--rez-table-head-dark-text": "tableHeaderDarkText",
    "--rez-chat-canvas": "chatCanvasBg",
    "--rez-chat-form-bg": "chatFormBg",
    "--rez-chat-bot-bg": "chatBubbleBotBg",
    "--rez-chat-user-bg": "chatBubbleUserBg",
    "--rez-chat-user-text": "chatBubbleUserText",
    "--rez-chat-trace-bg": "chatTraceBg",
    "--rez-notice-info-bg": "noticeInfoBg",
    "--rez-notice-info-border": "noticeInfoBorder",
    "--rez-notice-warn-bg": "noticeWarnBg",
    "--rez-notice-warn-border": "noticeWarnBorder",
    "--rez-notice-err-bg": "noticeErrorBg",
    "--rez-notice-err-border": "noticeErrorBorder",
    "--rez-notice-ok-bg": "noticeOkBg",
    "--rez-notice-ok-border": "noticeOkBorder",
    "--rez-rail-primary": "railPrimary",
    "--rez-rail-secondary": "railSecondary",
    "--rez-rail-neutral": "railNeutral",
    "--rez-prog-track": "progressTrack",
    "--rez-prog-fill": "progressFill",
    "--rez-tooltip-bg": "tooltipBg",
    "--rez-tooltip-border": "tooltipBorder",
}


STRUCTURE = {
    **{f"--rez-sp-{i}": (f"{i * 4}px",) * 2 for i in range(1, 6)},
    "--rez-rad-outer": ("20px",) * 2,
    "--rez-rad-inner": ("12px",) * 2,
    "--rez-rad-chip": ("8px",) * 2,
    "--rez-rad-pill": ("999px",) * 2,
    "--rez-motion-fast": ("160ms",) * 2,
    "--rez-motion-base": ("200ms",) * 2,
    "--rez-motion-slow": ("260ms",) * 2,
    "--rez-motion-ease": ("cubic-bezier(0.22, 1, 0.36, 1)",) * 2,
    "--rez-dur-fast": ("120ms",) * 2,
    "--rez-dur-base": ("180ms",) * 2,
    "--rez-dur-slow": ("260ms",) * 2,
    "--rez-ease-spring": ("cubic-bezier(0.22,1,0.36,1)",) * 2,
    "--rez-card-bevel": ("inset 0 1px 0 rgba(255,255,255,0.85)", "inset 0 1px 0 rgba(255,255,255,0.06)"),
    "--rez-card-layer": ("0 1px 2px rgba(11,19,15,0.05), 0 8px 24px rgba(11,19,15,0.04)",
                         "0 1px 2px rgba(0,0,0,0.45), 0 8px 24px rgba(0,0,0,0.32)"),
    "--rez-btn-bevel": ("inset 0 1px 0 rgba(255,255,255,0.16), 0 1px 2px rgba(5,28,18,0.16)",
                        "inset 0 1px 0 rgba(255,255,255,0.22), 0 1px 2px rgba(0,0,0,0.35)"),
    "--rez-btn-active": ("inset 0 2px 4px rgba(5,28,18,0.22)", "inset 0 2px 4px rgba(0,0,0,0.35)"),
    "--rez-focus-glow": ("0 0 0 3px rgba(7,47,31,0.16)", "0 0 0 3px rgba(180,241,5,0.22)"),
}

_COLOUR = re.compile(r"(?:rgba?\([^()]*\)|#[0-9a-fA-F]{3,8})")


def tokens(theme_type: str | None) -> dict:
    """The token dict for 'light' or 'dark' (anything else -> light)."""
    return DARK if theme_type == "dark" else LIGHT


def _either(light: str, dark: str) -> str:
    """One CSS value that picks `light` or `dark` by the color-scheme of the element using it."""
    if light == dark:
        return light
    # Keep shadow offsets and layer separators outside light-dark().
    dark_colours = iter(_COLOUR.findall(dark))
    return _COLOUR.sub(lambda match: f"light-dark({match[0]}, {next(dark_colours)})", light)



def css_vars(theme_type: str | None) -> str:
    """The CSS variables: :root from the theme the server sees, .stApp following the browser.

    st.context.theme.type is stale after the theme changes without a rerun (OS switch, app menu; Streamlit
    issue #11920), which left light buttons under light text. Streamlit sets color-scheme on .stApp at once,
    so light-dark() there is always right. The portals outside .stApp (see PORTALS) follow the same scheme once
    the browser script has marked <body>; :root is the fallback before that.
    The forest sidebar reports "dark" in both themes, hence color-scheme: inherit.
    """
    values = {name: (LIGHT[key], DARK[key]) for name, key in CSS_VARS.items()} | STRUCTURE
    side = int(theme_type == "dark")
    body = " ".join(f"{name}: {pair[side]};" for name, pair in values.items())
    follow = " ".join(f"{name}: {_either(*pair)};" for name, pair in values.items())
    return (":root { " + body + " }\n"
            ".stApp { " + follow + " }\n"
            '.stApp [data-testid="stSidebar"] { color-scheme: inherit; }\n'
            f'body[data-rez-theme="light"] > div:not(#root) {{ color-scheme: light; }}\n'
            f'body[data-rez-theme="dark"] > div:not(#root) {{ color-scheme: dark; }}\n'
            + PORTALS + " { " + follow + " }\n")


def page_background(theme_type: str | None) -> str:
    return tokens(theme_type)["backgroundColor"]


def _channel(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(fg: str, bg: str) -> float:
    """WCAG 2.x contrast ratio of two #RRGGBB colours (1.0 .. 21.0)."""
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)
