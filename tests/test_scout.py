"""Tests for Research EZ Scout (12/2026). No API call: a fake OpenAlex client, a fake LLM, a fake Crossref.

  1. journal tiers: signals from listed_in / curated lists / estimate / official SJR file, highest wins,
     minimum-tier filter, SCImago CSV check (year, outdated), local file save + remove.
  2. search: merge / dedupe, blended score and badges, filter, snowball overlap counts.
  3. the Key Paper Scout graph: plan -> search -> draft -> interrupt -> snowball -> interrupt -> persist,
     with a pure review node (resume does not call the LLM again), and the no-LLM fallback.
  4. reader: page selection rules, quote checks (verified / page_fixed / paraphrased).
  5. framing: weak-gap warning, APA 7, table rows, gap leads, cards, xlsx / bib / advisor packet.
  6. AppTest: the three screens and Settings in 3 languages, empty and filled; review -> save picks;
     page-text drawer adds a verified field; gap card from 2 quotes of one paper shows the warning.

Run from the project root:  python -m pytest tests/test_scout.py -q
"""

import io
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core import framing, journal_tiers as jt, reader, scout_agent as sa, scout_search as ss  # noqa: E402
from core import scout_store as store  # noqa: E402
from ui.v2.i18n import EN, LANG_NAMES, MISSING, V2_TEXT  # noqa: E402

MARK = MISSING.split("{")[0]


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "scout.db"))
    monkeypatch.setattr(jt, "SJR_DIR", tmp_path / "sjr")
    monkeypatch.setattr(ss, "CACHE_DIR", tmp_path / "cache")
    db.init_db()
    return tmp_path


# ------------------------------------------------------------------ fakes
def _work(i, title, journal, listed_in=(), year=2022, cites=50, abstract=True, rel=10.0, sid=None, core=True,
          wtype="article", refs=()):
    words = f"We study {title.lower()} because people avoid algorithms in decisions." if abstract else None
    inv = {w: [k] for k, w in enumerate(words.split())} if words else None
    return {"id": f"https://openalex.org/W{i}", "doi": f"https://doi.org/10.1234/x{i}", "title": title,
            "publication_year": year, "cited_by_count": cites, "type": wtype, "relevance_score": rel,
            "abstract_inverted_index": inv, "referenced_works": [f"https://openalex.org/W{r}" for r in refs],
            "authorships": [{"author": {"display_name": "Ann Smith"}}, {"author": {"display_name": "Bo Lee"}}],
            "biblio": {"volume": "12", "issue": "3", "first_page": "1", "last_page": "20"},
            "primary_location": {"source": {"id": f"https://openalex.org/S{sid or i}", "display_name": journal,
                                            "issn": [f"1234-56{i % 100:02d}"], "listed_in": list(listed_in),
                                            "is_core": core, "is_in_doaj": False, "type": "journal"}},
            "best_oa_location": {"pdf_url": ""}, "open_access": {"is_oa": False}}


WORKS = [
    _work(1, "Algorithm aversion in forecasting", "MIS Quarterly", ["ft50", "utd24", "abdc-a-star"], 2016, 900, rel=50),
    _work(2, "Overcoming algorithm aversion", "Management Science", ["ft50", "utd24"], 2018, 400, rel=40),
    _work(3, "Trust in AI advice", "Journal of Behavioral Decision Making", ["abdc-a", "norway-1"], 2023, 30, rel=30),
    _work(4, "A systematic review of algorithm aversion", "Some Review Journal", ["norway-1"], 2021, 120, rel=25,
          wtype="review"),
    _work(5, "Algorithm appreciation in tourism", "Unknown Local Journal", [], 2025, 2, rel=20, core=False,
          abstract=False),
]
CITING = [_work(20, "Linked paper A", "Information Systems Research", ["utd24"], 2024, 60, refs=(1, 2)),
          _work(21, "Linked paper B", "Tourism Management", ["abdc-a-star", "norway-2"], 2024, 80)]


