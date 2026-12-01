"""Step 6d: from an approved gap to the first draft of a research model (Guidebook 8.4).

    START -> load -> write -> check -> approval (interrupt) -> save -> END
    load  -> END       the gap has no X / Y (type 8): the user must choose a pair first
    check -> write     at most MAX_RETRIES times, then plain template sentences are used
    approval -> END    reject: nothing is saved

This is its own LangGraph (own checkpoint file), started by the reviewer for one approved gap.
Python builds the structure (edges, directions), the diagram, the measurement table (with paper and
PDF page), the theories and the methods, all from approved data. The LLM only writes the sentence of
each hypothesis and picks its theory from the list of theories found in the papers. Directions come
from the direct tests: one sign only -> that sign, otherwise the hypothesis has no direction.
The page of a measure is the PDF page of the result that uses it.
"""

import io
import json
import re
import sqlite3
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, TypedDict
from xml.sax.saxutils import escape

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

import core.db as db
from core.agent import check_draft
from core.gaps import load_inputs
from core.graph import _construct, _family, _name_index
from core.llm import LLMUnavailable
from core.normalize import norm_text, split_interaction, split_moderator
from core.schema import HypothesisList

CHECKPOINT_NAME = "model_checkpoints.db"   # own file next to research_gap.db (git-ignored)
MAX_RETRIES = 2
MAX_OUTCOMES = 3           # moderator gaps: at most this many missing outcomes in one model
MAX_MODERATORS = 2         # conflicting evidence: at most this many tested moderators
DIRECTION_WORDS = {"+": "positively", "-": "negatively"}
OPPOSITE = {"+": r"\bnegativ", "-": r"\bpositiv", "?": r"\b(positiv|negativ)"}


class State(TypedDict, total=False):
    gap_id: str
    pair: dict             # {x, y} chosen by the user, for gaps without a pair
    model: dict
    items: List[dict]
    attempts: int
    problem: str
    decision: dict
    outcome: str           # "", needs_pair, gap_not_found, saved, rejected


# ------------------------------------------------------------------ structure (no LLM)
def needs_pair(card: dict) -> bool:
    """True when the gap alone does not say what X and Y are (most author-stated gaps)."""
    return not card.get("x") or not (card.get("y") or (card.get("params") or {}).get("missing_outcomes"))


def direction(tests: List[dict], x: str, y: str) -> str:
    signs = {t["sign"] for t in tests if t["role"] == "direct" and (t["x"], t["y"]) == (x, y)}
    return next(iter(signs)) if len(signs) == 1 and signs <= {"+", "-"} else "?"


def plan_edges(card: dict, tests: List[dict], pair: Optional[dict] = None) -> List[dict]:
    """[{id, kind: direct | mediation | moderation, x, y, via, direction}]; [] without a pair.
    Constructs and moderators come from the gap (or from the pair the user chose)."""
    p = card.get("params") or {}
    x = (pair or {}).get("x") or card.get("x")
    y = (pair or {}).get("y") or card.get("y")
    edges: List[dict] = []

    def add(kind, ex, ey, via=None, sign="?"):
        edges.append({"id": f"H{len(edges) + 1}", "kind": kind, "x": ex, "y": ey, "via": via, "direction": sign})

    if card.get("reason_code") == "moderator_coverage" and p.get("moderator") and not (pair or {}).get("y"):
        for outcome in (p.get("missing_outcomes") or [])[:MAX_OUTCOMES]:
            add("moderation", x, outcome, p["moderator"])
        return edges
    if not x or not y or x == y:
        return []
    if card.get("reason_code") == "bridge" and not pair:
        sign = p.get("implied_sign") or "?"
        add("direct", x, y, sign=sign)
        for b in (p.get("bridges") or [])[:MAX_MODERATORS]:
            add("mediation", x, y, b["via"], b.get("path_sign") or "?")
        return edges
    add("direct", x, y, sign=direction(tests, x, y))
    if card.get("reason_code") == "mixed_results" and not pair:
        for m in (p.get("moderators_tested") or [])[:MAX_MODERATORS]:
            if m not in (x, y):
                add("moderation", x, y, m)
    return edges


def edge_nodes(edges: List[dict]) -> List[str]:
    out: List[str] = []
    for e in edges:
        for n in (e["x"], e["y"], e["via"]):
            if n and n not in out:
                out.append(n)
    return out


