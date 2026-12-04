"""Review view of the new interface (Screen 2 > rows; used by page_fix.py and page_review.py).

view_review(rows, mode) - FB-57 (2026-12-04): one view bar on page_fix picks the mode
  check  only what needs a decision (core/flags.review_items: flagged rows, or direct rows with a
         flagged note); the paper picker lists only papers that have such rows
  spot   5 random rows the rule approved (review_source = 'auto'), across papers
  all    every direct row of one paper (+ loose notes), with "Approve all verified"
One filter row (paper picker + previous / next), the research model collapsed by default, the list
on the left and the evidence card on the right: quote with X / Y / M marked, badges (verify status,
sign, role, W / M as compact badges, 🤖 auto-approved), flags, an inline edit form (X, Y, sign,
role, mediator, moderator, page) and "Approve & next" / "Not approved & next".
Mediation and moderation rows are NOTES of a direct row (Hân, FB-07, helpers in core/flags.py):
they follow that row's decision; notes of no direct row are listed as rows of their own.
(The Normalize screen has its own module: page_normalize.py.)
"""

from __future__ import annotations

import re

import streamlit as st

import core.db as db
from core.model_diagram import short_name
from ui.model_view import render_model
from ui.v2.common import empty_state, go, t, verify_badge
from ui.v2.components import FORM_SIGN, SIGN_ICON, view_pdf_button
from core.flags import is_note, loose_notes, notes_of, review_items, row_flags, spot_check  # noqa: F401
from ui.v2.progress import verify_key

TRUSTED = ("VERIFIED", "PAGE_FIXED")
MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|~$])")
SIGN_KEY = {"+": "pos", "-": "neg", "0": "ns", "~": "nl"}
MODES = ("check", "spot", "all")          # FB-57: the row views of Screen 2 (one view bar on page_fix)
FORMS = ("linear_positive", "linear_negative", "not_significant", "nonlinear")
ROLES = ("direct", "mediation", "moderation")


def mark_terms(quote: str, terms) -> str:
    """Markdown of the quote with each term (X, Y, M names) in bold; other markdown escaped."""
    text = MD_SPECIAL.sub(r"\\\1", quote or "")
    for term in sorted({x.strip() for x in terms if x and len(x.strip()) >= 3}, key=len, reverse=True):
        pat = re.compile(re.escape(MD_SPECIAL.sub(r"\\\1", term)), re.IGNORECASE)
        text = pat.sub(lambda m: f"**{m.group(0)}**", text)
    return text


STAT_RE = re.compile(r"(?<![\w])((?:β|beta|b|γ|r|t|z|F|χ2|χ²)\s*(?:\([\d,\s]*\))?\s*\\?[=<>≤≥]\s*[−-]?\s*\d*\.?\d+\**"
                     r"|p\s*\\?[=<>≤≥]\s*0?\.\d+|\bn\.?s\.?(?![\w])|\bnot significant\b)", re.IGNORECASE)


def highlight_quote(quote: str, iv=None, dv=None, mediator=None) -> str:
    """FB-39: the review quote with IV (blue), DV (green), mediator (violet) and statistics such as
    β = .21, p < .001, ns (orange). Built on mark_terms, so markdown in the quote stays escaped."""
    text = mark_terms(quote, [iv, dv, mediator])
    for term, color in ((iv, "blue"), (dv, "green"), (mediator, "violet")):
        if term and len(term.strip()) >= 3:
            pat = re.compile(r"\*\*(" + re.escape(MD_SPECIAL.sub(r"\\1", term.strip())) + r")\*\*", re.IGNORECASE)
            text = pat.sub(lambda m, c=color: f":{c}[**{m.group(1)}**]", text)
    return STAT_RE.sub(lambda m: f":orange[**{m.group(0)}**]", text)


# ------------------------------------------------------------------ review
def _decide(rel_id: int, approved: int, order, note_ids=()) -> None:
    """Save the decision (the row and its notes) and move to the next row that still waits."""
    db.update_relationships({i: {"approved": approved} for i in (rel_id, *note_ids)})
    rels = {r["id"]: r for r in db.list_relationships()}
    ids = [i for i in order if i in rels]
    pos = ids.index(rel_id) if rel_id in ids else -1
    nxt = next((i for i in ids[pos + 1:] + ids[:pos + 1]
                if not rels[i].get("approved") and rels[i].get("review_source") != "user" and i != rel_id), None)
    st.session_state["rv_sel"] = nxt if nxt is not None else rel_id


