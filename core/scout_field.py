"""Zero-token criteria parsing and OpenAlex journal radar."""
from collections import Counter
from datetime import date
import re
from time import monotonic
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from core import journal_tiers as jt, scout_search as ss

ALIASES = {
    "Information Systems": ("hệ thống thông tin", "資訊系統"),
    "Marketing": ("tiếp thị", "行銷", "市場營銷"),
    "Management": ("quản trị", "管理"),
    "Computer Science": ("khoa học máy tính", "電腦科學", "資訊科學"),
    "Finance": ("tài chính", "金融", "財務"),
    "Education": ("giáo dục", "教育"),
    "Tourism & Hospitality": ("du lịch", "觀光", "旅遊", "tourism", "hospitality"),
}
ScanMode = Literal["newest_top", "most_cited", "rising"]


class Criteria(BaseModel):
    fields: list[str] = Field(default_factory=list)
    journal: str = ""
    min_tier: Literal[0, 1, 2, 3] = 2
    scan_mode: ScanMode = "newest_top"
    year_from: int | None = None
    year_to: int | None = None
    keywords: str = ""


    @field_validator("fields")
    @classmethod
    def unique_fields(cls, fields: list[str]) -> list[str]:
        unique = {}
        for field in fields:
            if key := jt.category_key(field):
                unique.setdefault(key, " ".join(field.split()))
        return list(unique.values())


class TopicSummary(BaseModel):
    topics: dict[str, list[str]] = Field(default_factory=dict)


def field_options(catalog):
    return sorted(Criteria(fields=[*ALIASES, *(field for row in catalog for field in row["fields"])]).fields)


def parse_criteria(text: str, fields=()) -> Criteria:
    text_lower = text.casefold()
    names = {**ALIASES, **{field: ALIASES.get(field, ()) for field in fields}}
    spans = []
    for name, aliases in names.items():
        for alias in (name, *aliases):
            pattern = re.escape(alias.casefold())
            if alias.isascii():
                pattern = r"(?<!\w)" + pattern + r"(?!\w)"
            spans.extend((match.start(), match.end(), name) for match in re.finditer(pattern, text_lower))
    occupied = []
    matches = set()
    for left, right, name in sorted(spans, key=lambda span: span[0] - span[1]):
        if not any(left < end and right > start for start, end in occupied):
            occupied.append((left, right))
            matches.add(name)
    matches = [name for name in names if name in matches]
    scan_mode = "newest_top"
    if re.search(r"rising|trending|bùng nổ|熱門|新興", text_lower):
        scan_mode = "rising"
    elif re.search(r"most cited|highly cited|trích dẫn cao|高被引|引用最高", text_lower):
        scan_mode = "most_cited"
    tiers = re.search(r"(?:\bt\s*|\btop\s*)([123])(?:\s*[-–]\s*t?([23]))?|第\s*([123])\s*級", text_lower)
    tier = int(next(group for group in reversed(tiers.groups()) if group)) if tiers else 2
    if re.search(r"all tiers|tất cả|所有期刊|不限", text_lower):
        tier = 0
    years = [int(year) for year in re.findall(r"(?<!\d)(?:19\d\d|20\d\d)(?!\d)", text)]
    journal = re.search(r'(?:journal|tạp chí|期刊)\s*[:：]?\s*["“]([^"”]+)["”]', text, re.I)
    keywords = re.search(r'(?:keywords?|từ khóa|關鍵字)\s*[:：]?\s*["“]([^"”]+)["”]', text, re.I)
    return Criteria(fields=matches, journal=journal[1] if journal else "", min_tier=tier,
                    scan_mode=scan_mode, year_from=min(years) if years else None,
                    year_to=max(years) if years else None, keywords=keywords[1] if keywords else "")


def year_range(criteria: Criteria, current_year: int) -> tuple[int | None, int]:
    end = criteria.year_to or current_year
    start = criteria.year_from
    if criteria.scan_mode == "rising":
        start = max(start or current_year - 2, current_year - 2)
    elif criteria.scan_mode == "newest_top" and start is None:
        start = end - 1
    return start, end


def matching_journals(criteria: Criteria, catalog) -> list[dict]:
    wanted = {jt.category_key(name) for name in criteria.fields}
    matches = [
        row for row in catalog
        if (not criteria.journal or criteria.journal.casefold() in row["title"].casefold())
        and (not wanted or wanted.intersection(map(jt.category_key, row["fields"])))
        and jt.passes(row["tier"], criteria.min_tier)
    ]
    return sorted(matches, key=lambda row: (
        bool(row["fields"] and jt.category_key(row["fields"][0]) in wanted),
        row.get("sjr") or 0,
    ), reverse=True)


def journal_issns(criteria: Criteria, catalog) -> list[str]:
    return list(dict.fromkeys(
        issn.upper() for row in matching_journals(criteria, catalog) for issn in row["issns"]
        if re.fullmatch(r"\d{4}-\d{3}[\dXx]", issn)
    ))


def _ids(client, entity, search, prefix, count):
    results = (client.get(f"/{entity}", {"search": search, "per_page": count}) or {}).get("results", [])
    ids = [str(item.get("id", "")).rsplit("/", 1)[-1] for item in results]
    return [id_ for id_ in ids if re.fullmatch(prefix + r"\d+", id_)]


def sort_key(row: dict, mode: ScanMode) -> tuple:
    metric = row.get("radar_metric") or 0
    published = row.get("publication_date") or str(row.get("year") or "")
    return (published, metric) if mode == "newest_top" else (metric, published)


