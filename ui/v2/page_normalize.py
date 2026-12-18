"""Screen 3 - Normalize: assign constructs | merge & dictionary | families | advanced table.

Top: "Quick explanation" popover, a 3-step progress checklist and the ⋯ menu (clean orphan data).
1 Assign (core/norm_review.py): "Suggest with AI" for the variables that have no suggestion yet;
  basket A = clear suggestions, confirmed in one click (table with ticks); basket B = one focus
  card at a time (measure, quotes popover, the polarity sentence with the variable and construct
  names, "Confirm & next"); confirmed variables can be reopened.
2 Merge & dictionary: side-by-side merge cards for constructs that may be synonyms (AI hint or
  close names): merge into A, merge into B (a dialog asks whether they point the same way; the
  moved variables are flipped if not), or keep apart (remembered in core/norm_store.py). The
  dictionary expander has rename, definitions and a manual merge.
3 Families (optional): one card per family, members in a multiselect, the direction of each
  member in a popover, confirm one card or all; the Map works without families.
4 Advanced table: the classic Normalize section of ui/classic_tools.py (embedded).
An AI job does not block the page (follow_norm_job is a fragment): only the AI buttons are
locked while it runs; reviewing cards, merging and the dictionary keep working.
"""

from __future__ import annotations

import hashlib
import os
from typing import Dict, List

import pandas as pd
import streamlit as st

import core.db as db
from core import cleanup, norm_review, norm_store
from ui.classic_embed import embed_classic
from ui.v2.common import go, page_header, section_title, t
from ui.v2.components import view_pdf_button
from ui.v2.jobs import current_job, follow_norm_job, start_norm_job

VIEWS = ("assign", "merge", "families", "table")
POLARITY = (1, -1)


def _h(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:10]


def _has_ai() -> bool:
    return bool(os.getenv("OPENROUTER_API_KEY") or os.getenv("GEMINI_API_KEY"))


def _busy() -> bool:
    return current_job() is not None


# ------------------------------------------------------------------ header: explanation, checklist, ⋯ menu
def _header(variables, constructs, n_pairs) -> None:
    prog = norm_review.progress(variables, n_pairs, constructs)
    c1, c2, c3 = st.columns([0.62, 0.22, 0.16], vertical_alignment="center")
    steps = [
        ("✅" if prog["vars"] and prog["confirmed"] == prog["vars"] else "⬜",
         t("nm_chk_assign", done=prog["confirmed"], n=prog["vars"])),
        ("✅" if prog["confirmed"] and not n_pairs else "⬜", t("nm_chk_merge", n=n_pairs)),
        ("✅" if prog["constructs"] and prog["with_family"] == prog["constructs"] else "▫️",
         t("nm_chk_families", done=prog["with_family"], n=prog["constructs"])),
    ]
    c1.markdown("  \n".join(f"{icon} {line}" for icon, line in steps))
    c1.progress(prog["confirmed"] / prog["vars"] if prog["vars"] else 0.0)
    with c2.popover(f"💡 {t('nm_quick_btn')}", key="nm_quick", width="stretch"):
        st.markdown(t("nm_quick_body"))
    with c3.popover("⋯", key="nm_more", width="stretch", help=t("nm_more_help")):
        orphans = cleanup.counts(cleanup.find_orphans())
        st.markdown(f"**🧹 {t('nm_orphan_title')}**")
        st.caption(t("nm_orphan_body", vars=orphans["variables"], cons=orphans["constructs"],
                     fams=orphans["families"]))
        if st.button(t("nm_btn_orphans"), key="nm_orphans", disabled=not any(orphans.values()) or _busy(),
                     help=t("nm_btn_orphans_help")):
            res = cleanup.purge_orphans()
            st.session_state["v2_nm_msg"] = ("success", t("nm_orphans_done", vars=res["variables"],
                                                          cons=res["constructs"], fams=res["families"],
                                                          path=res["backup"] or "—"))
            st.rerun()


def _messages() -> None:
    msg = st.session_state.pop("v2_nm_msg", None)
    if msg:
        getattr(st, msg[0])(msg[1])
    out = st.session_state.pop("v2_nm_outcome", None)
    if out:
        if out.get("ok") and out["kind"] == "norm":
            st.success(t("nm_ai_done", n=out.get("n", 0), total=out.get("total", 0), used=out.get("used", "")))
        elif out.get("ok"):
            st.success(t("fm_ai_done", n=out.get("n", 0), total=out.get("total", 0), merges=out.get("merges", 0),
                         used=out.get("used", "")))
        else:
            st.error(t("nm_ai_failed", err=str(out.get("error", ""))[:300]))


