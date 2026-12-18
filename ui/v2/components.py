"""Reusable pieces of the new interface: 1-click evidence, evidence card, metric cards.

1-click evidence, two levels (as in the wireframe):
  - evidence_chip(): an st.popover "Kim_2024, p.12" with the quote and its metadata only (fast:
    text from the database, no PDF work).
  - "View PDF page" (inside the chip, the review card and the gap card): an st.dialog with the
    page rendered from the local PDF (PyMuPDF) when the file is on this computer, otherwise the
    stored page text with the quote marked. Page numbers are PDF pages.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional

import streamlit as st

import core.db as db
from core.evidence import card_events
from core.review import highlight_quote
from ui.v2.common import t, verify_badge
from ui.v2.progress import verify_key

SIGN_ICON = {"+": "➕", "-": "➖", "0": "⭕", "~": "〰️"}
FORM_SIGN = {"linear_positive": "+", "linear_negative": "-", "not_significant": "0", "nonlinear": "~"}
PAPERS_DIR = Path("data/papers")   # same folder as ui/classic_tools.py
CHIP_MAX = 16                      # label budget: citekey cut with … after 16 characters


def pdf_path(citekey: str) -> Optional[Path]:
    """The paper's PDF on this computer (data/papers/<pdf_filename>, else original_path), or None."""
    paper = db.get_paper(citekey) or {}
    for cand in (PAPERS_DIR / (paper.get("pdf_filename") or f"{citekey}.pdf"), paper.get("original_path")):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


@st.cache_data(show_spinner=False, max_entries=64)
def render_page_png(path: str, page: int, mtime: float, quote: str = ""):
    """(page PNG with the quote boxed in yellow, zoomed PNG of the quote or None, found), or None.
    page is the 1-based PDF page number; mtime is only part of the cache key (core/pdf_mark.py)."""
    from core.pdf_mark import render_marked_page
    return render_marked_page(path, page, quote)


def _show_evidence(citekey: str, page: Optional[int], quote: str, status: str,
                   verified_page: Optional[int]) -> None:
    show_page = int(verified_page or page or 0)   # the page that is shown: where the quote was found
    st.markdown(f"**{citekey}** · {t('ev_page', page=show_page or '?')} · {verify_badge(status)}")
    if verified_page and page and verified_page != page:
        st.caption(t("ev_page_fixed", ai=page, found=verified_page))
    with st.container(border=True, key="ev_quote_box"):
        st.caption(t("ev_original_label"))
        st.markdown(f"_{quote}_" if quote else t("ev_no_quote"))
    if not show_page:
        st.info(t("ev_no_page_text"))
        return
    tab_img, tab_txt = st.tabs([t("ev_tab_image"), t("ev_tab_text")])
    with tab_img:
        path = pdf_path(citekey)
        shot = render_page_png(str(path), show_page, path.stat().st_mtime, quote) if path else None
        if shot:
            full, crop, found = shot
            if crop:
                st.caption(t("ev_zoom_caption"))
                st.image(crop, width="stretch")
            elif quote:
                st.caption(t("ev_mark_not_found"))
            st.image(full, width="stretch")
        else:
            st.info(t("ev_no_pdf_file"))
    with tab_txt:
        text = db.get_page_text(citekey, show_page)
        if not text:
            st.info(t("ev_no_page_text"))
        else:
            box, found = highlight_quote(text, quote)
            if not found:
                st.warning(t("ev_quote_not_found"))
            st.markdown(box, unsafe_allow_html=True)


def open_evidence(citekey: str, page: Optional[int], quote: str, status: Optional[str] = None,
                  verified_page: Optional[int] = None) -> None:
    st.dialog(t("ev_dialog_title"), width="large")(_show_evidence)(
        citekey, page, quote or "", verify_key(status), verified_page)


def view_pdf_button(citekey: str, page: Optional[int], quote: str, key: str, status: Optional[str] = None,
                    verified_page: Optional[int] = None, primary: bool = False) -> None:
    if st.button(f"👁 {t('ev_btn_view_pdf')}", key=key, help=t("ev_button_help"),
                 type="primary" if primary else "secondary"):
        open_evidence(citekey, page, quote, status, verified_page)


