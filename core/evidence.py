"""Evidence card for one X -> Y pair: what the approved, verified data says, computed in Python.

No LLM is involved. Input: the construct-level tests made by core.graph.build_tests() from
APPROVED relationships and CONFIRMED variables (family level works too: pass `families` to
build_tests). Used later by the Knowledge Graph tab (click a cell -> card) and by the Step 6
Gap Agent (the card is the only evidence the agent may cite).

What a card holds (plain dict, JSON-ready: lists, no sets):
  direct      DIRECT rows of X -> Y only: sign counts (all / main results only), papers, a
              per-paper vote (one paper = one vote, so a paper with many rows cannot outweigh the
              others), a verdict code and a strength code.
  mediated    MEDIATION rows of X -> Y, kept apart from the direct rows (known issue G1 in
              docs/archive/improvement_review.md: a mediation row reports the INDIRECT effect X -> M -> Y,
              so mixing it with direct rows can fake a conflict). Grouped by mediator.
  chains      X -> Z and Z -> Y both tested as direct rows (in any papers): an indirect path
              built from separate tests, with the implied sign when every test agrees.
  moderation  MODERATION rows of X -> Y, grouped by moderator (the sign is the sign of the
              interaction term, so it is never counted as X -> Y).
  reverse     DIRECT rows of Y -> X (sign counts and papers only).
  contexts    countries (parsed with core.gaps.parse_country) + the raw context text per paper.
  methods     estimators, relation types (causal / associational / configurational) and each
              paper's main method and sample (from paper_info in extraction_json).
  measures    how X and Y were measured in the direct rows, with counts.
  quotes      every quote used, with citekey, PDF page, sign, role and verify status.
  quality     verify-status counts; UNVERIFIED quotes are left out of every count by default.

Quote filter (default): only VERIFIED and PAGE_FIXED quotes count. UNVERIFIED rows are listed
in quality.excluded (citekey, row, page) but never counted or quoted; pass
include_unverified=True to count them anyway (they stay marked in quotes[].verify_status).
Rows with no verify status yet (never checked) are treated like UNVERIFIED.

UI text: none. card_events(card) returns (code, params) pairs; ui/classic_tools.py translates each code as
LANGUAGES[lang]["ev_" + code] (same convention as emit() in core/extract_common.py).
EVENT_CODES lists every code with its parameter names.
"""

import json
import sqlite3
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from core.gaps import parse_country
from core.normalize import norm_text

TRUSTED_STATUSES = ("VERIFIED", "PAGE_FIXED")
SIGN_KEYS = {"+": "pos", "-": "neg", "0": "ns", "~": "nonlinear"}

# Verdict of the direct rows (paper votes are used, see _verdict):
VERDICTS = ("no_direct_evidence", "positive", "negative", "null", "nonlinear",
            "positive_and_null", "negative_and_null", "conflicting", "mixed")
# Strength of the direct evidence, by number of papers:
STRENGTHS = {0: "none", 1: "single_paper", 2: "two_papers"}   # >= 3 papers: "several_papers"

# Every code card_events() can return, with the names of its parameters.
EVENT_CODES = {
    "evcard_title": ("x", "y"),
    "evcard_direct_counts": ("n_tests", "n_papers", "pos", "neg", "ns", "nonlinear"),
    "evcard_verdict": ("verdict",),        # verdict is one of VERDICTS: translate "evverdict_<verdict>"
    "evcard_strength": ("strength",),      # translate "evstrength_<strength>"
    "evcard_paper_votes": ("pos", "neg", "ns", "nonlinear", "mixed"),
    "evcard_main_only": ("n_tests", "pos", "neg", "ns", "nonlinear"),
    "evcard_robustness": ("n_tests",),
    "evcard_years": ("first", "last"),
    "evcard_contexts": ("countries", "n_unknown"),
    "evcard_methods": ("estimators", "relation_types"),
    "evcard_flipped": ("n_tests",),
    "evcard_mediated": ("n_tests", "n_papers", "mediators"),
    "evcard_chains": ("n_chains", "via"),
    "evcard_moderators": ("n_tests", "moderators"),
    "evcard_reverse": ("n_tests", "n_papers"),
    "evcard_unverified_excluded": ("n_rows",),
    "evcard_no_evidence": (),
}


# ------------------------------------------------------------------ small helpers
def _is_trusted(t: Dict) -> bool:
    return (t.get("verify_status") or "").upper() in TRUSTED_STATUSES


