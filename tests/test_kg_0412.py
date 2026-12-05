"""Knowledge-graph review of 04/12/2026 (KG option 3: citation map on Screen 1; option 4: hypothesis lookup
on Screen 3).

Run from the project root:  python -m pytest tests/test_kg_0412.py -q
"""

from types import SimpleNamespace

from test_scout import EN, FakeAsk, FakeClient, _all_text, _app, _fill_shortlist, _goto, _graph, tmp_db  # noqa: F401

from core import framing, journal_tiers as jt, scout_agent as sa, scout_search as ss
from core import scout_store as store


# ------------------------------------------------------------------ option 3: citation map
def _seed(i, year=2020):
    return {"openalex_id": f"W{i}", "title": f"Seed {i}", "first_author": f"Author{i}, A.", "year": year}


def _neigh(i, tier, seeds, cites=10, year=2021):
    return {"openalex_id": f"W{i}", "title": f"Paper {i}", "first_author": f"N{i}", "year": year,
            "tier_tier": tier, "linked_seeds": seeds, "cited_by_count": cites}


def test_citation_map_caps_tiers_and_edges():
    seeds = [_seed(1), _seed(2)]
    neigh = [_neigh(10, 1, ["W1"]), _neigh(11, 3, ["W1", "W2"]), _neigh(12, 2, ["W1", "W2"]),
             _neigh(13, 0, ["W2"]), _neigh(14, 2, ["W99"])]
    m = ss.citation_map(seeds, neigh)
    ids = [n["id"] for n in m["nodes"]]
    assert ids == ["W1", "W2", "W12", "W10"]          # Tier 1-2 only, most linked first, unknown seeds ignored
    assert {(e["source"], e["target"]) for e in m["edges"]} == {("W1", "W12"), ("W2", "W12"), ("W1", "W10")}
    seed_ids = {"W1", "W2"}
    assert all(e["source"] in seed_ids and e["target"] not in seed_ids for e in m["edges"])   # no neighbour edges
    by = {n["id"]: n for n in m["nodes"]}
    assert by["W12"]["index"] == 2 and by["W1"]["links"] == 2 and by["W12"]["links"] == 2
    many = [_neigh(100 + i, 1, ["W1"]) for i in range(40)]
    assert len(ss.citation_map(seeds, many)["nodes"]) == ss.MAP_MAX_NODES


def test_snowball_records_linked_seeds(tmp_db):
    by = {r["openalex_id"]: r for r in ss.snowball(FakeClient(), ["W1", "W2"])}
    assert by["W20"]["linked_seeds"] == ["W1", "W2"] and by["W21"]["linked_seeds"] == ["W1", "W2"]


def test_map_click_selects_card(monkeypatch):
    from ui.v2 import page_scout
    nodes = ss.citation_map([_seed(1)], [_neigh(5, 1, ["W1"]), _neigh(6, 2, ["W1"])])["nodes"]
    state = {"chart": {"selection": {"selected": [{"series_index": 0, "data_type": "node", "data_indices": [2]}]}}}
    monkeypatch.setattr(page_scout, "st", SimpleNamespace(session_state=state))
    monkeypatch.setattr(page_scout, "TOP_N", 1)
    page_scout._on_map_pick("chart", nodes, "sel", "more", "note")
    assert state["sel"] == nodes[2]["index"] == 1 and state["more"] is True and state["note"] is False
    state["chart"]["selection"]["selected"][0]["data_indices"] = [0]          # a seed: a note, no jump
    page_scout._on_map_pick("chart", nodes, "sel", "more", "note")
    assert state["note"] is True and state["sel"] == 1


