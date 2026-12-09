"""Step 4, item 1: thematic map core (docs/specs/step4-synthesis-screen.md, tests 5-12 and 26-28). LOCKED."""

from __future__ import annotations

import pytest

from core import reader_matrix_store as mstore
from step4_fixtures import NAMES, add_paper, matrix_env, row, rows, set_cell, thematic_table  # noqa: F401


def _tm():
    from core import thematic_map

    return thematic_map


# ------------------------------------------------------------------ table and rows
def test_create_thematic_table_makes_six_columns_in_order_and_stores_roles(matrix_env):
    from core import library_storage as library

    tm = _tm()
    pid = library.create_project("Thematic")["id"]
    tid = tm.create_thematic_table(pid, NAMES)
    table = mstore.get_matrix_table(tid)
    assert [c["name"] for c in table["columns"]] == [NAMES[r] for r in tm.ROLES]
    roles = tm.get_roles(tid)
    assert set(roles) == set(tm.ROLES)
    by_id = {c["id"]: c["name"] for c in table["columns"]}
    assert {r: by_id[cid] for r, cid in roles.items()} == NAMES
    assert all(c["ai_hint"] for c in table["columns"])          # the Reader team can draft every column


def test_map_rows_has_one_row_per_pdf_paper_and_empty_cells_are_blank(matrix_env):
    from core import library_storage as library

    tm = _tm()
    pid = library.create_project("Thematic")["id"]
    a = add_paper(pid, "Paper A", year=2020, author="Lee", starred=True)
    b = add_paper(pid, "Paper B", year=2022, author="Kim")
    add_paper(pid, "No PDF", pdf=False)                         # not in the matrix grid
    tid = thematic_table(pid)
    set_cell(tid, "char1", a, "Openness drives use")
    rws = {r["item_id"]: r for r in tm.map_rows(tid, pid)}
    assert set(rws) == {a, b}
    assert rws[a]["char1"] == "Openness drives use" and rws[a]["author"] == "Lee" and rws[a]["year"] == 2020
    assert rws[a]["starred"] and not rws[b]["starred"]
    for key in ("char2", "lens", "subcluster", "cluster", "theory"):
        assert rws[b][key] == ""


def test_map_rows_works_with_roles_not_mapped(matrix_env):
    from core import library_storage as library

    tm = _tm()
    pid = library.create_project("Plain")["id"]
    a = add_paper(pid, "Paper A")
    tid = mstore.create_matrix_table(pid, "My own table", [{"name": "Anything"}])
    assert tm.get_roles(tid) == {}
    rws = tm.map_rows(tid, pid)
    assert [r["item_id"] for r in rws] == [a] and rws[0]["subcluster"] == ""
    tm.set_roles(tid, {"subcluster": mstore.get_matrix_table(tid)["columns"][0]["id"]})
    tm.set_subcluster(tid, a, "Traits")
    assert tm.map_rows(tid, pid)[0]["subcluster"] == "Traits"


# ------------------------------------------------------------------ taxonomy
def test_taxonomy_groups_and_puts_missing_values_under_unassigned():
    tm = _tm()
    rws = [row("a", subcluster="Traits", cluster="Personal"), row("b", subcluster="Age", cluster="Personal"),
           row("c", subcluster="Rules", cluster=""), row("d", subcluster="", cluster="")]
    tax = tm.taxonomy(rws)
    assert tax["Personal"] == {"Traits": ["a"], "Age": ["b"]}
    assert tax[tm.UNASSIGNED] == {"Rules": ["c"], tm.UNASSIGNED: ["d"]}


def test_set_subcluster_is_case_insensitive_and_manual_and_accepts_new_names(matrix_env):
    from core import library_storage as library

    tm = _tm()
    pid = library.create_project("Thematic")["id"]
    a, b, c = (add_paper(pid, f"Paper {i}") for i in "ABC")
    tid = thematic_table(pid)
    tm.set_subcluster(tid, a, "Personality traits")
    tm.set_subcluster(tid, b, "  personality TRAITS ")
    tm.set_subcluster(tid, c, "Brand new group")
    got = {r["item_id"]: r["subcluster"] for r in tm.map_rows(tid, pid)}
    assert got[a] == "Personality traits" and got[b] == "Personality traits"   # the existing spelling is reused
    assert got[c] == "Brand new group"
    cells = mstore.get_paper_matrix_cells(tid, a)
    assert {cell["source"] for cell in cells.values()} == {"manual"}