def chip_label(citekey: str, page: Optional[int]) -> str:
    ck = citekey if len(citekey) <= CHIP_MAX else citekey[:CHIP_MAX - 1] + "…"
    return t("ev_chip", ck=ck, page=page if page is not None else "?")


def evidence_chip(q: Dict, key: str) -> None:
    """Popover chip: quote + page + sign + role + verify status; button inside opens the PDF page."""
    ck = q.get("citekey") or ""
    with st.popover(chip_label(ck, q.get("page")), help=t("ev_chip_help")):
        status = verify_key(q.get("verify_status"))
        sign = q.get("sign") or FORM_SIGN.get(q.get("functional_form") or "", "")
        role = q.get("role") or q.get("structural_role") or ""
        bits = [verify_badge(status)]
        if sign:
            bits.append(f"{SIGN_ICON.get(sign, '')} {t('sign_' + {'+': 'pos', '-': 'neg', '0': 'ns', '~': 'nl'}[sign])}")
        if role in ("direct", "mediation", "moderation", "author_statement"):
            bits.append(t("role_" + role))
        st.markdown(" · ".join(bits))
        st.caption(t("ev_original_label"))
        quote = (q.get("quote") or "").strip()
        st.markdown(f"_{quote}_" if quote else t("ev_no_quote"))
        view_pdf_button(ck, q.get("page"), q.get("quote") or "", f"{key}_pdf", q.get("verify_status"),
                        q.get("verified_page"))


def chips_row(quotes, key: str, limit: int = 8) -> None:
    quotes = list(quotes)
    if not quotes:
        return
    cols = st.columns(min(len(quotes[:limit]), 4))
    for i, q in enumerate(quotes[:limit]):
        with cols[i % len(cols)]:
            evidence_chip(q, key=f"{key}_{i}")
    if len(quotes) > limit:
        st.caption(t("ev_more_quotes", n=len(quotes) - limit))


def pdf_chips(quotes, key: str, limit: int = 8) -> None:
    """Redesign step 8 (FB-60): clickable [citekey, p.X] chips; ONE click opens the PDF dialog with the
    quote boxed on its page (the popover chips of evidence_chip need two clicks)."""
    quotes = [q for q in quotes if q.get("citekey")]
    if not quotes:
        return
    row = st.container(horizontal=True, gap="small", key=f"pdfchips_{key}")
    for i, q in enumerate(quotes[:limit]):
        page = q.get("verified_page") or q.get("page")
        ck = q["citekey"] if len(q["citekey"]) <= CHIP_MAX else q["citekey"][:CHIP_MAX - 1] + "…"
        label = f"[{ck}, p.{page if page is not None else '?'}]"
        if row.button(label, key=f"{key}_{i}", type="tertiary", help=(q.get("quote") or "")[:300] or t("ev_no_quote")):
            open_evidence(q["citekey"], q.get("page"), q.get("quote") or "", q.get("verify_status"),
                          q.get("verified_page"))
    if len(quotes) > limit:
        st.caption(t("ev_more_quotes", n=len(quotes) - limit))


def render_card(card: Dict, key: str, max_quotes: int = 12) -> None:
    """Evidence card of one X -> Y pair (core.evidence.build_card), translated line by line."""
    with st.container(border=True, key=f"card_{key}"):
        for code, params in card_events(card):
            if code == "evcard_title":
                st.markdown(f"#### {params['x']} → {params['y']}")
            elif code == "evcard_verdict":
                st.markdown(f"**{t('ev_evcard_verdict')}** {t('evverdict_' + params['verdict'])}")
            elif code == "evcard_strength":
                st.markdown(f"**{t('ev_evcard_strength')}** {t('evstrength_' + params['strength'])}")
            else:
                st.markdown("- " + t("ev_" + code, **params))
        quotes = card.get("quotes") or []
        if quotes:
            st.markdown(f"**{t('ev_quotes_title', n=len(quotes))}**")
            chips_row(quotes, key=f"{key}_q", limit=max_quotes)


def metric_card(step_no: int, title: str, value: str, sub: str, key: str) -> None:
    with st.container(border=True, key=f"mc_{key}"):
        st.caption(f"{step_no}. {title}")
        st.markdown(f"### {value}")
        st.caption(sub)
