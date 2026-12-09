"""Phase 3a (docs/specs/archive/ui-spark-3a.md): Screen 1 look and layout.

Approved by Hân on 2026-12-08 and locked.
AppTest runs no CSS: the pixel criteria (papers visible, Save in sight) were measured in a real browser.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from core import bg_jobs  # noqa: E402
from test_scout import _app, _goto, tmp_db  # noqa: E402,F401
from ui.v2 import theme_tokens as tt  # noqa: E402
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT  # noqa: E402

CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "ui" / "v2" / "style_v2.css").read_text(encoding="utf-8"), flags=re.S)

# A6: the title says what the agent does in core/scout_agent.py (AGENT_OF)
ROLES = {"alvin": ("Điều phối", "Coordinator", "協調員"),
         "mimi": ("Kiểm xu hướng", "Trend checker", "趨勢查核"),
         "leo": ("Tìm bài", "Searcher", "檢索員"),
         "bella": ("Biên tập & xếp hạng", "Editor & ranker", "編輯與排名")}


def _rules(selector_part: str) -> str:
    return " ".join(body for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS) if selector_part in selector)


def _keys(at):
    return {b.key for b in at.button}


@pytest.mark.parametrize("who", ROLES)
def test_agent_titles_match_their_duties(who):
    assert tuple(V2_TEXT[lang]["sc_role_" + who] for lang in LANG_NAMES) == ROLES[who]


def _running_job(monkeypatch):
    job = {"job_id": "job-3a", "kind": "scout", "ref": "scout-3a", "status": "running", "current": "search_openalex",
           "done": 3, "total": 11, "elapsed": 4, "cancel": False, "log": []}
    monkeypatch.setattr(bg_jobs, "get", lambda job_id: dict(job))
    return job


def _page(url: str, **state):
    at = _app()
    at.session_state["v2_lang"] = EN
    for key, value in state.items():
        at.session_state[key] = value
    _goto(at, url)
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_one_progress_display_while_the_popup_is_open(tmp_db, monkeypatch):        # FB-146
    _running_job(monkeypatch)
    chat = {"mode": "live", "job": "job-3a", "thread": "scout-3a", "idea": "algorithm aversion", "shown": 0}
    at = _page("scout-idea", sc_job="job-3a", sc_thread="scout-3a", sc_chat=chat)
    assert "bg_cancel_scout" not in _keys(at)


def test_progress_card_is_back_after_the_popup_closes(tmp_db, monkeypatch):        # FB-146
    _running_job(monkeypatch)
    at = _page("scout-idea", sc_job="job-3a", sc_thread="scout-3a")
    assert "bg_cancel_scout" in _keys(at)


def _quiet_script():
    from ui.v2 import bg_ui

    bg_ui.monitor("job-done", "quiet", quiet=True)


def test_hidden_card_still_notices_the_end_of_the_job(monkeypatch):                # FB-146
    from streamlit.testing.v1 import AppTest

    states = iter(["running"])
    monkeypatch.setattr(bg_jobs, "get", lambda job_id: {"job_id": job_id, "kind": "scout", "current": "", "done": 1,
                                                        "total": 1, "elapsed": 1, "cancel": False, "log": [],
                                                        "status": next(states, "done")})
    at = AppTest.from_function(_quiet_script, default_timeout=30)
    at.run()
    assert not at.exception and not at.button
    assert at.session_state["bgjob_seen_job-done"]


def _field_step(tmp_db, lang):
    values = {"__pending__": {"kind": "keywords", "field_criteria": {"fields": [], "scan_mode": "newest_top"}},
              "log": []}
    chat = {"mode": "replay", "job": "", "thread": "scout-3a", "idea": "information systems", "shown": 0}
    at = _app()
    at.session_state["v2_lang"] = lang
    for key, value in {"sc_thread": "scout-3a", "sc_values": values, "sc_chat": chat}.items():
        at.session_state[key] = value
    _goto(at, "scout-field")
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_field_confirmation_sits_on_a_card_with_one_close_control(tmp_db, lang):   # FB-146, FB-153
    at = _field_step(tmp_db, lang)
    assert [b.key for b in at.get_by_key("sc_chat_form").button] == ["sc_field_confirm"]
    assert "sc_field_later" not in _keys(at)


def test_keyword_step_has_one_close_control(tmp_db):                               # FB-146
    values = {"__pending__": {"kind": "keywords", "options": ["algorithm aversion"]}, "log": []}
    chat = {"mode": "replay", "job": "", "thread": "scout-3a", "idea": "algorithm aversion", "shown": 0}
    at = _page("scout-idea", sc_thread="scout-3a", sc_values=values, sc_chat=chat)
    assert "sc_kw_confirm" in _keys(at) and "sc_kw_later" not in _keys(at)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_popup_form_card_is_readable(theme):                                       # FB-153
    assert "var(--rez-chat-form-bg)" in _rules(".st-key-sc_chat_form")
    tk = tt.THEMES[theme]
    for colour in ("textColor", "caption"):
        assert tt.contrast(tk[colour], tk["chatFormBg"]) >= 4.5


def test_review_table_rows_are_compact():                                          # FB-147
    assert "height: 100dvh" in _rules('[data-testid="stMainBlockContainer"]:has([class*="st-key-sc_rtable_"])')
    row = _rules('[class*="st-key-sc_row_"] button p')
    assert "-webkit-line-clamp: 2" in row


def test_screen4_is_untouched():
    from test_ui_spark_sync import test_screen4_source_is_untouched

    test_screen4_source_is_untouched()
