"""Tests for step 1b (OpenAlex snowballing). No real API call: OpenAlex is faked.

Run from the project root:
    python tests/test_openalex.py
Checks:
  1. small helpers: DOI cleaning, OpenAlex IDs, abstract rebuilt from the inverted index
  2. HTTP client: key added, 404 / 403 / 429 / 400 handling, retries, cost added up
  3. fetching: IDs sent 50 per call, citing papers paged and capped
  4. score: keyword relevance, influence, recency; order
  5. snowball() end to end with a fake OpenAlex
  6. database: reading list saved, refreshed, matched with the library by DOI, deleted
  7. ui/classic_tools.py (AppTest): normalization box gone, OpenAlex block in the sidebar, search shows results
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import requests  # noqa: E402

import core.db as db  # noqa: E402
from core import openalex as oa  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


class FakeResponse:
    def __init__(self, status=200, data=None, text=""):
        self.status_code = status
        self._data = data
        self.text = text or json.dumps(data or {})

    def json(self):
        return self._data


class FakeSession:
    """Answers GET requests with a function(path, params) -> FakeResponse; records every call."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def get(self, url, params=None, timeout=None):
        path = urlparse(url).path
        self.calls.append((path, dict(params or {})))
        return self.handler(path, dict(params or {}))


def work(n, year=2020, cites=10, title=None, abstract=None, doi=True, pdf=False, refs=None):
    w = {"id": f"https://openalex.org/W{n}", "doi": f"https://doi.org/10.1000/P{n}" if doi else None,
         "title": title or f"Paper {n}", "publication_year": year, "cited_by_count": cites, "type": "article",
         "primary_location": {"source": {"display_name": f"Journal {n % 3}"}},
         "best_oa_location": {"pdf_url": f"https://example.org/{n}.pdf"} if pdf else None,
         "open_access": {"is_oa": pdf, "oa_url": f"https://example.org/{n}" if pdf else None},
         "abstract_inverted_index": None}
    if abstract:
        inv = {}
        for i, wd in enumerate(abstract.split()):
            inv.setdefault(wd, []).append(i)
        w["abstract_inverted_index"] = inv
    if refs is not None:
        w["referenced_works"] = [f"https://openalex.org/W{r}" for r in refs]
    return w


# ------------------------------------------------------------------ 1. helpers
def test_helpers():
    check("1a. DOI cleaned from URL / 'doi:' / upper case",
          oa.normalize_doi(" https://doi.org/10.1002/SMJ.3569 ") == "10.1002/smj.3569"
          and oa.normalize_doi("doi:10.1287/isre.2024.1664") == "10.1287/isre.2024.1664"
          and oa.normalize_doi("dx.doi.org/10.1000/x.") == "10.1000/x")
    check("1b. not a DOI -> None", oa.normalize_doi("hello") is None and oa.normalize_doi("") is None)
    check("1c. short OpenAlex ID", oa.short_id("https://openalex.org/W123") == "W123" and oa.short_id("W9") == "W9")
    check("1d. abstract rebuilt in word order",
          oa.abstract_text({"world": [1], "Hello": [0], "again": [3], "hello": [2]}) == "Hello world hello again")
    check("1e. no abstract -> ''", oa.abstract_text(None) == "")


