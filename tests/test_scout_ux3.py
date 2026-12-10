"""UX-3 item 10 tests: multi-provider LLM adapters, fast/standard tiers, Settings main+backup UI,
and resilient Screen 1 + Translate error handling in VI / EN / ZH-TW. Offline (no real API calls)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import journal_tiers as jt, llm, llm_errors, scout_agent as sa  # noqa: E402
from test_scout import FakeAsk, FakeClient, _all_text, _app, _confirm_search, _goto, tmp_db  # noqa: E402,F401
from ui.api_settings import API_TEXT, OPEN_BACKUP_KEY  # noqa: E402
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT, VI, ZH  # noqa: E402


class _Reply(BaseModel):
    answer: str


class _Resp:
    def __init__(self, status_code: int, payload=None, text: str = "", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text else (json.dumps(payload) if payload is not None else "")
        self.headers = headers or {}

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


@pytest.fixture(autouse=True)
def _clean_llm_env(monkeypatch):
    """Isolate LLM env vars and model list cache for every test."""
    for k in ("LLM_PRIMARY_PROVIDER", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY",
              "GEMINI_MODEL", "GEMINI_FALLBACK_MODEL", "OPENROUTER_MODELS",
              "LLM_BACKUP_PROVIDER", "LLM_BACKUP_API_KEY", "CUSTOM_LLM_BASE_URL", "CUSTOM_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    llm._LIST_CACHE.clear()


# ------------------------------------------------------------------ 1. core/llm.py & llm_errors.py
def test_openai_compat_adapter_and_pydantic(monkeypatch):
    calls = []

    def fake_post(url, body, headers, timeout=None):
        calls.append((url, body, headers, timeout))
        if len(calls) == 1:
            return _Resp(200, {"choices": [{"message": {"content": '{"wrong_field": 1}'}}]})
        return _Resp(200, {"model": body["model"],
                           "choices": [{"message": {"content": '{"answer": "ok-compat"}'}}]})

    monkeypatch.setattr(llm, "_post_json", fake_post)
    ans, model = llm._ask_openai_compat("hi", _Reply, "https://custom.example/v1", "sk-x",
                                        ["my-model"], llm._no_status, "Custom", fast=True)
    assert ans.answer == "ok-compat" and model == "my-model"
    assert calls[0][0] == "https://custom.example/v1/chat/completions"
    assert calls[0][2]["Authorization"] == "Bearer sk-x"
    assert calls[0][3] == (10, 30)


def test_anthropic_adapter_and_pydantic(monkeypatch):
    seen = {}

    def fake_post(url, body, headers, timeout=None):
        seen.update(url=url, body=body, headers=headers, timeout=timeout)
        return _Resp(200, {"model": "claude-haiku-5-5",
                           "content": [{"type": "text", "text": '{"answer": "claude-ok"}'}]})

    monkeypatch.setattr(llm, "_post_json", fake_post)
    ans, model = llm._ask_anthropic("hi", _Reply, "sk-ant-1", ["claude-haiku-5-5"], llm._no_status, fast=True)
    assert ans.answer == "claude-ok" and model == "claude-haiku-5-5"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == "sk-ant-1"
    assert "anthropic-version" in seen["headers"]
    assert seen["timeout"] == (10, 30)


def test_fast_task_flash_lite_fail_fast_and_order(monkeypatch):
    """fast prioritizes Flash-Lite, passes fast=True (thinking off), never sleeps on 429,
    tries remaining main-key models before switching to backup."""
    monkeypatch.setenv("LLM_PRIMARY_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("LLM_BACKUP_PROVIDER", "groq")
    monkeypatch.setenv("LLM_BACKUP_API_KEY", "groq-key")

    from core import gemini_models as gm
    monkeypatch.setattr(gm, "list_gemini_models",
                        lambda k: ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
    slept = []
    monkeypatch.setattr(llm.time, "sleep", lambda s: slept.append(s))

    tried = []

    def fake_gemini(api_key, model, prompt, schema, fast=False):
        tried.append(("gemini", model, fast))
        err = RuntimeError("429 Too Many Requests per minute")
        err.code = 429
        raise err

    def fake_post(url, body, headers, timeout=None):
        tried.append(("groq", body["model"], timeout))
        return _Resp(200, {"model": body["model"],
                           "choices": [{"message": {"content": '{"answer": "from-groq"}'}}]})

    monkeypatch.setattr(llm, "_gemini_generate", fake_gemini)
    monkeypatch.setattr(llm, "_post_json", fake_post)
    monkeypatch.setattr(llm, "_get_json", lambda url, headers, timeout=15: _Resp(200, {"data": []}))

    ans, prov, _ = llm.ask_json("translate", _Reply, task="fast")
    assert ans.answer == "from-groq" and prov == "Groq"
    assert slept == []                                # fail-fast: no sleep on 429
    assert tried[0] == ("gemini", "gemini-2.5-flash-lite", True)
    assert tried[1] == ("gemini", "gemini-2.5-flash", True)
    assert tried[2][0] == "groq" and tried[2][2] == (10, 30)


def test_fast_gemini_prefers_flash_lite_with_a_standard_model_configured(monkeypatch):
    from core import gemini_models as gm

    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(gm, "list_gemini_models",
                        lambda key: ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
    assert llm.default_gemini_models("some-key", "standard") == ["gemini-2.5-flash"]
    assert llm.default_gemini_models("some-key", "fast")[0] == "gemini-2.5-flash-lite"
    assert llm._thinking_off("gemini-2.5-flash-lite").thinking_budget == 0
    assert llm._thinking_off("gemini-3.5-flash-lite").thinking_level.value == "MINIMAL"
    assert llm._thinking_off("gemini-3.8-flash").thinking_level.value == "LOW"


def test_single_gemini_key_without_openrouter(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "only-gem")
    from core import gemini_models as gm
    monkeypatch.setattr(gm, "list_gemini_models", lambda k: ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
    monkeypatch.setattr(llm, "_gemini_generate", lambda k, m, p, s, fast=False: '{"answer": "solo-gem"}')
    events = []
    ans, prov, model = llm.ask_json("hello", _Reply, on_status=lambda c, p: events.append((c, p)), task="standard")
    assert ans.answer == "solo-gem" and prov == "Gemini" and model == "gemini-2.5-flash"
    assert not any(c == "llm_switch" for c, _ in events)


def test_error_classification_four_codes():
    assert llm_errors.classify_text("429 rate limit exceeded per minute", 429) == "rate_limit_minute"
    assert llm_errors.classify_text("503 service overloaded", 503) == "rate_limit_minute"
    assert llm_errors.classify_text("GenerateRequestsPerDayPerProjectPerModel", 429) == "quota_daily_or_credit"
    assert llm_errors.classify_text("insufficient credit", 402) == "quota_daily_or_credit"
    assert llm_errors.classify_text("invalid api key", 401) == "auth_invalid"
    assert llm_errors.classify_text("forbidden", 403) == "auth_invalid"
    assert llm_errors.classify_error(requests.Timeout("read timed out")) == "network_error"


def test_check_provider_key_all_providers(monkeypatch):
    from core import gemini_models as gm, openrouter_models as orm
    monkeypatch.setattr(gm, "check_gemini_key", lambda k: (True, "Gemini ok"))
    monkeypatch.setattr(orm, "check_openrouter_key", lambda k: (True, "OR ok"))
    monkeypatch.setattr(llm, "_get_json", lambda url, headers, timeout=15: (
        _Resp(401, text="bad key") if "bad" in str(headers) else
        _Resp(404, text="no models") if "nomodels" in url else
        _Resp(200, {"data": []})
    ))
    assert llm.check_provider_key("gemini", "g")[0] is True
    assert llm.check_provider_key("openrouter", "o")[0] is True
    assert llm.check_provider_key("openai", "sk-good")[0] is True
    assert llm.check_provider_key("anthropic", "sk-good")[0] is True
    assert llm.check_provider_key("groq", "gsk-good")[0] is True
    assert llm.check_provider_key("openai", "sk-bad")[0] is False
    assert llm.check_provider_key("custom", "k", "", "m")[0] is False
    assert llm.check_provider_key("custom", "k", "https://nomodels.local/v1", "my-m")[0] is True


# ------------------------------------------------------------------ 2. ui/api_settings.py & page_settings.py
@pytest.mark.parametrize("lang", LANG_NAMES)
def test_settings_main_and_backup_ui_three_languages(tmp_db, lang, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-only-key")
    at = _app()
    at.session_state["v2_lang"] = lang
    _goto(at, "settings")
    assert not at.exception, [e.value for e in at.exception]
    T = API_TEXT[lang]
    flat = _all_text(at)
    assert T["llm_main_header"] in flat
    assert T["llm_one_key_hint"] in flat                # gentle 1-key reminder
    assert at.selectbox(key="llm_main_provider").value == "gemini"
    # Model inputs hidden for built-in providers
    text_keys = {ti.key for ti in at.text_input}
    assert "gm_primary" not in text_keys and "gm_backup" not in text_keys and "or_typed" not in text_keys
    assert "in_CUSTOM_LLM_BASE_URL" not in text_keys and "in_CUSTOM_LLM_MODEL" not in text_keys
    # Check key button present
    btn_keys = {b.key for b in at.button}
    assert "llm_main_check" in btn_keys and "llm_backup_check" in btn_keys
    # Backup expander closed by default; has 6 providers
    backup_exp = next(e for e in at.expander if e.label == T["llm_backup_header"])
    assert backup_exp.proto.expanded is False
    assert list(at.selectbox(key="llm_backup_provider").options) == [T[f"llm_prov_{p}"] for p in llm.BACKUP_PROVIDERS]
    assert T["llm_paid_note"] in flat


def test_settings_custom_shows_url_and_model_and_auto_expands(tmp_db, monkeypatch):
    at = _app()
    at.session_state["v2_lang"] = VI
    at.session_state[OPEN_BACKUP_KEY] = True
    _goto(at, "settings")
    assert not at.exception, [e.value for e in at.exception]
    backup_exp = next(e for e in at.expander if e.label == API_TEXT[VI]["llm_backup_header"])
    assert backup_exp.proto.expanded is True
    # Switch backup provider to custom -> Base URL & Model name appear
    at.selectbox(key="llm_backup_provider").select("custom").run()
    assert not at.exception, [e.value for e in at.exception]
    text_keys = {ti.key for ti in at.text_input}
    assert "in_CUSTOM_LLM_BASE_URL" in text_keys and "in_CUSTOM_LLM_MODEL" in text_keys


def test_i18n_keys_complete_in_three_languages():
    for k in ("llm_err_rate_limit_minute", "llm_err_quota_daily_or_credit", "llm_err_auth_invalid",
              "llm_err_network_error", "llm_err_other", "llm_where_intake", "llm_where_drafts",
              "llm_retry", "llm_add_backup"):
        assert all(V2_TEXT[lg].get(k) for lg in LANG_NAMES), k
    for k in ("llm_main_header", "llm_backup_header", "btn_check_key", "llm_custom_url",
              "llm_custom_model", "llm_paid_note", "llm_one_key_hint",
              "llm_prov_gemini", "llm_prov_openrouter", "llm_prov_openai",
              "llm_prov_anthropic", "llm_prov_groq", "llm_prov_custom"):
        assert all(API_TEXT[lg].get(k) for lg in LANG_NAMES), k


# ------------------------------------------------------------------ 3. Screen 1 & Translate popup
def test_screen1_uses_standard_for_intake_and_fast_for_drafts(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    tasks_seen = []

    def fake_ask(on_status=None, grounded=False, task="standard"):
        tasks_seen.append(task)
        return FakeAsk()

    monkeypatch.setattr(page_scout, "_ask", fake_ask)
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "oa-k")
    monkeypatch.setattr(page_scout, "_tavily_key", lambda: "")
    page_scout._graph()
    assert "standard" in tasks_seen and "fast" in tasks_seen


def test_scout_llm_failure_keeps_table_and_jumps_to_backup_settings(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "oa-k")
    monkeypatch.setattr(page_scout, "_ask", lambda on_status=None, grounded=False, task="standard": FakeAsk())

    def failing_draft_ask(prompt, schema):
        raise llm.LLMUnavailable("429 per minute", llm_errors.RATE_LIMIT_MINUTE)

    def make_graph(on_status=None):
        return sa.build_graph("oa-k", FakeAsk(), client=FakeClient(), checkpointer=sa.open_checkpointer(),
                              abstract_fetch=lambda doi: "", ask_fast=failing_draft_ask)

    monkeypatch.setattr(page_scout, "_graph", make_graph)

    at = _app()
    at.session_state["v2_lang"] = VI
    _goto(at, "scout-idea")
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    _confirm_search(at, "algorithm aversion in hiring decisions")
    assert not at.exception, [e.value for e in at.exception]
    at.session_state["sc_chat"] = None
    at.run()
    assert not at.exception, [e.value for e in at.exception]

    # OpenAlex table is preserved; error banner shows cause + Retry + Add backup key
    assert any((b.key or "").startswith("sc_open_") for b in at.button)
    flat = _all_text(at)
    assert V2_TEXT[VI]["llm_err_rate_limit_minute"] in flat
    thread = at.session_state["sc_thread"]
    assert any(b.key == f"sc_llm_{thread}_retry" for b in at.button)
    backup_btn = at.button(key=f"sc_llm_{thread}_backup")
    backup_btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state.get(OPEN_BACKUP_KEY) is True
    # Landed on Settings with backup expander open
    backup_exp = next(e for e in at.expander if e.label == API_TEXT[VI]["llm_backup_header"])
    assert backup_exp.proto.expanded is True


def test_translate_failure_keeps_popup_open_retries_and_opens_backup(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "oa-k")

    def make_graph(on_status=None):
        return sa.build_graph("oa-k", FakeAsk(), client=FakeClient(), checkpointer=sa.open_checkpointer(),
                              abstract_fetch=lambda doi: "")

    monkeypatch.setattr(page_scout, "_graph", make_graph)

    attempts = {"n": 0, "tasks": []}

    def flaky_ask(on_status=None, grounded=False, task="standard"):
        attempts["tasks"].append(task)

        def call(prompt, schema):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise llm.LLMUnavailable("daily quota used up", llm_errors.QUOTA_DAILY_OR_CREDIT)
            return sa.Translation(motivation="Động lực tiếng Việt", abstract="Tóm tắt tiếng Việt")

        return call

    monkeypatch.setattr(page_scout, "_ask", flaky_ask)

    at = _app()
    at.session_state["v2_lang"] = VI
    _goto(at, "scout-idea")
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    _confirm_search(at)
    at.session_state["sc_chat"] = None
    at.run()

    first = at.session_state["sc_values"]["shown"][0]["openalex_id"]
    at.button(key=f"sc_open_{first}").click().run()
    assert at.session_state.get("sc_pop") is not None

    # First translate fails -> popup stays open, warning shown, Retry & Add backup key shown
    at.button(key=f"sc_tr_{first}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state.get("sc_pop") is not None
    assert "fast" in attempts["tasks"]
    assert V2_TEXT[VI]["llm_err_quota_daily_or_credit"] in _all_text(at)
    assert any(b.key == f"sc_tr_{first}_backup" for b in at.button)

    # Clicking Retry succeeds and renders the Vietnamese translation
    at.button(key=f"sc_tr_{first}_retry").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state.get("sc_pop") is not None
    assert "Động lực tiếng Việt" in _all_text(at)


@pytest.mark.parametrize(("quartile", "tier"), [("Q1", 2), ("Q2", 3), ("Q3", 0), ("Q4", 0)])
def test_official_sjr_suppresses_estimated_quartile(quartile, tier):
    source = {"issn": ["1234-5678"], "q_est": "Q1"}
    assert jt.tier_of(source) == {"tier": 3, "badge": "Q1 (est.)", "signals": ["Q1 (est.)"]}
    official = f"SJR {quartile}"
    result = jt.tier_of(source, {("1234-5678", "sjr"): quartile})
    assert result == {"tier": tier, "badge": official, "signals": [official]}


def test_sjr_csv_matches_multiple_issns_and_normalized_title(tmp_db, tmp_path):
    path = tmp_path / "scimagojr 2025.csv"
    header = "Title;Issn;SJR Best Quartile;Total Docs. (2025)\n"
    path.write_text(header + 'AI and Ethics;"27305961, 2730-5953; 4321-7650";Q1;10\n', encoding="utf-8")
    assert jt.load_local_sjr(tmp_path) == 3
    assert jt.load_local_sjr(tmp_path) == 0
    for source in (
        {"issn": ["2730-5961; 0000-0000"]},
        {"issn": ["43217650"]},
        {"display_name": "AI & Ethics."},
    ):
        assert jt.tier_of(source, jt.user_lists_for(source.get("issn", []), [source.get("display_name")]))["badge"] == "SJR Q1"

    old = path.stat().st_mtime_ns
    path.write_text(header + 'AI and Ethics;"27305961";Q2;10\n', encoding="utf-8")
    import os
    os.utime(path, ns=(old, old + 2_000_000_000))
    assert jt.load_local_sjr(tmp_path) == 1
    assert jt.tier_of({"display_name": "AI & Ethics"}, jt.user_lists_for([], ["AI & Ethics"]))["badge"] == "SJR Q2"


@pytest.mark.parametrize("language", LANG_NAMES)
def test_style_popup_rank_help_explains_only_present_signals(language):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_string("""
import streamlit as st
from ui.v2.page_scout import badge_line, signals_help

