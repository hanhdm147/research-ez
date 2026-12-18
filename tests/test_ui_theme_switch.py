"""Findings of the phase 2 review (2026-12-08): live theme switch, portals, download buttons, motion, slider.

AppTest does not run CSS or JavaScript, so these are guards on what the app sends to the browser; the switch itself
was checked in a real browser in both directions.
"""

import re
from pathlib import Path

import pytest

import ui.v2.theme_tokens as tt

ROOT = Path(__file__).resolve().parents[1]
CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8"), flags=re.S)


@pytest.mark.parametrize("server_theme", ["light", "dark", None])
def test_portals_follow_the_app_theme(server_theme):
    block = tt.css_vars(server_theme)
    follow = re.search(r"\.stApp \{([^}]*)\}", block).group(1)
    portals = re.search(re.escape(tt.PORTALS) + r" \{([^}]*)\}", block).group(1)
    assert portals == follow
    for scheme in ("light", "dark"):
        assert f'body[data-rez-theme="{scheme}"] > div:not(#root) {{ color-scheme: {scheme}; }}' in block


def test_colours_never_follow_the_operating_system():
    # the app menu can choose a theme that differs from the OS: only Streamlit's own color-scheme counts
    assert "prefers-color-scheme" not in CSS + tt.css_vars("light") + tt.css_vars("dark")


def test_app_marks_body_with_the_theme(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import core.db as db

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.run()
    assert not at.exception
    script = next(h.proto.body for h in at.get("html") if 'id="rez-page-scroll"' in h.proto.body)
    assert "document.body.dataset.rezTheme" in script and "getComputedStyle(app).colorScheme" in script


def test_download_buttons_set_their_label_colour():
    assert re.search(r'\[data-testid="stDownloadButton"\] button:not\([^)]*\) p \{ color: var\(--rez-text\); \}', CSS)


def test_reduced_motion_covers_dialogs_and_popovers():
    block = " ".join(re.findall(r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?)\{", CSS, flags=re.S))
    for selector in (".stApp *", '[role="dialog"] *', "body > div:not(#root) *"):
        assert selector in block


def test_slider_tick_labels_use_the_real_test_id():
    # Streamlit 1.67 draws "stSliderTickBar"; the ...Min / ...Max ids do not exist
    assert '[data-testid="stSliderTickBar"]' in CSS
    assert "stSliderTickBarMin" not in CSS and "stSliderTickBarMax" not in CSS