def test_assign_cluster_writes_every_paper_of_the_subcluster_and_no_other(matrix_env):
    from core import library_storage as library

    tm = _tm()
    pid = library.create_project("Thematic")["id"]
    a, b, c = (add_paper(pid, f"Paper {i}") for i in "ABC")
    tid = thematic_table(pid)
    for iid, sub in ((a, "Traits"), (b, "Traits"), (c, "Rules")):
        tm.set_subcluster(tid, iid, sub)
    tm.assign_cluster(tid, "Traits", "Personal level")
    got = {r["item_id"]: r["cluster"] for r in tm.map_rows(tid, pid)}
    assert got == {a: "Personal level", b: "Personal level", c: ""}


def test_slug_is_stable_for_widget_keys():
    tm = _tm()
    assert tm.slug("Personal-level  traits!") == "personal_level_traits"
    assert tm.slug(" Trust ") == "trust"


# ------------------------------------------------------------------ health
def _codes(rws):
    return set(_tm().health(rws)["codes"])


def test_few_clusters_needs_ten_assigned_papers():
    assert "few_clusters" in _codes(rows([("s", "A")] * 10))
    assert "few_clusters" not in _codes(rows([("s", "A")] * 9))
    assert "few_clusters" not in _codes(rows([(f"s{i}", f"C{i % 4}") for i in range(12)]))   # 4 clusters is fine


def test_many_clusters_is_more_than_eight():
    nine = rows([(f"s{i}", f"C{i}") for i in range(9)])
    eight = rows([(f"s{i}", f"C{i}") for i in range(8)])
    assert "many_clusters" in _codes(nine) and "many_clusters" not in _codes(eight)


def test_big_subcluster_needs_five_papers_and_more_than_a_quarter():
    tm = _tm()
    spread = [(f"S{j}", "A") for j in range(2, 9) for _ in range(2)]          # 14 papers, 2 per sub-cluster
    big = rows([("S1", "A")] * 6 + spread)                                      # 6 of 20 = 30%
    assert tm.health(big)["big_subclusters"] == ["S1"] and "big_subcluster" in tm.health(big)["codes"]
    exactly_a_quarter = rows([("S1", "A")] * 5 + spread + [("S9", "A")] * 1)   # 5 of 20 = 25%, not more
    assert "big_subcluster" not in _codes(exactly_a_quarter)
    too_few = rows([("S1", "A")] * 4 + [("S2", "A")] * 6)                       # S1 is 40% but only 4 papers
    assert "S1" not in tm.health(too_few)["big_subclusters"]


def test_variable_only_needs_a_lens_column_and_more_than_80_percent():
    def lens(values):
        return [row(f"p{i}", lens=v, subcluster="s", cluster="A") for i, v in enumerate(values)]

    assert "variable_only" in _codes(lens(["Variable"] * 5))
    assert "variable_only" not in _codes(lens(["Variable"] * 4))                              # below the floor
    assert "variable_only" not in _codes(lens(["Variable"] * 8 + ["Method", "Context"]))      # exactly 80%
    assert "variable_only" in _codes(lens(["variable"] * 9 + ["Method"]))                     # case ignored
    assert "variable_only" not in _codes(rows([("s", "A")] * 10))                             # no lens at all


def test_health_counts_unassigned_and_distinct_names():
    tm = _tm()
    rws = rows([("Traits", "Personal"), ("traits", "personal"), ("Age", "Personal"), ("", ""), ("", "A")])
    h = tm.health(rws)
    assert h["n_unassigned"] == 2 and h["n_clusters"] == 2 and h["n_subclusters"] == 2


# ------------------------------------------------------------------ skeleton
def _skeleton_rows():
    return [row("a", subcluster="Traits", cluster="Personal", char1="Openness drives use", author="Smith", year=2021),
            row("b", subcluster="Traits", cluster="Personal", char1="Anxiety lowers trust", author="Adams", year=2019,
                starred=True),
            row("c", subcluster="Traits", cluster="Personal", char1="", author="Zed", year=2020),
            row("d", subcluster="Rules", cluster="Context", char1="Law shapes use", char2="Policy angle",
                author="Bo", year=2022),
            row("e", subcluster="", cluster="", char1="Unsorted paper", author="Lin", year=2023)]


