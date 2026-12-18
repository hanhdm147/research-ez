"""Tests for shortlist item 8 (core/screening.py): screening with reasons + PRISMA 2020 counts and diagram.

Run from the project root:
    python -m pytest tests/test_screening.py -q

Made-up data, temporary DB, no network. Scenario used by the counting tests:
  OpenAlex keyword search "algorithm aversion" -> 6 records (A..F)
  OpenAlex keyword search "algorithm appreciation" -> 2 records: B again (same DOI) + G
  Scopus search -> 1 record: C again, without DOI but same title and year
  Citation searching from seed 10.1/seed -> 3 records: A again (same OpenAlex ID), H, I
Expected PRISMA 2020 numbers are written next to each step.
"""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
from core import screening as sc  # noqa: E402
from ui.screening_text import SCREENING_TEXT, prisma_labels  # noqa: E402


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "screen.db"))
    conn = db.get_connection()
    conn.execute("CREATE TABLE papers (citekey TEXT PRIMARY KEY, pdf_filename TEXT, doi TEXT)")
    conn.commit()
    conn.close()
    return tmp_path


def work(letter, **extra):
    row = {"openalex_id": f"W{ord(letter)}", "doi": f"10.1000/{letter.lower()}",
           "title": f"Paper {letter}: a long enough title about algorithm aversion in teams",
           "year": 2020, "journal": "Journal X", "abstract": f"Abstract {letter}"}
    row.update(extra)
    return row


def by_title(letter):
    return next(r for r in sc.list_records() if r["title"].startswith(f"Paper {letter}:")
                and r["duplicate_of"] is None)


def build_scenario():
    events = []
    on = lambda code, params: events.append((code, params))  # noqa: E731
    out1 = sc.add_records([work(x) for x in "ABCDEF"], "database", "openalex", "algorithm aversion", on_status=on)
    out2 = sc.add_records([work("B"), work("G")], "database", "openalex", "algorithm appreciation")
    out3 = sc.add_records([work("C", doi=None, openalex_id=None)], "database", "Scopus", "TITLE(aversion)")
    out4 = sc.import_candidates([dict(work("A"), direction="backward", seed_doi="10.1/seed"),
                                 dict(work("H"), direction="forward", seed_doi="10.1/seed"),
                                 dict(work("I"), direction="both", seed_doi="10.1/seed")])
    return events, (out1, out2, out3, out4)


# ------------------------------------------------------------------ identification
def test_identification_and_duplicates(tmp_db):
    events, (o1, o2, o3, o4) = build_scenario()
    assert o1 == {"added": 6, "duplicates": 0, "skipped": 0, "no_id": 0}
    assert o2 == {"added": 2, "duplicates": 1, "skipped": 0, "no_id": 0}       # B by DOI
    assert o3 == {"added": 1, "duplicates": 1, "skipped": 0, "no_id": 0}       # C by title + year
    assert o4 == {"added": 3, "duplicates": 1, "skipped": 0, "no_id": 0}       # A by OpenAlex ID
    assert events == [("screen_imported", o1)]
    # the same search again adds nothing
    assert sc.add_records([work(x) for x in "ABCDEF"], "database", "openalex", "algorithm aversion") == \
        {"added": 0, "duplicates": 0, "skipped": 6, "no_id": 0}
    # a row with nothing to identify it is counted, not stored
    assert sc.add_records([{"title": ""}], "database", "openalex", "q")["no_id"] == 1

    c = sc.prisma_counts()
    assert c["databases"]["identified"] == 9
    assert c["databases"]["by_source"] == {"openalex": 8, "Scopus": 1}
    assert c["databases"]["removed_duplicates"] == 2
    assert c["databases"]["awaiting_title_abstract"] == 7
    assert c["other"]["identified"] == 3
    assert c["other"]["by_source"] == {"citation_searching": 3}
    assert c["other"]["removed_duplicates"] == 1
    assert c["pending"] == 7 + 2
    assert sc.check_counts(c) == []


def test_title_match_needs_same_year_and_long_title(tmp_db):
    sc.add_records([work("A")], "database", "openalex", "q1")
    # same title, other year -> different work
    sc.add_records([work("A", doi=None, openalex_id=None, year=2021)], "database", "Scopus", "q2")
    # short identical titles are never matched on title alone
    sc.add_records([{"title": "Trust", "year": 2020}], "database", "openalex", "q3")
    sc.add_records([{"title": "Trust", "year": 2020}], "database", "Scopus", "q4")
    # same title but two different DOIs -> different works
    sc.add_records([work("A", doi="10.1000/other", openalex_id="W999")], "database", "Scopus", "q5")
    assert sc.prisma_counts()["databases"]["removed_duplicates"] == 0


