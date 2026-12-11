import json

import pytest

from core import library_snowball as snowball, library_storage as storage
from test_scout_library_ui import _open, _seed_picker, library_ui
from ui.v2.i18n import LANG_NAMES, V2_TEXT


def test_map_keeps_seeds_and_ranks_candidates_and_induces_edges():
    seeds = [{"id": ("seed", i), "kind": "seed", "title": f"Seed {i}"} for i in range(3)]
    neighbors = [
        dict(id=("candidate", i), kind="neighbour", overlap_count=2 if i == 0 else 1,
             citation_count=i, title=f"Paper {i}") for i in range(35)
    ]
    edges = [
        dict(source=seed["id"], target=node["id"])
        for seed in seeds for node in neighbors
    ]
    reverse_edge = dict(source=neighbors[0]["id"], target=seeds[0]["id"])
    graph = snowball.select_map(neighbors + seeds, edges + [reverse_edge])
    selected = [node["id"] for node in graph["nodes"]]
    assert len(selected) == 28
    assert selected[:3] == [seed["id"] for seed in seeds]
    assert selected[3:] == [neighbors[i]["id"] for i in (0, *range(34, 10, -1))]
    assert graph["edges"] == [edge for edge in edges if edge["target"] in selected] + [reverse_edge]
    assert snowball.select_map(seeds, edges, limit=2) == {"nodes": seeds, "edges": []}


@pytest.mark.parametrize("language", LANG_NAMES)
def test_map_empty_and_render_with_cached_graph(library_ui, language):
    project = storage.create_project("Map project")
    seed = storage.save_library_paper("Seed article", doi="10.1000/seed", year=2020)
    seed_id = seed["item_id"]
    storage.assign_papers_to_project([seed_id], project["id"])
    at = _open(language)
    labels = V2_TEXT[language]
    at.button(key=f"ls_open_project_{project['id']}").click().run()
    at.segmented_control(key="ls_tabs").set_value(labels["ls_snowball_tab"]).run()   # batch 4: one view drawn
    assert labels["ls_map_waiting"] in [c.value for c in at.caption]
    _seed_picker(at, project['id']).set_value([seed_id]).run()
    key = (project["id"], (seed_id,), "both")
    run = dict(seed_count=1, skipped=[], seed_titles={seed_id: seed["title"]})
    at.session_state["ls_snowball_cache"] = {key: dict(run, **snowball.group_candidates([seed], []))}
    at.run()
    assert not at.exception
    assert labels["ls_map_no_edges"] in [c.value for c in at.caption]
    assert not any(toggle.key == "ls_map_toggle" for toggle in at.toggle)

    paper = dict(openalex_id="W1", title="Cited article", doi="10.1000/cited", publication_year=2024, year=2024,
                 cited_by_count=23, direction="backward", journal="Journal")
    at.session_state["ls_snowball_cache"] = {
        key: dict(run, **snowball.group_candidates([seed], [(seed_id, [paper])]))
    }
    at.run()
    assert at.toggle(key="ls_map_toggle").label == labels["ls_map_toggle"].format(count=2)
    assert not at.exception
    assert at.toggle(key="ls_map_toggle").value
    assert not at.get("plotly_chart")
    assert not at.get("echarts_chart")
    chart, = at.get("vega_lite_chart")
    spec = json.loads(chart.proto.spec)
    assert spec["width"] == spec["height"] == 400
    legend = next(el.proto.body for el in at.get("html") if '<div class="rez-ls-map-legend">' in el.proto.body)
    for group in ("seed", "overlap", "related"):
        assert labels[f"ls_map_{group}"] in legend
    assert "paper_id" in spec["params"][0]["select"]["fields"]
    rays = spec["layer"][2]
    assert rays["transform"][0]["filter"] == {"param": "paper", "empty": False}
    assert spec["layer"][3]["encoding"]["x"]["scale"]["domain"] == [-1.22, 1.22]
    assert spec["layer"][3]["encoding"]["x"]["scale"] == spec["layer"][3]["encoding"]["y"]["scale"]
    assert [tip["field"] for tip in spec["layer"][3]["encoding"]["tooltip"]] == [
        "year", "similarity", "title", "zone"]
    assert labels["ls_map_zone_counts"].format(close=1, related=0, broad=0) in [c.value for c in at.caption]
    assert labels["ls_map_hint"].format(shown=1, total=1) in [c.value for c in at.caption]
    at.button(key="ls_map_pick_0").click().run()
    assert not at.exception
    spec = json.loads(at.get("vega_lite_chart")[0].proto.spec)
    assert spec["params"][0]["value"] == [{"paper_id": repr(("doi", "10.1000/cited"))}]
    assert labels["ls_map_fallback"] in [c.value for c in at.caption]
    breakdown = labels["ls_map_breakdown"].format(text=34, topic=0, link=100, count=1, seeds=1, names="Seed '20")
    assert breakdown in [c.value for c in at.caption]
    assert any(el.proto.url == "https://doi.org/10.1000/cited" for el in at.get("link_button"))
    at.button(key="ls_sb_save_map").click().run()
    assert at.button(key="ls_sb_save_map").disabled
    at.button(key="ls_sb_map_close").click().run()
    assert at.button(key="ls_map_pick_0")
    for key in ("ls_sb_help_formula", "ls_sb_help_zones", "ls_sb_help_map", "ls_map_center",
                "ls_map_zone", "ls_map_zone_counts", "ls_map_breakdown", "ls_map_fallback",
                "ls_map_top_papers", "ls_map_hint"):
        assert labels[key] and "?" not in labels[key] and "\ufffd" not in labels[key]
    assert labels["ls_sb_link_short"].format(count=1, seeds=1) in " ".join(c.value for c in at.caption)
    at.checkbox(key="ls_sb_overlap_only").check().run()
    assert len(at.get("vega_lite_chart")) == 1
    assert not at.exception
    at.toggle(key="ls_map_toggle").set_value(False).run()
    assert not at.get("vega_lite_chart")
    assert not any('<div class="rez-ls-map-legend">' in el.proto.body for el in at.get("html"))


def test_timeline_uses_publication_year_and_log_citations():
    nodes = [
        dict(id="seed", year=2004, citation_count=999),
        dict(id="recent", year=2025, citation_count=9),
        dict(id="zero", year=2018, citation_count=0),
        dict(id="unknown", year=None, citation_count=None),
    ]
    assert snowball.timeline_positions(nodes, current_year=2026) == {
        "seed": (2004, 3), "recent": (2025, 1), "zero": (2018, 0), "unknown": (2003, 0),
    }
