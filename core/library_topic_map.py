"""Composite similarity and sector geometry for the Library Citation Explorer."""
from collections import Counter
from math import cos, log, sin, sqrt, tau
import re

WORDS = re.compile(r"[^\W_]+")
STOP = frozenset("a an and are as at be been by for from has have in is it its of on or "
                 "that the their these this to was were which with we our".split())
RINGS = (0.43, 0.71, 1.0)
ZONES = ("close", "related", "broad")
MAP_CANDIDATES = 30


def _terms(paper):
    text = " ".join((paper.get("title") or "", paper.get("abstract") or ""))
    return Counter(word for word in WORDS.findall(text.lower()) if word not in STOP)


def _topics(paper):
    labels = set()
    for field in ("topics", "concepts"):
        values = paper.get(field) or ()
        if isinstance(values, (str, dict)):
            values = (values,)
        for value in values:
            label = value.get("display_name") if isinstance(value, dict) else value
            if isinstance(label, str) and label.strip():
                labels.add(label.strip().lower())
    return labels


def seed_label(paper):
    author = (paper.get("authors") or "").split(",")[0].split()
    name = author[-1] if author else (paper.get("title") or "—").split()[0]
    year = paper.get("year")
    return f"{name[:10]} '{str(year)[-2:]}" if year else name[:14]


def _tfidf(counts, idf):
    weighted = {word: counts[word] * idf[word] for word in sorted(counts)}
    norm = sqrt(sum(weight * weight for weight in weighted.values())) or 1
    return {word: weight / norm for word, weight in weighted.items()}


def _cosine(left, right):
    return min(1.0, sum(left[word] * right[word] for word in sorted(left.keys() & right.keys())))


def similarity_zone(pct):
    return "close" if pct >= 60 else "related" if pct >= 35 else "broad"


def similarity_radius(pct):
    """Map integer scores from each zone to its own radial interval."""
    if pct >= 60:
        low, high, fraction = 0.16, 0.42, (pct - 60) / 40
    elif pct >= 35:
        low, high, fraction = 0.44, 0.70, (pct - 35) / 24
    else:
        low, high, fraction = 0.72, 0.94, pct / 34
    return low * fraction + high * (1 - fraction)


def topic_scores(seeds, candidates):
    """Score candidates against a pooled seed document and retain individual affinities."""
    documents = [_terms(paper) for paper in (*seeds, *candidates)]
    frequencies = Counter(word for counts in documents for word in counts)
    idf = {word: 1 + log((1 + len(documents)) / (1 + frequency))
           for word, frequency in frequencies.items()}
    seed_docs = documents[:len(seeds)]
    pooled = Counter()
    for counts in seed_docs:
        pooled.update(counts)
    seed_vector = _tfidf(pooled, idf)
    individual = [_tfidf(counts, idf) for counts in seed_docs]
    seed_topics = set().union(*(_topics(seed) for seed in seeds))
    labels = {seed["item_id"]: seed_label(seed) for seed in seeds}

    scores = {}
    for paper, counts in zip(candidates, documents[len(seeds):]):
        vector = _tfidf(counts, idf)
        text_score = _cosine(vector, seed_vector)
        topics = _topics(paper)
        union = topics | seed_topics
        topic_score = len(topics & seed_topics) / len(union) if union else 0.0
        matched = tuple(seed_id for seed_id in labels if seed_id in (paper.get("matched_seeds") or ()))
        link_score = min(1.0, len(matched) / min(2, len(seeds))) if seeds else 0.0
        fallback = not (paper.get("abstract") or "").strip()
        text_weight, topic_weight = (0.25, 0.55) if fallback else (0.45, 0.35)
        pct = round(100 * (text_weight * text_score + topic_weight * topic_score + 0.20 * link_score)
                    / (1 if union else text_weight + 0.20))
        scores[paper["id"]] = dict(
            similarity_pct=pct, text_pct=round(100 * text_score), topic_pct=round(100 * topic_score),
            link_pct=round(100 * link_score), matched_seed_count=len(matched), total_seed_count=len(seeds),
            matched_seed_labels=tuple(labels[seed_id] for seed_id in matched), matched_seed_ids=matched,
            used_no_abstract_fallback=fallback, zone=similarity_zone(pct),
            per_seed_affinity=tuple(_cosine(vector, other) for other in individual),
        )
    return scores


def map_candidates(candidates, scores):
    return sorted(candidates, key=lambda paper: (
        -scores[paper["id"]]["similarity_pct"], -paper["cited_by_count"], repr(paper["id"])
    ))[:MAP_CANDIDATES]


def _xy(radius, angle):
    return radius * cos(angle), radius * sin(angle)


def sector_radar(seeds, ranked, scores):
    """Return candidate points, seed anchors, and dashed sector endpoints."""
    count = len(seeds)
    step = tau / max(1, count)
    angles = [tau / 4 - index * step for index in range(count)]
    anchors = {seed["item_id"]: _xy(1.10, angle) if count > 1 else (0, 0)
               for seed, angle in zip(seeds, angles)}
    boundaries = [_xy(1, angle - step / 2) for angle in angles] if count > 1 else []
    if count < 2:
        ordered = sorted(ranked, key=lambda paper: (paper.get("year") or 0, repr(paper["id"])))
        points = {paper["id"]: _xy(similarity_radius(scores[paper["id"]]["similarity_pct"]),
                                    tau / 4 - index * tau / len(ordered))
                  for index, paper in enumerate(ordered)}
        return points, anchors, boundaries

    points = {}
    sector_offsets = (0, *(sign * index * 0.025 for index in range(1, 19) for sign in (1, -1)))
    border_offsets = (0, *(sign * index * 0.006 for index in range(1, 19) for sign in (1, -1)))
    indices = {seed_id: index for index, seed_id in enumerate(anchors)}
    for paper in ranked:
        breakdown = scores[paper["id"]]
        matched = {indices[seed_id] for seed_id in breakdown["matched_seed_ids"]}
        affinity = breakdown["per_seed_affinity"]
        sector = min(matched or range(count), key=lambda index: (-affinity[index], index))
        adjacent = [index for index in matched if (index + 1) % count in matched]
        if adjacent:
            border = min(adjacent, key=lambda index: (-(affinity[index] + affinity[(index + 1) % count]), index))
            angle = angles[border] - step / 2
        else:
            angle = angles[sector]
        radius = similarity_radius(breakdown["similarity_pct"])
        offsets = border_offsets if adjacent else sector_offsets
        choices = [_xy(radius, angle + offset * step) for offset in offsets]
        for x, y in choices:
            if all((x - px) ** 2 + (y - py) ** 2 >= 0.055 ** 2 for px, py in points.values()):
                break
        else:
            x, y = max(choices, key=lambda p: min((p[0] - px) ** 2 + (p[1] - py) ** 2
                                                  for px, py in points.values()))
        points[paper["id"]] = x, y
    return points, anchors, boundaries
