"""Fixes from the Screen 3 / 4 review: dark-mode contrast and the "read" count after manual reading."""

import re
import tomllib
from pathlib import Path

from core import scout_store as store
from test_scout import _app, _fill_shortlist, _goto, tmp_db  # noqa: F401
from ui.v2 import theme_tokens as tt
from ui.v2.i18n import EN, V2_TEXT

ROOT = Path(__file__).resolve().parents[1]


def _mix(a, b, share):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * share + int(b[i:i + 2], 16) * (1 - share)):02X}"
                         for i in (1, 3, 5))


def test_selected_pills_are_styled_inside_popovers_too():
    css = (ROOT / "ui/v2/style_v2.css").read_text(encoding="utf-8")
    rule = re.search(r':is\(\[data-testid="stMain"\], \[data-testid="stPopoverBody"\].*?\{(.*?)\}', css, re.S)
    assert "var(--rez-pill-text)" in rule.group(1)
    assert '[data-selected="true"]' in css


def test_pdf_panel_lines_keep_3_to_1_in_both_themes():
    css = (ROOT / "components/pdf_annotator/frontend/reader.css").read_text(encoding="utf-8")
    assert "--rezc-accent" in css and "--rezc-edge" in css
    themes = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    for name in ("light", "dark"):
        theme = themes[name]
        for key, share in (("primaryColor", 0.6), ("borderColor", 0.8)):
            line = _mix(theme[key], theme["textColor"], share)
            for ground in ("backgroundColor", "secondaryBackgroundColor"):
                assert tt.contrast(line, theme[ground]) >= 3, (name, key, ground)


def test_a_paper_read_by_hand_counts_as_read(tmp_db):  # noqa: F811
    _fill_shortlist()
    store.set_item("W1", read_status="read")
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    _goto(at, "litreview")
    assert not at.exception
    cards = " ".join(str(item.proto.body) for item in at.get("html"))
    assert f'rez-kpi-value">1</span><span class="rez-kpi-label" title="{V2_TEXT[EN]["kpi_read_any"]}"' in cards
