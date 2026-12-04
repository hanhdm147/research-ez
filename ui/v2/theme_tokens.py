"""Design tokens of the "Scholarly calm" look (FB-89, docs/specs/ui-redesign.md).

One place for every colour of the light and dark themes:
- .streamlit/config.toml repeats the Streamlit theme keys (tests/test_ui_theme.py checks they match);
- css_vars() turns the extra tokens (card, heading, caption, sidebar pill) into CSS variables
  that ui/v2/style_v2.css uses, for the theme that is active in the browser;
- APP.py paints its sticky bars with page_background().

Palette: ui-ux-pro-max-skill "Research Lab" (MIT); layout idea: Mazer / Sneat (MIT). No text here.
"""

from __future__ import annotations

LIGHT = {
    # Streamlit theme keys (config.toml [theme.light])
    "primaryColor": "#2563EB",
    "backgroundColor": "#F3F6FA",
    "secondaryBackgroundColor": "#EAEFF6",
    "textColor": "#0F172A",
    "linkColor": "#1D4ED8",
    "borderColor": "#D9E1EC",
    "dataframeHeaderBackgroundColor": "#EEF2F8",
    "sidebarBackgroundColor": "#FFFFFF",
    "sidebarSecondaryBackgroundColor": "#F3F6FA",
    # extra tokens (CSS variables)
    "card": "#FFFFFF",
    "cardShadow": "0 1px 2px rgba(15, 23, 42, 0.05), 0 2px 8px rgba(15, 23, 42, 0.05)",
    "heading": "#1E3A5F",
    "caption": "#475569",
    "accent": "#A16207",
    "pillBackground": "#E6EEFC",
    "pillText": "#1D4ED8",
    "quoteBackground": "#F7F4EC",
    "focus": "#2563EB",
}

DARK = {
    "primaryColor": "#3B6FD8",
    "backgroundColor": "#0F1623",
    "secondaryBackgroundColor": "#1C2638",
    "textColor": "#E6E9EF",
    "linkColor": "#8DB4FF",
    "borderColor": "#2A3447",
    "dataframeHeaderBackgroundColor": "#1D2537",
    "sidebarBackgroundColor": "#131B2A",
    "sidebarSecondaryBackgroundColor": "#1C2638",
    "card": "#172031",
    "cardShadow": "0 1px 2px rgba(0, 0, 0, 0.35)",
    "heading": "#C9D8F5",
    "caption": "#A7B2C5",
    "accent": "#E0B34F",
    "pillBackground": "#1E2D4A",
    "pillText": "#A9C5FF",
    "quoteBackground": "#1B2333",
    "focus": "#8DB4FF",
}

THEMES = {"light": LIGHT, "dark": DARK}

# (foreground token, background token) pairs that carry text: each must reach WCAG 4.5:1.
# "#FFFFFF" stands for the white label Streamlit draws on primary buttons.
TEXT_PAIRS = [
    ("textColor", "backgroundColor"),
    ("textColor", "card"),
    ("textColor", "secondaryBackgroundColor"),
    ("textColor", "sidebarBackgroundColor"),
    ("heading", "backgroundColor"),
    ("heading", "card"),
    ("caption", "backgroundColor"),
    ("caption", "card"),
    ("linkColor", "backgroundColor"),
    ("linkColor", "card"),
    ("accent", "card"),
    ("pillText", "pillBackground"),
    ("textColor", "quoteBackground"),
    ("#FFFFFF", "primaryColor"),
]

# CSS variable name -> token
CSS_VARS = {
    "--rez-card": "card",
    "--rez-card-shadow": "cardShadow",
    "--rez-heading": "heading",
    "--rez-caption": "caption",
    "--rez-accent": "accent",
    "--rez-pill-bg": "pillBackground",
    "--rez-pill-text": "pillText",
    "--rez-quote-bg": "quoteBackground",
    "--rez-focus": "focus",
    "--rez-border": "borderColor",
    "--rez-primary": "primaryColor",
}


def tokens(theme_type: str | None) -> dict:
    """The token dict for 'light' or 'dark' (anything else -> light)."""
    return DARK if theme_type == "dark" else LIGHT


def css_vars(theme_type: str | None) -> str:
    """A :root block with the CSS variables of the active theme."""
    tk = tokens(theme_type)
    body = " ".join(f"{name}: {tk[key]};" for name, key in CSS_VARS.items())
    return ":root { " + body + " }\n"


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
