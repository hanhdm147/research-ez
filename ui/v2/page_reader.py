"""Screen 3 of Research EZ Scout: Key Paper Reader (Package C1).

Project-scoped PDF reader and multi-table synthesis matrix (`4 fixed + n custom` columns, `1 <= n <= 16`).
Strictly zero automatic AI calls on open (`0 token AI` in Package C1).

Layout (`1366x768` optimized):
  - Compact 1-row top bar: Project selector (synced with Section 2) + `(?)` help tip on the left;
    2-tab horizontal switcher (`Read paper` | `Synthesis tables (k)`) on the right.
  - Guided empty states when no project exists or the selected project has no local PDF files yet.
  - Tab `Synthesis tables`: 1-row table management bar, modal/expander column configurator (`4 + n`),
    quick 1-click preset empty state (`TCCM 4+6`, `Quantitative 4+7`, `Custom 4+n`),
    inline `st.data_editor` with locked fixed columns 1..4, and UTF-8-SIG CSV / `.xlsx` exports.
  - Tab `Read paper`: 1-row paper + active table + status + `⭐ Key paper` + mode toggle (`Manual reading` |
    `Chat with REZC Team`), paired with the scrollable PDF.js viewer.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus
from uuid import uuid4

import pandas as pd
import streamlit as st
from pydantic import BaseModel

import core.db as db
from components.pdf_annotator import render_pdf_annotator
from core import library_storage as library
from core import llm_speed_guard as speed
from core import reader
from core import reader_matrix_store as mstore
from core import scout_store as store
from services import reader_team_graph as team
from ui.v2 import scout_chat
from ui.v2.common import STEPS, empty_state, go, help_tip, lang, open_view, t
from ui.v2.components import PAPERS_DIR, pdf_path
from ui.v2.i18n import VI, ZH
from ui.v2.page_scout import _ask, _ask_safe, tier_badge

VERIFY_STATUS = {
    "verified": "VERIFIED",
    "page_fixed": "PAGE_FIXED",
    "repaired": "VERIFIED",
    "likely": "PAGE_FIXED",
    "paraphrased": "UNVERIFIED",
}
ON_PAGE = ("verified", "page_fixed", "repaired")
RESULT_ICON = {"supported": "✓", "not_supported": "✕", "partial": "◐", "unclear": "?"}
RESULT_COLOR = {"supported": "green", "not_supported": "red", "partial": "orange", "unclear": "gray"}

STATUS = ("unread", "skimmed", "read")
FIELD_ORDER = ("motivation", "rq", "method", "hypothesis", "limitation", "future")
ADD_FIELDS = ("motivation", "rq", "hypothesis", "limitation", "future")
PANE_H = 680
EXPAND_KEY = "rd_expanded"
# Plain rules, no :has(): page-wide :has() rules are slow while PDF.js is drawing (see ui/v2/style_v2.py).
EXPANDED_CSS = """<style>
[data-testid="stSidebar"], [data-testid="stHeader"], [data-testid="stSidebarCollapsedControl"],
.st-key-rd_head { display: none !important; }
[data-testid="stLayoutWrapper"]:has(> .st-key-rd_head) { display: none !important; }
[data-testid="stMainBlockContainer"] { padding-top: 8px !important; }
.st-key-rd_read_workspace :is([class*="st-key-rm_pdf_annotator_"], .rezc-pdf-annotator) {
  height: max(420px, calc(100dvh - 76px)) !important;
}
</style>"""


def result_pill(result: str) -> str:
    """Markdown pill of a hypothesis result, e.g. ':green-badge[✓ Supported]'."""
    res = result if result in RESULT_ICON else "unclear"
    return f":{RESULT_COLOR[res]}-badge[{RESULT_ICON[res]} {t('rd_res_' + res)}]"


def verify_badge(f: Dict[str, Any]) -> str:
    if f.get("edited") and f.get("verify") not in ON_PAGE:
        return f":gray-badge[{t('rd_edited')}]"
    if f.get("verify") == "repaired":
        return f":blue-badge[{t('rd_repaired', page=f.get('page') or '?')}]"
    if f.get("verify") in ON_PAGE:
        return f":blue-badge[{t('rd_verified', page=f.get('page') or '?')}]"
    if f.get("verify") == "likely":
        return f":orange-badge[{t('rd_likely', page=f.get('page') or '?')}]"
    return f":orange-badge[{t('rd_paraphrased')}]"


# ------------------------------------------------------------------ PDF & legacy helpers
def _paper_pdf(item: Dict[str, Any]) -> Optional[Path]:
    if resolved := item.get("resolved_pdf_path"):
        path = Path(resolved)
        if path.is_file():
            return path
    if managed := item.get("pdf_path"):
        path = Path(managed)
        if path.is_file():
            return path
    if citekey := item.get("citekey"):
        return pdf_path(citekey)
    return None


def _sha(citekey: str) -> str:
    conn = db.get_connection()
    row = conn.execute("SELECT sha256 FROM papers WHERE citekey = ?", (citekey,)).fetchone()
    conn.close()
    return (row[0] if row else "") or ""


def _index_pdf(item: Dict[str, Any], path: Path, citekey: str, digest: str, *, preserve_paper: bool = False) -> None:
    from core.ingest import ingest_pdf

    ingest_pdf(str(path), citekey, preserve_paper=preserve_paper)
    db.save_paper_meta(
        citekey,
        item.get("first_author") or "",
        item.get("year"),
        item.get("title") or "",
        item.get("doi") or "",
        digest,
        "openalex",
        item.get("journal") or "",
        item.get("authors") or "",
        original_path=str(path.resolve()),
    )
    store.set_item(item["item_id"], citekey=citekey)


def _index_managed_pdf(item: Dict[str, Any], path: Path) -> Dict[str, Any]:
    digest = item.get("pdf_sha256")
    if not digest and path.is_file():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if not digest:
        return item
    citekey = item.get("citekey") or store.make_citekey(item, db.existing_citekeys())
    if _sha(citekey) != digest:
        _index_pdf(item, path, citekey, digest, preserve_paper=True)
    return {**item, "citekey": citekey}


def _pages(citekey: str) -> Dict[int, str]:
    conn = db.get_connection()
    rows = conn.execute(
        "SELECT page_number, text FROM pages WHERE citekey = ? ORDER BY page_number",
        (citekey,),
    ).fetchall()
    conn.close()
    return {n: txt or "" for n, txt in rows}


def _oa_locations(item: Dict[str, Any]) -> list:
    """Open-access PDF links of a paper from OpenAlex (kept for Library/Reader compatibility)."""
    from core import openalex as oa
    from core.discovery import oa_locations
    from ui.v2.page_scout import _openalex_key

    try:
        work = oa.get_work(oa.Client(_openalex_key()), item["item_id"], select="id,locations")
    except Exception:  # noqa: BLE001
        return []
    return oa_locations(work or {})


def download_oa(item: Dict[str, Any]):
    """Use the Reader's legal OA download chain and return `(bytes, error)`."""
    import tempfile

    from core.discovery import download_pdf

    with tempfile.TemporaryDirectory() as tmp:
        res = download_pdf(
            {
                "oa_pdf_url": item.get("oa_pdf_url"),
                "openalex_id": item["item_id"],
                "pdf_locations": _oa_locations(item),
                "doi": item.get("doi"),
                "title": item.get("title"),
                "year": item.get("year"),
                "first_author": item.get("first_author"),
            },
            tmp,
            allow_paid=False,
        )
        if res.get("ok"):
            return Path(res["path"]).read_bytes(), None
        return None, res.get("error") or "?"


def pdf_browser_links(row, item: Dict[str, Any]) -> None:
    """Offer the OA or DOI URL and the Reader's configured EZproxy link."""
    url = item.get("oa_pdf_url") or (f"https://doi.org/{item['doi']}" if item.get("doi") else "")
    if url:
        row.link_button(t("rd_open_browser"), url, key=f"rd_pdf_browser_{item['item_id']}")
    proxy = store.get_pref("library_proxy")
    if proxy and item.get("doi"):
        row.link_button(
            t("rd_link_library"),
            proxy + f"https://doi.org/{item['doi']}",
            key=f"rd_pdf_proxy_{item['item_id']}",
        )
    if not proxy:
        st.caption(t("rd_proxy_hint"))


def links_row(item: Dict[str, Any], key: str) -> None:
    """DOI, Google Scholar, optional library proxy link, and APA 7 citation."""
    from core.framing import apa7

    row = st.container(horizontal=True, key=f"rd_links_{key}")
    if item.get("doi"):
        doi_url = f"https://doi.org/{item['doi']}"
        row.link_button(t("rd_link_doi"), doi_url, key=f"rd_doi_btn_{key}")
        proxy = store.get_pref("library_proxy")
        if proxy:
            row.link_button(t("rd_link_library"), proxy + doi_url, key=f"rd_proxy_btn_{key}")
    row.link_button(
        t("rd_link_scholar"),
        "https://scholar.google.com/scholar?q=" + quote_plus(item.get("title") or ""),
        key=f"rd_scholar_btn_{key}",
    )
    st.caption(t("rd_apa"))
    st.code(apa7(item), language=None, wrap_lines=True)


