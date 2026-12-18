"""Tests for step 3c: construct families, synonym merges and interaction terms. No real AI call.

Run from the project root:
    python tests/test_families.py
Made-up data:
  P1 2020  Wayfinding access -> Picking time (negative)       picking time = Picking Time (+1)
  P1 2020  Wayfinding access -> Refund rate (not significant)  refund rate = Refund Rate (+1)
  P2 2023  Training -> Coding time (negative)                  coding time = Coding Time (+1)
  P2 2023  Wayfinding access × Experience -> Picking time (interaction, role written as "direct")
Families: Picking Time and Coding Time -> Work Efficiency (-1); Refund Rate -> Service Quality (-1);
Technology -> AI Adoption (+1); Training stays without a family.
Expected at family level: AI Adoption -> Work Efficiency positive (two flips), the interaction
row is a moderation of AI Adoption -> Work Efficiency by Worker Experience and is not counted.
"""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
import core.normalize as nz  # noqa: E402
from core import gap_map as gm  # noqa: E402
from core import graph as gr  # noqa: E402
from core.schema import FamilySuggestion, FamilySuggestionList  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def rel(citekey, row, iv, ivm, dv, dvm, form, role="direct", moderator=None):
    return {"citekey": citekey, "row_no": row, "iv": iv, "iv_measure": ivm, "dv": dv, "dv_measure": dvm,
            "functional_form": form, "structural_role": role, "moderator": moderator, "mediator": None,
            "estimator": "OLS", "is_main_or_robustness": "main", "relation_type": "causal", "page": 2,
            "quote": f"q {citekey} {row}", "verify_status": "VERIFIED", "approved": 1, "hypothesis_id": "NA"}


RELS = [
    rel("P1_2020", 1, "Wayfinding access", "1 = treatment", "Picking time", "seconds", "linear_negative"),
    rel("P1_2020", 2, "Wayfinding access", "1 = treatment", "Refund rate", "%", "not_significant"),
    rel("P2_2023", 1, "Training", "hours", "Coding time", "minutes", "linear_negative"),
    rel("P2_2023", 2, "Wayfinding access × Experience", "interaction", "Picking time", "seconds", "linear_negative"),
]


def var(name, measure, construct, polarity=1):
    return {"var_key": nz.var_key(name, measure), "raw_name": name, "measure": measure, "construct": construct,
            "polarity": polarity, "status": "confirmed", "source": "user"}


VARS = [var("Wayfinding access", "1 = treatment", "Technology"), var("Picking time", "seconds", "Picking Time"),
        var("Refund rate", "%", "Refund Rate"), var("Training", "hours", "Training"),
        var("Coding time", "minutes", "Coding Time"), var("Experience", "", "Worker Experience")]
FAMS = {"picking time": {"family": "Work Efficiency", "polarity": -1},
        "coding time": {"family": "Work Efficiency", "polarity": -1},
        "refund rate": {"family": "Service Quality", "polarity": -1},
        "technology": {"family": "AI Adoption", "polarity": 1},
        "worker experience": {"family": "Experience", "polarity": 1}}


def test_interaction():
    check("1a. split 'A × B'", nz.split_interaction("Treatment × Experience") == ["Treatment", "Experience"])
    check("1b. split 'A x B' (spaces needed)", nz.split_interaction("Treatment x Lower_Skilled") == ["Treatment", "Lower_Skilled"]
          and nz.split_interaction("Max delay") == ["Max delay"] and nz.split_interaction("Team vs. AI") == ["Team vs. AI"])
    keys = {v["var_key"] for v in nz.collect_variables(RELS)}
    check("1c. the interaction term itself is not collected as a variable",
          not any("×" in k for k in keys), str(keys))
    check("1d. its first part is not duplicated when used alone elsewhere",
          sum(k.startswith("wayfinding access|") for k in keys) == 1, str(keys))
    only = nz.collect_variables([rel("X", 1, "Price × Brand", "interaction", "Sales", "units", "linear_positive")])
    check("1e. parts are collected when they appear nowhere else (Price as IV, Brand as moderator)",
          {(v["raw_name"], v["roles"]) for v in only} == {("Price", "IV"), ("Brand", "moderator"), ("Sales", "DV")},
          str([(v["raw_name"], v["roles"]) for v in only]))
    vmap = {v["var_key"]: v for v in VARS}
    tests, skipped = gr.build_tests(RELS, vmap)
    t = next(t for t in tests if t["row_no"] == 2 and t["citekey"] == "P2_2023")
    check("1f. interaction row: X = Technology, moderator = Worker Experience, role moderation",
          (t["x"], t["y"], t["role"], t["moderators"]) == ("Technology", "Picking Time", "moderation",
                                                           ["Worker Experience"]), str(t))
    check("1g. nothing skipped", not skipped, str(skipped))


