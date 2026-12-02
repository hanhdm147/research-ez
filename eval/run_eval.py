"""Evaluation harness (step 3C): compare extracted relationships with the gold answer key.

Run from the project root:
    python eval/run_eval.py                       # the current database ("live")
    python eval/run_eval.py live before_2a v3     # compare several versions side by side
    python eval/run_eval.py live --detail         # also print the gold <-> model match table
    python eval/run_eval.py live --papers Kim_2023
A label is "live" (papers.extraction_json in research_gap.db) or a folder in eval/output/
made by eval/snapshot.py.

What is measured, per paper and per label
  - recall_core : share of gold rows with priority "core" that the model found
  - precision   : share of model rows that match a gold row (core or optional)
  - sign_acc    : among matched rows, share with the same functional_form
  - quote check : VERIFIED / PAGE_FIXED / UNVERIFIED, recomputed with core/verify.py on the
                  page text in the database, so old and new snapshots are checked the same way
  - why UNVERIFIED: table_numbers / stitched / page_break / paraphrased / not_found
  - hyp_quotes  : quotes that look like a hypothesis statement (rule 7 of the prompt)
  - broken      : quotes with broken characters such as "Î²"
  - design      : (prompt v4) share of rows with study_id, sample and effect_size filled in
                  (mean of the three fill rates)
  - study_ok    : among matched rows whose gold row names a study, share with the same study
                  label ("Study 2" == "study 2"; null == single study)
Papers without a gold file still get the quote numbers.

Matching (no AI call, same result every run)
  A model row and a gold row can match only if they have the same structural_role.
  Names are compared with rapidfuzz after simple cleaning (lower case, text in brackets
  removed, "×" -> "x"), against the gold name and all its aliases. Moderators must have the
  same number of parts ("Experience x Lower skilled" never matches "Experience").
  Pairs are matched one-to-one, best score first; same functional_form and a page within
  +-1 only break ties. A leftover model row that matches a leftover gold row with iv and dv
  swapped is reported as "swapped" (error type "wrong column").
Output: terminal tables + eval/results/<time>_summary.csv and <time>_matches.csv (Excel).
"""

import argparse
import csv
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.verify import clean, verify_quote  # noqa: E402

DB_PATH = ROOT / "research_gap.db"
GOLD_DIR = ROOT / "eval" / "gold"
OUTPUT_DIR = ROOT / "eval" / "output"
RESULTS_DIR = ROOT / "eval" / "results"

NAME_MIN = 70        # minimum similarity (0-100) of iv, dv and moderator for a match
TIE_BONUS_SIGN = 2   # small bonus: same functional_form (only breaks near-ties)
TIE_BONUS_PAGE = 1   # small bonus: page within +-1 of the gold page
BROKEN_MARKS = ("Ã", "Î", "â€", "â\x80")


# ============================================================ loading
def load_gold(citekey: str) -> Optional[dict]:
    path = GOLD_DIR / f"{citekey}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_predictions(label: str) -> Dict[str, dict]:
    """{citekey: {"rels": [...], "run_info": {...} or None}} for one label."""
    out: Dict[str, dict] = {}
    if label == "live":
        conn = sqlite3.connect(DB_PATH)
        for citekey, raw in conn.execute(
                "SELECT citekey, extraction_json FROM papers WHERE extraction_json IS NOT NULL"):
            data = json.loads(raw)
            out[citekey] = {"rels": data.get("tested_relationships", []), "run_info": data.get("run_info")}
        conn.close()
        return out
    folder = OUTPUT_DIR / label
    if not folder.is_dir():
        raise SystemExit(f"Unknown label '{label}': no folder {folder} (use 'live' or a snapshot name)")
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        citekey = data.get("citekey") or path.stem
        out[citekey] = {"rels": data.get("tested_relationships", []), "run_info": data.get("run_info")}
    return out