def measures_for(nodes: List[str], tests: List[dict], rels: List[dict], variables: Dict[str, dict],
                 families: Optional[dict] = None) -> List[dict]:
    """Measures of these constructs in the approved rows: {construct, variable, measure, citekey, page}.
    Interaction terms and rows whose quote was not found on a page are left out."""
    wanted, out, seen = set(nodes), [], set()

    def add(construct, raw, measure, citekey, page):
        key = (construct, norm_text(measure), citekey)
        if construct in wanted and (measure or "").strip() and page and key not in seen:
            seen.add(key)
            out.append({"construct": construct, "variable": raw, "measure": measure.strip(), "citekey": citekey,
                        "page": page})

    for t in tests:
        if t.get("verify_status") == "UNVERIFIED":
            continue
        if len(split_interaction(t["raw_iv"])) < 2:
            add(t["x"], t["raw_iv"], t["iv_measure"], t["citekey"], t["page"])
        add(t["y"], t["raw_dv"], t["dv_measure"], t["citekey"], t["page"])
    by_name = _name_index(variables)
    for r in rels:
        if r.get("verify_status") == "UNVERIFIED":
            continue
        for field in ("moderator", "mediator"):
            for name, measure in split_moderator(r.get(field) or ""):
                c, _ = _construct(variables, name, measure, by_name)
                node = _family(families, c)[0] if c else name
                add(node, name, measure, r["citekey"], r.get("verified_page") or r.get("page"))
    order = {n: i for i, n in enumerate(nodes)}
    return sorted(out, key=lambda m: (order[m["construct"]], m["citekey"], m["page"], m["measure"]))


def theories_in_db() -> List[dict]:
    """Theories named in the analyzed papers with approved rows: [{theory, papers}]."""
    approved = {r["citekey"] for r in db.approved_relationships()}
    conn = db.get_connection()
    try:
        rows = conn.execute("SELECT citekey, extraction_json FROM papers ORDER BY citekey").fetchall()
    finally:
        conn.close()
    found: Dict[str, dict] = {}
    for citekey, raw in rows:
        if citekey not in approved:
            continue
        try:
            names = json.loads(raw or "{}")["paper_info"]["base_theories"] or []
        except (ValueError, KeyError, TypeError):
            continue
        for name in names:
            key = norm_text(name) if isinstance(name, str) else ""
            if key and key not in ("na", "n a", "none", "not specified", "not stated"):
                entry = found.setdefault(key, {"theory": name.strip(), "papers": []})
                if citekey not in entry["papers"]:
                    entry["papers"].append(citekey)
    return sorted(found.values(), key=lambda t: (-len(t["papers"]), t["theory"]))


def methods_for(nodes: List[str], tests: List[dict]) -> List[dict]:
    """Estimators used in tests about these constructs: [{method, n_tests, papers}]. A fact, not a
    recommendation: finding a missing method is gap type 4, which has no finder yet."""
    n, papers = Counter(), defaultdict(set)
    for t in tests:
        if t["estimator"] and (t["x"] in nodes or t["y"] in nodes):
            n[t["estimator"]] += 1
            papers[t["estimator"]].add(t["citekey"])
    return [{"method": m, "n_tests": k, "papers": sorted(papers[m])} for m, k in n.most_common()]


def dot(edges: List[dict]) -> str:
    """Graphviz DOT of the model. A moderator points at the middle of its X -> Y arrow."""
    def q(s):
        return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'
    lines = ['digraph model {', '  rankdir=LR; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fillcolor="#eef3fb", color="#4a6fa5", fontcolor="#1f2937"];',
             '  edge [color="#4a6fa5", fontcolor="#808080"];']
    lines += [f"  {q(n)};" for n in edge_nodes(edges)]
    paths, direct = defaultdict(list), {}
    for e in edges:
        if e["kind"] == "moderation":
            paths[(e["x"], e["y"])].append(e)
        elif e["kind"] == "direct":
            direct[(e["x"], e["y"])] = e
    for e in edges:
        if e["kind"] == "mediation":
            lines += [f"  {q(e['x'])} -> {q(e['via'])} [style=dashed, label={q(e['id'])}];",
                      f"  {q(e['via'])} -> {q(e['y'])} [style=dashed];"]
    for i, (x, y) in enumerate(dict.fromkeys([*direct, *paths])):
        e = direct.get((x, y))
        sign = "" if not e or e["direction"] == "?" else f" ({e['direction']})"
        label = f"{e['id']}{sign}" if e else ""
        if not paths.get((x, y)):
            lines.append(f"  {q(x)} -> {q(y)} [label={q(label)}];")
            continue
        lines += [f'  mid{i} [shape=point, width=0.02, label=""];',
                  f"  {q(x)} -> mid{i} [arrowhead=none, label={q(label)}];", f"  mid{i} -> {q(y)};"]
        lines += [f"  {q(m['via'])} -> mid{i} [style=dotted, label={q(m['id'])}];" for m in paths[(x, y)]]
    return "\n".join(lines + ["}"])


