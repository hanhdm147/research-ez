"""Tests for eval/score_questions.py and eval/baseline_rag.py. No AI; made-up data with known answers.

Run from the project root:
    python -m pytest tests/test_question_eval.py -q
Made-up library: two papers (P1_2020, P2_2023), three pages. Made-up answer key: 5 questions.
  Q01 multi  expected Trust -> Usage (x/y)            card 2 matches        -> hit, rank 2
  Q02 single expected gap_type 3 "gig work" context   card has gap_type 1   -> miss
  Q03 single expected keywords "explanation", "aversion" card 1 matches     -> hit, rank 1
  Q04 multi  expected gap without x/y or keywords     cannot auto-match     -> needs judgment
  Q05 multi  not answered at all                                            -> miss
Citations in the top-3 cards: 7 OK, 1 wrong page, 1 wrong paper, 1 not found = 7/10.
Top-3 cards: 9, of which 3 miss a field (novelty_label, citations, gap_type) = 6/9 complete.
"""

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import baseline_rag as rag  # noqa: E402
import score_questions as sq  # noqa: E402

PAGES = {
    "P1_2020": {
        3: "Results. Higher trust in the algorithm increases usage of the recommendation tool among drivers. "
           "The effect of explanations on algorithm aversion was not significant in our sample.",
        4: "Future research should study gig workers in other countries, since our sample is from one city only.",
    },
    "P2_2023": {
        7: "We find that providing an explanation reduces algorithm aversion for experienced users only. "
           "Our data come from one platform, so the results may not hold in other contexts.",
    },
}
Q_P1_3 = "Higher trust in the algorithm increases usage of the recommendation tool among drivers."
Q_P1_4 = "Future research should study gig workers in other countries, since our sample is from one city only."
Q_P2_7 = "We find that providing an explanation reduces algorithm aversion for experienced users only."


def gap(gid, gap_type=None, x="", y="", keywords=None, **kw):
    return {"gap_id": gid, "gap_type": gap_type, "description": "d", "x": x, "x_aliases": kw.get("x_aliases", []),
            "y": y, "y_aliases": kw.get("y_aliases", []), "keywords": keywords or [],
            "min_keywords": kw.get("min_keywords"),
            "source": {"citekey": "P1_2020", "page": 4, "quote": Q_P1_4}}


def question(qid, scope, gaps, text="q?"):
    return {"qid": qid, "question": text, "scope": scope, "expected_gaps": gaps}


KEY = {"version": 1, "status": "final", "written_before_run": "2026-12-01", "questions": [
    question("Q01", "multi_paper", [gap("Q01-G1", x="Trust in algorithms", x_aliases=["trust"],
                                         y="Algorithm usage", y_aliases=["usage"])]),
    question("Q02", "single_paper", [gap("Q02-G1", gap_type=3, keywords=["gig work"])]),
    question("Q03", "single_paper", [gap("Q03-G1", keywords=["explanation", "aversion"])]),
    question("Q04", "multi_paper", [gap("Q04-G1")]),
    question("Q05", "multi_paper", [gap("Q05-G1", keywords=["anything"])]),
]}


def card(title, gap_type=2, desc="", rq="What explains it?", cits=None, novelty="looks_new", related=None):
    return {"title": title, "gap_type": gap_type, "description": desc, "research_question": rq,
            "citations": cits if cits is not None else [], "novelty_label": novelty,
            "related_papers": related if related is not None else []}


def cit(citekey, page, quote):
    return {"citekey": citekey, "page": page, "quote": quote}


RUN = {"label": "fake_graph", "system": "graph", "answers": [
    {"qid": "Q01", "latency_s": 2.0, "tokens_in": 100, "tokens_out": 50, "gap_cards": [
        card("Explanations and aversion", desc="Unclear role of explanations.", cits=[cit("P2_2023", 7, Q_P2_7)]),
        card("Trust and usage untested in gig work", desc="Trust is linked to usage only once.",
             cits=[cit("P1_2020", 3, Q_P1_3), cit("P2_2023", 7, Q_P2_7)]),
        card("Third card", desc="x", cits=[cit("P1_2020", 3, Q_P1_3)], novelty=""),     # missing novelty
        card("Fourth card, ignored (top 3 only)", desc="Trust usage", cits=[cit("XX", 1, "nothing")]),
    ]},
    {"qid": "Q02", "latency_s": 4.0, "tokens_in": 300, "tokens_out": 70, "gap_cards": [
        card("Gig work context", gap_type=1, desc="Only one city of gig work drivers.",
             cits=[cit("P1_2020", 3, Q_P1_4)]),                                           # wrong page (p.4)
    ]},
    {"qid": "Q03", "gap_cards": [
        card("Explanation effects on algorithm aversion", gap_type=1, desc="Mixed results.",
             cits=[cit("P1_2020", 3, Q_P1_3), cit("P2_2023", 7, Q_P2_7)]),
        card("Unknown paper", desc="y", cits=[cit("NOPE_1999", 2, Q_P2_7)]),             # wrong paper
    ]},
    {"qid": "Q04", "gap_cards": [
        card("A", desc="d", cits=[cit("P2_2023", 7, "This sentence is not anywhere in the paper at all.")]),  # not found
        card("B", desc="d", cits=[]),                                                              # no citations
        card("C", gap_type=None, desc="d", cits=[cit("P1_2020", 4, Q_P1_4)]),                       # no gap_type
    ]},
]}