class FakeClient:
    def __init__(self):
        self.calls, self.cost_usd, self.log = 0, 0.0, []

    def get(self, path, params=None):
        self.calls += 1
        params = params or {}
        self.log.append((path, dict(params)))
        if path == "/works" and "search" in params:
            self.cost_usd += 0.001
            flt = params.get("filter", "")
            works = WORKS if "primary_location.source.id" not in flt else WORKS[:2]
            return {"results": works, "meta": {"count": len(works)}}
        if path == "/works" and params.get("filter", "").startswith("cites:"):
            sid = params["filter"].split(":")[1]
            return {"results": [{"id": w["id"]} for w in CITING
                                if any(r.endswith("/" + sid) for r in w["referenced_works"])]}
        if path == "/works" and params.get("filter", "").startswith("ids.openalex:"):
            ids = params["filter"].split(":")[1].split("|")
            return {"results": [w for w in CITING + WORKS if w["id"].split("/")[-1] in ids]}
        if path.startswith("/works/"):
            wid = path.split("/")[-1]
            w = next((w for w in WORKS if w["id"].endswith(wid)), None)
            return dict(w, referenced_works=["https://openalex.org/W21"]) if w else None
        if path == "/sources":
            return {"results": [], "meta": {"count": 0}}
        return {"results": []}


class FakeAsk:
    def __init__(self):
        self.calls = []

    def __call__(self, prompt, schema):
        self.calls.append(schema.__name__)
        if schema is sa.IdeaPlan:
            return sa.IdeaPlan(title="Algorithm aversion", phenomenon="People avoid algorithms.",
                               concepts=["algorithm aversion", "algorithm appreciation"],
                               queries=['"algorithm aversion"', '"algorithm appreciation"'])
        if schema is sa.Drafts:
            import re
            ids = re.findall(r"\[(W\d+)\]", prompt)
            return sa.Drafts(items=[sa.DraftItem(id=i, motivation="People avoid algorithms.")
                                    for i in ids] + [sa.DraftItem(id="W999", motivation="x")])
        if schema is framing.Known:
            return framing.Known(sentences=["People avoid algorithms (Smith, 2016).", "Second.", "Third."])
        raise AssertionError(schema)


# ------------------------------------------------------------------ 1. tiers
def test_tier_signals_highest_wins(tmp_db):
    src = {"id": "S1", "display_name": "MIS Quarterly", "listed_in": ["abdc-a-star", "norway-2", "cwts-core"],
           "is_core": True}
    r = jt.tier_of(src)
    assert r["tier"] == 1 and r["signals"][:3] == ["FT50", "UTD24", "AIS-11"] and "ABDC A*" in r["signals"]
    assert jt.tier_of({"id": "S2", "display_name": "X", "listed_in": ["norway-2"]})["tier"] == 2
    assert jt.tier_of({"id": "S3", "display_name": "X", "listed_in": ["norway-1"]})["tier"] == 3
    est = jt.tier_of({"id": "S4", "display_name": "X", "is_core": True, "q_est": "Q1"})
    assert est["tier"] == 3 and "Q1 (est.)" in est["signals"]
    assert jt.tier_of({"id": "S5", "display_name": "Nobody Journal"}) == {"tier": 0, "badge": "", "signals": []}
    # official SJR file wins over the estimate badge order (same tier, both listed)
    user = {("1234-5678", "sjr"): "Q1"}
    r = jt.tier_of({"id": "S6", "display_name": "X", "issn": ["12345678"], "q_est": "Q2", "is_core": True}, user)
    assert r["tier"] == 2 and r["badge"] == "SJR Q1" and "Q2 (est.)" not in r["signals"]
    assert jt.passes(1, 2) and jt.passes(2, 2) and not jt.passes(3, 2) and not jt.passes(0, 3) and jt.passes(0, 0)


SCIMAGO = ("Rank;Sourceid;Title;Type;Issn;SJR;SJR Best Quartile;H index;Total Docs. (2024)\n"
           "1;1;MIS Quarterly;journal;\"02767783, 21629730\";5,1;Q1;300;100\n"
           "2;2;Some Journal;journal;12345678;0,4;Q2;20;40\n"
           "3;3;Odd Journal;journal;-;0,1;-;2;5\n")


def test_scimago_file_check_save_remove(tmp_db):
    info = jt.check_scimago_csv(SCIMAGO)
    assert info["ok"] and info["year"] == 2024 and info["n_journals"] == 3
    assert not jt.check_scimago_csv("a,b\n1,2\n")["ok"]
    assert jt.save_sjr_file("scimagojr 2024.csv", SCIMAGO.encode())["ok"]
    st = jt.sjr_status()
    assert st["year"] == 2024 and st["n"] == 3     # 3 ISSNs (MISQ has two)
    assert jt.user_lists_for(["2162-9730"]) == {("2162-9730", "sjr"): "Q1"}
    assert jt.is_outdated(2020) and not jt.is_outdated(2025)
    jt.remove_sjr_file()
    assert jt.sjr_status() is None and jt.user_list_counts() == {}


