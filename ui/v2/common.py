"""Shared helpers of the new interface: language, translation, navigation between pages.

The pages are registered by streamlit_app.py on every run (register_pages), so a page can send the
user to another one with go("gaps") without importing streamlit_app.py. open_tool("chat") opens the
screen and view that holds a tool of the classic ui/classic_tools.py (TOOL_ROUTES).
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import streamlit as st

from ui.v2.i18n import DEFAULT_LANG, LANG_NAMES, V2_TEXT, translate
from ui.v2.i18n_b4 import B4_TEXT
from ui.v2.i18n_b5 import B5_TEXT
from ui.v2.i18n_b7 import B7_TEXT
from ui.v2.i18n_studio import STUDIO_TEXT

# Matrix Studio translations.
for _lang, _table in STUDIO_TEXT.items():
    V2_TEXT[_lang].update(_table)
# Batch 4 translations (Reader, PDF component, Library), merged the same way.
for _lang, _table in B4_TEXT.items():
    V2_TEXT[_lang].update(_table)
for _lang, _table in B5_TEXT.items():
    V2_TEXT[_lang].update(_table)
for _lang, _table in B7_TEXT.items():
    V2_TEXT[_lang].update(_table)

# Batch 4: new CSS lives in style_b4.css. A section that starts with "/* === page: <name> === */" is served
# only on that page (load_b4_css), so no rule needs a page-wide :has() (slow on the Reader, see style_v2.py).
B4_CSS_FILE = Path(__file__).resolve().parent / "style_b4.css"
_B4_SECTION = re.compile(r"/\* === page: ([a-z_]+) === \*/")

LANG_KEY = "v2_lang"
_PAGES: Dict[str, object] = {}

# Where each tool of the classic ui/classic_tools.py lives in the unified interface: (page, view key, view).
# The view key is the st.segmented_control of that page.
# B2 (FB-17): four workspace screens. The earlier screens stay as hidden pages (old links keep
# working), but go() / open_view() send the user to the screen that now holds them, on that view.
# Redesign step 7 (FB-54): Home is gone; old links to it open Screen 1 (Papers).
# Research EZ (12/2026): the workspace is Scout -> Reader -> Lit Review; Home opens Scout.
ALIASES: Dict[str, Tuple[str, Dict[str, str]]] = {
    "home": ("scout", {}),
    "review": ("fix", {"v2_fix_view": "rows"}),
    "normalize": ("fix", {"v2_fix_view": "variables"}),
    "map": ("evidence", {"v2_ev_view": "map"}),
    "gaps": ("evidence", {"v2_ev_view": "gaps"}),
}
TOOL_ROUTES = {
    "ingest": ("library", "v2_lib_view", "import"),
    "find": ("library", "v2_lib_view", "more"),   # FB-54: Find papers lives under "More"
    "analyze": ("library", "v2_lib_view", "analyze"),
    "review": ("review", "v2_review_view", "table"),
    "normalize": ("normalize", "v2_norm_view", "table"),
    "graph": ("map", "v2_gaps_view", "explore"),
    "chat": ("gaps", "v2_gapwork_view", "chat"),
}
PENDING_KEY = "_pending_nav"
WORKFLOW = ("scout", "scout_library", "reader", "matrix_studio")
STEPS = len(WORKFLOW)
WORKFLOW_ICONS = {
    "scout": ":material/travel_explore:",
    "scout_library": ":material/library_books:",
    "reader": ":material/menu_book:",
    "litreview": ":material/insights:",
    "matrix_studio": ":material/table_view:",
}
NAV_KEYS = {page: f"nav_{page}" for page in WORKFLOW}
SCOUT_TITLES = set(NAV_KEYS.values())



def lang() -> str:
    value = st.session_state.get(LANG_KEY)
    return value if value in LANG_NAMES else DEFAULT_LANG


def t(key: str, **params) -> str:
    """Translated UI text of `key` in the current language (see ui/v2/i18n.py)."""
    return translate(lang(), key, **params)


def column_number(column: Dict, columns: Optional[Sequence[Dict]] = None) -> int:
    """R-02 / M-08: the C-number of a custom column, its 1-based place among the custom columns of its
    table (by col_order). The fixed paper-data columns are never numbered, so the first custom column is C1
    on Screen 3 (picker, tags, rail, notes table, legend, key 1) and on Screen 4."""
    if columns:
        ordered = sorted(columns, key=lambda item: int(item.get("col_order") or 0))
        for index, item in enumerate(ordered, start=1):
            if item.get("id") == column.get("id"):
                return index
    # custom columns are stored after the 4 fixed ones (col_order 5..4+n)
    return max(1, int(column.get("col_order") or 5) - 4)


def column_label(column: Dict, columns: Optional[Sequence[Dict]] = None, name: Optional[str] = None) -> str:
    """R-02 / M-08: "C1 · Theory", the one label of a custom column on Screen 3 and Screen 4."""
    return t("b4_col_label", n=column_number(column, columns),
             name=(column.get("name") or "") if name is None else name)


def load_b4_css(*pages: str) -> None:
    """Batch 4: inject style_b4.css: the common part (before the first page section) and the sections named
    in `pages`. Same st.html <style> pattern as the other page styles; a missing file is skipped quietly."""
    try:
        css = B4_CSS_FILE.read_text(encoding="utf-8")
    except OSError:
        return
    parts = _B4_SECTION.split(css)
    kept = [parts[0]] + [body for name, body in zip(parts[1::2], parts[2::2]) if name in pages]
    st.html("<style>" + "".join(kept) + "</style>")


def load_b5_css(*pages: str) -> None:
    css = B4_CSS_FILE.with_name("style_b5.css").read_text(encoding="utf-8")
    parts = _B4_SECTION.split(css)
    kept = [parts[0]] + [body for name, body in zip(parts[1::2], parts[2::2]) if name in pages]
    st.html("<style>" + "".join(kept) + "</style>")


def load_b7_css() -> None:
    st.html(B4_CSS_FILE.with_name("style_b7.css"))


def register_pages(pages: Dict[str, object], current: Optional[str] = None) -> None:
    _PAGES.clear()
    _PAGES.update(pages)
    st.session_state["_nav_current_page"] = current


def resolve(page: str, views: Optional[Dict[str, str]] = None) -> Tuple[str, Dict[str, str]]:
    """The screen that holds `page` now (ALIASES) and the views to open there. Only when that
    screen is registered (a unit test may register the old pages only)."""
    views = dict(views or {})
    if page in ALIASES and ALIASES[page][0] in _PAGES:
        new, extra = ALIASES[page]
        return new, {**extra, **views}
    return page, views


def go(name: str) -> None:
    """Switch to a registered page (no-op when it is not registered, e.g. in a unit test)."""
    name, views = resolve(name)
    if views:
        open_view(name, views)
        return
    page = _PAGES.get(name)
    if page is not None:
        st.switch_page(page)


def open_view(page: str, views: Optional[Dict[str, str]] = None) -> None:
    """Open a page on given segmented-control views. The views are applied by apply_pending_nav()
    at the top of the next run, before any widget exists (a drawn widget's key cannot be set)."""
    page, views = resolve(page, views)
    st.session_state[PENDING_KEY] = {"page": page, "views": views}
    page_obj = _PAGES.get(page)
    if page_obj is not None and page == st.session_state.get("_nav_current_page"):
        st.rerun()
    if page_obj is not None:
        st.switch_page(page_obj)


def open_tool(tool: str) -> None:
    """Open the screen and view that holds a tool (see TOOL_ROUTES)."""
    page, key, view = TOOL_ROUTES.get(tool, TOOL_ROUTES["ingest"])
    open_view(page, {key: view})


def apply_pending_nav() -> Optional[str]:
    """Called by streamlit_app.py before the pages run: sets the requested views and returns the page
    to switch to when the request came from a callback (which cannot switch pages itself)."""
    req = st.session_state.pop(PENDING_KEY, None)
    if not req:
        return None
    page, views = resolve(req.get("page") or "", req.get("views"))
    for key, value in views.items():
        st.session_state[key] = value
    return page or None


def page_header(icon: str, title_key: str, caption_key: str, step: Optional[int] = None,
                help_page: Optional[str] = None, embedded: bool = False, show_kpi: bool = True) -> None:
    """Header card (FB-90, "Research Lab" look): breadcrumb, title, caption on the left; the step pills
    and the "?" that explains the whole page (text key help_page_<help_page>) on the right; then the KPI
    tiles of the Scout screens (or the classic status line). The large emoji H1 is gone; `icon` is kept
    for the hidden older pages' callers. embedded: drawn inside another screen, which has the title: caption only."""
    if embedded:
        st.caption(t(caption_key))
        return
    # Workflow titles identify the current screen even for callers with legacy step numbers.
    if title_key in SCOUT_TITLES:
        step = WORKFLOW.index(title_key.removeprefix("nav_")) + 1
    title = re.sub(r"^\d+\.\s*", "", t(title_key))   # "1. Scout & Shortlist" -> the step pills carry the number
    crumb = "Research EZ" + (f" · {t('step_badge', n=step, total=STEPS)}" if step is not None else "")
    with st.container(key="page_head"):
        left, right = st.columns([0.45, 0.55], vertical_alignment="center")   # FB-91: four step pills + "?" on one row
        left.html(f'<p class="rez-crumb">{escape(crumb)}</p><h1 class="rez-title">{escape(title)}</h1>'
                  f'<p class="rez-sub">{escape(t(caption_key))}</p>')
        with right:
            row = st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                               gap="small", key="page_head_tools")
            with row:
                if step is not None:
                    stepper(step)
                if help_page:
                    help_tip("help_page_" + help_page, "page_" + help_page)
    if step is not None and show_kpi:
        scout_status_bar() if title_key in SCOUT_TITLES else status_bar()


