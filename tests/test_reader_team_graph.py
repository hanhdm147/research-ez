import json
from contextlib import closing

import pymupdf as fitz
import pytest
from langgraph.checkpoint.memory import MemorySaver
from test_scout import _fill_shortlist, tmp_db  # noqa: F401

from core import library_storage, reader_matrix_store as matrix
from ui.v2.i18n import EN, VI, ZH, V2_TEXT

from services.reader_team_graph import (
    build_reader_team_graph,
    create_reader_checkpointer,
    index_pdf_pages,
    retrieve_relevant_pages,
    start_or_resume_session,
    submit_approve_column,
    submit_refine_note,
    submit_skip_manual,
    sync_manual_cells,
    verify_evidence_quote,
)

QUOTE = "The survey included 250 participants from three regional universities."
PAGE_TEXT = [
    "Introduction and background on student engagement.",
    f"Methods and regression. {QUOTE}",
    "H1 proposes an association between engagement and performance.",
    "Results show a significant finding. Limitations and future research follow.",
]


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "paper.pdf"
    with fitz.open() as document:
        for text in PAGE_TEXT:
            document.new_page().insert_text((50, 50), text)
        document.save(path)
    return str(path)


def test_index_pdf_pages(pdf, tmp_path):
    assert index_pdf_pages(pdf) == [
        {"page_num": number, "text": text} for number, text in enumerate(PAGE_TEXT, 1)
    ]
    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"invalid")
    empty = tmp_path / "empty.pdf"
    empty.touch()
    assert index_pdf_pages(str(invalid)) == index_pdf_pages(str(empty)) == []
    assert index_pdf_pages(str(tmp_path / "missing.pdf")) == []


def test_retrieve_relevant_pages(pdf):
    pages = index_pdf_pages(pdf)
    assert retrieve_relevant_pages(pages, "phương pháp", top_k=1) == [pages[1]]
    assert retrieve_relevant_pages(pages, "Notes", "H1", top_k=2)[0] == pages[2]
    assert retrieve_relevant_pages(pages, "研究限制", top_k=1) == [pages[3]]
    assert retrieve_relevant_pages(pages, "unmatched") == [pages[0], pages[-1]]
    assert retrieve_relevant_pages(pages, "unmatched", top_k=1) == pages[:1]
    assert retrieve_relevant_pages(pages, "method", top_k=0) == []


def test_verify_evidence_quote(pdf):
    pages = index_pdf_pages(pdf)
    actual = verify_evidence_quote(QUOTE.upper().replace("included ", "included,\n"), pages, 4)
    assert actual == {"verified": True, "page_num": 2, "matched_snippet": QUOTE.rstrip(".")}
    partial = verify_evidence_quote("included 250 participants from three regional universities invented", pages)
    assert partial["verified"] and partial["page_num"] == 2
    assert verify_evidence_quote("Recruitment took place aboard a spacecraft.", pages) == {
        "verified": False, "page_num": None, "matched_snippet": "",
    }
    assert not verify_evidence_quote("  ... ", pages)["verified"]


def _initial(pdf, existing_cells=None):
    return {
        "project_id": 1, "table_id": 2, "paper_id": 3, "paper_title": "Study", "pdf_path": pdf,
        "lang": "vi",
        "columns": [
            {"id": 17, "col_order": 7, "name": "Results", "ai_hint": ""},
            {"id": 15, "col_order": 5, "name": "Methods", "ai_hint": ""},
            {"id": 16, "col_order": 6, "name": "Hypotheses", "ai_hint": ""},
        ],
        "existing_cells": existing_cells or {},
    }


@pytest.fixture
def model():
    calls = []

    def llm(system, user):
        prompt = json.loads(user)
        calls.append(prompt)
        if prompt["column_name"] == "Hypotheses":
            return "A plain-text draft."
        draft = {
            "summary": "Summary", "draft_text": prompt.get("user_feedback", "Initial draft"),
            "page_num": 4, "evidence_quote": QUOTE,
        }
        return "```json\n" + json.dumps(draft) + "\n```"

    return llm, calls


