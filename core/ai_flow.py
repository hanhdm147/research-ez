"""'AI is working' view (FB-31 / FB-32): the steps of each AI job as a small node diagram with the
running step highlighted, built from the event codes the job already emits. No UI text: the UI
passes the translated node labels (keys flow_<flow>_<node>).

FLOWS[flow] = [(node, codes that mean this node is running)], in the order of the job. The agent
and model graphs are the LangGraph graphs of core/agent.py and core/research_model.py (only the
nodes that emit an event are shown); extraction and normalization are plain steps.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

FLOWS: Dict[str, List[Tuple[str, Tuple[str, ...]]]] = {
    "analysis": [("read", ("prepared",)),
                 ("model", ("try", "waiting", "stream", "retry_wait", "switch", "attempt_failed", "no_json_mode",
                            "daily_quota")),
                 ("answer", ("answer", "extracted")),
                 ("check", ("self_check",))],
    "agent": [("router", ("agent_router",)), ("query", ("agent_query",)), ("write_card", ("agent_write",)),
              ("approval", ("agent_saved",))],
    "model": [("load", ("model_structure",)), ("write", ("model_write",)), ("approval", ("model_saved",))],
    "norm": [("batch", ("norm_batch",))],
    "fam": [("batch", ("fam_batch",))],
}


def flow_of(job: Dict) -> str:
    """Flow name of a job dict (kind, and op for agent jobs)."""
    kind = job.get("kind", "analysis")
    if kind == "agent" and str(job.get("op", "")).startswith("model"):
        return "model"
    return kind if kind in FLOWS else "analysis"


def current_node(flow: str, codes: Iterable[str]) -> Tuple[Optional[str], List[str]]:
    """(running node, nodes already passed) from the event codes seen so far."""
    steps = FLOWS.get(flow, [])
    index = {c: i for i, (_, cs) in enumerate(steps) for c in cs}
    last = -1
    for code in codes:
        if code in index:
            last = max(last, index[code])
    if last < 0:
        return (steps[0][0] if steps else None), []
    return steps[last][0], [n for n, _ in steps[:last]]


def flow_dot(flow: str, labels: Dict[str, str], running: Optional[str], done: Iterable[str]) -> str:
    """Graphviz DOT: done steps green, the running step orange and bold, the rest grey."""
    done = set(done)

    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'
    lines = ["digraph flow {", '  rankdir=LR; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
             '  edge [color="#9aa5b1"];']
    nodes = [n for n, _ in FLOWS.get(flow, [])]
    for n in nodes:
        label = labels.get(n, n)
        if n == running:
            attrs = 'fillcolor="#fde7c8", color="#d97706", penwidth=2.5, fontcolor="#7c2d12"'
            label = "⚙ " + label
        elif n in done:
            attrs = 'fillcolor="#dcfce7", color="#16a34a", fontcolor="#14532d"'
            label = "✓ " + label
        else:
            attrs = 'fillcolor="#f1f5f9", color="#cbd5e1", fontcolor="#64748b"'
        lines.append(f"  {q(n)} [label={q(label)}, {attrs}];")
    lines += [f"  {q(a)} -> {q(b)};" for a, b in zip(nodes, nodes[1:])]
    return "\n".join(lines + ["}"])