# ------------------------------------------------------------------ PDF viewer state & rendering
def _pg_key(item_id: str) -> str:
    return f"rd_pg_{item_id}"


def _goto_page(item_id: str, page: int, quote: str = "") -> None:
    st.session_state[_pg_key(item_id)] = page
    st.session_state[f"rd_jump_{item_id}"] = {
        "nonce": uuid4().hex, "page_num": page, "quote_text": quote,
    }


@st.cache_data(show_spinner=False, max_entries=48)
def _pdf_page_ratios(path: str, mtime: float) -> list[float]:
    import pymupdf

    try:
        with pymupdf.open(path) as doc:
            return [page.rect.height / page.rect.width for page in doc]
    except (RuntimeError, ValueError, OSError):
        return []


@st.cache_data(show_spinner=False, max_entries=48)
def _pdf_bookmarks(path: str, mtime: float) -> list[tuple[int, str, int]]:
    return reader.read_toc(path)


def _pdf_outline(path: Path, total: int, fields: list[dict]) -> list[dict]:
    bookmarks = _pdf_bookmarks(str(path), path.stat().st_mtime)
    outline = [
        {"level": level, "title": title, "page": page, "anchor": title}
        for level, title, page in bookmarks
        if title.strip() and 1 <= page <= total
    ]
    if outline:
        return outline
    return [
        {"level": 1, "title": row["label"] or f"H{row['idx'] + 1}", "page": row["page"],
         "anchor": row["quote"] if row["verify"] in ON_PAGE else ""}
        for row in fields
        if row["field"] == "hypothesis" and row["page"] and 1 <= row["page"] <= total
    ]


@st.cache_data(show_spinner=False, max_entries=48)
def _pdf_search(path: str, term: str, mtime: float) -> list[dict]:
    from core.pdf_view import search_pdf

    return search_pdf(path, term)


def _pdf_toolbar(bar, iid: str, total: int) -> dict:
    pk = _pg_key(iid)
    zoom_key = f"rd_zoom_percent_{iid}"
    fit_key = f"rd_fit_width_{iid}"
    zoom = st.session_state.get(zoom_key, 100)
    shown_zoom = 100 if st.session_state.get(fit_key, True) else zoom

    def step_zoom(delta: int) -> None:
        st.session_state[zoom_key] = min(200, max(50, shown_zoom + delta))
        st.session_state[fit_key] = False

    bar.number_input(
        t("rd_page_of", n=total), min_value=1, max_value=total, step=1, key=pk, width=96,
        label_visibility="collapsed", on_change=lambda: _goto_page(iid, st.session_state[pk]),
    )
    bar.caption(f"/ {total}", width="content")
    bar.button("−", key=f"rd_zoom_out_{iid}", help=t("rd_zoom_out"),
               disabled=shown_zoom <= 50, on_click=step_zoom, args=(-10,))
    bar.caption(f"{shown_zoom}%", width="content")
    bar.button("+", key=f"rd_zoom_in_{iid}", help=t("rd_zoom_in"),
               disabled=shown_zoom >= 200, on_click=step_zoom, args=(10,))
    fit_width = bar.toggle(t("rd_fit_width"), value=True, key=fit_key, persist_state="session")
    panel_open = bar.toggle(t("rd_pdf_panel"), value=False, key=f"rd_pdf_panel_{iid}", persist_state="session")
    return {"zoom_percent": zoom, "fit_width": fit_width, "panel_open": panel_open}


def _expand_button(bar) -> None:
    """One button hides the sidebar and the top bar; the same button brings them back."""
    expanded = bool(st.session_state.get(EXPAND_KEY))
    bar.button(
        "", key="rd_expand", icon=f":material/zoom_{'in' if expanded else 'out'}_map:",
        help=t("rd_restore" if expanded else "rd_expand"),
        on_click=st.session_state.update, args=({EXPAND_KEY: not expanded},),
    )
    if expanded:
        st.html(EXPANDED_CSS)


def _pdf_navigation(bar, item: dict, path: Path, total: int, fields: list[dict]) -> None:
    iid = item["item_id"]
    term = bar.text_input(t("rd_search"), key=f"rd_search_{iid}", placeholder=t("rd_search_ph"),
                          label_visibility="collapsed", width=210).strip()
    if len(term) >= 2:
        hits = _pdf_search(str(path), term, path.stat().st_mtime)
        if hits:
            row = st.container(horizontal=True, gap="small", key=f"rd_hits_{iid}")
            for hit in hits[:20]:
                page = hit["page"]
                row.button(f"p.{page} ({hit['hits']})", key=f"rd_hit_{iid}_{page}", type="tertiary",
                           on_click=_goto_page, args=(iid, page, term))
        else:
            st.caption(t("rd_search_none"))

    if fields:
        with st.expander(t("rd_evidence_cards"), key=f"rd_evidence_cards_{iid}"):
            for field in fields:
                kind, idx, page = field["field"], field["idx"], field["page"]
                prefix = f"H{idx + 1} · " if kind == "hypothesis" else ""
                st.markdown(f"**{t('rd_f_' + kind)}** · {escape(field['text'])}")
                if page and 1 <= page <= total:
                    label = verify_badge(field) if field["verify"] in ON_PAGE else f"p.{page}"
                    st.button(prefix + label, key=f"rd_field_jump_{iid}_{kind}_{idx}", type="tertiary",
                              on_click=_goto_page, args=(iid, page, field["quote"]))


def _page_text_card(item: dict, page: int) -> None:
    from core.pdf_view import page_sentences

    iid = item["item_id"]
    citekey = item.get("citekey")
    with st.expander(t("rd_drawer"), key=f"rd_drawer_{iid}", on_change="rerun") as drawer:
        if not drawer.open or not citekey:
            return
        text = _pages(citekey).get(page, "")
        sentences = page_sentences(text)
        st.caption(t("rd_drawer_help", page=page))
        selected = st.selectbox(t("rd_pick_sentence"), sentences, index=None, key=f"rd_sentence_{iid}_{page}")
        pasted = st.text_area(t("rd_paste"), key=f"rd_paste_{iid}_{page}")
        field = st.selectbox(t("rd_add_to"), ADD_FIELDS, key=f"rd_add_to_{iid}",
                             format_func=lambda kind: t("rd_f_" + kind))
        if st.button(t("rd_add"), key=f"rd_add_{iid}"):
            excerpt = (pasted or selected or "").strip()
            if not excerpt:
                st.warning(t("rd_add_empty"))
                return
            normalized = " ".join(re.sub(r"-\n(?=[a-z])", "", text).split())
            quote = excerpt if " ".join(excerpt.split()) in normalized else ""
            store.add_user_field(iid, field, excerpt, page, quote)
            st.rerun()


# ------------------------------------------------------------------ Matrix presets & state helpers
def _fixed_labels() -> Dict[str, str]:
    return {
        "stt": t("rm_fixed_1"),
        "title": t("rm_fixed_2"),
        "author_year": t("rm_fixed_3"),
        "journal": t("rm_fixed_4"),
    }


def _preset_columns_for_mode(mode: str, count: Optional[int] = None) -> List[Dict[str, Any]]:
    if mode in ("tccm", "quant"):
        codes = mstore.preset_column_codes(mode)
        cols = [
            {
                "id": None,
                "name": t(f"rm_preset_{code}"),
                "ai_hint": "",
                "color_hex": mstore.pastel_color_for(idx),
            }
            for idx, code in enumerate(codes)
        ]
        if count is None:
            return cols
        n = max(mstore.MIN_CUSTOM_COLS, min(mstore.MAX_CUSTOM_COLS, int(count)))
        if n <= len(cols):
            return cols[:n]
        for extra_idx in range(len(cols), n):
            cols.append(
                {
                    "id": None,
                    "name": t("rm_custom_col_default", k=extra_idx + 1),
                    "ai_hint": "",
                    "color_hex": mstore.pastel_color_for(extra_idx),
                }
            )
        return cols

    n = max(mstore.MIN_CUSTOM_COLS, min(mstore.MAX_CUSTOM_COLS, int(count or 4)))
    return [
        {
            "id": None,
            "name": t("rm_custom_col_default", k=idx + 1),
            "ai_hint": "",
            "color_hex": mstore.pastel_color_for(idx),
        }
        for idx in range(n)
    ]


def _default_table_name(project_name: str, existing_count: int) -> str:
    return t("rm_default_table_name", k=existing_count + 1, project=project_name)


def _table_option_label(tbl: Dict[str, Any]) -> str:
    return t("rm_table_option", name=tbl["name"], n=tbl.get("column_count", 0))


def _active_table_key(project_id: int) -> str:
    return f"rm_active_table_{project_id}"


def _sync_active_table(project_id: int, tables: List[Dict[str, Any]]) -> Optional[int]:
    if not tables:
        st.session_state.pop(_active_table_key(project_id), None)
        return None
    valid_ids = [int(tb["id"]) for tb in tables]
    cur = st.session_state.get(_active_table_key(project_id))
    if cur not in valid_ids:
        cur = valid_ids[0]
        st.session_state[_active_table_key(project_id)] = cur
    return int(cur)