def test_basket_file_is_committed_and_matches():
    ids = jt.basket_ids()
    assert len(ids) >= 55
    assert ids.get("S57293258") and "FT50" in ids["S57293258"]   # MIS Quarterly


# ------------------------------------------------------------------ 2. search
def test_search_rank_badges_filter(tmp_db, monkeypatch):
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    out = ss.search("k", ['"algorithm aversion"', '"algorithm appreciation"'], 2015, 2026, client=FakeClient(),
                    abstracts=False, use_cache=True)   # no Crossref call in tests
    rows = out["rows"]
    assert out["counts"]["unique"] == 5 and out["counts"]["returned"] == 12   # 2 queries x 5 + basket 2
    assert rows[0]["tier_tier"] == 1 and rows[0]["score"] >= rows[-1]["score"]
    by_title = {r["title"]: r for r in rows}
    assert "review" in by_title["A systematic review of algorithm aversion"]["badges"]
    assert "seminal" in by_title["Algorithm aversion in forecasting"]["badges"]
    assert "no_abstract" in by_title["Algorithm appreciation in tourism"]["badges"]
    assert by_title["Algorithm appreciation in tourism"]["tier_tier"] == 0
    assert len(ss.filter_tier(rows, 2)) == 3 and len(ss.filter_tier(rows, 0)) == 5
    # offline: the cached result comes back
    from core import openalex as oa

    class Down(FakeClient):
        def get(self, path, params=None):
            raise oa.OpenAlexError("network", "down")
    again = ss.search("k", ['"algorithm appreciation"', '"algorithm aversion"'], 2015, 2026, client=Down())
    assert again["from_cache"] and len(again["rows"]) == 5


def test_snowball_overlap_counts(tmp_db):
    rows = ss.snowball(FakeClient(), ["W1", "W2"])
    by = {r["openalex_id"]: r for r in rows}
    assert by["W20"]["cites_picks"] == 2          # cites both picks
    assert by["W21"]["cited_by_picks"] == 2       # referenced by both picks


# ------------------------------------------------------------------ 3. the graph
def _graph(ask=None, client=None):
    return sa.build_graph("k", ask, client=client or FakeClient(), checkpointer=sa.open_checkpointer(),
                          abstract_fetch=lambda doi: "")


def test_scout_graph_review_snowball_persist(tmp_db, monkeypatch):
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    ask = FakeAsk()
    g = _graph(ask)
    run = sa.new_run("algorithm aversion", 2015, 2026, 2)
    log = []
    st = sa.start(g, run, on_node=lambda n, u: log.append(n))
    assert log == ["intake"] and st["__pending__"]["kind"] == "keywords"
    st = sa.resume_keywords(g, run["thread_id"], st["__pending__"]["options"], on_node=lambda n, u: log.append(n))
    assert log == ["intake", "confirm_keywords", "coordinator", "search_openalex", "coordinator",
                   "trend_finder", "coordinator", "score_and_draft", "coordinator"]
    assert st["__pending__"]["round"] == 1 and len(st["shown"]) == 3          # Tier 2+ only
    assert all(r.get("motivation") == "People avoid algorithms." and "rq" not in r
               for r in st["shown"] if r.get("abstract"))
    assert ask.calls == ["IdeaPlan", "Drafts"]
    st = sa.resume(g, run["thread_id"], {"W1": {"curiosity": "why do experts avoid?"}, "W2": {}}, snowball=True)
    assert st["__pending__"]["round"] == 2
    assert {r["openalex_id"] for r in st["shown"]} == {"W20", "W21"}
    assert ask.calls == ["IdeaPlan", "Drafts", "Drafts"]                     # the review node never asks
    st = sa.resume(g, run["thread_id"], {"W21": {}})
    assert st["__next__"] == []
    items = {i["item_id"]: i for i in store.list_shortlist()}
    assert set(items) == {"W1", "W2", "W21"} and items["W1"]["curiosity"] == "why do experts avoid?"
    r = store.get_run(run["run_id"])
    assert r["status"] == "done" and r["n_kept"] == 2 and r["n_snow_kept"] == 1 and r["n_unique"] == 5
    assert r["queries"][0] == '"algorithm aversion"'
    log = store.screening_log()
    assert log["n_kept"] == 2 and log["n_snow_kept"] == 1 and log["n_shortlist"] == 3


