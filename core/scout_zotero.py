"""Import a Zotero collection into the Scout shortlist (FB-72), read-only. No UI text.

Source: the Zotero 7 local API (Zotero running, "Allow other applications on this computer to communicate
with Zotero" on; core/zotero_local_api.py) or, when it does not answer, a read-only COPY of zotero.sqlite
(core/zotero_snapshot.py; the live file is never opened for writing). Nothing is written to Zotero.

Each academic item becomes a shortlist row with origin "zotero". With an OpenAlex key, the DOIs are looked
up in one list call per 50 DOIs (filter doi:a|b|...), so the row gets its OpenAlex id, journal tier,
abstract and open-access PDF link like a searched paper; without a key (or without a DOI) the row keeps the
Zotero metadata, tier 0 and the id "zotero:<item key>". Papers already on the shortlist are skipped
(core/zotero_dedup.py: DOI, then a fuzzy title + first author + year match).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from core import scout_store as store
from core.zotero_dedup import PaperIndex
from core.zotero_local_api import DEFAULT_BASE_URL, FORBIDDEN, OFFLINE, ZoteroLocalClient
from core.zotero_models import ZoteroCollection, ZoteroItem, collection_tree, normalize_doi
from core.zotero_snapshot import ZoteroSnapshot

MODE_API, MODE_SNAPSHOT, MODE_NONE = "api", "snapshot", "none"
DOIS_PER_CALL = 50


def open_source(base_url: str = DEFAULT_BASE_URL, data_dir: Optional[str] = None,
                timeout: float = 3.0) -> Tuple[Optional[object], str, str]:
    """(reader, mode, state). mode api / snapshot / none; state = the local API state code (why the
    snapshot was used). A snapshot reader must be closed with close_source()."""
    client = ZoteroLocalClient(base_url, timeout=timeout)
    state = client.status()
    if state not in (FORBIDDEN, OFFLINE):
        return client, MODE_API, state
    snap = ZoteroSnapshot(data_dir)
    try:
        snap.__enter__()
    except (FileNotFoundError, OSError):
        return None, MODE_NONE, state
    return snap, MODE_SNAPSHOT, state


def close_source(reader) -> None:
    if isinstance(reader, ZoteroSnapshot):
        reader.__exit__(None, None, None)


def collections(reader) -> List[Tuple[str, str]]:
    """[(collection key, indented name)] in tree order."""
    cols: List[ZoteroCollection] = reader.list_collections()
    out = []
    for depth, col in collection_tree(cols):
        out.append((col.key, " " * int(depth or 0) + col.name))
    return out


def _known_index() -> PaperIndex:
    papers = [{"citekey": i["item_id"], "doi": i.get("doi") or "", "title": i.get("title") or "",
               "first_author": i.get("first_author") or "", "year": i.get("year")}
              for i in store.list_shortlist(include_removed=True)]
    return PaperIndex(papers)


def to_row(item: ZoteroItem) -> Dict:
    return {"openalex_id": f"zotero:{item.key}", "origin": "zotero", "doi": item.doi_norm, "title": item.title,
            "authors": item.authors, "first_author": item.first_author, "year": item.year, "journal": item.journal,
            "tier_tier": 0, "tier_signals": [], "badges": [], "cited_by_count": 0, "score": None, "abstract": "",
            "abstract_source": "", "zotero_key": item.key}


def preview(reader, collection_key: str, include_subcollections: bool = True) -> List[Dict]:
    """The academic items of one collection as rows, each with status "new" or "known" (already on the
    shortlist: by DOI, or a fuzzy title + first author + year match)."""
    items, _skipped = reader.collection_items(collection_key, include_subcollections)
    index = _known_index()
    rows = []
    for it in items:
        if not getattr(it, "is_academic", True) or not it.title:
            continue
        row = to_row(it)
        m = index.match(doi=row["doi"], title=row["title"], first_author=row["first_author"], year=row["year"])
        row["status"] = "new" if m.tier == "NEW" else "known"
        rows.append(row)
        if row["status"] == "new":   # the same paper twice in one collection counts once
            index.add({"citekey": row["openalex_id"], "doi": row["doi"], "title": row["title"],
                       "first_author": row["first_author"], "year": row["year"]})
    return rows


def enrich(rows: List[Dict], client) -> int:
    """OpenAlex data for rows with a DOI (tier, abstract, OA PDF, OpenAlex id). Returns rows matched."""
    from core import scout_search as ss
    with_doi = [r for r in rows if r.get("doi")]
    found: Dict[str, Dict] = {}
    for i in range(0, len(with_doi), DOIS_PER_CALL):
        chunk = with_doi[i:i + DOIS_PER_CALL]
        data = client.get("/works", {"filter": "doi:" + "|".join(r["doi"] for r in chunk),
                                     "per_page": DOIS_PER_CALL, "select": ss.SELECT}) or {}
        for w in data.get("results") or []:
            row = ss.to_row(w)
            if row.get("doi"):
                found[normalize_doi(row["doi"])] = row
    if found:
        ss.apply_tiers(list(found.values()), client)
    known = store.known_ids()
    n = 0
    for r in rows:
        hit = found.get(normalize_doi(r.get("doi") or ""))
        if not hit:
            continue
        if hit["openalex_id"] in known:      # the OpenAlex record is on the shortlist already
            r["status"] = "known"
        for k in ("openalex_id", "abstract", "abstract_source", "oa_pdf_url", "oa_url", "cited_by_count", "source",
                  "tier_tier", "tier_badge", "tier_signals", "volume", "issue", "pages"):
            if hit.get(k) not in (None, "", []):
                r[k] = hit[k]
        n += 1
    return n


def import_rows(rows: List[Dict]) -> int:
    """Save the "new" rows to the shortlist (origin zotero). Returns the number saved."""
    new = [r for r in rows if r.get("status") == "new"]
    if not new:
        return 0
    run_id = "zotero"
    n = store.save_kept(run_id, new, {r["openalex_id"]: {"why_keep": "Zotero"} for r in new})
    return n


def describe(rows: List[Dict]) -> Dict[str, int]:
    return {"new": sum(1 for r in rows if r.get("status") == "new"),
            "known": sum(1 for r in rows if r.get("status") == "known")}