# ------------------------------------------------------------------ 1. assign constructs
def _confirm_rows(rows: List[Dict]) -> None:
    db.save_variables([{"var_key": v["var_key"], "raw_name": v["raw_name"], "measure": v["measure"],
                        "construct": v["construct"].strip(), "polarity": int(v["polarity"]),
                        "status": "confirmed", "source": v.get("source") or "user"} for v in rows])


def _pol_sentence(var: str, construct: str, polarity: int) -> str:
    return t("nm_pol_pos" if polarity > 0 else "nm_pol_neg", var=var or "?", con=construct or "?")


def _basket_a(rows: List[Dict]) -> None:
    with st.container(border=True, key="nm_basket_a"):
        section_title(f"🅰️ {t('nm_a_title', n=len(rows))}", "nm_a_help", "nm_a")
        if not rows:
            st.caption(t("nm_a_empty"))
            return
        ver = st.session_state.get("nm_a_ver", 0)
        df = pd.DataFrame([{"ok": True, "var": v["raw_name"], "measure": v["measure"] or "—",
                            "construct": v["construct"]} for v in rows])
        edited = st.data_editor(
            df, key=f"nm_a_editor_{ver}", hide_index=True, width="stretch", disabled=["var", "measure", "construct"],
            column_config={"ok": st.column_config.CheckboxColumn(t("col_ok"), width="small"),
                           "var": st.column_config.TextColumn(t("col_variable")),
                           "measure": st.column_config.TextColumn(t("col_measure")),
                           "construct": st.column_config.TextColumn(t("col_construct"))})
        picked = [rows[i] for i, ok in enumerate(edited["ok"].tolist()) if ok]
        if st.button(f"✔ {t('nm_btn_confirm_a', n=len(picked))}", key="nm_confirm_a", type="primary",
                     disabled=not picked, help=t("nm_btn_confirm_a_help")):
            _confirm_rows(picked)
            st.session_state["nm_a_ver"] = ver + 1
            st.session_state["v2_nm_msg"] = ("success", t("nm_confirmed_n", n=len(picked)))
            st.rerun()


def _quotes_popover(v: Dict, key: str) -> None:
    with st.popover(f"📄 {t('nm_btn_quotes')}", key=f"nm_q_{key}"):
        rels = norm_review.quotes_of(v["var_key"])
        if not rels:
            st.caption(t("nm_no_quotes"))
        for i, r in enumerate(rels):
            page = r.get("verified_page") or r.get("page")
            st.markdown(f"**{r['citekey']}** · {t('ev_page', page=page or '?')}")
            st.markdown(f"> {r.get('quote') or '—'}")
            view_pdf_button(r["citekey"], r.get("page"), r.get("quote") or "", key=f"nm_qpdf_{key}_{i}",
                            status=r.get("verify_status"), verified_page=r.get("verified_page"))


