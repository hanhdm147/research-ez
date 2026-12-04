"""Model studio (FB-18, B3): build a research model from a focal outcome (DV) and a theory, edge by
edge, with the library's vote on every arrow. No LLM, no UI text.

One arrow = one hypothesis. The user edits an edge table (kind, X, Y, via, direction, theory); this
module turns it into a model dict that core/research_model.to_xlsx / to_docx can export, plus:
  - direction is never "?": + / - / group_difference. A new edge takes the majority sign of the
    library's direct rows; with no row or a tie it starts at "+" and its status says the user
    commits to it ("new" = needs theoretical justification, "mixed" = the papers disagree).
  - Support / Contrast tallies (FB-37): rows whose sign agrees with the chosen direction, rows that
    go against it, and non-significant rows, each with paper and page.
  - status per edge: replicated (>= 2 papers support, none contrasts), thin (1 paper), mixed
    (support and contrast both present), new (no row in the library).
  - controls used by the papers of the corpus, each with a one-line reason built from the counts.
  - measurement sources per construct (paper, page, measure text) from core.research_model.measures_for.
  - .bib entries of every cited paper (FB-41).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Sequence

KINDS = ("direct", "mediation", "moderation")
DIRECTIONS = ("+", "-", "group_difference")
STATUSES = ("replicated", "thin", "mixed", "new")
STATUS_COLORS = {"replicated": "#2e7d32", "thin": "#b7791f", "mixed": "#c0392b", "new": "#808080"}
MAX_START_EDGES = 6
MAX_CITES = 4


def _rows_for(e: Dict, tests: Sequence[Dict]) -> List[Dict]:
    """Library tests behind one edge (same rule as core.research_model.edge_support, plus the legs of
    a mediation when no mediation row exists)."""
    def same(a, b):
        return (a or "").strip().lower() == (b or "").strip().lower()

    if e["kind"] == "direct":
        return [t for t in tests if t["role"] == "direct" and same(t["x"], e["x"]) and same(t["y"], e["y"])]
    if e["kind"] == "mediation":
        return [t for t in tests if t["role"] == "mediation" and same(t["x"], e["x"]) and same(t["y"], e["y"])
                and same(t.get("mediator"), e.get("via"))]
    return [t for t in tests if t["role"] == "moderation" and same(t["x"], e["x"]) and same(t["y"], e["y"])
            and any(same(m, e.get("via")) for m in t.get("moderators") or [])]


def default_direction(e: Dict, tests: Sequence[Dict]) -> str:
    """Majority sign (+ / -) of the edge's rows; '+' with no row or a tie (the user commits)."""
    signs = Counter(t["sign"] for t in _rows_for(e, tests) if t.get("sign") in ("+", "-"))
    if signs and signs["+"] != signs["-"]:
        return "+" if signs["+"] > signs["-"] else "-"
    return "+"


def tally(e: Dict, tests: Sequence[Dict]) -> Dict:
    """{support, contrast, ns, papers_support, papers_contrast, status, citations} for one edge."""
    rows = _rows_for(e, tests)
    want = e.get("direction")
    sup, con, ns = [], [], []
    for t in rows:
        s = t.get("sign")
        if s == "0":
            ns.append(t)
        elif want == "group_difference":
            (sup if t.get("functional_form") == "group_difference" or s in ("+", "-") else ns).append(t)
        elif s == want:
            sup.append(t)
        elif s in ("+", "-"):
            con.append(t)
        else:
            ns.append(t)
    p_sup = sorted({t["citekey"] for t in sup})
    p_con = sorted({t["citekey"] for t in con + ns})
    if not rows:
        status = "new"
    elif sup and (con or ns):
        status = "mixed"
    elif len(p_sup) >= 2:
        status = "replicated"
    elif sup:
        status = "thin"
    else:
        status = "mixed"
    cites, seen = [], set()
    for t in sup + con + ns:
        key = (t["citekey"], t.get("page"))
        if t.get("page") and key not in seen and t.get("verify_status") != "UNVERIFIED":
            seen.add(key)
            cites.append({"citekey": t["citekey"], "page": t["page"], "quote": t.get("quote") or "",
                          "sign": t.get("sign"), "side": "support" if t in sup else "contrast"})
    return {"support": len(sup), "contrast": len(con), "ns": len(ns), "papers_support": p_sup,
            "papers_contrast": p_con, "status": status, "citations": cites[:MAX_CITES]}


def vote_text(tl: Dict) -> str:
    """'+2 / −1 / ns 0' style counts (direction-relative: support / contrast / ns)."""
    return f"✔{tl['support']} / ✘{tl['contrast']} / ns {tl['ns']}"


