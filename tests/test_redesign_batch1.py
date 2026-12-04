"""Redesign batch 1 (2026-12-04): FB-57 exception-only review, FB-59 one shared count, FB-58 [M->O].

No API call, no real database (temporary DB as in tests/test_app_v2.py).
Run from the project root:  python -m pytest tests/test_redesign_batch1.py -q
"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
import core.flags as fl  # noqa: E402
from core.roles import assign_roles, tier_of  # noqa: E402
from tests.test_app_v2 import _app, _goto, _rel, fill_db  # noqa: E402
from ui.v2.i18n import LANG_NAMES, V2_TEXT, EN  # noqa: E402


@pytest.fixture
def full_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "b1.db"))
    db.init_db()
    fill_db()
    return db.DB_PATH


def _insert(**over):
    r = _rel("Beta_2022", over.pop("row_no", 9), over.pop("iv", "Bonus"), over.pop("dv", "Sales"),
             "linear_positive", 2, "We find that training increases sales by 12 percent in all stores of the chain.",
             approved=0)
    r.update(over)
    conn = db.get_connection()
    cols = list(r)
    cur = conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                       [r[c] for c in cols])
    conn.commit()
    conn.close()
    return cur.lastrowid


def _row(rid):
    return next(r for r in db.list_relationships() if r["id"] == rid)


# ------------------------------------------------------------------ FB-57 rule
@pytest.mark.parametrize("row,expected", [
    ({"verify_status": "VERIFIED"}, []),
    ({"verify_status": "PAGE_FIXED", "verify_score": 95, "page": 2, "verified_page": 9}, []),   # far but sure
    ({"verify_status": "PAGE_FIXED", "verify_score": 85, "page": 2, "verified_page": 3}, ["page_fixed"]),
    ({"verify_status": "PAGE_FIXED", "verify_score": 85, "page": 2, "verified_page": 9}, ["page_fixed", "page_far"]),
    ({"verify_status": "UNVERIFIED"}, ["unverified"]),
    ({"verify_status": None}, ["unverified"]),
    ({"verify_status": "VERIFIED", "quote_type": "omnibus_summary", "table_ref": "Table 4", "effect_size": "β = .21"}, []),
    ({"verify_status": "VERIFIED", "quote_type": "omnibus_summary", "table_ref": "Table 4"}, ["omnibus", "no_value"]),
    ({"verify_status": "VERIFIED", "quote_type": "omnibus_summary", "effect_size": "β = .21"}, ["omnibus"]),
])
def test_row_flags_rule(row, expected):
    assert fl.row_flags(row) == expected


def test_auto_approve_marks_auto_and_never_overrides_a_human(full_db):
    ok = _insert(row_no=10, verify_status="PAGE_FIXED", verify_score=97, page=2, verified_page=5)
    rejected = _insert(row_no=11)                    # VERIFIED after the check, but a human said no
    db.update_relationships({rejected: {"approved": 0}})
    db.verify_pending_quotes("Beta_2022")
    conn = db.get_connection()
    conn.execute("UPDATE relationships SET verify_status = 'PAGE_FIXED', verify_score = 97 WHERE id = ?", (ok,))
    conn.commit()
    conn.close()
    fl.auto_approve()
    assert _row(ok)["approved"] == 1 and _row(ok)["review_source"] == "auto"
    assert _row(rejected)["approved"] == 0 and _row(rejected)["review_source"] == "user"
    db.update_relationships({ok: {"approved": 0}})          # rejecting an auto row sticks
    fl.auto_approve()
    assert _row(ok)["approved"] == 0
    assert fl.corpus_counts(with_graph=False)["rejected"] == 2


def test_review_items_include_a_direct_row_with_a_flagged_note(full_db):
    direct = _insert(row_no=12, iv="Bonus", dv="Loyalty", hypothesis_id="H5", verify_status="VERIFIED")
    note = _insert(row_no=13, iv="Bonus", dv="Loyalty", structural_role="moderation", moderator="Size",
                   target_hypothesis="H5", verify_status="UNVERIFIED")
    conn = db.get_connection()
    conn.execute("UPDATE relationships SET verify_status = 'VERIFIED' WHERE id = ?", (direct,))
    conn.commit()
    conn.close()
    rels = db.list_relationships("Beta_2022")
    items = {r["id"] for r in fl.review_items(rels)}
    assert direct in items and note not in items            # the note is decided with its direct row


def test_spot_check_samples_auto_rows_only(full_db):
    ids = [_insert(row_no=20 + i) for i in range(8)]
    db.set_auto_approved(ids)
    sample = fl.spot_check(db.list_relationships(), seed=1)
    assert len(sample) == fl.SPOT_CHECK_N and all(r["review_source"] == "auto" for r in sample)
    assert [r["id"] for r in sample] == [r["id"] for r in fl.spot_check(db.list_relationships(), seed=1)]


# ------------------------------------------------------------------ FB-59 one shared count
def test_every_screen_counts_the_same(full_db):
    from ui.v2.progress import collect_stats, paper_rows
    _insert(row_no=30, verify_status="UNVERIFIED")
    c = fl.corpus_counts(with_graph=False)
    stats = collect_stats(with_graph=False)
    rows = paper_rows(db.list_papers(), db.list_relationships())
    assert c["flags"] == stats["counts"]["flags"] == stats["n_not_approved"] == sum(r["n_check"] for r in rows) \
        == len(fl.review_items(db.list_relationships()))
    assert c["papers_to_review"] == sum(1 for r in rows if r["stage"] == "to_review")
    assert c["active"] == stats["n_approved"] == sum(r["n_approved"] for r in rows)
    assert fl.status_counts(with_graph=False) == c


# ------------------------------------------------------------------ FB-58 [M->O]
def test_tiers():
    assert tier_of("Behavioral intentions") == tier_of("Brand love for OTAs") == tier_of("Use behaviour") == 1
    assert tier_of("Perceived behavioral control") == 3
    assert tier_of("Trust in AI-generated travel recommendations") == 3
    assert tier_of("Satisfaction") == tier_of("Attitude towards ChatGPT") == tier_of("Perceived value") == 2


def test_assign_roles_three_tiers():
    edges = [("PU", "Attitude"), ("PEOU", "Attitude"), ("Attitude", "Intention"), ("Intention", "Use behaviour"),
             ("Trust", "Satisfaction"), ("Satisfaction", "Loyalty"), ("Trust", "Enjoyment"), ("Enjoyment", "Attitude2")]
    got = assign_roles(edges)
    assert "Intention" in got["outcomes"] and "Intention" not in got["mediators"]          # Tier 1
    assert {"Attitude"} <= got["dual"] and "Attitude" in got["outcomes"] and "Attitude" in got["mediators"]
    assert "Satisfaction" not in got["dual"] and "Satisfaction" in got["mediators"]        # 1 antecedent, no mediator
    assert "Enjoyment" in got["mediators"] and "Enjoyment" not in got["outcomes"]          # Tier 3
    # an upstream mediator is enough for Tier 2
    got = assign_roles([("A", "Trust"), ("Trust", "Satisfaction"), ("Satisfaction", "Continuance intention")])
    assert "Satisfaction" in got["dual"]
    # Tier 2 with an edge to a non-Tier-1 construct stays a mediator
    got = assign_roles([("A", "Attitude"), ("B", "Attitude"), ("Attitude", "Trust"), ("Trust", "Intention")])
    assert "Attitude" not in got["dual"] and "Attitude" in got["mediators"]
    # the user's override wins
    got = assign_roles([("A", "Attitude"), ("B", "Attitude"), ("Attitude", "Intention")], overrides={"attitude": "mediator"})
    assert "Attitude" in got["mediators"] and "Attitude" not in got["outcomes"] and not got["dual"]


def test_compare_table_2_1_counts_dual_in_both_roles():
    sys.path.insert(0, str(ROOT / "eval"))
    from compare_table_2_1 import compare, extraction_roles
    ext = {"tested_relationships": [{"iv": "PU", "dv": "Attitude"}, {"iv": "PEOU", "dv": "Attitude"},
                                    {"iv": "Attitude", "dv": "Intention to use"}]}
    new, old = extraction_roles(ext), extraction_roles(ext, dual_rule=False)
    assert "Attitude" in new["consequences"] and "Attitude" in new["mediators"]
    assert "Attitude" not in old["consequences"]
    ref = [{"citekey": "P", "theory": "", "antecedents": "PU; PEOU", "mediators": "N/A",
            "moderators": "N/A", "consequences": "Attitude; Intention to use", "sample_and_methods": ""}]
    rep = compare(ref, {"P": ext})
    assert rep["summary"]["consequences"]["hit"] == 2 and "optimistic" in rep["summary"]["warning"]


# ------------------------------------------------------------------ Screen 2 (AppTest, 3 languages)
@pytest.mark.parametrize("lang", LANG_NAMES)
@pytest.mark.parametrize("view", ("check", "spot", "all"))
def test_screen2_views_run(full_db, lang, view):
    _insert(row_no=40, verify_status="UNVERIFIED")
    db.set_auto_approved([r["id"] for r in db.list_relationships("Alpha_2020")])
    at = _app().run()
    at.session_state["v2_lang"] = lang
    at.session_state["v2_fix_view"] = view
    _goto(at, "fix")
    assert not at.exception, [e.value for e in at.exception]
    text = "\n".join(str(x.value) for x in [*at.markdown, *at.caption, *at.info, *at.success])
    assert "⟦" not in text
    picks = [b.key for b in at.button if (b.key or "").startswith("rv_pick_")]
    assert picks, view
    if view == "check":     # only the rows that need a check are listed
        flagged = {f"rv_pick_{r['id']}" for r in fl.review_items(db.list_relationships("Beta_2022"))}
        assert set(picks) == flagged


def test_inline_edit_saves_to_the_db(full_db):
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_fix_view"] = "all"
    at.session_state["v2_review_paper"] = "Beta_2022"
    _goto(at, "fix")
    rid = at.session_state["rv_sel"]
    at.text_input(key=f"rv_e_{rid}_iv").set_value("Staff training")
    at.selectbox(key=f"rv_e_{rid}_form").select_index(2)            # not_significant
    next(b for b in at.button if V2_TEXT[EN]["rv_e_save"] in (b.label or "")).click().run()
    assert not at.exception, [e.value for e in at.exception]
    r = _row(rid)
    assert r["iv"] == "Staff training" and r["functional_form"] == "not_significant" and r["source"] == "edited"
