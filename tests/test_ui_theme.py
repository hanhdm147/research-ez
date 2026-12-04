"""Visual redesign "Scholarly calm" (FB-89, docs/specs/ui-redesign.md, AC1-AC8)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from ui.v2 import theme_tokens as tt

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
THEME_KEYS = ["primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor", "linkColor",
              "borderColor", "dataframeHeaderBackgroundColor"]


def test_contrast_formula():
    assert tt.contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert tt.contrast("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)


def test_config_matches_tokens():                                   # AC1
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    for name, tk in tt.THEMES.items():
        section = cfg["theme"][name]
        for key in THEME_KEYS:
            assert section[key].lower() == tk[key].lower(), (name, key)
        assert section["sidebar"]["backgroundColor"].lower() == tk["sidebarBackgroundColor"].lower()
        assert section["sidebar"]["secondaryBackgroundColor"].lower() == tk["sidebarSecondaryBackgroundColor"].lower()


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
    assert 'aria-current="page"' in CSS and "var(--rez-pill-bg)" in CSS     # AC4 sidebar pill
    assert ":focus-visible" in CSS and "var(--rez-focus)" in CSS            # AC5 focus ring
    assert "75ch" in CSS and "st-key-rd_left_" in CSS                      # AC6 reading width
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


def test_reader_split_unchanged():                                  # AC6
    src = (ROOT / "ui" / "v2" / "page_reader.py").read_text(encoding="utf-8")
    assert "PANE_H = 680" in src
    assert "st.columns([split, 1 - split])" in src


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
