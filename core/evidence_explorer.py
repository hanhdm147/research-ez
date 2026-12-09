"""Summarize tested hypotheses and compare reported outcomes."""

from collections import defaultdict

from core import framing

_FIELDS = ("item_id", "citation", "x", "y", "xk", "yk", "result", "quote", "page", "citekey")
_RESULTS = ("supported", "not_supported", "partial")
_EVIDENCE_FIELDS = ("item_id", "citation", "year", "quote", "page", "citekey")


def hypothesis_rows(items):
    years = {item["item_id"]: item.get("year") for item in items}
    return [{**{key: row.get(key) for key in _FIELDS}, "year": years[row["item_id"]]}
            for row in framing.tested_hypotheses(items)]


def _construct_table(rows, side):
    key = side + "k"
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    table = []
    for option in framing.construct_options(rows, side):
        entries = groups[option["key"]]
        years = [row["year"] for row in entries if row["year"]]
        table.append({key: option["key"], "name": option["name"], "papers": option["papers"],
                      "hyps": len(entries), "first_year": min(years, default=None),
                      "latest_year": max(years, default=None)})
    return table


def y_table(rows):
    newest = max((row["year"] for row in rows if row["year"]), default=0)
    table = _construct_table(rows, "y")
    for row in table:
        latest = row["latest_year"]
        row["emerging"] = row["papers"] <= 2 and latest is not None and latest >= newest - 1
    return table


def x_for_y(rows, yk):
    return _construct_table([row for row in rows if row["yk"] == yk], "x")


def outcome_conflicts(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["result"] in _RESULTS:
            groups[row["xk"], row["yk"]].append(row)
    conflicts = []
    for (xk, yk), entries in sorted(groups.items()):
        if len({row["item_id"] for row in entries}) < 2:
            continue
        camps = defaultdict(list)
        for row in entries:
            camps[row["result"]].append({key: row[key] for key in _EVIDENCE_FIELDS})
        if len(camps) >= 2:
            conflicts.append({"x": framing.construct_options(entries, "x")[0]["name"],
                              "y": framing.construct_options(entries, "y")[0]["name"],
                              "xk": xk, "yk": yk, "camps": dict(camps)})
    return conflicts