def test_check_key():
    assert sq.check_key(KEY, n_questions=5) == [
        "Q04/Q04-G1: no x/y or keywords, so it can only be judged by hand"]
    tpl = sq.load_json(ROOT / "eval" / "questions" / "answer_key_template.json")
    problems = sq.check_key(tpl)
    assert any("template" in p for p in problems)
    assert any("Q10/Q10-G1: description is empty" == p for p in problems)
    assert len(tpl["questions"]) == sq.N_QUESTIONS


def test_matching_rules():
    g = gap("G", x="Trust in algorithms", x_aliases=["trust"], y="Algorithm usage", y_aliases=["usage"])
    assert sq.card_matches_gap(card("Trust and usage", desc=""), g)
    assert not sq.card_matches_gap(card("Trust only"), g)
    g3 = gap("G", gap_type=3, keywords=["gig work"])
    assert sq.card_matches_gap(card("gig-work context", gap_type=3), g3)    # punctuation ignored
    assert not sq.card_matches_gap(card("gig work context", gap_type=1), g3)
    assert sq.card_matches_gap(card("gig work context", gap_type=None), g3)  # card without type: text decides
    two = gap("G", keywords=["explanation", "aversion", "fairness"], min_keywords=2)
    assert sq.card_matches_gap(card("explanations and aversion"), two)
    assert not sq.card_matches_gap(card("explanations only"), two)
    assert not sq.card_matches_gap(card("anything"), gap("G"))               # no criteria -> never auto


def test_citations():
    assert sq.check_citation(cit("P1_2020", 3, Q_P1_3), PAGES) == "OK"
    assert sq.check_citation(cit("P1_2020", 3, Q_P1_4), PAGES) == "WRONG_PAGE"
    assert sq.check_citation(cit("NOPE", 3, Q_P1_3), PAGES) == "WRONG_PAPER"
    assert sq.check_citation(cit("P1_2020", 3, "Completely different words that are not there."), PAGES) == "NOT_FOUND"
    assert sq.check_citation(cit("P1_2020", None, Q_P1_3), PAGES) == "INCOMPLETE"


def test_missing_fields():
    assert sq.missing_fields(card("t", desc="d", cits=[cit("P1_2020", 3, Q_P1_3)])) == []
    assert sq.missing_fields(card("t", desc="d", cits=[], novelty="", gap_type=9, related=None) | {"related_papers": None}) \
        == ["gap_type", "citations", "novelty_label", "related_papers"]
    assert sq.missing_fields({"title": "t"}) == ["gap_type", "description", "research_question", "citations",
                                                 "novelty_label", "related_papers"]
    assert sq.missing_fields(card("t", desc="d", cits=[{"citekey": "P1_2020", "page": 3}])) == ["citations"]


def test_score_run():
    s, rows = sq.score_run(KEY, RUN, PAGES)
    by = {r["qid"]: r for r in rows}
    assert (by["Q01"]["hit"], by["Q01"]["first_hit_rank"]) == (True, 2)
    assert by["Q02"]["hit"] is False
    assert (by["Q03"]["hit"], by["Q03"]["first_hit_rank"]) == (True, 1)
    assert by["Q04"]["needs_judgment"] is True and by["Q04"]["hit"] is False
    assert by["Q05"]["answered"] is False
    assert s["top3_acc"] == 2 / 5
    assert s["mrr"] == (1 / 2 + 1) / 5
    assert (s["n_citations"], s["citation_acc"]) == (10, 7 / 10)
    assert by["Q02"]["citation_status"] == ["WRONG_PAGE"]
    # top-3 cards scored: 3 + 1 + 2 + 3 = 9; incomplete: Q01 card 3, Q04 cards B and C
    assert s["n_cards_scored"] == 9
    assert s["card_complete"] == 6 / 9
    assert s["missing_field_counts"] == {"novelty_label": 1, "citations": 1, "gap_type": 1}
    assert s["top3_acc_single_paper"] == 1 / 2 and s["top3_acc_multi_paper"] == 1 / 3
    assert s["answers_lt3_cards"] == 3 and s["unanswered"] == 1 and s["needs_judgment"] == 1
    assert s["latency_s_mean"] == 3.0 and s["tokens_in_mean"] == 200


