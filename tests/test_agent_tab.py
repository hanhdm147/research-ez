"""Tests for step 6b-2 (💬 Chat for Gaps tab in ui/classic_tools.py): Streamlit AppTest with a fake LLM and a
temporary DB. No network.

Run from the project root:
    python -m pytest tests/test_agent_tab.py -q
"""

import ast
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import core.db as db  # noqa: E402
import core.llm as llm  # noqa: E402
from core.normalize import var_key  # noqa: E402
from core.schema import GapCardText, RouterAnswer  # noqa: E402

NAMES = {"Transp": "Transparency", "Tr": "Trust", "Eff": "Effort"}


def add_data(n_conflicts):
    """Pairs X -> Y with +, - and + direct rows from three papers: one type 1 gap each (a small
    library needs 3 papers before a conflict is reported, core/gaps_small.conflict_allowed)."""
    pairs = [("Transp", "Tr"), ("Transp", "Eff"), ("Tr", "Eff"), ("Eff", "Tr"), ("Tr", "Transp")][:n_conflicts]
    conn = db.get_connection()
    for i, form in enumerate(("linear_positive", "linear_negative", "linear_positive"), start=1):
        key = f"P{i}_2020"
        conn.execute("INSERT INTO papers (citekey, pdf_filename, year) VALUES (?, ?, 2020)", (key, key + ".pdf"))
        for n, (x, y) in enumerate(pairs, start=1):
            conn.execute("INSERT INTO relationships (citekey, row_no, iv, iv_measure, dv, dv_measure, functional_form, "
                         "structural_role, page, quote, approved, verify_status, estimator, is_main_or_robustness, "
                         "relation_type) VALUES (?, ?, ?, 'm', ?, 'm', ?, 'direct', 3, ?, 1, 'VERIFIED', 'OLS', "
                         "'main', 'causal')", (key, n, x, y, form, f"Finding {i}.{n}."))
    conn.commit()
    conn.close()
    db.save_variables([{"var_key": var_key(n, "m"), "raw_name": n, "measure": "m", "construct": c, "polarity": 1,
                        "status": "confirmed", "source": "user", "ai_definition": ""} for n, c in NAMES.items()])


class Fake:
    def __init__(self):
        self.calls, self.route, self.down = [], RouterAnswer(x="Transparency", y="Trust"), False

    def __call__(self, prompt, schema, **kwargs):
        self.calls.append(schema.__name__)
        if self.down:
            raise llm.LLMUnavailable("down")
        if schema is RouterAnswer:
            return self.route, "Fake", "fake"
        n = self.calls.count("GapCardText")
        return GapCardText(title=f"Title {n}", description="Desc.", research_question="Why?"), "Fake", "fake"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "app.db"))
    db.init_db()
    fake = Fake()
    monkeypatch.setattr(llm, "ask_json", fake)
    import core.agent as agent_mod           # the fake card text does not name X and Y: skip only the
    check = agent_mod.check_draft            # pair check (tested in test_agent.py); one card per pair stays
    monkeypatch.setattr(agent_mod, "check_draft", lambda d, c, g=None: check(d, c, None))
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key-for-tests")
    import core.openrouter_models as orm     # the sidebar lists models and quota: no network here
    monkeypatch.setattr(orm, "list_free_models", lambda *a, **k: [])
    monkeypatch.setattr(orm, "free_quota", lambda *a, **k: None)

    def run():
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "ui/classic_tools.py"), default_timeout=90).run()
        assert not at.exception, [e.value for e in at.exception]
        return at
    return run, fake


def click(at, key):
    at.button(key=key).click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def ask(at, question="What about Transparency and Trust?"):
    at.text_area(key="ag_q").input(question).run()
    return click(at, "ag_ask")


def has_button(at, key):
    return any(b.key == key for b in at.button)


def test_tab_without_data_or_question(app):
    run, fake = app
    at = run()
    assert has_button(at, "ag_ask") and not has_button(at, "ag_approve") and fake.calls == []
    assert not Path(db.DB_PATH).with_name("agent_checkpoints.db").exists()


def test_empty_question_calls_nothing(app):
    run, fake = app
    at = click(run(), "ag_ask")
    assert any("câu hỏi" in w.value for w in at.warning) and fake.calls == []


def test_ask_review_and_save(app):
    run, fake = app
    add_data(4)
    at = ask(run())
    assert fake.calls == ["RouterAnswer"] + ["GapCardText"] * 3 and db.list_approved_gaps() == []
    assert any("Thẻ 1/3" in m.value for m in at.markdown)
    click(at, "ag_approve")
    assert [g["title"] for g in db.list_approved_gaps()] == ["Title 1"]
    title = next(t for t in at.text_input if t.key and t.key.startswith("ag_title_"))
    title.input("My own title").run()
    click(at, "ag_approve")
    saved = {g["title"]: g["status"] for g in db.list_approved_gaps()}
    assert saved == {"Title 1": "approved", "My own title": "edited"}
    click(at, "ag_reject")                       # card 3 -> the 4th gap takes its place
    assert fake.calls.count("GapCardText") == 4 and has_button(at, "ag_approve")
    click(at, "ag_reject")
    assert not has_button(at, "ag_approve") and len(db.list_approved_gaps()) == 2
    assert any("đã xem xong" in s.value.lower() for s in at.success)