def _approve_notes(note_ids) -> None:
    db.update_relationships({i: {"approved": 1} for i in note_ids})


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


def _new_sample() -> None:
    st.session_state["rv_spot_seed"] = st.session_state.get("rv_spot_seed", 0) + 1
    st.session_state.pop("rv_sel", None)


def rel_title(r) -> str:
    """'X → Y', 'X → [M] → Y' for a mediation row, 'X → Y · moderated by W' for a moderation row,
    so an indirect or interaction test never reads like a direct one (FB-01, FB-05)."""
    iv, dv = r.get("iv") or "?", r.get("dv") or "?"
    role = r.get("structural_role") or "direct"
    if role == "mediation" and r.get("mediator"):
        return f"{iv} → [{short_name(r['mediator'])}] → {dv}"
    if role == "moderation" and r.get("moderator"):
        return f"{iv} → {dv} · {t('rv_moderated_by', w=short_name(r['moderator']))}"
    return f"{iv} → {dv}"


def _mark(r) -> str:
    """✅ approved by you · 🤖 approved by the rule (FB-57) · ✖ rejected · ⚠️ needs a check · ○ open."""
    if r.get("approved"):
        return "🤖" if r.get("review_source") == "auto" else "✅"
    if r.get("review_source") == "user":
        return "✖"
    return "⚠️" if row_flags(r) else "○"


def _row_label(r, with_paper: bool = False) -> str:
    sign = SIGN_ICON.get(FORM_SIGN.get(r.get("functional_form") or "", ""), "•")
    hyp = (r.get("hypothesis_id") or "").strip()
    hyp = "" if hyp.upper() in ("", "NA", "N/A", "NONE") else f"{hyp} · "
    paper = f"{r.get('citekey')} · " if with_paper else ""
    return f"{_mark(r)} {paper}#{r.get('row_no')} {sign} {hyp}{rel_title(r)}"


def _paper_bar(papers, info, all_rels) -> str:
    """The filter row: one paper picker with previous / next. Returns the chosen citekey."""
    keys = [p["citekey"] for p in papers]
    if st.session_state.get("v2_review_paper") not in keys:
        st.session_state["v2_review_paper"] = keys[0]
    c1, c2, c3 = st.columns([0.76, 0.12, 0.12], vertical_alignment="bottom")
    # label without words: a selectbox keeps its value by label, so it must not change with the language
    c1.selectbox(t("rv_paper"), keys, key="v2_review_paper",
                 format_func=lambda k: t("rv_paper_line", ck=k, check=info[k]["n_check"],
                                         appr=info[k]["n_approved"], n=info[k]["n_rels"]))
    c2.button("←", key="rv_prev", on_click=_step_paper, args=(keys, -1), help=t("rv_prev"), width="stretch")
    c3.button("→", key="rv_next", on_click=_step_paper, args=(keys, 1), help=t("rv_next"), width="stretch")
    return st.session_state["v2_review_paper"]


def _model(rels) -> None:
    """The paper's research model, collapsed by default (FB-57: the card comes first)."""
    with st.expander(t("rv_model_expander"), expanded=False, key="rv_model_exp"):
        render_model(rels, {"header": t("rv_model_header"), "only_ok": t("rv_model_only_ok"),
                            "legend": t("rv_model_legend"), "empty": t("rv_model_empty"),
                            "compact": t("rv_model_compact"), "compact_help": t("rv_model_compact_help"),
                            "indirect": t("rv_model_indirect"), "moderation": t("rv_model_moderation"),
                            "mod_line": t("rv_model_mod_line")}, key="rv_model")


