"""Reliable evaluation, part 1: fuzzy one-to-one matching of model rows to gold rows.

Used by eval/run_reliable_eval.py. No AI call; the same input always gives the same result.

Name similarity has three layers:
  1. cleaning + the word lists in eval/synonyms.json (abbreviations such as PU -> perceived
     usefulness, British/American spelling, equivalent phrases, simple plural -> singular);
  2. lexical similarity: mean of rapidfuzz token_sort_ratio and token_set_ratio (as in run_eval.py);
  3. OPTIONAL semantic similarity from a local embedding model (only when an embedder is given;
     nothing is downloaded or installed by default).
Guards reject look-alike names with a different meaning, whatever the score:
  negation ("trust" vs "distrust", "use" vs "non-use"), antonyms ("high" vs "low"),
  different actors ("user satisfaction" vs "employee satisfaction").

Matching is a global optimum (Hungarian algorithm, pure Python), so one model row can never
take several gold rows and a greedy early choice cannot steal a better pair.
A "strict" mode (names equal after basic cleaning, no synonyms, no fuzzy score) gives the
exact-match baseline that the fuzzy scores are reported next to.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

EVAL_DIR = Path(__file__).resolve().parent
SYNONYMS_PATH = EVAL_DIR / "synonyms.json"

ROLES_CROSS_OK = {frozenset({"direct", "mediation"})}  # can match, counted as an effect-type error


# ============================================================ word lists
@dataclass
class WordLists:
    stopwords: set = field(default_factory=set)
    spelling: Dict[str, str] = field(default_factory=dict)
    abbreviations: Dict[str, str] = field(default_factory=dict)
    phrase_synonyms: List[List[str]] = field(default_factory=list)
    negation_prefixes: List[str] = field(default_factory=list)
    negation_words: set = field(default_factory=set)
    antonym_pairs: List[Tuple[str, str]] = field(default_factory=list)
    subject_words: set = field(default_factory=set)


def load_word_lists(path: Optional[Path] = None) -> WordLists:
    path = Path(path) if path else SYNONYMS_PATH
    if not path.exists():
        return WordLists()
    d = json.loads(path.read_text(encoding="utf-8"))
    return WordLists(
        stopwords=set(d.get("stopwords", [])),
        spelling=dict(d.get("spelling", {})),
        abbreviations=dict(d.get("abbreviations", {})),
        phrase_synonyms=[list(g) for g in d.get("phrase_synonyms", []) if g],
        negation_prefixes=list(d.get("negation_prefixes", [])),
        negation_words=set(d.get("negation_words", [])),
        antonym_pairs=[tuple(p) for p in d.get("antonym_pairs", []) if len(p) == 2],
        subject_words=set(d.get("subject_words", [])),
    )


# ============================================================ cleaning
def basic_norm(text: Optional[str]) -> str:
    """Same cleaning as run_eval.norm_name: lower case, '(measure)' dropped, '×' -> 'x'."""
    t = (text or "").lower().replace("×", " x ").replace("*", " x ")
    t = re.sub(r"\([^)]*\)", " ", t)
    t = re.sub(r"[^a-z0-9#%x ]+", " ", t)
    return " ".join(t.split())


def _singular(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("s") and not tok.endswith(("ss", "us", "is", "ys")):
        return tok[:-1]
    return tok


def expand_tokens(text: Optional[str], wl: WordLists) -> List[str]:
    """Clean a name and apply spelling, abbreviations, plurals and phrase synonyms."""
    toks = []
    for tok in basic_norm(text).split():
        tok = wl.spelling.get(tok, tok)
        tok = wl.abbreviations.get(tok, tok)
        toks.extend(_singular(t) for t in wl.spelling.get(tok, tok).split())
    s = " " + " ".join(toks) + " "
    for group in wl.phrase_synonyms:
        canon = " ".join(_singular(t) for t in group[0].split())
        for phrase in group[1:]:
            ph = " ".join(_singular(t) for t in phrase.split())
            s = s.replace(f" {ph} ", f" {canon} ")
    return s.split()


def content_tokens(tokens: Sequence[str], wl: WordLists) -> List[str]:
    out = [t for t in tokens if t not in wl.stopwords]
    return out or list(tokens)


# ============================================================ guards
def meaning_conflict(a: Sequence[str], b: Sequence[str], wl: WordLists) -> Optional[str]:
    """Reason why two token lists must not match ('negation', 'antonym', 'subject'), or None."""
    sa, sb = set(a), set(b)
    # negation words: "lack of trust" vs "trust"
    if bool(sa & wl.negation_words) != bool(sb & wl.negation_words):
        return "negation"
    # negation prefixes: "distrust" vs "trust", "nonuse" vs "use"
    for x, y in ((sa, sb), (sb, sa)):
        for tok in x - y:
            for pre in wl.negation_prefixes:
                rest = tok[len(pre):]
                if tok.startswith(pre) and len(rest) >= 3 and rest in y:
                    return "negation"
    for p, q in wl.antonym_pairs:
        if (p in sa and q in sb and q not in sa) or (q in sa and p in sb and p not in sa):
            return "antonym"
    subj_a, subj_b = sa & wl.subject_words, sb & wl.subject_words
    if subj_a and subj_b and not (subj_a & subj_b):
        return "subject"
    return None


# ============================================================ similarity
Embedder = Callable[[str, str], float]   # returns cosine similarity in [-1, 1]


def load_embedder(model_name: str) -> Embedder:
    """OPTIONAL layer 3. Needs `pip install sentence-transformers` (not in requirements.txt).
    The model name is chosen by the user on the command line; nothing is hard-coded."""
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore
    except ImportError as e:  # pragma: no cover - depends on the local install
        raise SystemExit("The embedding layer needs the optional package sentence-transformers "
                         "(pip install sentence-transformers). Run without --embed-model to skip it.") from e
    model = SentenceTransformer(model_name)  # pragma: no cover
    cache: Dict[str, object] = {}

    def vec(text: str):  # pragma: no cover
        if text not in cache:
            cache[text] = model.encode(text, normalize_embeddings=True)
        return cache[text]

    def cosine(a: str, b: str) -> float:  # pragma: no cover
        return float((vec(a) * vec(b)).sum())

    return cosine


@dataclass
class MatchConfig:
    name_min: float = 70.0          # every name (iv, dv, moderator, mediator) must reach this
    borderline_band: float = 10.0   # matches with min name score < name_min + band are listed for a check
    role_penalty: float = 15.0      # direct <-> mediation pairs are allowed but ranked lower
    sign_bonus: float = 2.0         # tie-breaks only, as in run_eval.py
    page_bonus: float = 1.0
    strict: bool = False            # exact-match baseline
    use_guards: bool = True
    embedder: Optional[Embedder] = None
    word_lists: WordLists = field(default_factory=load_word_lists)


def lexical_sim(a: str, b: str) -> float:
    return (fuzz.token_sort_ratio(a, b) + fuzz.token_set_ratio(a, b)) / 2


def name_sim(pred: Optional[str], gold: Optional[str], aliases: Sequence[str], cfg: MatchConfig) -> float:
    """Best similarity (0-100) of a model name with the gold name or one of its aliases."""
    if cfg.strict:
        p = basic_norm(pred)
        return 100.0 if p and any(p == basic_norm(g) for g in [gold, *aliases] if g) else 0.0
    wl = cfg.word_lists
    pt = expand_tokens(pred, wl)
    if not pt:
        return 0.0
    pc = " ".join(content_tokens(pt, wl))
    best = 0.0
    for g in [gold, *aliases]:
        gt = expand_tokens(g, wl)
        if not gt:
            continue
        if cfg.use_guards and meaning_conflict(pt, gt, wl):
            continue
        gc = " ".join(content_tokens(gt, wl))
        s = lexical_sim(pc, gc)
        if cfg.embedder is not None and s < 100:
            s = max(s, 100.0 * cfg.embedder(" ".join(pt), " ".join(gt)))
        best = max(best, s)
    return best


def split_parts(text: Optional[str]) -> List[str]:
    """'Experience x Lower skilled (...)' -> ['experience', 'lower skilled'] (as in run_eval.py)."""
    t = basic_norm(text)
    return [p.strip() for p in re.split(r"\bx\b|\band\b|,", t) if p.strip()]


def moderator_sim(pred: Optional[str], gold: Optional[str], aliases: Sequence[str], cfg: MatchConfig) -> float:
    """Moderators match only with the same number of parts; each part takes its best gold part."""
    if not pred and not gold:
        return 100.0
    if not pred or not gold:
        return 0.0
    pred_parts = split_parts(pred)
    best = 0.0
    for g in [gold, *aliases]:
        gold_parts = split_parts(g)
        if not gold_parts or len(gold_parts) != len(pred_parts):
            continue
        remaining, total = list(gold_parts), 0.0
        for pp in pred_parts:
            scores = [name_sim(pp, gp, [], cfg) for gp in remaining]
            k = max(range(len(scores)), key=scores.__getitem__)
            total += scores[k]
            remaining.pop(k)
        best = max(best, total / len(pred_parts))
    return best


def pair_detail(pred: dict, gold: dict, cfg: MatchConfig, swapped: bool = False) -> Tuple[float, float]:
    """(score, min_name_score). score 0 = the rows cannot match."""
    pr, gr = pred.get("structural_role"), gold.get("structural_role")
    cross = pr != gr
    if cross and frozenset({pr, gr}) not in ROLES_CROSS_OK:
        return 0.0, 0.0
    if cross and cfg.strict:
        return 0.0, 0.0
    p_iv, p_dv = (pred.get("dv"), pred.get("iv")) if swapped else (pred.get("iv"), pred.get("dv"))
    sims = [name_sim(p_iv, gold.get("iv"), gold.get("iv_aliases") or [], cfg),
            name_sim(p_dv, gold.get("dv"), gold.get("dv_aliases") or [], cfg)]
    if gr == "moderation" or pred.get("moderator") or gold.get("moderator"):
        sims.append(moderator_sim(pred.get("moderator"), gold.get("moderator"),
                                  gold.get("moderator_aliases") or [], cfg))
    if not cross and (gr == "mediation" or pred.get("mediator") or gold.get("mediator")):
        if pred.get("mediator") or gold.get("mediator"):
            sims.append(name_sim(pred.get("mediator"), gold.get("mediator"),
                                 gold.get("mediator_aliases") or [], cfg))
    low = min(sims)
    if low < cfg.name_min:
        return 0.0, low
    score = sum(sims) / len(sims)
    if cross:
        score -= cfg.role_penalty
    if pred.get("functional_form") == gold.get("functional_form"):
        score += cfg.sign_bonus
    page = pred.get("_page_checked", pred.get("page"))
    if isinstance(page, int) and isinstance(gold.get("page"), int) and abs(page - gold["page"]) <= 1:
        score += cfg.page_bonus
    return max(score, 0.01), low


# ============================================================ Hungarian algorithm
def hungarian_max(weights: List[List[float]]) -> List[Tuple[int, int]]:
    """Maximum-weight assignment for a rows x cols matrix (weights >= 0, 0 = not allowed).
    Returns (row, col) pairs with weight > 0. Pure Python, O(n^3); fine for a few hundred rows."""
    n_rows = len(weights)
    n_cols = len(weights[0]) if n_rows else 0
    if not n_rows or not n_cols:
        return []
    n = max(n_rows, n_cols)
    big = max(max(r) for r in weights) if weights else 0.0
    # square cost matrix: cost = big - weight; padding and forbidden cells cost `big` (= weight 0)
    cost = [[big - (weights[i][j] if i < n_rows and j < n_cols else 0.0) for j in range(n)] for i in range(n)]
    inf = float("inf")
    u, v = [0.0] * (n + 1), [0.0] * (n + 1)
    p, way = [0] * (n + 1), [0] * (n + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [inf] * (n + 1), [False] * (n + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = []
    for j in range(1, n + 1):
        i = p[j] - 1
        if i < n_rows and j - 1 < n_cols and weights[i][j - 1] > 0:
            out.append((i, j - 1))
    return sorted(out)


# ============================================================ one paper
def match_paper(gold_rels: List[dict], pred_rels: List[dict], cfg: MatchConfig) -> dict:
    """Optimal one-to-one matching for one paper.
    Returns {"pairs": [(pi, gi, score, min_name)], "swapped": [(pi, gi)], "extra": [pi], "missed": [gi],
             "near": {gi: best min-name score of any unmatched model row (for the error taxonomy)}}."""
    w = [[0.0] * len(gold_rels) for _ in pred_rels]
    low = [[0.0] * len(gold_rels) for _ in pred_rels]
    for pi, p in enumerate(pred_rels):
        for gi, g in enumerate(gold_rels):
            w[pi][gi], low[pi][gi] = pair_detail(p, g, cfg)
    pairs = [(pi, gi, w[pi][gi], low[pi][gi]) for pi, gi in hungarian_max(w)]
    used_p = {pi for pi, *_ in pairs}
    used_g = {gi for _, gi, *_ in pairs}
    # leftovers: is the row there with iv and dv swapped?
    left_p = [pi for pi in range(len(pred_rels)) if pi not in used_p]
    left_g = [gi for gi in range(len(gold_rels)) if gi not in used_g]
    sw = [[pair_detail(pred_rels[pi], gold_rels[gi], cfg, swapped=True)[0] for gi in left_g] for pi in left_p]
    swapped = [(left_p[a], left_g[b]) for a, b in hungarian_max(sw)] if left_p and left_g else []
    used_p |= {pi for pi, _ in swapped}
    used_g |= {gi for _, gi in swapped}
    missed = [gi for gi in range(len(gold_rels)) if gi not in used_g]
    extra = [pi for pi in range(len(pred_rels)) if pi not in used_p]
    near = {gi: max((low[pi][gi] for pi in extra), default=0.0) for gi in missed}
    return {"pairs": sorted(pairs, key=lambda x: x[1]), "swapped": swapped,
            "extra": extra, "missed": missed, "near": near}
