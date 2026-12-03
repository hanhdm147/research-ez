"""Tests for the Normalize redesign (core/cleanup.py, core/norm_review.py, core/norm_store.py,
core.db.merge_constructs, ui/v2/page_normalize.py). No API call, temporary databases only.

Checks:
  1. deleting a paper removes the variables / constructs / families only it used (after a backup),
     and keeps what another paper still uses; the orphan clean-up makes the counts match;
  2. baskets: a clear suggestion goes to A, "Limited knowledge" (negative word, -1) goes to B;
  3. merge: variables follow, polarity flips for an opposite merge; "keep apart" is remembered
     in the side database and the pair is not proposed again;
  4. AppTest: basket B focus card "Confirm & next", the merge dialog, keep apart, a family card,
     the orphan button, and an AI job running in the background does not lock the cards.

Run from the project root:  python -m pytest tests/test_normalize_v2.py -q
"""

import os
import sys
import threading
import time
import queue
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(ROOT)

import core.db as db  # noqa: E402
from core import cleanup, norm_review, norm_store  # noqa: E402
from core.normalize import var_key  # noqa: E402
from ui.v2.i18n import EN, V2_TEXT  # noqa: E402


def _rel(ck, row, iv, dv, iv_m="m", dv_m="m", approved=1):
    return dict(citekey=ck, row_no=row, hypothesis_id="NA", iv=iv, iv_measure=iv_m, dv=dv, dv_measure=dv_m,
                relation_type="causal", functional_form="linear_positive", structural_role="direct",
                estimator="SEM", is_main_or_robustness="main", page=2, quote=f"{iv} affects {dv} in this study.",
                approved=approved, verify_status="VERIFIED")


def _var(name, construct, status="confirmed", polarity=1, measure="m"):
    return {"var_key": var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": status, "source": "ai"}


@pytest.fixture
def ndb(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "norm.db"))
    db.init_db()
    conn = db.get_connection()
    for ck in ("A_2020", "B_2021"):
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year, title) VALUES (?, ?, 2020, 't')", (ck, ck + ".pdf"))
        conn.execute("INSERT INTO pages (citekey, page_number, text) VALUES (?, 2, 'x')", (ck,))
    rels = [_rel("A_2020", 1, "Trust", "Use"), _rel("A_2020", 2, "Only A var", "Use"),
            _rel("B_2021", 1, "Trust", "Satisfaction"), _rel("B_2021", 2, "Limited knowledge", "Satisfaction")]
    cols = list(rels[0])
    conn.executemany(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [tuple(r[c] for c in cols) for r in rels])
    conn.commit()
    conn.close()
    db.save_variables([_var("Trust", "Trust in AI"), _var("Use", "Usage"), _var("Only A var", "Lonely Construct"),
                       _var("Satisfaction", "Satisfaction"),
                       _var("Limited knowledge", "Knowledge", status="suggested", polarity=-1),
                       _var("Ghost", "Ghost Construct")])   # an orphan already: no relationship uses it
    db.save_construct_families([{"name": "Lonely Construct", "family": "Lonely Family", "family_status": "confirmed"},
                                {"name": "Trust in AI", "family": "Attitudes", "family_status": "confirmed"}])
    return tmp_path