def page_header_card(title: str, step: int, help_key: str, *, key: str, help_id: str,
                     details: Sequence[str] = (), back: Optional[Tuple[str, Callable[[], None]]] = None):
    """Draw the shared workspace header and return the controls row directly below it."""
    with st.container(key="b7_workspace_header", gap="small"):
        card = st.container(horizontal=True, vertical_alignment="center", gap="small",
                            key=f"b7_header_{key}", wrap=False)
        if back:
            label, action = back
            if card.button(label, key=f"b7_back_{key}", icon=":material/arrow_back:"):
                action()
        card.html(f'<h1 class="rez-b7-title">{escape(title)}</h1>', width="content")
        with card.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                            gap="xsmall", key="b7_workspace_steps", wrap=False):
            stepper(step)
            help_tip(help_key, help_id, details=details)
        return st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                            gap="xsmall", wrap=False, key=f"b7_toolbar_{key}")


def stepper(step: int) -> None:
    """FB-54: a clickable stepper in workflow order. Every step can be
    opened at any time (no blocking gate); the current one is highlighted. FB-90: short labels, drawn as
    one rounded pill bar (style_v2.css .st-key-stepper). FB-91: the bold number is drawn as a dot (lime on the
    current, forest step)."""
    row = st.container(horizontal=True, key="stepper", gap="xxsmall", width="content")
    on_sub = st.session_state.get("pf_dialog_page") in ("scout-history", "scout-zotero")
    for i, page in enumerate(WORKFLOW, start=1):
        label = f"**{i}** {t('step_short_' + page)}"
        if row.button(label, key=f"stepper_{page}", type="primary" if i == step else "tertiary",
                      help=t("step_badge", n=i, total=STEPS)) and (i != step or on_sub):
            go(page)