def view_review(rows, mode: str = "check") -> None:
    """mode: check = only what needs a decision (FB-57) · spot = 5 random rows the rule approved ·
    all = every direct row of one paper."""
    with_rels = [r for r in rows if r["n_rels"]]
    if not with_rels:
        empty_state("🧪", "ex_no_rels_title", "ex_no_rels_body",
                    [("ex_btn_go_library", lambda: go("library"), "ex_norels_lib")])
        return
    info = {r["citekey"]: r for r in with_rels}
    all_rels = db.list_relationships()
    if "v2_approved_n" in st.session_state:
        st.toast(t("rv_approved_toast", n=st.session_state.pop("v2_approved_n")))

    rels = all_rels
    if mode == "spot":
        shown = spot_check(all_rels, seed=st.session_state.get("rv_spot_seed", 0))
        c1, c2 = st.columns([0.75, 0.25], vertical_alignment="center")
        c1.caption(t("rv_spot_intro", n=len(shown), auto=sum(1 for r in all_rels if r.get("review_source") == "auto")))
        c2.button(f"🎲 {t('rv_spot_new')}", key="rv_spot_new", on_click=_new_sample, width="stretch")
        if not shown:
            st.info(t("rv_spot_none"))
            return
    else:
        papers = [r for r in with_rels if r["n_check"]] if mode == "check" else with_rels
        if not papers:
            st.success(t("rv_check_none"))
            return
        ck = _paper_bar(papers, info, all_rels)
        rels = [r for r in all_rels if r["citekey"] == ck]
        if mode == "check":
            shown = review_items(rels)
            st.caption(t("rv_flag_intro2", n=len(shown)))
        else:
            shown = [r for r in rels if not is_note(r)] + loose_notes(rels)
            n_can = sum(1 for r in rels if not r.get("approved") and verify_key(r.get("verify_status")) in TRUSTED)
            c1, c2 = st.columns([0.7, 0.3], vertical_alignment="center")
            c1.caption(t("rv_count", shown=len(shown), n=len(shown), appr=sum(1 for r in shown if r.get("approved"))))
            c2.button(f"✅ {t('rv_approve_all', n=n_can)}", key="rv_approve_all", on_click=_approve_all,
                      args=(ck,), disabled=n_can == 0, width="stretch", help=t("rv_approve_all_help"))
        _model(rels)
        if not shown:
            st.info(t("rv_flag_none"))
            return

    ids = [r["id"] for r in shown]
    if st.session_state.get("rv_sel") not in ids:     # the first row nobody decided on yet
        st.session_state["rv_sel"] = next((r["id"] for r in shown if not r.get("approved")
                                           and r.get("review_source") != "user"), ids[0])
    left, right = st.columns([0.42, 0.58])
    with left:
        with st.container(height=520, key="rv_list"):
            for r in shown:
                n_notes = len(notes_of(r, rels))
                st.button(_row_label(r, with_paper=mode == "spot") + (f" · 📝{n_notes}" if n_notes else ""),
                          key=f"rv_pick_{r['id']}", width="stretch", on_click=_pick, args=(r["id"],),
                          type="primary" if r["id"] == st.session_state["rv_sel"] else "tertiary")
    with right:
        _card(next(r for r in shown if r["id"] == st.session_state["rv_sel"]), ids, rels)


def _save_edit(rel_id: int) -> None:
    """FB-57 inline edit: X, Y, sign, role, mediator, moderator, page straight from the card."""
    p = f"rv_e_{rel_id}_"
    forms = {v: k for k, v in _form_labels().items()}
    roles = {v: k for k, v in _role_labels().items()}
    cols = {"iv": st.session_state.get(p + "iv"), "dv": st.session_state.get(p + "dv"),
            "functional_form": forms.get(st.session_state.get(p + "form")),
            "structural_role": roles.get(st.session_state.get(p + "role")),
            "mediator": st.session_state.get(p + "med") or None, "moderator": st.session_state.get(p + "mod") or None,
            "page": st.session_state.get(p + "page")}
    old = next((r for r in db.list_relationships() if r["id"] == rel_id), {})
    changes = {c: v for c, v in cols.items() if v != old.get(c) and not (v in (None, "") and old.get(c) in (None, ""))}
    if changes:
        res = db.update_relationships({rel_id: changes})
        st.session_state["rv_edit_msg"] = t("rv_edit_saved", n=len(changes), m=res["rechecked"])
    else:
        st.session_state["rv_edit_msg"] = t("rv_edit_nothing")


def _form_labels() -> dict:
    """Sign choices shown as text (the options ARE the labels, so the form needs no format_func)."""
    return {f: f"{SIGN_ICON[FORM_SIGN[f]]} {t('sign_' + SIGN_KEY[FORM_SIGN[f]])}" for f in FORMS}


def _role_labels() -> dict:
    return {x: t("role_" + x) for x in ROLES}


