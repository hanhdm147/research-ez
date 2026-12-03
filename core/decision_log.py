"""Decision log export (FB-40, ASReview-style): every human decision of the library in one table,
for the methods section or an audit. No UI text.

Rows (kind):
  relationship  approved / not approved, with the quote check and the review flags (core/flags.py)
  variable      construct and status (suggested / confirmed) of each raw variable
  support       FB-53 support-label changes (auto badge -> user badge, note, time)
  gap           approved / edited gaps with their status and time
"""

from __future__ import annotations

import csv
import io
import json
from typing import Dict, List

import core.db as db
from core.flags import row_flags

FIELDS = ("kind", "citekey", "item", "decision", "detail", "time")


def decision_rows() -> List[Dict]:
    out: List[Dict] = []
    for r in db.list_relationships():
        out.append({"kind": "relationship", "citekey": r["citekey"],
                    "item": f"#{r.get('row_no')} {r.get('iv')} -> {r.get('dv')} ({r.get('structural_role') or 'direct'})",
                    "decision": "approved" if r.get("approved") else "not_approved",
                    "detail": ";".join([r.get("verify_status") or ""] + row_flags(r)), "time": ""})
    for v in db.list_variables().values():
        out.append({"kind": "variable", "citekey": "", "item": v.get("raw_name") or v.get("var_key"),
                    "decision": v.get("status") or "", "detail": v.get("construct") or "",
                    "time": v.get("updated_at") or ""})
    try:
        from core.support import support_log
        for s in support_log():
            out.append({"kind": "support", "citekey": s["citekey"], "item": "support_label",
                        "decision": s["user_badge"] or "", "detail": f"auto={s['auto_badge']}; {s['note']}".strip(),
                        "time": s["created_at"]})
    except Exception:  # noqa: BLE001 - an older database without the log table
        pass
    for g in db.list_approved_gaps():
        out.append({"kind": "gap", "citekey": "", "item": g.get("title") or g.get("gap_id"),
                    "decision": g.get("status") or "", "detail": g.get("gap_id") or "", "time": g.get("created_at") or ""})
    return out


def to_csv(rows: List[Dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("'" + str(v) if str(v)[:1] in "=+-@" else v) for k, v in r.items()})  # no formulas
    return buf.getvalue().encode("utf-8-sig")


def to_json(rows: List[Dict]) -> bytes:
    return json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")
