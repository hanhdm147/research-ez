"""Vector RAG baseline for the 10 test questions (proposal slide 10, "stretch" comparison).

The baseline does what the proposal describes: split the papers into chunks, return the top-k
chunks most similar to the question, and let an LLM write Gap Cards from those chunks only.
It writes eval/question_runs/<label>.json in the same format as the graph agent, so both are
scored by eval/score_questions.py with the same rules.

Run from the project root:
    python eval/baseline_rag.py --dry-run                  # retrieval only: print the top chunks, no LLM
    python eval/baseline_rag.py --label rag_v1             # retrieval + LLM (core/llm.py, models from .env)
    python eval/baseline_rag.py --label rag_v1 --k 8 --only Q01 Q02

Design
  - Chunks never cross a page, so every chunk has one citekey and one PDF page; the LLM cites
    chunk ids and the code turns them back into (citekey, page). Quotes the LLM writes are
    kept as written, so the scorer checks them against the page text like any other quote.
  - The embedder is pluggable (anything with `embed(texts) -> list of vectors` and
    `similarity(a, b)`). The default TfidfEmbedder is pure Python and needs no download or
    API key, so the baseline runs offline and in tests. A real embedding model can be plugged
    in later; none is named here on purpose (check the provider's docs first).
  - The generator is pluggable too: `generate(prompt) -> (RagAnswer, info)`. The default
    calls core.llm.ask_json with the models saved in .env by the app. NOT tested with the
    real API in this commit; the tests use a fake generator.
  - The baseline has no critic agent, so novelty_label is left empty and related_papers is
    empty: Gap Card completeness of the baseline is reported but is not part of the comparison
    (the proposal compares top-3 and citation accuracy only).
"""

import argparse
import json
import math
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import score_questions as sq  # noqa: E402

CHUNK_WORDS = 150     # words per chunk
CHUNK_OVERLAP = 30    # words shared by two neighbouring chunks of the same page
TOP_K_CHUNKS = 8      # chunks given to the LLM per question
MAX_CARDS = 3

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set("""a an and are as at be been by for from has have in is it its of on or that the this
to was were with we our their they these those which not no than then also can may into""".split())


# ============================================================ chunks
def tokenize(text: str) -> List[str]:
    return [t for t in _TOKEN.findall((text or "").lower()) if t not in _STOP and len(t) > 1]


def chunk_pages(pages: Dict[str, Dict[int, str]], words: int = CHUNK_WORDS,
                overlap: int = CHUNK_OVERLAP) -> List[dict]:
    """[{"chunk_id", "citekey", "page", "text"}]; chunks stay inside one page."""
    if overlap >= words:
        raise ValueError("overlap must be smaller than words")
    chunks = []
    for citekey in sorted(pages):
        for page in sorted(pages[citekey]):
            w = (pages[citekey][page] or "").split()
            start, n = 0, 0
            while start < len(w):
                chunks.append({"chunk_id": f"{citekey}:p{page}:c{n}", "citekey": citekey, "page": page,
                               "text": " ".join(w[start:start + words])})
                n += 1
                if start + words >= len(w):
                    break
                start += words - overlap
    return chunks


# ============================================================ embedders
class TfidfEmbedder:
    """Sparse TF-IDF vectors (dict term -> weight), cosine similarity. Fit on the chunks."""

    def __init__(self) -> None:
        self.idf: Dict[str, float] = {}

    def fit(self, texts: Sequence[str]) -> "TfidfEmbedder":
        df = Counter()
        for t in texts:
            df.update(set(tokenize(t)))
        n = len(texts)
        self.idf = {term: math.log((1 + n) / (1 + c)) + 1 for term, c in df.items()}
        return self

    def embed(self, texts: Sequence[str]) -> List[Dict[str, float]]:
        out = []
        for t in texts:
            tf = Counter(tokenize(t))
            vec = {term: c * self.idf.get(term, 0.0) for term, c in tf.items() if term in self.idf}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            out.append({k: v / norm for k, v in vec.items()})
        return out

    @staticmethod
    def similarity(a: Dict[str, float], b: Dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(v * b.get(k, 0.0) for k, v in a.items())


class VectorIndex:
    def __init__(self, chunks: List[dict], embedder=None) -> None:
        self.chunks = chunks
        self.embedder = embedder or TfidfEmbedder()
        if hasattr(self.embedder, "fit"):
            self.embedder.fit([c["text"] for c in chunks])
        self.vectors = self.embedder.embed([c["text"] for c in chunks])

    def search(self, query: str, k: int = TOP_K_CHUNKS) -> List[Tuple[float, dict]]:
        q = self.embedder.embed([query])[0]
        scored = [(self.embedder.similarity(q, v), c) for v, c in zip(self.vectors, self.chunks)]
        scored.sort(key=lambda x: (-x[0], x[1]["chunk_id"]))
        return [(s, c) for s, c in scored[:k] if s > 0]


# ============================================================ LLM answer
class RagCitation(BaseModel):
    chunk_id: str = Field(description="id of the chunk the quote is copied from, e.g. Knight_2026:p12:c0")
    quote: str = Field(description="exact sentence copied from that chunk, at most 40 words")


class RagGapCard(BaseModel):
    title: str
    gap_type: int = Field(description="1 conflicting evidence, 2 knowledge void, 3 context/population, "
                                      "4 methodological, 5 measurement, 6 theoretical, "
                                      "7 practice vs. research, 8 author-stated")
    description: str
    research_question: str
    citations: List[RagCitation]


class RagAnswer(BaseModel):
    gap_cards: List[RagGapCard] = Field(description="at most 3, best first")


PROMPT = """You are helping a PhD student find research gaps. Use ONLY the excerpts below.

Question: {question}

Excerpts (each starts with its chunk id):
{excerpts}

Write at most {n} Gap Cards, the most convincing first. For each card give a title, a gap_type
(1 conflicting evidence, 2 knowledge void, 3 context/population, 4 methodological,
5 measurement, 6 theoretical, 7 practice vs. research, 8 author-stated), a short description,
one research question, and citations. Every citation must name a chunk id from the list above
and copy one sentence from that chunk word for word. Do not invent papers, results or pages.
If the excerpts do not support any gap, return an empty list."""


def build_prompt(question: str, hits: List[Tuple[float, dict]], n: int = MAX_CARDS) -> str:
    excerpts = "\n\n".join(f"[{c['chunk_id']}] {c['text']}" for _, c in hits)
    return PROMPT.format(question=question, excerpts=excerpts, n=n)


def llm_generator() -> Callable[[str], Tuple[RagAnswer, dict]]:
    """Default generator: core.llm.ask_json with the models the app saved in .env.
    Not tested with the real API here."""
    from dotenv import load_dotenv
    from core.llm import ask_json
    load_dotenv(ROOT / ".env")
    openrouter = [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",") if m.strip()]
    gemini = [m for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m]

    def generate(prompt: str) -> Tuple[RagAnswer, dict]:
        answer, provider, model = ask_json(prompt, RagAnswer, openrouter_models=openrouter,
                                           gemini_models=gemini)
        # ask_json does not report token counts; latency is measured by the caller
        return answer, {"provider": provider, "model": model, "tokens_in": None, "tokens_out": None}

    return generate