def load_pages(citekey: str) -> Dict[int, str]:
    conn = sqlite3.connect(DB_PATH)
    pages = dict(conn.execute("SELECT page_number, text FROM pages WHERE citekey = ?", (citekey,)))
    conn.close()
    return pages


# ============================================================ name similarity
def norm_name(text: Optional[str], keep_brackets: bool = False) -> str:
    """'Experience (number of batches)' -> 'experience'; '×' -> 'x'.
    keep_brackets=True keeps the text in brackets (prompt v4 writes the compared levels
    there: 'Ranking method (data-rich algorithm vs. inspector ranking)')."""
    t = (text or "").lower().replace("×", " x ").replace("*", " x ")
    if not keep_brackets:
        t = re.sub(r"\([^)]*\)", " ", t)      # drop "(how it is measured)"
    t = re.sub(r"[^a-z0-9#%x ]+", " ", t)
    return " ".join(t.split())


def name_sim(pred: Optional[str], gold: str, aliases: List[str]) -> float:
    """Best similarity of a model name with the gold name or one of its aliases.
    Mean of token_sort and token_set: 'refund rate' vs 'batch refund rate' scores high, but
    'batch refund rate' vs 'interquartile difference of batch refund rate' does not reach 100."""
    best = 0.0
    for keep in (False, True):  # with and without the text in brackets; the best counts
        p = norm_name(pred, keep)
        if not p:
            continue
        for g in [gold, *aliases]:
            g = norm_name(g, keep)
            if g:
                best = max(best, (fuzz.token_sort_ratio(p, g) + fuzz.token_set_ratio(p, g)) / 2)
    return best


def split_parts(text: Optional[str]) -> List[str]:
    """'Experience x Lower skilled (...)' -> ['experience', 'lower skilled']."""
    t = norm_name(text)
    return [p.strip() for p in re.split(r"\bx\b|\band\b|,", t) if p.strip()]


def moderator_sim(pred: Optional[str], gold: Optional[str], aliases: List[str]) -> float:
    """Moderators match only with the same number of parts; then the parts are compared."""
    if not pred and not gold:
        return 100.0
    if not pred or not gold:
        return 0.0
    best = 0.0
    pred_parts = split_parts(pred)
    for g in [gold, *aliases]:
        gold_parts = split_parts(g)
        if not gold_parts or len(gold_parts) != len(pred_parts):
            continue
        remaining, total = list(gold_parts), 0.0
        for pp in pred_parts:  # each model part takes its best remaining gold part
            scores = [(fuzz.token_sort_ratio(pp, gp) + fuzz.token_set_ratio(pp, gp)) / 2 for gp in remaining]
            k = max(range(len(scores)), key=scores.__getitem__)
            total += scores[k]
            remaining.pop(k)
        best = max(best, total / len(pred_parts))
    return best


def pair_score(pred: dict, gold: dict, swapped: bool = False) -> float:
    """0 if the rows cannot match; otherwise the mean name similarity (+ tiny tie-breaks)."""
    if pred.get("structural_role") != gold.get("structural_role"):
        return 0.0
    p_iv, p_dv = (pred.get("dv"), pred.get("iv")) if swapped else (pred.get("iv"), pred.get("dv"))
    iv = name_sim(p_iv, gold["iv"], gold.get("iv_aliases", []))
    dv = name_sim(p_dv, gold["dv"], gold.get("dv_aliases", []))
    sims = [iv, dv]
    if gold.get("structural_role") == "moderation" or pred.get("moderator") or gold.get("moderator"):
        sims.append(moderator_sim(pred.get("moderator"), gold.get("moderator"),
                                  gold.get("moderator_aliases", [])))
    if gold.get("structural_role") == "mediation" or pred.get("mediator") or gold.get("mediator"):
        sims.append(name_sim(pred.get("mediator"), gold.get("mediator") or "", []))
    if min(sims) < NAME_MIN:
        return 0.0
    score = sum(sims) / len(sims)
    if pred.get("functional_form") == gold.get("functional_form"):
        score += TIE_BONUS_SIGN
    page = pred.get("_page_checked", pred.get("page"))
    if isinstance(page, int) and isinstance(gold.get("page"), int) and abs(page - gold["page"]) <= 1:
        score += TIE_BONUS_PAGE
    return score