def test_bad_source_type(tmp_db):
    with pytest.raises(sc.ScreeningError) as e:
        sc.add_records([work("A")], "website", "x")
    assert e.value.code == "screen_bad_source_type"


# ------------------------------------------------------------------ decisions
def test_decision_rules(tmp_db):
    build_scenario()
    a = by_title("A")["id"]
    for kwargs, code in (
            (dict(stage="abstract", decision="include"), "screen_bad_stage"),
            (dict(stage="title_abstract", decision="retrieved"), "screen_bad_decision"),
            (dict(stage="title_abstract", decision="exclude"), "screen_reason_required"),
            (dict(stage="title_abstract", decision="exclude", reason_code="boring"), "screen_reason_unknown"),
            (dict(stage="title_abstract", decision="exclude", reason_code="other"), "screen_reason_text_required"),
            (dict(stage="retrieval", decision="retrieved"), "screen_order"),          # not screened yet
            (dict(stage="full_text", decision="include"), "screen_order"),
    ):
        with pytest.raises(sc.ScreeningError) as e:
            sc.decide(a, **kwargs)
        assert e.value.code == code, kwargs
    with pytest.raises(sc.ScreeningError) as e:
        sc.decide(99999, "title_abstract", "include")
    assert e.value.code == "screen_unknown_record"
    # duplicates cannot be screened
    dup = next(r for r in sc.list_records() if r["status"] == "duplicate")
    with pytest.raises(sc.ScreeningError) as e:
        sc.decide(dup["id"], "title_abstract", "include")
    assert e.value.code == "screen_inactive"

    events = []
    st = sc.decide(a, "title_abstract", "include", reviewer="Han",
                   on_status=lambda code, p: events.append((code, p)))
    assert st == "awaiting_retrieval"
    assert events == [("screen_decided", {"record_id": a, "stage": "title_abstract", "decision": "include"})]
    with pytest.raises(sc.ScreeningError) as e:
        sc.decide(a, "full_text", "include")                                     # not retrieved yet
    assert e.value.code == "screen_order"
    assert sc.decide(a, "retrieval", "retrieved") == "awaiting_full_text"
    with pytest.raises(sc.ScreeningError) as e:
        sc.decide(a, "full_text", "exclude")
    assert e.value.code == "screen_reason_required"
    assert sc.decide(a, "full_text", "exclude", "other", reason_text="lab sample only") == "excluded_full_text"
    assert sc.decide(a, "full_text", "include") == "included"                    # changed mind
    hist = sc.decision_history(a)
    assert [h["decision"] for h in hist] == ["include", "retrieved", "exclude", "include"]
    assert hist[2]["reason_text"] == "lab sample only" and hist[0]["reviewer"] == "Han"
    # an earlier stage changed later wins over later stages
    sc.decide(a, "title_abstract", "exclude", "off_topic")
    assert by_title("A")["status"] == "excluded_title_abstract"


def test_other_methods_skip_title_screening(tmp_db):
    build_scenario()
    h = by_title("H")["id"]
    i = by_title("I")["id"]
    assert sc.decide(h, "retrieval", "not_retrieved", "paywall") == "not_retrieved"
    assert sc.decide(i, "title_abstract", "exclude", "off_topic") == "not_sought"
    with pytest.raises(sc.ScreeningError) as e:
        sc.decide(i, "retrieval", "retrieved")
    assert e.value.code == "screen_order"


def test_removed_and_manual_duplicate_and_queue(tmp_db):
    build_scenario()
    d, e, f = (by_title(x)["id"] for x in "DEF")
    sc.mark_removed(d, "automation", "classifier score < 0.1")
    sc.mark_removed(e, "other", "retracted")
    sc.mark_duplicate(f, by_title("A")["id"])
    with pytest.raises(sc.ScreeningError):
        sc.mark_removed(d, "boring")
    with pytest.raises(sc.ScreeningError):
        sc.mark_duplicate(f, f)
    c = sc.prisma_counts()["databases"]
    assert (c["removed_automation"], c["removed_other"], c["removed_duplicates"]) == (1, 1, 3)
    assert {r["id"] for r in sc.queue("title_abstract")}.isdisjoint({d, e, f})
    sc.mark_removed(e, None)                                                   # put back
    assert e in {r["id"] for r in sc.queue("title_abstract")}
    with pytest.raises(sc.ScreeningError):
        sc.queue("nope")