def test_judgments_override():
    judg = {"Q04": {"matches": {"Q04-G1": 3}}, "Q01": {"matches": {}}}
    s, rows = sq.score_run(KEY, RUN, PAGES, judg)
    by = {r["qid"]: r for r in rows}
    assert by["Q04"]["hit"] and by["Q04"]["first_hit_rank"] == 3 and by["Q04"]["match_source"] == "judgment"
    assert not by["Q01"]["hit"]                       # a judgment can also say "no hit"
    assert s["top3_acc"] == 2 / 5 and s["needs_judgment"] == 0
    bad = sq.match_question(KEY["questions"][3], [], {"matches": {"Q04-G1": 5}})
    assert bad["matches"] == {}                        # rank outside the top 3 is ignored


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE pages (citekey TEXT, page_number INTEGER, text TEXT)")
    conn.executemany("INSERT INTO pages VALUES (?, ?, ?)",
                     [(c, p, t) for c, pp in PAGES.items() for p, t in pp.items()])
    conn.commit()
    conn.close()


def test_cli_end_to_end(tmp_path, monkeypatch, capsys):
    db = tmp_path / "fake.db"
    _make_db(db)
    assert sq.load_pages_from_db(db) == PAGES
    key_path = tmp_path / "key.json"
    key_path.write_text(json.dumps(KEY), encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "fake_graph.json").write_text(json.dumps(RUN), encoding="utf-8")
    (runs / "fake_graph_judgments.json").write_text(json.dumps({"Q04": {"matches": {"Q04-G1": 1}}}), encoding="utf-8")
    monkeypatch.setattr(sq, "RUNS_DIR", runs)
    monkeypatch.setattr(sq, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(sq, "ROOT", tmp_path)
    assert sq.main(["fake_graph", "--key", str(key_path), "--db", str(db), "--detail"]) == 0
    out = capsys.readouterr().out
    assert "top3_acc" in out and "60% MISS" in out          # 3/5 with the judgment, below the 80% target
    assert "(judged)" in out
    files = sorted(p.name for p in (tmp_path / "results").iterdir())
    assert len(files) == 2 and files[0].endswith("_questions_detail.csv")
    assert sq.main(["--check", "--key", str(key_path)]) == 1  # 5 questions, not 10


# ============================================================ baseline
def test_chunks_stay_on_one_page():
    pages = {"A_2020": {1: " ".join(f"w{i}" for i in range(24)), 2: "short page"}}
    chunks = rag.chunk_pages(pages, words=10, overlap=3)
    assert [c["chunk_id"] for c in chunks] == ["A_2020:p1:c0", "A_2020:p1:c1", "A_2020:p1:c2", "A_2020:p2:c0"]
    assert chunks[1]["text"].split()[0] == "w7"            # 3 words of overlap
    assert chunks[2]["text"].split()[-1] == "w23"
    assert all(c["page"] in (1, 2) for c in chunks)


def test_retrieval_finds_the_right_page():
    index = rag.VectorIndex(rag.chunk_pages(PAGES))
    hits = index.search("gig workers in other countries", k=2)
    assert hits[0][1]["chunk_id"] == "P1_2020:p4:c0"
    assert index.search("zzzz qqqq", k=3) == []            # no shared words -> nothing returned


def test_run_baseline_with_fake_generator():
    seen = []

    def fake_generate(prompt):
        seen.append(prompt)
        return rag.RagAnswer(gap_cards=[
            rag.RagGapCard(title="Context: gig work in one city", gap_type=3, description="Only one city.",
                           research_question="Does it hold elsewhere?",
                           citations=[rag.RagCitation(chunk_id="P1_2020:p4:c0", quote=Q_P1_4),
                                      rag.RagCitation(chunk_id="BAD:p1:c0", quote="made up")]),
        ]), {"provider": "fake", "model": "fake-model", "tokens_in": 10, "tokens_out": 5}

    key = {"questions": [question("Q02", "single_paper", [gap("Q02-G1", gap_type=3, keywords=["gig work"])],
                                  text="Which contexts of gig workers are missing?")]}
    run = rag.run_baseline(key, PAGES, fake_generate, label="rag_test", k=2)
    assert "[P1_2020:p4:c0]" in seen[0] and "Which contexts" in seen[0]
    assert run["system"] == "vector_rag" and run["run_info"]["model"] == "fake-model"
    c = run["answers"][0]["gap_cards"][0]
    assert c["citations"][0] == {"citekey": "P1_2020", "page": 4, "quote": Q_P1_4, "chunk_id": "P1_2020:p4:c0"}
    assert c["citations"][1]["citekey"] == "" and c["novelty_label"] == ""
    s, rows = sq.score_run(key, run, PAGES)
    assert s["top3_acc"] == 1.0
    assert s["citation_acc"] == 1 / 2                      # unknown chunk id -> INCOMPLETE
    assert s["card_complete"] == 0.0                       # no critic -> novelty_label empty


def test_baseline_survives_generator_error():
    def broken(prompt):
        raise RuntimeError("provider down")

    run = rag.run_baseline({"questions": [question("Q01", "multi_paper", [gap("G", keywords=["x"])])]},
                           PAGES, broken)
    a = run["answers"][0]
    assert a["gap_cards"] == [] and a["error"].startswith("RuntimeError")