def kpi_row(tiles: Sequence[Tuple[str, str, object]], key: str) -> None:
    """FB-90 / FB-91: a strip of Spark stat cards. tiles = (icon, label, value[, tone[, badge]]); tone: "",
    "amber", "green" or "feature" (the dark forest featured card; `badge` is its lime note). Labels come from
    t(); everything is escaped."""
    cells = []
    for tile in tiles:
        icon, label, value = tile[:3]
        tone_name = tile[3] if len(tile) > 3 and tile[3] else ""
        feature = tone_name == "feature"
        tone = f" tone-{tone_name}" if tone_name and not feature else ""
        badge = (f'<span class="rez-kpi-badge">{escape(str(tile[4]))}</span>'
                 if feature and len(tile) > 4 and tile[4] else "")
        cells.append(f'<div class="rez-kpi{" rez-kpi-feature" if feature else ""}">'
                     f'<div class="rez-kpi-icon{tone}" aria-hidden="true">{escape(str(icon))}</div>'
                     f'<div class="rez-kpi-meta">{badge}<span class="rez-kpi-value">{escape(str(value))}</span>'
                     f'<span class="rez-kpi-label" title="{escape(str(label))}">{escape(str(label))}</span></div></div>')
    with st.container(key=key):
        st.html(f'<div class="rez-kpi-grid">{"".join(cells)}</div>')


def next_step_button(page: str) -> None:
    """FB-54: one "Next step →" button at the bottom of screens 1-3 (never locked)."""
    if page not in WORKFLOW or page == WORKFLOW[-1]:
        return
    nxt = WORKFLOW[WORKFLOW.index(page) + 1]
    st.divider()
    c1, c2 = st.columns([0.62, 0.38], vertical_alignment="center")
    ready = _step_ready(page)
    c1.caption(t("next_step_hint") if ready else t("next_step_empty_" + page))
    if c2.button(t("next_step_btn", step=t(NAV_KEYS[nxt])), key="next_step_btn",
                 type="primary" if ready else "secondary", width="stretch"):
        go(nxt)