def test_family_level():
    vmap = {v["var_key"]: v for v in VARS}
    tests, _ = gr.build_tests(RELS, vmap, families=FAMS)
    t1 = tests[0]
    check("2a. Technology -> Picking Time (negative) = AI Adoption -> Work Efficiency (+)",
          (t1["x"], t1["y"], t1["sign"], t1["x_construct"], t1["y_construct"])
          == ("AI Adoption", "Work Efficiency", "+", "Technology", "Picking Time"), str(t1))
    t3 = next(t for t in tests if t["citekey"] == "P2_2023" and t["row_no"] == 1)
    check("2b. construct without a family stays as itself and is flagged",
          t3["x"] == "Training" and t3["no_family"] == ["Training"] and t3["sign"] == "+", str(t3))
    t4 = next(t for t in tests if t["citekey"] == "P2_2023" and t["row_no"] == 2)
    check("2c. moderators shown at family level too", t4["moderators"] == ["Experience"], str(t4["moderators"]))
    cells, rows, cols = gm.build_cells(tests)
    c = cells[("AI Adoption", "Work Efficiency")]
    check("2d. AI Adoption -> Work Efficiency: 1 counted test, positive, moderation kept",
          (c["n"], c["status"], c["moderators"]) == (1, "positive", {"Experience"}), str((c["n"], c["status"])))
    check("2e. family grid: Training -> Work Efficiency now shares a column with AI Adoption",
          cells[("Training", "Work Efficiency")]["n"] == 1 and cols == ["Work Efficiency", "Service Quality"], str(cols))
    base, _ = gr.build_tests(RELS, vmap)
    check("2f. construct level unchanged (no families argument)",
          base[0]["y"] == "Picking Time" and base[0]["sign"] == "-" and base[0]["no_family"] == [])


def test_merges_and_ai():
    check("3a. merge chains are followed", nz.resolve_merges({"A": "B", "B": "C"}) == {"A": "C", "B": "C"})
    check("3b. cycles and self merges dropped", nz.resolve_merges({"A": "B", "B": "A", "C": "c"}) == {})
    cons = [{"name": "Willingness State", "definition": "d", "examples": "Willingness state"},
            {"name": "Willingness to Delegate", "definition": "", "examples": "Current willingness state"},
            {"name": "Picking Time", "definition": "", "examples": "Picking time"},
            {"name": "Coding Time", "definition": "", "examples": "Coding time"}]
    prompts = []

    def fake_ask(prompt, schema, **kw):
        prompts.append(prompt)
        if len(prompts) == 1:
            return FamilySuggestionList(items=[
                FamilySuggestion(construct_id=0, merge_into="", family="Delegation Willingness", family_polarity=1,
                                 family_definition="How much a worker is ready to hand tasks to AI."),
                FamilySuggestion(construct_id=1, merge_into="willingness state", family="delegation willingness",
                                 family_polarity=1)]), "openrouter", "m1"
        return FamilySuggestionList(items=[
            FamilySuggestion(construct_id=0, merge_into="Picking Time", family="Work Efficiency", family_polarity=-1),
            FamilySuggestion(construct_id=1, merge_into="Not In List", family="Work Efficiency", family_polarity=-3),
            FamilySuggestion(construct_id=9, family="Ghost", family_polarity=1)]), "openrouter", "m1"

    old = nz.FAMILY_BATCH
    nz.FAMILY_BATCH = 2
    try:
        rows, used = nz.suggest_families(cons, [], ask=fake_ask)
    finally:
        nz.FAMILY_BATCH = old
    by = {r["name"]: r for r in rows}
    check("3c. 2 calls of 2 constructs; the unknown id 9 ignored", len(prompts) == 2 and len(rows) == 4, str(len(rows)))
    check("3d. family spelling reused (case ignored)", by["Willingness to Delegate"]["family"] == "Delegation Willingness")
    check("3e. merge name matched to the dictionary spelling",
          by["Willingness to Delegate"]["merge_into"] == "Willingness State")
    check("3f. self merge dropped, unknown merge dropped",
          by["Picking Time"]["merge_into"] is None and by["Coding Time"]["merge_into"] is None,
          str((by["Picking Time"]["merge_into"], by["Coding Time"]["merge_into"])))
    check("3g. polarity reduced to +1 / -1; status suggested",
          by["Coding Time"]["family_polarity"] == -1 and all(r["family_status"] == "suggested" for r in rows))
    check("3h. 2nd call sees the family found in the 1st call and all names",
          "Delegation Willingness" in prompts[1] and '"Willingness State"' in prompts[1])
    check("3i. prompt sends examples and the definition", 'example variables="Picking time"' in prompts[1]
          and 'definition="d"' in prompts[0])


