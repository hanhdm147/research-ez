"""Screen 2 view "Roles & aliases" (FB-12, redesign step 6).

One row per construct of the library: the role the three-tier [M->O] rule gives it (core/roles.py),
an editable role (the user's choice wins everywhere: study table, TCCM), the number of papers, and
a ≈ badge when the construct has a known cross-theory alias (EE ≈ PEOU, PE ≈ PU, ...). Aliases are
never merged: the badge only tells the researcher, who keeps the know-why decision.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.v2.common import t

CHOICES = ("auto", "antecedent", "mediator", "moderator", "outcome", "mediator_outcome", "trait")


def _rows():
    import core.db as db
    from core.evidence import load_tests
    from core.roles import library_roles
    tests, _ = load_tests()
    return library_roles(tests, db.role_overrides())


def _alias(r: dict) -> str:
    if not r["alias"]:
        return ""
    text = t("rl_alias_badge", partner=r["alias_partner_name"] or r["alias"])
    return text + (" · " + t("rl_alias_in_lib") if r["alias_in_library"] else "")


def render() -> None:
    import core.db as db
    rows = _rows()
    if not rows:
        st.info(t("rl_none"))
        return
    st.caption(t("rl_intro"))
    links = [r for r in rows if r["alias_in_library"]]
    if links:
        pairs = sorted({tuple(sorted((r["name"], r["alias_partner_name"]))) for r in links})
        st.warning(t("rl_alias_warning", pairs="; ".join(f"{a} ≈ {b}" for a, b in pairs)))
    label = {c: t("rl_r_" + c) for c in CHOICES}
    back = {v: k for k, v in label.items()}
    df = pd.DataFrame([{"name": r["name"], "auto": label[r["auto"]], "role": label[r["user"] or "auto"],
                        "papers": r["n_papers"], "alias": _alias(r)} for r in rows])
    edited = st.data_editor(
        df, hide_index=True, width="stretch", key="rl_editor", disabled=["name", "auto", "papers", "alias"],
        column_config={
            "name": st.column_config.TextColumn(t("rl_col_name"), pinned=True),
            "auto": st.column_config.TextColumn(t("rl_col_auto"), help=t("rl_col_auto_help")),
            "role": st.column_config.SelectboxColumn(t("rl_col_role"), options=[label[c] for c in CHOICES],
                                                     required=True, help=t("rl_col_role_help")),
            "papers": st.column_config.NumberColumn(t("rl_col_papers")),
            "alias": st.column_config.TextColumn(t("rl_col_alias"), help=t("rl_col_alias_help")),
        })
    changes = [(r["name"], back.get(new, "auto")) for r, new in zip(rows, edited["role"].tolist())
               if back.get(new, "auto") != (r["user"] or "auto")]
    if st.button(t("rl_save", n=len(changes)), key="rl_save", type="primary", disabled=not changes):
        for name, role in changes:
            db.set_role_override(name, None if role == "auto" else role)
        st.session_state["rl_msg"] = len(changes)
        st.session_state.pop("rl_editor", None)
        st.rerun()
    n = st.session_state.pop("rl_msg", None)
    if n:
        st.success(t("rl_saved", n=n))
    st.caption(t("rl_mo_caveat"))
