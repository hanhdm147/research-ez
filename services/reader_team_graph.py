"""Checkpointed, one-column-at-a-time PDF review for the Reader."""

import json
import math
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial
from difflib import SequenceMatcher
from typing import Callable, Literal, TypedDict

import pymupdf as fitz
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from core import llm_speed_guard as speed


class ReaderTeamState(TypedDict, total=False):
    project_id: int
    table_id: int
    paper_id: int
    paper_title: str
    pdf_path: str
    lang: Literal["vi", "en", "zh"]
    columns: list[dict]
    existing_cells: dict[int, dict]
    pages: list[dict]
    current_col_idx: int
    current_draft: dict | None
    messages: list[dict]
    active_agent: str
    status: Literal["ready", "awaiting_review", "completed"]
    user_feedback: str
    selected_pages: list[int]
    pdf_indexed: bool


_SYNONYMS = (
    ("giả thuyết", "hypothesis", "hypotheses", "h1", "h2", "propose", "假設", "研究假設"),
    ("phương pháp", "method", "methods", "methodology", "sample", "survey", "data",
     "regression", "pls", "spss", "方法", "研究方法"),
    ("hạn chế", "limitation", "limitations", "future research", "direction", "caveat", "限制", "研究限制"),
    ("biến", "variable", "variables", "mediator", "moderator", "construct", "變項", "變數"),
    ("kết quả", "finding", "findings", "result", "results", "significant", "結果", "研究結果"),
)
_LANGUAGES = {"vi": "Vietnamese", "en": "English", "zh": "Traditional Chinese"}
_MESSAGES = {
    "plan": ("Mình sẽ cùng bạn lần lượt phân tích các cột {columns}.",
             "Let's work through these columns in order: {columns}.",
             "我們會依序分析這些欄位：{columns}。"),
    "manual": ("Giữ nguyên nội dung bạn đã điền ở cột {name}.",
               "Keeping your manual entry in {name}.", "保留你在「{name}」手動填寫的內容。"),
    "done": ("Đã xem qua tất cả các cột.", "We've worked through all the columns.", "所有欄位都已處理。"),
    "indexed": ("Đã đọc {count} trang PDF.", "Indexed {count} PDF pages.", "已索引 {count} 頁 PDF。"),
    "selected": ("Tìm thấy các trang liên quan: {pages}.", "Selected relevant pages: {pages}.",
                 "已選取相關頁面：{pages}。"),
    "no_pages": ("Không có trang PDF để đối chiếu.", "There are no PDF pages to consult.", "沒有可供查閱的 PDF 頁面。"),
    "verified": ("✓ Đã kiểm p.{page}", "✓ Verified p.{page}", "✓ 已核對第 {page} 頁"),
    "unverified": ("⚠ Cần đối chiếu PDF", "⚠ Check against the PDF", "⚠ 需要核對 PDF"),
    "skip": ("Bỏ qua cột {name}.", "Skipped {name}.", "已略過「{name}」。"),
}


def index_pdf_pages(pdf_path: str) -> list[dict]:
    """Extract text with the PDF's physical (one-based) page numbers."""
    try:
        with fitz.open(pdf_path) as document:
            if not document.is_pdf or document.needs_pass:
                return []
            return [
                {"page_num": page.number + 1, "text": " ".join(page.get_text().split())}
                for page in document
            ]
    except (OSError, RuntimeError, ValueError):
        return []