def test_review_flow(pdf, model, monkeypatch):
    llm, calls = model
    graph = build_reader_team_graph(llm, MemorySaver())
    config = {"configurable": {"thread_id": "full"}}
    manual = {"source": "manual", "content": "Hân's entry"}
    initial = _initial(pdf, {16: manual})
    reads = []

    def index(path):
        reads.append(path)
        return index_pdf_pages(path)

    monkeypatch.setattr("services.reader_team_graph.index_pdf_pages", index)
    state = start_or_resume_session(graph, config, initial)
    assert state["status"] == "awaiting_review"
    assert state["__pending__"]["column_id"] == 15
    assert state["current_draft"]["verified"]
    assert state["current_draft"]["page_num"] == 2
    assert len(calls[0]["pages"]) <= 3
    assert start_or_resume_session(graph, config, initial) == state

    state = submit_approve_column(graph, config, "Edited methods")
    assert state["current_draft"]["column_id"] == 17
    assert state["existing_cells"][15] == {"source": "ai_approved", "content": "Edited methods"}
    assert any(msg["agent"] == "alvin" and msg["column_id"] == 16 for msg in state["messages"])

    state = submit_refine_note(graph, config, "Make it shorter")
    assert state["current_draft"]["column_id"] == 17
    assert calls[-1]["current_draft"]["draft_text"] == "Initial draft"
    assert calls[-1]["user_feedback"] == "Make it shorter"
    assert state["current_draft"]["draft_text"] == "Make it shorter"

    state = submit_approve_column(graph, config, "Final results")
    assert state["status"] == "completed" and state["__pending__"] is None
    assert state["existing_cells"][16] == manual
    assert state["existing_cells"][17] == {"source": "ai_approved", "content": "Final results"}
    assert [call["column_name"] for call in calls] == ["Methods", "Results", "Results"]
    assert reads == [pdf]
    assert all(set(msg) == {"agent", "text", "node_meta", "column_id", "page_num", "evidence_quote"}
               for msg in state["messages"])


@pytest.mark.parametrize("already_filled", [True, False])
def test_submit_skip_manual(pdf, model, already_filled):
    llm, calls = model
    graph = build_reader_team_graph(llm)
    config = {"configurable": {"thread_id": "skip"}}
    start_or_resume_session(graph, config, _initial(pdf))
    state = submit_skip_manual(graph, config, already_filled)
    assert state["current_draft"]["column_id"] == 16
    assert state["current_draft"]["draft_text"] == "A plain-text draft."
    assert not state["current_draft"]["verified"]
    assert state["existing_cells"].get(15) == ({"content": "", "source": "manual"} if already_filled else None)
    assert len(calls) == 2


def test_sync_manual_cells(pdf, model):
    llm, calls = model
    graph = build_reader_team_graph(llm)
    config = {"configurable": {"thread_id": "sync"}}
    initial = _initial(pdf)
    start_or_resume_session(graph, config, initial)
    future = {"source": "manual", "content": "Already entered hypotheses"}
    state = sync_manual_cells(graph, config, {16: future})
    assert state["__pending__"]["column_id"] == 15
    assert state["existing_cells"][16] == future
    assert len(calls) == 1
    current = {"source": "manual", "content": "Already entered methods"}
    state = sync_manual_cells(graph, config, {15: current})
    assert state["__pending__"]["column_id"] == 17
    assert state["existing_cells"] == {15: current, 16: future}
    assert [call["column_name"] for call in calls] == ["Methods", "Results"]
    state = submit_approve_column(graph, config, "Final results")
    assert state["status"] == "completed"
    replacement = {"source": "manual", "content": "Corrected methods"}
    state = sync_manual_cells(graph, config, {15: replacement})
    assert state["status"] == "completed" and not state["__next__"]
    assert state["existing_cells"][15] == replacement


def test_sqlite_reopens_pending_review(pdf, model, tmp_path):
    pytest.importorskip("langgraph.checkpoint.sqlite")
    llm, calls = model
    path = str(tmp_path / "reader.db")
    config = {"configurable": {"thread_id": "persistent"}}
    saver = create_reader_checkpointer(path)
    with closing(saver.conn):
        graph = build_reader_team_graph(llm, saver)
        state = start_or_resume_session(graph, config, _initial(pdf))
    saver = create_reader_checkpointer(path)
    with closing(saver.conn):
        graph = build_reader_team_graph(llm, saver)
        assert start_or_resume_session(graph, config, _initial(pdf)) == state
        assert len(calls) == 1
        state = submit_approve_column(graph, config, "Approved after reopening")
        assert state["existing_cells"][15]["content"] == "Approved after reopening"