def template_text(e: dict) -> str:
    """The hypothesis without an LLM."""
    if e["kind"] == "moderation":
        return f"{e['via']} moderates the relationship between {e['x']} and {e['y']}."
    if e["kind"] == "mediation":
        return f"{e['via']} mediates the relationship between {e['x']} and {e['y']}."
    word = DIRECTION_WORDS.get(e["direction"])
    return f"{e['x']} is {word + ' ' if word else ''}associated with {e['y']}."


def check_items(items: List[dict], edges: List[dict], papers: List[str]) -> str:
    """'' when usable, else a code: one sentence per edge, naming its constructs, not against its
    direction, and naming no paper outside the model."""
    by_id = {i["id"]: i for i in items}
    if len(items) != len(edges) or set(by_id) != {e["id"] for e in edges}:
        return "wrong_ids"
    for e in edges:
        text = by_id[e["id"]]["text"]
        if not text.strip():
            return "empty_field"
        if any(norm_text(n) not in norm_text(text) for n in (e["x"], e["y"], e["via"]) if n):
            return "missing_construct"
        if e["kind"] == "direct" and re.search(OPPOSITE[e["direction"]], text, re.IGNORECASE):
            return "wrong_direction"
        if check_draft({"title": text, "description": "-", "research_question": "-"},
                       [{"citekey": p} for p in papers]):
            return "unknown_paper"
    return ""


def model_prompt(card: dict, model: dict, problem: str = "") -> str:
    lines = []
    for e in model["edges"]:
        via = f", {e['kind']} by {e['via']}" if e["via"] else ""
        lines.append(f"{e['id']}: {e['x']} -> {e['y']}{via}; direction: {e['direction']}")
    fix = f"Your previous answer was refused ({problem}).\n" if problem else ""
    return ("Write academic hypotheses for a research model. The structure is fixed: never add, remove or "
            "change a relationship. One sentence per id, in English. Use the construct names exactly as "
            "written. Direction + = positively, - = negatively, ? = no direction (do not write positively "
            "or negatively). theory: copy one name from the list, or leave it empty. Name no paper.\n"
            f"{fix}\nGap: {card['title']}\n{card['description']}\n\nRelationships:\n" + "\n".join(lines)
            + "\n\nTheories:\n" + "\n".join(f"- {t['theory']}" for t in model["theories"])
            + '\n\nReturn JSON: {"items": [{"id": "H1", "text": "", "theory": ""}]}')


def build_structure(card: dict, pair: Optional[dict] = None, inputs: Callable = load_inputs) -> Optional[dict]:
    """Everything of the model except the sentences, or None without a usable pair. Uses the family
    level when the gap was found there (its names are not constructs)."""
    families = None
    tests = inputs(with_pages=False)["tests"]
    edges = plan_edges(card, tests, pair)
    if edges and not {edges[0]["x"], edges[0]["y"]} <= {n for t in tests for n in (t["x"], t["y"])}:
        fam_tests = inputs(families=db.family_map(), with_pages=False)["tests"]
        if {edges[0]["x"], edges[0]["y"]} <= {n for t in fam_tests for n in (t["x"], t["y"])}:
            families, tests = db.family_map(), fam_tests
            edges = plan_edges(card, tests, pair)
    if not edges:
        return None
    nodes = edge_nodes(edges)
    measures = measures_for(nodes, tests, db.approved_relationships(), db.list_variables(), families)
    return {"gap_id": card["gap_id"], "title": card["title"], "research_question": card["research_question"],
            "novelty_label": card.get("novelty_label"), "edges": edges, "nodes": nodes, "dot": dot(edges),
            "measures": measures, "no_measure": [n for n in nodes if n not in {m["construct"] for m in measures}],
            "theories": theories_in_db(), "methods": methods_for(nodes, tests),
            "citations": card.get("citations") or [], "hypotheses": []}


