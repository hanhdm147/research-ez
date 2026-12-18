"""Visual redesign "Scholarly calm" (FB-89), "Research Lab" v2 (FB-90, docs/specs/archive/ui-redesign.md) and "Spark"
(FB-91, docs/specs/archive/ui-spark.md AC1-AC11)."""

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
    assert '[class*="st-key-sb_child_"][class*="_active"] button::after' in CSS and "var(--rez-lime)" in CSS  # AC4 sidebar: active lime bar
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

    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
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
    assert "st.logo(" in (ROOT / "streamlit_app.py").read_text(encoding="utf-8")


def test_brand_files_and_page_title():
    import xml.etree.ElementTree as ET

    names = [f"{kind}_{tone}.svg" for kind in ("lockup", "mark", "favicon16", "favicon32") for tone in ("light", "dark")]
    for name in names:
        assert ET.parse(ROOT / "assets" / "brand" / name).getroot().tag.endswith("svg")
    app = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
    assert 'page_title="Research EZ",' in app
    assert 'st.logo(str(_BRAND / "lockup_dark.svg"), size="large"' in app


def test_style_tier_badge_has_icon():                                     # AC12: never colour alone
    from ui.v2.page_scout import tier_badge

    assert tier_badge({"tier": 1, "tier_badge": "FT50"}).startswith(":yellow-badge[★ Tier 1")      # FB-91 amber
    assert tier_badge({"tier": 2, "tier_badge": "ABDC A"}).startswith(":blue-badge[◆ Tier 2")
    assert tier_badge({"tier": 3, "tier_badge": "NSD 1"}).startswith(":gray-badge[● Tier 3")


@pytest.mark.parametrize("lang_name", ["🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"])
def test_header_and_kpis_in_app(lang_name, tmp_path, monkeypatch):   # AC10, AC11 in 3 languages
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    import core.db as db

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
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
    assert any('class="rez-b7-title"' in b for b in bodies)                                      # header card
    assert not [b for b in bodies if 'class="rez-kpi-grid"' in b]                             # UX-3: no KPIs on Screen 1
    assert not at.title                                                                       # no emoji H1
    assert {b.key for b in at.button if b.key and b.key.startswith("stepper_")} == {
        "stepper_scout", "stepper_scout_library", "stepper_reader", "stepper_matrix_studio"}
    # Screen 3 still renders the 4 Spark KPI stat cards with 1 featured card
    at._page_hash = calc_hash("litreview")
    at.run()
    assert not at.exception
    kpis = [h.proto.body for h in at.get("html") if 'class="rez-kpi-grid"' in h.proto.body]
    assert kpis and len(re.findall(r'<div class="rez-kpi( rez-kpi-feature)?">', kpis[0])) == 4   # FB-91: 4 stat cards
    assert kpis[0].count("rez-kpi-feature") == 1 and "rez-kpi-badge" in kpis[0]               # 1 featured card