def _open_library_for_project(project_id: Optional[int]) -> None:
    if project_id is not None:
        st.session_state["ls_scope"] = int(project_id)
        open_view("scout_library", {"ls_scope": int(project_id)})
    else:
        go("scout_library")


def _safe_filename(name: str, ext: str) -> str:
    slug = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (name or "matrix").strip()).strip(" ._") or "matrix"
    return f"{slug[:60]}.{ext}"


# ------------------------------------------------------------------ Matrix form (Create / Edit columns)
def _init_builder_state(
    project: Dict[str, Any],
    tables: List[Dict[str, Any]],
    *,
    action: str,
    mode: str = "tccm",
    table_id: Optional[int] = None,
) -> None:
    pid = int(project["id"])
    st.session_state[f"rm_builder_open_{pid}"] = action  # "create" | "edit"
    st.session_state.pop(f"rm_builder_err_{pid}", None)
    if action == "edit" and table_id is not None:
        full = mstore.get_matrix_table(table_id)
        if full:
            cols = full["columns"]
            st.session_state[f"rm_b_table_id_{pid}"] = int(table_id)
            st.session_state[f"rm_b_name_{pid}"] = full["name"]
            st.session_state[f"rm_b_mode_{pid}"] = "custom"
            st.session_state[f"rm_b_n_{pid}"] = len(cols)
            for idx in range(mstore.MAX_CUSTOM_COLS):
                if idx < len(cols):
                    st.session_state[f"rm_b_cid_{pid}_{idx}"] = int(cols[idx]["id"])
                    st.session_state[f"rm_b_cname_{pid}_{idx}"] = cols[idx]["name"]
                    st.session_state[f"rm_b_chint_{pid}_{idx}"] = cols[idx].get("ai_hint") or ""
                    st.session_state[f"rm_b_ccolor_{pid}_{idx}"] = cols[idx]["color_hex"]
                else:
                    st.session_state[f"rm_b_cid_{pid}_{idx}"] = None
                    st.session_state[f"rm_b_cname_{pid}_{idx}"] = t("rm_custom_col_default", k=idx + 1)
                    st.session_state[f"rm_b_chint_{pid}_{idx}"] = ""
                    st.session_state[f"rm_b_ccolor_{pid}_{idx}"] = mstore.pastel_color_for(idx)
            return

    preset = _preset_columns_for_mode(mode)
    st.session_state[f"rm_b_table_id_{pid}"] = None
    st.session_state[f"rm_b_name_{pid}"] = _default_table_name(project["name"], len(tables))
    st.session_state[f"rm_b_mode_{pid}"] = mode
    st.session_state[f"rm_b_n_{pid}"] = len(preset)
    for idx in range(mstore.MAX_CUSTOM_COLS):
        st.session_state[f"rm_b_cid_{pid}_{idx}"] = None
        if idx < len(preset):
            st.session_state[f"rm_b_cname_{pid}_{idx}"] = preset[idx]["name"]
            st.session_state[f"rm_b_chint_{pid}_{idx}"] = preset[idx]["ai_hint"]
            st.session_state[f"rm_b_ccolor_{pid}_{idx}"] = preset[idx]["color_hex"]
        else:
            st.session_state[f"rm_b_cname_{pid}_{idx}"] = t("rm_custom_col_default", k=idx + 1)
            st.session_state[f"rm_b_chint_{pid}_{idx}"] = ""
            st.session_state[f"rm_b_ccolor_{pid}_{idx}"] = mstore.pastel_color_for(idx)


def _apply_mode_preset_on_change(pid: int) -> None:
    mode = st.session_state.get(f"rm_b_mode_{pid}") or "tccm"
    preset = _preset_columns_for_mode(mode)
    st.session_state[f"rm_b_n_{pid}"] = len(preset)
    for idx, col in enumerate(preset):
        st.session_state[f"rm_b_cname_{pid}_{idx}"] = col["name"]
        st.session_state[f"rm_b_chint_{pid}_{idx}"] = col["ai_hint"]
        st.session_state[f"rm_b_ccolor_{pid}_{idx}"] = col["color_hex"]


def _render_matrix_builder(project: Dict[str, Any]) -> None:
    pid = int(project["id"])
    action = st.session_state.get(f"rm_builder_open_{pid}")
    if action not in ("create", "edit"):
        return

    title_str = t("rm_form_edit_title") if action == "edit" else t("rm_form_create_title")
    with st.container(border=True, key=f"pf_rm_builder_{pid}"):
        head = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key=f"rm_bh_{pid}")
        head.markdown(f"#### {title_str}")
        if head.button(t("rm_btn_cancel"), key=f"rm_b_cancel_top_{pid}"):
            st.session_state.pop(f"rm_builder_open_{pid}", None)
            st.rerun()

        top1, top2, top3 = st.columns([0.42, 0.36, 0.22], vertical_alignment="bottom")
        top1.text_input(t("rm_table_name_label"), key=f"rm_b_name_{pid}")
        mode_labels = {
            "tccm": t("rm_tpl_tccm"),
            "quant": t("rm_tpl_quant"),
            "custom": t("rm_tpl_custom"),
        }
        if st.session_state.get(f"rm_b_mode_{pid}") not in mode_labels:
            st.session_state[f"rm_b_mode_{pid}"] = "tccm"
        top2.selectbox(
            t("rm_mode_label"),
            list(mode_labels),
            format_func=mode_labels.__getitem__,
            key=f"rm_b_mode_{pid}",
            on_change=_apply_mode_preset_on_change,
            args=(pid,),
        )
        top3.number_input(
            t("rm_col_count_label"),
            min_value=mstore.MIN_CUSTOM_COLS,
            max_value=mstore.MAX_CUSTOM_COLS,
            step=1,
            key=f"rm_b_n_{pid}",
            help=t("rm_col_count_note"),
        )

        fixed_badges = " · ".join(
            f":gray-badge[🔒 {t(f'rm_fixed_{k}')}]" for k in (1, 2, 3, 4)
        )
        st.caption(f"{t('rm_fixed_badges_label')} {fixed_badges}  ·  *{t('rm_col_count_note')}*")

        n_cols = int(st.session_state.get(f"rm_b_n_{pid}") or 6)
        n_cols = max(mstore.MIN_CUSTOM_COLS, min(mstore.MAX_CUSTOM_COLS, n_cols))

        with st.container(key=f"rm_b_rows_{pid}"):
            for idx in range(n_cols):
                order_num = 5 + idx
                color_hex = st.session_state.get(f"rm_b_ccolor_{pid}_{idx}") or mstore.pastel_color_for(idx)
                if f"rm_b_cname_{pid}_{idx}" not in st.session_state:
                    st.session_state[f"rm_b_cname_{pid}_{idx}"] = t("rm_custom_col_default", k=idx + 1)
                c_ord, c_dot, c_name, c_hint = st.columns([0.08, 0.06, 0.38, 0.48], vertical_alignment="center")
                c_ord.markdown(f"**#{order_num}**")
                c_dot.html(
                    f"<span title='{escape(color_hex)}' style='display:inline-block;width:18px;height:18px;"
                    f"border-radius:50%;background:{escape(color_hex)};border:1px solid rgba(15,23,42,0.22);"
                    f"vertical-align:middle'></span>"
                )
                c_name.text_input(
                    t("rm_col_name_label", order=order_num),
                    key=f"rm_b_cname_{pid}_{idx}",
                    label_visibility="collapsed",
                    placeholder=t("rm_col_name_label", order=order_num),
                )
                c_hint.text_input(
                    t("rm_col_hint_label"),
                    key=f"rm_b_chint_{pid}_{idx}",
                    label_visibility="collapsed",
                    placeholder=t("rm_col_hint_ph"),
                )

        if err_msg := st.session_state.get(f"rm_builder_err_{pid}"):
            st.warning(err_msg)

        foot = st.container(horizontal=True, vertical_alignment="center", key=f"rm_b_foot_{pid}")
        if foot.button(t("rm_btn_save_table"), key=f"rm_b_save_{pid}", type="primary"):
            raw_name = (st.session_state.get(f"rm_b_name_{pid}") or "").strip()
            if not raw_name:
                st.session_state[f"rm_builder_err_{pid}"] = t("rm_err_table_name")
                st.rerun()
            cols_payload: List[Dict[str, Any]] = []
            bad_order: Optional[int] = None
            for idx in range(n_cols):
                cname = (st.session_state.get(f"rm_b_cname_{pid}_{idx}") or "").strip()
                if not cname:
                    bad_order = 5 + idx
                    break
                cols_payload.append(
                    {
                        "id": st.session_state.get(f"rm_b_cid_{pid}_{idx}"),
                        "name": cname,
                        "ai_hint": (st.session_state.get(f"rm_b_chint_{pid}_{idx}") or "").strip(),
                        "color_hex": st.session_state.get(f"rm_b_ccolor_{pid}_{idx}") or mstore.pastel_color_for(idx),
                    }
                )
            if bad_order is not None:
                st.session_state[f"rm_builder_err_{pid}"] = t("rm_err_col_name", order=bad_order)
                st.rerun()

            if action == "edit" and st.session_state.get(f"rm_b_table_id_{pid}"):
                tid = int(st.session_state[f"rm_b_table_id_{pid}"])
                mstore.update_matrix_table(tid, raw_name, cols_payload)
                st.session_state[_active_table_key(pid)] = tid
            else:
                tid = mstore.create_matrix_table(pid, raw_name, cols_payload)
                st.session_state[_active_table_key(pid)] = tid

            st.session_state.pop(f"rm_builder_open_{pid}", None)
            st.session_state.pop(f"rm_builder_err_{pid}", None)
            st.session_state["rm_toast"] = t("rm_toast_table_saved")
            st.rerun()

        if foot.button(t("rm_btn_cancel"), key=f"rm_b_cancel_{pid}"):
            st.session_state.pop(f"rm_builder_open_{pid}", None)
            st.session_state.pop(f"rm_builder_err_{pid}", None)
            st.rerun()