def _basket_b(rows: List[Dict], dict_names: List[str]) -> None:
    with st.container(border=True, key="nm_basket_b"):
        section_title(f"🅱️ {t('nm_b_title', n=len(rows))}", "nm_b_help", "nm_b")
        if not rows:
            st.caption(t("nm_b_empty"))
            return
        idx = st.session_state.get("nm_b_idx", 0) % len(rows)
        v = rows[idx]
        k = _h(v["var_key"])
        st.caption(t("nm_b_position", i=idx + 1, n=len(rows)))
        st.markdown(f"### {v['raw_name']}")
        st.markdown(f"**{t('nm_measure')}:** {v['measure'] or t('nm_measure_none')} · "
                    f"**{t('nm_roles')}:** {v.get('roles') or '—'} · **{t('nm_papers')}:** {v.get('papers') or '—'}")
        if v.get("reasons"):
            st.markdown(" ".join(f":orange-badge[{t('nm_reason_' + r)}]" for r in v["reasons"]))
        _quotes_popover(v, k)
        options = sorted(set(dict_names) | ({v["construct"]} if v["construct"] else set()), key=str.lower)
        current = v["construct"] if v["construct"] in options else None
        c1, c2 = st.columns([0.62, 0.38])
        construct = c1.selectbox(t("nm_pick_construct"), options, index=options.index(current) if current else None,
                                 key=f"nm_b_con_{k}", accept_new_options=True, placeholder=t("nm_pick_placeholder"),
                                 help=t("nm_pick_construct_help"))
        pol = c2.segmented_control(t("nm_polarity"), POLARITY, key=f"nm_b_pol_{k}",
                                   default=-1 if int(v.get("polarity") or 1) < 0 else 1,
                                   format_func=lambda p: t("nm_pol_btn_pos" if p > 0 else "nm_pol_btn_neg"),
                                   help=t("nm_polarity_help")) or 1
        st.info(_pol_sentence(v["raw_name"], construct or "", pol))
        if v.get("ai_definition"):
            st.caption(t("nm_ai_definition", d=v["ai_definition"]))
        b1, b2, b3 = st.columns([0.45, 0.275, 0.275])
        if b1.button(f"✔ {t('nm_btn_confirm_next')}", key="nm_b_confirm", type="primary", width="stretch",
                     disabled=not (construct or "").strip(), help=t("nm_btn_confirm_next_help")):
            _confirm_rows([{**v, "construct": construct, "polarity": pol, "source": "user"}])
            st.session_state["v2_nm_msg"] = ("success", t("nm_confirmed_one", var=v["raw_name"], con=construct))
            st.rerun()
        if b2.button(t("nm_btn_prev"), key="nm_b_prev", width="stretch"):
            st.session_state["nm_b_idx"] = (idx - 1) % len(rows)
            st.rerun()
        if b3.button(t("nm_btn_skip"), key="nm_b_skip", width="stretch", help=t("nm_btn_skip_help")):
            st.session_state["nm_b_idx"] = (idx + 1) % len(rows)
            st.rerun()


def _confirmed(rows: List[Dict]) -> None:
    with st.expander(t("nm_done_title", n=len(rows)), expanded=False):
        if not rows:
            st.caption(t("nm_done_empty"))
            return
        st.dataframe(pd.DataFrame([{t("col_variable"): v["raw_name"], t("col_measure"): v["measure"] or "—",
                                    t("col_construct"): v["construct"],
                                    t("nm_polarity"): "+1" if int(v["polarity"] or 1) > 0 else "−1"} for v in rows]),
                     hide_index=True, width="stretch", key="nm_done_table")
        by_key = {v["var_key"]: v for v in rows}
        c1, c2 = st.columns([0.7, 0.3], vertical_alignment="bottom")
        pick = c1.selectbox(t("nm_reopen_pick"), list(by_key), key="nm_reopen_pick",
                            format_func=lambda k: f"{by_key[k]['raw_name']} → {by_key[k]['construct']}")
        if c2.button(t("nm_btn_reopen_one"), key="nm_reopen_one", width="stretch", help=t("nm_btn_reopen_one_help")):
            db.save_variables([{"var_key": pick, "status": "suggested"}])
            st.session_state["v2_nm_msg"] = ("info", t("nm_reopened", var=by_key[pick]["raw_name"]))
            st.rerun()


def _view_assign(variables: List[Dict], constructs: List[Dict]) -> None:
    dict_names = [c["name"] for c in constructs]
    b = norm_review.baskets(variables, dict_names)
    new = [v for v in variables if v["status"] is None]
    c1, c2 = st.columns([0.6, 0.4], vertical_alignment="center")
    c1.markdown(t("nm_assign_summary", n=len(variables), a=len(b["A"]), b=len(b["B"]) + len(b["none"]),
                  done=len(b["done"])))
    with c2:
        if st.button(f"✨ {t('nm_btn_ai', n=len(new))}", key="nm_ai", type="primary" if new else "secondary",
                     width="stretch", disabled=_busy() or not new or not _has_ai(), help=t("nm_btn_ai_help")):
            start_norm_job("norm", new, db.list_constructs())
            st.rerun()
    if not _has_ai():
        st.caption(t("nm_need_key"))
    job = current_job()
    if job is not None and job.get("kind") == "norm":
        follow_norm_job("norm")
    elif job is not None:
        st.caption(t("nm_ai_locked"))
    _basket_a(b["A"])
    _basket_b(b["B"] + b["none"], dict_names)
    _confirmed(b["done"])