def _css_rules():
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    return [([s.strip() for s in selector.split(",")], body) for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_disabled_primary_button_is_readable(theme):                  # FB-141
    tk = tt.THEMES[theme]
    assert tt.contrast(tk["btnDisabledText"], tk["btnDisabledBg"]) >= 4.5
    assert ("btnDisabledText", "btnDisabledBg") in tt.TEXT_PAIRS
    assert tk["btnDisabledBg"] != tk["btnPrimaryBg"]                  # must not look enabled
    block = tt.css_vars(theme)
    assert "--rez-btn-disabled-bg: " + tk["btnDisabledBg"] in block
    assert "--rez-btn-disabled-text: " + tk["btnDisabledText"] in block


# screen 4 (keys "lr_...") keeps its look: the shared disabled rule leaves its buttons out
DISABLED = '[data-testid="stBaseButton-primary"]:disabled:not([class*="st-key-lr_"] button)'


def test_disabled_primary_button_css():                               # FB-141
    bodies = {selector: body for selectors, body in _css_rules() for selector in selectors}
    assert "background-color: var(--rez-btn-disabled-bg)" in bodies[DISABLED]
    assert "color: var(--rez-btn-disabled-text)" in bodies[DISABLED]
    assert "color: var(--rez-btn-disabled-text)" in bodies[DISABLED + " p"]   # the label is a <p>


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_library_read_button_uses_shared_primary(theme):              # FB-141: enabled "Read N ready papers"
    # no per-widget colours: they put the dark theme's dark label on a dark forest background (about 1.5:1)
    assert not [s for selectors, _ in _css_rules() for s in selectors if "st-key-ls_read_ready" in s]
    tk = tt.THEMES[theme]
    assert tt.contrast(tk["btnPrimaryText"], tk["btnPrimaryBg"]) >= 4.5
    assert tt.contrast(tk["btnPrimaryText"], tk["btnPrimaryHover"]) >= 4.5


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_secondary_button_is_readable(theme):                         # FB-155
    tk = tt.THEMES[theme]
    assert tt.contrast(tk["textColor"], tk["btnSecondaryBg"]) >= 4.5


@pytest.mark.parametrize("server_theme", ["light", "dark", None])
def test_css_vars_follow_the_browser_theme(server_theme):             # FB-155
    # st.context.theme.type is stale after a theme switch without a rerun (Streamlit issue #11920):
    # the colours must also follow the color-scheme that Streamlit sets on .stApp in the browser.
    block = tt.css_vars(server_theme)
    follow = re.search(r"\.stApp \{([^}]*)\}", block).group(1)
    assert f"--rez-card: light-dark({tt.LIGHT['card']}, {tt.DARK['card']});" in follow
    assert (f"--rez-btn-secondary-bg: light-dark({tt.LIGHT['btnSecondaryBg']}, "
            f"{tt.DARK['btnSecondaryBg']});") in follow
    # a shadow is not a colour: only its colour part may sit inside light-dark()
    assert ("--rez-card-shadow: 0 10px 30px "
            "light-dark(rgba(11, 19, 15, 0.04), rgba(0, 0, 0, 0.30));") in follow
    for name, key in tt.CSS_VARS.items():
        if tt.LIGHT[key] != tt.DARK[key]:
            assert re.search(rf"{name}: [^;]*light-dark\(", follow), name
    # the forest sidebar reports "dark" even in the light theme: it must take the app's scheme
    assert '.stApp [data-testid="stSidebar"] { color-scheme: inherit; }' in block


def test_screen4_keys_start_with_lr():                                # FB-141: the exclusion above relies on it
    src = (ROOT / "ui" / "v2" / "page_litreview.py").read_text(encoding="utf-8")
    keys = re.findall(r'button\([^\n]*?key=f?"([a-z_]+)', src)
    assert {"lr_new_card", "lr_add_to_card"} <= set(keys)
    assert all(key.startswith("lr_") for key in keys), keys


@pytest.mark.parametrize("lang_name", ["🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"])
def test_library_navigation_and_disabled_theme_in_app(lang_name, tmp_path, monkeypatch):    # FB-141
    from streamlit.testing.v1 import AppTest
    from streamlit.util import calc_hash

    from core import db, library_storage
    from ui.v2.i18n import translate

    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(library_storage, "_root", lambda base_dir: tmp_path / "Projects")
    project = library_storage.create_project("Thesis")
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.session_state["v2_lang"] = lang_name
    at._page_hash = calc_hash("scout-library")
    at.run()
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    assert not at.exception
    assert "next_step_btn" not in {button.key for button in at.button}
    button = at.sidebar.button(key="sb_step_reader")
    assert not button.disabled
    assert button.label == translate(lang_name, "nav_reader")
    page_css = " ".join(h.proto.body for h in at.get("html"))
    assert DISABLED in page_css and "--rez-btn-disabled-bg:" in page_css


def _progress_card_script():
    from ui.v2 import bg_ui

    bg_ui.monitor("job-fb143", "fb143")


@pytest.mark.parametrize("lang_name", ["🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"])
def test_progress_card_names_confirm_keywords(lang_name, monkeypatch):        # FB-143
    from streamlit.testing.v1 import AppTest

    from core import bg_jobs
    from ui.v2.i18n import translate

    job = {"job_id": "job-fb143", "kind": "scout", "status": "running", "current": "confirm_keywords",
           "done": 1, "total": 11, "elapsed": 3, "cancel": False,
           "log": [{"code": "node", "params": {"node": "confirm_keywords"}}]}
    monkeypatch.setattr(bg_jobs, "get", lambda job_id: dict(job))
    at = AppTest.from_function(_progress_card_script, default_timeout=30)
    at.session_state["v2_lang"] = lang_name
    at.run()
    assert not at.exception
    captions = [c.value for c in at.caption]
    label = translate(lang_name, "sc_node_confirm_keywords")
    assert label != "sc_node_confirm_keywords"
    assert translate(lang_name, "sc_next_running").format(step=label) in captions
    assert f"**{label}**" in captions
    assert not [c for c in captions if "sc_node_" in c]


def test_every_graph_node_has_progress_text():                        # FB-143
    from core.scout_agent import NODES
    from ui.v2.i18n import LANG_NAMES, V2_TEXT

    missing = [(language, node) for language in LANG_NAMES for node in NODES
               if not V2_TEXT[language].get(f"sc_node_{node}")]
    assert not missing, missing
