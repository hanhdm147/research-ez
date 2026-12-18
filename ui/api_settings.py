"""API keys and model choice: one block used by the classic sidebar (ui/classic_tools.py) and the
Settings screen of the new interface (streamlit_app.py), so both always show and save the same thing.

Keys and model names are saved to .env (never printed). The texts are in API_TEXT (3 languages);
ui/classic_tools.py merges them into LANGUAGES, streamlit_app.py passes API_TEXT[language] directly.
"""

from __future__ import annotations

import os
from typing import Dict, List

import streamlit as st
from dotenv import set_key, unset_key

from core import llm, openalex
from core import scout_trends as trends
from core import gemini_models as gm, openrouter_models as orm  # module calls: tests can patch them

ENV_PATH = ".env"
OPEN_BACKUP_KEY = "set_open_backup"

API_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "sidebar_header": "⚙️ Cấu hình Hệ thống",
        "gemini_header": "🔷 Gemini (phụ)",
        "openrouter_header": "🌐 OpenRouter (chính, model miễn phí)",
        "key_label": "API Key:",
        "btn_save_key": "💾 Lưu",
        "btn_remove_key": "🗑️ Xóa",
        "key_saved": "Đã kiểm tra và lưu API key vào .env",
        "key_invalid": "API key không hợp lệ, chưa lưu.",
        "key_removed": "Đã xóa API key khỏi .env",
        "key_status_ok": "✅ Đã có API key",
        "key_status_missing": "⚠️ Chưa có API key",
        "gemini_primary": "Model chính:",
        "gemini_fallback": "Model phụ (khi model chính quá tải):",
        "openrouter_models": "Model miễn phí, theo thứ tự ưu tiên (tối đa 3):",
        "openrouter_type": "Gõ mã model (đuôi :free), cách nhau bằng dấu phẩy:",
        "openrouter_quota": "Lượt miễn phí hôm nay: còn {remaining}/{limit}",
        "no_models": "Không tìm thấy model dùng được.",
        "openalex_header": "📚 OpenAlex (tìm tài liệu)",
        "oa_budget": "💰 Ngân sách hôm nay còn: {b}",
        "oa_budget_fail": "Không đọc được ngân sách OpenAlex: {err}",
        "tavily_header": "🌐 Tavily (MiMi tìm nguồn web, không bắt buộc)",
        "tavily_hint": "Đăng ký miễn phí tại app.tavily.com (1.000 lượt/tháng, không cần thẻ), chép API key bắt đầu bằng tvly- rồi dán vào đây. Mỗi lần chạy tìm ý tưởng dùng 1 lượt.",
        "llm_main_header": "🔑 Khóa AI chính",
        "llm_main_provider": "Nhà cung cấp chính:",
        "llm_backup_header": "🛡️ Khóa AI dự phòng (tùy chọn)",
        "llm_backup_provider": "Nhà cung cấp dự phòng:",
        "llm_prov_gemini": "Google Gemini",
        "llm_prov_openrouter": "OpenRouter",
        "llm_prov_openai": "OpenAI (ChatGPT)",
        "llm_prov_anthropic": "Anthropic (Claude)",
        "llm_prov_groq": "Groq",
        "llm_prov_custom": "Khác (chuẩn OpenAI)",
        "btn_check_key": "🔍 Kiểm tra khóa",
        "key_check_ok": "✅ Khóa hợp lệ ({detail})",
        "llm_custom_url": "Base URL:",
        "llm_custom_model": "Tên model:",
        "llm_paid_note": "💡 Lưu ý: API key của OpenAI, Anthropic hoặc nhà cung cấp khác là API key trả theo lượt (tách biệt với gói ChatGPT Plus / Claude Pro trên web). App chỉ gọi Khóa dự phòng khi Khóa chính hết lượt hoặc lỗi; OpenRouter luôn chỉ dùng model miễn phí (:free).",
        "llm_one_key_hint": "💡 Bạn đang dùng 1 khóa AI duy nhất — vẫn chạy bình thường, nhưng nếu hết hạn mức miễn phí theo phút/ngày thì việc dịch hoặc tóm tắt sẽ tạm dừng. Bạn có thể thêm Khóa dự phòng bên dưới bất cứ lúc nào.",
    },
    "🇬🇧 English": {
        "sidebar_header": "⚙️ System Configuration",
        "gemini_header": "🔷 Gemini (backup)",
        "openrouter_header": "🌐 OpenRouter (main, free models)",
        "key_label": "API Key:",
        "btn_save_key": "💾 Save",
        "btn_remove_key": "🗑️ Remove",
        "key_saved": "API key verified and saved to .env",
        "key_invalid": "Invalid API key; not saved.",
        "key_removed": "API key removed from .env",
        "key_status_ok": "✅ API key set",
        "key_status_missing": "⚠️ No API key",
        "gemini_primary": "Main model:",
        "gemini_fallback": "Backup model (when main model is busy):",
        "openrouter_models": "Free models, in priority order (up to 3):",
        "openrouter_type": "Enter model IDs (ending in :free), separated by commas:",
        "openrouter_quota": "Free requests left today: {remaining}/{limit}",
        "no_models": "No usable models found.",
        "openalex_header": "📚 OpenAlex (paper search)",
        "oa_budget": "💰 Daily budget left: {b}",
        "oa_budget_fail": "Could not read OpenAlex budget: {err}",
        "tavily_header": "🌐 Tavily (MiMi web sources, optional)",
        "tavily_hint": "Sign up free at app.tavily.com (1,000 requests/month, no card needed), copy the API key starting with tvly-, and paste it here. Each idea search uses 1 request.",
        "llm_main_header": "🔑 Main AI key",
        "llm_main_provider": "Main provider:",
        "llm_backup_header": "🛡️ Backup AI key (optional)",
        "llm_backup_provider": "Backup provider:",
        "llm_prov_gemini": "Google Gemini",
        "llm_prov_openrouter": "OpenRouter",
        "llm_prov_openai": "OpenAI (ChatGPT)",
        "llm_prov_anthropic": "Anthropic (Claude)",
        "llm_prov_groq": "Groq",
        "llm_prov_custom": "Other (OpenAI-compatible)",
        "btn_check_key": "🔍 Check key",
        "key_check_ok": "✅ Valid key ({detail})",
        "llm_custom_url": "Base URL:",
        "llm_custom_model": "Model name:",
        "llm_paid_note": "💡 Note: OpenAI, Anthropic, or custom API keys are pay-per-use (separate from ChatGPT Plus / Claude Pro web plans). The app only calls the Backup key when the Main key hits a limit or fails; OpenRouter always uses free (:free) models only.",
        "llm_one_key_hint": "💡 You are using 1 AI key — everything runs normally, though hitting free per-minute or daily rate limits will pause translation or summarization. You can add a Backup key below anytime.",
    },
    "🇹🇼 繁體中文": {
        "sidebar_header": "⚙️ 系統設定",
        "gemini_header": "🔷 Gemini（備用）",
        "openrouter_header": "🌐 OpenRouter（主要，免費模型）",
        "key_label": "API Key：",
        "btn_save_key": "💾 儲存",
        "btn_remove_key": "🗑️ 刪除",
        "key_saved": "已驗證並將 API key 儲存至 .env",
        "key_invalid": "API key 無效，尚未儲存。",
        "key_removed": "已從 .env 移除 API key",
        "key_status_ok": "✅ 已設定 API key",
        "key_status_missing": "⚠️ 尚未設定 API key",
        "gemini_primary": "主要模型：",
        "gemini_fallback": "備用模型（主要模型忙碌時）：",
        "openrouter_models": "免費模型，依優先順序排列（最多 3 個）：",
        "openrouter_type": "輸入模型代碼（結尾為 :free），以逗號分隔：",
        "openrouter_quota": "今日剩餘免費額度：{remaining}/{limit}",
        "no_models": "找不到可用的模型。",
        "openalex_header": "📚 OpenAlex（搜尋文獻）",
        "oa_budget": "💰 今日剩餘額度：{b}",
        "oa_budget_fail": "無法讀取 OpenAlex 額度：{err}",
        "tavily_header": "🌐 Tavily（MiMi 搜尋網頁來源，選用）",
        "tavily_hint": "於 app.tavily.com 免費註冊（每月 1,000 次，免信用卡），複製以 tvly- 開頭的 API key 貼於此處。每次構想搜尋消耗 1 次額度。",
        "llm_main_header": "🔑 主要 AI 金鑰",
        "llm_main_provider": "主要供應商：",
        "llm_backup_header": "🛡️ 備用 AI 金鑰（選用）",
        "llm_backup_provider": "備用供應商：",
        "llm_prov_gemini": "Google Gemini",
        "llm_prov_openrouter": "OpenRouter",
        "llm_prov_openai": "OpenAI (ChatGPT)",
        "llm_prov_anthropic": "Anthropic (Claude)",
        "llm_prov_groq": "Groq",
        "llm_prov_custom": "其他（OpenAI 相容）",
        "btn_check_key": "🔍 測試金鑰",
        "key_check_ok": "✅ 金鑰有效（{detail}）",
        "llm_custom_url": "Base URL：",
        "llm_custom_model": "模型名稱：",
        "llm_paid_note": "💡 注意：OpenAI、Anthropic 或其他供應商的 API key 採按量計費（與網頁版 ChatGPT Plus / Claude Pro 訂閱分開）。僅在主要金鑰額度用盡或失敗時才會改用備用金鑰；OpenRouter 永遠只使用免費模型（:free）。",
        "llm_one_key_hint": "💡 目前僅設定 1 組 AI 金鑰——程式可正常執行，但若達到每分鐘或每日免費上限，翻譯與摘要功能將暫停。您隨時可在下方新增備用金鑰。",
    },
}