# ------------------------------------------------------------------ 2. merge & dictionary
def _construct_rows(variables: List[Dict], constructs: List[Dict]) -> List[Dict]:
    """One row per construct used by the variables (any status) or in the dictionary."""
    info = {c["name"].lower(): c for c in constructs}
    groups: Dict[str, List[Dict]] = {}
    names: Dict[str, str] = {}
    for v in variables:
        if v["construct"]:
            groups.setdefault(v["construct"].lower(), []).append(v)
            names.setdefault(v["construct"].lower(), v["construct"])
    for c in constructs:
        names.setdefault(c["name"].lower(), c["name"])
    out = []
    for low, name in names.items():
        members = groups.get(low, [])
        c = info.get(low, {})
        out.append({"name": name, "definition": c.get("definition") or next(
            (m["ai_definition"] for m in members if m.get("ai_definition")), ""),
                    "n_variables": len(members), "examples": ", ".join(m["raw_name"] for m in members[:4]),
                    "merge_into": c.get("merge_into"), "family": c.get("family"),
                    "family_status": c.get("family_status")})
    return sorted(out, key=lambda r: r["name"].lower())


@st.dialog(" ")
def _merge_dialog(source: str, target: str) -> None:
    st.markdown(f"#### {t('nm_merge_dialog_title')}")
    st.markdown(t("nm_merge_dialog_body", src=source, dst=target))
    labels = [t("nm_merge_same", src=source, dst=target), t("nm_merge_opposite", src=source, dst=target)]
    choice = st.radio(t("nm_merge_direction"), labels, key="nm_merge_dir")
    same = "opposite" if choice == labels[1] else "same"
    c1, c2 = st.columns(2)
    if c1.button(t("nm_btn_merge_go"), key="nm_merge_go", type="primary", width="stretch"):
        moved = db.merge_constructs(source, target, flip=same == "opposite")
        st.session_state["v2_nm_msg"] = ("success", t("nm_merged", src=source, dst=target, n=moved))
        st.rerun()
    if c2.button(t("nm_btn_cancel"), key="nm_merge_cancel", width="stretch"):
        st.rerun()


def _side(col, c: Dict, label: str) -> None:
    with col, st.container(border=True):
        st.caption(label)
        st.markdown(f"**{c['name']}**")
        st.caption(c.get("definition") or t("nm_no_definition"))
        st.markdown(t("nm_n_variables", n=c.get("n_variables", 0)))
        if c.get("examples"):
            st.caption(c["examples"])


def _view_merge(variables: List[Dict], constructs: List[Dict]) -> None:
    rows = _construct_rows(variables, constructs)
    by = {r["name"].lower(): r for r in rows}
    pairs = norm_review.merge_candidates(rows, norm_store.distinct_pairs())
    section_title(f"🔁 {t('nm_merge_title', n=len(pairs))}", "nm_merge_help", "nm_merge")
    if not pairs:
        st.caption(t("nm_merge_none"))
    else:
        i = st.session_state.get("nm_pair_idx", 0) % len(pairs)
        p = pairs[i]
        a, b = by.get(p["a"]["name"].lower(), p["a"]), by.get(p["b"]["name"].lower(), p["b"])
        st.caption(t("nm_pair_position", i=i + 1, n=len(pairs)) + " · " + t("nm_pair_why_" + p["why"]))
        left, right = st.columns(2)
        _side(left, a, "A")
        _side(right, b, "B")
        c1, c2, c3, c4 = st.columns(4)
        if c1.button(f"⬅ {t('nm_btn_merge_into_a')}", key="nm_into_a", width="stretch",
                     help=t("nm_btn_merge_into_help", src=b["name"], dst=a["name"])):
            _merge_dialog(b["name"], a["name"])
        if c2.button(f"{t('nm_btn_merge_into_b')} ➡", key="nm_into_b", width="stretch",
                     help=t("nm_btn_merge_into_help", src=a["name"], dst=b["name"])):
            _merge_dialog(a["name"], b["name"])
        if c3.button(f"↔ {t('nm_btn_keep_apart')}", key="nm_keep_apart", width="stretch",
                     help=t("nm_btn_keep_apart_help")):
            norm_store.keep_apart(a["name"], b["name"])
            st.session_state["v2_nm_msg"] = ("info", t("nm_kept_apart", a=a["name"], b=b["name"]))
            st.rerun()
        if c4.button(t("nm_btn_skip"), key="nm_pair_skip", width="stretch"):
            st.session_state["nm_pair_idx"] = i + 1
            st.rerun()

    with st.expander(f"📖 {t('nm_dict_title', n=len(rows))}", expanded=not pairs):
        if not rows:
            st.caption(t("nm_dict_empty"))
            return
        st.dataframe(pd.DataFrame([{t("col_construct"): r["name"], t("nm_n_vars_col"): r["n_variables"],
                                    t("nm_definition"): r["definition"] or "", t("nm_examples"): r["examples"]}
                                   for r in rows]), hide_index=True, width="stretch", key="nm_dict_table")
        names = [r["name"] for r in rows]
        st.markdown(f"**{t('nm_manual_merge')}**")
        m1, m2, m3 = st.columns([0.4, 0.4, 0.2], vertical_alignment="bottom")
        src = m1.selectbox(t("nm_merge_src"), names, key="nm_man_src")
        dst = m2.selectbox(t("nm_merge_dst"), [n for n in names if n != src] or names, key="nm_man_dst")
        if m3.button(t("nm_btn_manual_merge"), key="nm_man_go", width="stretch", disabled=not src or src == dst,
                     help=t("nm_btn_manual_merge_help")):
            _merge_dialog(src, dst)
        st.markdown(f"**{t('nm_rename_title')}**")
        r1, r2, r3 = st.columns([0.4, 0.4, 0.2], vertical_alignment="bottom")
        old = r1.selectbox(t("nm_rename_pick"), names, key="nm_ren_pick")
        new = r2.text_input(t("nm_rename_new"), key="nm_ren_new")
        if r3.button(t("nm_btn_rename"), key="nm_ren_go", width="stretch", disabled=not new.strip()):
            if new.strip().lower() in by and new.strip().lower() != old.lower():
                st.error(t("nm_rename_exists", name=new.strip()))
            else:
                if not any(c["name"].lower() == old.lower() for c in constructs):
                    db.merge_constructs(old, new.strip())      # a suggested construct: move its variables
                else:
                    db.rename_construct(old, new.strip())
                st.session_state["v2_nm_msg"] = ("success", t("nm_renamed", old=old, new=new.strip()))
                st.rerun()
        d1, d2, d3 = st.columns([0.4, 0.4, 0.2], vertical_alignment="bottom")
        dname = d1.selectbox(t("nm_def_pick"), [c["name"] for c in constructs] or [""], key="nm_def_pick")
        dtext = d2.text_input(t("nm_definition"), value=next((c.get("definition") or "" for c in constructs
                                                              if c["name"] == dname), ""), key=f"nm_def_text_{_h(dname)}")
        if d3.button(t("nm_btn_save_def"), key="nm_def_go", width="stretch", disabled=not dname):
            db.set_construct_definition(dname, dtext.strip())
            st.session_state["v2_nm_msg"] = ("success", t("nm_def_saved", name=dname))
            st.rerun()


