"""Step 4 of Research EZ Scout: Lit Review & Gap Leads.

Compact Search & Screening Log (PRISMA-style counts) | lit review table (~7 columns) | author-stated gap
leads (verbatim, page-clickable) | Gap Framing cards (What is known: AI may draft 2 sentences from the
selected quotes only; Observed gap: the quotes; RQ & scope and Contribution: written by the user) |
Exports: Excel, BibTeX, Markdown notes, a meeting calendar file, and Zotero.
"""

from __future__ import annotations

import unicodedata
from typing import Dict, List

import pandas as pd
import streamlit as st

from core import evidence_explorer, framing, gap_lint, library_storage, reader_matrix_store
from core import scout_store as store
from ui.v2 import page_thematic, pending_ui
from ui.v2.common import go, kpi_row, lang, page_header, scout_status_bar, t
from ui.v2.components import open_evidence
from ui.v2.page_reader import VERIFY_STATUS, _fixed_labels, verify_badge
from ui.v2.page_scout import _ask

SEL_PREFIX = "gl_sel_"
FILTER_KEY = "lr_lead_filter"   # {"card": card id, "item": paper to leave out}: "other papers" view of the leads


def _labels() -> Dict[str, str]:
    return {k: t("lr_col_" + k) for k in framing.DEFAULT_LABELS}


def _log_labels() -> Dict[str, str]:
    return {k: t("lr_log_" + k) for k in framing.LOG_KEYS}


def _log_box() -> None:
    log = store.screening_log()
    with st.expander(t("s4_log_expander", kept=log["n_shortlist"], read=log["n_read"]),
                     expanded=False, key="lr_log_exp"):
        # PRISMA-style flow as six stat cards (FB-90; the cards wrap, so nothing is cut off at 1366 px).
        # FB-91 Spark: the last one, the papers read in full, is the dark featured card.
        icons = {"n_unique": "🔎", "n_after_tier": "🏅", "n_shown": "👀", "n_kept": "📌", "n_snow_kept": "❄️",
                 "n_read": "✅"}
        kpi_row([(icons[k], t("lr_log_" + k), log.get(k, 0), "feature" if k == "n_read" else "")
                 for k in ("n_unique", "n_after_tier", "n_shown", "n_kept", "n_snow_kept", "n_read")], key="kpi_log")
        if log["runs"]:
            with st.expander(t("lr_log_runs", n=len(log["runs"])), key="lr_log_runs"):
                for r in log["runs"]:
                    st.caption(t("lr_run_line", topic=r["topic"], queries=" | ".join(r.get("queries") or []),
                                 years=f"{r.get('year_from') or ''}–{r.get('year_to') or ''}",
                                 tier=t(f"sc_tier_{r.get('min_tier') or 0}"), returned=r.get("n_returned") or 0,
                                 kept=(r.get("n_kept") or 0) + (r.get("n_snow_kept") or 0),
                                 date=(r.get("created_at") or "")[:10]))
        st.caption(t("s4_openalex_only"))
        pending_ui.prisma_box()   # FB-71: PRISMA 2020 flow diagram of the same log


def _table(items: List[Dict], grid: Dict | None, matrix_leads: List[Dict]) -> None:
    overview = None
    if grid is not None:
        headers, values = reader_matrix_store._grid_headers_and_matrix(grid)
        if len(set(headers)) != len(headers):
            headers = [f"{index}. {header}" for index, header in enumerate(headers, start=1)]
        overview = pd.DataFrame(values, columns=headers)
    rows = framing.table_rows(items) if overview is None else []
    # FB-91: the export buttons sit on the title row (they were at the bottom of a long page)
    head = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                        key="lr_table_head")
    head.markdown(f"#### {t('lr_table_title')}", width="content")
    exports = head.container(horizontal=True, horizontal_alignment="right", width="content", key="lr_exports")
    _exports(exports, overview, matrix_leads)
    data = [{t("lr_col_key"): "⭐" if r["starred"] else "", t("lr_col_citation"): r["citation"],
             t("lr_col_journal"): r["journal"], t("lr_col_motivation"): r["motivation"], t("lr_col_rq"): r["rq"],
             t("lr_col_hypotheses"): r["hypotheses"], t("lr_col_method"): r["method"],
             t("lr_col_limitations"): r["limitations"]} for r in rows]
    st.dataframe(overview if overview is not None else data, hide_index=True, width="stretch", key="lr_table")
    n_abs = sum(1 for r in rows if r["rq_from"] == "abstract")
    if n_abs:
        st.caption(t("lr_abstract_only", n=n_abs))