# ------------------------------------------------------------------ graph
def build_model_graph(ask: Optional[Callable[[str, type], object]], checkpointer, inputs: Callable = load_inputs,
                      on_status: Callable[[str, dict], None] = lambda code, params: None):
    """Compiled graph. ask(prompt, schema) -> schema object, or raises LLMUnavailable."""

    def card_of(gap_id: str) -> Optional[dict]:
        return next((g["card"] for g in db.list_approved_gaps() if g["gap_id"] == gap_id), None)

    def load(state: State) -> dict:
        card = card_of(state["gap_id"])
        if card is None:
            return {"outcome": "gap_not_found"}
        model = build_structure(card, state.get("pair") or None, inputs)
        on_status("model_structure", {"n": len(model["edges"]) if model else 0})
        return {"outcome": "" if model else "needs_pair", "model": model or {}, "attempts": 0, "problem": ""}

    def write(state: State) -> dict:
        n = state["attempts"] + 1
        on_status("model_write", {"attempt": n})
        try:
            answer = ask(model_prompt(card_of(state["gap_id"]), state["model"], state["problem"]), HypothesisList)
        except LLMUnavailable:
            return {"items": [], "attempts": n, "problem": "llm_unavailable"}
        return {"items": [i.model_dump() for i in answer.items], "attempts": n, "problem": ""}

    def check(state: State) -> dict:
        model, items = state["model"], state["items"]
        papers = sorted({c["citekey"] for c in model["citations"]} | {m["citekey"] for m in model["measures"]})
        problem = state["problem"] or check_items(items, model["edges"], papers)
        if problem and problem != "llm_unavailable" and state["attempts"] <= MAX_RETRIES:
            return {"problem": problem}
        known = {norm_text(t["theory"]): t["theory"] for t in model["theories"]}
        by_id = {i["id"]: i for i in items} if not problem else {}
        hyps = [{**e, "text": by_id[e["id"]]["text"].strip() if by_id else template_text(e),
                 "theory": known.get(norm_text(by_id[e["id"]].get("theory") or ""), "") if by_id else "",
                 "source": "ai" if by_id else "template"} for e in model["edges"]]
        return {"problem": "", "model": {**model, "hypotheses": hyps}}

    def approval(state: State) -> dict:
        decision = interrupt({"kind": "model", "model": state["model"]})
        return {"decision": decision if isinstance(decision, dict) else {}}

    def after_approval(state: State) -> str:
        d = state["decision"]
        texts = d.get("texts") or {}
        if d.get("decision") == "reject":
            return "reject"
        if d.get("decision") != "approve" or any(not str(t or "").strip() for t in texts.values()):
            return "approval"
        return "save"

    def save(state: State, config) -> dict:
        texts = state["decision"].get("texts") or {}
        hyps = [{**h, **({"text": texts[h["id"]].strip(), "source": "user"}
                         if h["id"] in texts and texts[h["id"]].strip() != h["text"] else {})}
                for h in state["model"]["hypotheses"]]
        model = {**state["model"], "hypotheses": hyps}
        db.save_research_model(config["configurable"]["thread_id"], model)
        on_status("model_saved", {})
        return {"model": model, "outcome": "saved"}

    g = StateGraph(State)
    for name, fn in (("load", load), ("write", write), ("check", check), ("approval", approval), ("save", save),
                     ("reject", lambda s: {"outcome": "rejected"})):
        g.add_node(name, fn)
    g.add_edge(START, "load")
    g.add_conditional_edges("load", lambda s: END if s["outcome"] else "write", ["write", END])
    g.add_edge("write", "check")
    g.add_conditional_edges("check", lambda s: "write" if s["problem"] else "approval", ["write", "approval"])
    g.add_conditional_edges("approval", after_approval, ["approval", "save", "reject"])
    g.add_edge("save", END)
    g.add_edge("reject", END)
    return g.compile(checkpointer=checkpointer)


def checkpoint_path() -> Path:
    return Path(db.DB_PATH).with_name(CHECKPOINT_NAME)


def open_checkpointer() -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(str(checkpoint_path()), check_same_thread=False))


def result(graph, thread_id: str) -> dict:
    state = graph.get_state({"configurable": {"thread_id": thread_id}})
    waiting = any(t.interrupts for t in state.tasks)
    return {"pending": waiting, "outcome": state.values.get("outcome") or "", "model": state.values.get("model") or {},
            "gap_id": state.values.get("gap_id") or ""}


def pending_models(graph, limit: int = 20) -> List[str]:
    """Threads with a model still waiting for the reviewer, newest first."""
    saver = graph.checkpointer
    saver.setup()
    with saver.lock:
        ids = [r[0] for r in saver.conn.execute(
            "SELECT thread_id FROM checkpoints WHERE checkpoint_ns = '' GROUP BY thread_id "
            "ORDER BY MAX(checkpoint_id) DESC LIMIT ?", (limit,))]
    return [i for i in ids if result(graph, i)["pending"]]


def start(graph, gap_id: str, thread_id: str, pair: Optional[dict] = None) -> dict:
    graph.invoke({"gap_id": gap_id, "pair": pair or {}}, {"configurable": {"thread_id": thread_id}})
    return result(graph, thread_id)