# ------------------------------------------------------------------ 3. families
def _save_family(old: str, new: str, members: List[str], pols: Dict[str, int], before: List[str],
                 confirm: bool) -> None:
    name = (new or "").strip() or old
    if old and name != old:
        db.rename_family(old, name)
    rows = [{"name": c, "family": None, "family_status": None, "family_source": "user"}
            for c in before if c not in members]
    rows += [{"name": c, "family": name, "family_polarity": pols.get(c, 1), "family_source": "user",
              "family_status": "confirmed" if confirm else "suggested"} for c in members]
    db.save_construct_families(rows)


def _family_card(i: int, fam: str, members: List[Dict], all_names: List[str]) -> None:
    with st.container(border=True, key=f"fam_card_{i}"):
        status = "confirmed" if members and all(m.get("family_status") == "confirmed" for m in members) else "suggested"
        st.markdown(f"**🧩 {fam}** · " + (f":green-badge[{t('vst_confirmed')}]" if status == "confirmed"
                                         else f":orange-badge[{t('vst_suggested')}]"))
        new_name = st.text_input(t("fm_card_name"), value=fam, key=f"fam_name_{_h(fam)}")
        names = [m["name"] for m in members]
        chosen = st.multiselect(t("fm_card_members"), all_names, default=names, key=f"fam_mem_{_h(fam)}",
                                help=t("fm_card_members_help"))
        pols = {}
        with st.popover(f"↕ {t('fm_btn_direction')}", key=f"fam_dir_{_h(fam)}", help=t("fm_btn_direction_help")):
            pol_of = {m["name"]: -1 if m.get("family_polarity") == -1 else 1 for m in members}
            for c in chosen:
                pols[c] = st.segmented_control(c, POLARITY, default=pol_of.get(c, 1), key=f"fam_pol_{_h(fam + c)}",
                                               format_func=lambda p: "+1" if p > 0 else "−1") or 1
            st.caption(t("fm_direction_note", fam=fam))
        b1, b2 = st.columns(2)
        if b1.button(t("fm_btn_save"), key=f"fam_save_{_h(fam)}", width="stretch"):
            _save_family(fam, new_name, chosen, pols, names, confirm=False)
            st.rerun()
        if b2.button(f"✔ {t('fm_btn_confirm')}", key=f"fam_ok_{_h(fam)}", type="primary", width="stretch",
                     disabled=not chosen):
            _save_family(fam, new_name, chosen, pols, names, confirm=True)
            st.session_state["v2_nm_msg"] = ("success", t("fm_confirmed", fam=new_name or fam, n=len(chosen)))
            st.rerun()


