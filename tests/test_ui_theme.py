"""Visual redesign "Scholarly calm" (FB-89), "Research Lab" v2 (FB-90, docs/specs/ui-redesign.md) and "Spark"
(FB-91, docs/specs/ui-spark.md AC1-AC11)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from ui.v2 import theme_tokens as tt

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
THEME_KEYS = tt.THEME_KEYS


def test_contrast_formula():
    assert tt.contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert tt.contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


def test_config_matches_tokens():                                   # AC1
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    for name, tk in tt.THEMES.items():
        section = cfg["theme"][name]
        for key in THEME_KEYS:
            assert section[key].lower() == tk[key].lower(), (name, key)
        for key, token in tt.BADGE_KEYS.items():                    # FB-91 badge palette (pills)
            assert section[key].lower() == tk[token].lower(), (name, key)
        for key, token in tt.SIDEBAR_KEYS.items():                  # FB-91 full dark sidebar colour set
            assert section["sidebar"][key].lower() == tk[token].lower(), (name, "sidebar", key)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_contrast(theme):                                      # AC2
    tk = tt.THEMES[theme]
    low = []
    for fg, bg in tt.TEXT_PAIRS:
        f = fg if fg.startswith("#") else tk[fg]
        ratio = tt.contrast(f, tk[bg])
        if ratio < 4.5:
            low.append((fg, bg, round(ratio, 2)))
    assert not low, low


def test_css_vars_cover_css():
    """Every var(--rez-*) used in style_v2.css is defined by css_vars() in both themes."""
    used = set(re.findall(r"var\((--rez-[a-z-]+)\)", CSS))
    assert used, "style_v2.css uses no theme variables"
    for theme in ("light", "dark"):
        block = tt.css_vars(theme)
        for name in used:
            assert f"{name}:" in block, (theme, name)


def test_css_has_rules():                                           # AC3-AC6
    assert "st-key-sc_form" in CSS and "var(--rez-card)" in CSS            # AC3 cards
    assert '[class*="_active"] a::before' in CSS and "var(--rez-lime)" in CSS  # AC4 sidebar: active lime bar
    assert ":focus-visible" in CSS and "var(--rez-focus)" in CSS            # AC5 focus ring
    assert "72ch" in CSS and "st-key-rd_left_" in CSS                      # AC6 reading width (v2: 72ch)
    assert "opacity: 1" in CSS                                            # AC2 captions not faded
    assert "<style" not in CSS and "</" not in CSS                         # st.html drops angle-bracket tags


def test_every_bordered_container_is_a_card():                       # AC3
    """Each st.container(border=True, key=...) on the visible Scout screens has a key prefix that the
    card rule styles (the hidden older pages keep their look)."""
    prefixes = set(re.findall(r'\[class\*="st-key-([a-z_]+)"\]', CSS)) | set(re.findall(r"\.st-key-([a-z_]+)", CSS))
    missing = []
    visible = ["page_scout.py", "page_reader.py", "page_litreview.py", "page_settings.py", "bg_ui.py", "common.py"]
    for py in (ROOT / "ui" / "v2" / name for name in visible):
        for key in re.findall(r'st\.container\(border=True, key=f?"([a-z_]+)', py.read_text(encoding="utf-8")):
            if not any(key.startswith(p) for p in prefixes):
                missing.append((py.name, key))
    assert not missing, missing


def test_reader_split_unchanged():                                  # AC6 (C2-Wire: 100%-width PDF annotator)
    src = (ROOT / "ui" / "v2" / "page_reader.py").read_text(encoding="utf-8")
    assert "PANE_H = 680" in src
    assert "render_pdf_annotator(" in src and "height=620" in src


def test_style_block_has_vars():                                    # AC8
    from ui.v2.style_v2 import v2_css

    css = v2_css(theme_type="dark")
    assert "--rez-card: " + tt.DARK["card"] in css
    assert "--rez-card: " + tt.LIGHT["card"] in v2_css()


def test_css_injected_in_app():                                     # AC8
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60).run()
    assert not at.exception
    assert any("--rez-card" in (getattr(h, "proto", None) and h.proto.body or "") for h in at.get("html"))


def test_v2_rules():                                                # AC10-AC13
    assert ".st-key-page_head" in CSS and ".rez-title" in CSS and ".st-key-stepper" in CSS    # AC10 header card
    assert ".rez-kpi-grid" in CSS and ".rez-kpi-value" in CSS                                 # AC11 KPI tiles
    assert 'st-key-rd_pills_' in CSS and "999px" in CSS                                      # AC12 pills
    assert 'st-key-rd_bar_' in CSS and ".st-key-rd_head" in CSS                               # AC13 toolbar strip
    assert ':has(> .st-key-sc_table_sticky)' in CSS
    assert ':has(> .st-key-pf_hist_dates)' in CSS
    assert '[class*="st-key-pf_hist_card_"]' in CSS and "justify-content: space-between" in CSS
    assert '[class*="st-key-pf_hist_meta_"]' in CSS and "flex-direction: column" in CSS and "gap: 4px" in CSS
    assert "flex-shrink: 0" in CSS and "margin-left: auto" in CSS
    assert '[role="dialog"] button[data-rez-hide]' in CSS and ".st-key-sc_chat_header_note" in CSS
    assert "var(--rez-btn-primary-bg)" in CSS and "var(--rez-btn-primary-hover)" in CSS
    assert '[class*="st-key-sec_head_"]' in CSS and ".st-key-page_head_tools" in CSS
    assert '[data-testid="stMainBlockContainer"]:has([class*="st-key-sc_rtable_"])' in CSS
    assert "#rez-page-scroll" in CSS
    assert "height: clamp(410px, 56vh, 470px)" in CSS
    css_without_comments = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    for selector, rule in re.findall(r"([^{}]+)\{([^{}]*)\}", css_without_comments):
        if ".st-key-page_head" in selector:
            assert "position: sticky" not in rule


def test_font_import_first():                                       # v2.1 fonts
    from ui.v2.style_v2 import v2_css

    css = v2_css(cjk=True, theme_type="light")
    assert css.startswith("@import url(") and "Oswald" in css.splitlines()[0] and "Be+Vietnam+Pro" in css.splitlines()[0]
    assert '"Segoe UI"' in CSS and '"Microsoft JhengHei"' in CSS                             # offline fallback


def test_logo_files():                                              # AC14
    import xml.etree.ElementTree as ET

    for name in ("research_ez_logo.svg", "research_ez_logo_dark.svg"):
        root = ET.parse(ROOT / "assets" / name).getroot()
        assert root.tag.endswith("svg")
    assert "st.logo(" in (ROOT / "APP_v2.py").read_text(encoding="utf-8")


def test_tier_badge_has_icon():                                     # AC12: never colour alone
    from ui.v2.page_scout import tier_badge

    assert tier_badge({"tier": 1, "tier_badge": "FT50"}).startswith(":yellow-badge[★ T1")      # FB-91 amber
    assert tier_badge({"tier": 2, "tier_badge": "ABDC A"}).startswith(":blue-badge[◆ T2")
    assert tier_badge({"tier": 3, "tier_badge": "NSD 1"}).startswith(":gray-badge[● T3")


@pytest.mark.parametrize("lang_name", ["🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"])
def test_header_and_kpis_in_app(lang_name, tmp_path, monkeypatch):   # AC10, AC11 in 3 languages
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    import core.db as db

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    at = AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)
    at.session_state["v2_lang"] = lang_name
    at.run()
    assert not at.exception
    bodies = [h.proto.body for h in at.get("html")]
    from html import escape
    from ui.v2.i18n import translate

    controls = next(body for body in bodies if 'id="rez-page-scroll"' in body)
    for key in ("scroll_to_top", "scroll_to_bottom"):
        label = escape(translate(lang_name, key))
        assert f'title="{label}" aria-label="{label}" hidden' in controls
    assert any('class="rez-title"' in b for b in bodies)                                      # header card
    assert not [b for b in bodies if 'class="rez-kpi-grid"' in b]                             # UX-3: no KPIs on Screen 1
    assert not at.title                                                                       # no emoji H1
    assert {b.key for b in at.button if b.key and b.key.startswith("stepper_")} == {
        "stepper_scout", "stepper_reader", "stepper_litreview"}
    # Screen 3 still renders the 4 Spark KPI stat cards with 1 featured card
    at._page_hash = calc_hash("litreview")
    at.run()
    assert not at.exception
    kpis = [h.proto.body for h in at.get("html") if 'class="rez-kpi-grid"' in h.proto.body]
    assert kpis and len(re.findall(r'<div class="rez-kpi( rez-kpi-feature)?">', kpis[0])) == 4   # FB-91: 4 stat cards
    assert kpis[0].count("rez-kpi-feature") == 1 and "rez-kpi-badge" in kpis[0]               # 1 featured card