# ------------------------------------------------------------------ Tab 2: Synthesis Tables
def _render_matrix_tab(project: Dict[str, Any]) -> None:
    pid = int(project["id"])
    tables = mstore.list_matrix_tables(pid)
    active_tid = _sync_active_table(pid, tables)

    # Empty state when project has 0 matrix tables (3 quick 1-click starters)
    if not tables and st.session_state.get(f"rm_builder_open_{pid}") != "create":
        with st.container(border=True, key=f"empty_rm_tables_{pid}"):
            st.markdown(f"### 📊 {t('rm_empty_tables_title')}")
            st.markdown(t("rm_empty_tables_body"))
            q1, q2, q3 = st.columns(3)
            if q1.button(t("rm_quick_tccm"), key=f"rm_q_tccm_{pid}", type="primary", width="stretch"):
                tid = mstore.create_matrix_table(
                    pid,
                    _default_table_name(project["name"], 0),
                    _preset_columns_for_mode("tccm"),
                )
                st.session_state[_active_table_key(pid)] = tid
                st.session_state["rm_toast"] = t("rm_toast_table_saved")
                st.rerun()
            if q2.button(t("rm_quick_quant"), key=f"rm_q_quant_{pid}", width="stretch"):
                tid = mstore.create_matrix_table(
                    pid,
                    _default_table_name(project["name"], 0),
                    _preset_columns_for_mode("quant"),
                )
                st.session_state[_active_table_key(pid)] = tid
                st.session_state["rm_toast"] = t("rm_toast_table_saved")
                st.rerun()
            if q3.button(t("rm_quick_custom"), key=f"rm_q_custom_{pid}", width="stretch"):
                _init_builder_state(project, tables, action="create", mode="custom")
                st.rerun()
        return

    if not tables:
        _render_matrix_builder(project)
        return

    assert active_tid is not None
    table_map = {int(tb["id"]): tb for tb in tables}
    active_table = table_map[active_tid]
    starred_key = f"rm_star_only_{pid}"
    starred_only = bool(st.session_state.get(starred_key, False))

    grid = mstore.get_matrix_grid(
        active_tid,
        pid,
        starred_only=starred_only,
        fixed_labels=_fixed_labels(),
        papers_dir=PAPERS_DIR,
    )

    # 1-row table management toolbar
    pick_key = f"rm_table_pick_{pid}"
    st.session_state[pick_key] = active_tid

    def _on_pick_table() -> None:
        st.session_state[_active_table_key(pid)] = int(st.session_state[pick_key])
        st.session_state.pop(f"rm_del_confirm_{pid}", None)

    bar = st.container(horizontal=True, vertical_alignment="center", key=f"rd_bar_matrix_{pid}")
    bar.selectbox(
        t("rm_pick_table"),
        list(table_map),
        format_func=lambda tid: _table_option_label(table_map[tid]),
        key=pick_key,
        label_visibility="collapsed",
        width=330,
        on_change=_on_pick_table,
    )
    if bar.button(t("rm_btn_new_table"), key=f"rm_btn_new_{pid}", type="primary"):
        _init_builder_state(project, tables, action="create", mode="tccm")
        st.rerun()
    if bar.button(t("rm_btn_edit_cols"), key=f"rm_btn_edit_{pid}"):
        _init_builder_state(project, tables, action="edit", table_id=active_tid)
        st.rerun()

    del_confirm_key = f"rm_del_confirm_{pid}"
    if bar.button(t("rm_btn_delete_table"), key=f"rm_btn_del_{pid}"):
        st.session_state[del_confirm_key] = active_tid
        st.rerun()

    csv_bytes = mstore.export_matrix_csv(grid)
    bar.download_button(
        t("rm_btn_export_csv"),
        data=csv_bytes,
        file_name=_safe_filename(active_table["name"], "csv"),
        mime="text/csv",
        key=f"rm_dl_csv_{pid}_{active_tid}",
    )
    if mstore.has_openpyxl():
        xlsx_bytes = mstore.export_matrix_xlsx(grid)
        bar.download_button(
            t("rm_btn_export_xlsx"),
            data=xlsx_bytes,
            file_name=_safe_filename(active_table["name"], "xlsx"),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key=f"rm_dl_xlsx_{pid}_{active_tid}",
        )
    bar.checkbox(t("rm_starred_only"), key=starred_key)

    # 2-step delete confirmation strip
    if st.session_state.get(del_confirm_key) == active_tid:
        with st.container(border=True, key=f"pf_rm_del_box_{pid}"):
            drow = st.container(horizontal=True, vertical_alignment="center", key=f"rm_del_row_{pid}")
            drow.markdown(f"⚠️ {t('rm_confirm_delete_prompt', name=active_table['name'])}")
            if drow.button(t("rm_btn_confirm_delete"), key=f"rm_btn_del_yes_{pid}", type="primary"):
                mstore.delete_matrix_table(active_tid)
                st.session_state.pop(del_confirm_key, None)
                st.session_state.pop(_active_table_key(pid), None)
                st.session_state["rm_toast"] = t("rm_toast_table_deleted")
                st.rerun()
            if drow.button(t("rm_btn_cancel"), key=f"rm_btn_del_no_{pid}"):
                st.session_state.pop(del_confirm_key, None)
                st.rerun()

    # Inline column builder / editor when opened
    _render_matrix_builder(project)

    # Color legend strip for custom columns (5..4+n)
    custom_cols = grid["custom_columns"]
    chips = " ".join(
        f"<span style='display:inline-flex;align-items:center;gap:5px;background:{escape(c['color_hex'])};"
        f"color:#0F172A;padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:600;"
        f"border:1px solid rgba(15,23,42,0.14);margin:2px 3px 2px 0'>"
        f"<b>{c['col_order']}.</b> {escape(c['name'])}</span>"
        for c in custom_cols
    )
    st.html(
        f"<div style='margin:2px 0 6px 0'><span style='font-size:0.78rem;opacity:0.8;margin-right:6px'>"
        f"{escape(t('rm_col_legend_caption'))}</span>{chips}</div>"
    )

    rows = grid["rows"]
    if not rows:
        st.info(t("rm_starred_empty"))
        return

    # Build DataFrame for st.data_editor (fixed cols 1..4 disabled, custom cols 5..4+n editable)
    df_records: List[Dict[str, Any]] = []
    for r in rows:
        rec: Dict[str, Any] = {
            "f_stt": int(r["stt"]),
            "f_title": r["title_display"],
            "f_author_year": r["author_year"],
            "f_journal": r["journal"],
        }
        for col in custom_cols:
            cid = int(col["id"])
            rec[f"c_{cid}"] = (r["cells"].get(cid) or {}).get("content") or ""
        df_records.append(rec)

    df = pd.DataFrame(df_records)
    col_cfg: Dict[str, Any] = {
        "f_stt": st.column_config.NumberColumn(t("rm_fixed_1"), width="small", pinned=True),   # FB-149
        "f_title": st.column_config.TextColumn(t("rm_fixed_2"), width="medium", pinned=True),
        "f_author_year": st.column_config.TextColumn(t("rm_fixed_3"), width="medium"),
        "f_journal": st.column_config.TextColumn(t("rm_fixed_4"), width="medium"),
    }
    for col in custom_cols:
        cid = int(col["id"])
        header_lbl = f"{col['col_order']}. {col['name']}"
        help_txt = col.get("ai_hint") or None
        col_cfg[f"c_{cid}"] = st.column_config.TextColumn(header_lbl, help=help_txt, width="medium")

    editor_key = f"rm_editor_{pid}_{active_tid}_{int(starred_only)}"
    edited_df = st.data_editor(
        df,
        key=editor_key,
        column_config=col_cfg,
        disabled=["f_stt", "f_title", "f_author_year", "f_journal"],
        num_rows="fixed",
        hide_index=True,
        width="stretch",
    )

    save_row = st.container(horizontal=True, vertical_alignment="center", key=f"rm_save_row_{pid}_{active_tid}")
    if save_row.button(t("rm_btn_save_cells"), key=f"rm_save_cells_{pid}_{active_tid}", type="primary"):
        changed = 0
        for row_idx, r in enumerate(rows):
            paper_id = r["paper_id"]
            for col in custom_cols:
                cid = int(col["id"])
                col_key = f"c_{cid}"
                raw_val = edited_df.iloc[row_idx][col_key]
                new_val = "" if pd.isna(raw_val) else str(raw_val)
                old_val = (r["cells"].get(cid) or {}).get("content") or ""
                if new_val != old_val:
                    existing_refs = (r["cells"].get(cid) or {}).get("page_refs") or []
                    mstore.upsert_matrix_cell(
                        active_tid,
                        cid,
                        paper_id,
                        new_val,
                        source="manual",
                        page_refs=existing_refs,
                        append=False,
                    )
                    changed += 1
        if changed:
            st.toast(t("rm_toast_cells_saved", n=changed))
            st.session_state["rm_toast"] = t("rm_toast_cells_saved", n=changed)
            st.rerun()
        else:
            st.toast(t("rm_toast_no_cell_changes"))


