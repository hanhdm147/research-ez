from collections import Counter
from datetime import date

import pytest

from core import library_snowball as snowball, library_storage as storage, openalex
from test_scout_library_ui import _open, _seed_picker, library_ui
from ui.v2.i18n import EN, LANG_NAMES, V2_TEXT


def _candidate(title, doi=None, year=2024, citations=0, direction="backward"):
    return dict(title=title, doi=doi, year=year, cited_by_count=citations, direction=direction)


def test_group_and_rank_distinct_seeds_and_directed_edges():
    seeds = [dict(item_id=id, title=id, year=2024) for id in ("a", "b")]
    grouped = snowball.group_candidates(seeds, [
        ("a", [
            _candidate("Shared DOI", "https://doi.org/10.1000/ABC", citations=4, direction="both"),
            _candidate("Shared: title"),
            _candidate("A solo paper", citations=900),
            _candidate("Same citations, newer year", year=2026, citations=900),
        ]),
        ("b", [
            _candidate("Shared DOI", "10.1000/abc", citations=3),
            _candidate("shared title!", direction="forward"),
            _candidate("Shared title", year=2023),
        ]),
    ])
    rows = grouped["rows"]
    assert [r["title"] for r in rows] == [
        "Shared DOI", "Shared: title", "Same citations, newer year", "A solo paper", "Shared title",
    ]
    assert [r["overlap_count"] for r in rows] == [2, 2, 1, 1, 1]
    shared = rows[0]
    assert shared["doi"] == "10.1000/abc"
    assert shared["matched_seeds"] == ["a", "b"]
    assert shared["directions"] == ["backward", "forward"]
    endpoints = {node["id"] for node in grouped["nodes"]}
    assert all(e["source"] in endpoints and e["target"] in endpoints for e in grouped["edges"])
    assert dict(source=shared["id"], target=("seed", "a"), seed_id="a", direction="forward") in grouped["edges"]
    assert Counter(e["direction"] for e in grouped["edges"]) == {"backward": 6, "forward": 2}


class FakeOpenAlex:
    def __init__(self, _key):
        self.calls = 0
        self.cost_usd = 0
        self.requests = []

    @staticmethod
    def work(id, title, doi=None, citations=0, refs=()):
        return dict(id=f"https://openalex.org/{id}", title=title, doi=doi, publication_year=2024,
                    cited_by_count=citations, referenced_works=list(refs),
                    primary_location={"source": {"display_name": "Journal of Research"}})

    def get(self, path, params):
        self.calls += 1
        self.requests.append((path, params))
        if path == "/works/https://doi.org/10.1000/seed":
            return self.work("W1", "DOI seed", "10.1000/seed", refs=["W3", "W4", "W5", "W7"])
        if path == "/works/W2":
            return self.work("W2", "OpenAlex seed", refs=["W6"])
        candidates = {
            "W3": self.work("W3", "Shared candidate", "10.1000/shared", citations=2),
            "W4": self.work("W4", "Most cited candidate", citations=100),
            "W5": self.work("W5", "Existing candidate", "10.1000/existing"),
            "W6": self.work("W6", "Another version", "https://doi.org/10.1000/SHARED"),
            "W7": self.work("W7", "Forward and backward candidate"),
        }
        filters = params["filter"]
        if filters == "cites:W1":
            return {"results": [candidates["W7"]]}
        if filters == "cites:W2":
            return {"results": []}
        kind, ids = filters.split(":", 1)
        assert kind == "openalex"
        return {"results": [candidates[id] for id in ids.split("|")]}


@pytest.mark.parametrize("language", LANG_NAMES)
def test_inbox_and_empty_project(library_ui, language):
    project = storage.create_project("Empty project")
    storage.save_library_paper("Unassigned paper")
    at = _open(language)
    labels = V2_TEXT[language]
    # batch 4 L-01: the header picker replaces the KPI tiles and "Back to projects"; a new scope opens on Papers
    for scope, message in (("all", "ls_sb_select_project"), ("inbox", "ls_sb_inbox"),
                           (project["id"], "ls_sb_empty_project")):
        at.selectbox(key="ls_project_pick").select(scope).run()
        at.segmented_control(key="ls_tabs").set_value(labels["ls_snowball_tab"]).run()
        assert labels[message] in [box.value for box in at.info]