# ------------------------------------------------------------ cached model lists
@st.cache_data(ttl=3600, show_spinner="Loading free OpenRouter models...")
def fetch_openrouter_models(api_key: str) -> List[str]:
    """Free (':free') long-context OpenRouter models, refreshed every hour."""
    if not api_key:
        return []
    return orm.list_free_models(api_key)


@st.cache_data(ttl=86400, show_spinner="Loading Gemini models...")
def fetch_gemini_models(api_key: str) -> List[str]:
    if not api_key:
        return []
    return gm.list_gemini_models(api_key)


@st.cache_data(ttl=60, show_spinner=False)
def fetch_openalex_budget(api_key: str):
    """OpenAlex daily budget (refreshed at most once a minute; cleared after a search)."""
    if not api_key:
        return None
    return openalex.get_budget(api_key)


# ------------------------------------------------------------ one provider block
class _NoCache:
    """For a key with no cached lookup (Tavily): key_section calls .clear() after Save / Remove."""

    @staticmethod
    def clear() -> None:
        return None


_NO_CACHE = _NoCache()


def key_section(text: Dict[str, str], env_name: str, header: str, checker, cache_to_clear, busy: bool) -> str:
    """Draw one provider block: status, key input, Save and Remove. Returns the current key."""
    st.subheader(header)
    current = os.getenv(env_name, "")
    st.caption(text["key_status_ok"] if current else text["key_status_missing"])

    new_key = st.text_input(text["key_label"], value=current, type="password", key=f"in_{env_name}",
                            disabled=busy, live=True).strip()
    actions_disabled = busy or not new_key
    col_save, col_remove = st.columns(2)

    if col_save.button(text["btn_save_key"], key=f"save_{env_name}", width="stretch",
                       disabled=actions_disabled):
        result = checker(new_key)
        # Accept both styles: True/False, or (True/False, "detail")
        ok, detail = result if isinstance(result, tuple) else (bool(result), "no detail (old checker)")
        if ok:
            set_key(ENV_PATH, env_name, new_key)
            if env_name == "GEMINI_API_KEY":  # remember which Google endpoint worked
                set_key(ENV_PATH, "GEMINI_USE_VERTEX", os.environ.get("GEMINI_USE_VERTEX", "0"))
            os.environ[env_name] = new_key
            cache_to_clear.clear()
            st.success(f"{text['key_saved']} ({detail})")
            st.rerun()
        else:
            st.error(text["key_invalid"])
            with st.expander("Details"):
                st.code(detail, language=None)  # the real error from the provider

    if col_remove.button(text["btn_remove_key"], key=f"rm_{env_name}", width="stretch",
                         disabled=actions_disabled or not current):
        unset_key(ENV_PATH, env_name)
        os.environ.pop(env_name, None)
        cache_to_clear.clear()
        st.session_state.pop(f"in_{env_name}", None)
        st.success(text["key_removed"])
        st.rerun()

    return os.getenv(env_name, "")


