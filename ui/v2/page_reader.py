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
from html import escape
from pathlib import Path
from typing import Dict
from urllib.parse import quote_plus

import streamlit as st

import core.db as db
from core import bg_jobs, reader
from core import scout_store as store
from ui.v2 import bg_ui
from ui.v2.common import STEPS, go, help_tip, page_header, t
from ui.v2.components import PAPERS_DIR, open_evidence, pdf_path
from ui.v2.page_scout import _ask, tier_badge

VERIFY_STATUS = {"verified": "VERIFIED", "page_fixed": "PAGE_FIXED", "repaired": "VERIFIED", "likely": "PAGE_FIXED",
                 "paraphrased": "UNVERIFIED"}
ON_PAGE = ("verified", "page_fixed", "repaired")   # the quote is the exact PDF sentence
# FB-91 "Spark" pills: icon + text + colour, never colour alone
RESULT_ICON = {"supported": "✓", "not_supported": "✕", "partial": "◐", "unclear": "?"}
RESULT_COLOR = {"supported": "green", "not_supported": "red", "partial": "orange", "unclear": "gray"}


def result_pill(result: str) -> str:
    """Markdown pill of a hypothesis result, e.g. ':green-badge[✓ Supported]'."""
    res = result if result in RESULT_ICON else "unclear"
    return f":{RESULT_COLOR[res]}-badge[{RESULT_ICON[res]} {t('rd_res_' + res)}]"


def verify_badge(f: Dict) -> str:
    if f.get("edited") and f.get("verify") not in ON_PAGE:
        return f":gray-badge[{t('rd_edited')}]"
    if f.get("verify") == "repaired":
        return f":blue-badge[{t('rd_repaired', page=f.get('page') or '?')}]"   # blue = forest chip (config.toml)
    if f.get("verify") in ON_PAGE:
        return f":blue-badge[{t('rd_verified', page=f.get('page') or '?')}]"
    if f.get("verify") == "likely":
        return f":orange-badge[{t('rd_likely', page=f.get('page') or '?')}]"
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


def _label(item: Dict) -> str:
    return f"{item.get('first_author') or '?'} ({item.get('year') or '?'})"


def _sha(citekey: str) -> str:
    conn = db.get_connection()
    row = conn.execute("SELECT sha256 FROM papers WHERE citekey = ?", (citekey,)).fetchone()
    conn.close()
    return (row[0] if row else "") or ""


def _start_read(items, ref: str, force: bool = False) -> None:
    """Read one or more papers with AI in a background job (UX review 04/12, issue 1): the page stays
    usable, a card shows progress and a Cancel button (checked between two papers)."""
    sink: Dict = {}

    def on_status(code, params=None):   # which free model is being tried
        if sink.get("job") is not None:
            sink["job"].log(code, **(params or {}))

    ask = _ask(on_status, grounded=True)
    if ask is None:
        st.session_state["rd_error"] = t("rd_no_llm")
        return
    work_list = []
    for item in items:   # the PDF text and outline are read here, in the page's thread
        path = pdf_path(item["citekey"])
        work_list.append((item, _pages(item["citekey"]), reader.read_toc(str(path)) if path else [],
                          _sha(item["citekey"])))

    def work(job):
        sink["job"] = job
        ok = failed = 0
        for k, (item, pages, toc, sha) in enumerate(work_list):
            if job.cancelled():
                break
            job.step(k, _label(item))
            try:
                cached = None if force else store.cache_get(sha, reader.READER_PROMPT_VERSION)
                if cached:   # read before with this prompt: no AI call (04/12 stability review)
                    out = {"fields": cached["fields"], "pages_sent": cached["pages_sent"], "model": cached["model_id"]}
                    job.log("rd_item_cached", paper=_label(item), model=cached["model_id"])
                else:
                    out = reader.read_paper(pages, item.get("title") or "", ask, toc, item.get("curiosity") or "")
                    store.cache_put(sha, reader.READER_PROMPT_VERSION, out.get("model") or "", out["fields"],
                                    out["pages_sent"])
                store.save_reader(item["item_id"], out["fields"], out.get("model") or "")
                store.set_item(item["item_id"], read_at=datetime.now().isoformat(timespec="seconds"),
                               read_pages=out["pages_sent"], read_model=out.get("model") or "")
                ok += 1
                ver = sum(1 for f in out["fields"] if f.get("verify") in ON_PAGE)
                job.log("rd_item_done", paper=_label(item), n=len(out["fields"]), ok=ver)
            except Exception as e:  # noqa: BLE001 - one paper failing must not stop the others
                failed += 1
                job.log("rd_item_failed", paper=_label(item), err=str(e)[:300])
            job.step(k + 1, "")
        return {"ok": ok, "failed": failed}

    st.session_state.pop("rd_error", None)
    st.session_state["rd_job"] = bg_jobs.start("read", ref, len(work_list), work)


