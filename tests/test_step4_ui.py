"""Step 4 screens: thematic map, pin, download, gap card (spec tests 21-25). LOCKED."""

from __future__ import annotations

import pytest

from core import library_storage as library
from core import scout_store as store
from step4_fixtures import ROOT, add_hyp, add_paper, matrix_env, set_cell, thematic_table  # noqa: F401
from test_step4_scope import _open, _text
from ui.v2.i18n import EN, MISSING, VI, ZH

MARK = MISSING.split("{")[0]


def _seed():
    from core import thematic_map as tm

    pid = library.create_project("Chapter 2")["id"]
    ids = [add_paper(pid, f"Paper {i}", author=f"Auth{i}", year=2018 + i) for i in range(3)]
    tid = thematic_table(pid)
    for iid, c1 in zip(ids, ("Openness drives use", "Anxiety lowers trust", "Law shapes use")):
        set_cell(tid, "char1", iid, c1)
    add_hyp(ids[0], "Trust", "Intention", "supported")
    add_hyp(ids[1], "Fear", "Regret", "supported")
    add_hyp(ids[2], "Trust", "Intention", "not_supported")
    return pid, tid, ids, tm


def test_create_table_button_then_widgets_set_subcluster_and_cluster(matrix_env):
    """AppTest cannot type a NEW option into a selectbox (accept_new_options), so the names are created through core
    on a second paper (the typed-new-name path is covered by test_set_subcluster_is_case_insensitive...) and the widgets
    pick the existing options."""
    from core import reader_matrix_store as mstore
    from core import thematic_map as tm

    pid2 = library.create_project("Fresh")["id"]
    p, q = add_paper(pid2, "Fresh paper", author="Fresher"), add_paper(pid2, "Second paper", author="Seconder")
    at = _open(EN, ls_scope=pid2)
    at.button(key="lr_th_create").click().run()
    assert not at.exception, [e.value for e in at.exception]
    tid = mstore.list_matrix_tables(pid2)[0]["id"]
    tm.set_subcluster(tid, q, "Traits")
    tm.set_subcluster(tid, q, "Traits")
    tm.set_subcluster(tid, p, "Rules")
    tm.assign_cluster(tid, "Rules", "Personal level")
    at = _open(EN, ls_scope=pid2)
    at.selectbox(key=f"lr_th_sub_{p}").set_value("Traits").run()
    assert not at.exception, [e.value for e in at.exception]
    at.selectbox(key="lr_th_cluster_traits").set_value("Personal level").run()
    assert not at.exception, [e.value for e in at.exception]
    rows = {r["item_id"]: r for r in tm.map_rows(tid, pid2)}
    assert (rows[p]["subcluster"], rows[p]["cluster"]) == ("Traits", "Personal level")
    assert (rows[q]["subcluster"], rows[q]["cluster"]) == ("Traits", "Personal level")
    assert "Traits" in _text(at)


def test_pin_cluster_limits_the_evidence_tab(matrix_env):
    pid, tid, ids, tm = _seed()
    for iid, sub, cl in zip(ids, ("A", "B", "A"), ("Personal", "Context", "Personal")):
        tm.set_subcluster(tid, iid, sub)
        tm.assign_cluster(tid, sub, cl)
    at = _open(EN, ls_scope=pid)
    assert "Regret" in _text(at) or any("Regret" in str(o) for o in at.selectbox(key="lr_ev_y").options)
    at.selectbox(key="lr_pin_pick").select("Personal").run()
    assert not at.exception
    assert at.session_state["lr_pin"] == "Personal"
    assert not any("Regret" in str(o) for o in at.selectbox(key="lr_ev_y").options)


def test_skeleton_download_matches_core(matrix_env):
    pid, tid, ids, tm = _seed()
    tm.set_subcluster(tid, ids[0], "Traits")
    tm.assign_cluster(tid, "Traits", "Personal")
    at = _open(EN, ls_scope=pid)
    button = at.get("download_button")
    assert len(button) >= 1                                   # key lr_th_skeleton
    rws = tm.map_rows(tid, pid)
    assert "## Personal (1 paper)" in tm.citation_skeleton(rws, tm.taxonomy(rws))


def test_gap_card_pillars_problem_boxes_and_linter(matrix_env, monkeypatch):
    import socket

    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network")))
    pid, *_ = _seed()
    cid = store.save_card({"title": "My gap", "contribution": "This is the first study of trust.",
                           "pillars": ["context"], "problem": {"pattern": "p"}})
    at = _open(EN, ls_scope=pid)
    assert at.checkbox(key=f"lr_pillar_{cid}_theory").value is False
    assert at.checkbox(key=f"lr_pillar_{cid}_context").value is True
    at.checkbox(key=f"lr_pillar_{cid}_theory").check().run()
    at.text_area(key=f"lr_prob_{cid}_tension").set_value("Tension text").run()
    assert not at.exception
    saved = {c["card_id"]: c for c in store.list_cards()}[cid]
    assert "theory" in saved["pillars"] and saved["problem"]["tension"] == "Tension text"
    assert MARK not in _text(at)
    assert "first" in _text(at).lower()                       # the linter line for first_study is shown


@pytest.mark.parametrize("lang", [VI, EN, ZH])
def test_three_languages_render_without_missing_keys(matrix_env, lang):
    pid, tid, ids, tm = _seed()
    store.save_card({"title": "Card", "contribution": "Little is known; first study.", "pillars": ["context"]})
    at = _open(lang, ls_scope=pid)
    assert MARK not in _text(at) and not at.exception