def _evidence(items: List[Dict]) -> None:
    rows = evidence_explorer.hypothesis_rows(items)
    outcomes = evidence_explorer.y_table(rows)
    st.caption(t("s4_ev_matching"))
    if not outcomes:
        st.info(t("s4_ev_empty"))
        return
    st.markdown(f"#### {t('s4_ev_outcomes')}")
    _evidence_counts(outcomes, "y")
    names = {row["yk"]: row["name"] for row in outcomes}
    if st.session_state.get("lr_ev_y") not in names:
        st.session_state["lr_ev_y"] = next(iter(names))
    yk = st.selectbox(t("s4_ev_pick"), list(names), format_func=names.get, key="lr_ev_y")
    st.markdown(f"#### {t('s4_ev_predictors')}")
    _evidence_counts(evidence_explorer.x_for_y(rows, yk), "x")
    st.markdown(f"#### {t('s4_ev_conflicts')}")
    conflicts = evidence_explorer.outcome_conflicts(rows)
    if not conflicts:
        st.caption(t("s4_ev_no_conflicts"))
    page_index = 0
    for conflict in conflicts:
        with st.container(border=True):
            st.markdown(f"**{conflict['x']} → {conflict['y']}**")
            for result, camp in conflict["camps"].items():
                st.caption(t("rd_res_" + result))
                for entry in camp:
                    citation, page = st.columns([4, 1], vertical_alignment="center")
                    citation.markdown(f"**{entry['citation']}**  \n{entry['quote'] or ''}")
                    if entry["citekey"] and entry["page"] and page.button(
                        t("s4_ev_page", page=entry["page"]), key=f"lr_ev_pdf_{page_index}"
                    ):
                        open_evidence(entry["citekey"], entry["page"], entry["quote"] or "")
                    page_index += 1


def _evidence_counts(rows: List[Dict], side: str) -> None:
    records = []
    for row in rows:
        record = {t("s4_ev_" + side): row["name"],
                  **{t("s4_ev_" + key): row[key] for key in ("papers", "hyps", "first_year", "latest_year")}}
        if side == "y":
            record[t("s4_ev_emerging")] = "✓" if row["emerging"] else ""
        records.append(record)
    st.dataframe(records, hide_index=True, alt=t("s4_ev_" + side))


def _hyp_lookup(items: List[Dict]) -> None:
    """Tested-hypothesis lookup (KG review 04/12, option 4; Hân: pick two variables, no typing). Only
    hypotheses a key paper reported; when none tested X -> Y the screen says so, with no gap claim."""
    st.markdown(f"#### {t('lr_hyp_title')}")
    hyps = framing.tested_hypotheses(items)
    ids = {item["item_id"] for item in items}
    n_old = sum(1 for f in store.reader_fields(fields=["hypothesis"])
                if f["item_id"] in ids and not (f.get("x") and f.get("y")))
    if not hyps:
        st.caption(t("lr_hyp_empty"))
        if n_old:
            st.caption(t("lr_hyp_old", n=n_old))
        return
    st.caption(t("lr_hyp_help"))
    any_ = framing.ANY
    any_label = t("lr_hyp_any")
    xs = framing.construct_options(hyps, "x")
    xname = {o["key"]: t("lr_hyp_opt", name=o["name"], n=o["papers"]) for o in xs}
    c1, c2 = st.columns(2)
    xk = c1.selectbox(t("lr_hyp_x"), [any_] + [o["key"] for o in xs], key="lr_hyp_x",
                      format_func=lambda k: any_label if k == any_ else xname.get(k, k))
    ys = framing.construct_options(hyps, "y", xk)
    yname = {o["key"]: t("lr_hyp_opt", name=o["name"], n=o["papers"]) for o in ys}
    y_opts = [any_] + [o["key"] for o in ys]
    if st.session_state.get("lr_hyp_y") not in y_opts:      # X changed: the old Y is not tested with it
        st.session_state["lr_hyp_y"] = any_
    yk = c2.selectbox(t("lr_hyp_y"), y_opts, key="lr_hyp_y",
                      format_func=lambda k: any_label if k == any_ else yname.get(k, k))
    if n_old:
        st.caption(t("lr_hyp_old", n=n_old))
    if xk == any_ and yk == any_:
        st.caption(t("lr_hyp_pick"))
        return
    found = framing.lookup(hyps, xk, yk)
    if not found:
        plain = {o["key"]: o["name"] for o in xs + framing.construct_options(hyps, "y")}
        st.info(t("lr_hyp_none", x=plain.get(xk, t("lr_hyp_any")), y=plain.get(yk, t("lr_hyp_any"))))
        return
    st.caption(t("lr_hyp_found", n=len(found)))
    for h in found:
        key = h["ref"].replace("|", "_")
        with st.container(border=True, key=f"lr_hyp_row_{key}"):
            c1, c2 = st.columns([0.8, 0.2], vertical_alignment="top")
            sign = framing.RESULT_SIGN.get(h.get("result"), "?")
            c1.markdown(f"**{h['citation']}** · {h.get('label') or 'H'} · {h.get('x')} → {h.get('y')} · "
                        f"{sign} {t('rd_res_' + (h.get('result') or 'unclear'))}  \n{h.get('quote') or h.get('text')}")
            if h.get("citekey") and c2.button(f"👁 p.{h.get('page') or '?'}", key=f"lr_hyp_pdf_{key}"):
                open_evidence(h["citekey"], h.get("page"), h.get("quote") or "",
                              VERIFY_STATUS.get(h.get("verify"), "UNVERIFIED"), h.get("verified_page"))


