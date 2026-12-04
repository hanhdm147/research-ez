"""Screen 3, tab 1 - the 15-column study table (FB-55, redesign step 4).

One row per analyzed paper (core/study_table.py). Columns 5-9 are rebuilt from the paths every
run; the user edits paths on Screen 2 and the theme tag here. Selecting a row (single-row
selection) lists that paper's paths with a View PDF button for each quote. Downloads: Excel
(sheet 1 study table, sheet 2 paths) and a .bib file of the same papers.
Redesign steps 8-9: the table follows the shared filter of Screen 3 (keep); themes (FB-56): one AI
call proposes 3-5 concept-centric themes (core/themes.py), shown as a preview; "Apply" writes them
as draft tags (🤖) that the user renames, merges or moves. The default view stays the flat table;
"Group by theme" shows one collapsed expander per theme (theme -> papers).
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


# ------------------------------------------------------------------ themes (FB-56, step 9a)
def _ask_themes(rows) -> None:
    from core import themes
    from core.llm import LLMUnavailable, ask_json
    from core.scope import load_scope
    from dotenv import load_dotenv

    from ui.api_settings import current_api_settings
    load_dotenv(override=True)          # keys saved in Settings (.env); never shown
    api = current_api_settings()
    if not (api.get("openrouter_key") or api.get("gemini_key")):
        st.session_state["thm_error"] = t("thm_no_key")
        return

    def ask(prompt, schema):
        return ask_json(prompt, schema, openrouter_models=api.get("openrouter_choice"),
                        gemini_models=api.get("gemini_choice"))[0]
    try:
        with st.spinner(t("thm_running")):
            st.session_state["thm_proposal"] = themes.propose(rows, ask, load_scope())
        st.session_state.pop("thm_error", None)
    except LLMUnavailable as e:
        st.session_state["thm_error"] = t("thm_failed", err=str(e)[:300])


def _apply_proposal() -> None:
    from core import themes
    prop = st.session_state.pop("thm_proposal", None)
    if prop:
        n = themes.apply_proposal(prop, other_label=t("thm_other"))
        st.session_state["thm_msg"] = t("thm_applied", n=n)
        st.session_state["stt_by_theme"] = True


def _proposal_box() -> None:
    prop = st.session_state.get("thm_proposal")
    if not prop:
        return
    with st.container(border=True, key="thm_preview"):
        st.markdown(f"**🤖 {t('thm_preview_title', n=len(prop['themes']))}**")
        st.caption(t("thm_preview_note"))
        for th in prop["themes"]:
            st.markdown(f"- **{th['label']}** ({len(th['papers'])}): {th['justification']}  \n"
                        f"  {', '.join(th['papers'])}")
        if prop["other"]:
            st.markdown(f"- **{t('thm_other')}** ({len(prop['other'])}): {', '.join(prop['other'])}")
        for r in prop["refused"]:
            st.caption("✗ " + t("thm_refused_" + r["why"], label=r["label"]))
        row = st.container(horizontal=True)
        row.button(t("thm_apply"), key="thm_apply", type="primary", on_click=_apply_proposal,
                   disabled=not prop["themes"])
        row.button(t("thm_discard"), key="thm_discard", on_click=lambda: st.session_state.pop("thm_proposal", None))


def _rename(old_key: str, new_key: str) -> None:
    from core import themes
    old, new = st.session_state.get(old_key), (st.session_state.get(new_key) or "").strip()
    if old and new:
        themes.rename_theme(old, new)
        st.session_state["thm_msg"] = t("thm_renamed", old=old, new=new)
        st.session_state[new_key] = ""


def _merge(src_key: str, dst_key: str) -> None:
    from core import themes
    src, dst = st.session_state.get(src_key), st.session_state.get(dst_key)
    if src and dst and src != dst:
        n = themes.merge_themes(src, dst)
        st.session_state["thm_msg"] = t("thm_merged", src=src, dst=dst, n=n)


def _move(paper_key: str, theme_key: str) -> None:
    from core import themes
    ck, th = st.session_state.get(paper_key), (st.session_state.get(theme_key) or "").strip()
    if ck and th:
        themes.move_paper(ck, th)
        st.session_state["thm_msg"] = t("thm_moved", ck=ck, theme=th)


def _theme_editor(rows) -> None:
    names = [th for th, _ in stt.theme_counts(rows)]
    with st.popover(f"✏️ {t('thm_edit')}", key="thm_edit_pop", width="stretch"):
        if not names:
            st.caption(t("thm_edit_none"))
        else:
            st.markdown(f"**{t('thm_rename')}**")
            st.selectbox(t("thm_theme"), names, key="thm_ren_old")
            st.text_input(t("thm_new_name"), key="thm_ren_new")
            st.button(t("thm_rename"), key="thm_ren_btn", on_click=_rename, args=("thm_ren_old", "thm_ren_new"))
            if len(names) > 1:
                st.markdown(f"**{t('thm_merge')}**")
                st.selectbox(t("thm_merge_src"), names, key="thm_mrg_src")
                st.selectbox(t("thm_merge_dst"), names, key="thm_mrg_dst", index=1)
                st.button(t("thm_merge"), key="thm_mrg_btn", on_click=_merge, args=("thm_mrg_src", "thm_mrg_dst"))
        st.markdown(f"**{t('thm_move')}**")
        st.selectbox(t("thm_paper"), [r["study_id"] for r in rows], key="thm_mv_paper")
        st.text_input(t("thm_move_to"), key="thm_mv_theme", help=t("thm_move_help"),
                      placeholder=", ".join(names[:3]))
        st.button(t("thm_move"), key="thm_mv_btn", on_click=_move, args=("thm_mv_paper", "thm_mv_theme"))


def _grouped(rows, papers) -> None:
    """Theme -> papers, one collapsed expander per theme (a dropdown-like view, FB-56)."""
    import core.db as db
    import pandas as pd
    notes = db.theme_notes()
    source = {p["citekey"]: p.get("theme_source") for p in papers}
    groups = [(th, [r for r in rows if r["theme"] == th]) for th, _ in stt.theme_counts(rows)]
    rest = [r for r in rows if not r["theme"]]
    if rest:
        groups.append((t("stt_theme_none"), rest))
    for g, (name, members) in enumerate(groups):
        draft = any(source.get(r["study_id"]) == "ai" for r in members)
        with st.expander(f"{'🤖 ' if draft else ''}{name} ({len(members)})", expanded=False, key=f"stt_grp_{g}"):
            note = (notes.get(name) or {}).get("justification")
            if note:
                st.caption(t("thm_why", why=note))
            if draft:
                st.caption(t("thm_draft_note"))
            st.dataframe(pd.DataFrame([{t("stt_study_id"): r["study_id"],
                                        t("stt_citation_and_journal"): r["citation_and_journal"],
                                        t("stt_research_focus"): r["research_focus"],
                                        t("stt_research_design"): r["research_design"]} for r in members]),
                         hide_index=True, width="stretch", key=f"stt_grp_table_{g}")
    st.caption(t("stt_group_hint"))


def render(keep=None) -> None:
    """keep: citekeys of the shared Screen-3 filter (None = every analyzed paper)."""
    lab = labels()
    data = stt.load(lab)
    if keep is not None:
        data = {**data, "rows": [r for r in data["rows"] if r["study_id"] in keep],
                "paths": [p for p in data["paths"] if p["study_id"] in keep]}
    rows = data["rows"]
    if not rows:
        st.info(t("stt_empty"))
        return
    st.caption(t("stt_intro", n=len(rows)))
    old = sum(1 for p in data["papers"] if stt.is_analyzed(p) and not p.get("research_focus"))
    if old:
        st.caption(t("stt_old_prompt", n=old))
    studies, paths = stt.frames(data, lab)
    c1, c2, c3, c4, c5 = st.columns([0.26, 0.2, 0.18, 0.18, 0.18], vertical_alignment="bottom")
    by_theme = c1.toggle(t("stt_group_theme"), key="stt_by_theme", help=t("stt_group_theme_help"))
    if c2.button(f"🤖 {t('thm_suggest')}", key="thm_suggest", width="stretch", help=t("thm_suggest_help"),
                 disabled=len(rows) < 4):
        _ask_themes(rows)
    with c3:
        _theme_editor(rows)
    c4.download_button(f"⬇ {t('stt_xlsx')}", stt.to_xlsx(data, lab), file_name="study_table.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key="stt_xlsx", width="stretch")
    c5.download_button(f"⬇ {t('stt_bib')}", stt.to_bib(data).encode("utf-8"), file_name="study_table.bib",
                       mime="application/x-bibtex", key="stt_bib", width="stretch")
    if st.session_state.get("thm_error"):
        st.error(st.session_state.pop("thm_error"))
    if st.session_state.get("thm_msg"):
        st.success(st.session_state.pop("thm_msg"))
    _proposal_box()
    config = {lab["study_id"]: st.column_config.TextColumn(pinned=True),
              lab["citation_and_journal"]: st.column_config.TextColumn(pinned=True, width="medium")}
    if by_theme:
        _grouped(rows, data["papers"])
        return
    event = st.dataframe(studies, hide_index=True, width="stretch", column_config=config, key="stt_table",
                         on_select="rerun", selection_mode="single-row")
    st.caption(t("stt_select_hint"))
    picked = list(getattr(getattr(event, "selection", None), "rows", None) or [])
    if picked and picked[0] < len(rows):
        _paths(data, rows[picked[0]]["study_id"])
