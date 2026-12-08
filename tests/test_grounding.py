"""Tests for the stable Key Paper Reader (04/12 stability review): sentence-ID grounding, rapidfuzz quote
repair, the strict JSON request to OpenRouter, the SQLite read cache with Re-extract, title dedupe and the
free-model benchmark helpers. No network: the OpenRouter model list and the chat call are fakes.

Run from the project root:  python -m pytest tests/test_grounding.py -q
"""

import json
import sys
from pathlib import Path

import pytest

from test_scout import EN, _app, _fill_shortlist, _goto, tmp_db  # noqa: F401

import core.db as db
from core import grounding, llm, reader, scout_search as ss
from core import scout_store as store

ROOT = Path(__file__).resolve().parent.parent

PAGES = {
    1: "Algorithm aversion: why people avoid AI advice.\nAbstract. People often prefer human advice over\n"
       "superior algorithmic advice (Dietvorst et al. 2015). We ask why people resist even accurate algorithms.",
    2: "We ran an online experiment with 452 participants. Fig. 2. shows the design. H1 is supported (p < .01) "
       "because trust rises after learning. H2 is not supported in our sample.",
    3: "Our sample consists of students from one country only. Future research should test field settings "
       "with experienced forecasters.",
}


# ------------------------------------------------------------------ sentences and ids
def test_split_keeps_abbreviations_and_numbers_pages():
    sents = grounding.split_sentences(PAGES[1])
    assert any("Dietvorst et al. 2015" in s for s in sents)          # "et al." does not end a sentence
    smap = grounding.sentence_map(PAGES)
    assert smap["P1-S1"][0] == 1 and all(k.startswith("P") for k in smap)
    text = grounding.number_pages(smap, 10000)
    assert "=== PDF page 2 ===" in text and "[P3-S1] Our sample consists of students" in text
    assert grounding.norm_id("p3 - s1") is None and grounding.norm_id("[P3-S1]") == "P3-S1"


def test_resolve_ids_exact_text_one_page():
    smap = grounding.sentence_map(PAGES)
    sid = next(k for k, (_p, s) in smap.items() if s.startswith("Our sample"))
    other = next(k for k, (p, _s) in smap.items() if p == 1)
    page, text, valid = grounding.resolve_ids([sid, other, "P99-S1", "nonsense"], smap)
    assert page == 3 and valid == [sid] and text == "Our sample consists of students from one country only."
    assert grounding.resolve_ids(["P99-S9"], smap) == (None, "", [])


def test_repair_quote_thresholds():
    smap = grounding.sentence_map(PAGES)
    status, page, text, score = grounding.repair_quote("Our sample consists of students from one country.", smap)
    assert status == "repaired" and page == 3 and text.endswith("one country only.") and score >= 90
    status, _p, _t, score = grounding.repair_quote("The sample consisted of students in just one nation.", smap)
    assert status in ("likely", "paraphrased") and score < 90
    status, page, _t, _s = grounding.repair_quote("Quantum chromodynamics predicts gluon confinement at scale.", smap)
    assert status == "paraphrased" and page is None


# ------------------------------------------------------------------ grounded read
def _grounded_answer(smap):
    find = lambda start: next(k for k, (_p, s) in smap.items() if s.startswith(start))   # noqa: E731
    return reader.ReaderGrounded(
        motivation=reader.Ground(text="People avoid algorithmic advice", ids=[find("People often")]),
        rq=reader.Ground(text="Why do people resist accurate algorithms?", ids=f"[{find('We ask')}]"),
        method="online experiment, N = 452",
        hypotheses=[reader.GroundHyp(label="H1", statement="Learning raises trust", x="learning", y="trust",
                                     result="supported", ids=[find("H1 is supported")]),
                    reader.GroundHyp(label="H2", statement="X raises Y", result="not_supported", ids=["P7-S1"])],
        limitations=[reader.Ground(text="Students only", ids=[], quote="Our sample consists of students from one country")],
        future_research=[reader.Ground(text="Field settings", ids=[find("Future research")])])