def test_scout_graph_without_llm_and_restart(tmp_db, monkeypatch):
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    g = _graph(None)
    run = sa.new_run("algorithm aversion", None, None, 0)
    st = sa.start(g, run)
    assert st["__pending__"]["options"] == ["algorithm aversion"]
    assert "shown" not in st
    assert any(e["code"] == "sc_intake_fallback" for e in st["log"])
    # a new graph object (app restart) resumes the same thread from the checkpoint file
    g2 = _graph(None)
    assert sa.snapshot(g2, run["thread_id"])["__pending__"]["kind"] == "keywords"
    st = sa.resume_keywords(g2, run["thread_id"], ["algorithm aversion"])
    assert st["__pending__"]["round"] == 1 and len(st["shown"]) == 5
    assert [r["thread_id"] for r in sa.pending_runs()] == [run["thread_id"]]
    st = sa.resume(g2, run["thread_id"], {})
    assert st["__next__"] == [] and store.list_shortlist() == []


# ------------------------------------------------------------------ 4. reader
def _paper(n=30):
    pages = {i: f"Body text of page {i}. " * 20 for i in range(1, n + 1)}
    pages[2] = "Introduction. We ask why people avoid algorithmic advice in high stakes decisions. " * 3
    pages[14] = "Results. H1 is supported (p < 0.01). H2 is not supported. Hypothesis 3 was supported."
    pages[25] = "Limitations. Our sample consists of students only, which limits generalizability.\nReferences\nA. B."
    for i in range(26, n + 1):
        pages[i] = "Smith, J. (2020). A reference. Journal of Things, 1, 2-3."
    return pages


def test_page_selection_rules():
    short = {i: "text" for i in range(1, 9)}
    assert reader.select_pages(short) == ([1, 2, 3, 4, 5, 6, 7, 8], "all_body")
    pages = _paper()
    chosen, rule = reader.select_pages(pages)
    assert rule == "edges_cues" and 14 in chosen and {1, 2, 3}.issubset(chosen)
    assert max(chosen) == 25 and 26 not in chosen                 # references dropped
    toc = [(1, "Introduction", 1), (1, "Theory and hypotheses", 8), (1, "Results", 14), (1, "Discussion", 20)]
    chosen, rule = reader.select_pages(pages, toc)
    assert rule == "edges_toc" and len(chosen) <= 3 + 3 + reader.MIDDLE_MAX


def test_reader_quote_checks():
    pages = _paper()

    def ask(prompt, schema):
        assert "=== PDF page 14 ===" in prompt
        return reader.ReaderOut(
            motivation=reader.Cited(text="Avoidance of advice", page=2,
                                    quote="We ask why people avoid algorithmic advice in high stakes decisions."),
            rq=reader.Cited(text="Why do people avoid advice?", page=3,
                            quote="We ask why people avoid algorithmic advice in high stakes decisions."),
            method="survey", hypotheses=[reader.Hypothesis(label="H1", statement="X raises Y", result="supported",
                                                           page=14, quote="H1 is supported (p < 0.01).")],
            limitations=[reader.Cited(text="Students only", page=25, quote="This sentence was never in the paper at all.")])
    out = reader.read_paper(pages, "T", ask)
    by = {f["field"]: f for f in out["fields"]}
    assert by["motivation"]["verify"] == "verified"
    assert by["rq"]["verify"] == "page_fixed" and by["rq"]["page"] == 2
    assert by["limitation"]["verify"] == "paraphrased"
    assert by["hypothesis"]["result"] == "supported" and by["method"]["text"] == "survey"


