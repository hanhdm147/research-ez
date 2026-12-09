"""Step 4, item 2: evidence explorer core (spec tests 13-16). LOCKED."""

from __future__ import annotations

from core import library_storage as library
from core import scout_store as store
from step4_fixtures import add_hyp, add_paper, matrix_env  # noqa: F401


def _ee():
    from core import evidence_explorer

    return evidence_explorer


def _rows(matrix_env, spec):
    """spec: (author, year, x, y, result) per hypothesis; one paper per distinct (author, year)."""
    pid = library.create_project("Evidence")["id"]
    ids = {}
    for author, year, x, y, result in spec:
        if (author, year) not in ids:
            ids[(author, year)] = add_paper(pid, f"Paper {author}{year}", year=year, author=author)
        add_hyp(ids[(author, year)], x, y, result)
    return _ee().hypothesis_rows(store.list_shortlist())


def test_hypothesis_rows_leave_out_missing_x_or_y(matrix_env):
    rws = _rows(matrix_env, [("Lee", 2020, "Trust", "Intention", "supported"), ("Kim", 2021, "", "Intention", "supported"),
                             ("Bo", 2022, "Trust", "", "supported")])
    assert [(r["x"], r["y"]) for r in rws] == [("Trust", "Intention")]
    for key in ("item_id", "citation", "year", "x", "y", "xk", "yk", "result", "quote", "page", "citekey"):
        assert key in rws[0]


def test_y_table_counts_years_and_emerging(matrix_env):
    rws = _rows(matrix_env, [("A", 2018, "Trust", "Intention", "supported"), ("B", 2019, "Trust", "Intention", "partial"),
                             ("B", 2019, "Age", "intention", "supported"), ("C", 2020, "Trust", "Intentions", "supported"),
                             ("D", 2023, "Trust", "Reliance", "supported"), ("E", 2022, "Trust", "Reliance", "supported"),
                             ("F", 2023, "Trust", "Regret", "supported")])
    table = {r["yk"]: r for r in _ee().y_table(rws)}
    assert table["intention"]["papers"] == 3 and table["intention"]["hyps"] == 4
    assert table["intention"]["first_year"] == 2018 and table["intention"]["latest_year"] == 2020
    assert not table["intention"]["emerging"]                       # three papers
    assert table["reliance"]["emerging"] and table["regret"]["emerging"]
    assert [r["yk"] for r in _ee().y_table(rws)][0] == "intention"   # most papers first


def test_emerging_needs_recent_latest_year(matrix_env):
    rws = _rows(matrix_env, [("A", 2015, "Trust", "Old", "supported"), ("B", 2023, "Trust", "Other", "supported")])
    table = {r["yk"]: r for r in _ee().y_table(rws)}
    assert not table["old"]["emerging"] and table["other"]["emerging"]


def test_x_for_y_lists_only_x_tested_with_that_y(matrix_env):
    rws = _rows(matrix_env, [("A", 2020, "Trust", "Intention", "supported"), ("B", 2021, "Age", "Intention", "supported"),
                             ("C", 2021, "Fear", "Reliance", "supported")])
    got = {r["xk"] for r in _ee().x_for_y(rws, "intention")}
    assert got == {"trust", "age"}


def test_outcome_conflicts(matrix_env):
    ee = _ee()
    rws = _rows(matrix_env, [("A", 2020, "Trust", "Intention", "supported"), ("B", 2021, "trusts", "Intention", "not_supported"),
                             ("C", 2021, "Age", "Intention", "supported"), ("D", 2022, "Age", "Intention", "unclear"),
                             ("E", 2022, "Fear", "Reliance", "supported"), ("E", 2022, "Fear", "Reliance", "not_supported")])
    conflicts = ee.outcome_conflicts(rws)
    assert [(c["xk"], c["yk"]) for c in conflicts] == [("trust", "intention")]   # Age: unclear ignored; Fear: one paper
    camps = conflicts[0]["camps"]
    assert set(camps) == {"supported", "not_supported"}
    assert {"item_id", "citation", "year", "quote", "page", "citekey"} <= set(camps["supported"][0])