def _leads(leads: List[Dict]) -> List[Dict]:
    st.markdown(f"#### {t('lr_leads_title')}")
    st.caption(t("lr_leads_help"))
    flt = st.session_state.get(FILTER_KEY)
    if flt:   # weak-gap action 1: only the other papers' limitations / future research
        leads = [g for g in leads if g["item_id"] != flt.get("item")]
        row = st.container(horizontal=True, vertical_alignment="center", key="lr_filter_bar")
        row.info(t("lr_filter_on", card=flt.get("card")))
        if row.button(t("lr_filter_off"), key="lr_filter_off", width="content"):
            st.session_state.pop(FILTER_KEY, None)
            st.rerun()
        if not leads:   # browser walk 04/12: say what to do, not the generic "nothing yet"
            st.info(t("lr_no_leads"))
            if st.button(t("lr_filter_read"), key="lr_filter_read", type="primary"):
                go("reader")
            return leads
    if not leads:
        st.info(t("lr_no_leads"))
        return leads
    for g in leads:
        key = g["ref"].replace("|", "_")
        with st.container(border=True, key=f"lr_lead_{key}"):
            c1, c2, c3 = st.columns([0.06, 0.74, 0.20], vertical_alignment="top")
            c1.checkbox(t("lr_pick"), key=SEL_PREFIX + key, label_visibility="collapsed")
            kind = g.get("column") or t("rd_f_" + g["field"])
            c2.markdown(f"**{g['citation']}** · {kind}  \n“{g['quote'] or g['text']}”")
            _quote_pages(c3, g, f"lr_pdf_{key}")
    return leads


def _quote_pages(container, quote: Dict, key: str) -> None:
    if "page_refs" not in quote:
        container.markdown(verify_badge(quote))
    pages = quote.get("page_refs") or [quote.get("page")]
    for index, page in enumerate(pages):
        label = f"p.{page or '?'}"
        if quote.get("citekey"):
            if container.button(label, key=key if index == 0 else f"{key}_{index}", icon=":material/visibility:"):
                open_evidence(quote["citekey"], page, quote.get("quote") or "",
                              VERIFY_STATUS.get(quote.get("verify"), "UNVERIFIED"), quote.get("verified_page"))
        elif page:
            container.caption(label)


