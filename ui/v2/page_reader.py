"""Screen 3 of Research EZ: Key Paper Reader (Package C1).

Project-scoped PDF reader and multi-table synthesis matrix (`4 fixed + n custom` columns, `1 <= n <= 16`).
Strictly zero automatic AI calls on open (`0 token AI` in Package C1).

Layout (`1366x768` optimized):
  - Two-row top bar. Row 1: back to the project, project and paper pickers, `Read paper` |
    `Synthesis tables (k)` switch and `(?)`. Row 2 (read view): PDF controls on the left; table,
    active column + Assign, column progress and the `...` menu on the right.
  - Guided empty states when no project exists or the selected project has no local PDF files yet.
  - Tab `Synthesis tables`: 1-row table management bar, modal/expander column configurator (`4 + n`),
    quick 1-click preset empty state (`TCCM 4+6`, `Quantitative 4+7`, `Custom 4+n`),
    inline `st.data_editor` with locked fixed columns 1..4, and UTF-8-SIG CSV / `.xlsx` exports.
  - Tab `Read paper`: manual reading only (no AI call), paired with the scrollable PDF.js viewer.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus
from uuid import uuid4

import pandas as pd
import streamlit as st

import core.db as db
from components.pdf_annotator import render_pdf_annotator
from core import library_storage as library
from core import reader
from core import reader_matrix_store as mstore
from core import scout_store as store
from core.pdf_text_clean import clean_quote, page_markers
from ui.v2.common import (STEPS, column_label, column_number, empty_state, go, help_tip, lang, load_b4_css,
                          open_view, t)
from ui.v2.components import PAPERS_DIR, pdf_path
from ui.v2.i18n import LANG_NAMES, VI, ZH, translate
from ui.v2.page_scout import tier_badge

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
PANE_H = 680
PAPER_TONES = ("white", "warm", "dim")
TONE_PREF = "reader_paper_tone"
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

    try:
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
    except Exception as exc:  # noqa: BLE001 - FB-138 / L-07: a failed download (e.g. HTTP 403) never crashes a page
        return None, str(exc) or type(exc).__name__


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
    panel_key = f"rd_pdf_panel_{iid}"
    fit_width = st.session_state.get(fit_key, True)
    panel_open = st.session_state.get(panel_key, False)
    zoom = st.session_state.get(zoom_key, 100)
    shown_zoom = 100 if fit_width else zoom

    def step_zoom(delta: int) -> None:
        st.session_state[zoom_key] = min(200, max(50, shown_zoom + delta))
        st.session_state[fit_key] = False

    bar.number_input(
        t("rd_page_of", n=total), min_value=1, max_value=total, step=1, key=pk, width=64,
        label_visibility="collapsed", on_change=lambda: _goto_page(iid, st.session_state[pk]),
    )
    bar.caption(f"/ {total}", width="content")
    bar.button("−", key=f"rd_zoom_out_{iid}", help=t("rd_zoom_out"),
               disabled=shown_zoom <= 50, on_click=step_zoom, args=(-10,))
    bar.caption(f"{shown_zoom}%", width="content")
    bar.button("+", key=f"rd_zoom_in_{iid}", help=t("rd_zoom_in"),
               disabled=shown_zoom >= 200, on_click=step_zoom, args=(10,))
    for state_key, active, label, icon in (
        (fit_key, fit_width, "rd_fit_width", "fit_width"),
        (panel_key, panel_open, "rd_pdf_panel", "dock_to_left"),
    ):
        bar.button(
            "", key=f"{state_key}_button", icon=f":material/{icon}:",
            help=t(label), type="secondary" if active else "tertiary",
            on_click=st.session_state.update, args=({state_key: not active},),
        )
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


def _pdf_search_menu(bar, iid: str, path: Path) -> None:
    with bar.popover("", icon=":material/search:", help=t("rd_search"), key=f"rd_search_menu_{iid}"):
        term = st.text_input(t("rd_search"), key=f"rd_search_{iid}", placeholder=t("rd_search_ph")).strip()
        if len(term) < 2:
            return
        hits = _pdf_search(str(path), term, path.stat().st_mtime)
        if not hits:
            st.caption(t("rd_search_none"))
        for hit in hits[:20]:
            page = hit["page"]
            st.button(f"p.{page} ({hit['hits']})", key=f"rd_hit_{iid}_{page}", type="tertiary",
                      on_click=_goto_page, args=(iid, page, term))


def _legacy_evidence(iid: str, total: int, fields: list[dict]) -> None:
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
        codes = (
            ("hypotheses", "iv_dv", "mediator", "sample_data", "analysis_method", "findings", "limitations")
            if mode == "quant" else mstore.preset_column_codes(mode)
        )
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
    return t("b4_table_label", name=tbl["name"])   # R-01: never "(4+5)"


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


def _go_to_project(project_id: int, **state: Any) -> None:
    """Open this project on the Library Documents tab; `state` adds Library hooks (e.g. the paper dialog)."""
    st.session_state.update(ls_scope=int(project_id), ls_tab_target="documents", **state)
    go("scout_library")


def _project_actions(project_id: int, item_id: str) -> None:
    if st.button(t("rm_act_overview"), key=f"rm_act_overview_{item_id}", icon=":material/folder_open:",
                 type="tertiary"):
        _go_to_project(project_id)
    if st.button(t("ls_nav_snowball"), key=f"rm_act_snowball_{item_id}", icon=":material/hub:",
                 type="tertiary"):
        st.session_state["ls_snowball_request"] = (int(project_id), [item_id])
        go("scout_library")
    if st.button(t("rm_act_manage_pdf"), key=f"rm_act_pdf_{item_id}", icon=":material/picture_as_pdf:",
                 type="tertiary"):
        _go_to_project(project_id, ls_detail_id=item_id)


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
                color_hex = st.session_state.get(f"rm_b_ccolor_{pid}_{idx}") or mstore.pastel_color_for(idx)
                if f"rm_b_cname_{pid}_{idx}" not in st.session_state:
                    st.session_state[f"rm_b_cname_{pid}_{idx}"] = t("rm_custom_col_default", k=idx + 1)
                c_ord, c_dot, c_name, c_hint = st.columns([0.08, 0.06, 0.38, 0.48], vertical_alignment="center")
                c_ord.markdown(f"**{t('b4_col_number', n=idx + 1)}**")   # R-02: C1..Cn, never "#5"
                c_dot.html(
                    f"<span title='{escape(color_hex)}' style='display:inline-block;width:18px;height:18px;"
                    f"border-radius:50%;background:{escape(color_hex)};border:1px solid var(--rez-border-soft);"
                    f"vertical-align:middle'></span>"
                )
                c_name.text_input(
                    t("rm_col_name_label", order=t("b4_col_number", n=idx + 1)),
                    key=f"rm_b_cname_{pid}_{idx}",
                    label_visibility="collapsed",
                    placeholder=t("rm_col_name_label", order=t("b4_col_number", n=idx + 1)),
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
            bad_order: Optional[str] = None
            for idx in range(n_cols):
                cname = (st.session_state.get(f"rm_b_cname_{pid}_{idx}") or "").strip()
                if not cname:
                    bad_order = t("b4_col_number", n=idx + 1)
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
            for col, mode in zip(st.columns(3, gap="small"), ("tccm", "quant", "custom")):
                with col.container(border=True, height="stretch", key=f"rm_template_{mode}_{pid}"):
                    st.markdown(f"**{t(f'rm_tpl_{mode}_title')}**")
                    st.caption(t(f"rm_tpl_{mode}_cols"))
                    if st.button(t("rm_tpl_use_btn"), key=f"rm_q_{mode}_{pid}",
                                 type="primary" if mode == "tccm" else "secondary", width="stretch"):
                        if mode == "custom":
                            _init_builder_state(project, tables, action="create", mode=mode)
                        else:
                            tid = mstore.create_matrix_table(
                                pid, _default_table_name(project["name"], 0), _preset_columns_for_mode(mode),
                            )
                            st.session_state[_active_table_key(pid)] = tid
                            st.session_state["rm_toast"] = t("rm_toast_table_saved")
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

    # R-07: one toolbar line. The table picker is in the header (R-01, _header_table_picker).
    del_confirm_key = f"rm_del_confirm_{pid}"
    bar = st.container(horizontal=True, vertical_alignment="center", gap="xsmall", wrap=False,
                       key=f"rd_bar_matrix_{pid}")
    bar.toggle(t("rm_starred_only"), key=starred_key)
    search = (bar.text_input(t("b4_search_table"), key=f"rm_search_{pid}", placeholder=t("b4_search_table"),
                             label_visibility="collapsed", icon=":material/search:", width=220) or "").strip()
    with bar.popover(t("b4_table_menu"), key=f"rm_table_menu_{pid}", icon=":material/table_chart:"):
        if st.button(t("rm_btn_new_table"), key=f"rm_btn_new_{pid}", icon=":material/add:", width="stretch"):
            _init_builder_state(project, tables, action="create", mode="tccm")
            st.rerun()
        if st.button(t("rm_btn_edit_cols"), key=f"rm_btn_edit_{pid}", icon=":material/edit:", width="stretch"):
            _init_builder_state(project, tables, action="edit", table_id=active_tid)
            st.rerun()
        if st.button(t("rm_btn_delete_table"), key=f"rm_btn_del_{pid}", icon=":material/delete:",
                     width="stretch"):
            st.session_state[del_confirm_key] = active_tid
            st.rerun()
    with bar.popover(t("b4_export_menu"), key=f"rm_export_menu_{pid}", icon=":material/download:"):
        st.download_button(
            t("rm_btn_export_csv"),
            data=mstore.export_matrix_csv(grid),
            file_name=_safe_filename(active_table["name"], "csv"),
            mime="text/csv",
            key=f"rm_dl_csv_{pid}_{active_tid}",
            width="stretch",
        )
        if mstore.has_openpyxl():
            st.download_button(
                t("rm_btn_export_xlsx"),
                data=mstore.export_matrix_xlsx(grid),
                file_name=_safe_filename(active_table["name"], "xlsx"),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key=f"rm_dl_xlsx_{pid}_{active_tid}",
                width="stretch",
            )
        if st.button(t("b4_go_refine"), key=f"rm_export_refine_{pid}", type="tertiary"):
            go("matrix_studio")
    save_slot = bar.empty()   # Save changes (n) is drawn here once the editor has counted the changes
    # st.page_link takes no key; a keyed tertiary button does the same switch (go() is not used in a callback)
    if bar.button(t("b4_go_refine"), key=f"rm_go_refine_{pid}", type="secondary",
                  icon=":material/arrow_forward:"):
        go("matrix_studio")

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
        f"<span style='display:inline-flex;align-items:center;gap:5px;background:color-mix(in srgb, var(--rez-card) 82%, {escape(c['color_hex'])});"
        f"color:var(--rez-heading);padding:2px 8px;border-radius:999px;font-size:0.78rem;font-weight:600;"
        f"border:1px solid var(--rez-border-soft);margin:2px 3px 2px 0'>"
        f"<b>{escape(t('b4_col_number', n=column_number(c, custom_cols)))}</b> {escape(c['name'])}</span>"
        for c in custom_cols
    )
    st.html(
        f"<div style='margin:2px 0 6px 0'><span style='font-size:0.78rem;opacity:0.8;margin-right:6px'>"
        f"{escape(t('rm_col_legend_caption'))}</span>{chips}</div>"
    )

    all_rows = grid["rows"]
    if not all_rows:
        st.info(t("rm_starred_empty"))
        return
    rows = [r for r in all_rows if _row_matches(r, search)] if search else all_rows
    if not rows:
        st.caption(t("b4_search_none"))

    # Build DataFrame for st.data_editor (fixed cols 1..4 disabled, custom cols 5..4+n editable)
    editor_key = f"rm_editor_{pid}_{active_tid}_{int(starred_only)}_{lang()}"
    if search:   # another row set needs its own editor (edits are kept by row position)
        editor_key += "_" + hashlib.sha1(search.casefold().encode("utf-8")).hexdigest()[:8]
    # Unsaved edits are kept beside the editor: a new one (language change) starts from them.
    draft_key = f"rm_draft_{active_tid}_{int(starred_only)}"
    draft = st.session_state.get(draft_key) or {"seed": {}, "live": {}}
    if editor_key not in st.session_state:
        draft["seed"] = dict(draft["live"])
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
            stored = (r["cells"].get(cid) or {}).get("content") or ""
            kept = draft["seed"].get((r["paper_id"], cid))   # (stored value when typed, typed value)
            rec[f"c_{cid}"] = kept[1] if kept and kept[0] == stored else stored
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
        header_lbl = column_label(col, custom_cols)   # R-02: "C1 · Theory"
        help_txt = col.get("ai_hint") or None
        col_cfg[f"c_{cid}"] = st.column_config.TextColumn(header_lbl, help=help_txt, width="medium")

    edited_df = df if not rows else st.data_editor(
        df,
        key=editor_key,
        column_config=col_cfg,
        disabled=["f_stt", "f_title", "f_author_year", "f_journal"],
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        height=35 * (min(len(rows), 12) + 1) + 3,   # R-07: up to 12 rows show without an inner scroll bar
    )
    shown = {r["paper_id"] for r in rows}
    # edits of rows the search hides stay in the draft
    typed: Dict[tuple, tuple] = {k: v for k, v in draft["live"].items() if k[0] not in shown}
    for row_idx, r in enumerate(rows):
        for col in custom_cols:
            cid = int(col["id"])
            raw_val = edited_df.iloc[row_idx][f"c_{cid}"]
            new_val = "" if pd.isna(raw_val) else str(raw_val)
            old_val = (r["cells"].get(cid) or {}).get("content") or ""
            if new_val != old_val:
                typed[(r["paper_id"], cid)] = (old_val, new_val)
    st.session_state[draft_key] = {"seed": draft["seed"], "live": typed}

    save_row = save_slot.container(horizontal=True, vertical_alignment="center", width="content",
                                   key=f"rm_save_row_{pid}_{active_tid}")
    if save_row.button(t("b4_save_changes", n=len(typed)), key=f"rm_save_cells_{pid}_{active_tid}",
                       type="primary", disabled=not typed, icon=":material/save:"):
        changed = len(typed)
        for (paper_id, cid), (_, new_val) in typed.items():
            mstore.upsert_matrix_cell(
                active_tid,
                cid,
                paper_id,
                new_val,
                source="manual",
                page_refs=page_markers(new_val),   # only the pages the text names
                append=False,
            )
        st.session_state.pop(draft_key, None)
        if changed:
            st.toast(t("rm_toast_cells_saved", n=changed))
            st.session_state["rm_toast"] = t("rm_toast_cells_saved", n=changed)
            st.rerun()
        else:
            st.toast(t("rm_toast_no_cell_changes"))


def _row_matches(row: Dict[str, Any], term: str) -> bool:
    """R-07: "Search the table" matches the paper data and the cell texts, case-insensitively."""
    needle = term.casefold()
    texts = [row.get("title_display"), row.get("author_year"), row.get("journal")]
    texts += [(cell or {}).get("content") for cell in (row.get("cells") or {}).values()]
    return any(needle in str(text or "").casefold() for text in texts)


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


PDF_MENU_LABELS = ("menu_assign_last", "menu_assign_to", "menu_note", "menu_note_placeholder", "menu_highlight_only", "menu_key_quote", "menu_copy_cite", "menu_copy_prompt", "menu_translate", "menu_scholar", "menu_remove", "copied", "copy_failed", "truncated", "prompt_paper", "prompt_page", "prompt_quote")


def _sections(outline: List[Dict[str, Any]], total: int) -> List[Dict[str, Any]]:
    """Outline entries with their last page; a PDF without an outline is cut into page ranges."""
    if not outline:
        step = max(1, -(-total // 8))
        return [{"level": 1, "title": f"p.{first}–{min(total, first + step - 1)}", "page": first, "anchor": "",
                 "end": min(total, first + step - 1)} for first in range(1, total + 1, step)]
    out = []
    for index, entry in enumerate(outline):
        following = next((later["page"] for later in outline[index + 1:] if later["level"] <= entry["level"]),
                         total + 1)
        out.append({**entry, "end": max(entry["page"], following - 1)})
    return out


def _reading_map(outline, total, cols, annotations, paper_cells) -> Dict[str, Any]:
    """Coverage of the active table for one paper, sent to the left panel of the viewer."""
    excerpts = [a for a in annotations if a.get("kind") == "highlight" and a.get("column_id") is not None]
    sections = _sections(outline, total)
    for section in sections:
        section["column_ids"] = sorted({a["column_id"] for a in excerpts
                                        if section["page"] <= a["page_num"] <= section["end"]})
    empty = [int(c["id"]) for c in cols
             if not str((paper_cells.get(int(c["id"])) or {}).get("content") or "").strip()]
    return {"sections": sections, "done": len(cols) - len(empty), "total": len(cols), "excerpts": len(excerpts),
            "empty_columns": empty}


def _suggested_column(sections, page: int, cols) -> Optional[int]:
    """The column the current section usually fills (Method/Sample or Limitation/Future), else None."""
    title = next((s["title"] for s in reversed(sections) if s["page"] <= page), "").lower()
    for group in ("method", "limits"):
        words = [word for code in LANG_NAMES for word in translate(code, "rm_suggest_words_" + group).split(",")]
        if any(word in title for word in words):
            return next((int(c["id"]) for c in cols if any(word in c["name"].lower() for word in words)), None)
    return None


def _translate_target() -> str:
    return {VI: "vi", ZH: "zh-TW"}.get(lang(), "en")


def _pdf_annotator_labels() -> Dict[str, str]:
    return {
        **{name: t("rm_pdf_" + name) for name in PDF_MENU_LABELS},
        "previous_page": t("rm_pdf_prev_page"),
        "next_page": t("rm_pdf_next_page"),
        "page": t("rm_pdf_page"),
        "document": t("rm_pdf_document"),
        "column": t("rm_pdf_column"),
        "highlight": t("rm_pdf_highlight"),
        "select_first": t("rm_pdf_select_first"),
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
        "outline": t("rm_map_tab"),
        "map_empty": t("rm_map_empty"),
        "map_empty_columns": t("rm_map_empty_columns"),
        "map_all": t("rm_map_all"),
        "map_no_notes": t("rm_map_no_notes"),
        "no_outline": t("rd_no_outline"),
        "navigation_panel": t("rd_pdf_panel"),
        # batch 4: templates the component fills in itself (R-02 C-numbers, R-05 pager, R-06 rail)
        "column_label": t("b4_col_label"),
        "column_tag": t("b4_col_number"),
        "prev_page_text": t("b4_prev_page_text"),
        "next_page_text": t("b4_next_page_text"),
        "page_of": t("b4_page_of"),
        "map_with_quotes": t("b4_map_with_quotes"),
    }


def _column_option_label(col: Dict[str, Any], cols: Optional[List[Dict[str, Any]]] = None) -> str:
    dot = _pastel_dot_for(col.get("color_hex") or "", int(col["col_order"]) - 5)
    return f"{dot} {column_label(col, cols, _short_col_name(col['name']))}"


def _request_assign(item_id: str) -> None:
    """Ask the browser component to assign its current text selection to the active column."""
    st.session_state[f"rm_assign_req_{item_id}"] = {"nonce": uuid4().hex}


def _render_column_details(
    iid: str,
    active_tid: int,
    cols: List[Dict[str, Any]],
    paper_cells: Dict[int, Dict[str, Any]],
) -> None:
    for idx, col in enumerate(cols):
        cid = int(col["id"])
        cell = paper_cells.get(cid) or {}
        content = str(cell.get("content") or "")
        page_refs = cell.get("page_refs") or []
        has_data = bool(content.strip())
        dot = _pastel_dot_for(col.get("color_hex") or "", idx)
        tick = " ✓" if has_data else ""
        pill_label = f"{dot} {column_label(col, cols, _short_col_name(col['name']))}{tick}"

        with st.expander(pill_label, key=f"rm_pill_pop_{active_tid}_{cid}_{iid}"):
            st.markdown(f"**{dot} {column_label(col, cols)}**")
            if col.get("ai_hint"):
                st.caption(col["ai_hint"])
            if page_refs:
                refs_str = ", ".join(f"p.{p}" for p in page_refs)
                st.caption(t("rm_c2_pill_page_refs", refs=refs_str))
            elif not has_data:
                st.caption(t("rm_c2_pill_empty_hint"))
            st.caption(t("rm_c2_pill_page_hint"))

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
                # typed text only claims the pages it names; an unchanged cell keeps its stored pages
                kept_refs = page_refs if new_val == content else page_markers(new_val)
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


def _citation_props(item: Dict[str, Any]) -> Dict[str, Any]:
    """What the browser needs for "copy with citation": short APA-style author, year and title."""
    author = mstore.format_author_year({**item, "year": None})
    return {"author": "" if author == "?" else author, "year": item.get("year"), "title": item.get("title") or ""}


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

    quote_text = clean_quote(str(event.get("quote_text") or ""))
    if action in ("assign_column", "highlight"):
        raw_cid = event.get("column_id")
        if active_tid is not None and raw_cid is not None and int(raw_cid) in col_by_id and quote_text:
            cid = int(raw_cid)
            col = col_by_id[cid]
            annot_id = mstore.add_highlight_and_assign_cell(
                project_id,
                paper_id,
                active_tid,
                cid,
                page_num,
                quote_text,
                event.get("rects") or [],
                col.get("color_hex") or event.get("color_hex") or mstore.pastel_color_for(0),
                note=clean_quote(str(event.get("note") or "")),
            )
            st.session_state[f"rm_sticky_col_{active_tid}"] = cid      # the next Enter goes to the same column
            st.session_state[f"rm_flash_{paper_id}"] = {"id": annot_id, "nonce": uuid4().hex}
            msg = t("rm_c2_toast_assigned", k=t("b4_col_number", n=column_number(col, list(col_by_id.values()))),
                    col=col["name"], page=page_num)
            st.toast(msg)
            st.session_state["rm_toast"] = msg
            st.rerun()

    elif action in ("highlight_only", "key_quote"):
        if quote_text:
            mstore.add_mark(project_id, paper_id, page_num, quote_text, event.get("rects") or [],
                            "key" if action == "key_quote" else "plain")
            st.session_state["rm_toast"] = t("rm_toast_marked", page=page_num)
            st.rerun()

    elif action == "unlink":
        annot_id = event.get("annotation_id")
        if annot_id is not None and mstore.unlink_annotation(int(annot_id), project_id, paper_id):
            st.session_state["rm_toast"] = t("rm_c2_toast_annot_deleted")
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


def _pick_reader_paper(header, papers: List[Dict[str, Any]], no_pdf: frozenset = frozenset()) -> Dict[str, Any]:
    marks = {"read": "✅ ", "skimmed": "👀 "}
    labels = {
        p["item_id"]: (
            ("⭐ " if p.get("starred") else "")
            + marks.get(p.get("read_status") or "", "")
            + (p.get("title") or mstore.format_author_year(p))
            + (f" · {t('b4_pdf_missing')}" if p["item_id"] in no_pdf else "")   # R-08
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
        width="stretch",
        on_change=lambda: st.session_state.update(rd_current=st.session_state.get("rd_pick")),
    )
    return next(p for p in papers if p["item_id"] == pick)


def _create_note_table_button(bar, pid: int) -> None:
    bar.button(
        t("b4_create_note_table"), key=f"rm_c2_go_matrix_{pid}", type="primary",
        on_click=st.session_state.update, args=({"rm_top_tab": "matrix", f"rm_tpl_dialog_{pid}": True},),
    )


def _template_dialog(project: Dict[str, Any]) -> None:
    """R-08: pick a template and create the first note table. The only st.dialog of the Reader."""
    pid = int(project["id"])
    flag = f"rm_tpl_dialog_{pid}"
    modes = ("tccm", "quant", "custom")

    def _close() -> None:
        st.session_state.pop(flag, None)

    @st.dialog(t("rm_empty_tables_title"), on_dismiss=_close)
    def show() -> None:
        pick_key = f"rm_tpl_pick_{pid}"
        if st.session_state.get(pick_key) not in modes:
            st.session_state[pick_key] = "tccm"
        mode = st.pills(t("rm_mode_label"), modes, key=pick_key,
                        format_func=lambda m: t(f"rm_tpl_{m}_title")) or "tccm"
        st.caption(t(f"rm_tpl_{mode}_cols"))
        if st.button(t("b4_create_table"), key=f"rm_tpl_create_{pid}", type="primary"):
            if mode == "custom":
                _init_builder_state(project, [], action="create", mode=mode)
            else:
                tid = mstore.create_matrix_table(
                    pid, _default_table_name(project["name"], 0), _preset_columns_for_mode(mode),
                )
                st.session_state[_active_table_key(pid)] = tid
                st.session_state["rm_toast"] = t("rm_toast_table_saved")
            _close()
            st.rerun()

    show()


def _header_table_picker(top, project: Dict[str, Any], tables: List[Dict[str, Any]], view: str) -> None:
    """R-01: the note-table picker sits in the header row ("Table: name"); with 0 tables the header shows
    "+ Create note table" instead of an empty picker (R-08)."""
    pid = int(project["id"])
    if not tables:
        _create_note_table_button(top, pid)
        return
    active_tid = _sync_active_table(pid, tables)
    tmap = {int(tb["id"]): tb for tb in tables}
    # same keys as before the move: rm_table_pick_{pid} on the Notes tab, rm_read_table_pick_{pid} on Read
    pick_key = f"rm_table_pick_{pid}" if view == "matrix" else f"rm_read_table_pick_{pid}"
    st.session_state[pick_key] = active_tid

    def _on_pick_table() -> None:
        st.session_state[_active_table_key(pid)] = int(st.session_state[pick_key])
        st.session_state.pop(f"rm_del_confirm_{pid}", None)

    # labels are made here, not in format_func: AppTest calls format_func outside the script run
    labels = {tid: _table_option_label(tb) for tid, tb in tmap.items()}
    top.selectbox(
        t("rm_pick_table"),
        list(tmap),
        format_func=labels.__getitem__,
        key=pick_key,
        label_visibility="collapsed",
        width=190,
        on_change=_on_pick_table,
    )


def _render_no_pdf_paper(project: Dict[str, Any], item: Dict[str, Any], papers: List[Dict[str, Any]],
                         pdf_ids: set) -> None:
    """R-08: the picked paper has no PDF: Upload PDF (primary), Find a free PDF, Pick another paper.
    A failed free-PDF download is a warning in place (FB-138)."""
    iid = item["item_id"]
    failed_key = f"rd_free_failed_{iid}"
    upload_open = f"rd_upload_open_{iid}"
    with st.container(border=True, key=f"empty_b4_no_pdf_{iid}"):
        st.markdown(f"### 📄 {t('b4_no_pdf_title')}")
        row = st.container(horizontal=True, gap="xsmall", vertical_alignment="center", key=f"rd_no_pdf_row_{iid}")
        if row.button(t("b4_upload_pdf"), key=f"rd_upload_pdf_{iid}", type="primary", icon=":material/upload:"):
            st.session_state[upload_open] = True
        fetch = row.button(t("b4_find_free_pdf"), key=f"rd_find_free_{iid}", icon=":material/travel_explore:")
        others = [p for p in papers if p["item_id"] != iid]
        if others and row.button(t("b4_pick_other"), key=f"rd_pick_other_{iid}", type="tertiary"):
            nxt = next((p for p in others if p["item_id"] in pdf_ids), others[0])
            st.session_state["rd_current"] = nxt["item_id"]   # rd_pick follows rd_current on the next run
            st.rerun()
        if fetch:
            with st.spinner(t("b4_find_free_pdf")):
                data, error = download_oa(item)
            if error or not data:
                st.session_state[failed_key] = error or "?"
            else:
                st.session_state.pop(failed_key, None)
                _attach_reader_pdf(item, data)
        if st.session_state.get(failed_key):
            st.warning(t("b4_free_pdf_failed"), icon=":material/error:")
        if st.session_state.get(upload_open) or st.session_state.get(failed_key):
            upload = st.file_uploader(t("b4_upload_pdf"), type=["pdf"], key=f"rd_upload_{iid}")
            if upload is not None and st.session_state.get(f"rd_upload_seen_{iid}") != upload.file_id:
                st.session_state[f"rd_upload_seen_{iid}"] = upload.file_id
                _attach_reader_pdf(item, upload.getvalue())


def _attach_reader_pdf(item: Dict[str, Any], data: bytes) -> None:
    """Store a PDF for a paper with the Library's own storage call, then reopen the Reader on it."""
    iid = item["item_id"]
    try:
        saved = library.attach_pdf(iid, data, base_dir=None, replace=False)
    except Exception:  # noqa: BLE001 - shown in place, never a traceback
        st.session_state[f"rd_free_failed_{iid}"] = "attach"
        return
    for key in (f"rd_free_failed_{iid}", f"rd_upload_open_{iid}"):
        st.session_state.pop(key, None)
    name = getattr(saved, "name", "") or ""
    st.session_state["rm_toast"] = t("ls_pdf_saved", filename=name) if name else t("lr_saved")
    st.session_state["rd_current"] = iid
    st.rerun()