def to_gap_cards(answer: RagAnswer, chunks_by_id: Dict[str, dict]) -> List[dict]:
    """RAG cards -> Gap Card dicts in the run format. A citation to an unknown chunk id keeps
    citekey/page empty, so the scorer counts it as incomplete instead of guessing."""
    cards = []
    for c in answer.gap_cards[:MAX_CARDS]:
        cits = []
        for cit in c.citations:
            ch = chunks_by_id.get(cit.chunk_id.strip())
            cits.append({"citekey": ch["citekey"] if ch else "", "page": ch["page"] if ch else None,
                         "quote": cit.quote, "chunk_id": cit.chunk_id})
        cards.append({"title": c.title, "gap_type": c.gap_type, "description": c.description,
                      "research_question": c.research_question, "citations": cits,
                      "novelty_label": "", "related_papers": []})
    return cards


def run_baseline(key: dict, pages: Dict[str, Dict[int, str]], generate: Callable[[str], Tuple[RagAnswer, dict]],
                 label: str = "rag", k: int = TOP_K_CHUNKS, embedder=None,
                 only: Optional[List[str]] = None) -> dict:
    chunks = chunk_pages(pages)
    index = VectorIndex(chunks, embedder)
    by_id = {c["chunk_id"]: c for c in chunks}
    answers, last_info = [], {}
    for q in key.get("questions") or []:
        if only and q["qid"] not in only:
            continue
        hits = index.search(q.get("question") or "", k)
        t0 = time.perf_counter()
        error = None
        try:
            answer, info = generate(build_prompt(q.get("question") or "", hits))
            cards = to_gap_cards(answer, by_id)
            last_info = info or {}
        except Exception as e:  # one failed question must not stop the run; it scores as a miss
            cards, info, error = [], {}, f"{type(e).__name__}: {str(e)[:200]}"
        answers.append({"qid": q["qid"], "gap_cards": cards, "latency_s": round(time.perf_counter() - t0, 2),
                        "tokens_in": (info or {}).get("tokens_in"), "tokens_out": (info or {}).get("tokens_out"),
                        "retrieved": [c["chunk_id"] for _, c in hits], "error": error})
    return {"label": label, "system": "vector_rag", "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "run_info": {"k": k, "chunk_words": CHUNK_WORDS, "chunk_overlap": CHUNK_OVERLAP,
                         "embedder": type(index.embedder).__name__, "n_chunks": len(chunks),
                         "provider": last_info.get("provider"), "model": last_info.get("model")},
            "answers": answers}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--key", default=str(sq.KEY_PATH))
    ap.add_argument("--db", default=str(sq.DB_PATH))
    ap.add_argument("--label", default="rag_v1")
    ap.add_argument("--k", type=int, default=TOP_K_CHUNKS)
    ap.add_argument("--only", nargs="*", help="qids to run (default: all)")
    ap.add_argument("--dry-run", action="store_true", help="print the retrieved chunks; no LLM call")
    args = ap.parse_args(argv)

    key = sq.load_json(Path(args.key))
    pages = sq.load_pages_from_db(Path(args.db))
    if args.dry_run:
        index = VectorIndex(chunk_pages(pages))
        for q in key.get("questions") or []:
            if args.only and q["qid"] not in args.only:
                continue
            print(f"\n{q['qid']}: {q.get('question')}")
            for s, c in index.search(q.get("question") or "", args.k):
                print(f"  {s:.3f}  {c['chunk_id']}  {c['text'][:90]}...")
        return 0
    run = run_baseline(key, pages, llm_generator(), args.label, args.k, only=args.only)
    sq.RUNS_DIR.mkdir(parents=True, exist_ok=True)
    out = sq.RUNS_DIR / f"{args.label}.json"
    out.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"saved {out.relative_to(ROOT)}; score it with: python eval/score_questions.py {args.label}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
