"""Inject ui/v2/style_v2.css (look only, no text) - same pattern as ui/style.py.

The CSS uses var(--rez-*) colours; css_vars() of ui/v2/theme_tokens.py defines them for the
theme that is active in the browser (st.context.theme.type: "light" or "dark"), so one CSS file
serves both themes ("Spark" FB-91, docs/specs/archive/ui-spark.md).

cjk=True (Traditional Chinese interface) adds a taller line height, so the thick strokes of
CJK characters do not touch button borders (label-budget rules, docs/archive/ui_v2.md).
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

from ui.style import load_css, style_block
from ui.v2.theme_tokens import css_vars

CSS_FILE = Path(__file__).resolve().parent / "style_v2.css"
# FB-91 "Spark", fonts chosen by Han: Oswald for headings and numbers, Be Vietnam Pro for text (free stand-in for
# Spotify Mix UI, which is not openly licensed); both have a Vietnamese subset on Google Fonts. Noto Sans TC covers
# Traditional Chinese. An @import must be the first rule of the style block. Without internet the request fails quietly
# and the font stack in style_v2.css falls back to Segoe UI / Microsoft JhengHei.
FONT_IMPORT = ('@import url("https://fonts.googleapis.com/css2?family=Oswald:wght@500;600;700'
               '&family=Be+Vietnam+Pro:wght@400;500;600;700'
               '&family=Noto+Sans+TC:wght@400;500;700&display=swap");\n')
CJK_CSS = """
[data-testid="stMainBlockContainer"] p, [data-testid="stMainBlockContainer"] li,
[data-testid="stSidebar"] p, button p, [data-testid="stDataFrame"] { line-height: 1.65; }
"""


def v2_css(cjk: bool = False, theme_type: str | None = None) -> str:
    return FONT_IMPORT + css_vars(theme_type) + load_css(str(CSS_FILE)) + (CJK_CSS if cjk else "")


# A :has() anchored on the whole page is checked again for every node PDF.js adds (20+ s per drawing on the
# Reader). The rules that use it only style other screens, so the Reader page is served without them.
_PAGE_WIDE_HAS = re.compile(r'[^{}]*stMainBlockContainer"\]:has\([^{}]*\{[^{}]*\}')


def reader_css(css: str) -> str:
    return _PAGE_WIDE_HAS.sub("", css)


def active_theme() -> str | None:
    """'light' / 'dark' as the browser reports it; None outside a running app."""
    try:
        import streamlit as st

        return st.context.theme.type
    except Exception:  # noqa: BLE001 - bare mode / AppTest without a theme
        return None


def apply_v2_style(cjk: bool = False) -> None:
    import streamlit as st

    block = style_block(v2_css(cjk, active_theme()))
    if block:
        st.html(block)


def page_scroll_controls(top_label: str, bottom_label: str) -> None:
    """Render client-side shortcuts for the page scroll area.

    The same script copies the color-scheme of .stApp to body[data-rez-theme], so dialogs and popovers follow a
    theme change that happens without a rerun (theme_tokens.PORTALS).
    """
    import streamlit as st

    top, bottom = escape(top_label), escape(bottom_label)
    st.html(
        f"""<div id="rez-page-scroll">
          <button type="button" title="{top}" aria-label="{top}" hidden>&#8593;</button>
          <button type="button" title="{bottom}" aria-label="{bottom}" hidden>&#8595;</button>
        </div>"""
        + """
        <script>
        (() => {
          const app = document.querySelector(".stApp");
          if (app) {
            const syncTheme = () => {
              const scheme = getComputedStyle(app).colorScheme;
              if (scheme === "light" || scheme === "dark") document.body.dataset.rezTheme = scheme;
            };
            window.rezThemeWatch?.disconnect();
            window.rezThemeWatch = new MutationObserver(syncTheme);
            // a theme change swaps the style class of .stApp
            window.rezThemeWatch.observe(app, {attributes: true, attributeFilter: ["class", "style"]});
            syncTheme();
          }

          const controls = document.getElementById("rez-page-scroll");
          const block = controls?.closest('[data-testid="stMainBlockContainer"]');
          if (!block) return;
          const [up, down] = controls.querySelectorAll("button");
          const threshold = 28;

          function scrollArea() {
            for (let parent = block.parentElement; parent; parent = parent.parentElement) {
              if (parent === document.scrollingElement) break;
              const scrollable = /^(auto|scroll)$/.test(getComputedStyle(parent).overflowY);
              if (scrollable && parent.scrollHeight > parent.clientHeight) return parent;
            }
            return document.scrollingElement;
          }

          function update() {
            if (!controls.isConnected) return;
            const area = scrollArea();
            const remaining = area.scrollHeight - area.clientHeight - area.scrollTop;
            const focused = document.activeElement;
            up.hidden = area.scrollTop <= threshold;
            down.hidden = remaining <= threshold;
            if (focused === up && up.hidden && !down.hidden) down.focus({preventScroll: true});
            if (focused === down && down.hidden && !up.hidden) up.focus({preventScroll: true});
          }

          function jump(toBottom) {
            const area = scrollArea();
            const target = area === document.scrollingElement ? window : area;
            const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
            target.scrollTo({top: toBottom ? area.scrollHeight : 0, behavior});
          }

          window.rezDisposePageScroll?.();
          const listeners = new AbortController();
          const options = {passive: true, signal: listeners.signal};
          up.addEventListener("click", () => jump(false), options);
          down.addEventListener("click", () => jump(true), options);
          window.addEventListener("scroll", update, {...options, capture: true});
          window.addEventListener("resize", update, options);
          const resize = new ResizeObserver(update);
          resize.observe(block);
          window.rezDisposePageScroll = () => {
            listeners.abort();
            resize.disconnect();
          };
          update();
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )
