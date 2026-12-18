"""Background worker of the AI normalization jobs, shared by ui/classic_tools.py and the Normalize screen.

kind "norm": construct + polarity for variables (core.normalize.suggest_constructs);
kind "fam": families (and synonym hints) for constructs (core.normalize.suggest_families).
It runs in a thread, must NOT call st.*, and talks through a queue:
  ("batch", lot, lots), ("event", code, params), ("result", {...}) or ("error", exception).
It saves the suggestions itself, so they are kept even if the page is reloaded while it runs.
"""

import math

from core.db import save_construct_families, save_variables
import core.normalize as nm  # looked up at call time (tests replace nm.suggest_constructs)
from core.normalize import BATCH_SIZE, FAMILY_BATCH


def run_norm_worker(q, kind, items, dictionary, openrouter_choice, gemini_choice):
    """Background thread for 'norm' (constructs for variables) or 'fam' (families for constructs).
    It must NOT call st.*; it saves the suggestions itself, so they are kept even if the page
    is reloaded while it runs."""
    size = BATCH_SIZE if kind == "norm" else FAMILY_BATCH

    def status(code, params):
        if code in ("norm_batch", "fam_batch"):
            lots = max(1, math.ceil(params["total"] / size))
            lot = params["done"] // size + 1
            q.put(("batch", lot, lots))
            q.put(("event", code, {"lot": lot, "lots": lots, "n": min(size, params["total"] - params["done"])}))
        else:
            q.put(("event", code, params))
    try:
        if kind == "norm":
            rows, used = nm.suggest_constructs(items, dictionary, openrouter_models=openrouter_choice,
                                            gemini_models=gemini_choice, on_status=status)
            q.put(("event", "norm_saving", {}))
            save_variables(rows)
            result = {"n": len(rows), "total": len(items), "used": ", ".join(dict.fromkeys(used))}
        else:
            rows, used = nm.suggest_families(items, dictionary, openrouter_models=openrouter_choice,
                                          gemini_models=gemini_choice, on_status=status)
            q.put(("event", "norm_saving", {}))
            save_construct_families(rows)
            result = {"n": len(rows), "total": len(items), "used": ", ".join(dict.fromkeys(used)),
                      "merges": sum(1 for r in rows if r.get("merge_into"))}
    except Exception as e:  # noqa: BLE001 - shown to the user
        q.put(("error", e))
        return
    q.put(("result", result))
