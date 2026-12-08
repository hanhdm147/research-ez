"""Group project snowball searches using the shared OpenAlex workflow."""
from __future__ import annotations

import math
import re

from core import openalex as oa, scout_search
from core.screening import normalize_title

DIRECTIONS = ("backward", "forward", "both")
MAP_NODE_LIMIT = 28


def select_map(nodes, edges, limit=MAP_NODE_LIMIT):
    """Pick the seed and highest-ranked candidate nodes, then induce their subgraph."""
    seeds = [node for node in nodes if node["kind"] == "seed"]
    candidates = sorted(
        (node for node in nodes if node["kind"] != "seed"),
        key=lambda node: (-node["overlap_count"], -(node.get("citation_count") or 0),
                          -(node.get("year") or 0), node["title"].casefold()),
    )
    selected = seeds + candidates[:max(0, limit - len(seeds))]
    ids = {node["id"] for node in selected}
    return {"nodes": selected,
            "edges": [edge for edge in edges if edge["source"] in ids and edge["target"] in ids]}


def has_open_access(paper):
    return bool(paper.get("is_oa") or paper.get("oa_pdf_url") or paper.get("oa_url"))


def filter_candidates(rows, saved, *, current_year, oa_only=False, core_only=False,
                      recent_only=False, hide_saved=False, direction="all"):
    return [
        row for row in rows
        if (not oa_only or has_open_access(row))
        and (not core_only or row["overlap_count"] >= 2)
        and (not recent_only or current_year - 2 <= (row.get("year") or 0) <= current_year)
        and (not hide_saved or row["id"] not in saved)
        and (direction == "all" or direction in row["directions"])
    ]


def timeline_positions(nodes, *, current_year):
    """Reserve a year slot for undated works and use log10(1 + citations) to include zeros."""
    unknown_year = min((node["year"] for node in nodes if node.get("year")), default=current_year) - 1
    return {
        node["id"]: (node.get("year") or unknown_year, math.log10(1 + (node.get("citation_count") or 0)))
        for node in nodes
    }



def _identifier(paper):
    work_id = (oa.short_id(paper["item_id"]) or "").upper()
    if re.fullmatch(r"W[0-9]+", work_id):
        return work_id
    return oa.normalize_doi(paper.get("doi"))


def group_candidates(seeds, results):
    """Group papers and retain one directed edge per seed and relationship."""
    groups, relationships = {}, {}
    for seed_id, candidates in results:
        for paper in candidates:
            title = normalize_title(paper.get("title"))
            if not title:
                continue
            doi = oa.normalize_doi(paper.get("doi"))
            key = ("doi", doi) if doi else ("title", title, paper.get("year"))
            if key not in groups or paper["cited_by_count"] > groups[key]["cited_by_count"]:
                groups[key] = dict(paper, doi=doi)
            directions = DIRECTIONS[:2] if paper["direction"] == "both" else (paper["direction"],)
            relationships.setdefault(key, set()).update((seed_id, d) for d in directions)

    rows = []
    for key, paper in groups.items():
        links = relationships[key]
        matched_seeds = sorted({seed_id for seed_id, _ in links})
        directions = [d for d in DIRECTIONS[:2] if any(direction == d for _, direction in links)]
        rows.append(dict(paper, id=key, overlap_count=len(matched_seeds), matched_seeds=matched_seeds,
                         directions=directions))
    rows.sort(key=lambda r: (-r["overlap_count"], -r["cited_by_count"], -(r.get("year") or 0),
                             r["title"].casefold()))

    nodes = [dict(id=("seed", p["item_id"]), title=p["title"], year=p["year"], kind="seed",
                  citation_count=p.get("cited_by_count"), is_oa=has_open_access(p)) for p in seeds]
    edges = []
    for row in rows:
        nodes.append(dict(id=row["id"], title=row["title"], year=row.get("year"), kind="neighbour",
                          overlap_count=row["overlap_count"], citation_count=row["cited_by_count"],
                          matched_seeds=row["matched_seeds"], is_oa=has_open_access(row)))
        for seed_id, direction in sorted(relationships[row["id"]]):
            seed, candidate = ("seed", seed_id), row["id"]
            source, target = (seed, candidate) if direction == "backward" else (candidate, seed)
            edges.append(dict(source=source, target=target, seed_id=seed_id, direction=direction))
    return {"rows": rows, "nodes": nodes, "edges": edges}


def run(api_key, seeds, direction):
    identifiers = [(seed, _identifier(seed)) for seed in seeds]
    skipped, resolved, results = [], [], []
    client = oa.Client(api_key) if any(identifier for _, identifier in identifiers) else None
    for seed, identifier in identifiers:
        if not identifier:
            skipped.append(seed["title"])
            continue
        try:
            found = oa.snowball(api_key, identifier, backward=direction != "forward",
                                forward=direction != "backward", client=client)
        except oa.OpenAlexError as exc:
            if exc.code != "not_found":
                raise
            skipped.append(seed["title"])
            continue
        resolved.append(found["seed"])
        results.append((seed, found["candidates"]))

    seed_ids = {p["openalex_id"] for p in resolved}
    seed_dois = {p["doi"] for p in resolved if p.get("doi")}
    neighbors = [(seed["item_id"], [p for p in papers if p.get("openalex_id") not in seed_ids
                                   and oa.normalize_doi(p.get("doi")) not in seed_dois])
                 for seed, papers in results]
    if resolved:
        scout_search.apply_tiers(resolved + [paper for _, papers in neighbors for paper in papers])
    resolved_by_item = {seed["item_id"]: work for (seed, _), work in zip(results, resolved)}
    map_seeds = []
    for seed in seeds:
        work = resolved_by_item.get(seed["item_id"], {})
        metadata = {key: work[key] for key in ("authors", "journal", "abstract", "concepts", "topics", "keywords",
                                               "oa_pdf_url", "oa_url", "tier_signals") if work.get(key)}
        map_seeds.append(dict(seed | metadata, year=work.get("year") or seed["year"],
                              cited_by_count=work.get("cited_by_count", seed.get("cited_by_count")),
                              is_oa=has_open_access(work) or has_open_access(seed)))
    return dict(group_candidates(map_seeds, neighbors), seeds=map_seeds, seed_count=len(seeds), skipped=skipped,
                seed_titles={seed["item_id"]: seed["title"] for seed in map_seeds})
