"""FB-97 real-API relevance check for the Scout search (not run in CI; uses the keys in .env, never prints them).

For each idea below: the intake (1 LLM call, the app's provider chain and saved models), the anchored queries
(<= 5) + the Tier-1 basket call (<= 6 OpenAlex search calls), the topic-first ranking and the minimum-tier
filter (Tier 2+ as in the app). It reports, it does not assert: the share of the top 25 whose title or
OpenAlex abstract holds the anchor or a synonym (target >= 80 %), and the top 10 titles so a person can judge.
Output: eval/results/scout_relevance_<date>.md.

    python eval/scout_relevance.py            # all ideas
    python eval/scout_relevance.py 1 3        # ideas 1 and 3 only

Design by Hân's external AI (prompt exports/external_ai_search_relevance.md), wired to core.llm.ask_json here.
"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from core import scout_agent as sa, scout_relevance as sr, scout_search as ss  # noqa: E402

IDEAS: List[Dict[str, str]] = [
    {"id": "spiritual_tourism", "idea": "tôi muốn tìm hiểu về các hướng nghiên cứu mới trong du lịch tâm linh"},
    {"id": "ai_travel_delegation", "idea": "tìm hiểu về AI agent trong lập kế hoạch du lịch, ủy quyền cho AI làm việc "
                                           "đó, nếu có context du lịch tâm linh thì càng tốt"},
    {"id": "online_product_return", "idea": "Tôi muốn tìm hiểu về hành vi trả sản phẩm của người mua hàng online, đề "
                                            "xuất 10 bài báo liên quan nhất trên các tạp chí marketing uy tín"},
    {"id": "ai_post_purchase_return", "idea": "tôi muốn viết bài nghiên cứu khoa học liên quan đến ứng dụng Ai và trả "
                                              "hàng sau mua, hãy gợi ý cho tôi những keywords để tìm đọc bài"},
    {"id": "ai_short_video_addiction", "idea": "mình muốn tìm hiểu về hiện tượng mọi người muốn xem phim ngắn do AI "
                                               "tạo ngày càng tăng, như bị nghiện vậy"},
    {"id": "quiet_quitting", "idea": "Tôi thấy hiện nay có một số người trẻ họ không tích cực làm việc nhưng cũng "
                                     "không nghỉ việc, tôi muốn tìm hiểu sâu hơn về động lực của họ."},
    {"id": "ai_online_sales", "idea": "Tôi quan tâm đến việc áp dụng AI cho bán hàng online."},
]
YEARS = (2015, 2026)
MIN_TIER = 2
TOP = 25


def make_ask():
    """ask(prompt, schema) with the models saved in .env (the same chain as the app), or None without a key."""
    from core.llm import ask_json
    or_key, gm_key = os.getenv("OPENROUTER_API_KEY", ""), os.getenv("GEMINI_API_KEY", "")
    if not (or_key or gm_key):
        return None
    or_models = [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",") if m.strip()] if or_key else []
    gm_models = [m for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m] if gm_key else []

    def ask(prompt, schema):
        answer, _provider, _model = ask_json(prompt, schema, openrouter_models=or_models, gemini_models=gm_models)
        return answer
    return ask


def evaluate_one(item: Dict[str, str], api_key: str, ask) -> Dict:
    idea = item["idea"]
    fb = sa.fallback_title(idea)
    if ask is not None:
        plan = ask(sa.intake_prompt(idea), sa.IdeaPlan)
        norm = sr.normalize_plan(plan.anchor, plan.synonyms, plan.facets, plan.concepts, plan.title, fb)
        anchor, synonyms, facets = str(norm["anchor"]), list(norm["synonyms"]), list(norm["facets"])
        queries = sa.clean_queries(anchor, plan.queries, synonyms=synonyms, facets=facets)
    else:
        anchor, synonyms, facets = fb, [], []
        queries = sa.clean_queries(anchor, [])
    out = ss.search(api_key, queries, *YEARS, abstracts=False, use_cache=False, anchor=anchor, synonyms=synonyms,
                    facets=facets)
    kept = ss.filter_tier(out["rows"], MIN_TIER)
    broadened: List[str] = []
    if len(kept) < sa.MIN_FOUND:   # as Leo does in the graph: one broadened search that keeps the anchor
        broadened = sa.broaden_queries([anchor], queries, anchor=anchor, synonyms=synonyms, facets=facets)
        if broadened:
            more = ss.search(api_key, broadened, *YEARS, abstracts=False, use_cache=False, anchor=anchor,
                             synonyms=synonyms, facets=facets)
            seen = {r["openalex_id"] for r in out["rows"]}
            rows = out["rows"] + [r for r in more["rows"] if r["openalex_id"] not in seen]
            ss.score(rows, *YEARS, anchor=anchor, synonyms=synonyms, facets=facets)
            out = dict(out, rows=rows, calls=(out.get("calls") or 0) + (more.get("calls") or 0),
                       cost_usd=round((out.get("cost_usd") or 0) + (more.get("cost_usd") or 0), 4))
            kept = ss.filter_tier(rows, MIN_TIER)
    top = kept[:TOP]
    hits = sum(1 for r in top if r.get("on_topic"))
    return {"id": item["id"], "idea": idea, "anchor": anchor, "synonyms": synonyms, "facets": facets,
            "queries": queries + [f"(broadened) {q}" for q in broadened], "returned": out["counts"].get("returned", 0), "after_tier": len(kept),
            "top_n": len(top), "hits": hits, "pct": round(100.0 * hits / len(top), 1) if top else 0.0,
            "calls": out.get("calls"), "cost": out.get("cost_usd"),
            "top10": [(r["score"], r.get("topic_match"), r.get("tier_tier"), r.get("year"), r.get("on_topic"),
                       r.get("title") or "") for r in top[:10]]}


def write_report(results: List[Dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Scout relevance check ({date.today().isoformat()})", "",
             f"Target: >= 80 % of the top {TOP} (Tier {MIN_TIER}+, {YEARS[0]}-{YEARS[1]}) hold the anchor or a "
             "synonym in the title or OpenAlex abstract. Report only.", "",
             "| Idea | Anchor | Queries | After tier | On-topic in top | Share | Calls | Cost |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in results:
        lines.append(f"| `{r['id']}` | {r['anchor']} | {len(r['queries'])} | {r['after_tier']} | "
                     f"{r['hits']}/{r['top_n']} | **{r['pct']} %** | {r['calls']} | ${r['cost']} |")
    lines.append("")
    for r in results:
        lines += [f"## {r['id']}", f"- Idea: {r['idea']}",
                  f"- Anchor: `{r['anchor']}` · synonyms: {r['synonyms']} · facets: {r['facets']}",
                  f"- Queries: {r['queries']}", "- Top 10 (score, topic match, tier, year, on-topic, title):"]
        lines += [f"  - {s} · {tm} · T{t} · {y} · {'yes' if on else 'NO'} · {title}" for s, tm, t, y, on, title in r["top10"]]
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: List[str]) -> None:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("OPENALEX_API_KEY", "")
    if not api_key:
        raise SystemExit("OPENALEX_API_KEY is missing in .env")
    ask = make_ask()
    pick = [int(a) for a in argv if a.isdigit()]
    items = [it for i, it in enumerate(IDEAS, 1) if not pick or i in pick]
    results = []
    for it in items:
        print(f"... {it['id']}", flush=True)
        results.append(evaluate_one(it, api_key, ask))
        print(f"    anchor={results[-1]['anchor']!r} on-topic {results[-1]['hits']}/{results[-1]['top_n']}", flush=True)
    path = ROOT / "eval" / "results" / f"scout_relevance_{date.today().isoformat()}.md"
    write_report(results, path)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