def match(gold_rels: List[dict], pred_rels: List[dict]) -> dict:
    """One-to-one matching, best score first. Returns pairs and leftovers (indexes)."""
    candidates = []
    for pi, p in enumerate(pred_rels):
        for gi, g in enumerate(gold_rels):
            s = pair_score(p, g)
            if s > 0:
                candidates.append((s, pi, gi))
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))  # deterministic order
    used_p, used_g, pairs = set(), set(), []
    for s, pi, gi in candidates:
        if pi not in used_p and gi not in used_g:
            used_p.add(pi)
            used_g.add(gi)
            pairs.append((pi, gi, s))
    # leftovers: is the row there with iv and dv swapped?
    swapped = []
    for pi in range(len(pred_rels)):
        if pi in used_p:
            continue
        best = max(((pair_score(pred_rels[pi], gold_rels[gi], swapped=True), gi)
                    for gi in range(len(gold_rels)) if gi not in used_g), default=(0, None))
        if best[0] > 0:
            used_p.add(pi)
            used_g.add(best[1])
            swapped.append((pi, best[1], best[0]))
    return {"pairs": sorted(pairs, key=lambda x: x[1]), "swapped": swapped,
            "extra": [pi for pi in range(len(pred_rels)) if pi not in used_p],
            "missed": [gi for gi in range(len(gold_rels)) if gi not in used_g]}


# ============================================================ quotes
HYP_PATTERNS = [
    re.compile(r"^\W*H\d+[a-z]?\s*[:.)]", re.I),                       # "H1: ..."
    re.compile(r"\b(we|i)\s+(hypothesi[sz]e|predict|propose|expect)\b", re.I),
    re.compile(r"\bwill\s+(be\s+)?(positively|negatively|significantly)\b", re.I),
    re.compile(r"\bwill\s+(positively|negatively)?\s*(influence|affect|increase|decrease|moderate)\b", re.I),
]


def looks_like_hypothesis(quote: str) -> bool:
    return any(p.search(quote or "") for p in HYP_PATTERNS)


