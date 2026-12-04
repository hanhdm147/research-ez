"""Screen 4 - Map: gap map | knowledge graph | explore (segmented control).

Everything is computed in Python from APPROVED relationships and CONFIRMED variables
(core.graph / core.gap_map / core.evidence / core.gaps). No LLM call happens on this screen.
- Gap map (split [1.5, 1]): click a cell -> its evidence card on the right (direct / mediated /
  moderation counts kept apart by core.evidence), every quote is an evidence chip.
- Knowledge graph: the construct network of core.gap_map.network_figure.
- Explore: the "Graph & gap map" tab of the classic APP.py (filters, tables, exports), drawn here
  by ui/classic_embed.py.
view_gaps() (the deterministic gap candidates of core.gaps, each with its evidence chips) is
shown by the Gaps screen (page_gapwork.py).
"""

from __future__ import annotations

import streamlit as st

from ui.classic_embed import embed_classic
from ui.v2.common import empty_state, go, open_tool, page_header, section_title, t
from ui.v2.components import chips_row, render_card
from ui.v2.progress import collect_stats, gap_line

VIEWS = ("map", "graph", "explore")
LEVELS = ("native", "family")
GAP_TYPE_ICON = {1: "⚡", 2: "🕳️", 3: "🌍", 5: "📏", 6: "📚", 8: "✍️"}
STRENGTH_COLOR = {"high": "red", "medium": "orange", "low": "gray"}
MAX_GAPS = 40


def _theme() -> str:
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:  # no browser (tests)
        return "light"


def _view_map(tests) -> None:
    from core.evidence import build_card, load_paper_meta, pairs_with_evidence
    from core.gap_map import build_cells, gap_cells, make_figure

    cells, rows, cols = build_cells(tests)
    st.markdown(t("gp_map_summary", tests=sum(c["n"] for c in cells.values()),
                  pairs=sum(1 for c in cells.values() if c["n"]), gaps=len(gap_cells(cells, rows, cols))))
    pairs = pairs_with_evidence(tests)
    left, right = st.columns([1.5, 1])
    with left:
        labels = {s: t("gm_l_" + s) for s in ("positive", "negative", "mixed", "ns", "nonlinear", "empty")}
        labels.update(x=t("gm_axis_x"), y=t("gm_axis_y"), hover_tests=t("gm_hover_tests"),
                      hover_papers=t("gm_hover_papers"), hover_mods=t("gm_hover_mods"),
                      hover_empty=t("gm_hover_empty"))
        event = st.plotly_chart(make_figure(cells, rows, cols, labels, theme=_theme()), key="gp_map",
                                on_select="rerun", selection_mode="points", width="stretch",
                                config={"displayModeBar": False})
        st.caption(t("gp_map_hint"))
    pts = (getattr(getattr(event, "selection", None), "points", None) or []) if event else []
    picked = (pts[0].get("y"), pts[0].get("x")) if pts else None   # y axis = X construct, x axis = Y
    if picked and all(picked):
        st.session_state["gp_cell"] = picked
    pair = st.session_state.get("gp_cell") or (pairs[0] if pairs else None)
    with right:
        if not pair:
            st.info(t("gp_no_pairs"))
            return
        contexts, info = load_paper_meta()
        render_card(build_card(tests, pair[0], pair[1], contexts, info), key="gp_card", max_quotes=8)


def _view_graph(tests) -> None:
    from core.gap_map import network_figure
    from core.graph import build_graph

    g = build_graph(tests)
    st.caption(t("gp_graph_caption", nodes=g.number_of_nodes(), edges=g.number_of_edges()))
    st.plotly_chart(network_figure(g, {"node_hover": t("gp_net_hover")}, theme=_theme()), key="gp_net",
                    width="stretch", config={"displayModeBar": False})


def _gap_title(g) -> str:
    pair = " → ".join(v for v in (g.get("x"), g.get("y")) if v) or t("gp_no_pair")
    return f"{GAP_TYPE_ICON.get(g['type'], '•')} {t('gaptype_' + str(g['type']))} · {pair}"


def _pin(gap_id: str) -> None:
    st.session_state["gp_anchor"] = gap_id


