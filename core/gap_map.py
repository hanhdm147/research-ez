"""Step 5B: the gap map - a grid of construct pairs (rows = independent, columns = dependent).

Each cell counts the tests of X -> Y (direct rows only since the v5 batch; see core/graph.py):
  empty     no test of this pair in the approved data -> a POSSIBLE gap
  positive  all tests positive          negative  all tests negative
  mixed     results disagree (e.g. positive and not significant)  -> shown with ⚡
  ns        only "not significant"      nonlinear only nonlinear findings
An empty cell is only a hint: the two constructs may simply be unrelated. Step 6 judges it.

Colours (validated with the dataviz skill's palette checker, light and dark): blue = positive,
red = negative, yellow = mixed (the ⚡ symbol and the count are always written in the cell,
so colour never carries meaning alone), neutral grey = ns / nonlinear, near-surface = empty.
The grid is drawn as square markers (a scatter), because point selection is documented for
scatter traces in st.plotly_chart; clicking a cell selects that pair.
"""

from typing import Dict, Iterable, List, Optional, Tuple

import plotly.graph_objects as go

from core.graph import COUNTED_ROLES

STATUS_ORDER = ["positive", "negative", "mixed", "ns", "nonlinear", "empty"]
SYMBOL = {"positive": "+", "negative": "−", "mixed": "⚡", "ns": "○", "nonlinear": "∿", "empty": ""}
COLORS = {
    "light": {"positive": "#2a78d6", "negative": "#e34948", "mixed": "#eda100", "ns": "#8c8b85",
              "nonlinear": "#8c8b85", "empty": "#f0efec", "surface": "#fcfcfb", "text": "#0b0b0b",
              "muted": "#52514e", "grid": "#e4e3df"},
    "dark": {"positive": "#3987e5", "negative": "#e34948", "mixed": "#c98500", "ns": "#8c8b85",
             "nonlinear": "#8c8b85", "empty": "#383835", "surface": "#1a1a19", "text": "#f0efec",
             "muted": "#c3c2b7", "grid": "#2c2c2a"},
}


def filter_tests(tests: List[Dict], years: Optional[Tuple[int, int]] = None, main_only: bool = False,
                 estimators: Optional[Iterable[str]] = None,
                 relation_types: Optional[Iterable[str]] = None) -> List[Dict]:
    """Keep the tests that pass the filters (None = no filter). Tests without a year pass a year filter."""
    est = set(estimators) if estimators else None
    rel = set(relation_types) if relation_types else None
    out = []
    for t in tests:
        if years and t.get("year") is not None and not (years[0] <= t["year"] <= years[1]):
            continue
        if main_only and t.get("main") != "main":
            continue
        if est is not None and (t.get("estimator") or "") not in est:
            continue
        if rel is not None and (t.get("relation_type") or "") not in rel:
            continue
        out.append(t)
    return out


def cell_status(pos: int, neg: int, ns: int, nonlinear: int) -> str:
    kinds = [k for k, n in (("positive", pos), ("negative", neg), ("ns", ns), ("nonlinear", nonlinear)) if n]
    if not kinds:
        return "empty"
    return kinds[0] if len(kinds) == 1 else "mixed"


def build_cells(tests: List[Dict]) -> Tuple[Dict[Tuple[str, str], Dict], List[str], List[str]]:
    """Count tests per (X, Y). Returns (cells, row order, column order).
    Rows = constructs used as X, columns = constructs used as Y, most tested first.
    Pairs that only have moderation rows still appear (count 0, moderators listed)."""
    cells: Dict[Tuple[str, str], Dict] = {}
    for t in tests:
        c = cells.setdefault((t["x"], t["y"]), {"pos": 0, "neg": 0, "ns": 0, "nonlinear": 0, "n": 0,
                                                 "papers": set(), "moderators": set(), "tests": []})
        c["tests"].append(t)
        for m in t.get("moderators") or []:
            c["moderators"].add(m)
        if t["role"] in COUNTED_ROLES:
            c[{"+": "pos", "-": "neg", "0": "ns", "~": "nonlinear"}[t["sign"]]] += 1
            c["n"] += 1
            c["papers"].add(t["citekey"])
    for c in cells.values():
        c["status"] = cell_status(c["pos"], c["neg"], c["ns"], c["nonlinear"])
    row_total: Dict[str, int] = {}
    col_total: Dict[str, int] = {}
    for (x, y), c in cells.items():
        row_total[x] = row_total.get(x, 0) + c["n"]
        col_total[y] = col_total.get(y, 0) + c["n"]
    rows = sorted(row_total, key=lambda k: (-row_total[k], k.lower()))
    cols = sorted(col_total, key=lambda k: (-col_total[k], k.lower()))
    return cells, rows, cols