def resume(graph, thread_id: str, answer: dict) -> dict:
    """{'decision': 'approve' | 'reject', 'texts': {hypothesis id: text}}. Nothing pending = nothing happens."""
    if result(graph, thread_id)["pending"]:
        graph.invoke(Command(resume=answer), {"configurable": {"thread_id": thread_id}})
    return result(graph, thread_id)


# ------------------------------------------------------------------ export (labels come from APP.py)
BAD_CHARS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _clean(v) -> str:
    return BAD_CHARS.sub("", str(v if v is not None else ""))


def _tables(model: dict, lab: Dict[str, str]) -> List[tuple]:
    return [
        (lab["hypotheses"], [lab["id"], lab["text"], lab["theory"]],
         [[h["id"], h["text"], h["theory"]] for h in model["hypotheses"]]),
        (lab["measures"], [lab["construct"], lab["variable"], lab["measure"], lab["paper"], lab["page"]],
         [[m["construct"], m["variable"], m["measure"], m["citekey"], m["page"]] for m in model["measures"]]
         + [[n, "", lab["no_measure"], "", ""] for n in model["no_measure"]]),
        (lab["theories"], [lab["theory"], lab["paper"]],
         [[t["theory"], ", ".join(t["papers"])] for t in model["theories"]]),
        (lab["methods"], [lab["method"], lab["n_tests"], lab["paper"]],
         [[m["method"], m["n_tests"], ", ".join(m["papers"])] for m in model["methods"]]),
        (lab["citations"], [lab["paper"], lab["page"], lab["quote"]],
         [[c["citekey"], c["page"], c["quote"]] for c in model["citations"]])]


def to_xlsx(model: dict, lab: Dict[str, str]) -> bytes:
    """One sheet per table. Every text is written as text (never as a formula)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    ws = wb.active
    sheets = [(lab["model"], [lab["title"], model["title"]],
               [[lab["question"], model["research_question"]], [lab["note_label"], lab["note"]]])]
    for i, (name, head, rows) in enumerate(sheets + _tables(model, lab)):
        ws = ws if i == 0 else wb.create_sheet()
        ws.title = re.sub(r"[\[\]:*?/\\]", " ", name)[:31]
        for r, row in enumerate([head, *rows], start=1):
            for c, v in enumerate(row, start=1):
                cell = ws.cell(r, c, v if isinstance(v, int) else None)
                if not isinstance(v, int):
                    cell.value = _clean(v)
                    cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if r == 1:
                    cell.font = Font(bold=True)
        for c in range(1, len(head) + 1):
            ws.column_dimensions["ABCDE"[c - 1]].width = 42
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_docx(model: dict, lab: Dict[str, str]) -> bytes:
    """A small Word file made with the standard library (the diagram is given as text lines)."""
    def par(text, bold=False, size=22):
        b = "<w:b/>" if bold else ""
        return (f'<w:p><w:r><w:rPr>{b}<w:sz w:val="{size}"/></w:rPr>'
                f'<w:t xml:space="preserve">{escape(_clean(text))}</w:t></w:r></w:p>')

    def table(head, rows):
        side = "".join(f'<w:{s} w:val="single" w:sz="4" w:color="808080"/>'
                       for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        body = "".join("<w:tr>" + "".join(f"<w:tc><w:tcPr/>{par(v, bold=i == 0, size=20)}</w:tc>" for v in row) + "</w:tr>"
                       for i, row in enumerate([head, *rows]))
        grid = "<w:tblGrid>" + "<w:gridCol/>" * len(head) + "</w:tblGrid>"
        return (f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{side}</w:tblBorders></w:tblPr>'
                f"{grid}{body}</w:tbl>" + par(""))

    arrows = []
    for h in model["hypotheses"]:
        via = f" [{h['kind']}: {h['via']}]" if h["via"] else ""
        sign = "" if h["direction"] == "?" else f" ({h['direction']})"
        arrows.append(f"{h['id']}: {h['x']} → {h['y']}{via}{sign}")
    parts = [par(model["title"], True, 32), par(lab["note"]), par(f"{lab['question']}: {model['research_question']}"),
             par(lab["model"], True, 26), *[par(a) for a in arrows]]
    for name, head, rows in _tables(model, lab):
        parts += [par(name, True, 26), table(head, rows)]
    ns = "http://schemas.openxmlformats.org"
    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{ns}/wordprocessingml/'
                f'2006/main"><w:body>{"".join(parts)}<w:sectPr/></w:body></w:document>')
    types = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="{ns}/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
             'wordprocessingml.document.main+xml"/></Types>')
    rels = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{ns}/package/2006/'
            f'relationships"><Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)
    return out.getvalue()