def view_gaps() -> None:
    from core.gaps import find_gaps_in_db

    report = find_gaps_in_db()
    gaps = report["gaps"]
    if not gaps:
        st.info(t("gp_no_gaps"))
        return
    types = sorted({g["type"] for g in gaps})
    counts = {k: sum(1 for g in gaps if g["type"] == k) for k in types}
    c1, c2 = st.columns([0.65, 0.35], vertical_alignment="bottom")
    chosen = c1.pills(t("gp_filter_type"), types, selection_mode="multi", key="gp_types",
                      format_func=lambda k: f"{GAP_TYPE_ICON.get(k, '')} {t('gaptype_' + str(k))} ({counts[k]})")
    strong_only = c2.toggle(t("gp_strong_only"), key="gp_strong", help=t("gp_strong_help"))
    shown = [g for g in gaps if (not chosen or g["type"] in chosen)
             and (not strong_only or g.get("strength") in ("high", "medium"))]
    shown.sort(key=lambda g: ({"high": 0, "medium": 1, "low": 2}.get(g.get("strength"), 3), -g.get("score", 0)))
    st.caption(t("gp_gaps_note", n=len(shown)))

    left, right = st.columns([0.58, 0.42])
    with left:
        for i, g in enumerate(shown[:MAX_GAPS]):
            code, params = gap_line(g)
            with st.container(border=True, key=f"gapc_{i}"):
                strength = g.get("strength") or "low"
                st.markdown(f":{STRENGTH_COLOR.get(strength, 'gray')}-badge[{t('gstrength_' + strength)}] "
                            f"**{_gap_title(g)}**")
                st.markdown(t("gapr_" + code, **params))
                st.caption(t("gp_counts", tests=g.get("n_tests", 0), papers=g.get("n_papers", 0)))
                chips_row(g.get("evidence") or [], key=f"gp_ev_{i}", limit=8)
                st.button(f"📌 {t('gp_btn_pin')}", key=f"gp_pin_{i}", on_click=_pin, args=(g["gap_id"],),
                          help=t("tip_pin"))
        if len(shown) > MAX_GAPS:
            st.caption(t("gp_more_gaps", n=len(shown) - MAX_GAPS))
        with st.expander(t("gp_not_evaluable_title")):
            for n in report.get("not_evaluable") or []:
                st.markdown(f"- {t('gaptype_' + str(n['type']))}: {t('gpne_' + n['reason_code'])}")
    with right, st.container(border=True, key="gp_chat"):
        section_title(f"💬 {t('gp_chat_title')}", "help_gp_chat", "gp_chat")
        anchor = next((g for g in gaps if g["gap_id"] == st.session_state.get("gp_anchor")), None)
        if anchor:
            st.markdown(t("gp_anchor", title=_gap_title(anchor)))
        else:
            st.caption(t("gp_anchor_none"))
        st.caption(t("gp_agent_where"))
        if st.button(f"💬 {t('gp_btn_agent_classic')}", key="gp_agent_classic", width="stretch", help=t("tip_agent")):
            open_tool("chat")


def alias_notes(tests, families) -> None:
    """≈ badges (FB-12): cross-theory aliases are kept apart at the native level, and a family that
    groups such a pair makes its family-level counts rest on that alias link."""
    from core.roles import alias_links, family_alias_notes
    if families:
        shown = {t_["x"] for t_ in tests} | {t_["y"] for t_ in tests}
        for fam, links in family_alias_notes(families).items():
            if fam in shown:
                st.caption(t("gp_alias_family", fam=fam, pairs="; ".join(f"{a} ≈ {b}" for a, b in links)))
        return
    names = sorted({t_["x"] for t_ in tests} | {t_["y"] for t_ in tests})
    links = alias_links(names)
    if links:
        st.caption(t("gp_alias_native", pairs="; ".join(f"{a} ≈ {b}" for a, b in links)))


def no_tests_state() -> bool:
    """Guided empty state when no approved relationship with confirmed variables exists yet.
    Returns True when it was drawn (the caller then stops)."""
    stats = collect_stats()
    if stats["n_tests"]:
        return False
    if not stats["n_approved"]:
        empty_state("🔒", "gp_empty_title", "gp_empty_no_approved",
                    [("gp_btn_review", lambda: go("review"), "gp_empty_review")], n=stats["n_rels"])
    else:
        empty_state("🧩", "gp_empty_title", "gp_empty_no_vars",
                    [("gp_btn_normalize", lambda: go("normalize"), "gp_empty_norm")],
                    n=stats["n_approved"], skipped=stats["n_skipped"])
    return True


def render(embedded: bool = False) -> None:
    page_header("🗺️", "nav_map", "gp_caption", step=3, help_page="map", embedded=embedded)
    if st.session_state.get("v2_gaps_view") not in VIEWS:
        st.session_state["v2_gaps_view"] = "map"
    view = st.segmented_control(t("gp_view"), VIEWS, key="v2_gaps_view", label_visibility="collapsed",
                                format_func=lambda v: t("gp_view_" + v)) or "map"
    if view == "explore":   # the Graph & gap map tab of the classic APP.py (filters, tables, export)
        embed_classic("graph")
        return
    if no_tests_state():
        return
    from core.evidence import load_tests

    # FB-12 (step 6): native constructs or cross-theory families; families never merge silently
    if st.session_state.get("gp_level") not in LEVELS:
        st.session_state["gp_level"] = "native"
    level = st.segmented_control(t("gp_level"), LEVELS, key="gp_level", help=t("gp_level_help"),
                                 format_func=lambda v: t("gp_level_" + v)) or "native"
    families = None
    if level == "family":
        import core.db as db
        families = db.family_map() or None
        if not families:
            st.caption(t("gp_level_no_family"))
    tests, skipped = load_tests(families)
    alias_notes(tests, families)
    if skipped:
        st.caption(t("gp_skipped", n=len(skipped)))
    if view == "map":
        _view_map(tests)
    else:
        _view_graph(tests)