def remember_model(env_name: str, state_key: str):
    """Save the chosen Gemini model to .env so it is the default next time."""
    value = st.session_state.get(state_key)
    if value:
        set_key(ENV_PATH, env_name, value)
        os.environ[env_name] = value


def _prov_label(text: Dict[str, str], prov: str) -> str:
    return text.get(f"llm_prov_{prov}", llm.LABELS.get(prov, prov))


def _default_main_provider() -> str:
    saved = (os.getenv("LLM_PRIMARY_PROVIDER") or "").strip().lower()
    if saved in llm.MAIN_PROVIDERS:
        return saved
    if os.getenv("OPENROUTER_API_KEY") and not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        return "openrouter"
    return "gemini"


def _save_main_provider() -> None:
    prov = st.session_state.get("llm_main_provider")
    if prov in llm.MAIN_PROVIDERS:
        if not os.path.exists(ENV_PATH):
            open(ENV_PATH, "a", encoding="utf-8").close()
        set_key(ENV_PATH, "LLM_PRIMARY_PROVIDER", prov)
        os.environ["LLM_PRIMARY_PROVIDER"] = prov


def _render_main_llm(text: Dict[str, str], busy: bool) -> None:
    """Main AI key: Google Gemini (default) or OpenRouter + 1 key input + Check / Save / Remove.
    Model name inputs are hidden: core/llm.py selects models automatically by task."""
    st.subheader(text["llm_main_header"])
    default_prov = _default_main_provider()
    prov = st.selectbox(
        text["llm_main_provider"],
        list(llm.MAIN_PROVIDERS),
        index=list(llm.MAIN_PROVIDERS).index(default_prov),
        format_func=lambda p: _prov_label(text, p),
        key="llm_main_provider",
        on_change=_save_main_provider,
        disabled=busy,
    )

    env_name = "GEMINI_API_KEY" if prov == "gemini" else "OPENROUTER_API_KEY"
    cache_to_clear = fetch_gemini_models if prov == "gemini" else fetch_openrouter_models
    current = os.getenv(env_name, "")
    st.caption(text["key_status_ok"] if current else text["key_status_missing"])

    new_key = st.text_input(text["key_label"], value=current, type="password", key=f"in_{env_name}",
                            disabled=busy, live=True).strip()
    actions_disabled = busy or not new_key
    c_check, c_save, c_rm = st.columns(3)
    if c_check.button(text["btn_check_key"], key="llm_main_check", width="stretch", disabled=actions_disabled):
        ok, detail = llm.check_provider_key(prov, new_key)
        if ok:
            st.success(text["key_check_ok"].format(detail=detail))
        else:
            st.error(text["key_invalid"])
            with st.expander("Details", key="llm_main_check_det"):
                st.code(detail, language=None)

    if c_save.button(text["btn_save_key"], key=f"save_{env_name}", width="stretch", disabled=actions_disabled):
        ok, detail = llm.check_provider_key(prov, new_key)
        if ok:
            set_key(ENV_PATH, "LLM_PRIMARY_PROVIDER", prov)
            os.environ["LLM_PRIMARY_PROVIDER"] = prov
            set_key(ENV_PATH, env_name, new_key)
            if env_name == "GEMINI_API_KEY":
                set_key(ENV_PATH, "GEMINI_USE_VERTEX", os.environ.get("GEMINI_USE_VERTEX", "0"))
            os.environ[env_name] = new_key
            cache_to_clear.clear()
            st.success(f"{text['key_saved']} ({detail})")
            st.rerun()
        else:
            st.error(text["key_invalid"])
            with st.expander("Details", key="llm_main_save_det"):
                st.code(detail, language=None)

    if c_rm.button(text["btn_remove_key"], key=f"rm_{env_name}", width="stretch",
                   disabled=actions_disabled or not current):
        unset_key(ENV_PATH, env_name)
        os.environ.pop(env_name, None)
        cache_to_clear.clear()
        st.session_state.pop(f"in_{env_name}", None)
        st.success(text["key_removed"])
        st.rerun()

    if prov == "openrouter" and current:
        quota = orm.free_quota(current)
        if quota:
            st.caption(text["openrouter_quota"].format(remaining=quota.get("remaining"),
                                                       limit=quota.get("limit")))
    if llm.configured_count() == 1:
        st.caption(text["llm_one_key_hint"])