def _render_read_tab(project: Dict[str, Any], item: Dict[str, Any], more) -> None:
    pid = int(project["id"])
    tables = mstore.list_matrix_tables(pid)
    active_tid = _sync_active_table(pid, tables)

    iid = item["item_id"]
    region = st.container(key="rd_read_region", gap=None)
    bar = region.container(horizontal=True, vertical_alignment="center", gap="xxsmall", key="rd_head_bottom")
    toolbar = bar.container(horizontal=True, vertical_alignment="center", gap="xxsmall",
                            width="content", key=f"rd_pdf_controls_{iid}")
    workspace = region.container(key="rd_read_workspace", gap=None)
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

    path_ok = bool(path and path.is_file())
    right = bar.container(horizontal=True, vertical_alignment="center", gap="xxsmall", wrap=False,
                          horizontal_alignment="right", key=f"rd_note_controls_{iid}")
    active_col = None
    if cols:
        by_id = {int(c["id"]): c for c in cols}
        col_key = f"rm_active_col_{active_tid}"
        picked = st.session_state.get(f"rm_pdf_annotator_{pid}_{iid}", {}).get("picked_column")
        if isinstance(picked, dict) and picked.get("event_id") != st.session_state.get(f"rm_picked_seen_{iid}"):
            st.session_state[f"rm_picked_seen_{iid}"] = picked.get("event_id")
            st.session_state[f"rm_sticky_col_{active_tid}"] = picked.get("column_id")
        if (sticky := st.session_state.pop(f"rm_sticky_col_{active_tid}", None)) in by_id:
            st.session_state[col_key] = sticky
        # Reassigning keeps the sticky choice alive while another paper or view is shown.
        st.session_state[col_key] = (st.session_state.get(col_key)
                                     if st.session_state.get(col_key) in by_id else next(iter(by_id)))
        # R-04: "Assigning to [● C1 · Theory] Assign  4/5 columns" in one compact row
        right.html(f'<span class="rez-b4-assign-label">{escape(t("b4_assigning_to"))}</span>', width="content")
        col_labels = {cid: _column_option_label(col, cols) for cid, col in by_id.items()}
        active_col = right.selectbox(
            t("b4_assigning_to"),
            list(by_id),
            format_func=col_labels.__getitem__,
            key=col_key,
            label_visibility="collapsed",
            width=190,
        )
        right.button(
            t("b4_assign"), key=f"rm_assign_{iid}", disabled=not path_ok, help=t("rm_assign_help"),
            type="primary", icon=":material/keyboard_return:", on_click=_request_assign, args=(iid,),
        )
        done = sum(bool(str((paper_cells.get(cid) or {}).get("content") or "").strip()) for cid in by_id)
        progress = t("b4_assign_progress_one" if len(cols) == 1 else "b4_assign_progress", x=done, n=len(cols))
        with right.popover(progress, key=f"rd_columns_{iid}", icon=":material/task_alt:",
                           help=t("rm_progress_help", done=done, total=len(cols))):
            _render_column_details(iid, active_tid, cols, paper_cells)

    # FB-135: the less used controls sit in one menu; R-01 puts the menu in the header row
    with more:
        _project_actions(pid, iid)  # first, so they are visible without scrolling
        st.divider()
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
        tone_key = "rd_paper_tone"
        saved_tone = store.get_pref(TONE_PREF)
        st.session_state[tone_key] = saved_tone if saved_tone in PAPER_TONES else "white"
        tone_labels = {tone: t("rm_tone_" + tone) for tone in PAPER_TONES}
        st.segmented_control(
            t("rm_tone_label"), PAPER_TONES, key=tone_key, format_func=tone_labels.__getitem__,
            on_change=lambda: store.set_pref(TONE_PREF, st.session_state.get(tone_key) or "white"),
        )

    pdf_b64 = _cached_pdf_base64(str(path), path.stat().st_mtime) if (path and path.is_file()) else ""
    annotations = mstore.list_pdf_annotations(pid, iid, table_id=active_tid)
    ratios = _pdf_page_ratios(str(path), path.stat().st_mtime) if pdf_b64 else []
    fields = store.reader_fields(iid, fields=FIELD_ORDER) if ratios else []
    with more:
        _legacy_evidence(iid, len(ratios), fields)
    pdf_id = ""
    if pdf_b64:
        stat = path.stat()
        pdf_id = hashlib.sha1(f"{path}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8")).hexdigest()
    focus_req = (st.session_state.pop(f"rd_jump_{iid}", None)
                 or st.session_state.get("rm_pdf_focus_request") or st.session_state.get(f"rm_pdf_focus_{iid}"))
    pk = _pg_key(iid)
    component_key = f"rm_pdf_annotator_{pid}_{iid}"
    component_state = st.session_state.get(component_key, {})
    tab_key = f"rd_panel_tab_{iid}"
    if component_state.get("panel_tab") in ("outline", "notes", "thumbnails"):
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
        settings = _pdf_toolbar(toolbar, iid, len(ratios))
        outline = _pdf_outline(path, len(ratios), fields)
        reading_map = _reading_map(outline, len(ratios), cols, annotations, paper_cells)
        reading_map["summary"] = t("rm_map_summary", done=reading_map["done"], total=reading_map["total"],
                                   excerpts=reading_map["excerpts"])
        suggested = _suggested_column(reading_map["sections"], initial_page, cols) if outline else None
        suggest = None
        if suggested is not None and suggested != active_col:
            name = next(c["name"] for c in cols if int(c["id"]) == suggested)
            suggest = {"column_id": suggested, "label": t("rm_suggest", col=_short_col_name(name)),
                       "help": t("rm_suggest_help")}
        settings.update(reading_map=reading_map, suggestion=suggest, panel_tab=panel_tab, outline=outline,
                        active_column_id=active_col,
                        assign_request=st.session_state.pop(f"rm_assign_req_{iid}", None),
                        cite=_citation_props(item), translate_to=_translate_target(),
                        paper_tone=st.session_state["rd_paper_tone"],
                        flash=st.session_state.pop(f"rm_flash_{iid}", None))
        _pdf_search_menu(toolbar, iid, path)
        _expand_button(toolbar)
    with workspace:
        event = render_pdf_annotator(
            pdf_b64,
            cols,
            annotations,
            labels={**_pdf_annotator_labels(), "notes_tab": t(
                "rm_map_notes", n=sum(a.get("kind") != "evidence" for a in annotations))},
            initial_page=initial_page,
            focus_request=focus_req,
            height=620,
            key=component_key,
            pdf_id=pdf_id or None,
            page_ratios=ratios,
            on_visible_page_change=lambda: None,
            viewer_settings=settings,
        )
    col_by_id = {int(c["id"]): c for c in cols}
    _handle_pdf_annotator_event(
        event,
        project_id=pid,
        paper_id=iid,
        active_tid=active_tid,
        col_by_id=col_by_id,
    )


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
    # R-00: the old 3rem padding put the sticky header 6 px over the content; style_b4.css sets both
    load_b4_css("reader", *(("reader_notes",) if st.session_state.get("rm_top_tab") == "matrix" else ()))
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
    pdf_ids = {p["item_id"] for p in pdf_papers}
    # R-08: papers of the project without a PDF are listed too, so they can get one here
    missing = [p for p in library.list_library_papers(project_id=active_pid) if p["item_id"] not in pdf_ids]
    papers = pdf_papers + missing

    # R-01: one header row: back, project, paper, note table, Read | Notes, the ... menu and "?".
    head = st.container(key="rd_head")
    top = head.container(horizontal=True, vertical_alignment="center", gap="xsmall", wrap=False,
                         key="rd_head_top")
    if top.button(t("rm_back_project"), key=f"rm_back_project_{active_pid}", icon=":material/arrow_back:",
                  help=chosen_project["name"]):
        _go_to_project(active_pid)
    top.selectbox(
        t("rm_project_picker"),
        list(project_map),
        format_func=lambda pid: project_map[pid]["name"],
        key="rm_project_select",
        label_visibility="collapsed",
        width=170,
        on_change=_on_project_change,
    )
    reading = st.session_state[tab_key] == "read"
    item = _pick_reader_paper(top, papers, frozenset(p["item_id"] for p in missing)) if papers and reading else None
    _header_table_picker(top, chosen_project, tables, st.session_state[tab_key])
    tab_labels = {
        "read": t("b4_tab_read"),
        "matrix": t("b4_tab_notes", n=len(tables)),
    }
    active_tab = top.segmented_control(
        t("rm_tab_switcher"),
        ("read", "matrix"),
        key=tab_key,
        format_func=tab_labels.__getitem__,
        label_visibility="collapsed",
    ) or "read"
    more = None
    if active_tab == "read" and item is not None and item["item_id"] in pdf_ids:
        more = top.popover("", key=f"rd_more_{item['item_id']}", icon=":material/more_horiz:",
                           help=t("rm_more_menu"))
    with top:
        help_tip("rm_help_short", "page_reader")

    if active_tab == "matrix":
        _render_matrix_tab(chosen_project)
    elif not papers:
        # R-08: project with no paper: one sentence, one primary button
        with st.container(border=True, key=f"empty_b4_no_paper_{active_pid}"):
            st.markdown(f"### 📚 {t('b4_no_paper_title')}")
            if st.button(t("rm_go_library"), key=f"rm_btn_go_lib_{active_pid}", type="primary",
                         icon=":material/library_books:"):
                _open_library_for_project(active_pid)
    elif item is not None and item["item_id"] not in pdf_ids:
        _render_no_pdf_paper(chosen_project, item, papers, pdf_ids)
    elif item is not None:
        _render_read_tab(chosen_project, item, more)
    if not tables and st.session_state.get(f"rm_tpl_dialog_{active_pid}"):
        _template_dialog(chosen_project)