def _counts(tests: Iterable[Dict]) -> Dict[str, int]:
    c = Counter(SIGN_KEYS.get(t.get("sign"), "nonlinear") for t in tests)
    return {k: c[k] for k in ("pos", "neg", "ns", "nonlinear")}


def _papers(tests: Iterable[Dict]) -> List[str]:
    return sorted({t["citekey"] for t in tests if t.get("citekey")})


def _paper_sign(tests: Sequence[Dict]) -> str:
    """One vote per paper: its main-result rows decide (all rows when it has no main row).
    pos / neg / ns / nonlinear when they agree, 'mixed' otherwise."""
    main = [t for t in tests if (t.get("main") or "main") == "main"] or list(tests)
    signs = {SIGN_KEYS.get(t.get("sign"), "nonlinear") for t in main}
    return next(iter(signs)) if len(signs) == 1 else "mixed"


def _verdict(votes: Dict[str, int]) -> str:
    """Verdict from the paper votes (pos, neg, ns, nonlinear, mixed)."""
    present = {k for k, n in votes.items() if n}
    if not present:
        return "no_direct_evidence"
    if votes["pos"] and votes["neg"]:
        return "conflicting"
    if present == {"pos"}:
        return "positive"
    if present == {"neg"}:
        return "negative"
    if present == {"ns"}:
        return "null"
    if present == {"nonlinear"}:
        return "nonlinear"
    if present == {"pos", "ns"}:
        return "positive_and_null"
    if present == {"neg", "ns"}:
        return "negative_and_null"
    return "mixed"


def _strength(n_papers: int) -> str:
    return STRENGTHS.get(n_papers, "several_papers")


def _quote(t: Dict, contexts: Dict[str, str]) -> Dict:
    return {"citekey": t.get("citekey"), "page": t.get("page"), "quote": t.get("quote") or "",
            "row_no": t.get("row_no"), "year": t.get("year"), "sign": t.get("sign"), "role": t.get("role"),
            "raw_iv": t.get("raw_iv"), "raw_dv": t.get("raw_dv"), "iv_measure": t.get("iv_measure"),
            "dv_measure": t.get("dv_measure"), "mediator": t.get("mediator"),
            "moderators": list(t.get("moderators") or []), "estimator": t.get("estimator") or "",
            "main": t.get("main") or "main", "flipped": bool(t.get("flipped")),
            "country": parse_country(contexts.get(t.get("citekey"))),
            "verify_status": t.get("verify_status")}


def _sort_key(t: Dict):
    return (t.get("year") or 0, t.get("citekey") or "", t.get("row_no") or 0)


def _counter_list(values: Iterable[str]) -> List[Dict]:
    """[{"value", "n"}] most frequent first; empty values dropped. Spellings that differ only in
    case or spaces are merged (the first spelling seen is kept)."""
    shown: Dict[str, str] = {}
    c: Counter = Counter()
    for v in values:
        key = norm_text(v)
        if not key:
            continue
        shown.setdefault(key, " ".join(str(v).split()))
        c[key] += 1
    return [{"value": shown[k], "n": n} for k, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))]


def _section(tests: Sequence[Dict]) -> Dict:
    return {"n_tests": len(tests), "n_papers": len(_papers(tests)), "papers": _papers(tests),
            "counts": _counts(tests)}


# ------------------------------------------------------------------ the card
def split_trusted(tests: Iterable[Dict], include_unverified: bool = False) -> Tuple[List[Dict], List[Dict]]:
    """(tests that count, tests left out because their quote is not verified)."""
    kept, excluded = [], []
    for t in tests:
        (kept if include_unverified or _is_trusted(t) else excluded).append(t)
    return kept, excluded