# ------------------------------------------------------------------ 1. cascade delete and orphans
def test_delete_paper_takes_its_orphans_and_keeps_shared_data(ndb):
    pre = cleanup.delete_preview("A_2020")
    # Only A var, Usage's "Use" and the old Ghost go; Trust is shared with B_2021
    assert (pre["relationships"], pre["variables"]) == (2, 3), pre
    assert pre["constructs"] == 3 and pre["families"] == 1, pre   # Lonely, Usage, Ghost / Lonely Family
    res = db.delete_paper("A_2020", ndb / "papers", ndb / "deleted")
    left = db.list_variables()
    assert var_key("Trust", "m") in left and var_key("Only A var", "m") not in left
    assert var_key("Ghost", "m") not in left
    names = {c["name"] for c in db.list_constructs()}
    assert "Lonely Construct" not in names and "Trust in AI" in names
    assert "Lonely Family" not in db.family_names() and "Attitudes" in db.family_names()
    assert res["variables"] == 3 and res["backup"] and Path(res["backup"]).exists()
    # the backup still has the deleted paper
    import sqlite3
    with sqlite3.connect(res["backup"]) as b:
        assert b.execute("SELECT COUNT(*) FROM papers WHERE citekey = 'A_2020'").fetchone()[0] == 1
    # every saved variable is now used by a relationship: the counts of all tabs match
    assert set(db.list_variables()) == {v["var_key"] for v in norm_review.collect_variables(db.list_relationships())}


def test_purge_orphans_makes_counts_match(ndb):
    assert cleanup.counts(cleanup.find_orphans()) == {"variables": 1, "constructs": 1, "families": 0}
    res = cleanup.purge_orphans()
    assert res["variables"] == 1 and Path(res["backup"]).exists()
    assert cleanup.counts(cleanup.find_orphans()) == {"variables": 0, "constructs": 0, "families": 0}
    assert cleanup.purge_orphans()["backup"] is None   # nothing to do: no backup either


# ------------------------------------------------------------------ 2. baskets
def test_baskets():
    names = ["Trust in AI", "Satisfaction"]
    assert norm_review.classify({"raw_name": "Satisfaction", "construct": "Satisfaction", "polarity": 1,
                                 "status": "suggested"}, names) == ("A", [])
    basket, why = norm_review.classify({"raw_name": "Limited knowledge", "construct": "Knowledge", "polarity": -1,
                                        "status": "suggested"}, names)
    assert basket == "B" and {"reverse", "negative_word"} <= set(why)
    assert norm_review.classify({"raw_name": "Trust x Usage", "construct": "Trust in AI", "polarity": 1,
                                 "status": "suggested"}, names)[1] == ["compound"]
    assert norm_review.classify({"raw_name": "Price", "construct": "", "status": None}, names)[0] == "none"
    assert norm_review.classify({"raw_name": "Price", "construct": "Cost", "status": "confirmed"}, names)[0] == "done"
    assert set(norm_review.REASONS) == {"no_suggestion", "reverse", "negative_word", "new_name", "compound"}


# ------------------------------------------------------------------ 3. merge and keep apart
def test_merge_flips_polarity_and_keep_apart_is_remembered(ndb):
    db.save_variables([_var("AI trust", "AI Trust")])
    moved = db.merge_constructs("Satisfaction", "Trust in AI", flip=True)
    assert moved == 1
    v = db.list_variables()[var_key("Satisfaction", "m")]
    assert v["construct"] == "Trust in AI" and v["polarity"] == -1
    assert "Satisfaction" not in {c["name"] for c in db.list_constructs()}
    rows = [{"name": "Trust in AI", "merge_into": None}, {"name": "AI Trust", "merge_into": None},
            {"name": "Usage", "merge_into": None}]
    pairs = norm_review.merge_candidates(rows, norm_store.distinct_pairs())
    assert [(p["a"]["name"], p["b"]["name"]) for p in pairs] == [("Trust in AI", "AI Trust")]
    norm_store.keep_apart("AI Trust", "trust in ai")
    assert Path(norm_store.store_path()).exists() and Path(norm_store.store_path()).name == "norm_norm.db"
    assert norm_review.merge_candidates(rows, norm_store.distinct_pairs()) == []
    norm_store.forget_pair("Trust in AI", "AI Trust")
    assert len(norm_review.merge_candidates(rows, norm_store.distinct_pairs())) == 1


# ------------------------------------------------------------------ 4. AppTest
def _app():
    from test_app_v2 import _app as make
    return make()


