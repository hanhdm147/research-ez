"""Tests for core/discovery.py and eval/discovery_recall.py. No real API call: OpenAlex and the
PDF hosts are faked with a FakeSession; files go to a temporary folder.

Run from the project root:
    python -m pytest tests/test_discovery.py -q
"""

import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
import requests  # noqa: E402

from core import discovery as dsc  # noqa: E402
from core import openalex as oa  # noqa: E402
from eval import discovery_recall as dr  # noqa: E402

GOOD_PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\nxref\n0 1\ntrailer<<>>\nstartxref\n12\n%%EOF\n"


class FakeResponse:
    def __init__(self, status=200, data=None, content=b"", text=""):
        self.status_code = status
        self._data = data
        self.content = content
        self.text = text or (json.dumps(data) if data is not None else "")

    def json(self):
        return self._data


class FakeSession:
    """handler(url, params) -> FakeResponse; every call is recorded as (url, params)."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def get(self, url, params=None, timeout=None, headers=None, allow_redirects=True):
        self.calls.append((url, dict(params or {})))
        return self.handler(url, dict(params or {}))


def work(n, year=2020, cites=10, title=None, pdf=False, content=False, refs=None, rel=None, abstract=None):
    w = {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/p{n}",
         "title": title or f"Paper {n}", "publication_year": year, "cited_by_count": cites, "type": "article",
         "primary_location": {"source": {"display_name": "Journal"}},
         "best_oa_location": {"pdf_url": f"https://repo.example/{n}.pdf"} if pdf else None,
         "open_access": {"is_oa": pdf, "oa_url": f"https://repo.example/{n}" if pdf else None},
         "has_content": {"pdf": content, "grobid_xml": False}, "abstract_inverted_index": None}
    if abstract:
        w["abstract_inverted_index"] = {wd: [i] for i, wd in enumerate(abstract.split())}
    if refs is not None:
        w["referenced_works"] = [f"https://openalex.org/W{r}" for r in refs]
    if rel is not None:
        w["relevance_score"] = rel
    return w


def client_for(handler):
    s = FakeSession(handler)
    return oa.Client("test-key", session=s, sleep=lambda _x: None), s


def page(results, count=None):
    return FakeResponse(data={"meta": {"count": len(results) if count is None else count}, "results": results})


# ------------------------------------------------------------------ queries and filters
def test_build_query_groups_synonyms_and_quotes_phrases():
    q = dsc.build_query([["algorithm aversion", "algorithm appreciation"], ["trust"], [" ", ""]])
    assert q == '("algorithm aversion" OR "algorithm appreciation") AND trust'
    assert dsc.build_query([['human-AI "collab"']]) == '"human-AI collab"'
    assert dsc.build_query([]) == ""


def test_parse_concepts_one_line_per_concept():
    assert dsc.parse_concepts("algorithm aversion; algorithm appreciation\n\ntrust, reliance") == [
        ["algorithm aversion", "algorithm appreciation"], ["trust", "reliance"]]


def test_build_filter():
    assert dsc.build_filter() == ""
    f = dsc.build_filter(2015, 2024, oa_only=True, pdf_only=True, work_types=["article", "review"])
    assert f == "publication_year:>2014,publication_year:<2025,is_oa:true,has_content.pdf:true,type:article|review"


# ------------------------------------------------------------------ keyword search
def test_search_keywords_pages_and_sends_params():
    def handler(url, p):
        start = (p["page"] - 1) * p["per_page"]
        n = min(p["per_page"], 150 - start)
        return page([work(start + i + 1, rel=10.0 - i / 100) for i in range(max(n, 0))], count=150)

    client, s = client_for(handler)
    events = []
    rows, total = dsc.search_keywords(client, '"algorithm aversion"', year_from=2015, oa_only=True, limit=500,
                                      on_status=lambda c, p: events.append(c))
    assert total == 150 and len(rows) == 150 and len(s.calls) == 2
    p = s.calls[0][1]
    assert p["search"] == '"algorithm aversion"' and "search.semantic" not in p
    assert p["filter"] == "publication_year:>2014,is_oa:true"
    assert "has_content" in p["select"] and "relevance_score" in p["select"] and p["api_key"] == "test-key"
    assert rows[0]["sources"] == ["keyword"] and rows[0]["search_relevance"] == 10.0
    assert events == ["dsc_search_page", "dsc_search_page"]


def test_semantic_search_one_call_capped_at_50():
    client, s = client_for(lambda url, p: page([work(i) for i in range(1, 51)], count=50))
    rows, _ = dsc.search_keywords(client, "x" * 5000, semantic=True, limit=300)
    assert len(rows) == 50 and len(s.calls) == 1
    p = s.calls[0][1]
    assert "search" not in p and len(p["search.semantic"]) == dsc.SEMANTIC_MAX_CHARS
    assert p["per_page"] == 50


def test_empty_query_is_an_error_code():
    client, _ = client_for(lambda url, p: page([]))
    with pytest.raises(oa.OpenAlexError) as e:
        dsc.search_keywords(client, "  ")
    assert e.value.code == "empty_query"


# ------------------------------------------------------------------ seeds
def seed_world():
    """Seed W1 cites W10, W11, W12; seed W2 cites W11, W12, W13. W12 is cited by W20, W1 by W20 too.
    Seed W2 is only known by its title."""
    works = {1: work(1, title="Algorithm aversion people avoid algorithms", refs=[10, 11, 12]),
             2: work(2, title="Algorithm appreciation people prefer algorithms", refs=[11, 12, 13])}
    for n in (10, 11, 12, 13, 20, 21):
        works[n] = work(n, cites=n)
    citing = {"W1": [20], "W2": [20, 21]}

    def handler(url, p):
        path = urlparse(url).path
        if path.startswith("/works/"):
            key = path.split("/works/")[1]
            if key == "https://doi.org/10.1000/p1" or key == "W1":
                return FakeResponse(data=works[1])
            return FakeResponse(404, text="not found")
        if "search.title" in p:
            if "appreciation" in p["search.title"].lower():
                return page([work(99, title="Something else entirely"), works[2]])
            return page([work(98, title="Unrelated title")])
        flt = p.get("filter", "")
        if flt.startswith("openalex:"):
            ids = [int(i[1:]) for i in flt.split(":", 1)[1].split("|")]
            return page([works[i] for i in ids if i in works])
        if flt.startswith("cites:"):
            return page([works[i] for i in citing.get(flt.split(":", 1)[1], [])])
        return page([])
    return handler


def test_resolve_seed_by_doi_id_and_title():
    client, s = client_for(seed_world())
    assert oa.short_id(dsc.resolve_seed(client, "https://doi.org/10.1000/P1")["id"]) == "W1"
    assert oa.short_id(dsc.resolve_seed(client, "W1")["id"]) == "W1"
    w = dsc.resolve_seed(client, "Algorithm appreciation: People prefer algorithms")
    assert oa.short_id(w["id"]) == "W2"          # best fuzzy title match, not the first hit
    assert dsc.resolve_seed(client, "A title that does not exist") is None
    assert dsc.resolve_seed(client, "") is None


def test_multi_seed_counts_links_to_seeds():
    client, _ = client_for(seed_world())
    events = []
    res = dsc.multi_seed(client, ["10.1000/p1", "Algorithm appreciation people prefer algorithms", "missing paper"],
                         on_status=lambda c, p: events.append((c, p)))
    by_id = {r["openalex_id"]: r for r in res["candidates"]}
    assert [r["openalex_id"] for r in res["seeds"]] == ["W1", "W2"]
    assert res["unresolved"] == ["missing paper"]
    assert set(by_id) == {"W10", "W11", "W12", "W13", "W20", "W21"}   # seeds themselves removed
    assert by_id["W11"]["seed_hits"] == 2 and by_id["W12"]["seed_hits"] == 2 and by_id["W10"]["seed_hits"] == 1
    assert by_id["W20"]["seed_hits"] == 2 and by_id["W20"]["sources"] == ["forward"]
    assert ("dsc_seed_missing", {"n": 3, "total": 3}) in events


def test_discover_merges_keyword_and_seeds_and_ranks_by_seed_hits():
    base = seed_world()

    def handler(url, p):
        if "search" in p:
            return page([work(11, rel=5.0, abstract="algorithm aversion study"), work(30, rel=9.0, year=2010),
                         work(31, rel=8.0)])
        return base(url, p)

    client, _ = client_for(handler)
    res = dsc.discover("k", query='"algorithm aversion"', seeds=["W1", "Algorithm appreciation people prefer algorithms"],
                       year_from=2015, client=client)
    ids = [r["openalex_id"] for r in res["candidates"]]
    assert "W30" not in ids                        # filtered by year_from
    assert ids[:3] == ["W11", "W12", "W20"] or set(ids[:3]) == {"W11", "W12", "W20"}
    w11 = next(r for r in res["candidates"] if r["openalex_id"] == "W11")
    assert set(w11["sources"]) == {"keyword", "backward"} and w11["seed_hits"] == 2
    assert w11["matched"] == "algorithm aversion"
    assert res["calls"] == client.calls and res["run_date"]


# ------------------------------------------------------------------ PDF download
def test_pdf_sources_order_and_paid_flag():
    row = dsc.to_row(work(5, pdf=True, content=True), "keyword")
    assert [k for k, _ in dsc.pdf_sources(row)] == ["oa_pdf"]
    kinds = dsc.pdf_sources(row, api_key="abc", allow_paid=True)
    assert [k for k, _ in kinds] == ["oa_pdf", "openalex"]
    assert kinds[1][1] == "https://content.openalex.org/works/W5.pdf?api_key=abc"
    row2 = dict(row, oa_pdf_url="", oa_url="https://arxiv.example/pdf/1234")
    assert dsc.pdf_sources(row2) == [("oa_url", "https://arxiv.example/pdf/1234")]
    assert dsc.pdf_sources(dict(row, oa_pdf_url="", oa_url="https://journal.example/article/5")) == []


def test_is_complete_pdf():
    assert dsc.is_complete_pdf(GOOD_PDF)
    assert not dsc.is_complete_pdf(b"<html>login</html>")
    assert not dsc.is_complete_pdf(GOOD_PDF[:-8])                         # cut before %%EOF
    assert not dsc.is_complete_pdf(GOOD_PDF.replace(b"startxref\n12", b"startxref\n99999"))


def test_download_falls_back_and_never_overwrites():
    row = dsc.to_row(work(7, title="Algorithm aversion: people erroneously avoid", pdf=True, content=True), "keyword")

    def handler(url, p):
        if "repo.example" in url:
            return FakeResponse(200, content=b"<html>Please sign in</html>")     # landing page, not a PDF
        if url.startswith(dsc.CONTENT_BASE):
            return FakeResponse(200, content=GOOD_PDF)
        return FakeResponse(404)

    s = FakeSession(handler)
    with tempfile.TemporaryDirectory() as tmp:
        free_only = dsc.download_pdf(row, tmp, api_key="abc", session=s)
        assert not free_only["ok"] and free_only["error"] == "not_pdf"
        events = []
        res = dsc.download_pdf(row, tmp, api_key="abc", allow_paid=True, session=s,
                               on_status=lambda c, p: events.append(c))
        assert res["ok"] and res["source"] == "openalex" and res["bytes"] == len(GOOD_PDF)
        assert Path(res["path"]).name == "W7_algorithm-aversion-people-erroneously-avoid.pdf"
        assert Path(res["path"]).read_bytes() == GOOD_PDF and not list(Path(tmp).glob("*.part"))
        assert events == ["dsc_pdf_try", "dsc_pdf_try", "dsc_pdf_ok"]
        n = len(s.calls)
        again = dsc.download_pdf(row, tmp, api_key="abc", allow_paid=True, session=s)
        assert again["ok"] and again["error"] == "exists" and len(s.calls) == n


def test_download_errors():
    row = dsc.to_row(work(8, pdf=True), "keyword")

    def boom(url, p):
        raise requests.ConnectionError("down")

    with tempfile.TemporaryDirectory() as tmp:
        assert dsc.download_pdf(dsc.to_row(work(9), "k"), tmp)["error"] == "no_source"
        assert dsc.download_pdf(row, tmp, session=FakeSession(lambda u, p: FakeResponse(403)))["error"] == "http_403"
        assert dsc.download_pdf(row, tmp, session=FakeSession(boom))["error"] == "network"
        assert not list(Path(tmp).iterdir())


# ------------------------------------------------------------------ recall measurement
def test_recall_at_k():
    r = dsc.recall_at_k(["W1", "https://openalex.org/W2", "W9", "W3"], ["W1", "W2", "W3", "W4"], ks=(2, 3))
    assert r == {"gold": 4, "found_any": 3, "recall@2": 0.5, "recall@3": 0.5, "recall@all": 0.75}
    assert dsc.recall_at_k(["W1"], [])["recall@all"] == 0.0


def test_eval_run_case_with_fake_openalex():
    base = seed_world()
    review = work(50, year=2022, refs=[10, 11, 12, 13, 40])

    def handler(url, p):
        path = urlparse(url).path
        if path in ("/works/https://doi.org/10.1000/p50", "/works/W50"):
            return FakeResponse(data=review)
        if "search" in p:
            return page([work(40, rel=3.0), work(50, rel=9.0), work(60, rel=2.0)])
        return base(url, p)

    client, _ = client_for(handler)
    case = {"name": "fake", "review": "10.1000/p50", "query": "algorithm aversion",
            "seeds": ["W1", "W50", "Algorithm appreciation people prefer algorithms"], "ks": [3, 10]}
    rep = dr.run_case(case, client, modes=("keyword", "seeds", "both"))
    assert rep["gold"] == 5 and rep["year_to"] == 2022
    assert "W50" not in rep["seeds"]                                     # the review is never a seed
    assert rep["modes"]["keyword"]["found_any"] == 1                     # W40 (review itself excluded)
    assert rep["modes"]["seeds"]["found_any"] == 4                       # W10-W13
    assert rep["modes"]["both"]["recall@all"] == 1.0
    assert rep["modes"]["both"]["recall@3"] == 0.4


def test_example_case_file_loads():
    case = dr.load_case(str(ROOT / "eval" / "discovery" / "example_case.json"))
    assert case["query"] and len(case["seeds"]) == 2 and case["ks"] == [20, 50, 100, 200]
