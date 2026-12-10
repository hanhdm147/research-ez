"""Tests for the five UX fixes of the external review of 04/12/2026 (FB-75..79).

  1. Background AI jobs (core/bg_jobs.py): real threads (progress, done, cancel, failure), the Reader
     "Read with AI" / "Read all" buttons and the Scout "Draft the next 15" button (inline in AppTest).
  2. Master-detail shortlist: top 10 first, "Show the next" toggle (the review -> save flow itself is in
     tests/test_scout.py).
  3. Reader above the fold: one header row (no stepper), Cite / Links popover, panes of 680 px.
  4. Open-access PDF: repositories before the publisher; calm two-step fallback when the download is refused.
  5. Weak-gap actions: other papers' limitations (+ add to the card), citing papers (Tier 2+), Scout this phrase.

Run from the project root:  python -m pytest tests/test_ux_review_0412.py -q
"""

import time

import pytest

from test_scout import EN, V2_TEXT, FakeAsk, _all_text, _app, _confirm_search, _fill_shortlist, _goto, _graph, tmp_db  # noqa: F401

import core.db as db
from core import bg_jobs, discovery, framing, journal_tiers as jt, scout_agent as sa, scout_search as ss
from core import scout_store as store


# ------------------------------------------------------------------ 1. background jobs (real threads)
def _wait(job_id, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        j = bg_jobs.get(job_id)
        if j["status"] in bg_jobs.FINAL:
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_bg_job_thread_progress_done_cancel_fail(tmp_db, monkeypatch):
    monkeypatch.setattr(bg_jobs, "SYNC", False)

    def work(job):
        for i in range(3):
            job.step(i + 1, f"paper {i}")
            job.log("rd_item_done", paper=f"P{i}", n=4)
        return {"ok": 3}
    j = _wait(bg_jobs.start("read", "all", 3, work))
    assert j["status"] == "done" and j["done"] == 3 and j["result"] == {"ok": 3} and len(j["log"]) == 3
    assert j["elapsed"] >= 0 and bg_jobs.running() == []

    started = []

    def slow(job):
        for i in range(200):
            if job.cancelled():
                return {"stopped_at": i}
            started.append(i)
            job.step(i, "")
            time.sleep(0.02)
    jid = bg_jobs.start("read", "x", 200, slow)
    while not started:
        time.sleep(0.01)
    assert bg_jobs.active("read")["job_id"] == jid
    bg_jobs.cancel(jid)
    j = _wait(jid)
    assert j["status"] == "cancelled" and j["done"] < 200

    def boom(job):
        raise ValueError("bad answer")
    j = _wait(bg_jobs.start("draft", "t", 1, boom))
    assert j["status"] == "failed" and "bad answer" in j["error"]


def test_bg_job_left_running_by_a_restart_is_interrupted(tmp_db, monkeypatch):
    conn = db.get_connection()
    conn.execute("INSERT INTO scout_jobs (job_id, kind, ref, total, done, status, log, started_at) "
                 "VALUES ('Jold', 'read', 'W1', 2, 1, 'running', '[]', '2026-12-04T10:00:00')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(bg_jobs, "SYNC", False)
    assert bg_jobs.get("Jold")["status"] == "interrupted"


def _pdf_item(tmp_db, monkeypatch, item_ids=("W1",)):
    import pymupdf

    from core import library_storage as library
    from core.ingest import ingest_pdf
    from ui.v2 import components, page_reader
    papers = tmp_db / "papers"
    papers.mkdir(exist_ok=True)
    monkeypatch.setattr(components, "PAPERS_DIR", papers)
    monkeypatch.setattr(page_reader, "PAPERS_DIR", papers)
    existing = library.list_projects()
    proj = existing[0] if existing else library.create_project("Test Project", base_dir=tmp_db / "projects")
    library.assign_papers_to_project(list(item_ids), proj["id"], base_dir=tmp_db / "projects")
    for iid in item_ids:
        pdf = pymupdf.open()
        pdf.new_page().insert_text((72, 72), f"We study algorithm aversion in {iid}. Our sample is small.")
        ck = f"Paper_{iid}"
        pdf.save(str(papers / f"{ck}.pdf"))
        ingest_pdf(str(papers / f"{ck}.pdf"), ck)
        store.set_item(iid, citekey=ck)
    return page_reader


def test_reader_zero_auto_ai_and_c3_mode_toggle(tmp_db, monkeypatch):
    _fill_shortlist()
    store.set_item("W1", read_at=None)
    page_reader = _pdf_item(tmp_db, monkeypatch, ("W1", "W3"))
    calls = []

    def forbidden_read(*args, **kwargs):
        calls.append(1)
        raise AssertionError("Package C1 must never automatically call LLM on Reader open")

    monkeypatch.setattr(page_reader.reader, "read_paper", forbidden_read)
    monkeypatch.setattr(page_reader, "_ask", lambda *a, **k: forbidden_read)
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    assert calls == []
    assert at.segmented_control(key="rm_read_mode").value == "manual"
    at.segmented_control(key="rm_read_mode").set_value("team").run()
    assert not at.exception, [e.value for e in at.exception]
    assert calls == []
    assert V2_TEXT[EN]["rm_manual_no_table"] in _all_text(at)
    assert bg_jobs.running() == []


def test_reader_team_pdf_cross_check_and_approval(tmp_db, monkeypatch):
    from core import library_storage, reader_matrix_store as matrix

    _fill_shortlist()
    page_reader = _pdf_item(tmp_db, monkeypatch)
    pid = library_storage.list_projects()[0]["id"]
    tid = matrix.create_matrix_table(pid, "Team review", [{"name": name} for name in ("Methods", "Sample", "Findings")])
    first, second, third = matrix.get_matrix_table(tid)["columns"]
    quote = "We study algorithm aversion in W1."
    pdf = {}
    event = {}
    calls, notes = [], []
    chat_html = page_reader.scout_chat.chat_html

    def ask(prompt, schema, **kwargs):
        calls.append(prompt)
        return schema(summary="Summary", draft_text="Initial draft", page_num=1, evidence_quote=quote)

    def annotator(*args, **kwargs):
        pdf.update(kwargs)
        return event.pop("next", None)

    def render_chat(messages, typing=None, note="", **kwargs):
        if note:
            notes.append(note)
        return chat_html(messages, typing, note, **kwargs)

    monkeypatch.setattr(page_reader.speed, "discover_configured_candidates", lambda **_: [("gemini", "test")])
    monkeypatch.setattr(page_reader.speed.core_llm, "ask_json_once", ask)
    monkeypatch.setattr(page_reader.scout_chat, "chat_html", render_chat)
    monkeypatch.setattr(page_reader, "render_pdf_annotator", annotator)
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "reader")
    assert not calls
    at.segmented_control(key="rm_read_mode").set_value("team").run()
    assert not at.exception
    assert len(calls) == 1
    assert "Drafting the cell from" in notes[0]

    def button(suffix):
        return next(b for b in at.button if b.key and b.key.endswith(suffix))

    assert button(":approve").label == "Save to column 5"
    assert "Click View on PDF to check before saving." in [caption.value for caption in at.caption]
    button(":pdf").click().run()
    assert at.get_by_key("rm_team_floating")
    assert at.segmented_control(key="rm_read_mode").value == "manual"
    assert pdf["focus_request"]["page_num"] == 1
    assert pdf["focus_request"]["quote_text"] == quote
    assert pdf["focus_request"]["nonce"]
    event["next"] = {"action": "assign_column", "column_id": first["id"], "page_num": 1,
                     "quote_text": "Manual evidence", "event_id": "reader-team-manual"}
    at.run()
    button(":reopen").click().run()
    assert not at.exception
    assert len(calls) == 2 and "Sample" in calls[-1]
    note = next(widget for widget in at.chat_input if widget.key.endswith(":refine"))
    note.set_value("Separate the sample from the methods.").run()
    assert len(calls) == 3 and "Separate the sample" in calls[-1]
    draft = next(widget for widget in at.text_area if widget.key.endswith(":draft"))
    draft.set_value("Edited sample")
    button(":approve").click().run()
    assert not at.exception
    assert len(calls) == 4 and "Findings" in calls[-1]
    button(":skip").click().run()
    assert not at.exception
    cells = matrix.get_paper_matrix_cells(tid, "W1")
    assert cells[first["id"]]["source"] == "manual"
    assert "Manual evidence" in cells[first["id"]]["content"]
    assert cells[second["id"]] == {"content": "Edited sample", "source": "ai_approved", "page_refs": [1]}
    assert third["id"] not in cells


# ------------------------------------------------------------------ 2. review table and single-paper motivation
def test_review_top10_and_draft_more(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(sa, "DRAFT_FIRST", 1)              # only one draft before the review
    monkeypatch.setattr(page_scout, "TOP_N", 2)            # the toggle shows the rest
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: _graph(FakeAsk()))
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(page_scout, "_ask", lambda **kwargs: FakeAsk())
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "scout-idea")
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    _confirm_search(at)
    assert not at.exception, [e.value for e in at.exception]
    thread = at.session_state["sc_thread"]
    values = at.session_state["sc_values"]
    assert sum(1 for r in values["shown"] if r.get("motivation")) == 1
    assert sum((b.key or "").startswith("sc_open_") for b in at.button) == 2
    at.toggle(key=f"sc_more_{thread}_1").set_value(True).run()
    assert sum((b.key or "").startswith("sc_open_") for b in at.button) == len(values["shown"])
    first = next(row["openalex_id"] for row in values["shown"] if row.get("abstract") and not row.get("motivation"))
    at.session_state["sc_chat"] = None
    at.run()
    at.button(key=f"sc_open_{first}").click().run()
    at.button(key=f"sc_draft_one_{first}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    drafts = store.get_drafts(values["run_id"])
    assert set(drafts) == {first}
    assert drafts[first]["motivation"] == "People avoid algorithms."
    at.button(key="sc_pop_keep").click().run()
    at.button(key=f"sc_save_{thread}_1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    item = store.get_item(first)
    assert item and item["motivation_draft"] == drafts[first]["motivation"]


def test_draft_more_and_with_drafts(tmp_db):
    rows = [{"openalex_id": "W1", "title": "a", "abstract": "x", "motivation": "has"},
            {"openalex_id": "W2", "title": "b", "abstract": "y"},
            {"openalex_id": "W3", "title": "c", "abstract": ""}]
    drafts = sa.draft_more(rows, FakeAsk())
    assert set(drafts) == {"W2"}
    store.save_drafts("R9", drafts)
    merged = store.with_drafts("R9", rows)
    assert [row["motivation"] for row in merged] == ["has", "People avoid algorithms.", ""]


# ------------------------------------------------------------------ 3. reader header
def test_reader_compact_header(tmp_db, monkeypatch):
    _fill_shortlist()
    _pdf_item(tmp_db, monkeypatch, ("W1",))
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    keys = {b.key for b in at.button}
    assert not any(k and k.startswith("stepper_") for k in keys)          # no duplicate top nav
    assert at.selectbox(key="rd_pick") is not None
    meta = next(p for p in at.get("popover") if p.proto.popover.label == V2_TEXT[EN]["rm_more_menu"])
    assert V2_TEXT[EN]["rd_cite_links"] in [p.label for p in meta.get("expander")]
    from ui.v2.page_reader import PANE_H
    assert PANE_H == 680


# ------------------------------------------------------------------ 4. open-access fallback
def test_oa_locations_repository_first():
    work = {"locations": [
        {"is_oa": True, "pdf_url": "https://misq.org/a.pdf", "source": {"type": "journal"}},
        {"is_oa": False, "pdf_url": "https://closed.org/b.pdf", "source": {"type": "repository"}},
        {"is_oa": True, "pdf_url": "https://arxiv.org/pdf/1", "source": {"type": "repository"}},
        {"is_oa": True, "pdf_url": None, "source": {"type": "repository"}}]}
    locs = discovery.oa_locations(work)
    assert locs == [("repository", "https://arxiv.org/pdf/1"), ("publisher", "https://misq.org/a.pdf")]
    src = discovery.pdf_sources({"pdf_locations": locs, "oa_pdf_url": "https://misq.org/a.pdf"})
    assert [u for _, u in src] == ["https://arxiv.org/pdf/1", "https://misq.org/a.pdf"]


def test_reader_empty_pdf_redirects_to_library(tmp_db):
    from core import library_storage as library
    _fill_shortlist()
    proj = library.create_project("No PDF Project", base_dir=tmp_db / "projects")
    library.assign_papers_to_project(["W3"], proj["id"], base_dir=tmp_db / "projects")
    at = _app()
    at.session_state["v2_lang"] = EN
    at.session_state["rd_library_project"] = proj["id"]
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    text = _all_text(at)
    assert V2_TEXT[EN]["rm_no_pdf_body"] in text
    assert any(b.key == f"rm_btn_go_lib_{proj['id']}" for b in at.button)


# ------------------------------------------------------------------ 5. weak-gap actions
def _weak_card():
    _fill_shortlist()
    store.save_reader("W3", [{"field": "limitation", "text": "One country", "page": 3,
                              "quote": "Data come from one country only.", "verify": "verified"}])
    refs = [g["ref"] for g in framing.gap_leads() if g["item_id"] == "W1"]
    return store.save_card({"title": "", "quotes": refs})


def test_weak_gap_actions(tmp_db, monkeypatch):
    cid = _weak_card()
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(ss, "citing_papers", lambda client, wid: [
        {"tier_tier": 1, "title": "A citing paper", "first_author": "Ng", "year": 2024, "journal": "ISR",
         "cited_by_count": 12, "doi": "10.1/c"}])
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    assert not at.exception, [e.value for e in at.exception]
    # 1. other papers' limitations, then add one to the card
    at.button(key=f"lr_wo_{cid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    picks = [b for b in at.checkbox if b.key and b.key.startswith("gl_sel_")]
    assert len(picks) == 1 and "W3" in picks[0].key
    picks[0].check().run()
    at.button(key="lr_add_to_card").click().run()
    assert not at.exception, [e.value for e in at.exception]
    card = store.list_cards()[0]
    assert len(card["quotes"]) == 3 and not framing.weak_gap(framing.resolve_quotes(card["quotes"]))
    assert "lr_lead_filter" not in at.session_state


def test_weak_gap_citing_and_scout_phrase(tmp_db, monkeypatch):
    cid = _weak_card()
    from ui.v2 import page_scout
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(ss, "citing_papers", lambda client, wid: [
        {"tier_tier": 1, "title": "A citing paper", "first_author": "Ng", "year": 2024, "journal": "ISR",
         "cited_by_count": 12, "doi": "10.1/c"}])
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    at.button(key=f"lr_wc_{cid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "A citing paper" in _all_text(at)
    at.button(key=f"lr_ws_{cid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    first = framing.resolve_quotes(store.list_cards()[0]["quotes"])[0]
    assert at.session_state["sc_idea"] == framing.phrase_keywords(first.get("quote") or first.get("text"))
    assert at.text_area(key="sc_idea").value == at.session_state["sc_idea"]


def test_citing_papers_tier_filter(tmp_db, monkeypatch):
    from test_scout import CITING, WORKS

    class C:
        def get(self, path, params=None):
            assert params["filter"] == "cites:W1"
            return {"results": CITING + WORKS[2:5]}
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    rows = ss.citing_papers(C(), "https://openalex.org/W1", min_tier=2)
    assert rows and all(r["tier_tier"] in (1, 2) for r in rows)
    assert "Unknown Local Journal" not in {r["journal"] for r in rows}


def test_phrase_keywords():
    assert framing.phrase_keywords("Future research should examine algorithm aversion among expert "
                                   "forecasters in healthcare.") == "algorithm aversion expert forecasters healthcare"