# ------------------------------------------------------------------ 2. client
def test_client():
    sess = FakeSession(lambda p, q: FakeResponse(200, {"results": [], "meta": {"cost_usd": 0.0001}}))
    c = oa.Client("KEY", session=sess, sleep=lambda s: None)
    c.get("/works", {"filter": "x"})
    c.get("/works", {"filter": "y"})
    check("2a. api_key added to every call", all(q.get("api_key") == "KEY" for _, q in sess.calls))
    check("2b. calls and cost counted", c.calls == 2 and abs(c.cost_usd - 0.0002) < 1e-12, str((c.calls, c.cost_usd)))
    check("2c. 404 -> None", oa.Client("K", FakeSession(lambda p, q: FakeResponse(404)), sleep=lambda s: None).get("/works/x") is None)
    for status, code in ((403, "bad_key"), (401, "bad_key")):
        try:
            oa.Client("K", FakeSession(lambda p, q, s=status: FakeResponse(s, text="key_not_activated")),
                      sleep=lambda s: None).get("/rate-limit")
            check(f"2d. {status} -> {code}", False, "no error")
        except oa.OpenAlexError as e:
            check(f"2d. {status} -> {code}", e.code == code, e.code)
    sess429 = FakeSession(lambda p, q: FakeResponse(429, text="over budget"))
    try:
        oa.Client("K", sess429, sleep=lambda s: None).get("/works")
        check("2e. 429 retried then 'budget'", False, "no error")
    except oa.OpenAlexError as e:
        check("2e. 429 retried then 'budget'", e.code == "budget" and len(sess429.calls) == 4, f"{e.code} {len(sess429.calls)}")
    state = {"n": 0}

    def flaky(p, q):
        state["n"] += 1
        return FakeResponse(500) if state["n"] == 1 else FakeResponse(200, {"ok": 1})
    check("2f. 500 once then OK -> retried", oa.Client("K", FakeSession(flaky), sleep=lambda s: None).get("/w") == {"ok": 1})
    sess400 = FakeSession(lambda p, q: FakeResponse(400, text="bad select") if "select" in q
                          else FakeResponse(200, {"id": "W1"}))
    got = oa.Client("K", sess400, sleep=lambda s: None).get("/works/W1", {"select": "id,nope"})
    check("2g. 400 with select -> asked again without select", got == {"id": "W1"} and "select" not in sess400.calls[-1][1])
    try:
        oa.Client("", sleep=lambda s: None)
        check("2h. empty key refused", False)
    except oa.OpenAlexError as e:
        check("2h. empty key refused", e.code == "no_key")
    rl = FakeSession(lambda p, q: FakeResponse(200, {"api_key": "k", "rate_limit": {
        "daily_budget_usd": 1, "daily_used_usd": 0.05, "daily_remaining_usd": 0.95}}))
    ok, detail = oa.check_key("KEY", session=rl)
    check("2i. check_key reads /rate-limit", ok and detail == "$0.9500 / $1.00" and rl.calls[0][0] == "/rate-limit",
          f"{ok} {detail}")
    ok2, d2 = oa.check_key("BAD", session=FakeSession(lambda p, q: FakeResponse(403)))
    check("2j. check_key with a bad key -> False", not ok2 and d2 == "bad_key")


# ------------------------------------------------------------------ 3. fetching
def test_fetching():
    def by_ids(p, q):
        ids = q["filter"].split(":", 1)[1].split("|")
        return FakeResponse(200, {"results": [work(int(i[1:])) for i in ids]})
    sess = FakeSession(by_ids)
    got = oa.fetch_by_ids(oa.Client("K", sess, sleep=lambda s: None), [f"https://openalex.org/W{i}" for i in range(120)])
    sizes = [len(q["filter"].split(":", 1)[1].split("|")) for _, q in sess.calls]
    check("3a. 120 IDs -> 3 calls of 50/50/20", sizes == [50, 50, 20] and len(got) == 120, str(sizes))
    check("3b. per_page 100 and select sent", all(q["per_page"] == 100 and "select" in q for _, q in sess.calls))

    def citing(p, q):  # 250 citing works in total
        page = int(q["page"])
        n = 100 if page < 3 else 50
        return FakeResponse(200, {"meta": {"count": 250},
                                  "results": [work(1000 + page * 100 + i) for i in range(n)]})
    sess = FakeSession(citing)
    works, total = oa.fetch_citing(oa.Client("K", sess, sleep=lambda s: None), "W5", limit=500)
    check("3c. pages followed until a short page", len(works) == 250 and total == 250 and len(sess.calls) == 3,
          f"{len(works)} {total} {len(sess.calls)}")
    check("3d. filter cites:W5, most cited first",
          sess.calls[0][1]["filter"] == "cites:W5" and sess.calls[0][1]["sort"] == "cited_by_count:desc")
    sess = FakeSession(citing)
    works, _ = oa.fetch_citing(oa.Client("K", sess, sleep=lambda s: None), "W5", limit=100)
    check("3e. limit respected (1 call for 100)", len(works) == 100 and len(sess.calls) == 1)


