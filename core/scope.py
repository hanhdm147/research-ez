"""Project scope (FB-20, B1) and the support level of each paper design (FB-53). No UI text.

Scope = two short texts the user types once in Settings: the review TOPIC and the focal DV
(outcome). They are saved in data/project_scope.json (git-ignored) and used in the OpenAlex queries
(core/novelty.quick_check, the research-model search query) and in the gap / model prompts, so a gap
claim is bounded by a stated review question. No new table, no card (Hân's cut-down of FB-20).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

SCOPE_FILE = Path("data") / "project_scope.json"

# FB-53: how well the pipeline (hypothesis rows X -> Y with a sign) fits each design label.
SUPPORT = {
    "SURVEY_SEM": "good", "SURVEY_REGRESSION": "good", "EXPERIMENT": "good",
    "ARCHIVAL_ECONOMETRIC": "partial", "CONFIGURATIONAL_QCA_NCA": "partial", "META_ANALYSIS": "partial",
    "QUALITATIVE_PROPOSITION": "none",
}
COUNTS_FOR_GAPS = ("good", "partial")   # 'none' papers stay visible but are left out of gap counts


def support_level(design: Optional[str]) -> str:
    """good / partial / none, or 'unknown' when the paper has no design label yet."""
    return SUPPORT.get((design or "").strip().upper(), "unknown")


def load_scope(path: Optional[Path] = None) -> Dict[str, str]:
    p = Path(path or SCOPE_FILE)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"topic": str(data.get("topic") or "").strip(), "focal_dv": str(data.get("focal_dv") or "").strip()}


def save_scope(topic: str, focal_dv: str, path: Optional[Path] = None) -> None:
    p = Path(path or SCOPE_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"topic": (topic or "").strip(), "focal_dv": (focal_dv or "").strip()},
                            ensure_ascii=False, indent=2), encoding="utf-8")


def scope_words(scope: Optional[Dict[str, str]] = None, max_words: int = 4) -> str:
    """A few words of the topic to narrow an OpenAlex search ('' without a topic)."""
    scope = scope if scope is not None else load_scope()
    words = [w for w in (scope.get("topic") or "").replace(",", " ").split() if len(w) > 2]
    return " ".join(words[:max_words])


def scope_line(scope: Optional[Dict[str, str]] = None) -> str:
    """One English line for an LLM prompt, or '' when no scope is set."""
    scope = scope if scope is not None else load_scope()
    parts = []
    if scope.get("topic"):
        parts.append(f"review topic: {scope['topic']}")
    if scope.get("focal_dv"):
        parts.append(f"focal outcome: {scope['focal_dv']}")
    return ("Scope of the literature review - " + "; ".join(parts)) if parts else ""