def test_sync_retrieval_from_library(tmp_db):
    build_scenario()
    b, g = by_title("B")["id"], by_title("G")["id"]
    sc.decide(b, "title_abstract", "include")
    sc.decide(g, "title_abstract", "include")
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, doi) VALUES ('B_2020', '10.1000/B')")   # case differs
    conn.commit()
    conn.close()
    events = []
    assert sc.sync_retrieval_from_library(on_status=lambda code, p: events.append((code, p))) == 1
    assert events == [("screen_auto_retrieved", {"n": 1})]
    rb = by_title("B")
    assert rb["status"] == "awaiting_full_text" and rb["retrieval_reason_code"] == "in_library" and rb["in_library"]
    assert by_title("G")["status"] == "awaiting_retrieval"


# ------------------------------------------------------------------ PRISMA counts
def run_full_screening():
    """After build_scenario(): screen everything. Expected numbers in test_prisma_counts."""
    ids = {x: by_title(x)["id"] for x in "ABCDEFGHI"}
    sc.mark_removed(ids["F"], "automation")
    # title/abstract: A B C D G include, E exclude
    for x in "ABCDG":
        sc.decide(ids[x], "title_abstract", "include")
    sc.decide(ids["E"], "title_abstract", "exclude", "off_topic")
    # retrieval: D not retrieved; A B C G retrieved
    sc.decide(ids["D"], "retrieval", "not_retrieved", "paywall")
    for x in "ABCG":
        sc.decide(ids[x], "retrieval", "retrieved")
    # full text: A, B include; C wrong design; G not empirical
    sc.decide(ids["A"], "full_text", "include")
    sc.decide(ids["B"], "full_text", "include")
    sc.decide(ids["C"], "full_text", "exclude", "wrong_design")
    sc.decide(ids["G"], "full_text", "exclude", "not_empirical")
    # other methods: H retrieved + included, I not retrieved
    sc.decide(ids["H"], "retrieval", "retrieved")
    sc.decide(ids["H"], "full_text", "include")
    sc.decide(ids["I"], "retrieval", "not_retrieved", "not_found")
    # B and H are two reports of one study
    sc.set_study(ids["B"], "study-1")
    sc.set_study(ids["H"], "study-1")
    return ids


def test_prisma_counts(tmp_db):
    build_scenario()
    run_full_screening()
    c = sc.prisma_counts()
    d, o = c["databases"], c["other"]
    assert d["identified"] == 9 and d["removed_duplicates"] == 2 and d["removed_automation"] == 1
    assert d["screened"] == 6 and d["excluded"] == 1 and d["excluded_by_reason"] == {"off_topic": 1}
    assert d["sought"] == 5 and d["not_retrieved"] == 1 and d["not_retrieved_by_reason"] == {"paywall": 1}
    assert d["assessed"] == 4
    assert d["reports_excluded"] == {"wrong_design": 1, "not_empirical": 1}
    assert d["included"] == 2
    assert o["identified"] == 3 and o["removed_duplicates"] == 1 and o["screened"] == 0
    assert o["sought"] == 2 and o["not_retrieved"] == 1 and o["assessed"] == 1 and o["included"] == 1
    assert c["included"] == {"studies": 2, "reports": 3}                      # A, and B+H as one study
    assert c["pending"] == 0
    assert sc.check_counts(c) == []


def test_check_counts_catches_errors(tmp_db):
    build_scenario()
    run_full_screening()
    c = sc.prisma_counts()
    c["databases"]["screened"] += 1
    c["included"]["studies"] = 99
    bad = sc.check_counts(c)
    assert "databases.identified" in bad and "databases.screened" in bad and "included.studies" in bad


def test_empty_database(tmp_db):
    c = sc.prisma_counts()
    assert c["databases"]["identified"] == 0 and c["pending"] == 0 and sc.check_counts(c) == []
    svg = sc.prisma_svg(c)
    ET.fromstring(svg)
    assert "Identification of studies via other methods" not in svg      # no other-methods column


def test_tables_are_new_only(tmp_db):
    """Only the two new tables are created; existing tables keep their columns."""
    conn = db.get_connection()
    before = [r[1] for r in conn.execute("PRAGMA table_info(papers)")]
    conn.close()
    sc.prisma_counts()
    conn = db.get_connection()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    after = [r[1] for r in conn.execute("PRAGMA table_info(papers)")]
    conn.close()
    assert {"screening_records", "screening_decisions"} <= tables
    assert before == after