def test_map_shown_in_snowball_round(tmp_db, monkeypatch):
    from ui.v2 import page_scout
    monkeypatch.setattr(jt, "estimate_quartiles", lambda client, sources: 0)
    monkeypatch.setattr(page_scout, "_graph", lambda *a, **k: _graph(FakeAsk()))
    monkeypatch.setattr(page_scout, "_openalex_key", lambda: "k")
    monkeypatch.setattr(page_scout, "_ask", lambda on_status=None, grounded=False: FakeAsk())
    at = _app()
    at.session_state["v2_lang"] = EN
    at.run()
    at.text_area(key="sc_idea").set_value("algorithm aversion in hiring decisions")
    at.button(key="sc_run").click().run()
    thread = at.session_state["sc_thread"]
    at.session_state["sc_chat"] = None                     # the user closed the chat
    for r in at.session_state["sc_values"]["shown"][:2]:   # FB-109: a row click opens the popup; Keep there
        at.session_state["sc_pop"] = {"thread": thread, "rnd": 1, "iid": r["openalex_id"]}
        at.run()
        at.button(key="sc_pop_keep").click().run()
    at.toggle(key=f"sc_snow_{thread}").set_value(True).run()
    at.button(key=f"sc_save_{thread}_1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["sc_values"]["__pending__"]["round"] == 2
    labels = [e.label for e in at.expander]
    assert any(l.startswith("🕸️ Citation map") for l in labels), labels
    shown = at.session_state["sc_values"]["shown"]
    assert any(1 <= (r.get("tier_tier") or 0) <= 2 for r in shown)
    assert len(at.get("echarts_chart")) == 1                                   # the map is drawn


# ------------------------------------------------------------------ option 4: hypothesis lookup
def _hyp(label, x, y, result="supported", page=5):
    return {"field": "hypothesis", "text": f"{x} affects {y}", "label": label, "result": result, "page": page,
            "quote": f"{x} raises {y} in our data.", "verify": "verified", "x": x, "y": y}


def _fill_hyps():
    _fill_shortlist()      # W1 (one old hypothesis without X / Y) and W3
    store.save_reader("W3", [_hyp("H1", "Trust", "Intention"), _hyp("H2", "Perceived accuracy", "Reliance", "partial"),
                             _hyp("H3", "trust ", "Reliance", "not_supported")])
    store.save_reader("W1", [_hyp("H1", "Trusts", "Intention"), {"field": "hypothesis", "text": "old", "label": "H9",
                                                                 "result": "unclear", "page": 3, "quote": "q",
                                                                 "verify": "verified"}])
    store.set_item("W3", citekey="lee2020")


def test_lookup_options_and_results(tmp_db):
    _fill_hyps()
    hyps = framing.tested_hypotheses()
    assert len(hyps) == 4                                        # the hypothesis without X / Y is left out
    xs = framing.construct_options(hyps, "x")
    assert xs[0] == {"key": "trust", "name": "Trust", "papers": 2}          # "trust " / "Trusts" are one construct
    ys = framing.construct_options(hyps, "y", "trust")
    assert [(o["name"], o["papers"]) for o in ys] == [("Intention", 2), ("Reliance", 1)]
    assert {o["key"] for o in framing.construct_options(hyps, "y", "perceived accuracy")} == {"reliance"}
    assert len(framing.lookup(hyps, "trust", "intention")) == 2
    assert len(framing.lookup(hyps, framing.ANY, "reliance")) == 2
    assert framing.lookup(hyps, "perceived accuracy", "intention") == []


def _pick(at, key, label):
    """Pick by the shown label. AppTest formats an untouched select box with str(), which fails when the box has
    a format_func, so both boxes are set on every pick (the other one keeps its label, or "(any)" when gone)."""
    labels = at.session_state["_test_labels"] if "_test_labels" in at.session_state else {}
    labels[key] = label
    for box in at.selectbox:
        if box.key in ("lr_hyp_x", "lr_hyp_y"):
            want = labels.get(box.key, "(any)")
            want = want if want in box.options else "(any)"
            labels[box.key] = want
            box.select_index(box.options.index(want))
    at.session_state["_test_labels"] = labels
    at.run()


def test_lookup_none_message(tmp_db, monkeypatch):
    """No tested pair: "No key paper has tested X -> Y yet" (no gap implication, no AI text)."""
    from ui.v2 import page_litreview
    _fill_hyps()
    real = framing.lookup
    monkeypatch.setattr(framing, "lookup", lambda hyps, x, y: [] if x != framing.ANY else real(hyps, x, y))
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    _pick(at, "lr_hyp_x", "Trust (2 papers)")
    assert "No key paper has tested Trust → (any) yet." in _all_text(at)
    assert page_litreview is not None


def test_lookup_screen(tmp_db):
    _fill_hyps()
    at = _app()
    at.session_state["v2_lang"] = EN
    _goto(at, "litreview")
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["lr_hyp_x"] == framing.ANY and "Pick X, Y or both" in _all_text(at)
    assert "1 hypotheses were read before X and Y were recorded" in _all_text(at)
    _pick(at, "lr_hyp_x", "Trust (2 papers)")
    assert at.selectbox(key="lr_hyp_y").options == ["(any)", "Intention (2 papers)", "Reliance (1 papers)"]
    _pick(at, "lr_hyp_y", "Intention (2 papers)")
    assert "2 tested hypotheses" in _all_text(at)
    assert at.button(key="lr_hyp_pdf_W3_hypothesis_0").label == "👁 p.5"
    # a new X that was never tested with the chosen Y: Y falls back to "any" (no stale pair)
    _pick(at, "lr_hyp_x", "Perceived accuracy (1 papers)")
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["lr_hyp_y"] == framing.ANY
    _pick(at, "lr_hyp_y", "Reliance (1 papers)")
    assert "1 tested hypotheses" in _all_text(at)
    # Y first ("any" X), then an X never tested with it: Y resets, never a stale X -> Y pair
    _pick(at, "lr_hyp_x", "(any)")
    _pick(at, "lr_hyp_y", "Intention (2 papers)")
    assert "2 tested hypotheses" in _all_text(at)