def _new_card(leads: List[Dict]) -> None:
    picked = [g["ref"] for g in leads if st.session_state.get(SEL_PREFIX + g["ref"].replace("|", "_"))]
    st.caption(t("lr_picked", n=len(picked)))
    flt = st.session_state.get(FILTER_KEY)
    card = next((c for c in store.list_cards() if flt and c["card_id"] == flt.get("card")), None)
    if card and st.button(t("lr_add_to_card", card=card["card_id"], n=len(picked)), key="lr_add_to_card",
                          type="primary", disabled=not picked):
        store.save_card(dict(card, quotes=list(dict.fromkeys(list(card["quotes"]) + picked))))
        for g in leads:
            st.session_state.pop(SEL_PREFIX + g["ref"].replace("|", "_"), None)
        st.session_state.pop(FILTER_KEY, None)
        st.rerun()
    if st.button(t("lr_new_card"), key="lr_new_card", type="primary", disabled=not (1 <= len(picked) <= 5)):
        store.save_card({"title": "", "quotes": picked})
        for g in leads:
            st.session_state.pop(SEL_PREFIX + g["ref"].replace("|", "_"), None)
        st.rerun()


_PROBLEM_BOXES = ("pattern", "assumption", "tension", "alternative")


def _card_synthesis(card: Dict) -> Dict:
    cid = card["card_id"]
    return {
        "pillars": [pillar for pillar in gap_lint.PILLARS if st.session_state[f"lr_pillar_{cid}_{pillar}"]],
        "problem": {box: st.session_state[f"lr_prob_{cid}_{box}"] for box in _PROBLEM_BOXES},
    }


def _save_card_synthesis(card: Dict) -> None:
    # Persist these fields on change so navigation between tabs keeps the edits.
    store.save_card(dict(card, **_card_synthesis(card)))


def _card(c: Dict) -> None:
    cid = c["card_id"]
    qs = framing.resolve_quotes(c["quotes"])
    with st.container(border=True, key=f"lr_card_{cid}"):
        st.text_input(t("lr_card_title"), value=c.get("title") or "", key=f"lr_ct_{cid}",
                      placeholder=t("lr_card_title_ph"))
        if c["cluster"]:
            st.caption(t("s4_card_cluster", name=c["cluster"]))
        if framing.weak_gap(qs):
            _weak_actions(cid, qs)
        st.markdown(f"**1. {t('lr_col_known')}**")
        known_key = f"lr_known_{cid}"
        if known_key not in st.session_state:
            st.session_state[known_key] = c.get("known") or ""
        st.text_area(t("lr_col_known"), key=known_key, label_visibility="collapsed", height=80)
        if st.button(t("lr_draft_known"), key=f"lr_dk_{cid}", disabled=not qs, help=t("lr_draft_known_help")):
            ask = _ask()
            if ask is None:
                st.warning(t("rd_no_llm"))
            else:
                try:
                    st.session_state[f"lr_known_draft_{cid}"] = framing.draft_known(qs, ask)
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(t("rd_failed", err=str(e)[:200]))
        draft = st.session_state.get(f"lr_known_draft_{cid}")
        if draft:
            st.info(t("lr_known_draft", text=draft))
            def use_draft(cid=cid, known_key=known_key, draft=draft):
                # in a callback: the text area exists already, so its value may only change before the
                # next run (setting it inline raised an error, found in the browser walk 04/12)
                st.session_state[known_key] = draft
                st.session_state.pop(f"lr_known_draft_{cid}", None)
                st.session_state[f"lr_ks_{cid}"] = "ai"
            st.button(t("lr_use_draft"), key=f"lr_ud_{cid}", on_click=use_draft)
        st.markdown(f"**2. {t('lr_col_observed')}**")
        for i, q in enumerate(qs):
            a, b = st.columns([0.82, 0.18], vertical_alignment="top")
            a.markdown(f"“{q.get('quote') or q.get('text')}” ({q['citation']})")
            _quote_pages(b, q, f"lr_cq_{cid}_{i}")
        st.markdown(f"**3. {t('lr_col_rq_scope')}**")
        st.text_area(t("lr_col_rq_scope"), value=c.get("rq_scope") or "", key=f"lr_rq_{cid}",
                     label_visibility="collapsed", placeholder=t("lr_rq_ph"), height=70)
        st.markdown(f"**4. {t('lr_col_contribution')}**")
        st.text_input(t("lr_col_contribution"), value=c.get("contribution") or "", key=f"lr_co_{cid}",
                      label_visibility="collapsed", placeholder=t("lr_contribution_ph"))
        st.caption(t("lr_user_only"))
        filled = len(c["pillars"]) + sum(bool(value.strip()) for value in c["problem"].values())
        with st.expander(t("s4_card_deep_check", n=filled), expanded=False, key=f"lr_deep_{cid}"):
            st.markdown(f"**{t('s4_card_pillars')}**")
            pillars = st.container(horizontal=True)
            for pillar in gap_lint.PILLARS:
                pillars.checkbox(t("s4_pillar_" + pillar), value=pillar in c["pillars"],
                                 key=f"lr_pillar_{cid}_{pillar}", on_change=_save_card_synthesis, args=(c,))
            st.markdown(f"**{t('s4_card_problem')}**")
            for box in _PROBLEM_BOXES:
                st.text_area(t("s4_prob_" + box), value=c["problem"][box], key=f"lr_prob_{cid}_{box}",
                             on_change=_save_card_synthesis, args=(c,))
            edited = dict(c, **_card_synthesis(c))
            edited.update(title=st.session_state[f"lr_ct_{cid}"], known=st.session_state[known_key],
                          known_source=st.session_state.get(f"lr_ks_{cid}") or c.get("known_source") or "user",
                          rq_scope=st.session_state[f"lr_rq_{cid}"], contribution=st.session_state[f"lr_co_{cid}"])
            for code in dict.fromkeys(finding["code"] for finding in gap_lint.lint(edited)):
                st.caption(t("s4_lint_" + code))
        row = st.container(horizontal=True)
        if row.button(t("lr_save_card"), key=f"lr_sv_{cid}", type="primary"):
            store.save_card(edited)
            st.toast(t("lr_saved"))
        if row.button(t("lr_delete_card"), key=f"lr_del_{cid}"):
            store.delete_card(cid)
            st.rerun()