def clean_edges(rows: Iterable[Dict], tests: Sequence[Dict]) -> Dict:
    """Edge table rows -> {"edges": [...], "problems": [{"row", "code"}]}. Skips empty rows; drops
    self-loops, a mediation / moderation without its variable, duplicates; fills a missing or '?'
    direction with default_direction (never '?'). Edges are numbered H1, H2, ..."""
    edges, problems, keys = [], [], set()
    for i, r in enumerate(rows):
        kind = (r.get("kind") or "direct").strip().lower()
        x, y = (r.get("x") or "").strip(), (r.get("y") or "").strip()
        via = (r.get("via") or "").strip() or None
        if not x and not y:
            continue
        if kind not in KINDS or not x or not y:
            problems.append({"row": i, "code": "incomplete"})
            continue
        if x.lower() == y.lower():
            problems.append({"row": i, "code": "self_loop"})
            continue
        if kind != "direct" and not via:
            problems.append({"row": i, "code": "missing_via"})
            continue
        key = (kind, x.lower(), y.lower(), (via or "").lower())
        if key in keys:
            problems.append({"row": i, "code": "duplicate"})
            continue
        keys.add(key)
        e = {"kind": kind, "x": x, "y": y, "via": via if kind != "direct" else None,
             "theory": (r.get("theory") or "").strip()}
        d = r.get("direction")
        e["direction"] = d if d in DIRECTIONS else default_direction(e, tests)
        edges.append(e)
    return {"edges": [{**e, "id": f"H{n}"} for n, e in enumerate(edges, start=1)], "problems": problems}


def start_edges(dv: str, tests: Sequence[Dict], limit: int = MAX_START_EDGES) -> List[Dict]:
    """Starting rows for a focal DV: its direct antecedents in the library, most papers first, plus
    the mediators and moderators tested on those paths."""
    papers = defaultdict(set)
    for t in tests:
        if t["role"] == "direct" and t["y"].lower() == (dv or "").lower() and t["x"] != t["y"]:
            papers[t["x"]].add(t["citekey"])
    xs = sorted(papers, key=lambda x: (-len(papers[x]), x.lower()))[:limit]
    rows = [{"kind": "direct", "x": x, "y": dv, "via": None, "direction": None, "theory": ""} for x in xs]
    seen = set()
    for t in tests:
        if t["y"].lower() != (dv or "").lower() or t["x"] not in xs:
            continue
        if t["role"] == "mediation" and t.get("mediator") and ("m", t["x"], t["mediator"]) not in seen:
            seen.add(("m", t["x"], t["mediator"]))
            rows.append({"kind": "mediation", "x": t["x"], "y": dv, "via": t["mediator"], "direction": None, "theory": ""})
        if t["role"] == "moderation":
            for m in t.get("moderators") or []:
                if ("w", t["x"], m) not in seen:
                    seen.add(("w", t["x"], m))
                    rows.append({"kind": "moderation", "x": t["x"], "y": dv, "via": m, "direction": None, "theory": ""})
    return rows


def hypothesis_text(e: Dict) -> str:
    """One plain sentence per edge (no LLM)."""
    if e["kind"] == "moderation":
        how = {"+": "strengthens", "-": "weakens"}.get(e["direction"], "changes")
        return f"{e['via']} {how} the relationship between {e['x']} and {e['y']}."
    if e["kind"] == "mediation":
        return f"{e['via']} mediates the relationship between {e['x']} and {e['y']}."
    if e["direction"] == "group_difference":
        return f"The effect of {e['x']} on {e['y']} differs between groups."
    word = {"+": "positively", "-": "negatively"}[e["direction"]]
    return f"{e['x']} is {word} associated with {e['y']}."


def corpus_controls(papers: Iterable[Dict], keep: Optional[Iterable[str]] = None) -> List[Dict]:
    """Control variables named by the papers (papers.controls JSON): [{name, n_papers, papers, reason}],
    most papers first. reason is a short English line built from the counts (no LLM)."""
    by_name: Dict[str, Dict] = {}
    for p in papers:
        try:
            names = json.loads(p.get("controls") or "[]")
        except (TypeError, ValueError):
            names = []
        for n in names if isinstance(names, list) else []:
            n = str(n).strip()
            if not n:
                continue
            entry = by_name.setdefault(n.lower(), {"name": n, "papers": set()})
            entry["papers"].add(p["citekey"])
    out = []
    for e in by_name.values():
        ps = sorted(e["papers"])
        out.append({"name": e["name"], "n_papers": len(ps), "papers": ps,
                    "reason": f"Controlled for by {len(ps)} paper(s) of the corpus ({', '.join(ps[:4])}"
                              + (", ..." if len(ps) > 4 else "") + ")."})
    keep = {k.lower() for k in keep} if keep is not None else None
    out = [c for c in out if keep is None or c["name"].lower() in keep]
    return sorted(out, key=lambda c: (-c["n_papers"], c["name"].lower()))


