from html import unescape
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import abstract_enricher as rescue, journal_tiers as jt
from core import scout_agent as agent, scout_field as radar
from test_scout import _app, tmp_db  # noqa: F401
from ui.v2 import page_scout
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT


def test_per_field_quota_exact_categories_and_topics(tmp_db, monkeypatch):
    entries = [
        {"title": "IS", "fields": ["Information Systems and Management"], "issns": ["1234-567X"], "tier": 1},
        {"title": "Marketing", "fields": ["Marketing"], "issns": ["1111-1111"], "tier": 2},
        {"title": "Accounting Organizations and Society", "fields": ["Accounting", "Management Science"],
         "issns": ["2222-2222"], "tier": 1},
    ]
    monkeypatch.setattr(jt, "radar_catalog", lambda: entries)
    monkeypatch.setattr(jt, "enrich_sources", lambda *args: None)
    criteria = radar.Criteria(fields=["Information Systems and Management", "Marketing", " marketing  "],
                              min_tier=2)
    assert criteria.fields == ["Information Systems and Management", "Marketing"]
    assert radar.journal_issns(radar.Criteria(fields=["Information Systems"]), entries) == []
    assert radar.journal_issns(radar.Criteria(fields=["Management"]), entries) == []

    class Client:
        calls = 0
        cost_usd = 0.00030000000000000003

        def get(self, path, params):
            assert path == "/works"
            self.calls += 1
            assert "2222-2222" not in params["filter"]
            entry = next(entry for entry in entries if entry["issns"][0] in params["filter"])
            return {"results": [
                {"id": f"W{self.calls * 1000 + index}", "title": f"{entry['title']} {index:03}",
                 "publication_year": 2026, "publication_date": "2026-01-01", "cited_by_count": index,
                 "topics": [{"display_name": entry["title"] + " topic"}],
                 "primary_location": {"source": {"display_name": entry["title"], "issn": entry["issns"]}}}
                for index in range(100)]}

    result = radar.scan(Client(), criteria, current_year=2026)
    assert result["calls"] == 2
    assert len(result["rows"]) == 180
    for field, tier, topic in (("Information Systems and Management", 1, "IS topic"), ("Marketing", 2, "Marketing topic")):
        rows = [row for row in result["rows"] if row["matched_field"] == field]
        assert len(rows) == 90
        assert {row["tier_tier"] for row in rows} == {tier}
        assert result["topics_by_field"][field] == [topic]


def test_field_ai_drafts_initial_papers_and_summarizes_by_field(tmp_db, monkeypatch):
    fields = ["Marketing", "Information Systems"]
    criteria = radar.Criteria(fields=fields, min_tier=0)
    rows = [
        {"openalex_id": f"W{i}", "title": f"Paper {i}", "abstract": "Public evidence", "tier_tier": 0,
         "matched_field": fields[i % 2]}
        for i in range(12)]
    monkeypatch.setattr(radar, "scan", lambda *_: {
        "rows": rows, "topics_by_field": {field: [f"{field} topic"] for field in fields},
        "topics": [], "estimated": True, "counts": {"returned": 12, "unique": 12}})
    monkeypatch.setattr(jt, "radar_catalog", lambda: [])
    prompts = []

    def ask(prompt, schema):
        prompts.append(prompt)
        if schema is radar.TopicSummary:
            return schema(topics={"Marketing": ["Consumer research"], "Information Systems": ["Digital systems"]})
        return schema(items=[{"id": row["openalex_id"], "motivation": "Evidence supports the study objective."}
                             for row in rows[:10]])

    graph = agent.build_graph("", client=object(), ask_fast=ask, draft_language="Vietnamese",
                              checkpointer=agent.open_checkpointer())
    run = agent.new_run("Marketing", None, None, 0, mode="field_radar", field_criteria=criteria.model_dump())
    agent.start(graph, run)
    result = agent.resume_field(graph, run["thread_id"], criteria.model_dump())
    assert result["field_topics_by_field"] == {"Marketing": ["Consumer research"],
                                              "Information Systems": ["Digital systems"]}
    assert len(result["shown"]) == 12
    assert sum(bool(row.get("motivation")) for row in result["shown"]) == 10
    assert len(prompts) == 2 and all("Vietnamese" in prompt for prompt in prompts)