def _weak_actions(cid: int, qs: List[Dict]) -> None:
    """UX review 04/12 (issue 5): the weak-gap warning says what to do next, with three buttons that
    need no AI: (1) the other key papers' limitations, (2) Tier 2+ papers that cite this one (OpenAlex),
    (3) a new Scout search on the words of the quote."""
    item_id = qs[0].get("item_id")
    with st.container(border=True, key=f"lr_weak_{cid}"):
        st.warning(t("lr_weak_gap"))
        st.caption(t("lr_weak_next"))
        row = st.container(horizontal=True, key=f"lr_weak_row_{cid}")
        if row.button(t("lr_weak_other"), key=f"lr_wo_{cid}", help=t("lr_weak_other_help")):
            st.session_state[FILTER_KEY] = {"card": cid, "item": item_id}
            st.toast(t("lr_weak_other_toast"))
            st.rerun()
        if row.button(t("lr_weak_citing"), key=f"lr_wc_{cid}", help=t("lr_weak_citing_help")):
            _citing(cid, item_id)
        topic = framing.phrase_keywords(qs[0].get("quote") or qs[0].get("text") or "")
        if row.button(t("lr_weak_scout"), key=f"lr_ws_{cid}", help=t("lr_weak_scout_help", topic=topic),
                      disabled=not topic):
            from ui.v2.page_scout import DRAFT_JOB_KEY, THREAD_KEY
            for k in (THREAD_KEY, "sc_values", DRAFT_JOB_KEY):   # open the empty search form, not a pending review
                st.session_state.pop(k, None)
            st.session_state["sc_idea"] = topic   # FB-95: the idea box replaced the topic input
            go("scout_idea")
        found = st.session_state.get(f"lr_citing_{cid}")
        if found is not None:
            if not found:
                st.caption(t("lr_citing_none"))
            for r in found:
                doi = f" · [doi]({'https://doi.org/' + r['doi']})" if r.get("doi") else ""
                st.markdown(f"T{r.get('tier_tier')} · **{r.get('title')}** · {r.get('first_author')} ({r.get('year')}), "
                            f"_{r.get('journal')}_ · {t('sc_cites', n=r.get('cited_by_count') or 0)}{doi}")


def _citing(cid: int, item_id: str) -> None:
    from core import openalex as oa
    from core import scout_search as ss
    from ui.v2.page_scout import _openalex_key
    key = _openalex_key()
    if not key:
        st.warning(t("sc_no_openalex"))
        return
    try:
        st.session_state[f"lr_citing_{cid}"] = ss.citing_papers(oa.Client(key), item_id)
    except Exception as e:  # noqa: BLE001 - show the problem, keep the page
        st.error(t("sc_error", err=str(e)[:200]))


