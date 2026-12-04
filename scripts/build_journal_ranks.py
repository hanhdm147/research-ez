"""Build data/journal_ranks.json once: the OpenAlex source id and ISSNs of every journal of the
Tier-1 baskets (FT50 2026, UTD24, AIS Senior Scholars' basket) listed in core/journal_rank.py.

    python scripts/build_journal_ranks.py

One /sources search per journal (about 60 calls, $0.001 each = about $0.06 of the free $1/day).
A journal is matched only when its normalised name equals the OpenAlex display name, or a
display name of the top results is at least 95 similar (rapidfuzz) and the source is a journal;
everything else is listed under "unmatched" for a manual check. The file holds public facts
(journal names, ISSNs, OpenAlex ids, CC0) and is committed.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dotenv import load_dotenv  # noqa: E402
from rapidfuzz import fuzz  # noqa: E402

from core import openalex as oa  # noqa: E402
from core.journal_rank import AIS_BASKET, FT50, UTD24, norm  # noqa: E402

LISTS = (("FT50", FT50), ("UTD24", UTD24), ("AIS-11", AIS_BASKET))


def names_by_list():
    out = {}
    for label, block in LISTS:
        for raw in block.replace("\n", " ").split(";"):
            name = raw.strip()
            if name:
                out.setdefault(norm(name), {"name": name, "lists": []})["lists"].append(label)
    return out


def match(client, name: str):
    data = client.get("/sources", {"search": name, "per_page": 5,
                                   "select": "id,display_name,issn,issn_l,type,works_count"}) or {}
    best, best_score = None, 0.0
    for s in data.get("results") or []:
        if (s.get("type") or "") not in ("journal", ""):
            continue
        score = 100.0 if norm(s.get("display_name")) == norm(name) else fuzz.ratio(norm(s.get("display_name")), norm(name))
        if score > best_score:
            best, best_score = s, score
    return (best, best_score) if best is not None and best_score >= 95 else (None, best_score)


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENALEX_API_KEY", "")
    if not key:
        print("OPENALEX_API_KEY is missing in .env (Settings -> API keys).")
        return 1
    client = oa.Client(key)
    journals, unmatched = [], []
    for _, item in sorted(names_by_list().items()):
        src, score = match(client, item["name"])
        if src is None:
            unmatched.append({"name": item["name"], "lists": item["lists"], "best_score": round(score, 1)})
            print(f"  ?  {item['name']}  (best {score:.0f})")
            continue
        journals.append({"name": item["name"], "lists": item["lists"], "source_id": oa.short_id(src["id"]),
                         "display_name": src.get("display_name"), "issn": src.get("issn") or [],
                         "issn_l": src.get("issn_l")})
        print(f"  ok {item['name']} -> {src.get('display_name')} {oa.short_id(src['id'])}")
    out = {"built_at": date.today().isoformat(),
           "source": "OpenAlex /sources (CC0); lists from core/journal_rank.py (FT50 2026, UTD24, AIS basket)",
           "journals": journals, "unmatched": unmatched}
    path = ROOT / "data" / "journal_ranks.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(journals)} matched, {len(unmatched)} unmatched -> {path}  ({client.calls} calls, ${client.cost_usd:.3f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