def test_matrix_store_review_round_trip(tmp_db, pdf, model):
    project = library_storage.create_project("Review project", base_dir=tmp_db / "projects")
    pid, iid = project["id"], "W1"
    _fill_shortlist()
    library_storage.assign_papers_to_project([iid], pid, base_dir=tmp_db / "projects")
    tid = matrix.create_matrix_table(pid, "Team matrix", [
        {"name": name} for name in ("Methods", "Hypotheses", "Results", "Limitations")
    ])
    cols = matrix.get_matrix_table(tid)["columns"]
    first, second, third, fourth = [col["id"] for col in cols]
    config = {"configurable": {"thread_id": f"reader_team:{pid}:{tid}:{iid}"}}
    llm, calls = model
    graph = build_reader_team_graph(llm, MemorySaver())

    cells = matrix.get_paper_matrix_cells(tid, iid)
    assert cells == {}
    team_initial = {**_initial(pdf), "project_id": pid, "table_id": tid, "paper_id": iid,
                    "columns": cols, "existing_cells": cells}
    sync_manual_cells(graph, config, cells)
    state = start_or_resume_session(graph, config, team_initial)
    assert state["__pending__"]["column_id"] == first

    page = state["__pending__"]["page_num"]
    state = submit_approve_column(graph, config, "Approved methods")
    matrix.upsert_matrix_cell(tid, first, iid, **state["existing_cells"][first], page_refs=[page])
    assert state["__pending__"]["column_id"] == second

    matrix.add_highlight_and_assign_cell(pid, iid, tid, second, 2, QUOTE, [], "#FEF08A")
    cells = matrix.get_paper_matrix_cells(tid, iid)
    state = sync_manual_cells(graph, config, cells)
    assert state["__pending__"]["column_id"] == third
    assert state["existing_cells"][second]["source"] == "manual"
    matrix.upsert_matrix_cell(tid, second, iid, "Stale approval", source="ai_approved", preserve_manual=True)
    assert matrix.get_paper_matrix_cells(tid, iid) == cells
    assert cells[first] == {"source": "ai_approved", "content": "Approved methods", "page_refs": [2]}
    assert QUOTE in cells[second]["content"]

    state = submit_skip_manual(graph, config, already_filled=True)
    assert state["__pending__"]["column_id"] == fourth
    assert third not in matrix.get_paper_matrix_cells(tid, iid)
    assert [call["column_name"] for call in calls] == ["Methods", "Hypotheses", "Results", "Limitations"]


def test_reader_team_i18n():
    keys = {
        "sc_chat_title", "sc_chat_hide", "rm_manual_no_table",
        "rm_team_role_alvin", "rm_team_role_mimi", "rm_team_role_bella",
        "rm_team_role_leo", "rm_team_role_user", "rm_team_node", "rm_team_column",
        "rm_team_verified", "rm_team_unverified", "rm_team_view_pdf", "rm_team_waiting",
        "rm_team_floating", "rm_team_reopen", "rm_team_draft", "rm_team_approve",
        "rm_team_skip", "rm_team_refine", "rm_team_no_key", "rm_team_error", "rm_team_retry",
    }
    for language in (VI, EN, ZH):
        for key in keys:
            assert V2_TEXT[language][key].format(order=5, page=2, name="Methods", node="draft_cell").strip()


@pytest.mark.parametrize("language", [VI, EN, ZH])
def test_reader_team_translations_preserve_utf8(language):
    translations = V2_TEXT[language]
    keys = {key for key in translations if key.startswith(("rm_team_", "reader_team_"))}
    assert keys
    for key in keys:
        assert "?" not in translations[key], (language, key, translations[key])
        assert "\ufffd" not in translations[key], (language, key, translations[key])

    assert translations["rm_team_role_mimi"] == {
        VI: "Soi PDF", EN: "PDF inspection", ZH: "檢查 PDF",
    }[language]
    assert translations["rm_team_view_pdf"] == {
        VI: "📄 Xem trên PDF · Trang {page}",
        EN: "📄 View in PDF · Page {page}",
        ZH: "📄 查看 PDF · 第 {page} 頁",
    }[language]
    assert translations["rm_team_verified"] == {
        VI: "✓ Đã kiểm p.{page}", EN: "✓ Verified on p.{page}", ZH: "✓ 已查證第 {page} 頁",
    }[language]


def test_speed_wire_bella_extracts_a_verified_page_cited_draft(pdf):
    from core.llm_speed_guard import STAGE_BACKUP, STAGE_FALLBACK, STAGE_PRIMARY
    from services.reader_team_graph import draft_stage_callback

    calls, stages = [], []

    def slow(**kwargs):
        calls.append(kwargs)
        raise TimeoutError

    graph = build_reader_team_graph(
        None, speed_models=lambda *_: {"primary_call": slow, "primary_provider": "reader-test-primary",
                                       "backup_candidates": [("reader-test-backup", "secondary", slow)]},
    )
    with draft_stage_callback(stages.append):
        state = start_or_resume_session(graph, {"configurable": {"thread_id": "fallback"}}, _initial(pdf))
    draft = state["__pending__"]
    assert stages == [STAGE_PRIMARY, STAGE_BACKUP, STAGE_FALLBACK]
    assert [call["provider"] for call in calls] == ["reader-test-primary", "reader-test-backup"]
    assert all(call["timeout"] == 12 and call["disable_thinking"] for call in calls)
    assert draft["is_fast_fallback"] and not draft["verified"]
    assert draft["page_num"] == 2 and "(p.2)" in draft["draft_text"]
    assert QUOTE in draft["evidence_quote"]
