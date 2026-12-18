"""Tests for step 3 v2 (variable normalization). No real AI call: the AI is faked.

Run from the project root:
    python tests/test_normalize.py
Checks:
  1. collecting variables from approved relationships (moderators split, measures kept apart)
  2. the prompt; suggest_constructs (batches, dictionary spelling, polarity, bad answers)
  3. core/llm.ask_json: OpenRouter answer, JSON mode refused, retry, fallback to Gemini, all fail
  4. database: variables saved / updated, dictionary filled on confirm, rename and merge
  5. ui/classic_tools.py (AppTest): empty state, AI suggestions saved, "confirm all", dictionary shown
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import core.db as db  # noqa: E402
import core.llm as llm  # noqa: E402
import core.normalize as nm  # noqa: E402
from core.schema import ConstructSuggestion, ConstructSuggestionList  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


REL = dict(hypothesis_id="NA", relation_type="causal", functional_form="linear_negative", estimator="OLS",
           is_main_or_robustness="main", page=1, approved=1)
RELS = [
    dict(REL, citekey="Knight_2026", row_no=1, iv="Wayfinding technology access", iv_measure="1 = treatment",
         dv="Batch picking time", dv_measure="seconds per batch", moderator=None, mediator=None,
         structural_role="direct", quote="the treatment reduces batch picking time by 53.5 seconds"),
    dict(REL, citekey="Knight_2026", row_no=2, iv="Wayfinding technology access", iv_measure="1 = treatment",
         dv="Batch picking time", dv_measure="seconds per batch",
         moderator="Experience x Lower Skilled (batches before x skill above median)", mediator=None,
         structural_role="moderation", quote="more pronounced among those with lower skill"),
    dict(REL, citekey="Kim_2023", row_no=1, iv="Algorithm type", iv_measure="data-rich vs inspector",
         dv="Batch picking time", dv_measure="minutes", moderator=None, mediator=None,
         structural_role="direct", quote="other measure of the same name"),
]


# ------------------------------------------------------------------ 1. collecting
def test_collect():
    check("1a. moderator split into parts, measure kept",
          nm.split_moderator("Experience x Lower Skilled (batches x skill)") ==
          [("Experience", "batches x skill"), ("Lower Skilled", "batches x skill")])
    check("1b. moderator without brackets", nm.split_moderator("Task complexity") == [("Task complexity", "")])
    check("1c. key ignores case and spaces", nm.var_key(" Batch  Picking time", "Seconds") == nm.var_key("batch picking time", "seconds"))
    vs = {(v["raw_name"], v["measure"]): v for v in nm.collect_variables(RELS)}
    check("1d. same name, different measure -> 2 variables (no jingle)",
          ("Batch picking time", "seconds per batch") in vs and ("Batch picking time", "minutes") in vs)
    tech = vs[("Wayfinding technology access", "1 = treatment")]
    check("1e. counted across relationships", tech["n_rels"] == 2 and tech["papers"] == "Knight_2026")
    check("1f. moderator parts are variables with role 'moderator'",
          vs[("Lower Skilled", "batches before x skill above median")]["roles"] == "moderator")
    check("1g. 6 distinct variables", len(vs) == 6, str(list(vs)))
    import pandas as pd
    from core.review import review_changes
    orig = pd.DataFrame({"ok": [False, False], "construct": ["A", "B"]}, index=["k1|", "k2|"])
    ed = orig.copy()
    ed.at["k2|", "ok"] = True
    check("1h. review_changes works with text keys (bug found in the browser)",
          review_changes(orig, ed, ["ok", "construct"]) == {"k2|": {"ok": True}})


# ------------------------------------------------------------------ 2. suggestions
def fake_ask(answers):
    """ask_json stand-in: answers[i] is a function(batch prompt) -> list of ConstructSuggestion."""
    calls = []

    def ask(prompt, schema, openrouter_models=None, gemini_models=None, on_status=None):
        calls.append(prompt)
        items = answers[len(calls) - 1](prompt)
        return ConstructSuggestionList(items=items), "FakeAI", "fake-model"
    return ask, calls


def test_suggest():
    variables = nm.collect_variables(RELS)
    prompt = nm.build_prompt(variables[:2], [{"name": "Service Efficiency", "definition": "speed of service"}])
    check("2a. prompt lists the dictionary and numbered variables",
          "- Service Efficiency: speed of service" in prompt and '0. name="' in prompt and '1. name="' in prompt)

    def answer_all(prompt):
        n = prompt.count('. name="')
        return [ConstructSuggestion(var_id=i, construct_name="service efficiency" if i == 0 else f"New {i}",
                                    polarity=-5 if i == 0 else 1, is_new=i != 0,
                                    definition="" if i == 0 else f"def {i}") for i in range(n)]
    ask, calls = fake_ask([answer_all])
    rows, used = nm.suggest_constructs(variables, [{"name": "Service Efficiency", "definition": ""}], ask=ask)
    check("2b. one call for 6 variables, a row for each", len(calls) == 1 and len(rows) == 6, f"{len(calls)} {len(rows)}")
    check("2c. dictionary spelling reused ('service efficiency' -> 'Service Efficiency')",
          rows[0]["construct"] == "Service Efficiency")
    check("2d. polarity kept to -1 / +1", rows[0]["polarity"] == -1 and rows[1]["polarity"] == 1)
    check("2e. saved as AI suggestion with its definition",
          rows[1]["status"] == "suggested" and rows[1]["source"] == "ai" and rows[1]["ai_definition"] == "def 1")
    check("2f. provider and model reported", used == ["FakeAI · fake-model"])

    many = [dict(v, var_key=f"k{i}", raw_name=f"V{i}") for i, v in enumerate(variables * 15)][:90]
    ask, calls = fake_ask([answer_all] * 3)
    rows, _ = nm.suggest_constructs(many, [], ask=ask)
    check("2g. 90 variables -> 3 calls of 40/40/10", len(calls) == 3 and len(rows) == 90 and
          [c.count('. name="') for c in calls] == [40, 40, 10])

    ask, _ = fake_ask([lambda p: [ConstructSuggestion(var_id=99, construct_name="X", polarity=1, is_new=True),
                                  ConstructSuggestion(var_id=0, construct_name="  ", polarity=1, is_new=True),
                                  ConstructSuggestion(var_id=1, construct_name="Trust", polarity=1, is_new=True)]])
    rows, _ = nm.suggest_constructs(variables, [], ask=ask)
    check("2h. bad var_id and empty construct ignored", [r["construct"] for r in rows] == ["Trust"])


# ------------------------------------------------------------------ 3. llm.ask_json
class Resp:
    def __init__(self, status, data=None, text="", headers=None):
        self.status_code, self._data, self.text, self.headers = status, data, text or json.dumps(data or {}), headers or {}

    def json(self):
        return self._data


def answer(content, model="m:free"):
    return Resp(200, {"model": model, "choices": [{"message": {"content": content}}]})


GOOD = json.dumps({"items": [{"var_id": 0, "construct_name": "Trust", "polarity": 1, "is_new": True, "definition": "d"}]})


def with_fakes(post_answers, gemini=None):
    sent = []

    def post(url, body, api_key):
        sent.append(json.loads(json.dumps(body)))
        return post_answers[len(sent) - 1]
    llm._post = post
    llm._gemini_generate = gemini or (lambda key, model, prompt, schema: (_ for _ in ()).throw(RuntimeError("no gemini")))
    llm.time.sleep = lambda s: None
    return sent


def test_llm():
    os.environ["OPENROUTER_API_KEY"], os.environ["GEMINI_API_KEY"] = "or-key", "gm-key"
    real = (llm._post, llm._gemini_generate, llm.time.sleep)
    try:
        sent = with_fakes([answer("```json\n" + GOOD + "\n```", "a:free")])
        ans, prov, model = llm.ask_json("q", ConstructSuggestionList, ["a:free", "paid-model", "b:free"])
        check("3a. OpenRouter answer parsed (code fences removed)", ans.items[0].construct_name == "Trust"
              and (prov, model) == ("OpenRouter", "a:free"))
        check("3b. only ':free' models sent", sent[0]["models"] == ["a:free", "b:free"])
        sent = with_fakes([Resp(400, text="response_format not supported"), answer(GOOD)])
        llm.ask_json("q", ConstructSuggestionList, ["a:free"])
        check("3c. JSON mode refused -> asked again without it",
              "response_format" in sent[0] and "response_format" not in sent[1])
        sent = with_fakes([Resp(429, text="busy"), answer(GOOD)])
        ans, _, _ = llm.ask_json("q", ConstructSuggestionList, ["a:free"])
        check("3d. 429 once -> retried", len(sent) == 2 and ans.items[0].construct_name == "Trust")
        with_fakes([answer("not json"), answer("{}")], gemini=lambda k, m, p, s: GOOD)
        ans, prov, model = llm.ask_json("q", ConstructSuggestionList, ["a:free"], ["gem-1"])
        check("3e. bad OpenRouter answers -> Gemini", (prov, model) == ("Gemini", "gem-1"))
        with_fakes([Resp(401, text="bad key")])
        try:
            llm.ask_json("q", ConstructSuggestionList, ["a:free"], ["gem-1"])
            check("3f. all fail -> LLMUnavailable", False)
        except llm.LLMUnavailable as e:
            check("3f. all fail -> LLMUnavailable with both reasons", "401" in str(e) and "Gemini" in str(e), str(e))
        os.environ.pop("OPENROUTER_API_KEY")
        with_fakes([], gemini=lambda k, m, p, s: GOOD)
        _, prov, _ = llm.ask_json("q", ConstructSuggestionList, ["a:free"], ["gem-1"])
        check("3g. no OpenRouter key -> straight to Gemini", prov == "Gemini")
    finally:
        llm._post, llm._gemini_generate, llm.time.sleep = real
        os.environ.pop("OPENROUTER_API_KEY", None)
        os.environ.pop("GEMINI_API_KEY", None)


# ------------------------------------------------------------------ 4. database
def add_relationships(rels):
    conn = db.get_connection()
    for r in rels:
        if not conn.execute("SELECT 1 FROM papers WHERE citekey = ?", (r["citekey"],)).fetchone():
            conn.execute("INSERT INTO papers (citekey, pdf_filename) VALUES (?, ?)", (r["citekey"], r["citekey"] + ".pdf"))
        cols = [c for c in r if c != "id"]
        conn.execute(f"INSERT INTO relationships ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                     [r[c] for c in cols])
    conn.commit()
    conn.close()


def test_db():
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "t.db")
    db.init_db()
    add_relationships(RELS + [dict(RELS[0], row_no=9, approved=0, iv="Not approved var")])
    check("4a. approved_relationships skips unapproved rows", len(db.approved_relationships()) == 3)
    db.save_variables([{"var_key": "a|", "raw_name": "A", "measure": "", "construct": "Trust", "polarity": 1,
                        "status": "suggested", "source": "ai", "ai_definition": "belief in others"}])
    check("4b. suggested row saved, dictionary not touched yet",
          db.list_variables()["a|"]["construct"] == "Trust" and db.list_constructs() == [])
    db.save_variables([{"var_key": "a|", "status": "confirmed", "construct": "Trust", "ai_definition": "belief in others"}])
    check("4c. confirm -> construct added with the AI definition",
          [{k: c[k] for k in ("name", "definition", "n_variables")} for c in db.list_constructs()]
          == [{"name": "Trust", "definition": "belief in others", "n_variables": 1}],
          str(db.list_constructs()))
    db.save_variables([{"var_key": "b|", "raw_name": "B", "construct": "trust", "polarity": -1, "status": "confirmed"}])
    check("4d. same construct in another case is not duplicated; counted",
          [(c["name"], c["n_variables"]) for c in db.list_constructs()] == [("Trust", 2)])
    check("4e. polarity -1 kept", db.list_variables()["b|"]["polarity"] == -1)
    check("4f. rename", db.rename_construct("Trust", "Institutional Trust") == "renamed"
          and {v["construct"] for v in db.list_variables().values()} == {"Institutional Trust"})
    db.save_variables([{"var_key": "c|", "raw_name": "C", "construct": "Confidence", "status": "confirmed"}])
    check("4g. merge into an existing construct", db.rename_construct("Confidence", "institutional trust") == "merged"
          and [(c["name"], c["n_variables"]) for c in db.list_constructs()] == [("Institutional Trust", 3)],
          str(db.list_constructs()))
    check("4h. case-only rename", db.rename_construct("Institutional Trust", "Institutional TRUST") == "renamed"
          and db.list_constructs()[0]["name"] == "Institutional TRUST")
    db.set_construct_definition("institutional trust", "new definition")
    check("4i. definition saved", db.list_constructs()[0]["definition"] == "new definition")


# ------------------------------------------------------------------ 5. APP
def test_app():
    from streamlit.testing.v1 import AppTest
    db.DB_PATH = str(Path(tempfile.mkdtemp()) / "app.db")
    db.init_db()
    at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
    check("5a. no approved relationships -> clear message",
          any("Chưa có quan hệ nào được duyệt" in i.value for i in at.info) and not at.exception,
          str([e.value for e in at.exception]))
    add_relationships(RELS)
    os.environ["GEMINI_API_KEY"] = "test-key"
    real = nm.suggest_constructs

    def fake_suggest(variables, dictionary, openrouter_models=None, gemini_models=None, **kw):
        return [{"var_key": v["var_key"], "raw_name": v["raw_name"], "measure": v["measure"],
                 "construct": "Service Efficiency" if "picking" in v["raw_name"].lower() else "Other",
                 "polarity": -1 if "picking" in v["raw_name"].lower() else 1, "status": "suggested",
                 "source": "ai", "ai_definition": "how fast"} for v in variables], ["FakeAI · m"]
    nm.suggest_constructs = fake_suggest
    try:
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        summ = [m.value for m in at.markdown if "biến từ" in m.value]
        check("5b. summary: 6 variables, 6 without suggestion", summ and summ[0].startswith("**6** biến từ 3")
              and "⚪ 6" in summ[0], str(summ))
        at.button(key="nm_suggest").click().run()
        saved = db.list_variables()
        check("5c. suggestions saved for all 6", len(saved) == 6 and all(v["status"] == "suggested" for v in saved.values()))
        check("5d. success message names the AI", any("6/6" in s.value and "FakeAI" in s.value for s in at.success),
              str([s.value for s in at.success]))
        check("5e. button now says 0 new variables and is disabled", at.button(key="nm_suggest").disabled)
        at.button(key="nm_confirm_all").click().run()
        saved = db.list_variables()
        check("5f. confirm all -> confirmed; picking time polarity -1",
              all(v["status"] == "confirmed" for v in saved.values())
              and {v["polarity"] for v in saved.values() if "picking" in v["raw_name"].lower()} == {-1})
        check("5g. dictionary filled", {c["name"] for c in db.list_constructs()} == {"Service Efficiency", "Other"})
        check("5h. no error; export button present", not at.exception and
              any(b.label.startswith("📥 Xuất Excel") for b in at.get("download_button")),
              str([e.value for e in at.exception]))
    finally:
        nm.suggest_constructs = real
        os.environ.pop("GEMINI_API_KEY", None)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    test_collect()
    test_suggest()
    test_llm()
    test_db()
    test_app()
    print("\nALL PASSED" if not FAILED else f"\n{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1 if FAILED else 0)
