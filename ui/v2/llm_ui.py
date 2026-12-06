"""Shared LLM error box (UX-3, item 10): plain cause in 3 languages + Retry + Add a backup key."""

from __future__ import annotations

import streamlit as st

from core import llm_errors
from ui.api_settings import OPEN_BACKUP_KEY
from ui.v2.common import open_view, t


def error_message(code: str) -> str:
    """Translated explanation for one of the four LLM error codes (or generic fallback)."""
    c = code if code in llm_errors.CODES else llm_errors.OTHER
    return t("llm_err_" + c)


def error_box(code: str, key_prefix: str) -> bool:
    """Draw a clear warning + Retry + Add a backup key. Returns True when the user clicks Retry.
    Works both on the main page and inside st.dialog (uses plain `if st.button(...)`, not callbacks)."""
    st.warning(error_message(code), icon=":material/warning:")
    bar = st.container(horizontal=True, gap="small", key=f"{key_prefix}_bar")
    retry = bar.button(t("llm_retry"), key=f"{key_prefix}_retry", icon=":material/refresh:")
    if bar.button(t("llm_add_backup"), key=f"{key_prefix}_backup", icon=":material/key:"):
        st.session_state.pop("sc_pop", None)
        st.session_state[OPEN_BACKUP_KEY] = True
        open_view("settings", {"v2_settings_view": "api", OPEN_BACKUP_KEY: True})
    return retry