def scan(client, criteria: Criteria, current_year: int | None = None) -> dict:
    clock = monotonic()
    current_year = current_year or date.today().year
    start, end = year_range(criteria, current_year)
    filters = [ss.build_filter(start, end)]
    sort = "publication_date:desc" if criteria.scan_mode == "newest_top" else "cited_by_count:desc"
    catalog = jt.radar_catalog()
    fields = criteria.fields or [""]
    quota, remainder = divmod(180, len(fields))
    candidates = {}
    all_rows = []
    estimated = False
    for index, field in enumerate(fields):
        limit = quota + (index < remainder)
        if not limit:
            break
        scoped = criteria.model_copy(update={"fields": [field] if field else []})
        matches = matching_journals(scoped, catalog) if field or criteria.journal else []
        by_issn = {issn.upper(): entry for entry in reversed(matches) for issn in entry["issns"]}
        issns = journal_issns(scoped, matches)
        if issns:
            batches = [["primary_location.source.issn:" + "|".join(issns[i:i + 20])]
                       for i in range(0, len(issns), 20)]
        elif field and any(jt.category_key(field) in map(jt.category_key, entry["fields"]) for entry in catalog):
            batches = []
        else:
            estimated = True
            source_ids = _ids(client, "sources", criteria.journal, "S", 3) if criteria.journal else []
            topic_ids = _ids(client, "topics", field, "T", 3) if field else []
            batches = []
            if (source_ids or not criteria.journal) and (topic_ids or not field):
                batches = [[f"{name}:{'|'.join(ids)}" for name, ids in (
                    ("primary_location.source.id", source_ids), ("topics.id", topic_ids)) if ids]]
        groups = []
        for batch in batches:
            params = {"filter": ",".join([*filters, *batch]), "sort": sort,
                      "per_page": min(100, max(20, limit * 2)),
                      "select": ss.SELECT + ",publication_date"}
            if criteria.keywords.strip():
                params["search"] = criteria.keywords.strip()
            works = (client.get("/works", params) or {}).get("results") or []
            if limit > 100 and len(works) == 100:
                works = works + ((client.get("/works", dict(params, page=2)) or {}).get("results") or [])
            group = []
            for work in works:
                row = ss.to_row(work)
                source = row.get("source") or {}
                entry = next((by_issn[key] for key in jt._issn_keys(
                    [((work.get("primary_location") or {}).get("source") or {}).get("issn_l") or "",
                     *(source.get("issn") or [])]) if key in by_issn), {})
                row.update(matched_field=field, publication_date=work.get("publication_date") or "",
                           radar_topics=[topic["display_name"] for topic in work.get("topics") or []
                                         if topic.get("display_name")],
                           sjr=entry.get("sjr", 0), radar_catalog_tier=entry.get("tier", 0),
                           radar_primary=bool(field and entry.get("fields")
                                              and jt.category_key(entry["fields"][0]) == jt.category_key(field)),
                           relevance=0.0)
                citations = row.get("cited_by_count") or 0
                age = max(1, current_year - (row.get("year") or current_year) + 1)
                row["radar_metric"] = round(citations / age, 2) if criteria.scan_mode == "rising" else citations
                group.append(row)
            groups.append(group)
            all_rows.extend(group)
        ranked = sorted(ss.merge(groups), key=lambda row: (
            row["radar_primary"], sort_key(row, criteria.scan_mode), row["sjr"]), reverse=True)
        candidates[field] = (limit, ranked[:max(40, limit * 2)])

    ranked = [row for _, group in candidates.values() for row in group]
    ss.apply_tiers(ranked, client, estimate_top=25)
    for row in ranked:
        if row["radar_catalog_tier"]:
            row["tier_tier"] = row["radar_catalog_tier"]
    ss.score(ranked, start, end)
    selected = []
    seen = set()
    queues = {field: iter(ss.filter_tier(group, criteria.min_tier))
              for field, (_, group) in candidates.items()}
    primary_owners = {row.get("doi") or row["openalex_id"]: field
                      for field, (_, group) in candidates.items() for row in group if row["radar_primary"]}
    for position in range(quota + bool(remainder)):
        for field, (limit, _) in candidates.items():
            if position >= limit:
                continue
            for row in queues[field]:
                identity = row.get("doi") or row["openalex_id"]
                if identity not in seen and primary_owners.get(identity, field) == field:
                    selected.append(row)
                    seen.add(identity)
                    break
    counts_by_field = Counter(row["matched_field"] for row in selected)
    for field, (limit, group) in candidates.items():
        for row in ss.filter_tier(group, criteria.min_tier):
            if counts_by_field[field] == limit:
                break
            identity = row.get("doi") or row["openalex_id"]
            if identity not in seen:
                selected.append(row)
                seen.add(identity)
                counts_by_field[field] += 1
    topics_by_field = {}
    for field in candidates:
        counts = Counter(topic for row in selected if row["matched_field"] == field
                         for topic in dict.fromkeys(row["radar_topics"]))
        topics_by_field[field] = [topic for topic, _ in counts.most_common(3)]
    selected.sort(key=lambda row: sort_key(row, criteria.scan_mode), reverse=True)
    return {"rows": selected, "topics_by_field": topics_by_field,
            "topics": list(dict.fromkeys(topic for topics in topics_by_field.values() for topic in topics)),
            "estimated": estimated, "counts": {"returned": len(all_rows), "unique": len(ss.merge([all_rows]))},
            "calls": client.calls, "cost_usd": client.cost_usd, "seconds": round(monotonic() - clock, 2)}