row = st.session_state["test_row"]
st.markdown(badge_line(row), help=signals_help(row))
""")
    at.session_state["v2_lang"] = language
    signals = {"FT50": "ft50", "UTD24": "utd24", "Core": "core", "ABDC A*": "abdc",
               "ABS 4*": "ajg", "NO-1": "no-1", "NO-2": "no-2", "DOAJ": "doaj", "SJR Q2": "sjr"}
    at.session_state["test_row"] = {
        "tier_tier": 1, "tier_badge": "FT50", "tier_signals": [*signals, "Q1 (est.)"]
    }
    at.run()
    assert not at.exception
    badge = at.markdown[0]
    translations = V2_TEXT[language]
    assert "Q1 (est.)" not in badge.value + badge.proto.help
    assert "Tier 1" in badge.value and "FT50" not in badge.value
    assert f"**Tier 1** · {translations['sc_rank_t1']}" in badge.proto.help
    assert all(f"**{sig}** · {translations[f'sc_rank_{key}']}" in badge.proto.help for sig, key in signals.items())
    assert translations["sc_rank_est"] not in badge.proto.help
    assert translations["sc_rank_t2"] not in badge.proto.help

    at.session_state["test_row"] = {
        "tier_tier": 3, "tier_badge": "Q1 (est.)", "tier_signals": ["Q1 (est.)"]
    }
    at.run()
    badge = at.markdown[0]
    assert "Tier 3" in badge.value and "Q1 (est.)" not in badge.value
    assert "Q1 (est.)" in badge.proto.help
    assert translations["sc_rank_est"] in badge.proto.help
    assert translations["sc_rank_sjr"] not in badge.proto.help