@pytest.mark.parametrize("abstract", ["Public abstract", ""])
def test_abstract_cache_s2(tmp_db, monkeypatch, abstract):
    calls = []
    monkeypatch.setattr(rescue, "_publisher", lambda *args: ("", ""))
    monkeypatch.setattr(rescue.scout_search, "crossref_abstract", lambda *args, **kwargs: "")

    def response(url, timeout, **kwargs):
        calls.append((url, timeout))
        if "semanticscholar" in url:
            assert kwargs["params"] == {"fields": "abstract,tldr"}
            return {"abstract": abstract, "tldr": {"text": "A short summary."}}
        return {}

    monkeypatch.setattr(rescue, "_json", response)
    paper = {"doi": "https://doi.org/10.1234/Example", "openalex_id": "W3"}
    result = rescue.enrich(paper)
    assert result["s2_tldr"] == "A short summary."
    assert result.get("abstract", "") == abstract
    assert ("semantic_scholar" == result.get("abstract_source")) == bool(abstract)
    assert calls[0][1] == 4
    assert len(calls) == (1 if abstract else 2)
    assert rescue.enrich(dict(paper, doi="10.1234/example")) == result
    assert len(calls) == (1 if abstract else 2)
    assert rescue.cached_for([paper]) == {"10.1234/example": result}


@pytest.mark.parametrize("language", LANG_NAMES)
def test_hover_preview_priority_escaping_and_length(language):
    preview = page_scout.build_hover_preview({"motivation": "<script> & \"" + " gap" * 120,
                                              "abstract": "Other evidence"}, True, language)
    assert preview["kind"] == "motivation"
    assert "&lt;script&gt; &amp; &quot;" in preview["content"]
    assert len(unescape(preview["content"])) <= 240
    paper = {"s2_tldr": "Short. Next. Omit.", "abstract": "Other evidence"}
    preview = page_scout.build_hover_preview(paper, True, language)
    assert preview["kind"] == "snippet" and preview["content"] == "Short. Next."
    assert preview["hint"] == V2_TEXT[language]["sc_hover_ai"]
    preview = page_scout.build_hover_preview({"abstract": "Evidence " * 100}, False, language)
    assert len(preview["content"]) <= 220
    assert preview["hint"] == V2_TEXT[language]["sc_hover_abstract"]
    preview = page_scout.build_hover_preview({"topics": [{"display_name": "A&B"}], "concepts": ["C", "D", "E"]},
                                             True, language)
    assert preview["kind"] == "topics" and preview["content"] == "A&amp;B · C · D"
    assert page_scout.build_hover_preview({}, True, language) is None


REVIEW = """
from ui.v2 import page_scout
rows = [
    {"openalex_id": "W1", "title": "First", "year": 2025, "journal": "Journal A", "tier_tier": 1,
     "matched_field": "Marketing", "topic_match": 0.0, "abstract": "Public evidence."},
    {"openalex_id": "W2", "title": "Second", "year": 2026, "journal": "Journal A", "tier_tier": 2,
     "matched_field": "Marketing", "radar_topics": ["Retention"]},
    {"openalex_id": "W3", "title": "Third", "year": 2026, "journal": "Journal B", "tier_tier": 3,
     "matched_field": "Management", "abstract": "Public evidence."},
]
page_scout._review({"run_id": "", "shown": rows, "field_criteria": {
    "scan_mode": "newest_top", "fields": ["Marketing", "Management"]},
    "field_topics_by_field": {"Marketing": ["Retention"], "Management": ["Strategy"]},
    "counts": {"after_tier": 3, "unique": 3, "cost_usd": 0.00030000000000000003}}, "fixture", history=True)
"""


def _review_app():
    at = AppTest.from_string(REVIEW, default_timeout=15)
    at.session_state["v2_lang"] = EN
    return at.run()


def _paper_buttons(at):
    return [button.key for button in at.button if (button.key or "").startswith("sc_open_")]