# ------------------------------------------------------------------ Tab 1: Read Paper (100%-width PDF Annotator, Package C2-Wire)
PASTEL_DOT_MAP: tuple[str, ...] = ("🟡", "🟢", "🔵", "🩷", "🟣", "🟠", "🩵", "⚪")


def _pastel_dot_for(color_hex: str, fallback_idx: int = 0) -> str:
    norm = str(color_hex or "").strip().upper()
    for idx, p_hex in enumerate(mstore.PASTEL_COLORS):
        if p_hex.upper() == norm:
            return PASTEL_DOT_MAP[idx % len(PASTEL_DOT_MAP)]
    return PASTEL_DOT_MAP[fallback_idx % len(PASTEL_DOT_MAP)]


def _short_col_name(name: str, max_chars: int = 16) -> str:
    clean = (name or "").strip()
    return f"{clean[:max_chars - 1]}…" if len(clean) > max_chars else clean


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_pdf_base64(paper_path: str, mtime: float) -> str:
    if not paper_path or not mtime:
        return ""
    p = Path(paper_path)
    if not p.is_file():
        return ""
    return base64.b64encode(p.read_bytes()).decode("ascii")


def _target_translation_lang_code() -> str:
    ui_lang = lang()
    if ui_lang == VI:
        return "vi"
    if ui_lang == ZH:
        return "zh-TW"
    return "en"


def _translate_pdf_quote(quote_text: str, target_lang: str) -> str:
    """Translate a highlighted PDF quote using the app's configured LLM models (graceful on missing key / error)."""
    from pydantic import BaseModel

    from core import llm_errors
    from core.scout_agent import TRANSLATE_TO, translate_drafts

    try:
        ask = _ask_safe(task="fast")
    except Exception:  # noqa: BLE001
        ask = _ask()
    if ask is None:
        st.session_state["rm_toast"] = t("rm_c2_tr_no_key")
        return ""

    class _QuoteTranslation(BaseModel):
        translation: str = ""

    try:
        if target_lang in TRANSLATE_TO:
            res = translate_drafts("", quote_text, target_lang, ask)
            return (res.get("abstract") or "").strip()
        prompt = (
            "Translate the following academic quote into clear English (or provide a concise plain-English "
            "explanation if it is already in English). Preserve technical terms.\n"
            f"quote: <<<{quote_text[:4500]}>>>\n"
            'Answer as JSON: {"translation": "..."}'
        )
        ans = ask(prompt, _QuoteTranslation)
        return " ".join((getattr(ans, "translation", "") or "").split())[:5000]
    except Exception as exc:  # noqa: BLE001
        err_code = llm_errors.classify_error(exc)
        err_label = t(f"llm_err_{err_code}")
        st.session_state["rm_toast"] = t("rm_c2_tr_failed", err=err_label)
        return ""


def _pdf_annotator_labels() -> Dict[str, str]:
    return {
        "previous_page": t("rm_pdf_prev_page"),
        "next_page": t("rm_pdf_next_page"),
        "page": t("rm_pdf_page"),
        "document": t("rm_pdf_document"),
        "column": t("rm_pdf_column"),
        "highlight": t("rm_pdf_highlight"),
        "translate": t("rm_pdf_translate"),
        "translations": t("rm_pdf_translations"),
        "translation_note": t("rm_pdf_tr_note"),
        "collapse": t("rm_pdf_collapse"),
        "expand": t("rm_pdf_expand"),
        "delete": t("rm_pdf_delete"),
        "loading": t("rm_pdf_loading"),
        "load_error": t("rm_pdf_load_error"),
        "empty": t("rm_pdf_empty"),
        "quote_missing": t("rm_pdf_quote_missing"),
        "thumbnails": t("rd_thumbnails"),
        "outline": t("rd_outline"),
        "no_outline": t("rd_no_outline"),
        "navigation_panel": t("rd_pdf_panel"),
    }


def _render_column_details(
    project: Dict[str, Any],
    item: Dict[str, Any],
    active_tid: Optional[int],
    cols: List[Dict[str, Any]],
    paper_cells: Dict[int, Dict[str, Any]],
) -> None:
    pid = int(project["id"])
    iid = item["item_id"]

    if active_tid is None or not cols:
        strip = st.container(horizontal=True, vertical_alignment="center", key=f"rm_pill_strip_empty_{pid}")
        # team mode needs a table: say so inside this row (no extra box above the PDF), until dismissed
        hidden = f"rm_notable_hidden_{pid}"
        explain = (active_tid is None and st.session_state.get("rm_read_mode") == "team"
                   and not st.session_state.get(hidden))
        strip.caption(f"📋 {t('rm_manual_no_table' if explain else 'rm_c2_no_table_banner')}", width="content")
        if explain:
            strip.button(t("rm_notice_dismiss"), key=f"rm_notable_close_{pid}", icon=":material/close:",
                         type="tertiary", on_click=st.session_state.update, args=({hidden: True},))
        strip.button(
            t("rm_c2_create_table_now"),
            key=f"rm_c2_go_matrix_{pid}",
            type="primary",
            on_click=lambda: st.session_state.update(rm_top_tab="matrix"),
        )
        return

    for idx, col in enumerate(cols):
        cid = int(col["id"])
        c_order = int(col["col_order"])
        cell = paper_cells.get(cid) or {}
        content = str(cell.get("content") or "")
        page_refs = cell.get("page_refs") or []
        has_data = bool(content.strip())
        dot = _pastel_dot_for(col.get("color_hex") or "", idx)
        tick = " ✓" if has_data else ""
        pill_label = f"{dot} {c_order}. {_short_col_name(col['name'])}{tick}"

        with st.expander(pill_label, key=f"rm_pill_pop_{active_tid}_{cid}_{iid}"):
            st.markdown(f"**{dot} {c_order}. {col['name']}**")
            if col.get("ai_hint"):
                st.caption(col["ai_hint"])
            if page_refs:
                refs_str = ", ".join(f"p.{p}" for p in page_refs)
                st.caption(t("rm_c2_pill_page_refs", refs=refs_str))
            elif not has_data:
                st.caption(t("rm_c2_pill_empty_hint"))

            txt_key = f"rm_qf_txt_{active_tid}_{cid}_{iid}"
            sync_sig_key = f"rm_qf_sig_{active_tid}_{cid}_{iid}"
            if st.session_state.get(sync_sig_key) != content:
                st.session_state[txt_key] = content
                st.session_state[sync_sig_key] = content

            st.text_area(
                t("rm_manual_cell_content"),
                key=txt_key,
                height=115,
                label_visibility="collapsed",
                placeholder=col.get("ai_hint") or "",
            )
            act_row = st.container(horizontal=True, vertical_alignment="center", key=f"rm_pill_btns_{active_tid}_{cid}_{iid}")
            if act_row.button(t("rm_c2_pill_save"), key=f"rm_qf_save_{active_tid}_{cid}_{iid}", type="primary"):
                new_val = str(st.session_state.get(txt_key) or "")
                kept_refs = page_refs if new_val.strip() else []
                if new_val.strip() and not kept_refs:
                    kept_refs = [int(st.session_state.get(_pg_key(iid)) or 1)]
                mstore.upsert_matrix_cell(
                    active_tid,
                    cid,
                    iid,
                    new_val,
                    source="manual",
                    page_refs=kept_refs,
                    append=False,
                )
                st.session_state[sync_sig_key] = new_val
                st.session_state["rm_toast"] = t("rm_manual_cell_saved", col=col["name"])
                st.rerun()
            if act_row.button(t("rm_c2_pill_clear"), key=f"rm_qf_clear_{active_tid}_{cid}_{iid}", disabled=not has_data):
                mstore.upsert_matrix_cell(
                    active_tid,
                    cid,
                    iid,
                    "",
                    source="manual",
                    page_refs=[],
                    append=False,
                )
                st.session_state.pop(sync_sig_key, None)
                st.session_state["rm_toast"] = t("rm_c2_pill_cleared", col=col["name"])
                st.rerun()