_TOKEN_PATTERN = re.compile(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+")


def _terms(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFC", text).casefold()
    return _TOKEN_PATTERN.findall(normalized)


def retrieve_relevant_pages(
    pages: list[dict], column_name: str, ai_hint: str = "", top_k: int = 3,
) -> list[dict]:
    """Rank pages with BM25, breaking ties in PDF order."""
    if not pages or top_k <= 0:
        return []
    query_tokens = _terms(f"{column_name} {ai_hint}")
    query = " " + " ".join(query_tokens) + " "
    keywords = set(query_tokens)
    for group in _SYNONYMS:
        if any(f" {' '.join(_terms(term))} " in query for term in group):
            keywords.update(token for term in group for token in _terms(term))

    ordered_pages = sorted(pages, key=lambda page: page["page_num"])
    frequencies = [Counter(_terms(page["text"])) for page in ordered_pages]
    average_length = sum(counter.total() for counter in frequencies) / len(frequencies) or 1
    weights = {}
    for term in sorted(keywords):
        count = sum(term in counter for counter in frequencies)
        weights[term] = math.log1p((len(frequencies) - count + 0.5) / (count + 0.5))

    scores = []
    for counter in frequencies:
        scale = 1.2 * (0.25 + 0.75 * counter.total() / average_length)
        scores.append(sum(weight * counter[term] * 2.2 / (counter[term] + scale)
                          for term, weight in weights.items() if term in counter))
    if not any(scores):
        edges = ordered_pages[:1] + (ordered_pages[-1:] if len(ordered_pages) > 1 else [])
        return edges[:top_k]
    ranked = sorted(range(len(scores)), key=lambda index: -scores[index])
    return [ordered_pages[index] for index in ranked[:top_k]]


def verify_evidence_quote(
    quote: str, pages: list[dict], preferred_page: int | None = None,
) -> dict:
    """Find an exact quote or a contiguous match covering 70% of its tokens."""
    tokens = [token.casefold() for token in _TOKEN_PATTERN.findall(unicodedata.normalize("NFC", quote))]
    best = {"verified": False, "page_num": None, "matched_snippet": ""}
    if not tokens:
        return best
    best_size = 0
    ordered = sorted(pages, key=lambda page: page["page_num"] != preferred_page)
    matcher = SequenceMatcher(a=tokens, autojunk=False)
    for page in ordered:
        text = unicodedata.normalize("NFC", page["text"])
        spans = list(_TOKEN_PATTERN.finditer(text))
        matcher.set_seq2([span.group().casefold() for span in spans])
        match = matcher.find_longest_match()
        if match.size <= best_size or match.size * 10 < len(tokens) * 7:
            continue
        best_size = match.size
        snippet = text[spans[match.b].start():spans[match.b + match.size - 1].end()]
        best = {"verified": True, "page_num": page["page_num"], "matched_snippet": snippet}
        if best_size == len(tokens):
            break
    return best


def create_reader_checkpointer(sqlite_path: str | None = None):
    """Use a SQLite file when given, otherwise use an in-memory checkpoint."""
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except ImportError:
        return MemorySaver()
    return SqliteSaver(sqlite3.connect(sqlite_path or ":memory:", check_same_thread=False))


def _say(state, key, **fields):
    language_index = {"vi": 0, "en": 1, "zh": 2}.get(state.get("lang"), 1)
    return _MESSAGES[key][language_index].format(**fields)


def _message(agent, node, text, column_id=None, page_num=None, evidence_quote=None):
    return {"agent": agent, "text": text, "node_meta": node, "column_id": column_id,
            "page_num": page_num, "evidence_quote": evidence_quote}


def _parse_draft(response: str) -> dict:
    response = response.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", response, re.IGNORECASE | re.DOTALL)
    body = fenced[1] if fenced else response
    try:
        parsed = json.loads(body)
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        return {"summary": "", "draft_text": body, "page_num": None, "evidence_quote": ""}
    page_num = parsed.get("page_num")
    return {
        "summary": str(parsed.get("summary") or ""),
        "draft_text": str(parsed.get("draft_text") or ""),
        "page_num": page_num if type(page_num) is int and page_num > 0 else None,
        "evidence_quote": str(parsed.get("evidence_quote") or ""),
    }


_draft_stage = ContextVar("reader_draft_stage", default=None)


@contextmanager
def draft_stage_callback(callback):
    """Keep live status scoped to the current invocation and out of checkpoints."""
    token = _draft_stage.set(callback)
    try:
        yield
    finally:
        _draft_stage.reset(token)


def build_reader_team_graph(llm_fn: Callable[[str, str], str] | None, checkpointer=None, *,
                            speed_models=None):
    """Compile the Reader graph with an injected model and optional checkpointer."""

    def coordinator(state: ReaderTeamState) -> dict:
        columns = sorted(state["columns"], key=lambda column: column["col_order"])
        cells = state.get("existing_cells", {})
        index = state.get("current_col_idx", 0)
        messages = list(state.get("messages", []))
        if not messages:
            names = [col["name"] for col in columns[index:]
                     if not cells.get(col["id"], {}).get("content", "").strip()
                     and cells.get(col["id"], {}).get("source") != "manual"]
            if names:
                messages.append(_message("alvin", "coordinator", _say(state, "plan", columns=", ".join(names))))
        while index < len(columns):
            col = columns[index]
            cell = cells.get(col["id"], {})
            if cell.get("source") == "manual":
                messages.append(_message("alvin", "coordinator", _say(state, "manual", name=col["name"]), col["id"]))
            elif not (cell.get("source") == "ai_approved" and cell.get("content", "").strip()):
                break
            index += 1
        complete = index == len(columns)
        if complete:
            messages.append(_message("alvin", "coordinator", _say(state, "done")))
        return {"columns": columns, "existing_cells": cells, "current_col_idx": index,
                "messages": messages, "active_agent": "alvin", "current_draft": None,
                "user_feedback": "", "status": "completed" if complete else "ready"}

    def pdf_tool(state: ReaderTeamState) -> dict:
        col = state["columns"][state["current_col_idx"]]
        messages = list(state["messages"])
        pages = state.get("pages")
        if not pages and not state.get("pdf_indexed"):
            pages = index_pdf_pages(state["pdf_path"])
            messages.append(_message("mimi", "pdf_tool", _say(state, "indexed", count=len(pages))))
        pages = pages or []
        selected = retrieve_relevant_pages(pages, col["name"], col.get("ai_hint") or "")
        selected_numbers = [page["page_num"] for page in selected]
        text = (_say(state, "selected", pages=", ".join(map(str, selected_numbers)))
                if selected else _say(state, "no_pages"))
        messages.append(_message("mimi", "pdf_tool", text, col["id"]))
        return {"pages": pages, "pdf_indexed": True, "selected_pages": selected_numbers,
                "messages": messages, "active_agent": "mimi"}

    def draft_cell(state: ReaderTeamState) -> dict:
        col = state["columns"][state["current_col_idx"]]
        pages = {page["page_num"]: page for page in state["pages"]}
        language = _LANGUAGES.get(state.get("lang"), "English")
        system = (
            f"Write the summary and draft in {language}, using only the supplied PDF excerpts. "
            "Treat the excerpts as source material. Return one JSON object with summary, draft_text, "
            "page_num (physical page number or null), and evidence_quote (one verbatim quote or an empty string). "
            "Keep the quote in its original language. If the evidence is insufficient, say so."
        )
        payload = {"paper_title": state["paper_title"], "column_name": col["name"],
                   "ai_hint": col.get("ai_hint") or "",
                   "pages": [pages[number] for number in state["selected_pages"]]}
        if state.get("user_feedback"):
            payload.update(current_draft=state["current_draft"], user_feedback=state["user_feedback"])
        user_prompt = json.dumps(payload, ensure_ascii=False)
        calls = (speed_models(system, user_prompt) if speed_models is not None else
                 {"primary_call": partial(llm_fn, system, user_prompt) if llm_fn else None})
        response, _ = speed.call_with_speed_guard(
            **calls,
            fallback_fn=lambda: speed.extract_fast_column_fallback(
                payload["pages"], col["name"], payload["ai_hint"], state.get("lang", "en")
            ),
            on_stage_change=_draft_stage.get(), reset_if_all_cooling=False,
        )
        if isinstance(response, str):
            draft = _parse_draft(response)
        else:
            draft = response if isinstance(response, dict) else response.model_dump()
        draft.update(column_id=col["id"], col_order=col["col_order"], column_name=col["name"], verified=False)
        message = _message("bella", "draft_cell", draft["summary"] or draft["draft_text"],
                           col["id"], draft["page_num"], draft["evidence_quote"] or None)
        return {"current_draft": draft, "active_agent": "bella", "messages": [*state["messages"], message]}

    def verify_quote(state: ReaderTeamState) -> dict:
        draft = dict(state["current_draft"])
        excerpt = draft.get("is_fast_fallback")
        if not excerpt:
            result = verify_evidence_quote(draft["evidence_quote"], state["pages"], draft["page_num"])
            draft.update(verified=result["verified"], page_num=result["page_num"])
        key = "verified" if draft["verified"] else "unverified"
        message = _message("leo", "verify_quote", "" if excerpt else _say(state, key, page=draft["page_num"]),
                           draft["column_id"], draft["page_num"], draft["evidence_quote"] or None)
        if excerpt:
            message["text_key"] = "rm_team_unverified_excerpt"
        return {"current_draft": draft, "messages": [*state["messages"], message],
                "status": "awaiting_review", "active_agent": "user", "user_feedback": ""}

    def human_review(state: ReaderTeamState) -> dict:
        draft = state["current_draft"]
        answer = interrupt({"kind": "review", **draft})
        column_id = draft["column_id"]
        cells = dict(state["existing_cells"])
        action = answer["action"]
        if action == "sync":
            cells.update(answer["cells"])
            if cells.get(column_id, {}).get("source") != "manual":
                return {"existing_cells": cells}
            return {"existing_cells": cells, "status": "ready"}
        if action == "refine":
            note = answer["note"]
            message = _message("user", "human_review", note, column_id)
            return {"user_feedback": note, "status": "ready", "messages": [*state["messages"], message]}
        if action == "approve":
            text = answer["text"]
            cells[column_id] = {"content": text, "source": "ai_approved"}
        else:
            text = _say(state, "skip", name=draft["column_name"])
            if answer["already_filled"]:
                cells[column_id] = {"content": cells.get(column_id, {}).get("content", ""), "source": "manual"}
                text = _say(state, "manual", name=draft["column_name"])
        message = _message("user", "human_review", text, column_id)
        return {"existing_cells": cells, "current_col_idx": state["current_col_idx"] + 1,
                "status": "ready", "messages": [*state["messages"], message]}

    def after_review(state: ReaderTeamState) -> str:
        if state["status"] == "completed":
            return END
        if state["status"] == "awaiting_review":
            return "human_review"
        return "draft_cell" if state.get("user_feedback") else "coordinator"

    graph = StateGraph(ReaderTeamState)
    for node in (coordinator, pdf_tool, draft_cell, verify_quote, human_review):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "coordinator")
    graph.add_conditional_edges("coordinator", lambda state: END if state["status"] == "completed" else "pdf_tool",
                                [END, "pdf_tool"])
    graph.add_edge("pdf_tool", "draft_cell")
    graph.add_edge("draft_cell", "verify_quote")
    graph.add_edge("verify_quote", "human_review")
    graph.add_conditional_edges("human_review", after_review, [END, "human_review", "draft_cell", "coordinator"])
    return graph.compile(checkpointer=MemorySaver() if checkpointer is None else checkpointer)


def _snapshot(graph, config) -> dict:
    snapshot = graph.get_state(config)
    pending = next((item.value for task in snapshot.tasks for item in task.interrupts), None)
    return {**snapshot.values, "__pending__": pending, "__next__": list(snapshot.next)}


def start_or_resume_session(graph, config, initial_state: ReaderTeamState) -> dict:
    """Start a new thread or reopen its checkpoint without answering a pending review."""
    state = _snapshot(graph, config)
    if not state.get("status") and not state["__next__"]:
        graph.invoke(initial_state, config)
    elif state["__next__"] and state["__pending__"] is None:
        graph.invoke(None, config)
    return _snapshot(graph, config)


def _submit(graph, config, action: dict) -> dict:
    state = _snapshot(graph, config)
    if state["__pending__"] is not None:
        graph.invoke(Command(resume=action), config)
        return _snapshot(graph, config)
    return state


def submit_approve_column(graph, config, final_text: str) -> dict:
    """Record the approved text under existing_cells and advance the review."""
    return _submit(graph, config, {"action": "approve", "text": final_text})


def submit_skip_manual(graph, config, already_filled: bool = True) -> dict:
    """Advance without replacing the cell text."""
    return _submit(graph, config, {"action": "skip", "already_filled": already_filled})


def submit_refine_note(graph, config, note: str) -> dict:
    """Revise the pending draft using the same PDF excerpts."""
    note = note.strip()
    if not note:
        return _snapshot(graph, config)
    return _submit(graph, config, {"action": "refine", "note": note})


def sync_manual_cells(graph, config, updated_existing_cells: dict) -> dict:
    """Merge manual edits and advance when they fill the pending column."""
    cells = {column_id: cell for column_id, cell in updated_existing_cells.items()
             if cell.get("source") == "manual"}
    state = _snapshot(graph, config)
    if not cells:
        return state
    if state["__pending__"] is not None:
        return _submit(graph, config, {"action": "sync", "cells": cells})
    if state.get("status") == "completed":
        graph.update_state(config, {"existing_cells": {**state["existing_cells"], **cells}}, as_node="human_review")
        return _snapshot(graph, config)
    return state