def studio_dot(edges: List[Dict], statuses: Dict[str, str]) -> str:
    """core.research_model.dot with each hypothesis label coloured by its evidence status."""
    from core.research_model import dot
    text = dot([{**e, "direction": e["direction"] if e["direction"] in ("+", "-") else "?"} for e in edges])
    for e in edges:
        color = STATUS_COLORS.get(statuses.get(e["id"], "new"), "#808080")
        style = ', style=dashed' if statuses.get(e["id"]) == "new" else ""
        text = re.sub(rf'label="({re.escape(e["id"])}(?: \([+-]\))?)"\]',
                      lambda m, c=color, s=style: f'label="{m.group(1)}", color="{c}", fontcolor="{c}"{s}]', text, count=1)
    return text


def rationale_key(e: Dict) -> str:
    """Stable key of a hypothesis for the user's own rationale (FB-61): survives re-numbering."""
    return "|".join(str(e.get(k) or "").strip().lower() for k in ("kind", "x", "y", "via"))


def build_studio_model(title: str, question: str, rows: Iterable[Dict], tests: Sequence[Dict],
                       theories: Optional[Dict[str, List[str]]] = None, controls: Sequence[Dict] = (),
                       measures: Optional[List[Dict]] = None, methods: Optional[List[Dict]] = None,
                       rationales: Optional[Dict[str, str]] = None) -> Dict:
    """A model dict for the studio screen and for core.research_model.to_xlsx / to_docx.
    FB-61: the app assembles facts (votes, citations, quotes) only; `rationale` is the USER's own
    text (rationales = {rationale_key: text}), never written by the app."""
    from core.research_model import edge_support, search_query
    cleaned = clean_edges(rows, tests)
    edges = cleaned["edges"]
    hyps, statuses, cites = [], {}, []
    for e in edges:
        tl = tally(e, tests)
        statuses[e["id"]] = tl["status"]
        sup = edge_support(e, list(tests), theories or {})
        hyps.append({**e, "text": hypothesis_text(e), "theory": e.get("theory") or "", "tally": tl,
                     "support": sup, "search_query": search_query(e),
                     "rationale_key": rationale_key(e), "rationale": (rationales or {}).get(rationale_key(e), "")})
        cites += [{"citekey": c["citekey"], "page": c["page"], "quote": c["quote"]} for c in tl["citations"]]
    nodes = []
    for e in edges:
        for n in (e["x"], e["y"], e.get("via")):
            if n and n not in nodes:
                nodes.append(n)
    measures = [m for m in (measures or []) if m["construct"] in nodes]
    theory_rows = [{"theory": t, "papers": []} for t in dict.fromkeys(h["theory"] for h in hyps if h["theory"])]
    return {"gap_id": "", "title": title or "Research model", "research_question": question or "",
            "edges": edges, "nodes": nodes, "hypotheses": hyps, "dot": studio_dot(edges, statuses),
            "statuses": statuses, "problems": cleaned["problems"], "measures": measures,
            "no_measure": [n for n in nodes if n not in {m["construct"] for m in measures}],
            "theories": theory_rows, "methods": methods or [], "citations": cites,
            "controls": list(controls), "n_question_marks": sum(1 for e in edges if e["direction"] == "?")}


# ------------------------------------------------------------------ .bib export (FB-41)
def _bib_key(citekey: str) -> str:
    return re.sub(r"[^A-Za-z0-9_:-]", "", citekey) or "paper"


def _bib_value(v) -> str:
    return str(v).replace("{", "(").replace("}", ")").replace("\\", "/")


def to_bib(papers: Iterable[Dict]) -> str:
    """BibTeX @article entries (author, title, journal, year, doi) for the given papers."""
    out = []
    for p in papers:
        fields = [("author", (p.get("authors") or p.get("first_author") or "").replace("; ", " and ")),
                  ("title", p.get("title")), ("journal", p.get("journal")), ("year", p.get("year")),
                  ("doi", p.get("doi"))]
        body = ",\n".join(f"  {k} = {{{_bib_value(v)}}}" for k, v in fields if v)
        out.append(f"@article{{{_bib_key(p['citekey'])},\n{body}\n}}")
    return "\n\n".join(out) + ("\n" if out else "")