# ------------------------------------------------------------------ 4. score
def test_score():
    rel, found = oa.keyword_hits("Algorithm aversion in hiring: humans and algorithms",
                                 ["algorithm aversion", "human ai collaboration"])
    check("4a. phrase = 1, missing = 0 -> 0.5", rel == 0.5 and found == ["algorithm aversion"], f"{rel} {found}")
    rel2, found2 = oa.keyword_hits("Collaboration between AI systems and human workers", ["human ai collaboration"])
    check("4b. all words apart = 0.5", rel2 == 0.5 and found2 == ["human ai collaboration (~)"], f"{rel2} {found2}")
    check("4c. keywords split by , ; and new lines",
          oa.parse_keywords("Algorithm aversion; human-AI collaboration,\nTrust ") ==
          ["algorithm aversion", "human-ai collaboration", "trust"])
    cands = [oa.to_candidate(work(1, 2010, 1000, title="Algorithm aversion classic"), "backward"),
             oa.to_candidate(work(2, 2024, 5, title="Unrelated paper"), "forward"),
             oa.to_candidate(work(3, 2022, 100, title="Algorithm aversion and trust"), "forward")]
    oa.score_candidates(cands, ["algorithm aversion"])
    by = {c["openalex_id"]: c for c in cands}
    check("4d. influence: most cited = 1", by["W1"]["influence"] == 1.0)
    check("4e. recency: newest = 1, oldest = 0", by["W2"]["recency"] == 1.0 and by["W1"]["recency"] == 0.0)
    check("4f. score = 50/30/20 mix", by["W1"]["score"] == round(100 * (0.5 * 1 + 0.3 * 1 + 0.2 * 0), 1),
          str(by["W1"]["score"]))
    check("4g. sorted best first", [c["openalex_id"] for c in cands][0] in ("W1", "W3")
          and cands[-1]["openalex_id"] == "W2", str([c["openalex_id"] for c in cands]))
    cands2 = [oa.to_candidate(work(1, 2010, 1000), "x"), oa.to_candidate(work(2, 2024, 0), "x")]
    oa.score_candidates(cands2, [])
    check("4h. no keywords: 60% influence + 40% recency",
          {c["openalex_id"]: c["score"] for c in cands2} == {"W1": 60.0, "W2": 40.0}, str([c["score"] for c in cands2]))


# ------------------------------------------------------------------ 5. snowball
def fake_openalex(p, q):
    """Seed W1 (DOI 10.1000/P1) cites W2, W3, W4; W5 and W3 cite W1."""
    if p == "/works/https://doi.org/10.1000/p1":
        return FakeResponse(200, work(1, 2021, 300, title="Seed review of algorithm aversion", refs=[2, 3, 4]))
    if p.startswith("/works/"):
        return FakeResponse(404)
    if p == "/works" and q["filter"].startswith("openalex:"):
        ids = q["filter"].split(":", 1)[1].split("|")
        data = {"W2": work(2, 2015, 500, title="Algorithm aversion: people erroneously avoid algorithms", pdf=True),
                "W3": work(3, 2018, 200, abstract="We study algorithm aversion in forecasting"),
                "W4": work(4, 2010, 50, title="Something else", doi=False)}
        return FakeResponse(200, {"results": [data[i] for i in ids if i in data], "meta": {"cost_usd": 0.0001}})
    if p == "/works" and q["filter"] == "cites:W1":
        return FakeResponse(200, {"meta": {"count": 2, "cost_usd": 0.0001},
                                  "results": [work(5, 2024, 3, title="Human-AI collaboration at work"),
                                              work(3, 2018, 200, abstract="We study algorithm aversion in forecasting")]})
    return FakeResponse(400, text="unexpected " + p)


def test_snowball():
    sess = FakeSession(fake_openalex)
    client = oa.Client("KEY", session=sess, sleep=lambda s: None)
    res = oa.snowball("KEY", "https://doi.org/10.1000/P1", keywords=["algorithm aversion"], client=client)
    by = {c["openalex_id"]: c for c in res["candidates"]}
    check("5a. seed found, not in the candidates", res["seed"]["title"].startswith("Seed") and "W1" not in by)
    check("5b. 4 candidates, W3 in both directions",
          set(by) == {"W2", "W3", "W4", "W5"} and by["W3"]["direction"] == "both"
          and by["W2"]["direction"] == "backward" and by["W5"]["direction"] == "forward", str({k: v["direction"] for k, v in by.items()}))
    check("5c. counts: 3 references, 2 citing", res["refs_total"] == 3 and res["citing_total"] == 2)
    check("5d. 3 calls (seed free + 1 IDs + 1 citing), cost added", res["calls"] == 3
          and abs(res["cost_usd"] - 0.0002) < 1e-12, f"{res['calls']} {res['cost_usd']}")
    check("5e. abstract used for relevance (W3 matched only in abstract)", by["W3"]["relevance"] == 1.0)
    check("5f. open PDF link kept", by["W2"]["oa_pdf_url"] == "https://example.org/2.pdf")
    check("5g. missing DOI handled", by["W4"]["doi"] is None)
    res2 = oa.snowball("KEY", "10.1000/P1", forward=False, client=oa.Client("K", FakeSession(fake_openalex), sleep=lambda s: None))
    check("5h. backward only", {c["direction"] for c in res2["candidates"]} == {"backward"} and res2["citing_total"] == 0)
    try:
        oa.snowball("KEY", "10.1000/nothere", client=oa.Client("K", FakeSession(fake_openalex), sleep=lambda s: None))
        check("5i. unknown DOI -> not_found", False)
    except oa.OpenAlexError as e:
        check("5i. unknown DOI -> not_found", e.code == "not_found")