def test_read_paper_grounded_is_exact_and_stable():
    seen = []

    def ask(prompt, schema):
        seen.append(prompt)
        assert schema is reader.ReaderGrounded and "[P2-S1]" in prompt and "Do NOT copy sentences" in prompt
        return _grounded_answer(grounding.sentence_map(PAGES))
    ask.last = ("OpenRouter", "fake/model:free")
    first = reader.read_paper(PAGES, "T", ask)
    second = reader.read_paper(PAGES, "T", ask)
    assert first == second and first["model"] == "fake/model:free"          # same answer -> same fields
    by = {}
    for f in first["fields"]:
        by.setdefault(f["field"], []).append(f)
    assert by["rq"][0]["quote"] == "We ask why people resist even accurate algorithms." and by["rq"][0]["page"] == 1
    assert by["rq"][0]["verify"] == "verified"
    h1, h2 = by["hypothesis"]
    assert h1["verify"] == "verified" and h1["page"] == 2 and (h1["x"], h1["y"]) == ("learning", "trust")
    assert h2["verify"] == "paraphrased" and h2["quote"] == ""                # an id that does not exist
    assert by["limitation"][0]["verify"] == "repaired" and by["limitation"][0]["page"] == 3
    for f in first["fields"]:                                                  # every quote is PDF text
        if f["verify"] in ("verified", "repaired"):
            assert f["quote"] in grounding.flatten(PAGES[f["page"]])


def test_saved_fields_keep_xy_and_model(tmp_db):
    _fill_shortlist()

    def ask(prompt, schema):
        return _grounded_answer(grounding.sentence_map(PAGES))
    ask.last = ("OpenRouter", "fake/model:free")
    out = reader.read_paper(PAGES, "T", ask)
    store.save_reader("W3", out["fields"], out["model"])
    rows = store.reader_fields("W3", ["hypothesis"])
    assert rows[0]["x"] == "learning" and rows[0]["model_id"] == "fake/model:free"


# ------------------------------------------------------------------ strict request
MODELS = [{"id": "a/strict:free", "supported_parameters": ["structured_outputs", "response_format", "reasoning"],
           "reasoning": {"mandatory": False, "supported_efforts": ["high", "low", "none"]}},
          {"id": "b/thinker:free", "supported_parameters": ["response_format", "reasoning"],
           "reasoning": {"mandatory": True}},
          {"id": "c/plain:free", "supported_parameters": ["temperature"]}]


@pytest.fixture
def fake_models(monkeypatch):
    monkeypatch.setattr(llm, "_get_models", lambda: MODELS)
    monkeypatch.setitem(llm._CAPS, "t", 0.0)


def test_strict_schema_and_bodies(fake_models):
    sch = llm.strict_schema(reader.ReaderGrounded)
    text = json.dumps(sch)
    assert "$ref" not in text and "$defs" not in text and '"default"' not in text
    assert sch["additionalProperties"] is False and set(sch["required"]) == set(sch["properties"])
    hyp = sch["properties"]["hypotheses"]["items"]
    assert hyp["additionalProperties"] is False and "ids" in hyp["required"]
    a = llm.grounded_body("a/strict:free", "p", reader.ReaderGrounded, 9000)
    assert a["response_format"]["type"] == "json_schema" and a["provider"] == {"require_parameters": True}
    assert a["reasoning"] == {"effort": "none"} and a["temperature"] == 0.0 and a["max_tokens"] == 9000
    b = llm.grounded_body("b/thinker:free", "p", reader.ReaderGrounded, 9000)
    assert b["response_format"] == {"type": "json_object"} and "reasoning" not in b and "provider" not in b
    c = llm.grounded_body("c/plain:free", "p", reader.ReaderGrounded, 9000)
    assert "response_format" not in c


class Resp:
    def __init__(self, status, data=None, text=""):
        self.status_code, self._data, self.text, self.headers = status, data, text or json.dumps(data), {}

    def json(self):
        return self._data


