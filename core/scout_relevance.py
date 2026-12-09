"""Deterministic topic anchoring, query enforcement and topic-match scoring for the Scout (FB-97). No UI text.

FB-97 (Hân 2026-12-05): the idea "new research directions in spiritual tourism" gave 24 of 25 generic
technology-acceptance papers, because the intake drifted to an IS construct, query 1 had no anchor to the
subject and relevance was normalised per query. Design by Hân's external AI (prompt
exports/external_ai_search_relevance.md), integrated and tested here:

1. the intake returns an `anchor` (the student's subject, 1-4 words), `synonyms` (equivalents only) and
   `facets` (aspects the idea mentions); normalize_plan() enforces concepts[0] == anchor;
2. build_anchored_queries(): every OpenAlex query contains the anchor or a synonym (enforced in Python,
   never trusted from the LLM); query 1 = the anchor alone (also used by the Tier-1 basket call);
3. compute_topic_match(): title / abstract matching with a light stemmer and tight phrase windows; a row
   with no anchor / synonym hit is off-topic and ranked after every on-topic row (scout_search.score).
4. HITL #1 (Section 12): the student picks 1 or 2 of five English keywords. One keyword is the anchor; two
   keywords make a PAIR anchor "k1 + k2" (PAIR_SEP): queries hold both words, the topic match prefers rows
   holding both words, and broadening never falls back to one of them alone (too wide).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, Iterable, List, Sequence, Tuple

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into",
    "is", "it", "of", "on", "or", "that", "the", "their", "this", "to", "with",
})

_META_PHRASES = frozenset({
    "new research directions", "research directions", "future research",
    "research trends", "emerging trends", "literature review", "systematic review",
    "top journals", "marketing journals", "management journals", "is journals",
    "academic papers", "research papers", "key papers", "keywords",
    "suggest papers", "recommend papers",
})

_SUFFIX_RULES: Tuple[Tuple[str, str, int], ...] = (
    ("ational", "ate", 4),
    ("ization", "iz", 4),
    ("iveness", "iv", 4),
    ("fulness", "ful", 4),
    ("ousness", "ous", 4),
    ("ation", "", 4),
    ("ating", "", 4),
    ("ated", "", 4),
    ("ment", "", 4),
    ("ness", "", 4),
    ("ious", "", 4),
    ("ical", "", 4),
    ("ity", "", 4),
    ("age", "", 5),
    ("ism", "", 4),
    ("ist", "", 4),
    ("ive", "", 4),
    ("ion", "", 4),
    ("ate", "", 4),
    ("ing", "", 3),
    ("ed", "", 3),
    ("er", "", 4),
    ("ic", "", 4),
    ("ly", "", 4),
)

_DOUBLE_CONSONANTS = frozenset("bdglmnprt")
_ECOMM_RE = re.compile(r"\be[\s\-]+commerce\b", re.I)
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.I)
_BOOL_NOT_RE = re.compile(r"\bNOT\b")
PAIR_SEP = " + "          # two chosen keywords travel as one anchor string "k1 + k2"
MAX_KEYWORDS = 2
KEYWORD_OPTIONS = 5


def normalize_text(text: str) -> str:
    """Lowercase, NFKC-normalised text; "e-commerce" / "e commerce" -> "ecommerce"."""
    s = unicodedata.normalize("NFKC", str(text or "")).lower()
    return _ECOMM_RE.sub("ecommerce", s)


def _stem(word: str) -> str:
    """Light deterministic English stemmer; short words and acronyms (ai, hr) are kept."""
    w = word.lower()
    if len(w) <= 3 or w.isdigit():
        return w
    # 1. plurals
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith(("ches", "shes", "sses", "xes", "zes")) and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")) and len(w) > 3:
        w = w[:-1]
    # 2. one derivational / inflectional suffix
    stripped_inflection = False
    for suf, repl, min_stem in _SUFFIX_RULES:
        if w.endswith(suf) and len(w) - len(suf) >= min_stem:
            w = w[:-len(suf)] + repl
            stripped_inflection = suf in ("ing", "ed", "er")
            break
    # 3. double consonant after -ing / -ed / -er (plann -> plan, quitt -> quit)
    if stripped_inflection and len(w) >= 4 and w[-1] == w[-2] and w[-1] in _DOUBLE_CONSONANTS:
        w = w[:-1]
    # 4. silent trailing -e on longer stems (manage -> manag)
    if len(w) >= 6 and w.endswith("e") and not w.endswith("ee"):
        w = w[:-1]
    return w


def tokenize_stemmed(text: str, drop_stopwords: bool = False) -> List[str]:
    toks = _TOKEN_RE.findall(normalize_text(text))
    if drop_stopwords and len(toks) > 1:
        toks = [t for t in toks if t not in _STOPWORDS] or toks
    return [_stem(t) for t in toks]


def clean_term(term: str, max_len: int = 60) -> str:
    """One term without quotes and with single spaces."""
    return " ".join(str(term or "").replace('"', " ").split())[:max_len].strip()


def is_meta_term(term: str) -> bool:
    """True for a request word ("new research directions", "keywords"), not a research subject."""
    t = clean_term(term).lower()
    return not t or t in _META_PHRASES


def split_anchor(anchor: str) -> List[str]:
    """[k1, k2] for a pair anchor "k1 + k2", else [anchor] ([] when empty)."""
    parts = [clean_term(p) for p in str(anchor or "").split(PAIR_SEP)]
    parts = [p for p in parts if p]
    return parts[:2] if len(parts) >= 2 else parts


def pair_anchor(first: str, second: str) -> str:
    return f"{clean_term(first, 30)}{PAIR_SEP}{clean_term(second, 30)}"


def anchor_query(anchor: str) -> str:
    """The OpenAlex query of an anchor: a pair becomes '"k1" "k2"' (both words), else the quoted term."""
    parts = split_anchor(anchor)
    if len(parts) == 2:
        return f"{quote_term(parts[0])} {quote_term(parts[1])}"
    return quote_term(anchor)


def query_terms(query: str) -> List[str]:
    """The phrases of one query: quoted phrases and the words between them (AND / OR split them)."""
    out: List[str] = []
    for quoted, bare in re.findall(r'"([^"]+)"|([^"]+)', str(query or "")):
        for part in ([quoted] if quoted else re.split(r"\b(?:AND|OR)\b", bare)):
            if term := clean_term(part.strip(" ()"), 120):
                out.append(term)
    return out


def pair_query(first: str, second: str) -> str:
    """The two queries searched together (FB-136); "" when one already holds the other or either is Boolean."""
    if any(re.search(r"\b(?:AND|OR|NOT)\b", q) for q in (first, second)):
        return ""
    a, b = query_terms(first), query_terms(second)
    low_a, low_b = {t.lower() for t in a}, {t.lower() for t in b}
    if not a or not b or low_a <= low_b or low_b <= low_a:
        return ""
    return " ".join(quote_term(t) for t in dedupe_terms([*a, *b], limit=4))


def wider_queries(used: Sequence[str], max_queries: int = 5) -> List[str]:
    """Wider versions of the user's own queries, to propose when too few papers were found (never searched
    without approval): each phrase of a combined query alone, an exact phrase unquoted, a long phrase cut."""
    out: List[str] = []
    add = _adder(out, {" ".join(str(u).split()).lower() for u in used or ()}, max_queries)
    for query in used or ():
        if re.search(r"\bNOT\b", query):
            continue
        terms = query_terms(query)
        if len(terms) >= 2:
            for term in terms:
                add(quote_term(term))
            continue
        words = terms[0].split() if terms else []
        if len(words) >= 2 and '"' in query:
            add(" ".join(words))
        elif len(words) >= 3:
            add(" ".join(words[:2]))
            add(" ".join(words[-2:]))
    return out


def clean_keywords(raw: Iterable[str], limit: int = MAX_KEYWORDS) -> List[str]:
    """Keywords typed or picked by the student: no quotes / plus signs, no request words, no duplicates."""
    cleaned = [clean_term(str(x).replace("+", " "), 30) for x in raw or ()]
    return dedupe_terms(cleaned, limit=limit)


def normalize_keyword_options(raw: Iterable[str], fallback: Iterable[str] = (), limit: int = KEYWORD_OPTIONS) -> List[str]:
    """Up to five distinct English keyword options (the LLM's, then the anchor / synonyms / facets / concepts)."""
    first = clean_keywords(raw, limit=limit)
    return dedupe_terms([*first, *[clean_term(str(x).replace("+", " "), 30) for x in fallback or ()]], limit=limit)


def quote_term(term: str) -> str:
    """A multi-word term in double quotes (OpenAlex exact phrase); one word as it is."""
    t = clean_term(term, max_len=120)
    if not t:
        return ""
    return f'"{t}"' if " " in t else t


def dedupe_terms(terms: Iterable[str], exclude: Iterable[str] = (), limit: int = 10) -> List[str]:
    """Cleaned terms without case-insensitive duplicates, `exclude` and request words."""
    seen = {clean_term(x).lower() for x in exclude if clean_term(x)}
    out: List[str] = []
    for raw in terms or ():
        t = clean_term(raw)
        key = t.lower()
        if t and key not in seen and not is_meta_term(t):
            seen.add(key)
            out.append(t)
            if len(out) >= limit:
                break
    return out


def normalize_plan(raw_anchor: str, raw_synonyms: Sequence[str], raw_facets: Sequence[str],
                   raw_concepts: Sequence[str], raw_title: str, fallback: str) -> Dict[str, object]:
    """Anchor-first invariants on an intake answer (also an older answer without the anchor fields)."""
    cleaned_concepts = dedupe_terms(raw_concepts, limit=4)
    title = clean_term(raw_title, max_len=90)
    anchor = clean_term(raw_anchor)
    old_shape = not anchor
    if not anchor:   # older answer shape: concepts[0] -> title -> the idea's first words
        anchor = (cleaned_concepts[0] if cleaned_concepts else "") or title or clean_term(fallback, max_len=90)
    synonyms = dedupe_terms(raw_synonyms, exclude=[anchor], limit=4)
    if old_shape and not synonyms and len(cleaned_concepts) > 1:
        synonyms = dedupe_terms(cleaned_concepts[1:], exclude=[anchor], limit=3)
    facets = dedupe_terms(raw_facets, exclude=[anchor, *synonyms], limit=3)
    concepts = ([anchor] + dedupe_terms(cleaned_concepts, exclude=[anchor], limit=3)) if anchor else []
    if not title:
        title = anchor or clean_term(fallback, max_len=90)
    return {"anchor": anchor, "synonyms": synonyms, "facets": facets, "concepts": concepts, "title": title}


def _find_anchor_match(query: str, anchor_terms: Sequence[str]) -> str:
    """The longest anchor / synonym found in the query (word boundaries), else ''."""
    q_low = " ".join(str(query or "").split()).lower()
    for term in sorted(anchor_terms, key=len, reverse=True):
        t = clean_term(term)
        if t and re.search(r"(?<![a-z0-9])" + re.escape(t.lower()) + r"(?![a-z0-9])", q_low):
            return t
    return ""


def _ensure_anchored_query(query: str, anchor_terms: Sequence[str]) -> str:
    """An LLM query kept only when it holds the anchor or a synonym (that phrase quoted); else ''."""
    q = " ".join(str(query or "").split())[:120].strip()
    if not q or not q.strip('"').strip() or _BOOL_NOT_RE.search(q):
        return ""
    hit = _find_anchor_match(q, anchor_terms)
    if not hit:
        return ""
    if " " in hit and f'"{hit.lower()}"' not in q.lower():
        pat = re.compile(r'(?<![a-z0-9"])' + re.escape(hit) + r'(?![a-z0-9"])', re.I)
        q = pat.sub(f'"{hit}"', q, count=1)
    return q[:120]


def _adder(out: List[str], seen: set, max_queries: int):
    def add(q: str) -> None:
        q = " ".join(str(q or "").split())[:120].strip()
        if q and q.lower() not in seen and len(out) < max_queries:
            seen.add(q.lower())
            out.append(q)
    return add


def _pair_queries(pair: Sequence[str], facets: Sequence[str], llm_queries: Sequence[str], max_queries: int) -> List[str]:
    """Queries of two chosen keywords: every query holds BOTH (OpenAlex ANDs the words)."""
    k1, k2 = pair
    facs = dedupe_terms(facets, exclude=[k1, k2], limit=3)
    out: List[str] = []
    add = _adder(out, set(), max_queries)
    both = f"{quote_term(k1)} {quote_term(k2)}"
    add(both)                                        # 1. the exact pair
    add(f"{k1} {k2}")                                # 2. the same words unquoted (ANDed, order free)
    for f in facs:                                   # 3. the pair + one facet
        add(f"{both} {quote_term(f)}")
    for raw_q in llm_queries or ():                  # 4. the LLM's queries that hold both
        vq = _ensure_anchored_query(raw_q, [k1])
        vq = _ensure_anchored_query(vq, [k2]) if vq else ""
        if vq:
            add(vq)
    return out[:max_queries]


def build_anchored_queries(anchor: str, synonyms: Sequence[str] = (), facets: Sequence[str] = (),
                           llm_queries: Sequence[str] = (), max_queries: int = 5) -> List[str]:
    """OpenAlex queries where every query holds the anchor or a synonym. Query 1 = the anchor alone."""
    pair = split_anchor(anchor)
    if len(pair) == 2:
        return _pair_queries(pair, facets, llm_queries, max_queries)
    a = clean_term(anchor)
    syns = dedupe_terms(synonyms, exclude=[a], limit=4)
    facs = dedupe_terms(facets, exclude=[a, *syns], limit=3)
    anchor_terms = [t for t in [a, *syns] if t]
    if not anchor_terms:
        return []
    out: List[str] = []
    add = _adder(out, set(), max_queries)
    add(quote_term(a or syns[0]))                    # 1. the anchor alone (the basket call uses it too)
    for f in facs:                                   # 2. anchor + one facet; first synonym + first facet
        add(f"{quote_term(a)} {quote_term(f)}" if a else "")
    if facs and syns:
        add(f"{quote_term(syns[0])} {quote_term(facs[0])}")
    for s in syns:                                   # 3. each synonym alone
        add(quote_term(s))
    for raw_q in llm_queries or ():                  # 4. the LLM's queries that are anchored
        vq = _ensure_anchored_query(raw_q, anchor_terms)
        if vq:
            add(vq)
    return out[:max_queries]


def build_broadened_queries(anchor: str, synonyms: Sequence[str], facets: Sequence[str], used: Sequence[str],
                            max_queries: int = 5) -> List[str]:
    """Wider queries that still hold the anchor or a synonym. In OpenAlex words without operators are
    combined with AND, so broadening = fewer facets or unquoted phrases, never extra unanchored concepts."""
    pair = split_anchor(anchor)
    if len(pair) == 2:
        k1, k2 = pair
        out: List[str] = []
        add = _adder(out, {" ".join(str(u).split()).lower() for u in used or ()}, max_queries)
        add(f"{k1} {k2}")                            # words ANDed in any order
        if " " in k1:
            add(f"{quote_term(k1)} {k2}")
        if " " in k2:
            add(f"{k1} {quote_term(k2)}")
        for q in used or ():                         # earlier pair queries without the quotes
            if _find_anchor_match(q, [k1]) and _find_anchor_match(q, [k2]):
                add(" ".join(str(q).replace('"', " ").split()))
        return out[:max_queries]                     # never one keyword alone: too wide
    a = clean_term(anchor)
    syns = dedupe_terms(synonyms, exclude=[a], limit=4)
    facs = dedupe_terms(facets, exclude=[a, *syns], limit=3)
    anchor_terms = [t for t in [a, *syns] if t]
    if not anchor_terms:
        return []
    out = []
    add = _adder(out, {" ".join(str(u).split()).lower() for u in used or ()}, max_queries)
    for s in syns:                                   # 1. unused synonyms alone
        add(quote_term(s))
    for f in facs:                                   # 2. facet phrase unquoted, anchor still quoted
        if " " in f and a:
            add(f"{quote_term(a)} {f}")
    for t in anchor_terms:                           # 3. multi-word anchor / synonym unquoted (AND of its words)
        if " " in t:
            add(t)
    for q in used or ():                             # 4. earlier anchored queries with the facet words unquoted
        hit = _find_anchor_match(q, anchor_terms)
        if not hit:
            continue
        unquoted = " ".join(str(q).replace('"', " ").split())
        if " " in hit:
            pat = re.compile(r"(?<![a-z0-9])" + re.escape(hit) + r"(?![a-z0-9])", re.I)
            unquoted = pat.sub(f'"{hit}"', unquoted, count=1)
        add(unquoted)
    return out[:max_queries]


def _match_term_in_tokens(term_tokens: Sequence[str], doc_tokens: Sequence[str]) -> Tuple[float, int]:
    """(strength, count): 1.0 exact stemmed phrase, 0.85 all words within len + 2 tokens, 0.0 no full match
    (one word of a two-word anchor never counts)."""
    n, m = len(term_tokens), len(doc_tokens)
    if n == 0 or m == 0 or m < n:
        return 0.0, 0
    if n == 1:
        cnt = sum(1 for tok in doc_tokens if tok == term_tokens[0])
        return (1.0, cnt) if cnt else (0.0, 0)
    terms = list(term_tokens)
    exact = sum(1 for i in range(m - n + 1) if list(doc_tokens[i:i + n]) == terms)
    if exact:
        return 1.0, exact
    needed, win, cnt, last_end = set(terms), n + 2, 0, -1
    for i in range(m - n + 1):
        if i < last_end:
            continue
        if needed.issubset(doc_tokens[i:min(m, i + win)]):
            cnt += 1
            last_end = i + n
    return (0.85, cnt) if cnt else (0.0, 0)


def compute_topic_match(title: str, abstract: str, anchor: str, synonyms: Sequence[str] = (),
                        facets: Sequence[str] = ()) -> Dict[str, object]:
    """{topic_match 0..1, on_topic, matched_terms}. Title hits weigh more than abstract hits; the anchor
    weighs 0.70 and the facets 0.30 when there are facets."""
    pair = split_anchor(anchor)
    if len(pair) == 2:
        return _pair_topic_match(title, abstract, pair, facets)
    a = clean_term(anchor)
    syns = dedupe_terms(synonyms, exclude=[a], limit=4)
    facs = dedupe_terms(facets, exclude=[a, *syns], limit=3)
    if not a and not syns:
        return {"topic_match": 1.0, "on_topic": True, "matched_terms": []}
    title_toks, abs_toks = tokenize_stemmed(title), tokenize_stemmed(abstract)
    matched: List[str] = []
    title_best = abs_best = 0.0
    abs_hits = 0
    weighted = ([(a, 1.00, 0.75)] if a else []) + [(s, 0.90, 0.68) for s in syns]
    for term, w_title, w_abs in weighted:
        t_toks = tokenize_stemmed(term, drop_stopwords=True)
        t_str, _ = _match_term_in_tokens(t_toks, title_toks)
        a_str, a_cnt = _match_term_in_tokens(t_toks, abs_toks)
        if t_str > 0 or a_str > 0:
            matched.append(term)
        title_best = max(title_best, w_title * t_str)
        abs_best = max(abs_best, w_abs * a_str)
        abs_hits += a_cnt
    if title_best > 0 and abs_best > 0:
        anchor_score = min(1.0, max(title_best, abs_best) + 0.10)
    elif title_best > 0:
        anchor_score = title_best
    elif abs_best > 0:
        anchor_score = min(0.90, abs_best + (0.10 if abs_hits >= 2 else 0.0))
    else:
        anchor_score = 0.0
    return _blend_facets(title_toks, abs_toks, anchor_score, matched, facs)


def _pair_topic_match(title: str, abstract: str, pair: Sequence[str], facets: Sequence[str]) -> Dict[str, object]:
    """Two keywords: a row holding BOTH scores the average of the two; a row holding one scores half of it."""
    parts = [compute_topic_match(title, abstract, k) for k in pair]
    s1, s2 = float(parts[0]["topic_match"]), float(parts[1]["topic_match"])
    anchor_score = (s1 + s2) / 2 if s1 > 0 and s2 > 0 else 0.5 * max(s1, s2)
    matched = [m for p in parts for m in p["matched_terms"]]
    facs = dedupe_terms(facets, exclude=list(pair), limit=3)
    return _blend_facets(tokenize_stemmed(title), tokenize_stemmed(abstract), anchor_score, matched, facs)


def _blend_facets(title_toks: Sequence[str], abs_toks: Sequence[str], anchor_score: float, matched: List[str],
                  facs: Sequence[str]) -> Dict[str, object]:
    on_topic = anchor_score > 0.0
    facet_scores: List[float] = []
    for f in facs:
        f_toks = tokenize_stemmed(f, drop_stopwords=True)
        ft, _ = _match_term_in_tokens(f_toks, title_toks)
        fa, _ = _match_term_in_tokens(f_toks, abs_toks)
        best = max(ft, 0.75 * fa)
        if best > 0:
            matched.append(f)
        facet_scores.append(best)
    facet_avg = sum(facet_scores) / len(facet_scores) if facet_scores else 0.0
    if not on_topic:
        topic_match = round(0.15 * facet_avg, 3) if facet_scores else 0.0
    elif facet_scores:
        topic_match = round(0.70 * anchor_score + 0.30 * facet_avg, 3)
    else:
        topic_match = round(anchor_score, 3)
    return {"topic_match": topic_match, "on_topic": on_topic, "matched_terms": matched}
