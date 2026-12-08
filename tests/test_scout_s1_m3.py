import pytest

from core import journal_tiers as jt, scout_agent as scout, scout_field as radar, scout_store
from test_scout import _app, tmp_db  # noqa: F401


@pytest.mark.parametrize("text", [
    "Tìm bài mới trên tạp chí Top 1 về Hệ thống thông tin và Marketing",
    "Find recent Tier T1 articles in Information Systems and Marketing",
    "搜尋資訊系統和行銷的第1級期刊最新文章",
])
def test_parse_languages(text):
    criteria = radar.parse_criteria(text)
    assert criteria.fields == ["Information Systems", "Marketing"]
    assert criteria.min_tier == 1


class Client:
    cost_usd = 0

    def __init__(self):
        self.requests = []

    @property
    def calls(self):
        return len(self.requests)

    def get(self, path, params=None):
        self.requests.append((path, params))
        if path == "/topics":
            return {"results": [{"id": "https://openalex.org/T123"}]}
        if path == "/works":
            return {"results": [
                self.work("W1", "Study of data management", 2024, 90),
                self.work("W2", "Effects of software design", 2026, 45),
            ]}
        return {"results": []}

    @staticmethod
    def work(id_, title, year, cites):
        return {"id": "https://openalex.org/" + id_, "title": title, "display_name": title,
                "publication_year": year, "publication_date": f"{year}-01-01",
                "cited_by_count": cites, "topics": [{"display_name": "Data management"}]}


@pytest.mark.parametrize("mode,first", [("newest_top", "W2"), ("most_cited", "W1"), ("rising", "W2")])
@pytest.mark.parametrize("local", [True, False])
def test_scan_modes(tmp_db, monkeypatch, mode, first, local):
    client = Client()
    rows = [{"title": "Journal", "fields": ["Information Systems"], "tier": 2, "issns": ["1234-567X"]}]
    monkeypatch.setattr(jt, "radar_catalog", lambda: rows if local else [])
    monkeypatch.setattr(jt, "estimate_quartiles", lambda *a: 0)
    result = radar.scan(client, radar.Criteria(
        fields=["Information Systems"], min_tier=0, scan_mode=mode), current_year=2026)
    request = next(params for path, params in client.requests if path == "/works")
    assert "type:article|review," in request["filter"]
    if local:
        assert "primary_location.source.issn:1234-567X" in request["filter"]
    else:
        assert "topics.id:T123" in request["filter"]
    assert result["estimated"] is not local
    assert result["rows"][0]["openalex_id"].endswith(first)
    assert result["topics"] == ["Data management"]


def test_field_history_and_ui_confirmation(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    client = Client()
    monkeypatch.setattr(jt, "radar_catalog", lambda: [])
    monkeypatch.setattr(page_scout, "_graph", lambda *a: scout.build_graph(
        "", client=client, checkpointer=scout.open_checkpointer(), abstract_fetch=lambda _: ""))
    at = _app().run()
    at.button(key="sc_hub_open_scout_field").click().run()
    at.selectbox(key="sc_field_quick_tier").set_value(0)
    at.multiselect(key="sc_field_quick_fields").set_value(["Marketing"])
    at.button(key="sc_field_review").click().run()
    assert not at.exception
    assert client.requests == []
    thread = at.session_state["sc_thread"]
    assert scout_store.get_run(thread.removeprefix("scout-"))["mode"] == "field_radar"
    at.button(key="sc_field_confirm").click().run()
    assert not at.exception
    assert any(path == "/works" for path, _ in client.requests)
    for _ in range(12):
        if any(b.key == "sc_chat_see" for b in at.button):
            break
        at.run()
    assert scout.snapshot(page_scout._graph(), thread)["__pending__"]["kind"] == "review"
    at.button(key="sc_chat_see").click().run()
    assert not at.exception
    assert len([b for b in at.button if (b.key or "").startswith("sc_open_")]) == 2
