import pytest
from streamlit.testing.v1 import AppTest

from core import llm_speed_guard as speed, scout_agent as scout
from test_scout import tmp_db  # noqa: F401

IDEA = ("Tôi muốn tìm hiểu hiện tượng OIA không giải ngân sớm học bổng có ảnh hưởng "
        "như thế nào đến sức khỏe tinh thần của du học sinh")


@pytest.mark.parametrize("tier", ["primary", "backup", "fallback", "no_key"])
def test_oia_requires_confirmation(tmp_db, tier):
    calls = []
    class Client:
        cost_usd = 0
        @property
        def calls(self):
            return len(calls)
        def get(self, path, params=None):
            calls.append(params)
            return {"results": []}
    def plan(**kwargs):
        return scout.IdeaPlan(anchor="scholarship disbursement delay",
                              queries=["OIA tinh", "OIA sinh", "Tinh Sinh"],
                              acronym_interpretations={"OIA": "Office of International Affairs"})
    def fail(**kwargs):
        raise ValueError("unavailable")
    guard = None if tier == "no_key" else lambda *args: {
        "primary_call": plan if tier == "primary" else fail,
        "backup_call": plan if tier == "backup" else fail,
        "registry": speed.ModelCooldownRegistry(),
    }
    web = []
    graph = scout.build_graph("", client=Client(), checkpointer=scout.open_checkpointer(),
                              speed_models=guard, web_fetch=web.append, confirm_keywords=False)
    run = scout.new_run(IDEA, None, None, 0)
    result = scout.start(graph, run)
    assert calls == []
    pending = result["__pending__"]
    assert pending["kind"] == "keywords"
    assert pending["acronym_interpretations"]["OIA"] == "Office of International Affairs"
    assert not any(q in pending["options"] for q in ("OIA tinh", "OIA sinh", "Tinh Sinh"))
    query = "scholarship funding and postgraduate well-being"
    result = scout.resume_keywords(graph, run["thread_id"], [query])
    assert result["queries"] == [query]
    assert calls and {call["search"] for call in calls} == {query}
    assert web == []


def test_speed_guard_timeouts_and_hard_errors():
    reg = speed.ModelCooldownRegistry(clock=lambda: 0)
    attempts = []
    def primary(**kwargs):
        attempts.append(kwargs)
        raise TimeoutError()
    def backup(**kwargs):
        attempts.append(kwargs)
        raise RuntimeError("HTTP 403")
    run = lambda: speed.call_with_speed_guard(
        primary, lambda: None, backup_call=backup, tier_timeout_sec=20, backup_timeout_sec=15,
        registry=reg, reset_if_all_cooling=False)
    run()
    assert [kwargs["timeout"] for kwargs in attempts] == [20, 15]
    assert all(kwargs["disable_thinking"] for kwargs in attempts)
    assert reg.snapshot() == {("openrouter", "backup"): 300}
    run()
    assert reg.snapshot()[("gemini", "primary")] == 30


def test_picker_custom_edit(monkeypatch):
    from ui.v2 import page_scout
    submitted = []
    def job(*args, **kwargs):
        submitted.append((args[-1], kwargs["interpretations"]))
        page_scout.st.session_state[page_scout.JOB_KEY] = "test"
    monkeypatch.setattr(page_scout, "_start_job", job)
    at = AppTest.from_string("""
from ui.v2 import page_scout
page_scout._keyword_picker("sample", "", {
    "options": ["scholarship disbursement delay"],
    "acronym_interpretations": {"OIA": "Office of International Affairs"}})
""").run()
    assert not at.exception
    assert len(at.text_area) == 1
    at.checkbox(key="sc_query_sample_0").uncheck().run()
    assert at.text_area(key="sc_query_final_sample").value == ""
    at.text_area(key="sc_query_final_sample").set_value("scholarship disbursement delay\nmental health").run()
    assert at.checkbox(key="sc_query_sample_0").value
    at.checkbox(key="sc_query_sample_0").uncheck().run()
    assert at.text_area(key="sc_query_final_sample").value == "mental health"
    at.text_area(key="sc_query_final_sample").set_value("OIA student funding\nmental health")
    at.text_input(key="sc_acronym_sample_OIA").set_value("International Office")
    at.button(key="sc_kw_confirm").click().run()
    assert submitted == [(["OIA student funding", "mental health"], {"OIA": "International Office"})]
