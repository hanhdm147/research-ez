"""Screen "Settings" (System group): API keys & models | preferences (segmented control).

API & models: the same block as the classic sidebar (ui/api_settings.py): OpenRouter free models,
Gemini backup, OpenAlex key, each checked before it is saved to .env (values are never shown).
Preferences: decision log and .bib exports, interface language (the switch at the top of the sidebar),
where the data lives, and how to start the classic 7-tab interface on its own. The review scope
(topic, focal DV) moved to Screen 1 in redesign step 7.
"""

from __future__ import annotations

import os

import streamlit as st

import core.db as db
from ui.api_settings import API_TEXT, OPEN_BACKUP_KEY, render_api_settings
from ui.v2.common import lang, page_header, t
from ui.v2.i18n import EN

VIEWS = ("api", "prefs")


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


def _sjr_box() -> None:
    """Optional official SCImago file (local only, git-ignored): status with its data year, uploader, remove."""
    from core import journal_tiers as jt
    with st.container(border=True, key="set_sjr_box"):
        st.markdown(f"**{t('sjr_title')}**")
        st.markdown(t("sjr_body", page=jt.SJR_PAGE, download=jt.SJR_DOWNLOAD))
        info = jt.sjr_status()
        if info:
            year = info.get("year")
            st.success(t("sjr_loaded", year=year or t("sjr_year_unknown"), n=info.get("n") or 0, name=info["name"]))
            if jt.is_outdated(year):
                st.warning(t("sjr_outdated", year=year))
            if st.button(t("sjr_remove"), key="sjr_remove"):
                jt.remove_sjr_file()
                st.rerun()
        else:
            st.caption(t("sjr_none"))
        up = st.file_uploader(t("sjr_upload"), type=["csv"], key="sjr_upload")
        if up is not None and st.button(t("sjr_save"), key="sjr_save", type="primary"):
            res = jt.save_sjr_file(up.name, up.getvalue())
            if not res.get("ok"):
                st.error(t("sjr_bad"))
            else:
                st.rerun()


def _proxy_box() -> None:
    from core import scout_store as store
    with st.container(border=True, key="set_proxy_box"):
        st.markdown(f"**{t('px_title')}**")
        st.caption(t("px_body"))
        if "px_value" not in st.session_state:
            st.session_state["px_value"] = store.get_pref("library_proxy")
        st.text_input(t("px_label"), key="px_value", placeholder="https://ezproxy.university.edu/login?url=")
        if st.button(t("px_save"), key="px_save"):
            val = (st.session_state.get("px_value") or "").strip()
            if val and not val.lower().startswith(("https://", "http://")):
                st.error(t("px_bad"))
            else:
                store.set_pref("library_proxy", val)
                st.toast(t("px_saved"))


def _view_prefs() -> None:
    st.caption(t("set_scope_moved"))   # FB-54: the scope fields are on Screen 1 now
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
    expand_backup = bool(st.session_state.get(OPEN_BACKUP_KEY))
    if expand_backup:
        st.session_state["v2_settings_view"] = "api"
    elif st.session_state.get("v2_settings_view") not in VIEWS:
        st.session_state["v2_settings_view"] = "api"
    view = st.segmented_control(t("set_view"), VIEWS, key="v2_settings_view", label_visibility="collapsed",
                                format_func=lambda v: t("set_view_" + v)) or "api"
    if view == "prefs":
        _view_prefs()
        return
    busy = st.session_state.get("job") is not None
    if busy:
        st.info(t("set_busy"))
    st.caption(t("pf_privacy"))   # FB-48: what leaves this computer
    with st.container(border=True, key="set_api_box"):
        render_api_settings(API_TEXT.get(lang()) or API_TEXT[EN], busy, expand_backup=expand_backup)
    _sjr_box()      # Research EZ Scout: optional official SJR file, next to the API keys
    _proxy_box()    # Research EZ Scout: library proxy prefix for "Open via library"
    from ui.v2.pending_ui import zotero_settings_box
    zotero_settings_box()   # FB-68: Zotero user id + key for "Send to Zotero"
