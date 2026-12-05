"""API keys and model choice: one block used by the classic sidebar (APP.py) and the
Settings screen of the new interface (APP_v2.py), so both always show and save the same thing.

Keys and model names are saved to .env (never printed). The texts are in API_TEXT (3 languages);
APP.py merges them into LANGUAGES, APP_v2.py passes API_TEXT[language] directly.
"""

from __future__ import annotations

import os
from typing import Dict, List

import streamlit as st
from dotenv import set_key, unset_key

from core import openalex
from core import scout_trends as trends
from core import gemini_models as gm, openrouter_models as orm  # module calls: tests can patch them

ENV_PATH = ".env"

API_TEXT = {
    "🇻🇳 Tiếng Việt": {
        "sidebar_header": "⚙️ Cấu hình Hệ thống",
        "gemini_header": "🔷 Gemini (phụ)",
        "openrouter_header": "🌐 OpenRouter (chính, model miễn phí)",
        "key_label": "API Key:",
        "btn_save_key": "💾 Lưu",
        "btn_remove_key": "🗑️ Xóa",
        "key_saved": "Đã kiểm tra và lưu key vào .env",
        "key_invalid": "Key không hợp lệ, chưa lưu.",
        "key_removed": "Đã xóa key khỏi .env",
        "key_status_ok": "✅ Đã có key",
        "key_status_missing": "⚠️ Chưa có key",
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
        "tavily_hint": "Đăng ký miễn phí tại app.tavily.com (1.000 lượt/tháng, không cần thẻ), chép khóa bắt đầu bằng tvly- rồi dán vào đây. Mỗi lần chạy Scout dùng 1 lượt.",
    },
    "🇬🇧 English": {
        "sidebar_header": "⚙️ System Configuration",
        "gemini_header": "🔷 Gemini (backup)",
        "openrouter_header": "🌐 OpenRouter (main, free models)",
        "key_label": "API Key:",
        "btn_save_key": "💾 Save",
        "btn_remove_key": "🗑️ Remove",
        "key_saved": "Key checked and saved to .env",
        "key_invalid": "Invalid key, not saved.",
        "key_removed": "Key removed from .env",
        "key_status_ok": "✅ Key set",
        "key_status_missing": "⚠️ No key",
        "gemini_primary": "Main model:",
        "gemini_fallback": "Backup model (when the main one is busy):",
        "openrouter_models": "Free models, in order of priority (max 3):",
        "openrouter_type": "Type model IDs (ending in :free), separated by commas:",
        "openrouter_quota": "Free requests left today: {remaining}/{limit}",
        "no_models": "No usable model found.",
        "openalex_header": "📚 OpenAlex (find papers)",
        "oa_budget": "💰 Budget left today: {b}",
        "oa_budget_fail": "Could not read the OpenAlex budget: {err}",
        "tavily_header": "🌐 Tavily (MiMi's web sources, optional)",
        "tavily_hint": "Sign up free at app.tavily.com (1,000 credits a month, no card), copy the key that starts with tvly- and paste it here. Each Scout run uses 1 credit.",
    },
    "🇹🇼 繁體中文": {
        "sidebar_header": "⚙️ 系統設定",
        "gemini_header": "🔷 Gemini（備援）",
        "openrouter_header": "🌐 OpenRouter（主要，免費模型）",
        "key_label": "API Key:",
        "btn_save_key": "💾 儲存",
        "btn_remove_key": "🗑️ 刪除",
        "key_saved": "Key 已驗證並儲存至 .env",
        "key_invalid": "Key 無效，未儲存。",
        "key_removed": "已從 .env 刪除 Key",
        "key_status_ok": "✅ 已設定 Key",
        "key_status_missing": "⚠️ 尚未設定 Key",
        "gemini_primary": "主要模型：",
        "gemini_fallback": "備用模型（主要模型忙碌時）：",
        "openrouter_models": "免費模型，依優先順序（最多 3 個）：",
        "openrouter_type": "輸入模型 ID（以 :free 結尾），以逗號分隔：",
        "openrouter_quota": "今日剩餘免費次數：{remaining}/{limit}",
        "no_models": "找不到可用的模型。",
        "openalex_header": "📚 OpenAlex（尋找文獻）",
        "oa_budget": "💰 今日剩餘額度：{b}",
        "oa_budget_fail": "無法讀取 OpenAlex 額度：{err}",
        "tavily_header": "🌐 Tavily（MiMi 搜尋網頁來源，選用）",
        "tavily_hint": "到 app.tavily.com 免費註冊（每月 1,000 點，不需信用卡），複製以 tvly- 開頭的金鑰貼到這裡。每次執行 Scout 用 1 點。",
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
                            disabled=busy)
    col_save, col_remove = st.columns(2)

    if col_save.button(text["btn_save_key"], key=f"save_{env_name}", use_container_width=True,
                       disabled=busy):
        new_key = new_key.strip()
        result = checker(new_key) if new_key else (False, "empty key")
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

    if col_remove.button(text["btn_remove_key"], key=f"rm_{env_name}", use_container_width=True,
                         disabled=busy or not current):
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


# ------------------------------------------------------------ the whole block
def render_api_settings(text: Dict[str, str], busy: bool) -> Dict:
    """OpenRouter, Gemini and OpenAlex blocks. Returns the keys and the chosen models:
    {openrouter_key, openrouter_choice, gemini_key, gemini_choice, openalex_key}."""
    if not os.path.exists(ENV_PATH):
        open(ENV_PATH, "a").close()  # set_key needs the file to exist

    # ---- OpenRouter (main): free models only
    openrouter_key = key_section(text, "OPENROUTER_API_KEY", text["openrouter_header"],
                                 orm.check_openrouter_key, fetch_openrouter_models, busy)
    openrouter_choice: List[str] = []
    if openrouter_key:
        saved = [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",") if m.strip()]
        try:
            free_models = fetch_openrouter_models(openrouter_key)
        except Exception as e:
            free_models = []
            st.error(f"OpenRouter: {e}")
        if free_models:
            openrouter_choice = st.multiselect(
                text["openrouter_models"], free_models,
                default=[m for m in saved if m in free_models], max_selections=3, key="or_models",
                disabled=busy)
        else:
            typed_models = st.text_input(text["openrouter_type"], value=", ".join(saved), key="or_typed",
                                         disabled=busy)
            openrouter_choice = [m.strip() for m in typed_models.split(",") if m.strip()]
        if openrouter_choice != saved:  # remember the choice (order matters) for next time
            set_key(ENV_PATH, "OPENROUTER_MODELS", ",".join(openrouter_choice))
            os.environ["OPENROUTER_MODELS"] = ",".join(openrouter_choice)
        quota = orm.free_quota(openrouter_key)
        if quota:
            st.caption(text["openrouter_quota"].format(remaining=quota.get("remaining"),
                                                       limit=quota.get("limit")))

    st.divider()

    # ---- Gemini (backup)
    gemini_key = key_section(text, "GEMINI_API_KEY", text["gemini_header"], gm.check_gemini_key,
                             fetch_gemini_models, busy)
    gemini_choice: List[str] = []
    if gemini_key:
        try:
            gemini_models = fetch_gemini_models(gemini_key)
        except Exception as e:
            gemini_models = []
            st.error(f"Gemini: {e}")
        if gemini_models:
            def default_index(env_name: str, fallback: int) -> int:
                saved = os.getenv(env_name, "")
                return gemini_models.index(saved) if saved in gemini_models else min(fallback, len(gemini_models) - 1)

            primary = st.selectbox(text["gemini_primary"], gemini_models,
                                   index=default_index("GEMINI_MODEL", 0), key="gm_primary",
                                   on_change=remember_model, args=("GEMINI_MODEL", "gm_primary"), disabled=busy)
            backup = st.selectbox(text["gemini_fallback"], gemini_models,
                                  index=default_index("GEMINI_FALLBACK_MODEL", 1), key="gm_backup",
                                  on_change=remember_model, args=("GEMINI_FALLBACK_MODEL", "gm_backup"), disabled=busy)
            gemini_choice = [primary, backup]
        else:
            # Listing is not allowed for some keys (e.g. Vertex express): type names instead.
            st.caption(text["no_models"])
            primary = st.text_input(text["gemini_primary"], value=os.getenv("GEMINI_MODEL", ""),
                                    key="gm_primary", on_change=remember_model,
                                    args=("GEMINI_MODEL", "gm_primary"), disabled=busy)
            backup = st.text_input(text["gemini_fallback"], value=os.getenv("GEMINI_FALLBACK_MODEL", ""),
                                   key="gm_backup", on_change=remember_model,
                                   args=("GEMINI_FALLBACK_MODEL", "gm_backup"), disabled=busy)
            gemini_choice = [m.strip() for m in (primary, backup) if m.strip()]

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

    return {"openrouter_key": openrouter_key, "openrouter_choice": openrouter_choice,
            "gemini_key": gemini_key, "gemini_choice": gemini_choice, "openalex_key": openalex_key}


def current_api_settings() -> Dict:
    """The saved keys and models, read from the environment (.env) without drawing anything.
    Used when a classic section is shown inside the new interface (no sidebar there)."""
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    gemini_choice = [m for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m]
    return {"openrouter_key": openrouter_key,
            "openrouter_choice": [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",")
                                  if m.strip()] if openrouter_key else [],
            "gemini_key": gemini_key, "gemini_choice": gemini_choice if gemini_key else [],
            "openalex_key": os.getenv("OPENALEX_API_KEY", "")}