def test_export_csv(tmp_db):
    build_scenario()
    run_full_screening()
    text = sc.export_csv()
    lines = text.split("\r\n")
    assert lines[0].split(",") == sc.EXPORT_COLUMNS
    assert len([ln for ln in lines[1:] if ln]) == 12
    assert "wrong_design" in text and "paywall" in text


# ------------------------------------------------------------------ diagram
def test_prisma_svg_english(tmp_db):
    build_scenario()
    run_full_screening()
    counts = sc.prisma_counts()
    svg = sc.prisma_svg(counts)
    ET.fromstring(svg)                                                      # well-formed XML
    lines = [ln.strip() for box in sc.diagram_boxes(counts).values() for ln in box]
    assert "Identification of studies via databases and registers" in svg
    for label in ("Records identified from:",
                  "Records removed before screening:", "Duplicate records removed (n = 2)",
                  "Records marked as ineligible by automation tools (n = 1)",
                  "Records screened (n = 6)", "Records excluded (n = 1)",
                  "Reports sought for retrieval (n = 5)", "Reports not retrieved (n = 1)",
                  "Reports assessed for eligibility (n = 4)", "Reports excluded:",
                  "Wrong study design (n = 1)", "Studies included in review (n = 2)",
                  "Reports of included studies (n = 3)", "Citation searching (n = 3)",
                  "OpenAlex (n = 8)", "Scopus (n = 1)"):
        assert label in lines, label
    # long lines are wrapped in the SVG; these short ones stay whole
    for label in ("Records screened (n = 6)", "Reports excluded:", "OpenAlex (n = 8)",
                  "Identification of studies via other methods"):
        assert label in svg, label
    assert "still wait" not in svg                                         # screening finished
    assert len(re.findall(r"<rect ", svg)) >= 15


def test_prisma_svg_translated_and_pending(tmp_db):
    build_scenario()
    labels = prisma_labels(SCREENING_TEXT["🇹🇼 繁體中文"])
    svg = sc.prisma_svg(sc.prisma_counts(), labels)
    ET.fromstring(svg)
    assert "經由資料庫與註冊平台辨識研究" in svg and "引文追蹤 (n = 3)" in svg
    assert "仍有 9 筆紀錄等待決定" in svg
    # a title with XML special characters stays valid
    sc.add_records([{"title": "Trust & <AI> \"advice\" in teams and the long-run effect", "year": 2021}],
                   "database", "Web of Science & co", "q")
    ET.fromstring(sc.prisma_svg(sc.prisma_counts()))


def test_prisma_mermaid(tmp_db):
    build_scenario()
    run_full_screening()
    text = sc.prisma_mermaid(sc.prisma_counts())
    assert text.startswith("flowchart TD")
    assert 'db_screened["Records screened (n = 6)"]' in text
    assert "db_assessed --> included" in text and "ot_assessed --> included" in text


# ------------------------------------------------------------------ UI strings
def test_screening_text_complete():
    langs = list(SCREENING_TEXT)
    assert langs == ["🇻🇳 Tiếng Việt", "🇬🇧 English", "🇹🇼 繁體中文"]
    keys = set(SCREENING_TEXT[langs[1]])
    for lang in langs:
        assert set(SCREENING_TEXT[lang]) == keys, lang
    for code in sc.EVENT_CODES:
        assert f"ev_{code}" in keys
    for code in sc.ERROR_CODES:
        assert f"err_{code}" in keys
    for code in sc.EXCLUDE_REASONS + sc.NOT_RETRIEVED_REASONS:
        assert f"reason_{code}" in keys
    for stage in sc.STAGES:
        assert f"stage_{stage}" in keys
    for decisions in sc.DECISIONS.values():
        for d in decisions:
            assert f"dec_{d}" in keys
    # every diagram label of core has a translation, and the English one is the official wording
    en = prisma_labels(SCREENING_TEXT["🇬🇧 English"])
    for key, value in sc.LABELS.items():
        assert key in en, key
        assert en[key] == value, key
    # placeholders match across languages
    for key in keys:
        ph = set(re.findall(r"\{(\w+)", SCREENING_TEXT[langs[1]][key]))
        for lang in langs:
            assert set(re.findall(r"\{(\w+)", SCREENING_TEXT[lang][key])) == ph, (lang, key)