def _exports(row, overview, matrix_leads: List[Dict]) -> None:
    row.download_button(t("lr_dl_xlsx"), framing.to_xlsx(_labels(), _log_labels(), overview=overview,
                                                       extra_leads=matrix_leads),
                        file_name="lit_review.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="lr_dl_xlsx", type="primary")
    pending_ui.export_buttons(row, framing.to_bib().encode("utf-8"))


def render() -> None:
    tab_target = st.session_state.pop("lr_tab_target", None)
    if tab_target in ("table", "thematic", "evidence", "gaps"):
        st.session_state["lr_tab"] = t("s4_tab_" + tab_target)
    page_header("", "nav_litreview", "lr_caption", help_page="litreview")
    scout_status_bar()
    pending_ui.show_dialog("litreview")   # PRISMA / meeting / Zotero dialog, when one is open
    projects = {project["id"]: project["name"] for project in library_storage.list_projects()}
    scopes = {0: t("s4_all_papers"), **projects}
    previous = st.session_state.get("lr_scope", st.session_state.get("ls_scope"))
    if st.session_state.get("lr_scope_pick") not in scopes:
        st.session_state["lr_scope_pick"] = previous if previous in scopes else 0
    # FB-167: the browser keeps the old option text after a language switch; writing the (language-neutral) value
    # again makes Streamlit send it with the new label.
    language_changed = st.session_state.get("_lr_language") not in (None, lang())
    st.session_state["_lr_language"] = lang()
    if language_changed:
        st.session_state["lr_scope_pick"] = st.session_state["lr_scope_pick"]
    scope_column, source_column = st.columns(2, gap="small")
    scope = scope_column.selectbox(t("s4_scope"), list(scopes), format_func=lambda key: scopes.get(key, key), key="lr_scope_pick")
    tables = {table["id"]: table["name"] for table in reader_matrix_store.list_matrix_tables(scope)} if scope else {}
    sources = {**tables, 0: t("s4_matrix_legacy")}
    if scope != st.session_state.get("lr_scope") or st.session_state.get("lr_matrix_pick") not in sources:
        st.session_state["lr_matrix_pick"] = next(iter(sources))
    elif language_changed:
        st.session_state["lr_matrix_pick"] = st.session_state["lr_matrix_pick"]
    source = source_column.selectbox(t("s4_matrix_pick"), list(sources), format_func=sources.__getitem__,
                                     key="lr_matrix_pick", disabled=not tables)
    st.session_state["lr_scope"] = scope
    items = [item for item in store.list_shortlist() if not scope or item.get("project_id") == scope]

    grid = reader_matrix_store.get_matrix_grid(source, scope, fixed_labels=_fixed_labels()) if source else None
    matrix_leads = []
    if grid is not None:
        terms = ("limitation", "future", "hạn chế", "hướng", "限制", "未來")
        gap_columns = [column for column in grid["custom_columns"]
                       if any(term in unicodedata.normalize("NFC", column["name"]).casefold() for term in terms)]
        matrix_leads = framing.matrix_gap_leads(grid, items, gap_columns)

    table, thematic, evidence, gaps = st.tabs(
        [t("s4_tab_" + name) for name in ("table", "thematic", "evidence", "gaps")], key="lr_tab", on_change="rerun"
    )
    with table:
        _log_box()
        if items:
            _table(items, grid, matrix_leads)
        else:
            st.info(t("s4_no_papers"))
            if st.button(t("rd_go_scout"), key="lr_go_scout", type="primary"):
                go("scout")
    with thematic:
        pinned_ids = page_thematic.render(scope, projects)
    with evidence:
        evidence_items = items if pinned_ids is None else [item for item in items if item["item_id"] in pinned_ids]
        _evidence(evidence_items)
        _hyp_lookup(evidence_items)
    with gaps:
        leads = _leads(framing.gap_leads(items) + matrix_leads)
        st.markdown(f"#### {t('lr_cards_title')}")
        st.caption(t("lr_cards_help"))
        if leads:
            _new_card(leads)
        for c in store.list_cards():
            _card(c)