def _follow_read() -> bool:
    """Progress card of the running AI read (also after a browser refresh). True while it runs."""
    jid = st.session_state.get("rd_job")
    if not jid:
        job = bg_jobs.active("read")
        if job is None:
            return False
        jid = st.session_state["rd_job"] = job["job_id"]
    job = bg_ui.monitor(jid, "read")
    if job and job["status"] == "running":
        return True
    st.session_state.pop("rd_job", None)
    if job:
        bg_ui.result_note(job)
        for ev in job.get("log") or []:
            if ev.get("code") == "rd_item_failed":
                st.error(bg_ui.log_line(ev))
    return False


def _oa_locations(item: Dict):
    """All open-access PDF links of the paper from OpenAlex (one singleton call, free), repositories first."""
    from core import openalex as oa
    from core.discovery import oa_locations
    from ui.v2.page_scout import _openalex_key
    try:
        work = oa.get_work(oa.Client(_openalex_key()), item["item_id"], select="id,locations")
    except Exception:  # noqa: BLE001 - without the list the best OA link is still tried
        return []
    return oa_locations(work or {})


def _fetch_oa(item: Dict) -> None:
    """Legal open-access copies only: every OpenAlex OA location, repositories before the publisher
    (no paid content download). On failure the page shows the calm two-step fallback."""
    import tempfile

    from core.discovery import download_pdf
    with tempfile.TemporaryDirectory() as tmp:
        res = download_pdf({"oa_pdf_url": item.get("oa_pdf_url"), "openalex_id": item["item_id"],
                            "pdf_locations": _oa_locations(item),
                            "doi": item.get("doi"), "title": item.get("title"), "year": item.get("year"),
                            "first_author": item.get("first_author")}, tmp, allow_paid=False)
        if res.get("ok"):
            _save_pdf(item, Path(res["path"]).read_bytes())
            st.session_state.pop(f"rd_error_{item['item_id']}", None)
        else:
            st.session_state[f"rd_error_{item['item_id']}"] = res.get("error") or "?"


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
    pill = result_pill(f.get("result") or "") + " " if f["field"] == "hypothesis" else ""
    c1.markdown(f"{label}{pill}{f.get('text') or ''}")
    if f.get("quote"):   # FB-91: the verbatim quote in a serif frame with a forest edge (style_v2.css)
        c1.container(key=f"rd_quote_{key}").caption(f"“{f['quote']}”")
    if f["field"] != "method":
        # one compact button = check status + page (a separate badge was cut off in the narrow column,
        # browser walk 04/12); the full status is in the tooltip
        if f.get("page"):
            status = verify_badge(f).split("[", 1)[-1].rstrip("]")
            if f.get("verify") not in ON_PAGE + ("likely",):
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


def _card(item: Dict, fields, busy: bool = False) -> None:
    iid = item["item_id"]
    if item.get("curiosity"):   # the student's own question, right above the card (UX review 04/12)
        st.info(t("rd_curiosity", note=item["curiosity"]))
    row = st.container(horizontal=True, vertical_alignment="center")
    label = t("rd_reread") if item.get("read_at") else t("rd_read")
    if row.button(label, key=f"rd_go_{iid}", type="secondary" if item.get("read_at") else "primary", disabled=busy,
                  help=t("rd_busy") if busy else (t("rd_reextract_help") if item.get("read_at") else None)):
        _start_read([item], iid, force=bool(item.get("read_at")))   # "Re-extract" asks the AI again
        st.rerun()
    todo = [i for i in store.list_shortlist() if i.get("citekey") and not i.get("read_at") and pdf_path(i["citekey"])]
    if len(todo) >= 2 and row.button(t("rd_read_all", n=len(todo)), key=f"rd_go_all_{iid}", disabled=busy,
                                     help=t("rd_read_all_help")):
        _start_read(todo, "all")
        st.rerun()
    if item.get("read_pages"):
        row.caption(t("rd_pages_sent", pages=", ".join(str(p) for p in item["read_pages"]))
                    + (f" · {t('rd_model', model=item['read_model'])}" if item.get("read_model") else ""))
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
    # search sits in the same bar (UX review 04/12: the PDF page must start in the upper third of the screen)
    term = bar.text_input(t("rd_search"), key=f"rd_search_{iid}", placeholder=t("rd_search_ph"),
                          label_visibility="collapsed")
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
    if shot:
        png, found = shot
        st.image(png, width="stretch")
        missing = [k for k, _ in marks if k not in found]
        if missing:
            st.caption(t("rd_marks_missing", n=len(missing)))
    st.markdown(legend, unsafe_allow_html=True)   # under the page, so the page itself starts higher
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
PANE_H = 680   # fixed height of the two panes (UX review 04/12: fits a 1080p laptop under the header row)


