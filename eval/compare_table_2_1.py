"""Compare the extraction with Hân's thesis Table 2.1 (FB-30 use 1, A7 acceptance).

    python eval/compare_table_2_1.py                 # the saved extractions in the database
    python eval/compare_table_2_1.py --cache         # the newest JSON per paper in data/extract_cache/
    python eval/compare_table_2_1.py --db path.db --out eval/results/x.json

Table 2.1 (eval/reference/thesis_table_2_1.csv) has no hypothesis labels, signs or pages, so this is
a recall check of NAMES, per paper:
  theory      share of the thesis theories found among the extraction's theories
  role        share of the thesis constructs found with the same role (antecedent / mediator /
              moderator / consequence), and found with any role
  sample_n    the thesis sample size equals the extracted paper_info.sample_n (within 2 %)
  method      the thesis method words agree with the extracted design label
Names match when one name contains the other as whole words ("Trust" ~ "Trust in ChatGPT"), when
rapidfuzz token_sort_ratio >= 85 after lower-casing, or when an acronym in brackets matches (e.g. "Theory of planned behavior (TPB)" ~ "TPB"). Moderators listed as N/A in the thesis
are skipped (Hân reads multi-group analyses as N/A, see eval/reference/README.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

REFERENCE = ROOT / "eval" / "reference" / "thesis_table_2_1.csv"
CACHE_DIR = ROOT / "data" / "extract_cache"
ROLES = ("antecedents", "mediators", "moderators", "consequences")
MATCH = 85
WARNING = ("The [M->O] role rule (core/roles.py, FB-58) was derived from this same Table 2.1, so the "
           "consequence / mediator recall gain measured here is optimistic.")
METHOD_WORDS = {
    "SURVEY_SEM": ("sem", "pls", "structural equation", "cb-sem", "smartpls", "amos"),
    "SURVEY_REGRESSION": ("regression", "ols", "logit", "probit", "anova"),
    "EXPERIMENT": ("experiment", "scenario", "between-subject", "manipulat"),
    "QUALITATIVE_PROPOSITION": ("interview", "qualitative", "thematic", "grounded theory", "netnograph"),
    "CONFIGURATIONAL_QCA_NCA": ("fsqca", "qca", "necessary condition"),
    "META_ANALYSIS": ("meta-analy",),
    "ARCHIVAL_ECONOMETRIC": ("panel", "secondary data", "archival", "econometric"),
}


def split_names(cell: Optional[str]) -> List[str]:
    if not cell or cell.strip().upper() in ("N/A", "NA", "-", ""):
        return []
    return [n.strip() for n in re.split(r";|\n", cell) if n.strip() and n.strip().upper() != "N/A"]


def _acronyms(name: str) -> Set[str]:
    return {a.lower() for a in re.findall(r"\(([A-Z][A-Za-z0-9\-]{1,9})\)", name)} | \
        ({name.strip().lower()} if re.fullmatch(r"[A-Z][A-Z0-9\-]{1,9}", name.strip()) else set())


def _clean(name: str) -> str:
    return re.sub(r"\([^)]*\)", " ", name or "").lower().replace("behaviour", "behavior").strip()


def same(a: str, b: str) -> bool:
    if _acronyms(a) & _acronyms(b):
        return True
    x, y = _clean(a), _clean(b)
    if not x or not y:
        return False
    if re.search(r"\b" + re.escape(x) + r"\b", y) or re.search(r"\b" + re.escape(y) + r"\b", x):
        return True                        # "Trust" ~ "Trust in ChatGPT"
    return fuzz.token_sort_ratio(x, y) >= MATCH


def recall(expected: Iterable[str], found: Iterable[str]) -> Dict:
    expected, found = list(expected), list(found)
    hit = [e for e in expected if any(same(e, f) for f in found)]
    return {"n": len(expected), "hit": len(hit), "missed": [e for e in expected if e not in hit]}


def extraction_roles(ext: Dict, dual_rule: bool = True) -> Dict[str, Set[str]]:
    """Raw construct names by role from one extraction (tested_relationships).
    dual_rule: the three-tier [M->O] rule of core/roles.py (FB-58); False = the rule before it
    (a name that is predicted and predicts something is a mediator)."""
    rows = ext.get("tested_relationships") or []
    mods = set()
    for r in rows:
        for m in re.split(r";|,| and ", r.get("moderator") or ""):
            if m.strip() and m.strip().upper() != "NA":
                mods.add(m.strip())
    if not dual_rule:
        ivs = {r.get("iv") for r in rows if r.get("iv")}
        dvs = {r.get("dv") for r in rows if r.get("dv")}
        meds = {r.get("mediator") for r in rows if r.get("mediator")} | (ivs & dvs)
        return {"antecedents": ivs - dvs - meds, "mediators": meds, "moderators": mods,
                "consequences": dvs - ivs - meds, "any": ivs | dvs | meds | mods, "dual": set()}
    from core.roles import assign_roles
    edges, meds = [], []
    for r in rows:
        iv, dv, m = r.get("iv"), r.get("dv"), r.get("mediator")
        edges.append((iv, dv))
        if m:
            meds.append(m)
            edges += [(iv, m), (m, dv)]
    got = assign_roles(edges, meds, mods)
    names = {n for k in ("antecedents", "mediators", "moderators", "outcomes") for n in got[k]}
    return {"antecedents": got["antecedents"], "mediators": got["mediators"], "moderators": mods,
            "consequences": got["outcomes"], "any": names | mods, "dual": got["dual"]}


def thesis_n(text: str) -> Optional[int]:
    nums = [int(n.replace(",", "")) for n in re.findall(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d{2,6})(?![\d.])", text or "")]
    nums = [n for n in nums if n >= 30 and not 1990 <= n <= 2030]
    return max(nums) if nums else None


def method_ok(text: str, design: Optional[str]) -> Optional[bool]:
    words = METHOD_WORDS.get((design or "").upper())
    if not words:
        return None
    low = (text or "").lower()
    if not any(w in low for ws in METHOD_WORDS.values() for w in ws):
        return None                       # the thesis cell names no method we know
    return any(w in low for w in words)


def load_db(db_path: Path) -> Dict[str, Dict]:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute("SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL").fetchall()
    finally:
        conn.close()
    out = {}
    for ck, js in rows:
        try:
            out[ck] = json.loads(js)
        except (TypeError, ValueError):
            pass
    return out


def load_cache(cache: Path = CACHE_DIR) -> Dict[str, Dict]:
    out, stamp = {}, {}
    for f in sorted(cache.glob("*.json")):
        ck = f.name.split("__")[0]
        if f.stat().st_mtime >= stamp.get(ck, 0):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            out[ck], stamp[ck] = data.get("extraction", data), f.stat().st_mtime
    return out


def compare(reference: List[Dict], extractions: Dict[str, Dict], dual_rule: bool = True) -> Dict:
    papers, totals = [], {k: [0, 0] for k in ("theory", *ROLES, "any_role")}
    n_ok = m_ok = n_cmp = m_cmp = 0
    for ref in reference:
        ck = ref["citekey"]
        ext = extractions.get(ck)
        if ext is None:
            papers.append({"citekey": ck, "status": "not_extracted"})
            continue
        info = ext.get("paper_info") or {}
        theories = [t for t in (info.get("base_theories") or []) if t]
        roles = extraction_roles(ext, dual_rule)
        row = {"citekey": ck, "status": "ok", "prompt_version": (ext.get("run_info") or {}).get("prompt_version"),
               "theory": recall(split_names(ref["theory"]), theories)}
        expected_all = []
        for role in ROLES:
            names = split_names(ref[role])
            expected_all += names
            row[role] = recall(names, roles[role])
        row["any_role"] = recall(expected_all, roles["any"])
        for k in totals:
            totals[k][0] += row[k]["hit"]
            totals[k][1] += row[k]["n"]
        tn, en = thesis_n(ref["sample_and_methods"]), info.get("sample_n")
        row["sample_n"] = {"thesis": tn, "extracted": en,
                           "ok": None if tn is None or en is None else abs(int(en) - tn) <= 0.02 * tn}
        if row["sample_n"]["ok"] is not None:
            n_cmp += 1
            n_ok += row["sample_n"]["ok"]
        design = (ext.get("paper_design") or {}).get("primary_design")
        row["method"] = {"design": design, "ok": method_ok(ref["sample_and_methods"], design)}
        if row["method"]["ok"] is not None:
            m_cmp += 1
            m_ok += row["method"]["ok"]
        papers.append(row)
    summary = {k: {"hit": h, "n": n, "recall": round(h / n, 3) if n else None} for k, (h, n) in totals.items()}
    summary["sample_n"] = {"ok": n_ok, "n": n_cmp}
    summary["method"] = {"ok": m_ok, "n": m_cmp}
    summary["papers_compared"] = sum(1 for p in papers if p["status"] == "ok")
    summary["papers_in_reference"] = len(reference)
    summary["dual_rule"] = dual_rule
    if dual_rule:
        summary["warning"] = WARNING
    return {"summary": summary, "papers": papers}


def main(argv: Optional[List[str]] = None) -> Dict:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=str(ROOT / "research_gap.db"))
    ap.add_argument("--cache", action="store_true", help="use data/extract_cache/ instead of the database")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-dual", action="store_true", help="the role rule before FB-58 (for comparison)")
    args = ap.parse_args(argv)
    with REFERENCE.open(encoding="utf-8-sig") as f:
        reference = list(csv.DictReader(f))
    extractions = load_cache() if args.cache else load_db(Path(args.db))
    report = compare(reference, extractions, dual_rule=not args.no_dual)
    out = Path(args.out) if args.out else ROOT / "eval" / "results" / f"{time.strftime('%Y%m%d_%H%M%S')}_table21.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    s = report["summary"]
    print(f"papers compared: {s['papers_compared']} / {s['papers_in_reference']}")
    for k in ("theory", *ROLES, "any_role"):
        print(f"  {k:<13} recall {s[k]['recall']}  ({s[k]['hit']}/{s[k]['n']})")
    print(f"  sample_n      {s['sample_n']['ok']}/{s['sample_n']['n']} equal")
    print(f"  method        {s['method']['ok']}/{s['method']['n']} agree")
    if s.get("warning"):
        print(f"  NOTE: {s['warning']}")
    print(f"report: {out}")
    return report


if __name__ == "__main__":
    main()