def _handle_pdf_annotator_event(
    event: Optional[Dict[str, Any]],
    *,
    project_id: int,
    paper_id: str,
    active_tid: Optional[int],
    col_by_id: Dict[int, Dict[str, Any]],
) -> None:
    if not event or not isinstance(event, dict):
        return
    ev_id = event.get("event_id")
    if not ev_id:
        # Deterministic fallback ID if a test double omits event_id
        ev_id = hashlib.sha1(repr(sorted(event.items())).encode("utf-8")).hexdigest()
    if ev_id == st.session_state.get("last_handled_pdf_event_id"):
        return
    st.session_state["last_handled_pdf_event_id"] = ev_id

    action = str(event.get("action") or "")
    page_num = max(1, int(event.get("page_num") or 1))

    if action in ("assign_column", "highlight"):
        raw_cid = event.get("column_id")
        if active_tid is not None and raw_cid is not None and int(raw_cid) in col_by_id:
            cid = int(raw_cid)
            col = col_by_id[cid]
            quote_text = str(event.get("quote_text") or "").strip()
            if quote_text:
                mstore.add_highlight_and_assign_cell(
                    project_id,
                    paper_id,
                    active_tid,
                    cid,
                    page_num,
                    quote_text,
                    event.get("rects") or [],
                    col.get("color_hex") or event.get("color_hex") or "#FEF08A",
                )
                msg = t("rm_c2_toast_assigned", k=col["col_order"], col=col["name"], page=page_num)
                st.toast(msg)
                st.session_state["rm_toast"] = msg
                st.rerun()

    elif action == "translate":
        quote_text = str(event.get("quote_text") or "").strip()
        if quote_text:
            target_lang = _target_translation_lang_code()
            res = mstore.get_or_create_translation_annotation(
                project_id,
                paper_id,
                page_num,
                quote_text,
                event.get("rects") or [],
                _translate_pdf_quote,
                target_lang=target_lang,
            )
            if res.get("translation_text"):
                msg = (
                    t("rm_c2_toast_translated_cached")
                    if res.get("cached")
                    else t("rm_c2_toast_translated", page=page_num)
                )
                st.session_state["rm_toast"] = msg
            st.rerun()

    elif action == "toggle_translation":
        annot_id = event.get("annotation_id")
        if annot_id is not None:
            mstore.set_annotation_collapsed(int(annot_id), bool(event.get("is_collapsed")))
            st.rerun()

    elif action == "delete_annotation":
        annot_id = event.get("annotation_id")
        if annot_id is not None:
            mstore.delete_pdf_annotation(int(annot_id))
            st.session_state["rm_toast"] = t("rm_c2_toast_annot_deleted")
            st.rerun()


class _ReaderTeamDraft(BaseModel):
    summary: str
    draft_text: str
    page_num: int | None
    evidence_quote: str


def _reader_team_models(system_prompt: str, user_prompt: str) -> dict:
    prompt = f"{system_prompt}\n\nPDF and column data (JSON):\n{user_prompt}"
    return speed.configured_model_calls(prompt, _ReaderTeamDraft)


@st.cache_resource(show_spinner=False)
def _reader_team_resources(db_path: str):
    checkpoint_path = Path(db_path).with_suffix(".reader_checkpoints.db")
    return team.build_reader_team_graph(
        None, team.create_reader_checkpointer(str(checkpoint_path)), speed_models=_reader_team_models
    ), RLock()


def _collapse_reader_team(thread_id: str, order: int | None, focus_key: str, draft=None) -> None:
    st.session_state["rm_team_minimized"] = (thread_id, order)
    st.session_state["rm_read_mode_request"] = "manual"
    if draft:
        st.session_state[focus_key] = {
            "nonce": uuid4().hex,
            "page_num": draft["page_num"],
            "quote_text": draft["evidence_quote"],
        }


def _render_reader_team_strip(messages, waiting: bool) -> None:
    stages = (
        ("alvin", "coordinator", "route(state)"),
        ("mimi", "pdf_tool", "index & retrieve"),
        ("bella", "draft_cell", "LLM(Column)"),
        ("leo", "verify_quote", "rule check"),
        ("user", "human_review", "HITL · interrupt()"),
    )
    done = {message["node_meta"] for message in messages}
    pills = []
    for who, node, layer in stages:
        style = "on rez-node-hitl" if who == "user" and waiting else ("done" if node in done else "todo")
        pills.append(
            f'<span class="rez-node rez-node-{style}">{scout_chat._avatar(who, 18)}'
            f'<span class="rez-node-txt"><b>{escape(scout_chat.name_of(who))}</b>'
            f'<small>{escape(t(f"rm_team_role_{who}"))}</small>'
            f'<em class="rez-layer">{escape(node)} · {escape(layer)}</em></span></span>'
        )
    st.html('<div class="rez-strip">' + "".join(pills) + "</div>")


def _render_reader_team(pid, tid, item, path, cols, thread_id, focus_key) -> None:
    iid = item["item_id"]
    config = {"configurable": {"thread_id": thread_id}}
    minimized = st.session_state.get("rm_team_minimized")
    if minimized and minimized[0] == thread_id:
        st.session_state.pop("rm_team_minimized")

    pending_key = f"{thread_id}:pending_order"
    save_key = f"{thread_id}:approved_cell"
    opening = True

    def dismiss():
        _collapse_reader_team(thread_id, st.session_state.get(pending_key), focus_key)

    def save_approved_cell():
        if approved := st.session_state.get(save_key):
            cid, cell, page = approved
            mstore.upsert_matrix_cell(
                tid, cid, iid, cell["content"], source=cell["source"],
                page_refs=[page] if page else [], preserve_manual=True,
            )
            del st.session_state[save_key]

    @st.dialog(t("sc_chat_title").upper(), width="large", on_dismiss=dismiss)
    def dialog():
        nonlocal opening

        def show_error():
            st.error(t("rm_team_error"))
            if st.button(t("rm_team_retry"), key=f"{thread_id}:retry"):
                st.rerun()

        if st.button(t("sc_chat_hide"), key="rm_team_hide", type="primary"):
            dismiss()
            st.rerun()

        progress = st.empty()

        def on_stage_change(stage):
            progress.html(scout_chat.chat_html([], "bella", t(f"rm_team_speed_{stage}"),
                                               typing_key="rm_team_writing"))

        try:
            graph, lock = _reader_team_resources(db.DB_PATH)
            with lock, team.draft_stage_callback(on_stage_change):
                save_approved_cell()
                stored = mstore.get_paper_matrix_cells(tid, iid)
                cells = {cid: {"content": cell["content"], "source": cell["source"]}
                         for cid, cell in stored.items()}
                snapshot = graph.get_state(config).values
                # Avoid re-answering an identical interrupt on text input reruns.
                if opening or any(
                    snapshot.get("existing_cells", {}).get(cid) != cell
                    for cid, cell in cells.items() if cell["source"] == "manual"
                ):
                    team.sync_manual_cells(graph, config, cells)
                    opening = False
                state = team.start_or_resume_session(graph, config, {
                    "project_id": pid, "table_id": tid, "paper_id": iid,
                    "paper_title": item.get("title") or iid, "pdf_path": str(path),
                    "lang": "vi" if lang() == VI else "zh" if lang() == ZH else "en",
                    "columns": cols, "existing_cells": cells,
                })
                checkpoint = graph.get_state(config).config["configurable"]["checkpoint_id"]
        except Exception:
            progress.empty()
            show_error()
            return

        progress.empty()
        messages = state.get("messages", [])
        pending = state.get("__pending__") or state.get("current_draft")
        waiting = bool(pending and state["status"] == "awaiting_review")
        st.session_state[pending_key] = pending["col_order"] if waiting else None
        _render_reader_team_strip(messages, waiting)
        fallback = bool(waiting and pending.get("is_fast_fallback"))
        chat = scout_chat.chat_html([
            {"who": msg["agent"],
             "text": t(msg["text_key"]) if msg.get("text_key") else (
                 t("rm_team_unverified_excerpt")
                 if fallback and msg is messages[-1] and msg["node_meta"] == "verify_quote" else msg["text"]
             ),
             "trace": t("rm_team_node", node=msg["node_meta"])}
            for msg in messages
        ])
        # The shared chat renderer uses Scout's agent roles for its author headings.
        for who in ("alvin", "mimi", "leo", "bella"):          # the Reader team has its own duties (FB-154)
            name = escape(scout_chat.name_of(who))
            chat = chat.replace(f'<div class="rez-chat-name">{name} · {escape(scout_chat.role_of(who))}</div>',
                                f'<div class="rez-chat-name">{name} · {escape(t("rm_team_role_" + who))}</div>')
        with st.container(height=184, key="rm_team_chat_scroll", autoscroll=True):
            st.html(chat)
        if not waiting:
            return

        draft = pending
        cid, order, page = draft["column_id"], draft["col_order"], draft["page_num"]
        draft_key = f"{thread_id}:{cid}:{len(messages)}"
        with st.container(border=True, key="rm_team_review", gap="xxsmall"):
            top = st.container(horizontal=True, vertical_alignment="center")
            top.markdown(f"**{escape(t('rm_team_column', order=order, name=draft['column_name']))}**")
            verified = draft["verified"] and not fallback
            badge_key = ("rm_team_unverified_excerpt" if fallback else
                         "rm_team_verified" if verified else "rm_team_unverified")
            top.badge(t(badge_key, page=page), color="green" if verified else "orange")
            if page and top.button(t("rm_team_view_pdf", page=page), key=f"{draft_key}:pdf"):
                _collapse_reader_team(thread_id, order, focus_key, draft)
                st.rerun()

            final_text = st.text_area(t("rm_team_draft"), value=draft["draft_text"], key=f"{draft_key}:draft",
                                      label_visibility="collapsed", height=100, persist_state="page")
            actions = st.container(horizontal=True)
            approve = actions.button(t("rm_team_approve", order=order), key=f"{draft_key}:approve", type="primary",
                                     disabled=not final_text.strip())
            skip = actions.button(t("rm_team_skip"), key=f"{draft_key}:skip")
            note = st.chat_input(t("rm_team_refine"), key=f"{draft_key}:refine")
        if not (approve or skip or note):
            return

        try:
            progress = st.empty()
            with lock, team.draft_stage_callback(on_stage_change):
                current = graph.get_state(config)
                if current.config["configurable"]["checkpoint_id"] != checkpoint:
                    st.rerun()
                latest = mstore.get_paper_matrix_cells(tid, iid).get(cid, {})
                if latest.get("source") == "manual":
                    team.sync_manual_cells(graph, config, {cid: {
                        "content": latest["content"], "source": "manual",
                    }})
                elif approve:
                    try:
                        team.submit_approve_column(graph, config, final_text.strip())
                    finally:
                        # LangGraph checkpoints approval before drafting the next column.
                        approved = graph.get_state(config).values["existing_cells"].get(cid, {})
                        if approved.get("source") == "ai_approved":
                            st.session_state[save_key] = (cid, approved, page)
                            save_approved_cell()
                elif skip:
                    team.submit_skip_manual(graph, config, already_filled=False)
                else:
                    team.submit_refine_note(graph, config, note)
        except Exception:
            progress.empty()
            show_error()
            return
        st.rerun()

    st.html("""<style>
        [role="dialog"]:has(.st-key-rm_team_hide) {
            position: relative;
            padding-block: .75rem;
        }
        [role="dialog"]:has(.st-key-rm_team_hide) h2 {
            padding-block: .75rem;
            padding-inline-end: 5rem;
        }
        .st-key-rm_team_hide {
            position: absolute;
            top: 1.375rem;
            right: 3rem;
            width: max-content;
            z-index: 1;
        }
        .st-key-rm_team_hide button {
            background: var(--rez-btn-primary-bg); border-color: var(--rez-btn-primary-bg);
            color: var(--rez-btn-primary-text);
            border-radius: 999px; padding: .25rem .85rem;
        }
        .st-key-rm_team_chat_scroll {
            border: none; border-radius: 1rem; scrollbar-gutter: stable;
            background: var(--rez-chat-canvas);
        }
        .st-key-rm_team_review button[kind="primary"] {
            background-color: #365338; border-color: #365338; color: white;
        }
        .rez-node.rez-node-hitl { border-color: #579466; }
        </style>""")
    dialog()


