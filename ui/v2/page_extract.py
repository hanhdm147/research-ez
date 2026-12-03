"""Review view of the new interface (used by page_review.py).

view_review (split view, as in the wireframe): paper picker with previous / next; the paper's
research model; left the list of relationships of that paper (filter pills); right the evidence
card of the selected row: original quote with X / Y / M marked, page, role, sign, verify status,
"View PDF page" (dialog), and "Approve & next" / "Not approved & next". Ticks are saved at once
with core.db.update_relationships; "Approve all verified" uses core.db.approve_verified.
Editing a cell (variable name, sign, page, quote) is the "Full table" view of the Review screen.
Mediation and moderation rows are NOTES (Hân, FB-07): they are not in the list and need no review
of their own. A note is shown on the card of its direct row (same hypothesis target, or same X and
Y) and follows that row's decision; notes without a direct row are listed under the list with one
"approve these notes" button. They stay structured rows in the database (the model drawing, the
moderator gap and the research-model builder read them); the Map counts direct rows only.
(The Normalize screen has its own module: page_normalize.py.)
"""

from __future__ import annotations

import re

import streamlit as st

import core.db as db
from core.model_diagram import short_name
from ui.model_view import render_model
from ui.v2.common import empty_state, go, open_tool, t, verify_badge
from ui.v2.components import FORM_SIGN, SIGN_ICON, view_pdf_button
from core.flags import row_flags
from ui.v2.progress import verify_key

FILTERS = ("flagged", "open", "unverified")
TRUSTED = ("VERIFIED", "PAGE_FIXED")
MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|~$])")
SIGN_KEY = {"+": "pos", "-": "neg", "0": "ns", "~": "nl"}
NOTE_ROLES = ("mediation", "moderation")


def is_note(r) -> bool:
    return (r.get("structural_role") or "direct") in NOTE_ROLES


def _hyp(r) -> str:
    h = (r.get("hypothesis_id") or "").strip()
    return "" if h.upper() in ("NA", "N/A", "NONE") else h


def _same(a, b) -> bool:
    return " ".join(str(a or "").lower().split()) == " ".join(str(b or "").lower().split())


def notes_of(r, rels) -> list:
    """Mediation / moderation rows that belong to the direct row r: a moderation that names r's
    hypothesis as its target, or any note with the same X and Y."""
    if is_note(r):
        return []
    h = _hyp(r)
    return [n for n in rels if is_note(n) and (
        (h and (n.get("target_hypothesis") or "").strip() == h)
        or (_same(n.get("iv"), r.get("iv")) and _same(n.get("dv"), r.get("dv"))))]


def loose_notes(rels) -> list:
    """Notes that belong to no direct row of the paper."""
    attached = {n["id"] for r in rels for n in notes_of(r, rels)}
    return [n for n in rels if is_note(n) and n["id"] not in attached]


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
    """Save the decision (the row and its notes) and move to the next row that is not approved yet."""
    db.update_relationships({i: {"approved": approved} for i in (rel_id, *note_ids)})
    rels = {r["id"]: r for r in db.list_relationships(st.session_state.get("v2_review_paper"))}
    ids = [i for i in order if i in rels]
    pos = ids.index(rel_id) if rel_id in ids else -1
    nxt = next((i for i in ids[pos + 1:] + ids[:pos + 1] if not rels[i].get("approved") and i != rel_id), None)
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


def _row_label(r) -> str:
    sign = SIGN_ICON.get(FORM_SIGN.get(r.get("functional_form") or "", ""), "•")
    mark = "✅" if r.get("approved") else ("⚠️" if verify_key(r.get("verify_status")) not in TRUSTED else "○")
    hyp = (r.get("hypothesis_id") or "").strip()
    hyp = "" if hyp.upper() in ("", "NA", "N/A", "NONE") else f"{hyp} · "
    return f"{mark} #{r.get('row_no')} {sign} {hyp}{rel_title(r)}"


