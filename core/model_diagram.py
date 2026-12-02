# core/model_diagram.py
"""Draw a paper's research model from its extracted relationships (Graphviz DOT text).

Pure function, no Streamlit and no UI text: the caller translates the legend.
- direct rows:      IV -> DV
- mediation rows:   IV -> mediator -> DV
- moderation rows:  IV -> (junction) -> DV, with a dashed arrow moderator -> junction
Edge label = the paper's hypothesis ids (H1a, H2...); edge colour = what the paper found.
Robustness rows are left out, so the drawing looks like the paper's own model figure.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

COLORS = {
    "linear_positive": "#2e7d32",   # green
    "linear_negative": "#c62828",   # red
    "not_significant": "#9e9e9e",   # grey, dashed
    "nonlinear": "#6a1b9a",         # purple
    "mixed": "#ef6c00",             # orange: the same arrow has different results (studies, groups)
}


def short_name(name: Optional[str]) -> str:
    """'Outcome focus (3-item scale, 1-7)' -> 'Outcome focus'. Used for mediators and moderators,
    which the prompt writes as 'Name (how it is measured)'. A name that is only brackets is kept."""
    text = (name or "").strip()
    cut = re.sub(r"\s*\([^()]*\)\s*$", "", text).strip()
    return cut or text


def _q(text: str) -> str:
    """DOT string literal. Backslashes are only allowed as the line breaks made by _wrap."""
    return '"' + text.replace('"', '\\"') + '"'


def _wrap(text: str, width: int = 22) -> str:
    """Break a long node name into lines (DOT '\\n')."""
    words, lines, line = text.replace("\\", "/").split(), [], ""
    for w in words:
        if line and len(line) + 1 + len(w) > width:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        lines.append(line)
    return "\\n".join(lines) or text


def _hyp(row: Dict) -> str:
    h = (row.get("hypothesis_id") or "").strip()
    return "" if h.upper() in ("", "NA", "N/A", "NONE") else h


class _Edge:
    def __init__(self) -> None:
        self.labels: List[str] = []
        self.forms: List[str] = []

    def add(self, label: str, form: str) -> None:
        if label and label not in self.labels:
            self.labels.append(label)
        self.forms.append(form or "")

    def form(self) -> str:
        found = set(self.forms) - {""}
        if not found:
            return ""
        return found.pop() if len(found) == 1 else "mixed"


def select_rows(rows: Iterable[Dict], approved_only: bool = True) -> List[Dict]:
    """Rows that belong in the drawing: main analyses (not robustness), approved if asked."""
    out = []
    for r in rows:
        if (r.get("is_main_or_robustness") or "main") == "robustness":
            continue
        if approved_only and not r.get("approved"):
            continue
        if not (r.get("iv") or "").strip() or not (r.get("dv") or "").strip():
            continue
        out.append(r)
    return out


def build_model(rows: Iterable[Dict], approved_only: bool = True) -> Tuple[str, int]:
    """Return (DOT text, number of arrows drawn). 0 arrows means there is nothing to draw."""
    edges: Dict[Tuple[str, str], _Edge] = {}
    junctions: Dict[Tuple[str, str], str] = {}    # (iv, dv) -> junction node id
    mod_edges: Dict[Tuple[str, str], _Edge] = {}  # (moderator, junction) -> edge
    nodes: Dict[str, str] = {}                    # name -> role (iv / dv / mediator / moderator)

    def node(name: str, role: str) -> str:
        nodes.setdefault(name, role)
        if role in ("mediator", "moderator"):   # a mediator / moderator keeps its colour
            nodes[name] = role
        return name

    def edge(a: str, b: str) -> _Edge:
        return edges.setdefault((a, b), _Edge())

    for r in select_rows(rows, approved_only):
        iv, dv = node(r["iv"].strip(), "iv"), node(r["dv"].strip(), "dv")
        role, form, h = r.get("structural_role") or "direct", r.get("functional_form") or "", _hyp(r)
        med = short_name(r.get("mediator")) if role == "mediation" and r.get("mediator") else ""
        mod = short_name(r.get("moderator")) if role == "moderation" and r.get("moderator") else ""
        if med:
            node(med, "mediator")
            edge(iv, med).add(h, form)
            edge(med, dv).add(h, form)
        elif mod:
            node(mod, "moderator")
            j = junctions.setdefault((iv, dv), f"__j{len(junctions)}")
            mod_edges.setdefault((mod, j), _Edge()).add(h, form)
        else:
            edge(iv, dv).add(h, form)

    lines = ["digraph model {",
             '  rankdir=LR; nodesep=0.35; ranksep=0.9; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fillcolor="#f5f7fb", color="#5c6b80", '
             'fontname="Segoe UI", fontsize=11];',
             '  edge [fontname="Segoe UI", fontsize=10, color="#5c6b80"];']
    ids = {name: f"n{i}" for i, name in enumerate(nodes)}
    for name, role in nodes.items():
        extra = ', fillcolor="#fff8e1"' if role == "moderator" else (', fillcolor="#e8f0fe"' if role == "mediator" else "")
        lines.append(f"  {ids[name]} [label={_q(_wrap(name))}{extra}];")

    def attrs(e: _Edge, arrow: bool = True) -> str:
        form = e.form()
        color = COLORS.get(form, "#5c6b80")
        parts = [f'color="{color}"', f'fontcolor="{color}"']
        if e.labels:
            parts.append(f"label={_q(', '.join(e.labels))}")
        if form == "not_significant":
            parts.append('style="dashed"')
        if not arrow:
            parts.append("arrowhead=none")
        return ", ".join(parts)

    n_arrows = 0
    for (iv, dv), j in junctions.items():
        lines.append(f'  {j} [shape=point, width=0.06, label="", color="#5c6b80"];')
        main = edges.pop((iv, dv), None) or _Edge()
        lines.append(f"  {ids[iv]} -> {j} [{attrs(main, arrow=False)}];")
        lines.append(f"  {j} -> {ids[dv]} [{attrs(_Edge())}];")
        n_arrows += 1
    for (a, b), e in edges.items():
        lines.append(f"  {ids[a]} -> {ids[b]} [{attrs(e)}];")
        n_arrows += 1
    for (mod, j), e in mod_edges.items():
        lines.append(f"  {ids[mod]} -> {j} [{attrs(e)}, style=\"dashed\"];")
        n_arrows += 1
    lines.append("}")
    return "\n".join(lines), n_arrows