def _render_minimized_reader_team(thread_id: str) -> None:
    minimized = st.session_state.get("rm_team_minimized")
    if not minimized or minimized[0] != thread_id:
        return
    st.html("""<style>
        .st-key-rm_team_floating {
            position: fixed; bottom: 1rem; right: 1rem; z-index: 100;
            width: max-content; max-width: calc(100vw - 2rem);
            background: var(--st-background-color, Canvas);
            box-shadow: 0 3px 14px #0003; border-radius: .75rem;
        }
        </style>""")
    with st.container(key="rm_team_floating", horizontal=True, vertical_alignment="center", border=True):
        order = minimized[1]
        st.caption(t("rm_team_waiting", order=order) if order is not None else t("rm_team_floating"))
        if st.button(t("rm_team_reopen"), key=f"{thread_id}:reopen"):
            st.session_state["rm_read_mode_request"] = "team"
            st.rerun()


def _pick_reader_paper(header, papers: List[Dict[str, Any]]) -> Dict[str, Any]:
    marks = {"read": "✅ ", "skimmed": "👀 "}
    labels = {
        p["item_id"]: (
            ("⭐ " if p.get("starred") else "")
            + marks.get(p.get("read_status") or "", "📄 ")
            + f"{mstore.format_author_year(p)} · {(p.get('title') or '')[:62]}"
        )
        for p in papers
    }
    cur = st.session_state.get("rd_current")
    if cur not in labels:
        cur = st.session_state.get("rd_pick") if st.session_state.get("rd_pick") in labels else papers[0]["item_id"]
        st.session_state["rd_current"] = cur
    st.session_state["rd_pick"] = cur

    pick = header.selectbox(
        t("rd_pick"),
        list(labels),
        format_func=labels.__getitem__,
        key="rd_pick",
        label_visibility="collapsed",
        width=210,
        on_change=lambda: st.session_state.update(rd_current=st.session_state.get("rd_pick")),
    )
    return next(p for p in papers if p["item_id"] == pick)