def _render_backup_llm(text: Dict[str, str], busy: bool, expanded: bool = False) -> None:
    """Optional backup AI key inside a collapsed expander (auto-expanded when opened from an error alert).
    Supports 6 providers; Base URL + Model name are shown ONLY for Custom (OpenAI-compatible)."""
    cfg = llm.backup_config()
    saved_prov = cfg["provider"] or "openai"
    with st.expander(text["llm_backup_header"], expanded=bool(expanded), key="llm_backup_exp"):
        st.caption(text["llm_paid_note"])
        prov = st.selectbox(
            text["llm_backup_provider"],
            list(llm.BACKUP_PROVIDERS),
            index=list(llm.BACKUP_PROVIDERS).index(saved_prov) if saved_prov in llm.BACKUP_PROVIDERS else 0,
            format_func=lambda p: _prov_label(text, p),
            key="llm_backup_provider",
            disabled=busy,
        )
        current = os.getenv("LLM_BACKUP_API_KEY", "")
        st.caption(text["key_status_ok"] if (current and cfg["provider"]) else text["key_status_missing"])
        b_key = st.text_input(text["key_label"], value=current, type="password",
                              key="in_LLM_BACKUP_API_KEY", disabled=busy, live=True).strip()
        actions_disabled = busy or not b_key
        b_url, b_model = "", ""
        if prov == "custom":
            b_url = st.text_input(text["llm_custom_url"], value=os.getenv("CUSTOM_LLM_BASE_URL", ""),
                                  placeholder="https://api.example.com/v1",
                                  key="in_CUSTOM_LLM_BASE_URL", disabled=busy)
            b_model = st.text_input(text["llm_custom_model"], value=os.getenv("CUSTOM_LLM_MODEL", ""),
                                    placeholder="gpt-4o-mini",
                                    key="in_CUSTOM_LLM_MODEL", disabled=busy)
        c_check, c_save, c_rm = st.columns(3)
        if c_check.button(text["btn_check_key"], key="llm_backup_check", width="stretch", disabled=actions_disabled):
            ok, detail = llm.check_provider_key(prov, b_key, b_url.strip(), b_model.strip())
            if ok:
                st.success(text["key_check_ok"].format(detail=detail))
            else:
                st.error(text["key_invalid"])
                with st.expander("Details", key="llm_backup_check_det"):
                    st.code(detail, language=None)

        if c_save.button(text["btn_save_key"], key="save_LLM_BACKUP_API_KEY", width="stretch",
                         disabled=actions_disabled):
            ok, detail = llm.check_provider_key(prov, b_key, b_url.strip(), b_model.strip())
            if ok:
                set_key(ENV_PATH, "LLM_BACKUP_PROVIDER", prov)
                set_key(ENV_PATH, "LLM_BACKUP_API_KEY", b_key)
                os.environ["LLM_BACKUP_PROVIDER"] = prov
                os.environ["LLM_BACKUP_API_KEY"] = b_key
                if prov == "custom":
                    set_key(ENV_PATH, "CUSTOM_LLM_BASE_URL", b_url.strip())
                    set_key(ENV_PATH, "CUSTOM_LLM_MODEL", b_model.strip())
                    os.environ["CUSTOM_LLM_BASE_URL"] = b_url.strip()
                    os.environ["CUSTOM_LLM_MODEL"] = b_model.strip()
                else:
                    unset_key(ENV_PATH, "CUSTOM_LLM_BASE_URL")
                    unset_key(ENV_PATH, "CUSTOM_LLM_MODEL")
                    os.environ.pop("CUSTOM_LLM_BASE_URL", None)
                    os.environ.pop("CUSTOM_LLM_MODEL", None)
                st.success(f"{text['key_saved']} ({detail})")
                st.rerun()
            else:
                st.error(text["key_invalid"])
                with st.expander("Details", key="llm_backup_save_det"):
                    st.code(detail, language=None)

        if c_rm.button(text["btn_remove_key"], key="rm_LLM_BACKUP_API_KEY", width="stretch",
                       disabled=actions_disabled or not current):
            for k in ("LLM_BACKUP_PROVIDER", "LLM_BACKUP_API_KEY", "CUSTOM_LLM_BASE_URL", "CUSTOM_LLM_MODEL"):
                unset_key(ENV_PATH, k)
                os.environ.pop(k, None)
            st.session_state.pop("in_LLM_BACKUP_API_KEY", None)
            st.success(text["key_removed"])
            st.rerun()