def unverified_reason(quote: str, page: Optional[int], pages: Dict[int, str], score: float) -> str:
    """Why a quote was not found (rough, rule-based)."""
    q = quote or ""
    if "..." in q or "…" in q:
        return "stitched"
    tokens = q.split()
    numeric = sum(bool(re.fullmatch(r"[\d.,%()=<>βγ:;+\-–]+|p|vs\.?|n", t, re.I)) for t in tokens)
    if tokens and numeric / len(tokens) >= 0.4:
        return "table_numbers"
    # a sentence that runs from one page onto the next with a running header in between
    # (the page change can be anywhere in the sentence, so several cut points are tried)
    cq = clean(q)
    if len(cq) >= 40 and isinstance(page, int):
        for n in (page - 1, page):
            if n in pages and n + 1 in pages:
                a, b = clean(pages[n]), clean(pages[n + 1])
                for k in range(2, 9):  # cut at 20%, 30%, ... 80% of the quote
                    cut = cq.rfind(" ", 0, len(cq) * k // 10)
                    if cut > 10 and fuzz.partial_ratio(cq[:cut], a) >= 90 \
                            and fuzz.partial_ratio(cq[cut:], b) >= 90:
                        return "page_break"
    return "paraphrased" if score >= 60 else "not_found"


def check_quotes(rels: List[dict], pages: Dict[int, str]) -> List[dict]:
    """Add _verify, _page_checked, _reason, _hyp, _broken to each row (in place) and return it."""
    for r in rels:
        status, score, found = verify_quote(r.get("quote"), r.get("page"), pages)
        r["_verify"], r["_score"] = status, score
        r["_page_checked"] = found if found is not None else r.get("page")
        r["_reason"] = unverified_reason(r.get("quote"), r.get("page"), pages, score) \
            if status == "UNVERIFIED" else ""
        r["_hyp"] = looks_like_hypothesis(r.get("quote"))
        r["_broken"] = any(m in (r.get("quote") or "") for m in BROKEN_MARKS)
    return rels


# ============================================================ design fields (prompt v4)
DESIGN_FIELDS = ("study_id", "sample", "effect_size")


def design_fill(rels: List[dict]) -> dict:
    """Share of rows with each design field filled in, and their mean ('design')."""
    if not rels:
        return {"fill_study": None, "fill_sample": None, "fill_effect": None, "design": None}
    rates = [sum(bool(str(r.get(f) or "").strip()) for r in rels) / len(rels) for f in DESIGN_FIELDS]
    return {"fill_study": rates[0], "fill_sample": rates[1], "fill_effect": rates[2],
            "design": sum(rates) / len(rates)}


def study_key(label: Optional[str]) -> str:
    """'Study 2A' -> 'study 2a'; None / '' / 'NA' -> ''."""
    t = " ".join(str(label or "").lower().split())
    return "" if t in ("", "na", "n/a", "none", "null") else t


# ============================================================ one paper, one label
def evaluate_paper(citekey: str, label: str, pred: dict, gold: Optional[dict],
                   pages: Dict[int, str]) -> Tuple[dict, List[dict]]:
    rels = check_quotes([dict(r) for r in pred["rels"]], pages)
    info = pred.get("run_info") or {}
    s = {"label": label, "citekey": citekey, "model": info.get("model", "?"),
         "prompt": info.get("prompt_version", "?"), "n_pred": len(rels),
         "verified": sum(r["_verify"] == "VERIFIED" for r in rels),
         "page_fixed": sum(r["_verify"] == "PAGE_FIXED" for r in rels),
         "unverified": sum(r["_verify"] == "UNVERIFIED" for r in rels),
         "hyp_quotes": sum(r["_hyp"] for r in rels), "broken": sum(r["_broken"] for r in rels)}
    reasons: Dict[str, int] = {}
    for r in rels:
        if r["_reason"]:
            reasons[r["_reason"]] = reasons.get(r["_reason"], 0) + 1
    s["unverified_why"] = " ".join(f"{k}={v}" for k, v in sorted(reasons.items()))
    s.update(design_fill(rels))
    detail: List[dict] = []
    if not gold:
        s.update(gold="-", gold_core=None)
        return s, detail

    g = gold["relationships"]
    m = match(g, rels)
    core_ids = {i for i, r in enumerate(g) if r.get("priority") == "core"}
    matched = [(pi, gi) for pi, gi, _ in m["pairs"]]
    matched_core = [gi for _, gi in matched if gi in core_ids]
    sign_ok = sum(rels[pi].get("functional_form") == g[gi].get("functional_form") for pi, gi in matched)
    s.update(gold=gold.get("status", "?"), gold_core=len(core_ids), gold_optional=len(g) - len(core_ids),
             matched_core=len(matched_core), matched_optional=len(matched) - len(matched_core),
             missed_core=len(core_ids) - len(matched_core), extra=len(m["extra"]),
             swapped=len(m["swapped"]),
             sign_wrong=len(matched) - sign_ok,
             recall_core=len(matched_core) / len(core_ids) if core_ids else None,
             precision=len(matched) / len(rels) if rels else None,
             sign_acc=sign_ok / len(matched) if matched else None,
             found_core_ids=" ".join(g[gi]["gold_id"] for gi in sorted(matched_core)))
    with_study = [(pi, gi) for pi, gi in matched if g[gi].get("study")]
    s["study_ok"] = (sum(study_key(rels[pi].get("study_id")) == study_key(g[gi]["study"])
                         for pi, gi in with_study) / len(with_study)) if with_study else None

    def pred_text(r):
        mod = f" [mod: {r.get('moderator')}]" if r.get("moderator") else ""
        return f"{r.get('iv')} -> {r.get('dv')}{mod}"

    score_of = {(pi, gi): sc for pi, gi, sc in m["pairs"]}
    pred_of_gold = {gi: pi for pi, gi in matched}
    swapped_of_gold = {gi: pi for pi, gi, _ in m["swapped"]}
    for gi, gr in enumerate(g):
        row = {"label": label, "citekey": citekey, "gold_id": gr["gold_id"], "priority": gr.get("priority"),
               "gold_rel": pred_text(gr), "gold_form": gr.get("functional_form"), "gold_page": gr.get("page")}
        if gi in pred_of_gold:
            pi = pred_of_gold[gi]
            pr = rels[pi]
            ok = pr.get("functional_form") == gr.get("functional_form")
            row.update(result="found" if ok else "found_wrong_sign", pred_row=pi + 1, pred_rel=pred_text(pr),
                       pred_form=pr.get("functional_form"), score=round(score_of[(pi, gi)], 1),
                       quote_check=pr["_verify"], quote_page=pr["_page_checked"])
        elif gi in swapped_of_gold:
            pi = swapped_of_gold[gi]
            row.update(result="swapped_iv_dv", pred_row=pi + 1, pred_rel=pred_text(rels[pi]),
                       pred_form=rels[pi].get("functional_form"), quote_check=rels[pi]["_verify"])
        else:
            row.update(result="missed" if gr.get("priority") == "core" else "optional_not_found")
        detail.append(row)
    for pi in m["extra"]:
        pr = rels[pi]
        detail.append({"label": label, "citekey": citekey, "gold_id": "-", "result": "extra",
                       "pred_row": pi + 1, "pred_rel": pred_text(pr), "pred_form": pr.get("functional_form"),
                       "quote_check": pr["_verify"], "quote_page": pr["_page_checked"],
                       "note": pr["_reason"]})
    return s, detail


# ============================================================ report
def pct(x: Optional[float]) -> str:
    return "-" if x is None else f"{100 * x:.0f}%"


def print_table(rows: List[List[str]], header: List[str]) -> None:
    widths = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = "  ".join(f"{{:<{w}}}" for w in widths)
    print(line.format(*header))
    print(line.format(*["-" * w for w in widths]))
    for r in rows:
        print(line.format(*[str(x) for x in r]))


def overall(summaries: List[dict]) -> List[List[str]]:
    """Micro-average per label over the papers that have a gold file."""
    out = []
    for label in dict.fromkeys(s["label"] for s in summaries):
        ss = [s for s in summaries if s["label"] == label and s.get("gold_core") is not None]
        if not ss:
            continue
        core = sum(s["gold_core"] for s in ss)
        mc = sum(s["matched_core"] for s in ss)
        matched = sum(s["matched_core"] + s["matched_optional"] for s in ss)
        npred = sum(s["n_pred"] for s in ss)
        wrong = sum(s["sign_wrong"] for s in ss)
        out.append([label, len(ss), f"{mc}/{core}", pct(mc / core if core else None),
                    pct(matched / npred if npred else None),
                    pct((matched - wrong) / matched if matched else None),
                    sum(s["extra"] for s in ss), sum(s["swapped"] for s in ss)])
    return out


def stability(summaries: List[dict]) -> List[List[str]]:
    """For each paper with gold: overlap (Jaccard) of the core rows found by each label vs the first."""
    rows = []
    labels = list(dict.fromkeys(s["label"] for s in summaries))
    if len(labels) < 2:
        return rows
    by = {(s["label"], s["citekey"]): s for s in summaries if s.get("gold_core") is not None}
    for citekey in sorted({c for _, c in by}):
        base = by.get((labels[0], citekey))
        if not base:
            continue
        a = set(base["found_core_ids"].split())
        for label in labels[1:]:
            other = by.get((label, citekey))
            if not other:
                continue
            b = set(other["found_core_ids"].split())
            jac = len(a & b) / len(a | b) if a | b else 1.0
            rows.append([citekey, f"{labels[0]} vs {label}", len(a), len(b), len(a & b), pct(jac),
                         " ".join(sorted(a - b)) or "-", " ".join(sorted(b - a)) or "-"])
    return rows


def main() -> None:
    sys.stdout.reconfigure(errors="replace")  # a Windows console may not show every character
    ap = argparse.ArgumentParser(description="Compare extractions with the gold answer key.")
    ap.add_argument("labels", nargs="*", default=["live"], help="'live' and/or snapshot folder names")
    ap.add_argument("--papers", default="", help="comma-separated citekeys (default: all)")
    ap.add_argument("--detail", action="store_true", help="print the gold <-> model match table")
    ap.add_argument("--no-save", action="store_true", help="do not write CSV files")
    args = ap.parse_args()
    wanted = {p.strip() for p in args.papers.split(",") if p.strip()}

    summaries, details = [], []
    page_cache: Dict[str, Dict[int, str]] = {}
    for label in args.labels:
        for citekey, pred in sorted(load_predictions(label).items()):
            if wanted and citekey not in wanted:
                continue
            if citekey not in page_cache:
                page_cache[citekey] = load_pages(citekey)
            s, d = evaluate_paper(citekey, label, pred, load_gold(citekey), page_cache[citekey])
            summaries.append(s)
            details.extend(d)
    if not summaries:
        print("Nothing to evaluate.")
        return

    print("\n=== Per paper ===")
    print_table([[s["citekey"], s["label"], s["model"][:28], s["prompt"], s["n_pred"],
                  f"{s.get('matched_core', '-')}/{s['gold_core']}" if s.get("gold_core") is not None else "-",
                  pct(s.get("recall_core")), pct(s.get("precision")), pct(s.get("sign_acc")),
                  s.get("extra", "-"), f"{s['verified']}/{s['page_fixed']}/{s['unverified']}",
                  s["unverified_why"] or "-", s["hyp_quotes"], s["broken"],
                  pct(s.get("design")), pct(s.get("study_ok"))] for s in summaries],
                ["paper", "label", "model", "prompt", "rows", "core found", "recall", "precision",
                 "sign ok", "extra", "V/PF/U", "why U", "hyp", "broken", "design", "study ok"])

    tot = overall(summaries)
    if tot:
        print("\n=== Overall (papers with a gold file) ===")
        print_table(tot, ["label", "papers", "core found", "recall", "precision", "sign ok", "extra", "swapped"])
    stab = stability(summaries)
    if stab:
        print("\n=== Stability: same core rows found? ===")
        print_table(stab, ["paper", "labels", "n A", "n B", "both", "overlap", "only A", "only B"])
    drafts = sorted({s["citekey"] for s in summaries if s.get("gold") == "draft"})
    if drafts:
        print(f"\nNote: gold still 'draft' for {', '.join(drafts)}")

    if args.detail:
        for (label, citekey) in dict.fromkeys((d["label"], d["citekey"]) for d in details):
            print(f"\n=== Match table: {citekey} / {label} ===")
            print_table([[d.get("gold_id", "-"), d.get("priority", "") or "", d["result"],
                          d.get("pred_row", "") or "", d.get("score", "") or "",
                          (d.get("gold_rel") or "")[:60], (d.get("pred_rel") or "")[:60],
                          f"{d.get('gold_form', '') or ''} / {d.get('pred_form', '') or ''}"]
                         for d in details if d["label"] == label and d["citekey"] == citekey],
                        ["gold", "prio", "result", "row", "score", "gold relationship",
                         "model relationship", "form gold / model"])

    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        tag = "_".join(args.labels)[:60]
        for name, rows in (("summary", summaries), ("matches", details)):
            if not rows:
                continue
            path = RESULTS_DIR / f"{stamp}_{tag}_{name}.csv"
            cols = list(dict.fromkeys(k for r in rows for k in r))
            with path.open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
            print(f"\nSaved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