# ------------------------------------------------------------------ 5. framing
def _fill_shortlist():
    rows = [dict(ss.to_row(WORKS[0]), origin="search", tier_tier=1, tier_signals=["FT50"], badges=[], score=90,
                 motivation="M draft", rq="RQ draft?"),
            dict(ss.to_row(WORKS[2]), origin="search", tier_tier=2, tier_signals=["ABDC A"], badges=[], score=70)]
    store.start_run("R1", "t1", "algorithm aversion", 2015, 2026, 2)
    store.update_run("R1", status="done", n_returned=10, n_unique=8, n_after_tier=5, n_shown=5, n_kept=2)
    store.save_kept("R1", rows, {"W1": {"curiosity": "experts?"}, "W3": {}})
    store.save_reader("W1", [
        {"field": "rq", "text": "Why avoid?", "page": 2, "quote": "q1", "verify": "verified"},
        {"field": "hypothesis", "text": "X->Y", "label": "H1", "result": "supported", "page": 4, "quote": "q",
         "verify": "verified"},
        {"field": "limitation", "text": "Students only", "page": 9, "quote": "Our sample is students only.",
         "verify": "verified"},
        {"field": "future", "text": "Field data", "page": 9, "quote": "Future work should use field data.",
         "verify": "paraphrased"}])
    store.set_item("W1", read_at="2026-12-04T10:00:00", starred=1)


def test_framing_table_leads_cards_exports(tmp_db):
    _fill_shortlist()
    rows = framing.table_rows()
    assert rows[0]["citation"] == "Smith & Lee (2016)" and rows[0]["rq"] == "Why avoid?" and rows[0]["rq_from"] == "pdf"
    assert rows[0]["hypotheses"] == "H1 ✓" and rows[1]["rq_from"] == ""
    leads = framing.gap_leads()
    assert [g["field"] for g in leads] == ["future", "limitation"]
    qs = framing.resolve_quotes([g["ref"] for g in leads])
    assert framing.weak_gap(qs) and not framing.weak_gap(qs[:1])
    known = framing.draft_known(qs, FakeAsk())
    assert known.count("(") == 1 and "Third" not in known                       # at most 2 sentences
    cid = store.save_card({"title": "Students", "quotes": [g["ref"] for g in leads], "known": known,
                           "rq_scope": "my RQ", "contribution": "my contribution"})
    assert store.list_cards()[0]["card_id"] == cid
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(framing.to_xlsx()))
    assert wb.sheetnames == ["Lit review", "Gap leads", "Gap framing", "Screening log", "Search runs"]
    assert wb["Lit review"]["A2"].value == "Smith & Lee (2016)"
    bib = framing.to_bib()
    assert bib.count("@article") == 2 and "10.1234/x1" in bib
    html = framing.advisor_packet(topic="algorithm aversion")
    assert "my contribution" in html and "p.9" in html and "All quotes come from one paper" in html
    assert framing.apa7(store.get_item("W1")).startswith("Smith, A., & Lee, B. (2016). Algorithm aversion")


# ------------------------------------------------------------------ 6. AppTest
def _app():
    from streamlit.testing.v1 import AppTest
    return AppTest.from_file(str(ROOT / "APP_v2.py"), default_timeout=60)


def _goto(at, url_path):
    from streamlit.util import calc_hash
    at._page_hash = calc_hash(url_path)
    return at.run()


def _confirm_search(at, custom_query=None):
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_values"]["__pending__"]["kind"] == "keywords"
    if custom_query is not None:
        thread = at.session_state["sc_thread"]
        at.text_area(key=f"sc_query_final_{thread}").set_value(custom_query)
    at.button(key="sc_kw_confirm").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_values"]["__pending__"]["kind"] == "review"


def _all_text(at):
    parts = []
    for kind in ("markdown", "caption", "title", "subheader", "info", "warning", "success", "error"):
        parts += [str(getattr(e, "value", "")) for e in getattr(at, kind)]
    return "\n".join(parts)


@pytest.mark.parametrize("lang", LANG_NAMES)
def test_screens_render_empty_and_filled(tmp_db, lang):
    for filled in (False, True):
        if filled:
            _fill_shortlist()
        for page in ("scout", "reader", "litreview", "settings"):
            at = _app()
            at.session_state["v2_lang"] = lang
            _goto(at, page)
            assert not at.exception, (page, filled, [e.value for e in at.exception])
            assert MARK not in _all_text(at), (page, filled)


@pytest.fixture
def scout_review(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: _graph(FakeAsk()))
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "scout-idea")
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    _confirm_search(at)
    assert not at.exception, [e.value for e in at.exception]
    return at

def test_scout_results_hint(scout_review):
    assert "Click a paper title to read it and choose Keep, then Save" in _all_text(scout_review)


def test_scout_search_handoff_names_leo(scout_review):
    html = " ".join(str(e.proto) for e in scout_review.get("html"))
    assert "Leo, search papers with these " in html
    assert "MiMi, search for papers" not in html