# ------------------------------------------------------------------ 6. database
def test_db():
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "t.db")
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, doi) VALUES ('Lib_2015', 'x.pdf', '10.1000/P2')")
    conn.commit()
    conn.close()
    res = oa.snowball("K", "10.1000/P1", keywords=["algorithm aversion"],
                      client=oa.Client("K", FakeSession(fake_openalex), sleep=lambda s: None))
    new = db.save_candidates(res["candidates"][:3], seed_doi="10.1000/p1")
    check("6a. 3 new rows saved", new == 3)
    again = db.save_candidates(res["candidates"], seed_doi="10.1000/p1")
    check("6b. saving again only adds the 1 missing row", again == 1 and len(db.list_candidates()) == 4)
    lst = {r["openalex_id"]: r for r in db.list_candidates()}
    check("6c. paper already in the library is marked (DOI, any case)", lst["W2"]["in_library"] and not lst["W5"]["in_library"])
    check("6d. sorted by score", [r["score"] for r in db.list_candidates()] ==
          sorted([r["score"] for r in db.list_candidates()], reverse=True))
    check("6e. delete", db.delete_candidates(["W4", "W5"]) == 2 and len(db.list_candidates()) == 2)
    check("6f. library_dois lower case", db.library_dois() == {"10.1000/p2"})


# ------------------------------------------------------------------ 7. ui/classic_tools.py
def test_app():
    from streamlit.testing.v1 import AppTest
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    os.environ.pop("OPENALEX_API_KEY", None)
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    check("7a. app runs without error", not at.exception, str([e.value for e in at.exception]))
    labels = [c.label for c in at.checkbox]
    check("7b. normalization box is gone from Analyze", not any("khái niệm chuẩn" in (l or "") for l in labels), str(labels))
    check("7c. OpenAlex block in the sidebar", any("OpenAlex" in s.value for s in at.sidebar.subheader),
          str([s.value for s in at.sidebar.subheader]))
    check("7d. without a key the 1b section asks for one",
          any("Cần OpenAlex API key" in i.value for i in at.info), str([i.value for i in at.info]))
    # with a key; OpenAlex replaced by the fake (AppTest runs in this process)
    os.environ["OPENALEX_API_KEY"] = "test-key"
    real_get = requests.Session.get
    requests.Session.get = lambda self, url, params=None, timeout=None: fake_openalex(
        urlparse(url).path, dict(params or {})) if "/rate-limit" not in url else FakeResponse(
        200, {"rate_limit": {"daily_budget_usd": 1, "daily_remaining_usd": 0.9}})
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        check("7e. budget shown in the sidebar", any("$0.9000 / $1.00" in c.value for c in at.sidebar.caption),
              str([c.value for c in at.sidebar.caption]))
        at.text_input(key="sb_doi").input("10.1000/P1").run()
        at.text_input(key="sb_kw").input("algorithm aversion").run()
        at.button(key="sb_run").click().run()
        check("7f. search runs without error", not at.exception and not at.error,
              str([e.value for e in at.exception] + [e.value for e in at.error]))
        res = at.session_state["sb_result"] if "sb_result" in at.session_state else None
        check("7g. 4 candidates found, none marked as in the (empty) library",
              res is not None and len(res["candidates"]) == 4 and not any(c["in_library"] for c in res["candidates"]))
        check("7h. seed line shown", any("Seed review of algorithm aversion" in m.value for m in at.markdown))
        at.text_input(key="sb_doi").input("not a doi").run()
        at.button(key="sb_run").click().run()
        check("7i. bad DOI -> clear message", any("không phải DOI hợp lệ" in e.value for e in at.error),
              str([e.value for e in at.error]))
        db.save_candidates(res["candidates"][:2], seed_doi="10.1000/p1")
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        check("7j. reading list summary shown", any(c.value.startswith("2 bài") for c in at.caption),
              str([c.value for c in at.caption][:8]))
    finally:
        requests.Session.get = real_get
        os.environ.pop("OPENALEX_API_KEY", None)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_helpers()
    test_client()
    test_fetching()
    test_score()
    test_snowball()
    test_db()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