def test_grounded_call_retries_then_next_model(fake_models, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    good = json.dumps({"motivation": {"text": "m", "ids": ["P1-S1"], "quote": ""}})
    answers = [Resp(200, {"model": "a/strict:free", "choices": [{"message": {"content": ""}}]}),
               Resp(200, {"model": "a/strict:free", "choices": [{"message": {"content": "not json"}}]}),
               Resp(200, {"model": "c/plain:free", "choices": [{"message": {"content": good}}]})]
    sent = []

    def post(url, body, key):
        sent.append(body)
        return answers[len(sent) - 1]
    monkeypatch.setattr(llm, "_post", post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    ans, prov, model = llm.ask_json("q", reader.ReaderGrounded, ["b/thinker:free", "a/strict:free", "c/plain:free"],
                                    [], grounded=True)
    # the always-thinking model goes last; 1 retry on the same model, then the next one
    assert [b["model"] for b in sent] == ["a/strict:free", "a/strict:free", "c/plain:free"]
    assert (prov, model) == ("OpenRouter", "c/plain:free") and ans.motivation.ids == ["P1-S1"]
    assert all("models" not in b for b in sent)                                # one pinned model per request


# ------------------------------------------------------------------ cache + zero auto AI on Reader open
def test_reader_cache_and_reextract(tmp_db, monkeypatch):
    import pymupdf

    from core import library_storage as library
    from core.ingest import ingest_pdf
    from ui.v2 import components, page_reader
    _fill_shortlist()
    store.set_item("W1", read_at=None)
    proj = library.create_project("Grounding Project", base_dir=tmp_db / "projects")
    library.assign_papers_to_project(["W1"], proj["id"], base_dir=tmp_db / "projects")
    papers = tmp_db / "papers"
    papers.mkdir()
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "We ask why people resist even accurate algorithms.")
    pdf.save(str(papers / "Paper_W1.pdf"))
    ingest_pdf(str(papers / "Paper_W1.pdf"), "Paper_W1")
    db.save_paper_meta("Paper_W1", "Smith", 2016, "T", "", "sha-abc", "test", "", "")
    store.set_item("W1", citekey="Paper_W1")
    monkeypatch.setattr(components, "PAPERS_DIR", papers)
    monkeypatch.setattr(page_reader, "PAPERS_DIR", papers)
    calls = []

    def fake_read(*args, **kwargs):
        calls.append(1)
        return {"fields": [{"field": "rq", "text": "Why?", "page": 1, "quote": "We ask why.", "verify": "verified",
                            "verified_page": 1}], "pages_sent": [1], "model": "fake/model:free"}
    monkeypatch.setattr(page_reader.reader, "read_paper", fake_read)
    monkeypatch.setattr(page_reader, "_ask", lambda on_status=None, grounded=False: (lambda p, s: None))
    # Package C1: opening Screen 3 must trigger 0 automatic AI calls
    at = _app()
    at.session_state["v2_lang"] = EN
    at.session_state["rd_current"] = "W1"
    _goto(at, "reader")
    assert not at.exception, [e.value for e in at.exception]
    assert calls == []
    # Direct store cache put/get remains intact for Package C3
    store.cache_put("sha-abc", reader.READER_PROMPT_VERSION, "fake/model:free",
                    [{"field": "rq", "text": "Why?", "page": 1, "quote": "We ask why.", "verify": "verified"}], [1])
    assert store.cache_get("sha-abc", reader.READER_PROMPT_VERSION)["model_id"] == "fake/model:free"


# ------------------------------------------------------------------ title dedupe
def test_title_dedupe():
    rows = [{"openalex_id": "W1", "doi": "", "title": "Algorithm Aversion: People Erroneously Avoid Algorithms",
             "year": 2015, "cited_by_count": 3, "relevance": 0.2},
            {"openalex_id": "W2", "doi": "10.1/x", "title": "Algorithm aversion: people erroneously avoid algorithms.",
             "year": 2015, "cited_by_count": 900, "relevance": 0.5},
            {"openalex_id": "W3", "doi": "10.1/y", "title": "Algorithm appreciation", "year": 2019}]
    out = ss.dedupe_titles(rows)
    assert [r["openalex_id"] for r in out] == ["W2", "W3"]


# ------------------------------------------------------------------ benchmark helpers
def test_eval_models_helpers(fake_models, monkeypatch):
    sys.path.insert(0, str(ROOT / "eval"))
    import eval_models as em
    monkeypatch.setattr(llm, "_get_models", lambda: MODELS + [
        {"id": "paid/model", "pricing": {"prompt": "0.1", "completion": "0.1"}, "context_length": 200000},
        {"id": "small/model:free", "pricing": {"prompt": "0", "completion": "0"}, "context_length": 8000}])
    for m in MODELS:
        m.update(pricing={"prompt": "0", "completion": "0"}, context_length=200000)
    ids = em.live_free_models()
    assert ids[-1] == "b/thinker:free" and "paid/model" not in ids and "small/model:free" not in ids
    s = em.score([{"field": "rq", "text": "x", "ids": ["P1-S1"], "verify": "verified"},
                  {"field": "limitation", "text": "y", "ids": [], "verify": "paraphrased"},
                  {"field": "method", "text": "survey"}])
    assert s == {"fields": 3, "id_rate": 0.5, "on_page_rate": 0.5, "completeness": 3}
    rank = em.ranked([{"model": "m1", "ok": 1, "id_rate": 1, "on_page_rate": 1, "completeness": 6, "seconds": 30,
                       "rate_limited": 0},
                      {"model": "m2", "ok": 0, "id_rate": 0, "on_page_rate": 0, "completeness": 0, "seconds": 5,
                       "rate_limited": 1}])
    assert [r["model"] for r in rank] == ["m1", "m2"]