def view_review(rows) -> None:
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
                        "legend": t("rv_model_legend"), "empty": t("rv_model_empty"),
                        "compact": t("rv_model_compact"), "compact_help": t("rv_model_compact_help"),
                        "indirect": t("rv_model_indirect"), "moderation": t("rv_model_moderation"),
                        "mod_line": t("rv_model_mod_line")}, key="rv_model")

    left, right = st.columns([0.48, 0.52])
    with left:
        if "rv_filter_pills" not in st.session_state:
            st.session_state["rv_filter_pills"] = ["flagged"]   # FB-11: exception-only review by default
        flt = st.pills(t("rv_filter"), FILTERS, selection_mode="multi", key="rv_filter_pills",
                       format_func=lambda f: t("rv_filter_" + f)) or []
        main_rows = [r for r in rels if not is_note(r)]
        if "flagged" in flt:
            st.caption(t("rv_flag_intro", auto=sum(1 for r in main_rows if not row_flags(r))))
        shown = [r for r in main_rows
                 if ("flagged" not in flt or row_flags(r))
                 and ("open" not in flt or not r.get("approved"))
                 and ("unverified" not in flt or verify_key(r.get("verify_status")) not in TRUSTED)]
        st.caption(t("rv_count", shown=len(shown), n=len(main_rows),
                     appr=sum(1 for r in main_rows if r.get("approved"))))
        n_notes = len(rels) - len(main_rows)
        if n_notes:
            st.caption(t("rv_notes_count", n=n_notes))
        loose = loose_notes(rels)
        if loose:
            with st.expander(t("rv_notes_loose", n=len(loose)), key="rv_loose"):
                st.caption(t("rv_notes_loose_help"))
                for n in loose:
                    st.markdown(f"- {_row_label(n)}")
                open_ids = [n["id"] for n in loose if not n.get("approved")]
                st.button(t("rv_notes_approve", n=len(open_ids)), key="rv_notes_approve", disabled=not open_ids,
                          on_click=_approve_notes, args=(open_ids,))
        if not shown:
            st.info(t("rv_flag_none") if flt == ["flagged"] else t("rv_none_in_filter"))
            return
        ids = [r["id"] for r in shown]
        if st.session_state.get("rv_sel") not in ids:
            st.session_state["rv_sel"] = next((r["id"] for r in shown if not r.get("approved")), ids[0])
        with st.container(height=520, key="rv_list"):
            for r in shown:
                with st.container(key=f"rvl_{r['id']}"):
                    n_notes = len(notes_of(r, rels))
                    st.button(_row_label(r) + (f" · 📝{n_notes}" if n_notes else ""), key=f"rv_pick_{r['id']}",
                              width="stretch", on_click=_pick,
                              args=(r["id"],),
                              type="primary" if r["id"] == st.session_state["rv_sel"] else "tertiary")
    with right:
        _card(next(r for r in shown if r["id"] == st.session_state["rv_sel"]), ids, rels)
    st.caption(t("rv_edit_where"))
    if st.button(f"✏️ {t('rv_btn_edit_classic')}", key="rv_edit_classic", help=t("tip_edit_table")):
        open_tool("review")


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
        if role in ("direct", "mediation", "moderation"):
            facts.append(f":blue-badge[{t('role_' + role)}]")
        if (r.get("target_hypothesis") or "").strip():
            facts.append(f":violet-badge[{t('rv_target', h=r['target_hypothesis'].strip())}]")
        if r.get("quote_type") == "omnibus_summary":
            facts.append(f":orange-badge[⚠️ {t('rv_omnibus')}]")
        st.markdown(" ".join(facts))
        flags = row_flags(r)
        if flags:
            st.markdown(t("rv_flags_label") + " " + " ".join(f":red-badge[{t('flag_' + f)}]" for f in flags))
        if r.get("effect_size"):
            st.caption(f"📊 {r['effect_size']}")
        if r.get("group_note"):
            st.caption(f"👥 {r['group_note']}")
        if r.get("quote_type") == "omnibus_summary":
            st.caption(t("rv_omnibus_help"))
        if (r.get("table_ref") or "").strip():
            st.caption(t("rv_table_ref", ref=r["table_ref"].strip()))
        if r.get("mediator"):
            st.markdown(t("rv_via", m=r["mediator"]))
        if r.get("moderator"):
            st.markdown(t("rv_mod", m=r["moderator"]))
        if r.get("iv_measure") or r.get("dv_measure"):
            st.caption(t("rv_measures", x=r.get("iv_measure") or "—", y=r.get("dv_measure") or "—"))
        notes = notes_of(r, list(rels))
        if notes:
            with st.expander(f"📝 {len(notes)}", key="rv_notes"):
                st.caption(t("rv_notes_header", n=len(notes)))
                for n in notes:
                    st.markdown(f"- {_row_label(n)}")
        note_ids = tuple(n["id"] for n in notes)
        b1, b2 = st.columns(2)
        b1.button(f"✔ {t('rv_btn_approve_next')}", key="rv_yes", type="primary", width="stretch",
                  on_click=_decide, args=(r["id"], 1, order, note_ids), help=t("tip_approve_next"))
        b2.button(f"✖ {t('rv_btn_reject_next')}", key="rv_no", width="stretch",
                  on_click=_decide, args=(r["id"], 0, order, note_ids), help=t("rv_btn_reject_help"))
        st.caption(t("rv_state_approved") if r.get("approved") else t("rv_state_open"))


# ------------------------------------------------------------------ normalize