def _view_families(constructs: List[Dict]) -> None:
    cons = [c for c in constructs if c.get("n_variables")]
    section_title(f"🧩 {t('fm_title')}", "fm_help", "fm")
    st.caption(t("fm_optional"))
    if st.button(f"🗺️ {t('fm_btn_go_map')}", key="fm_go_map", help=t("fm_btn_go_map_help")):
        go("map")
    if not cons:
        st.info(t("fm_need_constructs"))
        return
    todo = [c for c in cons if c.get("family_status") != "confirmed"]
    c1, c2 = st.columns(2)
    if c1.button(f"✨ {t('fm_btn_ai', n=len(todo))}", key="fm_ai", width="stretch",
                 disabled=_busy() or not todo or not _has_ai(), help=t("fm_btn_ai_help")):
        start_norm_job("fam", todo, db.list_families())
        st.rerun()
    groups: Dict[str, List[Dict]] = {}
    for c in cons:
        if (c.get("family") or "").strip():
            groups.setdefault(c["family"].strip(), []).append(c)
    pending = [f for f, ms in groups.items() if any(m.get("family_status") != "confirmed" for m in ms)]
    if c2.button(f"✔ {t('fm_btn_confirm_all', n=len(pending))}", key="fm_confirm_all", width="stretch",
                 disabled=not pending):
        db.save_construct_families([{"name": m["name"], "family": f, "family_status": "confirmed"}
                                    for f in pending for m in groups[f]])
        st.session_state["v2_nm_msg"] = ("success", t("fm_confirmed_all", n=len(pending)))
        st.rerun()
    job = current_job()
    if job is not None and job.get("kind") == "fam":
        follow_norm_job("fam")
    all_names = [c["name"] for c in cons]
    fams = sorted(groups, key=str.lower)
    for row in range(0, len(fams), 2):
        cols = st.columns(2)
        for j, fam in enumerate(fams[row:row + 2]):
            with cols[j]:
                _family_card(row + j, fam, groups[fam], all_names)
    alone = [c["name"] for c in cons if not (c.get("family") or "").strip()]
    if alone:
        st.caption(t("fm_without_family", n=len(alone), names=", ".join(alone[:12])))
    with st.expander(f"➕ {t('fm_new_title')}"):
        n1, n2 = st.columns([0.4, 0.6])
        name = n1.text_input(t("fm_card_name"), key="fm_new_name")
        members = n2.multiselect(t("fm_card_members"), all_names, key="fm_new_members")
        if st.button(t("fm_btn_create"), key="fm_new_go", disabled=not name.strip() or not members):
            _save_family("", name.strip(), members, {}, [], confirm=True)
            st.session_state["v2_nm_msg"] = ("success", t("fm_confirmed", fam=name.strip(), n=len(members)))
            st.rerun()


# ------------------------------------------------------------------ page
def render(embedded: bool = False) -> None:
    page_header("🔀", "nav_normalize", "nm_caption", step=2, help_page="normalize", embedded=embedded)
    variables = norm_review.active_variables()
    constructs = db.list_constructs()
    if st.session_state.get("v2_norm_view") not in VIEWS:
        st.session_state["v2_norm_view"] = "assign"
    n_pairs = len(norm_review.merge_candidates(_construct_rows(variables, constructs), norm_store.distinct_pairs()))
    _header(variables, constructs, n_pairs)
    view = st.segmented_control(t("nm_view"), VIEWS, key="v2_norm_view", label_visibility="collapsed",
                                format_func=lambda v: t("nm_view_" + v)) or "assign"
    _messages()
    if view == "table":
        embed_classic("normalize")
        return
    if not variables and view != "families":
        st.info(t("nm_no_approved"))
        if st.button(t("gp_btn_review"), key="nm_go_review"):
            go("review")
        return
    if view == "assign":
        _view_assign(variables, constructs)
    elif view == "merge":
        _view_merge(variables, constructs)
    else:
        _view_families(constructs)