def _open(view):
    from test_app_v2 import _goto
    at = _app().run()
    at.session_state["v2_lang"] = EN
    at.session_state["v2_norm_view"] = view
    _goto(at, "normalize")
    assert not at.exception, [e.value for e in at.exception]
    return at


def _texts(at):
    from test_app_v2 import _texts as tx
    return tx(at)


def test_focus_card_confirm_and_next(ndb):
    at = _open("assign")
    assert "Limited knowledge" in _texts(at)
    assert V2_TEXT[EN]["nm_reason_negative_word"] in _texts(at)
    # the polarity sentence names the variable and the construct
    assert "LESS **Knowledge**" in "\n".join(str(i.value) for i in at.info)
    at.button(key="nm_b_confirm").click().run()
    v = db.list_variables()[var_key("Limited knowledge", "m")]
    assert v["status"] == "confirmed" and v["polarity"] == -1 and v["construct"] == "Knowledge"


def test_merge_dialog_and_keep_apart(ndb):
    db.save_variables([_var("AI trust", "AI Trust")])
    at = _open("merge")
    assert "Trust in AI" in _texts(at) and "AI Trust" in _texts(at)
    at.button(key="nm_keep_apart").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert norm_review.merge_candidates(
        [{"name": "Trust in AI"}, {"name": "AI Trust"}], norm_store.distinct_pairs()) == []
    norm_store.forget_pair("Trust in AI", "AI Trust")
    at = _open("merge")
    at.button(key="nm_into_a").click().run()      # dialog opens
    assert not at.exception, [e.value for e in at.exception]
    assert at.radio(key="nm_merge_dir")                # the dialog asks about the direction ("same" first)
    assert at.button(key="nm_merge_go")
    # (a click inside an st.dialog reruns only the dialog in the browser; AppTest reruns the whole
    # script, where the dialog is closed, so the merge itself is tested in the test above)


def test_family_card_and_orphan_button(ndb):
    at = _open("families")
    assert "Attitudes" in _texts(at)
    ok_buttons = [b for b in at.button if (b.key or "").startswith("fam_ok_")]
    assert ok_buttons
    at = _open("assign")
    at.button(key="nm_orphans").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert var_key("Ghost", "m") not in db.list_variables()


def test_ai_job_in_background_does_not_lock_the_cards(ndb, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    stop = threading.Event()
    worker = threading.Thread(target=stop.wait, daemon=True)
    worker.start()
    try:
        at = _app().run()
        at.session_state["v2_lang"] = EN
        at.session_state["v2_norm_view"] = "assign"
        at.session_state["job"] = {"kind": "analysis", "citekey": "B_2021", "thread": worker, "queue": queue.Queue(),
                                   "started_at": time.time(), "log": []}
        from test_app_v2 import _goto
        _goto(at, "normalize")
        assert not at.exception, [e.value for e in at.exception]
        assert at.button(key="nm_ai").disabled              # AI button locked
        assert V2_TEXT[EN]["nm_ai_locked"] in _texts(at)
        assert not at.button(key="nm_b_confirm").disabled   # the focus card still works
        at.button(key="nm_b_confirm").click().run()
        assert db.list_variables()[var_key("Limited knowledge", "m")]["status"] == "confirmed"
        assert at.session_state["job"] is not None          # the job was not touched
    finally:
        stop.set()


# ------------------------------------------------------------------ 5. "?" help on every page
@pytest.mark.parametrize("lang", list(V2_TEXT))
def test_every_page_has_a_help_button_with_its_text(ndb, lang):
    from test_app_v2 import PAGES, _goto
    at = _app().run()
    at.session_state["v2_lang"] = lang
    for page in PAGES:
        at = _goto(at, page)
        assert not at.exception, (page, [e.value for e in at.exception])
        first_line = V2_TEXT[lang]["help_page_" + page].split(chr(10))[0]
        assert first_line in _texts(at), (lang, page)
