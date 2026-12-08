from math import atan2, hypot, isfinite, tau

import pytest

from core.library_topic_map import map_candidates, sector_radar, similarity_radius, topic_scores


def candidate(i, title, **fields):
    return dict(id=i, title=title, cited_by_count=0) | fields


def test_similarity_weights_and_metadata_normalization():
    seeds = [dict(item_id="a", title="neural retrieval", authors="Jane Huo", year=2026,
                  concepts=[{"display_name": " Retrieval "}])]
    rows = [
        candidate(1, "neural retrieval", abstract="neural retrieval", matched_seeds=["a"],
                  topics=["RETRIEVAL", "ranking"]),
        candidate(2, "neural retrieval", abstract=" ", matched_seeds=["a"], topics=["retrieval", "ranking"]),
        candidate(3, "ocean", abstract="marine", topics=["retrieval"]),
        candidate(4, "ocean", abstract="marine"),
        candidate(5, "neural retrieval", abstract="neural retrieval", matched_seeds=["a"], topics=["retrieval"]),
    ]
    scores = topic_scores(seeds, rows)
    assert scores[1]["similarity_pct"] == 82
    assert scores[2]["similarity_pct"] == 72
    assert scores[2]["used_no_abstract_fallback"]
    assert not scores[1]["used_no_abstract_fallback"]
    assert scores[2]["text_pct"] == 100
    assert scores[2]["topic_pct"] == 50
    assert scores[2]["link_pct"] == 100
    assert scores[2]["matched_seed_labels"] == ("Huo '26",)
    assert scores[3]["similarity_pct"] == 35
    assert scores[4]["similarity_pct"] == 0
    assert scores[5]["similarity_pct"] == 100
    assert [scores[i]["zone"] for i in (2, 3, 4)] == ["close", "related", "broad"]


@pytest.mark.parametrize(("abstract", "expected"), [("neural", 69), (None, 56)])
def test_missing_topics_redistributes_their_weight(abstract, expected):
    seeds = [dict(item_id="a", title="neural")]
    paper = candidate(1, "neural", abstract=abstract, keywords=["neural"])
    score = topic_scores(seeds, [paper])[1]
    assert score["similarity_pct"] == expected
    assert score["topic_pct"] == score["link_pct"] == 0


@pytest.mark.parametrize(("score", "low", "high"), [(75, .16, .42), (50, .44, .70), (20, .72, .94)])
def test_radius_falls_in_its_ring(score, low, high):
    assert low <= similarity_radius(score) <= high
    assert similarity_radius(score + 1) < similarity_radius(score)


@pytest.mark.parametrize("count", [1, 3, 5])
def test_sector_radar_places_seeds_and_candidates(count):
    seeds = [dict(item_id=i, title=f"Seed {i}") for i in range(count)]
    rows = [candidate(1, "Seed 0", year=2020, matched_seeds=[0]),
            candidate(2, "Seed 1", year=2024, matched_seeds=list(range(min(2, count)))),
            candidate(3, "Seed 2", year=2025)]
    scores = topic_scores(seeds, rows)
    positions, anchors, boundaries = sector_radar(seeds, rows, scores)
    assert (positions, anchors, boundaries) == sector_radar(seeds, rows, scores)
    assert len(boundaries) == (count if count > 1 else 0)
    assert len(anchors) == count
    assert all(isfinite(coordinate) for point in [*anchors.values(), *positions.values(), *boundaries]
               for coordinate in point)
    assert all(hypot(*p) == pytest.approx(1.10 if count > 1 else 0) for p in anchors.values())
    assert all(hypot(*p) == pytest.approx(similarity_radius(scores[i]["similarity_pct"]))
               for i, p in positions.items())
    assert atan2(*reversed(positions[1])) == pytest.approx(tau / 4)
    if count > 1:
        assert scores[1]["link_pct"] == 50
        assert scores[2]["matched_seed_count"] == 2
        assert scores[2]["link_pct"] == 100
        assert atan2(*reversed(positions[2])) == pytest.approx(tau / 4 - tau / count / 2)
    else:
        angles = [atan2(*reversed(positions[i])) for i in (1, 2, 3)]
        assert all((a - b) % tau == pytest.approx(tau / 3) for a, b in zip(angles, angles[1:]))


def test_nonadjacent_core_prefers_best_linked_sector_and_top_30_uses_score():
    seeds = [dict(item_id=i, title=f"Seed {i}") for i in range(5)]
    core = candidate(99, "Seed 2", abstract="Seed 2", matched_seeds=[0, 2])
    scores = topic_scores(seeds, [core])
    positions, _, _ = sector_radar(seeds, [core], scores)
    assert atan2(*reversed(positions[99])) == pytest.approx(tau / 4 - 2 * tau / 5)
    rows = [candidate(i, "Seed 0", cited_by_count=i) for i in range(32)] + [core]
    scores = {p["id"]: {"similarity_pct": 60 if p is core else 75} for p in rows}
    assert [p["id"] for p in map_candidates(rows, scores)] == list(range(31, 1, -1))


def test_dense_sector_uses_distinct_positions():
    seeds = [dict(item_id=i, title="neural") for i in range(5)]
    rows = [candidate(i, "neural", matched_seeds=[0]) for i in range(30)]
    points, _, _ = sector_radar(seeds, rows, topic_scores(seeds, rows))
    assert len(set(points.values())) == 30
