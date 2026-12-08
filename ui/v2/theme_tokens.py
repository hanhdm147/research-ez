"""Design tokens of the "Spark" look (FB-91, docs/specs/ui-spark.md; earlier: "Scholarly calm" FB-89,
"Research Lab" FB-90).

One place for every colour of the light and dark themes:
- .streamlit/config.toml repeats the Streamlit theme keys, the sidebar keys and the badge palette
  (tests/test_ui_theme.py checks they match);
- css_vars() turns the extra tokens (card, sidebar, forest, lime, featured card...) into CSS variables
  that ui/v2/style_v2.css uses, for the theme that is active in the browser;
- APP.py paints its sticky bars with page_background().

Palette: Spark Admin v1.0.0 (MIT, Spark Admin Dev / ThemeWagon), look only, rebuilt here; captions and
badge texts darkened where the template's colours fell below WCAG 4.5:1. No text here.
"""

from __future__ import annotations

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
    "borderColor": "#CBD5D0",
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
    "btnSecondaryBg": "#F8FAF9",
    "btnDisabledBg": "#E4ECE8",
    "btnDisabledText": "#4F6359",
    "btnDisabledBorder": "#CBD5D0",
    "tierOnBg": "#DCE3DF",
    "tierOnBorder": "#94A39C",
}

DARK = {
    "primaryColor": "#15803D",   # Streamlit draws white text on it (5.0:1); our CSS paints primary buttons lime
    "backgroundColor": "#081410",
    "secondaryBackgroundColor": "#152D23",
    "textColor": "#EDF3F0",
    "linkColor": "#B4F105",
    "borderColor": "#1F3A2E",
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
    "btnSecondaryBg": "#152D23",
    "btnDisabledBg": "#1F3A2E",
    "btnDisabledText": "#9DB2A8",
    "btnDisabledBorder": "#2A4A3C",
    "tierOnBg": "#254537",
    "tierOnBorder": "#3D6B56",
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
    ("btnPrimaryText", "btnPrimaryBg"),
    ("btnPrimaryText", "btnPrimaryHover"),
    ("textColor", "btnSecondaryBg"),
    ("btnDisabledText", "btnDisabledBg"),
    ("textColor", "tierOnBg"),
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

# CSS variable name -> token
CSS_VARS = {
    "--rez-bg": "backgroundColor",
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
}


def tokens(theme_type: str | None) -> dict:
    """The token dict for 'light' or 'dark' (anything else -> light)."""
    return DARK if theme_type == "dark" else LIGHT


def _either(light: str, dark: str) -> str:
    """One CSS value that picks `light` or `dark` by the color-scheme of the element using it."""
    if light == dark:
        return light
    head, sep, tail = light.partition("rgba(")
    if sep and head:  # a shadow: light-dark() takes colours only, the offsets are the same in both themes
        return f"{head}light-dark(rgba({tail}, rgba({dark.partition('rgba(')[2]})"
    return f"light-dark({light}, {dark})"


def css_vars(theme_type: str | None) -> str:
    """The CSS variables: :root from the theme the server sees, .stApp following the browser.

    st.context.theme.type is stale after the theme changes without a rerun (OS switch, app menu; Streamlit
    issue #11920), which left light buttons under light text. Streamlit sets color-scheme on .stApp at once,
    so light-dark() there is always right. :root still covers what Streamlit draws outside .stApp (dialogs).
    The forest sidebar reports "dark" in both themes, hence color-scheme: inherit.
    """
    tk = tokens(theme_type)
    body = " ".join(f"{name}: {tk[key]};" for name, key in CSS_VARS.items())
    follow = " ".join(f"{name}: {_either(LIGHT[key], DARK[key])};" for name, key in CSS_VARS.items())
    return (":root { " + body + " }\n"
            ".stApp { " + follow + " }\n"
            '.stApp [data-testid="stSidebar"] { color-scheme: inherit; }\n')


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