def _head(item: Dict, row, row2) -> None:
    """Key toggle (top row, next to the picker); read-status pills, the Cite / Links popover and the tier pill
    (second row). FB-91: at most two rows, so the PDF page still starts high on a laptop."""
    iid = item["item_id"]
    star = row.toggle(t("rd_star"), value=bool(item.get("starred")), key=f"rd_star_{iid}")
    if star != bool(item.get("starred")):
        store.set_item(iid, starred=int(star))
        st.rerun()
    sk = f"rd_status_{iid}"
    if st.session_state.get(sk) not in STATUS:
        st.session_state[sk] = item.get("read_status") if item.get("read_status") in STATUS else "unread"
    status = row2.segmented_control(t("rd_status_label"), STATUS, key=sk, format_func=lambda s: t("rd_st_" + s),
                                   label_visibility="collapsed")
    if status and status != (item.get("read_status") or "unread"):
        store.set_item(iid, read_status=status)
    with row2.popover(t("rd_cite_links"), key=f"rd_cite_{iid}"):
        links_row(item, iid)
    row2.markdown(tier_badge(item), width="content")


def _pdf_fallback(item: Dict, err) -> None:
    """UX review 04/12 (issue 4): a calm two-step row instead of an HTTP error. Step 1 opens the PDF in the
    student's own browser (publishers that refuse scripts serve people), step 2 takes the saved file."""
    iid = item["item_id"]
    if err:
        st.markdown(f":orange[{t('rd_blocked')}]", help=t("rd_blocked_help", error=err))
    row = st.container(horizontal=True, key=f"rd_fb_{iid}")
    url = item.get("oa_pdf_url") or (f"https://doi.org/{item['doi']}" if item.get("doi") else "")
    if url:
        row.link_button(t("rd_open_browser"), url)
    proxy = store.get_pref("library_proxy")
    if proxy and item.get("doi"):
        row.link_button(t("rd_link_library"), proxy + f"https://doi.org/{item['doi']}")
    if not proxy:
        st.caption(t("rd_proxy_hint"))
    up = st.file_uploader(t("rd_drop_pdf"), type=["pdf"], key=f"rd_up_{iid}")
    if up is not None:   # saved as soon as it is dropped: no extra button
        _save_pdf(item, up.getvalue())
        st.session_state.pop(f"rd_error_{iid}", None)
        st.rerun()


def _detail(item: Dict, busy: bool = False) -> None:
    iid = item["item_id"]
    st.caption(f"**{item.get('title')}** · {item.get('journal')}")   # the tier pill is in the header (FB-91)
    if not item.get("citekey") or not pdf_path(item["citekey"]):
        if item.get("curiosity"):
            st.info(t("rd_curiosity", note=item["curiosity"]))
        with st.container(border=True, key=f"rd_pdf_box_{iid}"):
            st.markdown(t("rd_need_pdf"))
            err = st.session_state.get(f"rd_error_{iid}")
            if item.get("oa_pdf_url") and not err:
                st.caption(t("rd_oa_try"))
                if st.button(t("rd_fetch_oa"), key=f"rd_fetch_{iid}", type="primary"):
                    with st.spinner(t("rd_fetch_oa")):
                        _fetch_oa(item)
                    st.rerun()
            _pdf_fallback(item, err)
        return
    fields = store.reader_fields(iid)
    # The zoom buttons also widen the PDF pane: the image always fills its pane, so a sharper render
    # alone did not look bigger (browser walk 04/12). 71% = half / half, 100% = 42 / 58, 128% = 28 / 72.
    split = {1.0: 0.5, 1.4: 0.42, 1.8: 0.28}.get(st.session_state.get(f"rd_zoom_{iid}", 1.4), 0.42)
    left, right = st.columns([split, 1 - split])
    with left:
        with st.container(height=PANE_H, key=f"rd_left_{iid}"):
            _card(item, fields, busy)
    with right:
        with st.container(height=PANE_H, key=f"rd_right_{iid}"):
            _viewer(item, fields)


def render() -> None:
    # Compact header (UX review 04/12): no stepper (the sidebar already navigates), no caption line, one row
    # with the paper picker, Key toggle, read-status pills and a Cite / Links popover, so the PDF page
    # starts in the upper third of a laptop screen.
    st.html("<style>[data-testid='stMainBlockContainer']{padding-top:3.6rem}</style>")
    items = store.list_shortlist()
    if not items:
        page_header("📖", "nav_reader", "rd_caption", step=2, help_page="reader")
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
    head = st.container(key="rd_head")
    row = head.container(horizontal=True, vertical_alignment="center", key="rd_head_top")
    row2 = head.container(horizontal=True, vertical_alignment="center", key="rd_head_bottom")
    row.markdown(f"**{t('nav_reader')}**", width="content")
    pick = row.selectbox(t("rd_pick"), list(labels), format_func=labels.get, key="rd_pick",
                         label_visibility="collapsed", width=420,
                         on_change=lambda: st.session_state.update(rd_current=st.session_state.get("rd_pick")))
    item = store.get_item(pick)
    if item:
        _head(item, row, row2)
    # FB-91: a static step pill (the sidebar navigates; no clickable stepper here)
    row.html(f'<span class="rez-step-pill"><b>2</b>{escape(t("step_short_reader"))} · 2/{STEPS}</span>',
             width="content")
    with row:
        help_tip("help_page_reader", "page_reader")
    busy = _follow_read()
    if item:
        _detail(item, busy)