def test_empty_field_is_refused(app):
    run, _ = app
    add_data(1)
    at = ask(run())
    next(t for t in at.text_input if t.key and t.key.startswith("ag_title_")).input("  ").run()
    click(at, "ag_approve")
    assert any("không được để trống" in e.value for e in at.error) and db.list_approved_gaps() == []


def test_pending_card_comes_back_in_a_new_session(app):
    run, fake = app
    add_data(1)
    ask(run())
    n = len(fake.calls)
    at = run()                                   # the app was closed and opened again
    assert has_button(at, "ag_approve") and len(fake.calls) == n
    click(at, "ag_approve")
    assert len(db.list_approved_gaps()) == 1


def test_clarify_then_cards(app):
    run, fake = app
    add_data(1)
    fake.route = RouterAnswer(keywords=["finding"])
    at = ask(run(), "What is missing here?")
    form_button = next(b for b in at.button if (b.key or "").startswith("ag_clarify_go_"))
    form_button.click().run()
    assert not at.exception and has_button(at, "ag_approve")


def test_not_found_and_unsupported(app):
    run, fake = app
    add_data(1)
    fake.route = RouterAnswer(gap_types=[7], x="Trust")
    at = ask(run())
    assert any("Loại gap 7" in i.value for i in at.info) and not has_button(at, "ag_approve")
    fake.route = RouterAnswer(gap_types=[5], x="Trust")
    at = ask(at, "Which measures are missing for Trust?")
    assert any("Không tìm thấy gap" in i.value for i in at.info)


def test_quick_openalex_check_lists_top_hits_with_ranking(app, monkeypatch):
    """FB-19 (B4): no automatic critic; one click lists the top 5 OpenAlex works, with FB-33 badges."""
    import core.novelty as nv
    run, fake = app
    add_data(1)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-key-for-tests")

    def fake_search(client, queries, known):
        found = [{"title": f"Outside {i}", "year": 2024, "journal": "Tourism Management", "doi": f"10.1/{i}",
                  "abstract": "text", "rank": {"abdc": "A*", "lists": ["Tourism top"], "ssci": True}}
                 for i in range(1, 8)]
        return {"found": found}
    monkeypatch.setattr(nv, "search", fake_search)
    at = ask(run())
    n_llm = len(fake.calls)
    btn = next(b for b in at.button if (b.key or "").startswith("ag_qc_"))
    btn.click().run()
    assert not at.exception and len(fake.calls) == n_llm          # no LLM call
    lines = [m.value for m in at.markdown if "Outside" in m.value]
    assert len(lines) == 5 and all("ABDC A*" in x and "SSCI" in x for x in lines)


def test_missing_openalex_key_is_explained(app, monkeypatch):
    run, _ = app
    add_data(1)
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    at = ask(run())
    next(b for b in at.button if (b.key or "").startswith("ag_qc_")).click().run()
    assert any("OpenAlex API key" in c.value for c in at.caption)


def test_llm_down_is_reported(app):
    run, fake = app
    add_data(1)
    fake.down = True
    at = ask(run())
    assert any("AI không trả lời" in w.value for w in at.warning) and db.list_approved_gaps() == []


def test_unexpected_error_is_shown_and_unlocks(app, monkeypatch):
    run, _ = app
    add_data(1)
    at = run()
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: 1 / 0)
    at = ask(at)
    assert any("Agent gặp lỗi" in e.value for e in at.error) and not at.button(key="ag_ask").disabled


def test_cell_button_opens_the_chat_without_calling_the_ai(app):
    run, fake = app
    add_data(1)
    at = run()
    next(s for s in at.selectbox if s.key and s.key.startswith("gm_pick_")).select("Transparency → Trust").run()
    click(at, "ag_cell")
    assert "Transparency → Trust" in at.text_area(key="ag_q").value and fake.calls == []
    assert at.session_state["main_tab"] == "💬 Chat Tìm Gap"
    click(at, "ag_ask")
    assert has_button(at, "ag_approve")


@pytest.mark.parametrize("lang", [1, 2])
def test_other_languages(app, lang):
    run, _ = app
    add_data(1)
    at = ask(run())
    at.radio[0].set_value(list(at.radio[0].options)[lang]).run()
    assert not at.exception and has_button(at, "ag_approve")
    click(at, "ag_approve")
    assert len(db.list_approved_gaps()) == 1


def test_every_string_exists_in_three_languages():
    source = (ROOT / "ui/classic_tools.py").read_text(encoding="utf-8")
    texts = ast.literal_eval(re.search(r"^AGENT_TEXT = (\{.*?^\})", source, re.S | re.M).group(1))
    assert len(texts) == 3
    keys = [set(t) for t in texts.values()]
    assert keys[0] == keys[1] == keys[2]
    for k in keys[0]:
        fields = {frozenset(re.findall(r"\{(\w+)\}", t[k])) for t in texts.values()}
        assert len(fields) == 1 and all(t[k].strip() for t in texts.values()), k
    for used in re.findall(r"""text\["(ag_\w+)"\]""", source):
        assert used in keys[0], used
    assert os.path.exists(ROOT / "core" / "agent.py")
