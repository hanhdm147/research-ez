"""Screen 2 of Research EZ Scout: Key Paper Reader.

PDFs only for the shortlisted papers. One structured LLM call per paper on the pages chosen by
core/reader.py; every field carries a PDF page and a quote check ("Verified p.X" / "Paraphrased -
check"); inline edit; key-paper star; reading status (Unread / Skimmed / Read) and a margin note.

Layout (desktop): a 42 / 58 split of two fixed-height scroll boxes. Left: the advisor card (H1...Hn
jump pills, Motivation, RQ, method, hypotheses, limitations, future research, margin note). Right: a
page-by-page PyMuPDF viewer (core/pdf_view.py: prev / next, page X / N, zoom, search inside the PDF)
with the quotes of the page boxed in four colours, and a "page text" drawer: pick or paste a sentence,
choose the field, and it is added with the page stamped (and boxed, because it is on the page).
No JavaScript component: page PNGs are the most reliable option on Windows.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict
from urllib.parse import quote_plus

import streamlit as st

import core.db as db
from core import reader
from core import scout_store as store
from ui.v2.common import go, page_header, t
from ui.v2.components import PAPERS_DIR, open_evidence, pdf_path
from ui.v2.page_scout import _ask, tier_badge

VERIFY_STATUS = {"verified": "VERIFIED", "page_fixed": "PAGE_FIXED", "paraphrased": "UNVERIFIED"}
RESULT_ICON = {"supported": "✅", "not_supported": "❌", "partial": "◐", "unclear": "❔"}


def verify_badge(f: Dict) -> str:
    if f.get("edited") and f.get("verify") not in ("verified", "page_fixed"):
        return f":gray-badge[{t('rd_edited')}]"
    if f.get("verify") in ("verified", "page_fixed"):
        return f":green-badge[{t('rd_verified', page=f.get('page') or '?')}]"
    return f":orange-badge[{t('rd_paraphrased')}]"


# ------------------------------------------------------------------ PDF
def _save_pdf(item: Dict, data: bytes) -> str:
    taken = db.existing_citekeys()
    citekey = item.get("citekey") or store.make_citekey(item, taken)
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    path = PAPERS_DIR / f"{citekey}.pdf"
    path.write_bytes(data)
    from core.ingest import ingest_pdf
    ingest_pdf(str(path), citekey)
    db.save_paper_meta(citekey, item.get("first_author") or "", item.get("year"), item.get("title") or "",
                       item.get("doi") or "", hashlib.sha256(data).hexdigest(), "openalex", item.get("journal") or "",
                       item.get("authors") or "")
    store.set_item(item["item_id"], citekey=citekey)
    return citekey


def _pages(citekey: str) -> Dict[int, str]:
    conn = db.get_connection()
    rows = conn.execute("SELECT page_number, text FROM pages WHERE citekey = ? ORDER BY page_number",
                        (citekey,)).fetchall()
    conn.close()
    return {n: txt or "" for n, txt in rows}


def _read(item: Dict) -> None:
    if _ask() is None:
        st.session_state["rd_error"] = t("rd_no_llm")
        return
    pages = _pages(item["citekey"])
    path = pdf_path(item["citekey"])
    toc = reader.read_toc(str(path)) if path else []
    from core.llm import LLMUnavailable
    with st.status(t("rd_reading"), expanded=True) as box:
        def on_status(code, params=None):   # which free model is being tried (UX walk 2026-12-04)
            if code in ("llm_try", "llm_switch"):
                box.caption(t("ev_" + code, **(params or {})))
        try:
            out = reader.read_paper(pages, item.get("title") or "", _ask(on_status), toc, item.get("curiosity") or "")
        except LLMUnavailable as e:
            box.update(state="error")
            st.session_state["rd_error"] = t("rd_failed", err=str(e)[:300])
            return
        box.update(state="complete")
    store.save_reader(item["item_id"], out["fields"])
    store.set_item(item["item_id"], read_at=datetime.now().isoformat(timespec="seconds"), read_pages=out["pages_sent"])
    st.session_state.pop("rd_error", None)


def _fetch_oa(item: Dict) -> None:
    """Legal open-access copy only: OpenAlex best_oa_location.pdf_url (no paid content download)."""
    import tempfile

    from core.discovery import download_pdf
    with tempfile.TemporaryDirectory() as tmp:
        res = download_pdf({"oa_pdf_url": item.get("oa_pdf_url"), "openalex_id": item["item_id"],
                            "doi": item.get("doi"), "title": item.get("title"), "year": item.get("year"),
                            "first_author": item.get("first_author")}, tmp, allow_paid=False)
        if res.get("ok"):
            _save_pdf(item, Path(res["path"]).read_bytes())
            st.session_state.pop(f"rd_error_{item['item_id']}", None)
        else:
            st.session_state[f"rd_error_{item['item_id']}"] = t("rd_fetch_failed", error=res.get("error") or "?")


def links_row(item: Dict, key: str) -> None:
    """DOI, Google Scholar and (when a proxy prefix is saved in Settings) the library proxy link, + APA 7."""
    from core.framing import apa7
    row = st.container(horizontal=True, key=f"rd_links_{key}")
    if item.get("doi"):
        doi_url = f"https://doi.org/{item['doi']}"
        row.link_button(t("rd_link_doi"), doi_url)
        proxy = store.get_pref("library_proxy")
        if proxy:
            row.link_button(t("rd_link_library"), proxy + doi_url)
    row.link_button(t("rd_link_scholar"), "https://scholar.google.com/scholar?q=" + quote_plus(item.get("title") or ""))
    st.caption(t("rd_apa"))
    st.code(apa7(item), language=None, wrap_lines=True)


# ------------------------------------------------------------------ viewer state
STATUS = ("unread", "skimmed", "read")
ZOOMS = (1.0, 1.4, 1.8)
FIELD_ORDER = ("motivation", "rq", "method", "hypothesis", "limitation", "future")
ADD_FIELDS = ("motivation", "rq", "hypothesis", "limitation", "future")


def _pg_key(item_id: str) -> str:
    return f"rd_pg_{item_id}"


def _goto(item_id: str, page) -> None:
    """Callback: show `page` in the viewer (set before the number input is drawn on the next run)."""
    if page:
        st.session_state[_pg_key(item_id)] = int(page)


def _step(item_id: str, delta: int, n: int) -> None:
    cur = int(st.session_state.get(_pg_key(item_id)) or 1)
    st.session_state[_pg_key(item_id)] = min(max(1, cur + delta), max(1, n))


@st.cache_data(show_spinner=False, max_entries=48)
def _png(path: str, page: int, marks: tuple, zoom: float, search: str, mtime: float):
    from core.pdf_view import render_page
    return render_page(path, page, marks, zoom, search)


# ------------------------------------------------------------------ left pane: the advisor card
def _field(item: Dict, f: Dict, key: str) -> None:
    c1, c3 = st.columns([0.9, 0.1], vertical_alignment="top")
    c2 = c1   # the status + page button sits under the quote (a side column cut it off: browser walk 04/12)
    label = f"**{f['label']}** " if f.get("label") else ""
    icon = RESULT_ICON.get(f.get("result") or "", "") + " " if f["field"] == "hypothesis" else ""
    c1.markdown(f"{icon}{label}{f.get('text') or ''}")
    if f.get("quote"):
        c1.caption(f"“{f['quote']}”")
    if f["field"] != "method":
        # one compact button = check status + page (a separate badge was cut off in the narrow column,
        # browser walk 04/12); the full status is in the tooltip
        if f.get("page"):
            status = verify_badge(f).split("[", 1)[-1].rstrip("]")
            if f.get("verify") not in ("verified", "page_fixed"):
                status += f" · p.{f['page']}"
            c2.button(f"{status} 👁", key=f"rd_pg_btn_{key}", on_click=_goto, args=(item["item_id"], f["page"]),
                      type="tertiary", help=t("rd_open_pdf"))
        else:
            c2.markdown(verify_badge(f))
    with c3.popover("✏️", help=t("rd_edit")):
        st.text_area(t("rd_edit"), value=f.get("text") or "", key=f"rd_txt_{key}")
        res = None
        if f["field"] == "hypothesis":
            opts = list(store.RESULTS)
            names = [t("rd_res_" + r) for r in opts]   # plain labels (no format_func: AppTest-safe)
            pick = st.selectbox(t("rd_result"), names,
                                index=opts.index(f.get("result")) if f.get("result") in opts else 3, key=f"rd_res_{key}")
            res = opts[names.index(pick)] if pick in names else None
        if st.button(t("rd_save"), key=f"rd_save_{key}"):
            store.edit_field(f["item_id"], f["field"], f["idx"], st.session_state.get(f"rd_txt_{key}", ""), res)
            st.rerun()


def _card(item: Dict, fields) -> None:
    iid = item["item_id"]
    row = st.container(horizontal=True, vertical_alignment="center")
    label = t("rd_reread") if item.get("read_at") else t("rd_read")
    if row.button(label, key=f"rd_go_{iid}", type="secondary" if item.get("read_at") else "primary"):
        _read(item)
        st.rerun()
    if item.get("read_pages"):
        row.caption(t("rd_pages_sent", pages=", ".join(str(p) for p in item["read_pages"])))
    if st.session_state.get("rd_error"):
        st.error(st.session_state["rd_error"])
    hyps = [f for f in fields if f["field"] == "hypothesis"]
    if hyps:   # H1...Hn jump pills
        pills = st.container(horizontal=True, key=f"rd_pills_{iid}", gap="small")
        for f in hyps:
            pills.button(f"{f.get('label') or 'H'} {RESULT_ICON.get(f.get('result') or '', '')}",
                         key=f"rd_pill_{iid}_{f['idx']}", type="tertiary", on_click=_goto, args=(iid, f.get("page")),
                         help=t("rd_res_" + (f.get("result") or "unclear")) if (f.get("result") or "unclear")
                         in store.RESULTS else None)
    if not fields:
        st.caption(t("rd_not_read"))
    for name in FIELD_ORDER:
        group = [f for f in fields if f["field"] == name]
        if not group:
            continue
        st.markdown(f"**{t('rd_f_' + name)}**" + (f" ({len(group)})" if name in ("hypothesis", "limitation", "future") else ""))
        for f in group:
            _field(item, f, f"{iid}_{name}_{f['idx']}")
    st.divider()
    nk = f"rd_note_{iid}"
    if nk not in st.session_state:
        st.session_state[nk] = item.get("note") or ""
    st.text_area(t("rd_note"), key=nk, height=80, placeholder=t("rd_note_ph"))
    if st.button(t("rd_save"), key=f"rd_note_save_{iid}"):
        store.set_item(iid, note=st.session_state.get(nk, ""))
        st.toast(t("lr_saved"))
    with st.expander(t("rd_links")):
        links_row(item, iid)


# ------------------------------------------------------------------ right pane: the PDF viewer
def _viewer(item: Dict, fields) -> None:
    from core import pdf_view
    iid, path = item["item_id"], pdf_path(item["citekey"])
    n = pdf_view.page_count(str(path)) if path else 0
    if not n:
        st.info(t("ev_no_pdf_file"))
        return
    pk = _pg_key(iid)
    if not 1 <= int(st.session_state.get(pk) or 1) <= n:
        st.session_state[pk] = 1
    bar = st.container(horizontal=True, vertical_alignment="center", key=f"rd_bar_{iid}")
    bar.button("◀", key=f"rd_prev_{iid}", on_click=_step, args=(iid, -1, n), help=t("rd_prev"))
    bar.number_input(t("rd_page_of", n=n), min_value=1, max_value=n, step=1, key=pk, width=130)
    bar.button("▶", key=f"rd_next_{iid}", on_click=_step, args=(iid, 1, n), help=t("rd_next"))
    zk = f"rd_zoom_{iid}"
    if st.session_state.get(zk) not in ZOOMS:
        st.session_state[zk] = 1.4
    bar.segmented_control(t("rd_zoom"), ZOOMS, key=zk, format_func=lambda z: f"{int(z / 1.4 * 100)}%",
                          label_visibility="collapsed")
    term = st.text_input(t("rd_search"), key=f"rd_search_{iid}", placeholder=t("rd_search_ph"),
                         label_visibility="collapsed")   # the placeholder says it; saves a line above the page
    if term and len(term.strip()) >= 2:
        hits = pdf_view.search_pdf(str(path), term)
        if hits:
            row = st.container(horizontal=True, gap="small", key=f"rd_hits_{iid}")
            for h in hits[:20]:
                row.button(f"p.{h['page']} ({h['hits']})", key=f"rd_hit_{iid}_{h['page']}", type="tertiary",
                           on_click=_goto, args=(iid, h["page"]))
        else:
            st.caption(t("rd_search_none"))
    page = int(st.session_state.get(pk) or 1)
    marks = tuple((f["field"], f["quote"]) for f in fields if f.get("quote") and f.get("page") == page)
    shot = _png(str(path), page, marks, float(st.session_state.get(zk) or 1.4), (term or "").strip(),
                path.stat().st_mtime)
    legend = " ".join(f"<span style='background:{pdf_view.HEX[k]}55;padding:0 6px;border-radius:3px'>"
                      f"{t('rd_f_' + k)}</span>" for k in ("motivation", "rq", "hypothesis", "limitation"))
    st.markdown(legend, unsafe_allow_html=True)
    if shot:
        png, found = shot
        missing = [k for k, _ in marks if k not in found]
        if missing:
            st.caption(t("rd_marks_missing", n=len(missing)))
        st.image(png, width="stretch")
    with st.expander(t("rd_drawer")):
        _drawer(item, page)


def _drawer(item: Dict, page: int) -> None:
    from core.pdf_view import page_sentences
    iid = item["item_id"]
    text = db.get_page_text(item["citekey"], page) or ""
    sents = page_sentences(text)
    st.caption(t("rd_drawer_help", page=page))
    pick = st.selectbox(t("rd_pick_sentence"), [""] + sents, key=f"rd_sent_{iid}_{page}",
                        format_func=lambda s: s[:140] + ("…" if len(s) > 140 else "") if s else "—")
    pasted = st.text_area(t("rd_paste"), key=f"rd_paste_{iid}_{page}", height=70)
    names = [t("rd_f_" + f) for f in ADD_FIELDS]   # plain labels (no format_func: AppTest-safe)
    picked = st.selectbox(t("rd_add_to"), names, key=f"rd_addf_{iid}_{page}")
    field = ADD_FIELDS[names.index(picked)] if picked in names else ADD_FIELDS[0]
    if st.button(t("rd_add"), key=f"rd_add_{iid}_{page}", type="primary"):
        sentence = (pasted or "").strip() or pick
        if not sentence:
            st.warning(t("rd_add_empty"))
            return
        from core.verify import verify_quote
        status, _s, vpage = verify_quote(sentence, page, _pages(item["citekey"]))
        on_page = status in ("VERIFIED", "PAGE_FIXED")
        store.add_user_field(iid, field, sentence, vpage or page, sentence if on_page else "")
        st.rerun()


# ------------------------------------------------------------------ page
def _detail(item: Dict) -> None:
    iid = item["item_id"]
    head = st.container(horizontal=True, vertical_alignment="center")
    head.markdown(f"### {item.get('first_author')} ({item.get('year')})")
    star = head.toggle(t("rd_star"), value=bool(item.get("starred")), key=f"rd_star_{iid}")
    if star != bool(item.get("starred")):
        store.set_item(iid, starred=int(star))
        st.rerun()
    sk = f"rd_status_{iid}"
    if st.session_state.get(sk) not in STATUS:
        st.session_state[sk] = item.get("read_status") if item.get("read_status") in STATUS else "unread"
    status = head.segmented_control(t("rd_status_label"), STATUS, key=sk, format_func=lambda s: t("rd_st_" + s),
                                    label_visibility="collapsed")
    if status and status != (item.get("read_status") or "unread"):
        store.set_item(iid, read_status=status)
    st.markdown(f"**{item.get('title')}**  \n{item.get('journal')} · {tier_badge(item)}")
    if item.get("curiosity"):
        st.info(t("rd_curiosity", note=item["curiosity"]))
    if not item.get("citekey") or not pdf_path(item["citekey"]):
        links_row(item, iid)
        with st.container(border=True, key=f"rd_pdf_box_{iid}"):
            st.markdown(t("rd_need_pdf"))
            if item.get("oa_pdf_url"):
                st.markdown(t("rd_oa_link", url=item["oa_pdf_url"]))
                if st.button(t("rd_fetch_oa"), key=f"rd_fetch_{iid}", type="primary"):
                    with st.spinner(t("rd_fetch_oa")):
                        _fetch_oa(item)
                    st.rerun()
            if st.session_state.get(f"rd_error_{iid}"):
                st.error(st.session_state[f"rd_error_{iid}"])
            if not store.get_pref("library_proxy"):
                st.caption(t("rd_proxy_hint"))
            up = st.file_uploader(t("rd_upload"), type=["pdf"], key=f"rd_up_{iid}")
            if up is not None and st.button(t("rd_use_pdf"), key=f"rd_use_{iid}", type="primary"):
                _save_pdf(item, up.getvalue())
                st.rerun()
        return
    fields = store.reader_fields(iid)
    # The zoom buttons also widen the PDF pane: the image always fills its pane, so a sharper render
    # alone did not look bigger (browser walk 04/12). 71% = half / half, 100% = 42 / 58, 128% = 28 / 72.
    split = {1.0: 0.5, 1.4: 0.42, 1.8: 0.28}.get(st.session_state.get(f"rd_zoom_{iid}", 1.4), 0.42)
    left, right = st.columns([split, 1 - split])
    with left:
        with st.container(height=740, key=f"rd_left_{iid}"):
            _card(item, fields)
    with right:
        with st.container(height=740, key=f"rd_right_{iid}"):
            _viewer(item, fields)


def render() -> None:
    page_header("📖", "nav_reader", "rd_caption", step=2, help_page="reader")
    items = store.list_shortlist()
    if not items:
        st.info(t("rd_empty"))
        if st.button(t("rd_go_scout"), key="rd_go_scout", type="primary"):
            go("scout")
        return
    # (the shared status line of page_header already shows these counts: UX walk 2026-12-04)
    marks = {"read": "✅ ", "skimmed": "👀 "}
    labels = {i["item_id"]: (("⭐ " if i.get("starred") else "") + marks.get(i.get("read_status") or "",
                             "📄 " if i.get("citekey") else "○ ")
                             + f"{i.get('first_author')} ({i.get('year')}) · {(i.get('title') or '')[:70]}")
              for i in items}
    # The labels carry status marks (📄 ✅ ⭐) that change after a PDF upload or a read; a changed label can
    # reset the selectbox to the first paper (seen in the browser walk 2026-12-04), so the current paper
    # is also kept in "rd_current", updated only by the user's own choice.
    cur = st.session_state.get("rd_current")
    if cur not in labels:
        # first visit: open the paper the user is most likely to work on (has a PDF, not read yet)
        first = (next((i for i in items if i.get("citekey") and not i.get("read_at")), None)
                 or next((i for i in items if i.get("citekey")), None) or items[0])
        cur = st.session_state.get("rd_pick") if st.session_state.get("rd_pick") in labels else first["item_id"]
        st.session_state["rd_current"] = cur
    st.session_state["rd_pick"] = cur
    pick = st.selectbox(t("rd_pick"), list(labels), format_func=labels.get, key="rd_pick",
                        on_change=lambda: st.session_state.update(rd_current=st.session_state.get("rd_pick")))
    item = store.get_item(pick)
    if item:
        _detail(item)
