"""Standalone PDF reader and annotation event source."""

from collections.abc import Callable
from pathlib import Path

import streamlit as st

__all__ = ["render_pdf_annotator"]

_FRONTEND = Path(__file__).with_name("frontend")
_LABELS = {
    "previous_page": "Previous page",
    "next_page": "Next page",
    "page": "Page",
    "document": "PDF document",
    "column": "Annotation column",
    "highlight": "Highlight & assign",
    "select_first": "Select text in the PDF first.",
    "translations": "Saved translations",
    "translation_note": "Translation",
    "collapse": "Collapse",
    "expand": "Expand",
    "delete": "Delete",
    "loading": "Loading PDF…",
    "load_error": "The PDF could not be displayed.",
    "empty": "No PDF to display.",
    "thumbnails": "Thumbnails",
    "outline": "Outline",
    "no_outline": "No outline in this PDF.",
    "navigation_panel": "PDF navigation",
    "notes_tab": "Notes",
    "map_empty": "empty",
    "map_empty_columns": "Empty columns",
    "map_all": "All",
    "map_no_notes": "No notes for this paper yet.",
    "quote_missing": "The quote could not be located on this page.",
    "menu_assign_last": "Assign to current column",
    "menu_assign_to": "Assign to column…",
    "menu_note": "Assign with my note",
    "menu_note_placeholder": "One-line note, Enter to save",
    "menu_highlight_only": "Highlight only",
    "menu_key_quote": "Mark as key quote",
    "menu_copy_cite": "Copy with citation",
    "menu_copy_prompt": "Copy as AI prompt",
    "menu_translate": "Translate (opens browser)",
    "menu_scholar": "Google Scholar (opens browser)",
    "menu_remove": "Remove highlight and its note",
    "copied": "Copied.",
    "copy_failed": "The browser blocked copying.",
    "truncated": "Long text was shortened for the web page.",
    "prompt_paper": "Paper",
    "prompt_page": "PDF page",
    "prompt_quote": "Quote",
    # batch 4: templates the reader fills in (R-02 C-numbers, R-05 pager, R-06 rail legend)
    "column_label": "C{n} · {name}",
    "column_tag": "C{n}",
    "prev_page_text": "‹ Previous page",
    "next_page_text": "Next page ›",
    "page_of": "Page {p} / {n}",
    "map_with_quotes": "Sections with quotes",
}

_mount = st.components.v2.component(
    "rezc_pdf_annotator",
    html=(_FRONTEND / "index.html").read_text(encoding="utf-8"),
    css=(_FRONTEND / "reader.css").read_text(encoding="utf-8"),
    js=(_FRONTEND / "reader.js").read_text(encoding="utf-8"),
    isolate_styles=False,  # Use the browser's native Selection across text spans.
)


def render_pdf_annotator(
    pdf_base64: str,
    columns: list[dict],
    annotations: list[dict],
    labels: dict | None = None,
    initial_page: int = 1,
    focus_request: dict | None = None,
    height: int = 620,
    key: str | None = None,
    *,
    page_ratios: list[float] | None = None,
    on_visible_page_change: Callable[[], None] | None = None,
    viewer_settings: dict | None = None,
    pdf_id: str | None = None,
) -> dict | None:
    """Mount the reader and return a one-rerun annotation event, if any.

    Events contain action (assign_column, highlight_only, key_quote, unlink, ...), page_num, column_id,
    quote_text, color_hex and rects. Each rectangle has x, y, width and height
    as fractions of the displayed PDF page, measured from its top-left corner.
    Saved annotations can provide rects directly or in SQLite's rects_json.
    The caller handles persistence and translation and supplies localized labels.
    Change focus_request's nonce to initiate another cross-check on the same PDF.
    With pdf_id (and key), the PDF bytes are sent only until the browser reports
    that it holds this id, so reruns do not resend several megabytes.
    """
    layout = {"page_ratios": page_ratios, "page_radius": 3} if page_ratios is not None else {}
    callbacks = {"on_visible_page_change": on_visible_page_change} if on_visible_page_change else {}
    if viewer_settings is not None:
        callbacks["on_panel_tab_change"] = lambda: None
        callbacks["on_picked_column_change"] = lambda: None
    if pdf_id and key:
        callbacks["on_pdf_cached_change"] = lambda: None
        layout = {**layout, "pdf_id": pdf_id}
        if st.session_state.get(key, {}).get("pdf_cached") == pdf_id:
            pdf_base64 = ""
    result = _mount(
        data={
            "pdf_base64": pdf_base64,
            "columns": sorted(columns, key=lambda column: column["col_order"]),
            "annotations": annotations,
            "labels": {**_LABELS, **(labels or {})},
            "initial_page": initial_page,
            "focus_request": focus_request,
            **layout,
            **(viewer_settings or {}),
        },
        key=key,
        width="stretch",
        height=height,
        on_annotation_change=lambda: None,
        **callbacks,
    )
    return result.annotation