def _edit_form(r) -> None:
    p = f"rv_e_{r['id']}_"
    with st.expander(f"✏️ {t('rv_edit_inline')}", expanded=False, key=f"rv_edit_{r['id']}"):
        with st.form(key=f"rv_form_{r['id']}", border=False):
            c1, c2 = st.columns(2)
            c1.text_input(t("rv_e_x"), value=r.get("iv") or "", key=p + "iv")
            c2.text_input(t("rv_e_y"), value=r.get("dv") or "", key=p + "dv")
            c3, c4, c5 = st.columns([0.4, 0.35, 0.25])
            form = r.get("functional_form") if r.get("functional_form") in FORMS else FORMS[0]
            c3.selectbox(t("rv_e_sign"), list(_form_labels().values()), index=FORMS.index(form), key=p + "form")
            role = r.get("structural_role") if r.get("structural_role") in ROLES else ROLES[0]
            c4.selectbox(t("rv_e_role"), list(_role_labels().values()), index=ROLES.index(role), key=p + "role")
            c5.number_input(t("rv_e_page"), min_value=1, step=1, value=int(r.get("page") or 1), key=p + "page")
            c6, c7 = st.columns(2)
            c6.text_input(t("rv_e_med"), value=r.get("mediator") or "", key=p + "med")
            c7.text_input(t("rv_e_mod"), value=r.get("moderator") or "", key=p + "mod")
            st.form_submit_button(f"💾 {t('rv_e_save')}", on_click=_save_edit, args=(r["id"],))
    if "rv_edit_msg" in st.session_state:
        st.toast(st.session_state.pop("rv_edit_msg"))


def _card(r, order, rels=()) -> None:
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
        st.markdown(f"#### {rel_title(r)}")
        with st.container(border=True, key="rv_quote"):
            st.caption(t("ev_original_label"))
            st.markdown(highlight_quote(r.get("quote") or "", r.get("iv"), r.get("dv"), r.get("mediator"))
                        or t("ev_no_quote"))
        facts = [verify_badge(status)]
        if sign:
            facts.append(f"{SIGN_ICON[sign]} {t('sign_' + SIGN_KEY[sign])}")
        if role in ROLES:
            facts.append(f":blue-badge[{t('role_' + role)}]")
        if (r.get("target_hypothesis") or "").strip():
            facts.append(f":violet-badge[{t('rv_target', h=r['target_hypothesis'].strip())}]")
        if r.get("moderator"):     # FB-57: compact moderator badge instead of a line
            facts.append(f":orange-badge[W: {short_name(r['moderator'])}]")
        if r.get("mediator"):
            facts.append(f":violet-badge[M: {short_name(r['mediator'])}]")
        if r.get("approved") and r.get("review_source") == "auto":
            facts.append(f":gray-badge[🤖 {t('rv_auto_badge')}]")
        st.markdown(" ".join(facts))
        flags = row_flags(r)
        if flags:
            st.markdown(t("rv_flags_label") + " " + " ".join(f":red-badge[{t('flag_' + f)}]" for f in flags))
        extra = [f"📊 {r['effect_size']}" if r.get("effect_size") else "",
                 t("rv_table_ref", ref=r["table_ref"].strip()) if (r.get("table_ref") or "").strip() else "",
                 f"👥 {r['group_note']}" if r.get("group_note") else ""]
        if any(extra):
            st.caption(" · ".join(e for e in extra if e))
        if r.get("iv_measure") or r.get("dv_measure"):
            st.caption(t("rv_measures", x=r.get("iv_measure") or "—", y=r.get("dv_measure") or "—"))
        notes = notes_of(r, list(rels))
        if notes:
            with st.expander(f"📝 {len(notes)}", key="rv_notes"):
                st.caption(t("rv_notes_header", n=len(notes)))
                for n in notes:
                    st.markdown(f"- {_row_label(n)}" + (" · " + " ".join(
                        f":red-badge[{t('flag_' + f)}]" for f in row_flags(n)) if row_flags(n) else ""))
        _edit_form(r)
        note_ids = tuple(n["id"] for n in notes)
        b1, b2 = st.columns(2)
        b1.button(f"✔ {t('rv_btn_approve_next')}", key="rv_yes", type="primary", width="stretch",
                  on_click=_decide, args=(r["id"], 1, order, note_ids), help=t("tip_approve_next"))
        b2.button(f"✖ {t('rv_btn_reject_next')}", key="rv_no", width="stretch",
                  on_click=_decide, args=(r["id"], 0, order, note_ids), help=t("rv_btn_reject_help"))
        if r.get("approved"):
            st.caption(t("rv_state_auto") if r.get("review_source") == "auto" else t("rv_state_approved"))
        else:
            st.caption(t("rv_state_rejected") if r.get("review_source") == "user" else t("rv_state_open"))


# ------------------------------------------------------------------ normalize