def test_field_review_filters_and_grouping(tmp_db):
    at = _review_app()
    assert not at.exception
    assert _paper_buttons(at) == ["sc_open_W2", "sc_open_W1", "sc_open_W3"]
    assert any("$0.0003" in c.value and "$0.00030" not in c.value for c in at.caption)
    at.toggle(key="sc_f_group_fixture_1").set_value(False).run()
    assert _paper_buttons(at) == ["sc_open_W1", "sc_open_W2", "sc_open_W3"]
    at.selectbox(key="sc_f_field_fixture_1").set_value("Marketing").run()
    assert _paper_buttons(at) == ["sc_open_W1", "sc_open_W2"]
    at.selectbox(key="sc_f_journal_fixture_1").set_value("Journal A").run()
    assert "Journal A (2)" in at.selectbox(key="sc_f_journal_fixture_1").options
    at.selectbox(key="sc_f_exact_tier_fixture_1").set_value(2).run()
    assert _paper_buttons(at) == ["sc_open_W2"]
    assert V2_TEXT[EN]["sc_f_count"].format(n=1, total=3) in [c.value for c in at.caption]
    at.selectbox(key="sc_f_exact_tier_fixture_1").set_value(3).run()
    assert _paper_buttons(at) == []


@pytest.mark.parametrize("has_key,row,expected", [(False, "W1", "sc_draft_locked"),
                                                   (True, "W2", "sc_draft_no_evidence"),
                                                   (True, "W1", None)])
def test_field_popup_draft_and_status(tmp_db, monkeypatch, has_key, row, expected):
    monkeypatch.setattr(page_scout, "_ask_safe", lambda *args, **kw: bool(has_key) or None)
    drafted = []

    def model_calls(prompt, schema):
        def primary(**kwargs):
            drafted.append(prompt)
            return schema(items=[{"id": row, "motivation": "The study investigates an open question."}])
        return {"primary_call": primary, "primary_provider": "test", "primary_model": "fake"}

    monkeypatch.setattr(page_scout.speed, "configured_model_calls", model_calls)
    at = _review_app()
    at.button(key="sc_open_" + row).click().run()
    assert not at.exception
    captions = [c.value for c in at.caption]
    assert any("Field: Marketing" in c for c in captions)
    assert not any("Topic match" in c for c in captions)
    if expected:
        assert V2_TEXT[EN][expected] in captions
        assert not drafted
    else:
        assert len(drafted) == 1 and "in English" in drafted[0]
        assert any("investigates an open question" in item.value for item in at.markdown)
        at.button(key="sc_pop_close").click().run()
        at.button(key="sc_open_" + row).click().run()
        assert len(drafted) == 1


@pytest.mark.parametrize("missing", [None, "ai", "openalex", "tavily", "sjr"])
def test_workspace_limits(tmp_db, monkeypatch, missing):
    monkeypatch.setattr(page_scout, "_configuration",
                        lambda: {key: key != missing for key in ("ai", "openalex", "tavily", "sjr")})
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    assert not at.exception
    if missing:
        assert V2_TEXT[EN]["b5_free_notice"] in [warning.value for warning in at.warning]
        assert at.button(key=f"sc_locked_settings_popover_{missing}")
        at.button(key="sc_local_notice_open").click().run()
        assert at.button(key=f"sc_locked_settings_page_{missing}")
    else:
        assert not at.warning
        assert not any("Free mode ·" in str(item.proto) for item in at.get("popover"))


@pytest.mark.parametrize("language", LANG_NAMES)
def test_field_chat_message_and_utf8(language):
    app = AppTest.from_string("""
import streamlit as st
from ui.v2.scout_chat import chat_messages
st.write(chat_messages([{"code": "sc_field_start", "node": "coordinator", "params":
    {"journals": 7, "fields": "Marketing", "mode": "most_cited"}}])[0]["text"])
""")
    app.session_state["v2_lang"] = language
    app.run()
    assert not app.exception
    value = app.markdown[0].value
    assert "7" in value and "Marketing" in value and "0 truy vấn" not in value
    for file in ("ui/v2/i18n_scout.py", "ui/v2/page_scout.py", "core/scout_field.py", "core/abstract_enricher.py"):
        data = Path(file).read_bytes()
        assert b"\n" not in data.replace(b"\r\n", b"")
        assert "\ufffd" not in data.decode("utf-8")