def gap_cells(cells: Dict, rows: List[str], cols: List[str]) -> List[Tuple[str, str]]:
    """Pairs of the grid with no counted test (X != Y): the possible gaps."""
    return [(x, y) for x in rows for y in cols if x != y and (cells.get((x, y)) or {}).get("n", 0) == 0]


def make_figure(cells: Dict, rows: List[str], cols: List[str], labels: Dict[str, str],
                theme: str = "light") -> go.Figure:
    """Square-marker grid. labels: {status: legend name, 'x': axis title, 'y': axis title,
    'hover_tests': '... {n} ...', 'hover_papers', 'hover_mods', 'hover_empty'}
    (already translated)."""
    pal = COLORS["dark" if theme == "dark" else "light"]
    max_n = max([c["n"] for c in cells.values()] + [1])
    fig = go.Figure()
    cell = 34 if max(len(rows), len(cols)) <= 12 else 26
    for status in STATUS_ORDER:
        xs, ys, texts, hovers, opac = [], [], [], [], []
        for x in rows:
            for y in cols:
                c = cells.get((x, y))
                st_ = c["status"] if c else "empty"
                if st_ != status:
                    continue
                xs.append(y)
                ys.append(x)
                n = c["n"] if c else 0
                texts.append(f"{SYMBOL[status]}{n}" if status != "empty" else "")
                parts = [f"<b>{x} → {y}</b>"]
                if c:
                    parts.append(labels["hover_tests"].format(n=n, pos=c["pos"], neg=c["neg"], ns=c["ns"],
                                                              nl=c["nonlinear"]))
                    if c["papers"]:
                        parts.append(labels["hover_papers"].format(p=", ".join(sorted(c["papers"]))))
                    if c["moderators"]:
                        parts.append(labels["hover_mods"].format(m=", ".join(sorted(c["moderators"]))))
                else:
                    parts.append(labels["hover_empty"])
                hovers.append("<br>".join(parts))
                opac.append(1.0 if status == "empty" else 0.45 + 0.55 * (n / max_n))
        if not xs:
            continue
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers+text", name=labels[status], text=texts, textposition="middle center",
            textfont={"color": pal["text"] if status in ("empty", "mixed", "ns", "nonlinear") else "#ffffff",
                      "size": 12},
            hovertext=hovers, hoverinfo="text",
            marker={"symbol": "square", "size": cell, "color": pal[status], "opacity": opac,
                    "line": {"width": 2, "color": pal["surface"]}}))
    fig.update_layout(
        height=220 + (cell + 10) * max(len(rows), 1), margin={"l": 10, "r": 10, "t": 110, "b": 60},
        plot_bgcolor=pal["surface"], paper_bgcolor=pal["surface"], font={"color": pal["muted"]},
        legend={"orientation": "h", "yanchor": "top", "y": -0.02, "x": 0},  # below the grid: the top holds column names
        clickmode="event+select", dragmode=False,
        xaxis={"type": "category", "categoryorder": "array", "categoryarray": cols, "side": "top",
               "title": labels["x"], "showgrid": False, "tickangle": -30},
        yaxis={"type": "category", "categoryorder": "array", "categoryarray": list(reversed(rows)),
               "title": labels["y"], "showgrid": False},
    )
    return fig


def network_figure(graph, labels: Dict[str, str], theme: str = "light") -> go.Figure:
    """Simple network of constructs (NetworkX spring layout, fixed seed so it does not jump)."""
    import networkx as nx
    pal = COLORS["dark" if theme == "dark" else "light"]
    pos = nx.spring_layout(graph, seed=7) if graph.number_of_nodes() else {}
    fig = go.Figure()
    for u, v, d in graph.edges(data=True):
        status = cell_status(d["pos"], d["neg"], d["ns"], d["nonlinear"])
        (x0, y0), (x1, y1) = pos[u], pos[v]
        fig.add_annotation(x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
                           showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=1 + min(d["n"], 6) * 0.5,
                           arrowcolor=pal[status if status != "empty" else "ns"], opacity=0.85,
                           standoff=12, startstandoff=12)
    fig.add_trace(go.Scatter(
        x=[pos[n][0] for n in graph.nodes], y=[pos[n][1] for n in graph.nodes], mode="markers+text",
        text=list(graph.nodes), textposition="top center", hoverinfo="text",
        hovertext=[labels["node_hover"].format(n=n, d=graph.degree(n)) for n in graph.nodes],
        marker={"size": 14, "color": pal["surface"], "line": {"width": 2, "color": pal["muted"]}},
        showlegend=False))
    fig.update_layout(height=480, margin={"l": 10, "r": 10, "t": 10, "b": 10}, plot_bgcolor=pal["surface"],
                      paper_bgcolor=pal["surface"], font={"color": pal["text"]}, dragmode="pan",
                      xaxis={"visible": False}, yaxis={"visible": False})
    return fig