def _snow_rows(at):
    return [button for button in at.button if button.key.startswith("ls_sb_open_")]


def test_project_snowball_search_graph_and_cache(library_ui, monkeypatch):
    from core import scout_store

    client = FakeOpenAlex("offline")
    monkeypatch.setattr(openalex, "Client", lambda _key: client)
    project = storage.create_project("Research project")
    other = storage.create_project("Other project")
    doi_seed = storage.save_library_paper("DOI seed", doi="10.1000/seed")["item_id"]
    missing = storage.save_library_paper("Missing identifier")["item_id"]
    scout_store.save_kept("fixture", [{"openalex_id": "W2", "title": "OpenAlex seed"}], {"W2": {}})
    storage.assign_papers_to_project([doi_seed, missing, "W2"], project["id"])
    existing = storage.save_library_paper("In other project", doi="10.1000/EXISTING")["item_id"]
    storage.assign_papers_to_project([existing], other["id"])

    at = _open()
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    at.segmented_control(key="ls_tabs").set_value(V2_TEXT[EN]["ls_snowball_tab"]).run()   # batch 4: one view
    seeds = _seed_picker(at, project['id'])
    assert {label.split(" (", 1)[0] for label in seeds.options} == {"DOI seed", "OpenAlex seed", "Missing identifier"}
    seeds.set_value([missing, "W2", doi_seed]).run()
    assert client.calls == 0
    at.button(key="ls_sb_run").click().run()
    assert not at.exception
    assert any("Missing identifier" in warning.value for warning in at.warning)
    calls = client.calls
    assert calls == 6
    cache = at.session_state["ls_snowball_cache"]
    run = cache[(project["id"], tuple(sorted([missing, "W2", doi_seed])), "both")]
    assert run["seed_count"] == 3
    assert run["rows"][0]["matched_seeds"] == sorted(["W2", doi_seed])
    assert len(run["nodes"]) == 7
    assert len(run["edges"]) == 6
    assert _snow_rows(at)[0].label.startswith("Shared candidate")
    assert any(button.label.startswith("✓ Existing") for button in _snow_rows(at))
    at.checkbox(key="ls_sb_overlap_only").check().run()
    assert len(_snow_rows(at)) == 1
    assert _snow_rows(at)[0].label.startswith("Shared candidate")
    at.checkbox(key="ls_sb_overlap_only").uncheck().run()
    at.selectbox(key="ls_sb_order").select("citations").run()
    assert len(_snow_rows(at)) == 4
    at.selectbox(key="ls_sb_order").select("relevance").run()
    at.checkbox(key="ls_sb_hide_saved").check().run()
    assert len(_snow_rows(at)) == 3

    at.button(key="ls_sb_run").click().run()
    assert client.calls == calls
    at.selectbox(key="ls_sb_mode").select("backward").run()
    at.button(key="ls_sb_run").click().run()
    assert len(at.session_state["ls_snowball_cache"]) == 2
    assert not any(params.get("filter", "").startswith("cites:")
                   for _, params in client.requests[calls:])


def test_filters_combine_oa_core_and_three_publication_years():
    year = date.today().year
    rows = [
        dict(id="recent", overlap_count=2, year=year - 2, is_oa=True, directions=["forward"]),
        dict(id="older", overlap_count=2, year=year - 3, is_oa=True, directions=["forward"]),
        dict(id="closed", overlap_count=2, year=year, directions=["forward"]),
        dict(id="solo", overlap_count=1, year=year, oa_pdf_url="https://example.org/a.pdf", directions=["backward"]),
        dict(id="future", overlap_count=2, year=year + 1, is_oa=True, directions=["forward"]),
        dict(id="undated", overlap_count=2, year=None, is_oa=True, directions=["forward"]),
    ]
    kwargs = dict(current_year=year, oa_only=True, core_only=True, recent_only=True)
    assert [row["id"] for row in snowball.filter_candidates(rows, set(), **kwargs)] == ["recent"]
    assert snowball.filter_candidates(rows, {"recent"}, hide_saved=True, **kwargs) == []
