"""Phase 2 of docs/archive/ui_spark_sync.md: the shared Spark theme (docs/specs/ui-spark-sync.md, sections 0 and 1).

Locked once Hân approves the list: the implementer makes these pass without editing them.
Run from the project root:  python -m pytest tests/test_ui_spark_sync.py -q
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from html import escape
from pathlib import Path

import pytest

from test_scout import EN, V2_TEXT, _app, _goto, tmp_db  # noqa: F401

from ui.v2 import theme_tokens as tt
from ui.v2.i18n import LANG_NAMES, translate

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8")
CSS_NO_COMMENTS = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
RULES = [(" ".join(s.split()), body) for s, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS_NO_COMMENTS)]
STEPS = ("scout", "scout_library", "reader", "litreview")

# token: (CSS variable, light, dark)   -- spec sections 1.2 and 0
COLOURS = {
    "btnSecondaryHoverBg": ("--rez-btn-secondary-hover", "#EEF2F0", "#1D3B2E"),
    "btnTertiaryText": ("--rez-btn-tertiary-text", "#072F1F", "#D1DFD8"),
    "btnTertiaryHoverBg": ("--rez-btn-tertiary-hover", "rgba(7,47,31,0.06)", "rgba(180,241,5,0.10)"),
    "btnDisabledBg": ("--rez-btn-disabled-bg", "#E4ECE8", "#1F3A2E"),
    "btnDisabledText": ("--rez-btn-disabled-text", "#4F6359", "#9DB2A8"),
    "btnDisabledBorder": ("--rez-btn-disabled-border", "#CBD5D0", "#2A4A3C"),
    "btnDangerBg": ("--rez-btn-danger-bg", "#B91C1C", "#C81E1E"),
    "btnDangerHover": ("--rez-btn-danger-hover", "#991B1B", "#A61B1B"),
    "btnDangerText": ("--rez-btn-danger-text", "#FFFFFF", "#FFFFFF"),
    "btnDangerOutlineText": ("--rez-btn-danger-outline-text", "#991B1B", "#FCA5A5"),
    "btnDangerOutlineBg": ("--rez-btn-danger-outline-bg", "#FEF2F2", "#2E1414"),
    "btnDangerOutlineBorder": ("--rez-btn-danger-outline-border", "#B91C1C", "#F87171"),
    "tabActiveBg": ("--rez-tab-active-bg", "#E6F4EE", "#1E4635"),
    "tabActiveText": ("--rez-tab-active-text", "#072F1F", "#EDF3F0"),
    "tabActiveBorder": ("--rez-tab-active-border", "#072F1F", "#B4F105"),
    "tableHeaderDarkBg": ("--rez-table-head-dark-bg", "#072F1F", "#152D23"),
    "tableHeaderDarkText": ("--rez-table-head-dark-text", "#FFFFFF", "#EDF3F0"),
    "chatCanvasBg": ("--rez-chat-canvas", "#EAF3EF", "#0B1B14"),
    "chatFormBg": ("--rez-chat-form-bg", "#FFFFFF", "#0E2119"),
    "chatBubbleBotBg": ("--rez-chat-bot-bg", "#FFFFFF", "#132B21"),
    "chatBubbleUserBg": ("--rez-chat-user-bg", "#072F1F", "#1A3E30"),
    "chatBubbleUserText": ("--rez-chat-user-text", "#FFFFFF", "#FFFFFF"),
    "chatTraceBg": ("--rez-chat-trace-bg", "#DCE8E2", "#173227"),
    "noticeInfoBg": ("--rez-notice-info-bg", "#E6F4EE", "#12352A"),
    "noticeInfoBorder": ("--rez-notice-info-border", "#4E7A68", "#4D8A73"),
    "noticeWarnBg": ("--rez-notice-warn-bg", "#FEF3C7", "#3A2F0B"),
    "noticeWarnBorder": ("--rez-notice-warn-border", "#D97706", "#F59E0B"),
    "noticeErrorBg": ("--rez-notice-err-bg", "#FEE2E2", "#3F1515"),
    "noticeErrorBorder": ("--rez-notice-err-border", "#DC2626", "#F87171"),
    "noticeOkBg": ("--rez-notice-ok-bg", "#DCFCE7", "#0F3A24"),
    "noticeOkBorder": ("--rez-notice-ok-border", "#16A34A", "#4ADE80"),
    "railPrimary": ("--rez-rail-primary", "#072F1F", "#B4F105"),
    "railSecondary": ("--rez-rail-secondary", "#166534", "#4ADE80"),
    "railNeutral": ("--rez-rail-neutral", "#4F6359", "#9DB2A8"),
    "progressTrack": ("--rez-prog-track", "#E4ECE8", "#1F3A2E"),
    "progressFill": ("--rez-prog-fill", "#072F1F", "#B4F105"),
    "tooltipBg": ("--rez-tooltip-bg", "#FFFFFF", "#152D23"),
    "tooltipBorder": ("--rez-tooltip-border", "#7D8C85", "#537666"),
    # changed values: interactive borders reach 3:1
    "borderColor": ("--rez-border", "#7D8C85", "#537666"),
    "tierOnBorder": ("--rez-tier-on-border", "#7D8C85", "#537666"),
}
# CSS variable -> (light, dark)   -- spec section 1.3
STRUCTURE = {
    **{f"--rez-sp-{i}": (v, v) for i, v in enumerate(("4px", "8px", "12px", "16px", "20px"), start=1)},
    **{f"--rez-rad-{n}": (v, v) for n, v in (("outer", "20px"), ("inner", "12px"), ("chip", "8px"), ("pill", "999px"))},
    **{f"--rez-dur-{n}": (v, v) for n, v in (("fast", "120ms"), ("base", "180ms"), ("slow", "260ms"))},
    "--rez-ease-spring": ("cubic-bezier(0.22,1,0.36,1)",) * 2,
    "--rez-card-bevel": ("inset 0 1px 0 rgba(255,255,255,0.85)", "inset 0 1px 0 rgba(255,255,255,0.06)"),
    "--rez-card-layer": ("0 1px 2px rgba(11,19,15,0.05), 0 8px 24px rgba(11,19,15,0.04)",
                         "0 1px 2px rgba(0,0,0,0.45), 0 8px 24px rgba(0,0,0,0.32)"),
    "--rez-btn-bevel": ("inset 0 1px 0 rgba(255,255,255,0.16), 0 1px 2px rgba(5,28,18,0.16)",
                        "inset 0 1px 0 rgba(255,255,255,0.22), 0 1px 2px rgba(0,0,0,0.35)"),
    "--rez-btn-active": ("inset 0 2px 4px rgba(5,28,18,0.22)", "inset 0 2px 4px rgba(0,0,0,0.35)"),
    "--rez-focus-glow": ("0 0 0 3px rgba(7,47,31,0.16)", "0 0 0 3px rgba(180,241,5,0.22)"),
}
NEW_TEXT_PAIRS = [
    ("btnDisabledText", "btnDisabledBg"), ("textColor", "btnSecondaryHoverBg"),
    ("btnTertiaryText", "backgroundColor"), ("btnTertiaryText", "card"),
    ("btnDangerText", "btnDangerBg"), ("btnDangerText", "btnDangerHover"),
    ("btnDangerOutlineText", "btnDangerOutlineBg"), ("tabActiveText", "tabActiveBg"),
    ("tableHeaderDarkText", "tableHeaderDarkBg"), ("textColor", "chatCanvasBg"), ("caption", "chatCanvasBg"),
    ("textColor", "chatFormBg"), ("caption", "chatFormBg"), ("textColor", "chatBubbleBotBg"),
    ("chatBubbleUserText", "chatBubbleUserBg"), ("textColor", "chatTraceBg"), ("caption", "chatTraceBg"),
    ("textColor", "noticeInfoBg"), ("textColor", "noticeWarnBg"), ("textColor", "noticeErrorBg"),
    ("textColor", "noticeOkBg"), ("textColor", "tooltipBg"),
]
NON_TEXT_PAIRS = [   # borders, indicators and rails: WCAG 1.4.11, 3:1
    ("borderColor", "card"), ("borderColor", "backgroundColor"), ("focus", "card"), ("focus", "backgroundColor"),
    ("btnDangerOutlineBorder", "card"), ("tabActiveBorder", "tabActiveBg"), ("tooltipBorder", "card"),
    ("railPrimary", "card"), ("railSecondary", "card"), ("railNeutral", "card"), ("warnRail", "card"),
    ("progressFill", "progressTrack"),
]


def _squash(value: str) -> str:
    return re.sub(r"\s+", "", value).lower()


def _declarations(block: str) -> dict:
    return {k: v.strip() for k, v in re.findall(r"(--rez-[a-z0-9-]+):\s*([^;]+);", block)}


def _root(theme: str) -> dict:
    return _declarations(re.search(r":root \{([^}]*)\}", tt.css_vars(theme)).group(1))


# ------------------------------------------------------------------ tokens and config
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_colour_tokens_match_the_spec(theme):
    side = 1 if theme == "light" else 2
    root = _root(theme)
    wrong = [(token, tt.THEMES[theme].get(token)) for token, row in COLOURS.items()
             if _squash(tt.THEMES[theme].get(token, "")) != _squash(row[side])
             or _squash(root.get(row[0], "")) != _squash(row[side])]
    assert not wrong, wrong


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_structure_tokens_match_the_spec(theme):
    side = 0 if theme == "light" else 1
    root = _root(theme)
    wrong = [(name, root.get(name)) for name, row in STRUCTURE.items() if _squash(root.get(name, "")) != _squash(row[side])]
    assert not wrong, wrong


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_new_text_pairs_are_checked_and_readable(theme):
    missing = [pair for pair in NEW_TEXT_PAIRS if pair not in tt.TEXT_PAIRS]
    assert not missing, missing
    tk = tt.THEMES[theme]
    low = [(f, b, round(tt.contrast(tk[f], tk[b]), 2)) for f, b in NEW_TEXT_PAIRS if tt.contrast(tk[f], tk[b]) < 4.5]
    assert not low, low


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_borders_and_indicators_reach_three_to_one(theme):
    tk = tt.THEMES[theme]
    low = [(f, b, round(tt.contrast(tk[f], tk[b]), 2) if f in tk else None)
           for f, b in NON_TEXT_PAIRS if f not in tk or tt.contrast(tk[f], tk[b]) < 3.0]
    assert not low, low


def test_config_uses_only_real_streamlit_keys():
    from streamlit import config

    config.get_config_options()
    known = set(config._config_options_template)
    data = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))

    def keys(prefix, node):
        for key, value in node.items():
            yield from keys(f"{prefix}.{key}", value) if isinstance(value, dict) else [f"{prefix}.{key}"]

    unknown = [k for section, node in data.items() for k in keys(section, node) if k not in known]
    assert not unknown, unknown


@pytest.mark.parametrize("server_theme", ["light", "dark"])
def test_every_variable_follows_the_browser_theme(server_theme):
    follow = _declarations(re.search(r"\.stApp \{([^}]*)\}", tt.css_vars(server_theme)).group(1))
    colour = r"(?:rgba\([^()]*\)|#[0-9A-Fa-f]{3,8})"
    wrong = []
    for theme, group in (("light", 1), ("dark", 2)):
        root = _root(theme)
        assert follow.keys() == root.keys()
        for name, value in follow.items():
            resolved = re.sub(rf"light-dark\(\s*({colour})\s*,\s*({colour})\s*\)", lambda m: m.group(group), value)
            if _squash(resolved) != _squash(root[name]):
                wrong.append((theme, name, value))
    assert not wrong, wrong


# ------------------------------------------------------------------ shared CSS
def test_no_hex_colour_in_the_stylesheet():
    found = [(selector[:60], re.findall(r"#[0-9A-Fa-f]{3,8}\b", body)) for selector, body in RULES
             if re.search(r"#[0-9A-Fa-f]{3,8}\b", body)]
    assert not found, found


def test_reduced_motion_is_respected():
    block = re.search(r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?\})\s*\}", CSS_NO_COMMENTS, flags=re.S)
    assert block, "no reduced-motion block"
    for line in ("animation-duration: 0.01ms !important", "transition-duration: 0.01ms !important"):
        assert line in block.group(1)


def _bodies(*parts):
    return " ".join(body for selector, body in RULES
                    if any(all(p in s for p in parts) for s in selector.split(",")))


@pytest.mark.parametrize("kind", ["primary", "secondary", "tertiary"])
def test_every_button_type_has_a_readable_disabled_state(kind):
    body = _bodies(f'stBaseButton-{kind}"]:disabled', 'st-key-lr_')       # screen 4 is excluded in the selector
    assert "var(--rez-btn-disabled-text)" in body and "opacity: 1" in body


@pytest.mark.parametrize("parts, variable", [
    (('stBaseButton-secondary"]:hover',), "--rez-btn-secondary-hover"),
    (('stBaseButton-tertiary"]',), "--rez-btn-tertiary-text"),
    (('stBaseButton-tertiary"]:hover',), "--rez-btn-tertiary-hover"),
    (("_danger_trigger",), "--rez-btn-danger-outline-text"),
    (("_danger_confirm",), "--rez-btn-danger-bg"),
])
def test_button_variants_use_their_tokens(parts, variable):
    assert f"var({variable})" in _bodies(*parts)


def test_no_catch_all_disabled_rule():
    assert not [s for s, _ in RULES if 'data-testid^="stBaseButton-"]:disabled' in s]


# ------------------------------------------------------------------ sidebar, page header, four steps
def _open(lang_name, page=None):
    at = _app()
    at.session_state["v2_lang"] = lang_name
    at.run()
    if page:
        _goto(at, page)
    assert not at.exception, [e.value for e in at.exception]
    return at


def _html(at):
    return " ".join(h.proto.body for h in at.get("html"))


@pytest.mark.parametrize("lang_name", LANG_NAMES)
def test_step_bar_has_four_steps_like_the_sidebar(lang_name, tmp_db):
    at = _open(lang_name)
    steps = [b for b in at.button if b.key and b.key.startswith("stepper_")]
    assert [b.key for b in steps] == [f"stepper_{page}" for page in STEPS]
    for number, (page, button) in enumerate(zip(STEPS, steps), start=1):
        short = translate(lang_name, f"step_short_{page}")
        assert short != f"step_short_{page}"
        assert button.label == f"**{number}** {short}"
        assert translate(lang_name, f"nav_{page}").startswith(f"{number}.")
    assert escape(translate(lang_name, "step_badge").format(n=1, total=4)) in _html(at)


def test_next_step_from_scout_opens_the_library(tmp_db):
    at = _open(EN)
    button = at.button(key="next_step_btn")
    assert V2_TEXT[EN]["nav_scout_library"] in button.label
    button.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(b.key and b.key.startswith("ls_") for b in at.button)


@pytest.mark.parametrize("lang_name", LANG_NAMES)
def test_screen4_is_step_four(lang_name, tmp_db):
    at = _open(lang_name, "litreview")
    assert escape(translate(lang_name, "step_badge").format(n=4, total=4)) in _html(at)
    assert at.button(key="stepper_litreview").proto.type == "primary"
    assert at.button(key="stepper_reader").proto.type == "tertiary"


@pytest.mark.parametrize("lang_name", LANG_NAMES)
def test_reader_pill_is_step_three_of_four(lang_name, tmp_db, monkeypatch, tmp_path):
    from core import library_storage

    monkeypatch.setattr(library_storage, "_root", lambda base_dir: tmp_path / "Projects")
    at = _open(lang_name, "reader")
    pill = re.search(r'<span class="rez-step-pill">.*?</span>', _html(at)).group(0)
    assert "<b>3</b>" in pill and "3/4" in pill


def test_sidebar_icons_are_one_family(tmp_db):
    at = _open(EN)
    icons = [link.proto.icon for link in at.sidebar.get("page_link")]
    assert len(icons) == 9
    assert all(icon.startswith(":material/") for icon in icons), icons


def test_screen4_source_is_untouched():
    """Screen 4 is out of scope of the UI sync. Remove this pin after phase 5."""
    source = (ROOT / "ui" / "v2" / "page_litreview.py").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(source).hexdigest() == "1d1b6c2639eda8eb06ce7d32684ece98bbb293af6b50777e10757cd90784dfc2"