def _step_ready(page: str) -> bool:
    """UX walk 2026-12-04: the Next button is primary only when this step has produced something
    (never locked: the user may still move on)."""
    try:
        from core import scout_store as store
        items = store.list_shortlist()
    except Exception:  # noqa: BLE001
        return page != "reader"
    if page == "scout":
        return bool(items)
    if page == "reader":
        from core import reader_matrix_store as matrix

        project_id = st.session_state.get("rd_library_project")
        if not isinstance(project_id, int):
            return False
        papers = [item for item in items if item.get("project_id") == project_id]
        if any(paper.get("read_at") or paper.get("read_status") == "read" for paper in papers):
            return True
        return any(
            (cell.get("content") or "").strip()
            for table in matrix.list_matrix_tables(project_id)
            for paper in papers
            for cell in matrix.get_paper_matrix_cells(table["id"], paper["item_id"]).values()
        )
    return True


def scout_status_bar() -> None:
    """The stat cards on the three Scout screens (FB-90; FB-91 Spark: four cards, the last one the dark
    featured card with the key papers and the next action)."""
    try:
        from core import scout_store as store
        items = store.list_shortlist()
        cards = len(store.list_cards())
    except Exception:  # noqa: BLE001 - a status strip must never break a page
        return
    n_pdf = store.count_with_pdf(items)
    n_read = sum(1 for i in items if i.get("read_at") or i.get("read_status") == "read")
    kpi_row([("📚", t("kpi_shortlist"), len(items)),
             ("📄", t("kpi_pdf"), n_pdf),
             ("✅", t("kpi_read_any"), n_read, "green"),
             ("⭐", t("kpi_star"), sum(1 for i in items if i.get("starred")), "feature",
              next_action(len(items), n_pdf, n_read, cards))], key="kpi_scout")


def next_action(n_items: int, n_pdf: int, n_read: int, n_cards: int) -> str:
    """The one next thing to do, shown on the featured card (FB-91)."""
    if not n_items:
        return t("kpi_next_scout")
    if n_pdf < n_items:
        return t("kpi_next_pdf", n=n_items - n_pdf)
    if n_read < n_pdf:
        return t("kpi_next_read", n=n_pdf - n_read)
    if not n_cards:
        return t("kpi_next_frame")
    return t("kpi_next_cards", n=n_cards)


def status_bar() -> None:
    """FB-11 / FB-17: one line on every workspace screen with the counts that say nothing is lost:
    papers, extracted, rows to check, rows active, provisional tests, hidden rows (should be 0)."""
    try:
        from core.flags import status_counts
        c = status_counts()
    except Exception:  # noqa: BLE001 - a status line must never break a page
        return
    st.caption(t("sb_line", **c) + ("  ·  " + t("sb_rejected", n=c["rejected"]) if c.get("rejected") else ""))


def empty_state(icon: str, title_key: str, body_key: str,
                actions: Sequence[Tuple[str, Callable[[], None], str]] = (), **params) -> None:
    """A guided empty state: what is missing, why it matters, and buttons to fix it.
    actions = [(label key, callback, widget key)]; the first action is the primary one."""
    with st.container(border=True, key=f"empty_{title_key}"):
        st.markdown(f"### {icon} {t(title_key, **params)}")
        st.markdown(t(body_key, **params))
        if actions:
            cols = st.columns(len(actions))
            for i, (label_key, callback, key) in enumerate(actions):
                # called in the script, not as on_click: st.switch_page does not work in callbacks
                if cols[i].button(t(label_key), key=key, type="primary" if i == 0 else "secondary",
                                  width="stretch"):
                    callback()


def help_tip(text_key: str, key: str, *, details: Sequence[str] = (), **params) -> None:
    """A small round "?" button; a click opens a short explanation of the feature next to it."""
    with st.popover("?", key=f"help_{key}", help=t("help_tip_hint")):
        st.markdown(t(text_key, **params))
        for detail in details:
            st.markdown(t(detail))


def section_title(title: str, help_key: str, key: str, level: int = 4, **params) -> None:
    """A section heading with its "?" explanation on the right."""
    row = st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                       wrap=False, key=f"sec_head_{key}")
    row.markdown(f"{'#' * level} {title}")
    with row:
        help_tip(help_key, key, **params)


def state_badge(state: str) -> str:
    """Markdown badge for a step state (todo / active / done)."""
    color = {"done": "green", "active": "orange", "todo": "gray"}.get(state, "gray")
    return f":{color}-badge[{t('state_' + state)}]"


def verify_badge(status: str) -> str:
    color = {"VERIFIED": "green", "PAGE_FIXED": "blue", "UNVERIFIED": "red"}.get(status, "gray")
    return f":{color}-badge[{t('vs_' + status)}]"


def fmt_list(values: List[str], limit: int = 6) -> str:
    vals = [v for v in values if v]
    more = len(vals) - limit
    return ", ".join(vals[:limit]) + (f" (+{more})" if more > 0 else "")