def test_db():
    path = Path(tempfile.mkdtemp()) / "old.db"
    c = sqlite3.connect(path)   # a database made before step 3c: constructs without the new columns
    c.execute("CREATE TABLE constructs (name TEXT PRIMARY KEY COLLATE NOCASE, definition TEXT, created_at TEXT)")
    c.execute("INSERT INTO constructs (name, definition) VALUES ('Picking Time', 'old def')")
    c.commit()
    c.close()
    db.DB_PATH = str(path)
    db.init_db()
    cols = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(constructs)")}
    check("4a. old database upgraded, old row kept", set(db.CONSTRUCT_EXTRA_COLUMNS) <= cols
          and db.list_constructs()[0]["definition"] == "old def", str(cols))
    db.save_variables([dict(v) for v in VARS])
    db.save_construct_families([
        {"name": "Picking Time", "family": "Work Efficiency", "family_polarity": -1, "family_status": "suggested",
         "family_source": "ai", "family_definition": "Output per unit of effort."},
        {"name": "Coding Time", "family": "Work Efficiency", "family_polarity": "-1", "family_status": "suggested"}])
    check("4b. suggested only: no family in use, map empty", db.list_families() == [] and db.family_map() == {})
    db.save_construct_families([{"name": "Picking Time", "family_status": "confirmed"},
                                {"name": "Coding Time", "family": "Work Efficiency", "family_status": "confirmed"}])
    fams = db.list_families()
    check("4c. confirmed: family listed with its definition and 2 members",
          len(fams) == 1 and fams[0]["n_constructs"] == 2 and fams[0]["definition"] == "Output per unit of effort.",
          str(fams))
    check("4d. family map with polarity", db.family_map().get("coding time") == {"family": "Work Efficiency",
                                                                                 "polarity": -1})
    check("4e. rename family", db.rename_family("Work Efficiency", "Efficiency") == "renamed"
          and db.family_map()["picking time"]["family"] == "Efficiency")
    db.save_construct_families([{"name": "Refund Rate", "family": "Performance", "family_status": "confirmed"}])
    check("4f. rename onto an existing family merges", db.rename_family("Efficiency", "performance") == "merged"
          and {f["name"] for f in db.list_families()} == {"Performance"})
    db.save_construct_families([{"name": "Training", "merge_into": "Coding Time"}])
    check("4g. merging a construct moves its variables and repoints suggestions",
          db.rename_construct("Coding Time", "Picking Time") == "merged"
          and db.list_variables()[nz.var_key("Coding time", "minutes")]["construct"] == "Picking Time"
          and next(c for c in db.list_constructs() if c["name"] == "Training")["merge_into"] == "Picking Time")
    ex = next(c for c in db.list_constructs() if c["name"] == "Picking Time")["examples"]
    check("4h. examples list the raw names", ex == "Coding time, Picking time", ex)