# ------------------------------------------------------------ the whole block
def render_api_settings(
    text: Dict[str, str], busy: bool, expand_backup: bool = False, *, main_card: bool = False
) -> Dict:
    """Main AI key (Gemini / OpenRouter), optional Backup AI key (6 providers), OpenAlex and Tavily.
    Returns {openrouter_key, openrouter_choice, gemini_key, gemini_choice, openalex_key, ...}."""
    if not os.path.exists(ENV_PATH):
        open(ENV_PATH, "a", encoding="utf-8").close()  # set_key needs the file to exist

    if main_card:
        with st.container(border=True, key="set_main_ai"):
            _render_main_llm(text, busy)
    else:
        _render_main_llm(text, busy)
    _render_backup_llm(text, busy, expanded=expand_backup)

    st.divider()

    # ---- OpenAlex (finding more papers; also the novelty critic)
    openalex_key = key_section(text, "OPENALEX_API_KEY", text["openalex_header"], openalex.check_key,
                               fetch_openalex_budget, busy)
    if openalex_key:
        try:
            budget = fetch_openalex_budget(openalex_key)
            if budget:
                st.caption(text["oa_budget"].format(b=openalex.budget_text(budget)))
        except Exception as e:
            st.caption(text["oa_budget_fail"].format(err=str(e)[:120]))

    # ---- Tavily (optional web sources for MiMi, the Scout's trend finder, FB-95)
    key_section(text, "TAVILY_API_KEY", text["tavily_header"], trends.check_tavily_key, _NO_CACHE, busy)
    st.caption(text["tavily_hint"])

    return current_api_settings()


def current_api_settings() -> Dict:
    """The saved keys and models, read from the environment (.env) without drawing anything.
    Used when a classic section is shown inside the new interface (no sidebar there)."""
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    gemini_key = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
    gemini_choice = [m for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m]
    bcfg = llm.backup_config()
    return {"openrouter_key": openrouter_key,
            "openrouter_choice": [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",")
                                  if m.strip()] if openrouter_key else [],
            "gemini_key": gemini_key, "gemini_choice": gemini_choice if gemini_key else [],
            "openalex_key": os.getenv("OPENALEX_API_KEY", ""),
            "primary_provider": llm.main_provider() or _default_main_provider(),
            "backup_provider": bcfg["provider"],
            "backup_key": bcfg["key"]}