def test_citation_skeleton_is_deterministic_and_ordered():
    tm = _tm()
    rws = _skeleton_rows()
    md = tm.citation_skeleton(rws, tm.taxonomy(rws))
    assert md == tm.citation_skeleton(list(reversed(rws)), tm.taxonomy(list(reversed(rws))))
    assert md.index("## Context (1 paper)") < md.index("## Personal (3 papers)") < md.index("## (unassigned) (1 paper)")
    assert "### Traits (3)" in md and "### Rules (1)" in md
    # starred first, empty text counted but no bullet
    assert md.index("- Anxiety lowers trust (Adams, 2019)") < md.index("- Openness drives use (Smith, 2021)")
    assert "Zed" not in md


def test_citation_skeleton_cap_and_char2_view():
    tm = _tm()
    rws = _skeleton_rows()
    tax = tm.taxonomy(rws)
    capped = tm.citation_skeleton(rws, tax, cap_per_subcluster=1)
    assert "Anxiety lowers trust" in capped and "Openness drives use" not in capped
    second = tm.citation_skeleton(rws, tax, view="char2")
    assert "- Policy angle (Bo, 2022)" in second and "Law shapes use" not in second


# ------------------------------------------------------------------ cleanup (FB-162)
def _messy_table(matrix_env):
    from core import library_storage as library

    pid = library.create_project("Messy")["id"]
    ids = [add_paper(pid, f"Paper {i}") for i in range(4)]
    tid = thematic_table(pid)
    set_cell(tid, "theory", ids[0], "  Trust theory ;Big five  ")
    set_cell(tid, "theory", ids[1], "Social exchange\nTAM | Trait theory.")
    set_cell(tid, "subcluster", ids[2], "Traits.")
    set_cell(tid, "char1", ids[3], "  Openness   drives use ")
    set_cell(tid, "cluster", ids[0], "Personal level")
    set_cell(tid, "cluster", ids[1], "Personal level")
    set_cell(tid, "cluster", ids[2], "personal-level")
    set_cell(tid, "cluster", ids[3], "Context")                    # already clean, unrelated
    return pid, tid, ids


def test_cleanup_plan_proposes_each_rule_and_nothing_for_clean_cells(matrix_env):
    tm = _tm()
    pid, tid, ids = _messy_table(matrix_env)
    plan = {(p["item_id"], p["role"]): p for p in tm.cleanup_plan(tid, pid)}
    assert plan[(ids[0], "theory")]["after"] == "Trust theory; Big five"
    assert {"whitespace", "separators"} <= set(plan[(ids[0], "theory")]["rules"])
    assert plan[(ids[1], "theory")]["after"] == "Social exchange; TAM; Trait theory"
    assert plan[(ids[2], "subcluster")]["after"] == "Traits" and "punctuation" in plan[(ids[2], "subcluster")]["rules"]
    assert plan[(ids[3], "char1")]["after"] == "Openness drives use"
    assert plan[(ids[2], "cluster")]["after"] == "Personal level" and "unify" in plan[(ids[2], "cluster")]["rules"]
    assert (ids[3], "cluster") not in plan and (ids[0], "cluster") not in plan   # clean cells: no proposal
    assert all(p["before"] != p["after"] for p in plan.values())


def test_cleanup_never_changes_letters_or_digits_except_label_unification(matrix_env):
    tm = _tm()
    assert tm.same_content("Big Five", "big five") and tm.same_content("a-b  c", "A B c")
    assert not tm.same_content("Trust", "Trusts")
    pid, tid, _ = _messy_table(matrix_env)
    for p in tm.cleanup_plan(tid, pid):
        assert tm.same_content(p["before"], p["after"]) or "unify" in p["rules"], p


def test_apply_cleanup_writes_only_planned_cells_and_undo_restores(matrix_env):
    tm = _tm()
    pid, tid, ids = _messy_table(matrix_env)
    before = {(r["item_id"]): dict(r) for r in tm.map_rows(tid, pid)}
    plan = tm.cleanup_plan(tid, pid)
    n = tm.apply_cleanup(tid, plan)
    assert n == len(plan)
    after = {r["item_id"]: r for r in tm.map_rows(tid, pid)}
    assert after[ids[0]]["theory"] == "Trust theory; Big five"
    assert after[ids[3]]["cluster"] == before[ids[3]]["cluster"] == "Context"             # untouched
    assert tm.cleanup_plan(tid, pid) == []                                                # idempotent
    assert tm.undo_cleanup(tid) == n
    restored = {r["item_id"]: r for r in tm.map_rows(tid, pid)}
    assert restored == before
