"""Screen 2 - Verify: review relationships next to their evidence, then normalize constructs.

Segmented control: 1 Review relationships | 2 Normalize constructs.
Review (split view, as in the wireframe): paper picker with previous / next; left the list of
relationships of that paper (filter pills); right the evidence card of the selected row:
original quote with X / Y / M marked, page, role, sign, verify status, "View PDF page"
(dialog), and "Approve & next" / "Not approved & next". Ticks are saved at once with
core.db.update_relationships; "Approve all verified" uses core.db.approve_verified.
Editing a cell (variable name, sign, page, quote) stays in the classic review table.
Normalize (split view): constructs with their raw variables; confirm or reopen a construct's
variables (core.db.save_variables). AI grouping and renaming stay in the classic view.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

import pandas as pd
import streamlit as st

import core.db as db
from ui.model_view import render_model
from ui.v2.common import empty_state, go, open_classic, page_header, t, verify_badge
from ui.v2.components import FORM_SIGN, SIGN_ICON, view_pdf_button
from ui.v2.progress import paper_rows, verify_key

VIEWS = ("review", "normalize")
FILTERS = ("open", "unverified")
TRUSTED = ("VERIFIED", "PAGE_FIXED")
MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|~$])")
SIGN_KEY = {"+": "pos", "-": "neg", "0": "ns", "~": "nl"}


def mark_terms(quote: str, terms) -> str:
    """Markdown of the quote with each term (X, Y, M names) in bold; other markdown escaped."""
    text = MD_SPECIAL.sub(r"\\\1", quote or "")
    for term in sorted({x.strip() for x in terms if x and len(x.strip()) >= 3}, key=len, reverse=True):
        pat = re.compile(re.escape(MD_SPECIAL.sub(r"\\\1", term)), re.IGNORECASE)
        text = pat.sub(lambda m: f"**{m.group(0)}**", text)
    return text


# ------------------------------------------------------------------ review
def _decide(rel_id: int, approved: int, order) -> None:
    """Save the decision and move to the next row that is not approved yet."""
    db.update_relationships({rel_id: {"approved": approved}})
    rels = {r["id"]: r for r in db.list_relationships(st.session_state.get("v2_review_paper"))}
    ids = [i for i in order if i in rels]
    pos = ids.index(rel_id) if rel_id in ids else -1
    nxt = next((i for i in ids[pos + 1:] + ids[:pos + 1] if not rels[i].get("approved") and i != rel_id), None)
    st.session_state["rv_sel"] = nxt if nxt is not None else rel_id


def _approve_all(citekey: str) -> None:
    st.session_state["v2_approved_n"] = db.approve_verified(citekey)
    st.session_state.pop("rv_sel", None)   # the card jumps to the first row still open


def _step_paper(keys, delta: int) -> None:
    cur = st.session_state.get("v2_review_paper")
    i = keys.index(cur) if cur in keys else 0
    st.session_state["v2_review_paper"] = keys[(i + delta) % len(keys)]
    st.session_state.pop("rv_sel", None)


def _pick(rel_id: int) -> None:
    st.session_state["rv_sel"] = rel_id


def _row_label(r) -> str:
    sign = SIGN_ICON.get(FORM_SIGN.get(r.get("functional_form") or "", ""), "•")
    mark = "✅" if r.get("approved") else ("⚠️" if verify_key(r.get("verify_status")) not in TRUSTED else "○")
    return f"{mark} #{r.get('row_no')} {sign} {r.get('iv') or '?'} → {r.get('dv') or '?'}"


def _view_review(rows) -> None:
    with_rels = [r for r in rows if r["n_rels"]]
    if not with_rels:
        empty_state("🧪", "ex_no_rels_title", "ex_no_rels_body",
                    [("ex_btn_go_library", lambda: go("library"), "ex_norels_lib")])
        return
    keys = [r["citekey"] for r in with_rels]
    info = {r["citekey"]: r for r in with_rels}
    if st.session_state.get("v2_review_paper") not in keys:
        st.session_state["v2_review_paper"] = next((r["citekey"] for r in with_rels if r["stage"] == "to_review"),
                                                   keys[0])
    c1, c2, c3, c4 = st.columns([0.5, 0.11, 0.11, 0.28], vertical_alignment="bottom")
    # label without words: a selectbox keeps its value by label, so it must not change with the language
    ck = c1.selectbox(t("rv_paper"), keys, key="v2_review_paper",
                      format_func=lambda k: f"{k} · ✅ {info[k]['n_approved']}/{info[k]['n_rels']}")
    c2.button("←", key="rv_prev", on_click=_step_paper, args=(keys, -1), help=t("rv_prev"), width="stretch")
    c3.button("→", key="rv_next", on_click=_step_paper, args=(keys, 1), help=t("rv_next"), width="stretch")
    rels = db.list_relationships(ck)
    n_can = sum(1 for r in rels if not r.get("approved") and verify_key(r.get("verify_status")) in TRUSTED)
    c4.button(f"✅ {t('rv_approve_all', n=n_can)}", key="rv_approve_all", on_click=_approve_all, args=(ck,),
              disabled=n_can == 0, width="stretch", help=t("rv_approve_all_help"))
    if "v2_approved_n" in st.session_state:
        st.toast(t("rv_approved_toast", n=st.session_state.pop("v2_approved_n")))
    # the paper's research model first, then the X -> Y rows under it (same drawing as the classic view)
    render_model(rels, {"header": t("rv_model_header"), "only_ok": t("rv_model_only_ok"),
                        "legend": t("rv_model_legend"), "empty": t("rv_model_empty")}, key="rv_model")

    left, right = st.columns([0.48, 0.52])
    with left:
        flt = st.pills(t("rv_filter"), FILTERS, selection_mode="multi", key="rv_filter_pills",
                       format_func=lambda f: t("rv_filter_" + f)) or []
        shown = [r for r in rels
                 if ("open" not in flt or not r.get("approved"))
                 and ("unverified" not in flt or verify_key(r.get("verify_status")) not in TRUSTED)]
        st.caption(t("rv_count", shown=len(shown), n=len(rels), appr=sum(1 for r in rels if r.get("approved"))))
        if not shown:
            st.info(t("rv_none_in_filter"))
            return
        ids = [r["id"] for r in shown]
        if st.session_state.get("rv_sel") not in ids:
            st.session_state["rv_sel"] = next((r["id"] for r in shown if not r.get("approved")), ids[0])
        with st.container(height=520, key="rv_list"):
            for r in shown:
                with st.container(key=f"rvl_{r['id']}"):
                    st.button(_row_label(r), key=f"rv_pick_{r['id']}", width="stretch", on_click=_pick,
                              args=(r["id"],),
                              type="primary" if r["id"] == st.session_state["rv_sel"] else "tertiary")
    with right:
        _card(next(r for r in shown if r["id"] == st.session_state["rv_sel"]), ids)
    st.caption(t("rv_edit_where"))
    if st.button(f"✏️ {t('rv_btn_edit_classic')}", key="rv_edit_classic"):
        open_classic("review")


def _card(r, order) -> None:
    status = verify_key(r.get("verify_status"))
    role = r.get("structural_role") or ""
    sign = FORM_SIGN.get(r.get("functional_form") or "", "")
    with st.container(border=True, key="rv_card"):
        h1, h2 = st.columns([0.62, 0.38], vertical_alignment="center")
        main = r.get("is_main_or_robustness") or "main"
        h1.markdown(f"**{r['citekey']}** · {t('ev_page_short', page=r.get('page') or '?')} · "
                    f"{t('main_' + main) if main in ('main', 'robustness') else main}")
        with h2:
            view_pdf_button(r["citekey"], r.get("page"), r.get("quote") or "", f"rv_pdf_{r['id']}",
                            r.get("verify_status"), r.get("verified_page"))
        st.markdown(f"#### {r.get('iv') or '?'} → {r.get('dv') or '?'}")
        with st.container(border=True, key="rv_quote"):
            st.caption(t("ev_original_label"))
            st.markdown(mark_terms(r.get("quote") or "", [r.get("iv"), r.get("dv"), r.get("mediator")])
                        or t("ev_no_quote"))
        facts = [verify_badge(status)]
        if sign:
            facts.append(f"{SIGN_ICON[sign]} {t('sign_' + SIGN_KEY[sign])}")
        if role in ("direct", "mediation", "moderation"):
            facts.append(f":blue-badge[{t('role_' + role)}]")
        st.markdown(" ".join(facts))
        if r.get("mediator"):
            st.markdown(t("rv_via", m=r["mediator"]))
        if r.get("moderator"):
            st.markdown(t("rv_mod", m=r["moderator"]))
        if r.get("iv_measure") or r.get("dv_measure"):
            st.caption(t("rv_measures", x=r.get("iv_measure") or "—", y=r.get("dv_measure") or "—"))
        b1, b2 = st.columns(2)
        b1.button(f"✔ {t('rv_btn_approve_next')}", key="rv_yes", type="primary", width="stretch",
                  on_click=_decide, args=(r["id"], 1, order))
        b2.button(f"✖ {t('rv_btn_reject_next')}", key="rv_no", width="stretch",
                  on_click=_decide, args=(r["id"], 0, order), help=t("rv_btn_reject_help"))
        st.caption(t("rv_state_approved") if r.get("approved") else t("rv_state_open"))


# ------------------------------------------------------------------ normalize
def _set_status(var_keys, status: str) -> None:
    variables = db.list_variables()
    db.save_variables([{"var_key": k, "status": status} for k in var_keys
                       if k in variables and (status != "confirmed" or (variables[k].get("construct") or "").strip())])


def _pick_construct(name: str) -> None:
    st.session_state["nm_sel"] = name


def _view_normalize() -> None:
    variables = db.list_variables()
    if not variables:
        empty_state("🔀", "nm_empty_title", "nm_empty_body",
                    [("nm_btn_classic", lambda: open_classic("normalize"), "nm_empty_classic")])
        return
    groups = defaultdict(list)
    for k, v in variables.items():
        groups[(v.get("construct") or "").strip() or "—"].append((k, v))
    names = sorted(groups, key=lambda g: (-len(groups[g]), g))
    open_n = {g: sum(1 for _, v in groups[g] if v.get("status") != "confirmed") for g in names}
    by = Counter((v.get("status") or "suggested") for v in variables.values())
    st.caption(t("nm_summary", vars=len(variables), conf=by.get("confirmed", 0), constructs=len(names)))

    left, right = st.columns([1, 1.3])
    with left:
        flt = st.pills(t("nm_filter"), ("open", "done"), key="nm_filter", format_func=lambda f: t("nm_filter_" + f))
        shown = [g for g in names if not flt or (flt == "open" and open_n[g]) or (flt == "done" and not open_n[g])]
        if not shown:
            st.info(t("nm_none_in_filter"))
            return
        if st.session_state.get("nm_sel") not in shown:
            st.session_state["nm_sel"] = shown[0]
        with st.container(height=480, key="nm_list"):
            for i, g in enumerate(shown):
                mark = "⚠️" if open_n[g] else "✅"
                with st.container(key=f"rvl_nm_{i}"):
                    st.button(f"{mark} {g} · {len(groups[g])}", key=f"nm_pick_{i}", width="stretch",
                              on_click=_pick_construct, args=(g,),
                              type="primary" if g == st.session_state["nm_sel"] else "tertiary")
    with right, st.container(border=True, key="nm_card"):
        g = st.session_state["nm_sel"]
        members = groups[g]
        st.markdown(f"#### {g}")
        df = pd.DataFrame([{t("col_variable"): v.get("raw_name"), t("col_measure"): v.get("measure") or "",
                            t("col_status"): t("vst_confirmed" if v.get("status") == "confirmed" else "vst_suggested")}
                           for _, v in members])
        st.dataframe(df, hide_index=True, width="stretch", key="nm_members")
        keys = [k for k, _ in members]
        b1, b2 = st.columns(2)
        b1.button(f"✔ {t('nm_btn_confirm')}", key="nm_confirm", type="primary", width="stretch",
                  on_click=_set_status, args=(keys, "confirmed"), disabled=g == "—" or not open_n[g])
        b2.button(t("nm_btn_reopen"), key="nm_reopen", width="stretch", on_click=_set_status,
                  args=(keys, "suggested"), disabled=open_n[g] == len(members))
        if g == "—":
            st.warning(t("nm_no_construct"))
        st.caption(t("nm_classic_where"))
        if st.button(f"🔀 {t('nm_btn_classic')}", key="nm_classic"):
            open_classic("normalize")


def render() -> None:
    page_header("🔬", "nav_extract", "ex_caption", step=2)
    rows = paper_rows(db.list_papers(), db.list_relationships())
    if not any(r["n_rels"] for r in rows) and not db.list_variables():
        empty_state("🧪", "ex_no_rels_title", "ex_no_rels_body",
                    [("ex_btn_go_library", lambda: go("library"), "ex_empty_lib")])
        return
    if st.session_state.get("v2_extract_view") not in VIEWS:
        st.session_state["v2_extract_view"] = "review"
    view = st.segmented_control(t("ex_view"), VIEWS, key="v2_extract_view", label_visibility="collapsed",
                                format_func=lambda v: t("ex_view_" + v)) or "review"
    if view == "review":
        _view_review(rows)
    else:
        _view_normalize()