def _render_read_tab(project: Dict[str, Any], item: Dict[str, Any]) -> None:
    pid = int(project["id"])
    tables = mstore.list_matrix_tables(pid)
    active_tid = _sync_active_table(pid, tables)

    iid = item["item_id"]
    region = st.container(key="rd_read_region", gap=None)
    navigation = region.container(key="rd_pdf_navigation", gap=None)
    workspace = region.container(key="rd_read_workspace", gap=None)
    bar = workspace.container(horizontal=True, vertical_alignment="center", gap="xxsmall", key="rd_head_bottom",
                              width="content")
    if tables:
        tmap = {int(tb["id"]): tb for tb in tables}
        tpick_key = f"rm_read_table_pick_{pid}"
        st.session_state[tpick_key] = active_tid

        def _on_read_table_change() -> None:
            st.session_state[_active_table_key(pid)] = int(st.session_state[tpick_key])

        bar.selectbox(
            t("rm_pick_table"),
            list(tmap),
            format_func=lambda tid: _table_option_label(tmap[tid]),
            key=tpick_key,
            label_visibility="collapsed",
            width=122,
            on_change=_on_read_table_change,
        )
    else:
        no_tbl_label = t("rm_no_table_option")
        bar.selectbox(
            t("rm_pick_table"),
            [no_tbl_label],
            key=f"rm_read_no_table_{pid}",
            label_visibility="collapsed",
            disabled=True,
            width=122,
        )

    # Index PDF pages locally with PyMuPDF (pure Python, 0 AI calls)
    path = _paper_pdf(item)
    if path is not None:
        from core.pdf_view import page_count

        if page_count(str(path)):
            item = _index_managed_pdf(item, path)

    cols: List[Dict[str, Any]] = []
    paper_cells: Dict[int, Dict[str, Any]] = {}
    if active_tid is not None:
        grid = mstore.get_matrix_grid(active_tid, pid, papers_dir=PAPERS_DIR)
        cols = grid["custom_columns"]
        row_match = next((r for r in grid["rows"] if r["paper_id"] == iid), None)
        paper_cells = (row_match or {}).get("cells") or {}

    columns_menu = bar.popover(t("rm_columns_menu", n=len(cols)), key=f"rd_columns_{iid}")

    # FB-135: the less used controls sit in one menu, so this bar stays on one line
    more = bar.popover(t("rm_more_menu"), key=f"rd_more_{iid}")
    with more:
        sk = f"rd_status_{iid}"
        st.session_state[sk] = item.get("read_status") or "unread"

        def _save_status() -> None:
            val = st.session_state.get(sk)
            if val in STATUS:
                library.set_read_status(iid, val)

        status_labels = {
            "unread": t("rm_read_status_unread"),
            "skimmed": t("rm_read_status_skimmed"),
            "read": t("rm_read_status_read"),
        }
        st.segmented_control(
            t("rd_status_label"),
            STATUS,
            key=sk,
            format_func=status_labels.__getitem__,
            on_change=_save_status,
        )

        star_key = f"rd_star_{iid}"
        st.session_state[star_key] = bool(item.get("starred"))

        def _save_star() -> None:
            library.set_key_paper(iid, bool(st.session_state.get(star_key)))

        st.toggle(t("rd_star"), key=star_key, on_change=_save_star)
        st.markdown(tier_badge(item))
        nk = f"rd_note_{iid}"
        if nk not in st.session_state:
            st.session_state[nk] = item.get("project_note") or item.get("note") or ""
        st.text_area(t("rd_note"), key=nk, height=90, placeholder=t("rd_note_ph"))
        if st.button(t("rd_save"), key=f"rd_note_save_{iid}", type="primary"):
            note_val = st.session_state.get(nk, "")
            library.update_project_paper(
                iid,
                pid,
                starred=bool(item.get("starred")),
                status=item.get("read_status") or "unread",
                note=note_val,
            )
            store.set_item(iid, note=note_val)
            st.toast(t("lr_saved"))
        with st.expander(t("rd_cite_links"), key=f"rd_cite_{iid}"):
            links_row(item, iid)

    mode_key = "rm_read_mode"
    if requested_mode := st.session_state.pop("rm_read_mode_request", None):
        st.session_state[mode_key] = requested_mode
    if st.session_state.get(mode_key) not in ("manual", "team"):
        st.session_state[mode_key] = "manual"
    mode_labels = {"manual": t("rm_mode_manual"), "team": t("rm_mode_team")}
    read_mode = bar.segmented_control(
        t("rm_mode_switch_label"),
        ("manual", "team"),
        key=mode_key,
        format_func=mode_labels.__getitem__,
        label_visibility="collapsed",
    ) or "manual"

    with columns_menu:
        _render_column_details(project, item, active_tid, cols, paper_cells)

    pdf_b64 = _cached_pdf_base64(str(path), path.stat().st_mtime) if (path and path.is_file()) else ""
    annotations = mstore.list_pdf_annotations(pid, iid, table_id=active_tid)
    ratios = _pdf_page_ratios(str(path), path.stat().st_mtime) if pdf_b64 else []
    fields = store.reader_fields(iid, fields=FIELD_ORDER) if ratios else []
    pdf_id = ""
    if pdf_b64:
        stat = path.stat()
        pdf_id = hashlib.sha1(f"{path}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8")).hexdigest()
    thread_id = f"reader_team:{pid}:{active_tid}:{iid}"
    focus_key = f"rm_pdf_focus:{thread_id}"
    focus_req = (st.session_state.pop(f"rd_jump_{iid}", None) or st.session_state.pop(focus_key, None)
                 or st.session_state.get("rm_pdf_focus_request") or st.session_state.get(f"rm_pdf_focus_{iid}"))
    pk = _pg_key(iid)
    component_key = f"rm_pdf_annotator_{pid}_{iid}"
    component_state = st.session_state.get(component_key, {})
    tab_key = f"rd_panel_tab_{iid}"
    if component_state.get("panel_tab") in ("outline", "thumbnails"):
        st.session_state[tab_key] = component_state["panel_tab"]
    panel_tab = st.session_state.get(tab_key, "outline")
    visible = component_state.get("visible_page")
    visible = visible if isinstance(visible, dict) else {}
    visible_page = visible.get("page_num")
    seen_key = f"rd_visible_seen_{iid}"
    visible_event = visible.get("event_id")
    if (visible_event and visible_event != st.session_state.get(seen_key)
            and isinstance(visible_page, int) and 1 <= visible_page <= len(ratios)):
        st.session_state[seen_key] = visible_event
        st.session_state[pk] = visible_page
    initial_page = max(1, min(len(ratios) or 1, int(st.session_state.get(pk) or 1)))
    if focus_req and ratios and focus_req.get("nonce") != st.session_state.get(f"rd_focus_seen_{iid}"):
        initial_page = max(1, min(len(ratios), int(focus_req["page_num"])))
        st.session_state[f"rd_focus_seen_{iid}"] = focus_req["nonce"]
    if ratios and st.session_state.get(pk) != initial_page:
        st.session_state[pk] = initial_page

    from core.pdf_view import HEX

    annotations.extend(
        {"kind": "evidence", "page_num": field["page"], "quote_text": field["quote"],
         "color_hex": HEX[field["field"]]}
        for field in fields
        if field["field"] in HEX and field["verify"] in ON_PAGE and field["quote"]
    )

    settings = None
    if ratios:
        with navigation:
            toolbar = st.container(horizontal=True, vertical_alignment="center", gap="xxsmall", key=f"rd_bar_{iid}")
            settings = _pdf_toolbar(toolbar, iid, len(ratios))
            settings.update(
                panel_tab=panel_tab,
                outline=_pdf_outline(path, len(ratios), fields),
            )
            _pdf_navigation(toolbar, item, path, len(ratios), fields)
            _expand_button(toolbar)
    with workspace:
        event = render_pdf_annotator(
            pdf_b64,
            cols,
            annotations,
            labels=_pdf_annotator_labels(),
            initial_page=initial_page,
            focus_request=focus_req,
            height=620,
            key=component_key,
            pdf_id=pdf_id or None,
            page_ratios=ratios,
            on_visible_page_change=lambda: None,
            viewer_settings=settings,
        )
    if ratios:
        with region:
            _page_text_card(item, initial_page)
    col_by_id = {int(c["id"]): c for c in cols}
    _handle_pdf_annotator_event(
        event,
        project_id=pid,
        paper_id=iid,
        active_tid=active_tid,
        col_by_id=col_by_id,
    )

    if read_mode == "team" and active_tid is not None and path:
        _render_reader_team(pid, active_tid, item, path, cols, thread_id, focus_key)
    elif read_mode == "manual":
        _render_minimized_reader_team(thread_id)


# ------------------------------------------------------------------ Top-level entry point
def _resolve_active_project(projects: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_id = {int(p["id"]): p for p in projects}
    # Priority: explicit Reader project -> Library handoff (`rd_library_project` / `ls_scope`) -> current paper's project -> first project with PDFs -> first project
    for state_key in ("rd_library_project", "ls_scope"):
        cand = st.session_state.get(state_key)
        if isinstance(cand, int) and cand in by_id:
            return by_id[cand]
    if cur_iid := st.session_state.get("rd_current"):
        cur_item = store.get_item(str(cur_iid))
        if cur_item and isinstance(cur_item.get("project_id"), int) and cur_item["project_id"] in by_id:
            return by_id[int(cur_item["project_id"])]
    for p in projects:
        if mstore.list_project_pdf_papers(int(p["id"]), papers_dir=PAPERS_DIR):
            return p
    return projects[0]


def render() -> None:
    st.html("<style>[data-testid='stMainBlockContainer']{padding-top:3rem}</style>")
    if toast_msg := st.session_state.pop("rm_toast", None):
        st.toast(toast_msg)

    projects = library.list_projects()
    if not projects:
        head = st.container(key="rd_head")
        top = head.container(horizontal=True, vertical_alignment="center", key="rd_head_top")
        top.markdown(f"**{t('nav_reader')}**", width="content")
        top.html(
            f'<span class="rez-step-pill"><b>3</b>{escape(t("step_short_reader"))} · 3/{STEPS}</span>',
            width="content",
        )
        with top:
            help_tip("rm_help_short", "page_reader")
        empty_state(
            "📁",
            "rm_no_projects_title",
            "rm_no_projects_body",
            [("rm_go_library", lambda: _open_library_for_project(None), "rm_btn_go_lib_noproj")],
        )
        return

    project_map = {int(p["id"]): p for p in projects}
    chosen_project = _resolve_active_project(projects)
    active_pid = int(chosen_project["id"])
    st.session_state["rd_library_project"] = active_pid
    st.session_state["rm_project_select"] = active_pid

    def _on_project_change() -> None:
        new_pid = int(st.session_state["rm_project_select"])
        st.session_state["rd_library_project"] = new_pid
        st.session_state["ls_scope"] = new_pid
        st.session_state.pop("rd_current", None)

    tables = mstore.list_matrix_tables(active_pid)
    tab_key = "rm_top_tab"
    if st.session_state.get(tab_key) not in ("read", "matrix"):
        st.session_state[tab_key] = "read"

    pdf_papers = mstore.list_project_pdf_papers(active_pid, papers_dir=PAPERS_DIR)

    # Compact 1-row top bar (`1366x768`: no tall banner)
    head = st.container(key="rd_head")
    top = head.container(horizontal=True, vertical_alignment="center", gap="xsmall", key="rd_head_top")
    top.html(
        f'<span class="rez-step-pill"><b>3</b>{escape(t("step_short_reader"))} · 3/{STEPS}</span>',
        width="content",
    )
    top.selectbox(
        t("rm_project_picker"),
        list(project_map),
        format_func=lambda pid: project_map[pid]["name"],
        key="rm_project_select",
        label_visibility="collapsed",
        width=170,
        on_change=_on_project_change,
    )
    item = _pick_reader_paper(top, pdf_papers) if pdf_papers and st.session_state[tab_key] == "read" else None
    tab_labels = {
        "read": t("rm_tab_read"),
        "matrix": t("rm_tab_matrix", n=len(tables)),
    }
    active_tab = top.segmented_control(
        t("rm_tab_switcher"),
        ("read", "matrix"),
        key=tab_key,
        format_func=tab_labels.__getitem__,
        label_visibility="collapsed",
    ) or "read"
    with top:
        help_tip("rm_help_short", "page_reader")

    if not pdf_papers:
        empty_state(
            "📄",
            "rm_no_pdf_title",
            "rm_no_pdf_body",
            [("rm_go_library", lambda: _open_library_for_project(active_pid), f"rm_btn_go_lib_{active_pid}")],
        )
        return

    if active_tab == "matrix":
        _render_matrix_tab(chosen_project)
    elif item is not None:
        _render_read_tab(chosen_project, item)
