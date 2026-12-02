"""Score the proposal's 10 test questions: top-3 gap accuracy, citation accuracy and
Gap Card completeness, for one or more systems side by side (graph agent vs. Vector RAG).

Run from the project root:
    python eval/score_questions.py --check                       # only check the answer key
    python eval/score_questions.py graph_v1                      # score one run
    python eval/score_questions.py graph_v1 rag_v1 --detail      # compare runs, per-question table
    python eval/score_questions.py graph_v1 --key eval/questions/answer_key.json --db research_gap.db

Files (formats are described in eval/questions/README.md)
  answer key : eval/questions/answer_key.json  (copy of answer_key_template.json, written by hand
               BEFORE any run, with gaps the papers' own authors state)
  run        : eval/question_runs/<label>.json  (what one system answered; the graph agent of
               Step 6b and eval/baseline_rag.py both write this format)
  judgments  : eval/question_runs/<label>_judgments.json  (optional, hand-made; overrides the
               automatic gap matching for the questions it lists)
  page text  : the `pages` table of research_gap.db (read-only), used to check the quotes

Metrics (targets from the proposal, slide 10)
  top3_acc       share of questions where at least one expected gap is matched by one of the
                 first 3 Gap Cards                                               target >= 80%
  citation_acc   share of citations in those cards that point to the right paper and the right
                 PDF page: the citekey is in the library and core/verify.py labels the quote
                 VERIFIED on the stated page (PAGE_FIXED = wrong page, UNVERIFIED = not found)
                                                                                 target >= 90%
  card_complete  share of those cards with every required field filled (REQUIRED_FIELDS)
                                                                                 target = 100%
  Also: mean reciprocal rank of the first hit, cards whose citations are all right, number of
  answers with fewer than 3 cards, mean latency and tokens; top-3 and citation accuracy are also
  split by question scope (single_paper / multi_paper), because the proposal expects the graph
  to beat the baseline on multi-paper questions.

Automatic gap matching (no AI call, same result every run)
  A card matches an expected gap when every criterion the answer key gives is met:
    - gap_type : if both the expected gap and the card have one, they must be equal
    - x, y     : each construct (or one of its aliases) appears in the card text
                 (title + description + research question), fuzzy partial match >= TEXT_MIN
    - keywords : at least `min_keywords` of them appear in the card text (default: all)
  An expected gap with neither x/y nor keywords cannot be matched automatically; its question
  is reported as "needs judgment" and counts as a miss until a judgments file decides it.
Output: terminal tables + eval/results/<time>_questions_summary.csv and _questions_detail.csv.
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

from core.verify import verify_quote  # noqa: E402

DB_PATH = ROOT / "research_gap.db"
KEY_PATH = ROOT / "eval" / "questions" / "answer_key.json"
RUNS_DIR = ROOT / "eval" / "question_runs"
RESULTS_DIR = ROOT / "eval" / "results"

TOP_K = 3                 # the proposal scores the first 3 Gap Cards
TEXT_MIN = 85             # fuzzy partial match (0-100) for constructs and keywords in card text
N_QUESTIONS = 10          # the proposal commits to 10 test questions
SCOPES = ("single_paper", "multi_paper")
GAP_TYPES = range(1, 9)   # guidebook 8.1: eight gap types
TARGETS = {"top3_acc": 0.80, "citation_acc": 0.90, "card_complete": 1.00}

# Gap Card fields (guidebook 8.2). Text fields must be non-empty; gap_type must be 1-8;
# citations must hold >= 1 item, each with citekey, page and quote; related_papers must be
# present as a list but may be empty (the critic may find nothing).
REQUIRED_FIELDS = ("title", "gap_type", "description", "research_question", "citations",
                   "novelty_label", "related_papers")
CITATION_FIELDS = ("citekey", "page", "quote")


# ============================================================ loading
def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_run(label_or_path: str) -> dict:
    """A run by label (eval/question_runs/<label>.json) or by file path."""
    path = Path(label_or_path)
    if not path.suffix:
        path = RUNS_DIR / f"{label_or_path}.json"
    run = load_json(path)
    run.setdefault("label", path.stem)
    return run


def load_judgments(label: str, path: Optional[Path] = None) -> Dict[str, dict]:
    path = Path(path) if path else RUNS_DIR / f"{label}_judgments.json"
    return load_json(path) if path.exists() else {}


def load_pages_from_db(db_path: Path) -> Dict[str, Dict[int, str]]:
    """{citekey: {page_number: text}} from the pages table; the database is opened read-only."""
    conn = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
    try:
        out: Dict[str, Dict[int, str]] = {}
        for citekey, page, text in conn.execute("SELECT citekey, page_number, text FROM pages"):
            out.setdefault(citekey, {})[int(page)] = text or ""
        return out
    finally:
        conn.close()


# ============================================================ answer key check
def check_key(key: dict, n_questions: int = N_QUESTIONS) -> List[str]:
    """Problems that make the answer key unusable or the score unfair (empty list = fine)."""
    problems = []
    if key.get("status") == "template":
        problems.append("status is still 'template': fill in the answers and set status to 'final'")
    if not key.get("written_before_run"):
        problems.append("written_before_run is empty: write the date the answers were fixed")
    questions = key.get("questions") or []
    if len(questions) != n_questions:
        problems.append(f"{len(questions)} questions, the proposal commits to {n_questions}")
    seen_q, seen_g = set(), set()
    for q in questions:
        qid = q.get("qid") or "?"
        if qid in seen_q:
            problems.append(f"{qid}: duplicate qid")
        seen_q.add(qid)
        if not (q.get("question") or "").strip():
            problems.append(f"{qid}: question text is empty")
        if q.get("scope") not in SCOPES:
            problems.append(f"{qid}: scope must be one of {SCOPES}")
        gaps = q.get("expected_gaps") or []
        if not gaps:
            problems.append(f"{qid}: no expected_gaps")
        for g in gaps:
            gid = g.get("gap_id") or "?"
            if gid in seen_g:
                problems.append(f"{qid}/{gid}: duplicate gap_id")
            seen_g.add(gid)
            if g.get("gap_type") is not None and g.get("gap_type") not in GAP_TYPES:
                problems.append(f"{qid}/{gid}: gap_type must be 1-8 or null")
            if not (g.get("description") or "").strip():
                problems.append(f"{qid}/{gid}: description is empty")
            src = g.get("source") or {}
            if not (src.get("citekey") and src.get("page") and (src.get("quote") or "").strip()):
                problems.append(f"{qid}/{gid}: source needs citekey, page and quote "
                                "(where the authors state the gap)")
            if not _has_criteria(g):
                problems.append(f"{qid}/{gid}: no x/y or keywords, so it can only be judged by hand")
            n_kw = len(g.get("keywords") or [])
            if g.get("min_keywords") and not 1 <= g["min_keywords"] <= n_kw:
                problems.append(f"{qid}/{gid}: min_keywords must be between 1 and {n_kw}")
    return problems


def _has_criteria(gap: dict) -> bool:
    return bool((gap.get("x") and gap.get("y")) or gap.get("keywords"))


# ============================================================ gap matching
def card_text(card: dict) -> str:
    return " ".join(str(card.get(f) or "") for f in ("title", "description", "research_question")).lower()


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s.lower())).strip()


def term_in_text(term: str, text: str, minimum: int = TEXT_MIN) -> bool:
    t, body = _clean(term), _clean(text)
    if not t or not body:
        return False
    if t in body:
        return True
    return len(t) >= 4 and fuzz.partial_ratio(t, body) >= minimum


def construct_in_text(name: str, aliases: List[str], text: str) -> bool:
    return any(term_in_text(n, text) for n in [name, *(aliases or [])] if n)


def card_matches_gap(card: dict, gap: dict) -> bool:
    """See the module notes ("Automatic gap matching")."""
    if not _has_criteria(gap):
        return False
    if gap.get("gap_type") is not None and card.get("gap_type") is not None \
            and _int(card.get("gap_type")) != gap["gap_type"]:
        return False
    text = card_text(card)
    if gap.get("x") and gap.get("y"):
        if not (construct_in_text(gap["x"], gap.get("x_aliases"), text)
                and construct_in_text(gap["y"], gap.get("y_aliases"), text)):
            return False
    keywords = gap.get("keywords") or []
    if keywords:
        need = gap.get("min_keywords") or len(keywords)
        if sum(term_in_text(k, text) for k in keywords) < need:
            return False
    return True


def _int(v) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def match_question(question: dict, cards: List[dict], judgment: Optional[dict] = None) -> dict:
    """Which expected gaps are found in the top-K cards, and at which rank (1-based).
    A judgment {"matches": {gap_id: rank or null}} replaces the automatic result."""
    gaps = question.get("expected_gaps") or []
    top = cards[:TOP_K]
    if judgment is not None:
        matches = {gid: r for gid, r in (judgment.get("matches") or {}).items()
                   if isinstance(r, int) and 1 <= r <= TOP_K}
        return {"matches": matches, "source": "judgment", "needs_judgment": False}
    matches = {}
    for g in gaps:
        for rank, card in enumerate(top, 1):
            if card_matches_gap(card, g):
                matches[g["gap_id"]] = rank
                break
    needs = not matches and any(not _has_criteria(g) for g in gaps)
    return {"matches": matches, "source": "auto", "needs_judgment": needs}


# ============================================================ cards and citations
def missing_fields(card: dict) -> List[str]:
    out = []
    for f in REQUIRED_FIELDS:
        v = card.get(f)
        if f == "gap_type":
            ok = _int(v) in GAP_TYPES
        elif f == "related_papers":
            ok = isinstance(v, list)
        elif f == "citations":
            ok = isinstance(v, list) and len(v) > 0 and all(
                isinstance(c, dict) and all(c.get(k) not in (None, "") for k in CITATION_FIELDS) for c in v)
        else:
            ok = isinstance(v, str) and v.strip() != ""
        if not ok:
            out.append(f)
    return out


def check_citation(cit: dict, pages: Dict[str, Dict[int, str]]) -> str:
    """OK / WRONG_PAPER / WRONG_PAGE / NOT_FOUND / INCOMPLETE."""
    if not all(cit.get(k) not in (None, "") for k in CITATION_FIELDS):
        return "INCOMPLETE"
    paper = pages.get(cit["citekey"])
    if not paper:
        return "WRONG_PAPER"
    status, _, _ = verify_quote(cit["quote"], _int(cit["page"]), paper)
    return {"VERIFIED": "OK", "PAGE_FIXED": "WRONG_PAGE"}.get(status, "NOT_FOUND")


# ============================================================ scoring
def score_run(key: dict, run: dict, pages: Dict[str, Dict[int, str]],
              judgments: Optional[Dict[str, dict]] = None) -> Tuple[dict, List[dict]]:
    """(summary, per-question rows) for one run against the answer key."""
    judgments = judgments or {}
    answers = {a.get("qid"): a for a in run.get("answers") or []}
    rows = []
    for q in key.get("questions") or []:
        qid = q["qid"]
        ans = answers.get(qid) or {}
        cards = ans.get("gap_cards") or []
        m = match_question(q, cards, judgments.get(qid))
        top = cards[:TOP_K]
        cit_status = [check_citation(c, pages) for card in top for c in (card.get("citations") or [])
                      if isinstance(c, dict)]
        card_cits_ok = [bool(card.get("citations")) and all(
            check_citation(c, pages) == "OK" for c in card["citations"] if isinstance(c, dict))
            for card in top]
        miss = [missing_fields(card) for card in top]
        first = min(m["matches"].values()) if m["matches"] else None
        rows.append({
            "qid": qid, "scope": q.get("scope"), "answered": qid in answers, "n_cards": len(cards),
            "hit": first is not None, "first_hit_rank": first, "matched_gaps": sorted(m["matches"]),
            "match_source": m["source"], "needs_judgment": m["needs_judgment"],
            "n_citations": len(cit_status), "citations_ok": cit_status.count("OK"),
            "citation_status": cit_status, "cards_all_cits_ok": sum(card_cits_ok),
            "cards_complete": sum(not x for x in miss), "missing_fields": [sorted(x) for x in miss],
            "latency_s": ans.get("latency_s"), "tokens_in": ans.get("tokens_in"),
            "tokens_out": ans.get("tokens_out"),
        })
    return summarize(rows, run), rows


def _share(num: int, den: int) -> Optional[float]:
    return num / den if den else None


def _mean(vals) -> Optional[float]:
    vals = [v for v in vals if isinstance(v, (int, float))]
    return sum(vals) / len(vals) if vals else None


def summarize(rows: List[dict], run: dict) -> dict:
    n_cards = sum(min(r["n_cards"], TOP_K) for r in rows)
    s = {
        "label": run.get("label"), "system": run.get("system"), "n_questions": len(rows),
        "top3_acc": _share(sum(r["hit"] for r in rows), len(rows)),
        "mrr": _share(sum(1 / r["first_hit_rank"] for r in rows if r["hit"]), len(rows)),
        "citation_acc": _share(sum(r["citations_ok"] for r in rows), sum(r["n_citations"] for r in rows)),
        "cards_all_cits_ok": _share(sum(r["cards_all_cits_ok"] for r in rows), n_cards),
        "card_complete": _share(sum(r["cards_complete"] for r in rows), n_cards),
        "n_cards_scored": n_cards, "n_citations": sum(r["n_citations"] for r in rows),
        "unanswered": sum(not r["answered"] for r in rows),
        "answers_lt3_cards": sum(r["n_cards"] < TOP_K for r in rows),
        "needs_judgment": sum(r["needs_judgment"] for r in rows),
        "latency_s_mean": _mean(r["latency_s"] for r in rows),
        "tokens_in_mean": _mean(r["tokens_in"] for r in rows),
        "tokens_out_mean": _mean(r["tokens_out"] for r in rows),
    }
    for scope in SCOPES:
        sub = [r for r in rows if r["scope"] == scope]
        s[f"top3_acc_{scope}"] = _share(sum(r["hit"] for r in sub), len(sub))
        s[f"citation_acc_{scope}"] = _share(sum(r["citations_ok"] for r in sub),
                                            sum(r["n_citations"] for r in sub))
    missing: Dict[str, int] = {}
    for r in rows:
        for fields in r["missing_fields"]:
            for f in fields:
                missing[f] = missing.get(f, 0) + 1
    s["missing_field_counts"] = missing
    return s


# ============================================================ output
SUMMARY_ROWS = ["top3_acc", "top3_acc_single_paper", "top3_acc_multi_paper", "mrr", "citation_acc",
                "citation_acc_single_paper", "citation_acc_multi_paper", "cards_all_cits_ok",
                "card_complete", "n_cards_scored", "n_citations", "unanswered", "answers_lt3_cards",
                "needs_judgment", "latency_s_mean", "tokens_in_mean", "tokens_out_mean"]


SHARE_METRICS = {m for m in SUMMARY_ROWS if m.startswith(("top3_acc", "citation_acc", "card_complete",
                                                               "cards_all", "mrr"))}


def fmt(v, metric: str = "") -> str:
    if v is None:
        return "-"
    if metric in SHARE_METRICS:
        return f"{v:.0%}"
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)


def target_mark(metric: str, v) -> str:
    t = TARGETS.get(metric)
    if t is None or v is None:
        return ""
    return " ok" if v >= t else " MISS"


def print_summary(summaries: List[dict]) -> None:
    labels = [s["label"] for s in summaries]
    width = max(10, *(len(x) + 6 for x in labels))
    print(f"\n{'metric':<28}{'target':>8}" + "".join(f"{x:>{width}}" for x in labels))
    for m in SUMMARY_ROWS:
        tgt = f"{TARGETS[m]:.0%}" if m in TARGETS else ""
        print(f"{m:<28}{tgt:>8}" + "".join(f"{fmt(s.get(m), m) + target_mark(m, s.get(m)):>{width}}"
                                          for s in summaries))
    for s in summaries:
        if s["missing_field_counts"]:
            print(f"  {s['label']}: missing fields {s['missing_field_counts']}")


def print_detail(label: str, rows: List[dict]) -> None:
    print(f"\n[{label}] qid  scope         cards hit rank  cits ok/n  complete  matched")
    for r in rows:
        flag = " (needs judgment)" if r["needs_judgment"] else (" (judged)" if r["match_source"] == "judgment" else "")
        print(f"  {r['qid']:<6}{r['scope'] or '-':<14}{r['n_cards']:>5} {'yes' if r['hit'] else 'no':>3}"
              f" {fmt(r['first_hit_rank']):>4}  {r['citations_ok']:>4}/{r['n_citations']:<4}"
              f" {r['cards_complete']:>5}/{min(r['n_cards'], TOP_K)}   {' '.join(r['matched_gaps'])}{flag}")


def write_csv(summaries: List[dict], details: Dict[str, List[dict]], out_dir: Path, stamp: str) -> Tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    p1 = out_dir / f"{stamp}_questions_summary.csv"
    with p1.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["metric", "target"] + [s["label"] for s in summaries])
        for m in SUMMARY_ROWS:
            w.writerow([m, TARGETS.get(m, "")] + [s.get(m) for s in summaries])
    p2 = out_dir / f"{stamp}_questions_detail.csv"
    fields = ["label", "qid", "scope", "answered", "n_cards", "hit", "first_hit_rank", "matched_gaps",
              "match_source", "needs_judgment", "n_citations", "citations_ok", "citation_status",
              "cards_complete", "missing_fields", "latency_s", "tokens_in", "tokens_out"]
    with p2.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for label, rows in details.items():
            for r in rows:
                w.writerow({**r, "label": label, "matched_gaps": " ".join(r["matched_gaps"]),
                            "citation_status": " ".join(r["citation_status"]),
                            "missing_fields": json.dumps(r["missing_fields"])})
    return p1, p2


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("runs", nargs="*", help="run labels (eval/question_runs/<label>.json) or paths")
    ap.add_argument("--key", default=str(KEY_PATH), help="answer key JSON")
    ap.add_argument("--db", default=str(DB_PATH), help="SQLite database with the pages table")
    ap.add_argument("--check", action="store_true", help="only check the answer key")
    ap.add_argument("--detail", action="store_true", help="print the per-question table")
    ap.add_argument("--no-csv", action="store_true", help="do not write eval/results/*.csv")
    args = ap.parse_args(argv)

    key = load_json(Path(args.key))
    problems = check_key(key)
    for p in problems:
        print("KEY:", p)
    if args.check:
        print("answer key OK" if not problems else f"{len(problems)} problem(s) in the answer key")
        return 1 if problems else 0
    if not args.runs:
        ap.error("give at least one run label, or --check")

    pages = load_pages_from_db(Path(args.db))
    summaries, details = [], {}
    for r in args.runs:
        run = load_run(r)
        s, rows = score_run(key, run, pages, load_judgments(run["label"]))
        summaries.append(s)
        details[run["label"]] = rows
    print_summary(summaries)
    if args.detail:
        for label, rows in details.items():
            print_detail(label, rows)
    if not args.no_csv:
        p1, p2 = write_csv(summaries, details, RESULTS_DIR, time.strftime("%Y%m%d_%H%M%S"))
        print(f"\nsaved {p1.relative_to(ROOT)} and {p2.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
