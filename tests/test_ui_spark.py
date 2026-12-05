"""Visual redesign "Spark" (FB-91, docs/specs/ui-spark.md): sidebar, shapes, pills, Reader header,
Lit Review export row, language switch, next action. The palette / contrast checks are in test_ui_theme.py.

Run from the project root:  python -m pytest tests/test_ui_spark.py -q
"""

import re
from pathlib import Path

import pytest

from test_scout import EN, V2_TEXT, _app, _fill_shortlist, _goto, tmp_db  # noqa: F401
from test_ux_review_0412 import _pdf_item

from ui.v2 import theme_tokens as tt
from ui.v2.i18n import LANG_NAMES

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")


def test_spark_rules():                                             # AC3, AC6
    assert "min-width: 260px" in CSS and "max-width: 260px" in CSS                         # sidebar width
    assert '[aria-current="page"]::before' in CSS and "width: 4px" in CSS                  # lime bar
    assert "rgba(255, 255, 255, 0.07)" in CSS                                              # active link background
    assert "border-radius: 20px" in CSS and "border-radius: 18px" in CSS                   # cards, tables
    assert "rez-kpi-feature" in CSS and "var(--rez-feature-bg)" in CSS                    # featured card
    assert "st-key-v2_lang_pick" in CSS and 'button[aria-checked="true"]' in CSS              # language pills
    # FB-93 (05/12): no capitals by default, headings are the one exception (h1-h5, page title, dialog title)
    assert "text-transform: none" in CSS and "text-transform: uppercase" in CSS
    assert all(sel in CSS for sel in ('[data-testid="stMainBlockContainer"] h4', ".rez-title", '[role="dialog"] h2'))
    assert ">" not in CSS                                                                  # st.html keeps the block


def test_lime_never_text_on_light():                                # AC2
    """Lime may be text only on the forest / dark surfaces."""
    light = tt.LIGHT
    for fg, bg in tt.TEXT_PAIRS:
        if light.get(fg) == light["lime"]:
            assert tt.luminance(light[bg]) < 0.05, (fg, bg)


def test_result_pill():                                             # AC7
    from ui.v2.page_reader import result_pill
    from ui.v2.common import LANG_KEY
    import streamlit as st

    st.session_state[LANG_KEY] = EN
    assert result_pill("supported") == f":green-badge[✓ {V2_TEXT[EN]['rd_res_supported']}]"
    assert result_pill("not_supported").startswith(":red-badge[✕ ")
    assert result_pill("partial").startswith(":orange-badge[◐ ")
    assert result_pill("???").startswith(":gray-badge[? ")


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_next_action_text(lang):                                     # AC5, AC10
    from ui.v2.i18n import V2_TEXT as TEXT
    for key in ("kpi_next_scout", "kpi_next_pdf", "kpi_next_read", "kpi_next_frame", "kpi_next_cards", "rd_verified"):
        assert TEXT[lang].get(key), (lang, key)
    assert TEXT[lang]["rd_verified"].startswith("§")


def test_next_action_order():
    import streamlit as st
    from ui.v2.common import LANG_KEY, next_action
    st.session_state[LANG_KEY] = "🇻🇳 Tiếng Việt"
    assert next_action(0, 0, 0, 0) == V2_TEXT["🇻🇳 Tiếng Việt"]["kpi_next_scout"]
    assert "2" in next_action(3, 1, 0, 0)             # 2 PDFs missing
    assert next_action(3, 3, 3, 0) == V2_TEXT["🇻🇳 Tiếng Việt"]["kpi_next_frame"]


def test_reader_header_two_rows(tmp_db, monkeypatch):               # AC8
    _fill_shortlist()
    _pdf_item(tmp_db, monkeypatch, ("W1",))
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    bodies = [h.proto.body for h in at.get("html")]
    assert any('class="rez-step-pill"' in b for b in bodies)                    # static step pill
    assert any(re.search(r":(yellow|blue|gray)-badge\[", m.value) for m in at.markdown)   # tier pill in the header
    src = (ROOT / "ui" / "v2" / "page_reader.py").read_text(encoding="utf-8")
    assert 'key="rd_head_top"' in src and 'key="rd_head_bottom"' in src
    from ui.v2.page_reader import PANE_H
    assert PANE_H == 680


def test_litreview_exports_beside_title(tmp_db):                    # AC9
    _fill_shortlist()
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    assert not at.exception, [e.value for e in at.exception]
    keys = {d.key for d in at.get("download_button")}
    assert {"lr_dl_xlsx", "lr_dl_bib", "lr_dl_packet"} <= keys
    src = (ROOT / "ui" / "v2" / "page_litreview.py").read_text(encoding="utf-8")
    table = src[src.index("def _table"):src.index("def _hyp_lookup")]
    assert 'key="lr_table_head"' in table and "_exports(head.container(" in table
    bodies = [h.proto.body for h in at.get("html")]
    log = [b for b in bodies if b.startswith('<div class="rez-kpi-grid"')]
    assert log and log[-1].count("rez-kpi-feature") == 1                            # PRISMA featured card


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_lang_switch_last_in_sidebar(lang, tmp_db):                 # AC3, AC10
    at = _app()
    at.session_state["v2_lang"] = lang
    at.run()
    assert not at.exception
    kids = list(at.sidebar.children.values())
    assert getattr(kids[-1], "key", None) == "v2_lang_pick"
