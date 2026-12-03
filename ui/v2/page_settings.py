"""Screen "Settings" (System group): API keys & models | preferences (segmented control).

API & models: the same block as the classic sidebar (ui/api_settings.py): OpenRouter free models,
Gemini backup, OpenAlex key, each checked before it is saved to .env (values are never shown).
Preferences: interface language (the switch at the top of the sidebar), where the data lives,
and how to start the classic 7-tab interface on its own.
"""

from __future__ import annotations

import os

import streamlit as st

import core.db as db
from ui.api_settings import API_TEXT, render_api_settings
from ui.v2.common import lang, page_header, t
from ui.v2.i18n import EN

VIEWS = ("api", "prefs")


def _scope_box() -> None:
    """FB-20 (B1): two inputs, the review topic and the focal outcome (DV), saved to data/project_scope.json."""
    from core.scope import load_scope, save_scope
    cur = load_scope()
    with st.container(border=True, key="set_scope_box"):
        st.markdown(f"**🎯 {t('scope_title')}**")
        st.caption(t("scope_body"))
        topic = st.text_input(t("scope_topic"), value=cur["topic"], key="set_scope_topic",
                              placeholder=t("scope_topic_ph"))
        dv = st.text_input(t("scope_dv"), value=cur["focal_dv"], key="set_scope_dv", placeholder=t("scope_dv_ph"))
        if st.button(t("scope_save"), key="set_scope_save", disabled=(topic.strip(), dv.strip()) == (cur["topic"], cur["focal_dv"])):
            save_scope(topic, dv)
            st.success(t("scope_saved"))


def _export_box() -> None:
    """FB-40: the decision log (CSV / JSON); FB-42: the whole library as .bib."""
    from core.decision_log import decision_rows, to_csv, to_json
    from core.model_studio import to_bib
    with st.container(border=True, key="set_export_box"):
        st.markdown(f"**🧾 {t('dl_title')}**")
        st.caption(t("dl_body"))
        rows = decision_rows()
        row = st.container(horizontal=True)
        row.download_button(t("dl_csv"), to_csv(rows), file_name="decision_log.csv", mime="text/csv", key="dl_csv")
        row.download_button(t("dl_json"), to_json(rows), file_name="decision_log.json", mime="application/json",
                            key="dl_json")
        row.download_button(t("dl_bib"), to_bib(db.list_papers()).encode("utf-8"), file_name="library.bib",
                            mime="application/x-bibtex", key="dl_bib")


def _view_prefs() -> None:
    _scope_box()
    _export_box()
    with st.container(border=True, key="set_lang_box"):
        st.markdown(f"**🌐 {t('set_lang_title')}**")
        st.caption(t("set_lang_body"))
    with st.container(border=True, key="set_data_box"):
        st.markdown(f"**🗄️ {t('set_data_title')}**")
        size = os.path.getsize(db.DB_PATH) / 1e6 if os.path.exists(db.DB_PATH) else 0.0
        st.markdown(t("set_data_db", path=os.path.abspath(db.DB_PATH), mb=f"{size:.1f}",
                      papers=len(db.list_papers())))
        st.caption(t("set_data_body"))
    with st.container(border=True, key="set_classic_box"):
        st.markdown(f"**🗂️ {t('set_classic_title')}**")
        st.caption(t("set_classic_body"))
        st.code("streamlit run APP.py", language=None)


def render() -> None:
    page_header("⚙️", "nav_settings", "set_caption", help_page="settings")
    if st.session_state.get("v2_settings_view") not in VIEWS:
        st.session_state["v2_settings_view"] = "api"
    view = st.segmented_control(t("set_view"), VIEWS, key="v2_settings_view", label_visibility="collapsed",
                                format_func=lambda v: t("set_view_" + v)) or "api"
    if view == "prefs":
        _view_prefs()
        return
    busy = st.session_state.get("job") is not None
    if busy:
        st.info(t("set_busy"))
    with st.container(border=True, key="set_api_box"):
        render_api_settings(API_TEXT.get(lang()) or API_TEXT[EN], busy)