@pytest.fixture
def scout_kept(scout_review):
    at = scout_review
    thread = at.session_state["sc_thread"]
    assert at.button(key=f"sc_save_{thread}_1").proto.type == "secondary"
    # FB-109 (05/12): a click on a row opens a popup with Keep and Close; Keep closes it and greys the row
    first = at.session_state["sc_values"]["shown"][0]["openalex_id"]
    assert not at.button(key=f"sc_open_{first}").disabled
    at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": first}   # what a click on row 1 sets
    at.run()
    assert not any(b.key == "sc_pop_keep" for b in at.button)                # waits while the chat is open
    at.session_state["sc_chat"] = None                                       # the user closed the chat
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="sc_pop_keep").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state[f"sc_kept_{thread}_1"] == {first: True}
    assert "sc_pop" not in at.session_state or not at.session_state["sc_pop"]   # the popup closed
    assert not at.dataframe                                                     # UX-3: wrapping st.columns table
    assert at.button(key=f"sc_open_{first}").label.startswith("✓ ")             # kept row marked
    return at, thread, first


def test_scout_save_is_primary_with_kept_paper(scout_kept):
    at, thread, _ = scout_kept
    save = at.button(key=f"sc_save_{thread}_1")
    assert not save.disabled
    assert save.proto.type == "primary"


def test_scout_screen_review_and_save(scout_kept):
    at, thread, first = scout_kept
    at.button(key=f"sc_save_{thread}_1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    items = store.list_shortlist()
    assert [i["item_id"] for i in items] == [first]
    library = at.button(key="sc_go_library_after_save")
    assert library.label == "Sort & add PDFs in Library"
    assert library.proto.type == "primary"
    library.click().run()
    assert not at.exception
    assert at.session_state["ls_scope"] == "inbox"
    assert at.button(key=f"ls_title_{first}").label == items[0]["title"]


def test_reader_drawer_adds_verified_field(tmp_db, monkeypatch):
    import pymupdf
    from core import library_storage as library, reader_matrix_store as mstore
    _fill_shortlist()
    proj = library.create_project("Algorithm Study", base_dir=tmp_db / "projects")
    library.assign_papers_to_project(["W1"], proj["id"], base_dir=tmp_db / "projects")
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Our results hold only for students in one country.")
    papers = tmp_db / "papers"
    papers.mkdir()
    pdf.save(str(papers / "Smith_2016.pdf"))
    from ui.v2 import components, page_reader
    monkeypatch.setattr(components, "PAPERS_DIR", papers)
    monkeypatch.setattr(page_reader, "PAPERS_DIR", papers)
    from core.ingest import ingest_pdf
    ingest_pdf(str(papers / "Smith_2016.pdf"), "Smith_2016")
    store.set_item("W1", citekey="Smith_2016")
    tid = mstore.create_matrix_table(proj["id"], "Table 1", [{"name": "Limitations"}])
    col_id = mstore.get_matrix_table(tid)["columns"][0]["id"]
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    at.text_area(key=f"rm_qf_txt_{tid}_{col_id}_W1").set_value("Our results hold only for students in one country.")
    at.button(key=f"rm_qf_save_{tid}_{col_id}_W1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    grid = mstore.get_matrix_grid(tid, proj["id"], papers_dir=papers)
    cell = grid["rows"][0]["cells"][col_id]
    assert "Our results hold only for students" in cell["content"] and cell["page_refs"] == [1]
    assert len(at.get("bidi_component")) == 1
    assert not at.exception, [e.value for e in at.exception]


def test_litreview_card_with_weak_warning(tmp_db):
    _fill_shortlist()
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    for box in at.checkbox:
        if box.key and box.key.startswith("gl_sel_"):
            box.check()
    at.run()
    at.button(key="lr_new_card").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(store.list_cards()) == 1
    assert V2_TEXT[EN]["lr_weak_gap"].lstrip("⚠ ") in _all_text(at)
    # "Use this draft" fills the What-is-known box (browser walk 04/12: it raised an error before)
    cid = store.list_cards()[0]["card_id"]
    at.session_state[f"lr_known_draft_{cid}"] = "Prior studies show X."
    at.run()
    at.button(key=f"lr_ud_{cid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.text_area(key=f"lr_known_{cid}").value == "Prior studies show X."
