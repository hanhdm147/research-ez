"""Screen 3, tab 1 - the 15-column study table (FB-55, redesign step 4).

One row per analyzed paper (core/study_table.py). Columns 5-9 are rebuilt from the paths every
run; the user edits paths on Screen 2 and the theme tag here. Selecting a row (single-row
selection) lists that paper's paths with a View PDF button for each quote. Downloads: Excel
(sheet 1 study table, sheet 2 paths) and a .bib file of the same papers.
"""

from __future__ import annotations

import streamlit as st

from core import study_table as stt
from ui.v2.common import t
from ui.v2.components import view_pdf_button

LABEL_KEYS = [*stt.STUDY_COLUMNS, *stt.PATH_COLUMNS, "sheet_studies", "sheet_paths", "res_direct", "res_ns",
              "res_mediation", "res_moderation", "res_none", "sign_+", "sign_-", "sign_0", "sign_~",
              "role_direct", "role_mediation", "role_moderation", "review_auto", "review_user", "review_pending",
              "et_al", "nd", *[f"design_{d}" for d in ("SURVEY_SEM", "SURVEY_REGRESSION", "EXPERIMENT",
                                                         "ARCHIVAL_ECONOMETRIC", "CONFIGURATIONAL_QCA_NCA",
                                                         "META_ANALYSIS", "QUALITATIVE_PROPOSITION")]]


def labels() -> dict:
    """Translated labels for core/study_table.py (same keys as its LABELS)."""
    return {k: t("stt_" + k.replace("+", "pos").replace("-", "neg").replace("~", "nl")) for k in LABEL_KEYS}


def _save_theme(citekey: str, key: str) -> None:
    import core.db as db
    db.set_paper_theme(citekey, st.session_state.get(key) or "")
    st.session_state["stt_theme_msg"] = citekey


def _paths(data: dict, citekey: str) -> None:
    paths = stt.paths_of(data, citekey)
    st.markdown(f"#### {t('stt_paths_title', ck=citekey, n=len(paths))}")
    row = next((r for r in data["rows"] if r["study_id"] == citekey), None)
    if row is not None:
        key = f"stt_theme_{citekey}"
        if key not in st.session_state:
            st.session_state[key] = row["theme"]
        c1, c2 = st.columns([0.75, 0.25], vertical_alignment="bottom")
        c1.text_input(t("stt_theme_label"), key=key, help=t("stt_theme_help"))
        c2.button(t("stt_theme_save"), key=f"stt_theme_btn_{citekey}", on_click=_save_theme, args=(citekey, key),
                  width="stretch")
        if st.session_state.pop("stt_theme_msg", None) == citekey:
            st.success(t("stt_theme_saved"))
    if not paths:
        st.info(t("stt_no_paths"))
        return
    for i, p in enumerate(paths):
        with st.container(border=True, key=f"stt_path_{citekey}_{i}"):
            mid = f" → [{p['mediator']}]" if p["mediator"] else ""
            mod = f" · W: {p['moderator']}" if p["moderator"] else ""
            head = f"**{p['hypothesis'] or '–'}** · {p['role']} · {p['x']}{mid} → {p['y']}{mod}"
            c1, c2 = st.columns([0.8, 0.2], vertical_alignment="center")
            c1.markdown(head)
            c1.caption(f"{t('stt_result')}: {p['result']}"
                       + (f" · {p['effect_size']}" if p["effect_size"] else "")
                       + f" · {t('stt_pg')} {p['page'] if p['page'] is not None else '?'} · {p['review']}")
            if p["quote"]:
                c1.markdown(f"_{p['quote']}_")
            with c2:
                view_pdf_button(citekey, p["page"], p["quote"], key=f"stt_pdf_{citekey}_{i}", status=p["quote_check"])


def render() -> None:
    lab = labels()
    data = stt.load(lab)
    rows = data["rows"]
    if not rows:
        st.info(t("stt_empty"))
        return
    st.caption(t("stt_intro", n=len(rows)))
    old = sum(1 for p in data["papers"] if stt.is_analyzed(p) and not p.get("research_focus"))
    if old:
        st.caption(t("stt_old_prompt", n=old))
    studies, paths = stt.frames(data, lab)
    c1, c2, c3 = st.columns([0.5, 0.25, 0.25], vertical_alignment="bottom")
    by_theme = c1.toggle(t("stt_group_theme"), key="stt_by_theme", help=t("stt_group_theme_help"))
    c2.download_button(f"⬇ {t('stt_xlsx')}", stt.to_xlsx(data, lab), file_name="study_table.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key="stt_xlsx", width="stretch")
    c3.download_button(f"⬇ {t('stt_bib')}", stt.to_bib(data).encode("utf-8"), file_name="study_table.bib",
                       mime="application/x-bibtex", key="stt_bib", width="stretch")
    config = {lab["study_id"]: st.column_config.TextColumn(pinned=True),
              lab["citation_and_journal"]: st.column_config.TextColumn(pinned=True, width="medium")}
    if by_theme:
        themes = [th for th, _ in stt.theme_counts(rows)]
        groups = [(th, [i for i, r in enumerate(rows) if r["theme"] == th]) for th in themes]
        rest = [i for i, r in enumerate(rows) if not r["theme"]]
        if rest:
            groups.append((t("stt_theme_none"), rest))
        for g, (name, idx) in enumerate(groups):
            with st.expander(f"{name} ({len(idx)})", expanded=True, key=f"stt_grp_{g}"):
                st.dataframe(studies.iloc[idx], hide_index=True, width="stretch", column_config=config,
                             key=f"stt_grp_table_{g}")
        st.caption(t("stt_group_hint"))
        return
    event = st.dataframe(studies, hide_index=True, width="stretch", column_config=config, key="stt_table",
                         on_select="rerun", selection_mode="single-row")
    st.caption(t("stt_select_hint"))
    picked = list(getattr(getattr(event, "selection", None), "rows", None) or [])
    if picked and picked[0] < len(rows):
        _paths(data, rows[picked[0]]["study_id"])