def add_data():
    conn = db.get_connection()
    for key, year in (("P1_2020", 2020), ("P2_2023", 2023)):
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES (?, ?, ?)", (key, key + ".pdf", year))
    for r in RELS:
        conn.execute(f"INSERT INTO relationships ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    conn.commit()
    conn.close()
    db.save_variables([dict(v) for v in VARS])
    rows = [{"name": n.title() if n != "worker experience" else "Worker Experience", **{
        "family": f["family"], "family_polarity": f["polarity"], "family_status": "suggested", "family_source": "ai"}}
        for n, f in FAMS.items()]
    rows.append({"name": "Training", "merge_into": "Technology", "family_status": "suggested"})
    db.save_construct_families(rows)


def test_app():
    from streamlit.testing.v1 import AppTest
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    add_data()
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=120).run()
    check("5a. app runs", not at.exception, str([e.value for e in at.exception]))
    summ = [m.value for m in at.markdown if "đã xác nhận nhóm" in m.value]
    check("5b. family summary: 6 constructs, 6 suggested (one is a merge), 0 families in use",
          summ and summ[0].startswith("**6** khái niệm") and "💡 6 có gợi ý" in summ[0] and "**0** nhóm" in summ[0],
          str(summ))
    at.radio(key="gm_level").set_value("family").run()
    check("5c. family level without confirmed families -> message",
          any("Chưa có nhóm nào được xác nhận" in i.value for i in at.info))
    at.button(key="fm_confirm_all").click().run()
    check("5d. confirm all: no error", not at.exception, str([e.value for e in at.exception]))
    names = {c["name"] for c in db.list_constructs()}
    check("5e. Training merged into Technology (its variable moved)", "Training" not in names
          and db.list_variables()[nz.var_key("Training", "hours")]["construct"] == "Technology", str(names))
    check("5f. families confirmed", {f["name"] for f in db.list_families()} ==
          {"AI Adoption", "Work Efficiency", "Service Quality", "Experience"}, str(db.list_families()))
    summ = [m.value for m in at.markdown if "kiểm định ·" in m.value]
    check("5g. map at family level: 3 counted tests, 2 pairs, 3 families",
          summ and summ[0].startswith("**3** kiểm định · **2** cặp") and "**3** nhóm" in summ[0], str(summ))
    sel = next(s for s in at.selectbox if s.key and s.key.startswith("gm_pick_"))
    sel.select("AI Adoption → Work Efficiency").run()
    counts = [m.value for m in at.markdown if "kiểm định (dương" in m.value]
    check("5h. pair details: 2 tests, both positive after the flips (Training merged into Technology)",
          counts and counts[0].startswith("2 kiểm định (dương 2, âm 0"), str(counts))
    at.radio(key="gm_level").set_value("construct").run()
    summ = [m.value for m in at.markdown if "kiểm định ·" in m.value]
    check("5i. back to construct level", summ and "khái niệm" in summ[0] and not at.exception, str(summ))
    at.radio[0].set_value(list(at.radio[0].options)[2]).run()
    check("5j. Chinese: no error, family section translated", not at.exception
          and any("概念群組" in m.value for m in at.markdown), str([e.value for e in at.exception]))


def test_ai_jobs():
    """The two AI buttons run in a background job (like the paper analysis): fake Gemini."""
    import json
    import re
    import core.llm as llm
    from streamlit.testing.v1 import AppTest
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "jobs.db")
    db.init_db()
    conn = db.get_connection()
    conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES ('P1_2020', 'P1_2020.pdf', 2020)")
    for r in RELS[:2]:
        conn.execute(f"INSERT INTO relationships ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    conn.commit()
    conn.close()
    saved_env = {k: os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "OPENROUTER_API_KEY")}
    os.environ.update(GEMINI_API_KEY="fake", GEMINI_MODEL="gem-fake")
    os.environ.pop("OPENROUTER_API_KEY", None)
    real = (llm._gemini_generate, llm.time.sleep)
    llm.time.sleep = lambda s: None

    def broken(api_key, model, prompt, schema):
        raise RuntimeError("quota gone")

    def good(api_key, model, prompt, schema):
        ids = [(int(i), n) for i, n in re.findall(r'^(\d+)\. name="([^"]*)"', prompt, re.M)]
        if schema.__name__ == "ConstructSuggestionList":
            items = [{"var_id": i, "construct_name": n.title(), "polarity": 1, "is_new": True, "definition": "d"}
                     for i, n in ids]
        else:
            items = [{"construct_id": i, "family": "Fam", "family_polarity": -1, "family_definition": "fd"}
                     for i, n in ids]
        return json.dumps({"items": items})
    try:
        llm._gemini_generate = broken
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=120).run()
        at.button(key="nm_suggest").click().run()
        check("6a. AI error -> error message, nothing saved, page unlocked",
              any("quota gone" in e.value for e in at.error) and db.list_variables() == {}
              and at.session_state["job"] is None and not at.button(key="nm_suggest").disabled,
              str([e.value for e in at.error]))
        llm._gemini_generate = good
        at.button(key="nm_suggest").click().run()
        check("6b. success -> 3 suggestions saved by the job, success message, unlocked",
              len(db.list_variables()) == 3 and any("3/3" in m.value for m in at.success)
              and at.session_state["job"] is None, str([m.value for m in at.success]))
        at.button(key="nm_confirm_all").click().run()
        at.button(key="fm_suggest").click().run()
        cons = db.list_constructs()
        check("6c. family job: every construct gets a suggested family (-1)",
              cons and all(c["family"] == "Fam" and c["family_status"] == "suggested" and c["family_polarity"] == -1
                           for c in cons) and any("AI đã gợi ý cho 3/3 khái niệm" in m.value for m in at.success),
              str([(c["name"], c["family"]) for c in cons]))
        check("6d. no exception", not at.exception, str([e.value for e in at.exception]))
    finally:
        llm._gemini_generate, llm.time.sleep = real
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_interaction()
    test_family_level()
    test_merges_and_ai()
    test_db()
    test_app()
    test_ai_jobs()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
