"""Draw a paper's research model from its extracted relationships (Graphviz DOT text).

Pure function, no Streamlit and no UI text: the caller translates the legend.
- direct rows:      IV -> DV, labelled with the paper's hypothesis ids (H1a, H2...)
- mediation rows:   an indirect path IV -> [M] -> DV does NOT put its label on the direct edges
                    (so the edge labels match the row list, FB-01). The mediator is drawn; a leg
                    IV -> M or M -> DV that no direct row tests is drawn thin and dotted, unlabelled.
                    The indirect paths are listed by model_notes() under the drawing.
- moderation rows:  compact view (default): ONE dashed arrow per moderator into the DV, labelled
                    with its hypothesis ids in short form (H7a-f); full view: a dashed arrow from
                    the moderator into a junction on every moderated IV -> DV edge.
Edge colour = what the paper found. Robustness rows are left out, so the drawing looks like the
paper's own model figure.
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
MOD_COLOR = "#a66f00"               # compact view: one moderator arrow (its results are in the notes)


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


def compact_labels(labels: List[str]) -> str:
    """['H7a', 'H7b', 'H7c', 'H8'] -> 'H7a-c, H8': runs of letters of one number are shortened."""
    out: List[str] = []
    groups: Dict[str, List[str]] = {}
    order: List[str] = []
    for lab in labels:
        m = re.fullmatch(r"(.*?\d+)([a-z])", lab)
        if m:
            if m.group(1) not in groups:
                groups[m.group(1)] = []
                order.append(m.group(1))
            groups[m.group(1)].append(m.group(2))
        else:
            order.append(lab)
            groups.setdefault(lab, [])
    for key in order:
        letters = sorted(set(groups.get(key) or []))
        if not letters:
            out.append(key)
        elif len(letters) >= 3 and "".join(letters) == "".join(chr(ord(letters[0]) + k) for k in range(len(letters))):
            out.append(f"{key}{letters[0]}\u2013{letters[-1]}")
        else:
            out.extend(f"{key}{x}" for x in letters)
    return ", ".join(out)


def model_notes(rows: Iterable[Dict], approved_only: bool = True) -> Dict[str, List[Dict]]:
    """What the drawing does not label on its arrows: {"indirect": [{h, x, m, y, form}],
    "moderation": [{moderator, labels (short form), targets: ["X -> Y", ...], forms}]}."""
    indirect, mods = [], {}
    for r in select_rows(rows, approved_only):
        role, h, form = r.get("structural_role") or "direct", _hyp(r), r.get("functional_form") or ""
        if role == "mediation" and r.get("mediator"):
            indirect.append({"h": h, "x": r["iv"].strip(), "m": short_name(r["mediator"]),
                             "y": r["dv"].strip(), "form": form})
        elif role == "moderation" and r.get("moderator"):
            d = mods.setdefault(short_name(r["moderator"]), {"labels": [], "targets": [], "forms": []})
            if h and h not in d["labels"]:
                d["labels"].append(h)
            target = f"{r['iv'].strip()} \u2192 {r['dv'].strip()}"
            if target not in d["targets"]:
                d["targets"].append(target)
            d["forms"].append(form)
    moderation = [{"moderator": k, "labels": compact_labels(v["labels"]), "targets": v["targets"],
                   "forms": v["forms"]} for k, v in mods.items()]
    return {"indirect": indirect, "moderation": moderation}


def build_model(rows: Iterable[Dict], approved_only: bool = True, compact: bool = True) -> Tuple[str, int]:
    """Return (DOT text, number of arrows drawn). 0 arrows means there is nothing to draw."""
    edges: Dict[Tuple[str, str], _Edge] = {}
    legs: Dict[Tuple[str, str], _Edge] = {}       # mediation legs not tested as direct paths
    junctions: Dict[Tuple[str, str], str] = {}    # (iv, dv) -> junction node id (full view)
    mod_edges: Dict[Tuple[str, str], _Edge] = {}  # (moderator, junction or dv) -> edge
    nodes: Dict[str, str] = {}                    # name -> role (iv / dv / mediator / moderator)

    def node(name: str, role: str) -> str:
        nodes.setdefault(name, role)
        if role in ("mediator", "moderator"):   # a mediator / moderator keeps its colour
            nodes[name] = role
        return name

    def edge(a: str, b: str) -> _Edge:
        return edges.setdefault((a, b), _Edge())

    selected = select_rows(rows, approved_only)
    for r in selected:   # direct rows first, so a leg already tested as a direct path is known
        if (r.get("structural_role") or "direct") == "direct" or not (r.get("mediator") or r.get("moderator")):
            edge(node(r["iv"].strip(), "iv"), node(r["dv"].strip(), "dv")).add(_hyp(r), r.get("functional_form") or "")
    for r in selected:
        role, form, h = r.get("structural_role") or "direct", r.get("functional_form") or "", _hyp(r)
        med = short_name(r.get("mediator")) if role == "mediation" and r.get("mediator") else ""
        mod = short_name(r.get("moderator")) if role == "moderation" and r.get("moderator") else ""
        if not (med or mod):
            continue
        iv, dv = node(r["iv"].strip(), "iv"), node(r["dv"].strip(), "dv")
        if med:
            node(med, "mediator")
            for a, b in ((iv, med), (med, dv)):
                if (a, b) not in edges:
                    legs.setdefault((a, b), _Edge()).add("", form)
        elif compact:
            node(mod, "moderator")
            mod_edges.setdefault((mod, dv), _Edge()).add(h, form)
        else:
            node(mod, "moderator")
            j = junctions.setdefault((iv, dv), f"__j{len(junctions)}")
            mod_edges.setdefault((mod, j), _Edge()).add(h, form)

    lines = ["digraph model {",
             '  rankdir=LR; nodesep=0.35; ranksep=0.9; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fillcolor="#f5f7fb", color="#5c6b80", '
             'fontname="Segoe UI", fontsize=11];',
             '  edge [fontname="Segoe UI", fontsize=10, color="#5c6b80"];']
    ids = {name: f"n{i}" for i, name in enumerate(nodes)}
    for name, role in nodes.items():
        extra = ', fillcolor="#fff8e1"' if role == "moderator" else (', fillcolor="#e8f0fe"' if role == "mediator" else "")
        lines.append(f"  {ids[name]} [label={_q(_wrap(name))}{extra}];")
    moderators = [ids[n] for n, role in nodes.items() if role == "moderator"]
    if compact and moderators:   # moderators in one row under the model, as in most model figures
        lines.append("  { rank=sink; " + "; ".join(moderators) + "; }")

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
    for (a, b), e in legs.items():
        lines.append(f'  {ids[a]} -> {ids[b]} [color="#9aa5b4", style="dotted", penwidth=0.8];')
        n_arrows += 1
    for (mod, target), e in mod_edges.items():
        dst = ids.get(target, target)
        lines.append(f'  {ids[mod]} -> {dst} [color="{MOD_COLOR}", fontcolor="{MOD_COLOR}", '
                     f'label={_q(compact_labels(e.labels))}, style="dashed", constraint=false];'
                     if compact else f"  {ids[mod]} -> {dst} [{attrs(e)}, style=\"dashed\"];")
        n_arrows += 1
    lines.append("}")
    return "\n".join(lines), n_arrows