def build_card(tests: List[Dict], x: str, y: str, contexts: Optional[Dict[str, str]] = None,
               paper_info: Optional[Dict[str, Dict]] = None, include_unverified: bool = False,
               max_quotes: Optional[int] = None) -> Dict:
    """Evidence card of X -> Y from construct-level tests (see the module notes).
    contexts = {citekey: country_or_context text}; paper_info = {citekey: {"main_method",
    "sample_size", ...}} (both optional). max_quotes limits card["quotes"] (direct rows first)."""
    contexts = contexts or {}
    paper_info = paper_info or {}
    kept, excluded_all = split_trusted(tests, include_unverified)
    pair = [t for t in kept if t.get("x") == x and t.get("y") == y]
    excluded = sorted((t for t in excluded_all if t.get("x") == x and t.get("y") == y), key=_sort_key)

    direct = sorted((t for t in pair if t.get("role") == "direct"), key=_sort_key)
    mediation = sorted((t for t in pair if t.get("role") == "mediation"), key=_sort_key)
    moderation = sorted((t for t in pair if t.get("role") == "moderation"), key=_sort_key)
    reverse = [t for t in kept if t.get("x") == y and t.get("y") == x and t.get("role") == "direct"]

    # direct: per-paper votes
    per_paper: Dict[str, List[Dict]] = defaultdict(list)
    for t in direct:
        per_paper[t["citekey"]].append(t)
    by_paper = []
    for ck, ts in sorted(per_paper.items(), key=lambda kv: _sort_key(kv[1][0])):
        info = paper_info.get(ck) or {}
        by_paper.append({"citekey": ck, "year": ts[0].get("year"), "vote": _paper_sign(ts),
                         "counts": _counts(ts), "n_tests": len(ts),
                         "country": parse_country(contexts.get(ck)), "context": contexts.get(ck) or "",
                         "main_method": info.get("main_method") or "", "sample_size": info.get("sample_size") or "",
                         "estimators": sorted({t.get("estimator") for t in ts if t.get("estimator")}),
                         "pages": sorted({t.get("page") for t in ts if t.get("page") is not None})})
    votes = Counter(p["vote"] for p in by_paper)
    votes = {k: votes[k] for k in ("pos", "neg", "ns", "nonlinear", "mixed")}
    main_tests = [t for t in direct if (t.get("main") or "main") == "main"]
    years = [t["year"] for t in direct if t.get("year")]
    direct_sec = {**_section(direct), "counts_main": _counts(main_tests), "n_main": len(main_tests),
                  "n_robustness": len(direct) - len(main_tests), "paper_votes": votes, "by_paper": by_paper,
                  "verdict": _verdict(votes), "strength": _strength(len(by_paper)),
                  "n_flipped": sum(1 for t in direct if t.get("flipped")),
                  "years": {"first": min(years), "last": max(years)} if years else None}

    # mediated: grouped by mediator (G1: never mixed into the direct counts)
    med_groups: Dict[str, List[Dict]] = defaultdict(list)
    for t in mediation:
        med_groups[t.get("mediator") or ""].append(t)
    mediated_sec = {**_section(mediation),
                    "by_mediator": [{"mediator": m or None, **_section(ts)}
                                    for m, ts in sorted(med_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))]}

    # moderation: grouped by moderator
    mod_groups: Dict[str, List[Dict]] = defaultdict(list)
    for t in moderation:
        for m in (t.get("moderators") or [""]):
            mod_groups[m].append(t)
    moderation_sec = {**_section(moderation),
                      "by_moderator": [{"moderator": m or None, **_section(ts)}
                                       for m, ts in sorted(mod_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))]}

    chains = find_chains(kept, x, y)

    # contexts and methods (direct + mediation rows: the rows that speak about X -> Y)
    about = direct + mediation
    country_papers: Dict[str, set] = defaultdict(set)
    for ck in _papers(about):
        country_papers[parse_country(contexts.get(ck))].add(ck)
    known = {c: ps for c, ps in country_papers.items() if c not in ("unknown", "multiple")}
    contexts_sec = {"countries": [{"country": c, "n_papers": len(ps), "papers": sorted(ps)}
                                  for c, ps in sorted(known.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
                    "n_unknown": len(country_papers.get("unknown", ())) + len(country_papers.get("multiple", ())),
                    "raw": {ck: contexts.get(ck) or "" for ck in _papers(about)}}
    methods_sec = {"estimators": _counter_list(t.get("estimator") for t in about),
                   "relation_types": _counter_list(t.get("relation_type") for t in about),
                   "main_methods": [{"citekey": ck, "main_method": (paper_info.get(ck) or {}).get("main_method") or "",
                                     "sample_size": (paper_info.get(ck) or {}).get("sample_size") or ""}
                                    for ck in _papers(about)]}
    measures_sec = {"x": _counter_list(t.get("iv_measure") for t in direct),
                    "y": _counter_list(t.get("dv_measure") for t in direct)}

    quotes = [_quote(t, contexts) for t in direct + mediation + moderation]
    if max_quotes is not None:
        quotes = quotes[:max_quotes]
    status = Counter((t.get("verify_status") or "NONE").upper() for t in pair + excluded)
    quality = {"status_counts": dict(sorted(status.items())), "include_unverified": include_unverified,
               "excluded": [{"citekey": t.get("citekey"), "row_no": t.get("row_no"), "page": t.get("page"),
                             "role": t.get("role"), "verify_status": t.get("verify_status")} for t in excluded]}

    return {"x": x, "y": y, "direct": direct_sec, "mediated": mediated_sec, "chains": chains,
            "moderation": moderation_sec, "reverse": _section(reverse), "contexts": contexts_sec,
            "methods": methods_sec, "measures": measures_sec, "quotes": quotes, "quality": quality,
            "n_papers_total": len(_papers(pair)), "n_tests_total": len(pair)}


def find_chains(tests: Iterable[Dict], x: str, y: str) -> List[Dict]:
    """Indirect paths X -> Z -> Y built from separate DIRECT rows (Z not X or Y).
    path_sign = product of the two signs when each leg has one +/- sign, else None."""
    legs1: Dict[str, List[Dict]] = defaultdict(list)
    legs2: Dict[str, List[Dict]] = defaultdict(list)
    for t in tests:
        if t.get("role") != "direct":
            continue
        if t.get("x") == x and t.get("y") not in (x, y):
            legs1[t["y"]].append(t)
        if t.get("y") == y and t.get("x") not in (x, y):
            legs2[t["x"]].append(t)
    out = []
    for z in sorted(set(legs1) & set(legs2)):
        s1 = {t["sign"] for t in legs1[z]}
        s2 = {t["sign"] for t in legs2[z]}
        sign = None
        if len(s1) == 1 and len(s2) == 1 and s1 <= {"+", "-"} and s2 <= {"+", "-"}:
            sign = "+" if s1 == s2 else "-"
        out.append({"via": z, "n_xz": len(legs1[z]), "n_zy": len(legs2[z]), "path_sign": sign,
                    "papers": _papers(legs1[z] + legs2[z])})
    return out


def pairs_with_evidence(tests: Iterable[Dict], include_unverified: bool = False) -> List[Tuple[str, str]]:
    """Every (X, Y) with at least one counted row (any role), most papers first; on a tie, pairs
    whose variables are all confirmed come before provisional ones (FB-17)."""
    kept, _ = split_trusted(tests, include_unverified)
    papers: Dict[Tuple[str, str], set] = defaultdict(set)
    confirmed: Dict[Tuple[str, str], bool] = {}
    for t in kept:
        if t.get("x") != t.get("y"):
            key = (t["x"], t["y"])
            papers[key].add(t.get("citekey"))
            confirmed[key] = confirmed.get(key, False) or not t.get("provisional")
    return sorted(papers, key=lambda p: (-len(papers[p]), not confirmed[p], p[0].lower(), p[1].lower()))


def build_all_cards(tests: List[Dict], contexts: Optional[Dict[str, str]] = None,
                    paper_info: Optional[Dict[str, Dict]] = None, include_unverified: bool = False,
                    max_quotes: Optional[int] = None) -> List[Dict]:
    """One card per pair of pairs_with_evidence(), in that order."""
    return [build_card(tests, x, y, contexts, paper_info, include_unverified, max_quotes)
            for x, y in pairs_with_evidence(tests, include_unverified)]


# ------------------------------------------------------------------ codes for the UI / agent
def card_events(card: Dict) -> List[Tuple[str, Dict]]:
    """(code, params) lines describing a card, in display order. Codes are in EVENT_CODES;
    ui/classic_tools.py translates LANGUAGES[lang]["ev_" + code].format(**params)."""
    d = card["direct"]
    ev: List[Tuple[str, Dict]] = [("evcard_title", {"x": card["x"], "y": card["y"]})]
    if card["n_tests_total"] == 0 and not card["quality"]["excluded"]:
        return ev + [("evcard_no_evidence", {})]
    ev.append(("evcard_direct_counts", {"n_tests": d["n_tests"], "n_papers": d["n_papers"], **d["counts"]}))
    ev.append(("evcard_verdict", {"verdict": d["verdict"]}))
    ev.append(("evcard_strength", {"strength": d["strength"]}))
    if d["n_papers"]:
        ev.append(("evcard_paper_votes", dict(d["paper_votes"])))
    if d["n_robustness"]:
        ev.append(("evcard_main_only", {"n_tests": d["n_main"], **d["counts_main"]}))
        ev.append(("evcard_robustness", {"n_tests": d["n_robustness"]}))
    if d["years"]:
        ev.append(("evcard_years", dict(d["years"])))
    if card["contexts"]["countries"] or card["contexts"]["n_unknown"]:
        ev.append(("evcard_contexts", {"countries": ", ".join(c["country"] for c in card["contexts"]["countries"]),
                                       "n_unknown": card["contexts"]["n_unknown"]}))
    if card["methods"]["estimators"] or card["methods"]["relation_types"]:
        ev.append(("evcard_methods", {"estimators": ", ".join(e["value"] for e in card["methods"]["estimators"]),
                                      "relation_types": ", ".join(r["value"] for r in card["methods"]["relation_types"])}))
    if d["n_flipped"]:
        ev.append(("evcard_flipped", {"n_tests": d["n_flipped"]}))
    m = card["mediated"]
    if m["n_tests"]:
        ev.append(("evcard_mediated", {"n_tests": m["n_tests"], "n_papers": m["n_papers"],
                                       "mediators": ", ".join(g["mediator"] or "?" for g in m["by_mediator"])}))
    if card["chains"]:
        ev.append(("evcard_chains", {"n_chains": len(card["chains"]),
                                     "via": ", ".join(c["via"] for c in card["chains"])}))
    mo = card["moderation"]
    if mo["n_tests"]:
        ev.append(("evcard_moderators", {"n_tests": mo["n_tests"],
                                         "moderators": ", ".join(g["moderator"] or "?" for g in mo["by_moderator"])}))
    if card["reverse"]["n_tests"]:
        ev.append(("evcard_reverse", {"n_tests": card["reverse"]["n_tests"], "n_papers": card["reverse"]["n_papers"]}))
    if card["quality"]["excluded"]:
        ev.append(("evcard_unverified_excluded", {"n_rows": len(card["quality"]["excluded"])}))
    return ev


# ------------------------------------------------------------------ reading the database
def load_paper_meta() -> Tuple[Dict[str, str], Dict[str, Dict]]:
    """(contexts, paper_info) from paper_info in each paper's extraction_json (read only,
    core.db.DB_PATH). contexts = {citekey: country_or_context}; paper_info = {citekey:
    {"main_method", "sample_size", "country_or_context"}}."""
    import core.db as db

    conn = db.get_connection()
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT citekey, extraction_json FROM papers")]
    finally:
        conn.close()
    contexts: Dict[str, str] = {}
    info_out: Dict[str, Dict] = {}
    for r in rows:
        try:
            info = (json.loads(r["extraction_json"] or "{}") or {}).get("paper_info") or {}
        except (ValueError, TypeError, AttributeError):
            info = {}
        if not isinstance(info, dict) or not info:
            continue
        meta = {k: str(info.get(k) or "").strip() for k in ("main_method", "sample_size", "country_or_context")}
        info_out[r["citekey"]] = meta
        if meta["country_or_context"]:
            contexts[r["citekey"]] = meta["country_or_context"]
    return contexts, info_out


def load_tests(families: Optional[Dict[str, Dict]] = None) -> Tuple[List[Dict], List[Dict]]:
    """(tests, skipped) from the current database: approved rows + confirmed variables."""
    import core.db as db
    from core.graph import build_tests

    conn = db.get_connection()
    try:
        years = {ck: y for ck, y in conn.execute("SELECT citekey, year FROM papers")}
    finally:
        conn.close()
    return build_tests(db.approved_relationships(), db.list_variables(), years, families)


def card_in_db(x: str, y: str, families: Optional[Dict[str, Dict]] = None,
               include_unverified: bool = False, max_quotes: Optional[int] = None) -> Dict:
    """build_card() on the current database (core.db.DB_PATH)."""
    tests, _ = load_tests(families)
    contexts, info = load_paper_meta()
    return build_card(tests, x, y, contexts, info, include_unverified, max_quotes)


def all_cards_in_db(families: Optional[Dict[str, Dict]] = None, include_unverified: bool = False,
                    max_quotes: Optional[int] = None) -> List[Dict]:
    """build_all_cards() on the current database (core.db.DB_PATH)."""
    tests, _ = load_tests(families)
    contexts, info = load_paper_meta()
    return build_all_cards(tests, contexts, info, include_unverified, max_quotes)
