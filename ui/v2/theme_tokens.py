"""Design tokens of the "Scholarly calm" look (FB-89, docs/specs/ui-redesign.md).

One place for every colour of the light and dark themes:
- .streamlit/config.toml repeats the Streamlit theme keys (tests/test_ui_theme.py checks they match);
- css_vars() turns the extra tokens (card, heading, caption, sidebar pill) into CSS variables
  that ui/v2/style_v2.css uses, for the theme that is active in the browser;
- APP.py paints its sticky bars with page_background().

Palette: ui-ux-pro-max-skill "Research Lab" (MIT); layout idea: Mazer / Sneat (MIT).
v2 (FB-90, docs/specs/ui-redesign.md): hex values of the external AI's "Research Lab" proposal, except
the dark primary (see DARK). No text here.
"""

from __future__ import annotations

LIGHT = {
    # Streamlit theme keys (config.toml [theme.light])
    "primaryColor": "#2563EB",
    "backgroundColor": "#F8FAFC",
    "secondaryBackgroundColor": "#F1F5F9",
    "textColor": "#0F172A",
    "linkColor": "#1D4ED8",
    "borderColor": "#CBD5E1",
    "dataframeHeaderBackgroundColor": "#EFF4FA",
    "sidebarBackgroundColor": "#FFFFFF",
    "sidebarSecondaryBackgroundColor": "#F1F5F9",
    # extra tokens (CSS variables)
    "card": "#FFFFFF",
    "cardShadow": "0 2px 6px rgba(15, 23, 42, 0.06)",
    "cardShadowHover": "0 4px 12px rgba(15, 23, 42, 0.08)",
    "borderSoft": "#E2E8F0",
    "surfaceSubtle": "#F1F5F9",
    "heading": "#1E3A5F",
    "caption": "#475569",
    "accent": "#A16207",
    "accentSoft": "#FFF8E6",
    "pillBackground": "#EFF6FF",
    "pillText": "#1D4ED8",
    "okBackground": "#DCFCE7",
    "okText": "#166534",
    "quoteBackground": "#F8FAFC",
    "focus": "#2563EB",
}

DARK = {
    "primaryColor": "#2563EB",   # the external AI's #3B82F6 fails 4.5:1 under white button text (3.7:1)
    "backgroundColor": "#0F172A",
    "secondaryBackgroundColor": "#1E293B",
    "textColor": "#F1F5F9",
    "linkColor": "#93C5FD",
    "borderColor": "#334155",
    "dataframeHeaderBackgroundColor": "#1E293B",
    "sidebarBackgroundColor": "#111827",
    "sidebarSecondaryBackgroundColor": "#1E293B",
    "card": "#1E293B",
    "cardShadow": "0 2px 8px rgba(0, 0, 0, 0.28)",
    "cardShadowHover": "0 6px 16px rgba(0, 0, 0, 0.36)",
    "borderSoft": "#263244",
    "surfaceSubtle": "#0F172A",
    "heading": "#E2E8F0",
    "caption": "#94A3B8",
    "accent": "#FBBF24",
    "accentSoft": "#3A2F12",
    "pillBackground": "#1E2F4F",
    "pillText": "#BFDBFE",
    "okBackground": "#14332A",
    "okText": "#86EFAC",
    "quoteBackground": "#162033",
    "focus": "#93C5FD",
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
    ("textColor", "surfaceSubtle"),
    ("caption", "surfaceSubtle"),
    ("caption", "sidebarBackgroundColor"),
    ("heading", "sidebarBackgroundColor"),
    ("accent", "accentSoft"),
    ("okText", "okBackground"),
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
    "--rez-card-shadow-hover": "cardShadowHover",
    "--rez-border-soft": "borderSoft",
    "--rez-surface-subtle": "surfaceSubtle",
    "--rez-accent-soft": "accentSoft",
    "--rez-ok-bg": "okBackground",
    "--rez-ok-text": "okText",
    "--rez-text": "textColor",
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
