# core/queue_errors.py
"""Classify one OpenRouter answer into the reaction groups of the background queue.

Signals used, in order (documented ones first, see config/queue_limits.yaml header):
- HTTP status.
- For 429: the X-RateLimit-Limit header, which OpenRouter sends only on its OWN 429s for
  free-model limits. Its value tells which limit was hit (equal to the per-minute limit ->
  per minute; equal to a daily limit -> per day). A reset time far in the future also means
  per day. A 429 without X-RateLimit-* headers, or with error.metadata.provider_name, comes
  from the upstream provider (shared pool of one model).
- Optional undocumented hints from the config (message markers, origin header).
- For 403: moderation metadata (reasons / flagged_input) means the content was flagged.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

# reaction groups ------------------------------------------------------------------
OK = "OK"
RPM_429 = "CLIENT_RPM_429"                       # group 1
DAILY_429 = "CLIENT_DAILY_QUOTA_429"             # group 2
UPSTREAM_429 = "UPSTREAM_PROVIDER_429"           # group 3
AUTH_401 = "INVALID_API_KEY_401"                 # group 4
BILLING_402 = "ACCOUNT_NEGATIVE_BALANCE_402"     # group 4
IN_FLIGHT_402 = "IN_FLIGHT_BUDGET_402"           # documented 402 with Retry-After: wait, no pause
MODEL_GONE = "MODEL_BLOCKED_OR_NOT_FOUND"        # group 5 (403 / 404)
MODERATION = "MODERATION_FLAGGED"                # 403 with moderation metadata: content problem
TRANSIENT = "TRANSIENT_5XX_OR_NETWORK"           # group 6
JSON_ERROR = "JSON_PARSE_FAILURE"                # group 6
CONTEXT_LIMIT = "CONTEXT_LIMIT_EXCEEDED_AFTER_SPLIT"
BAD_REQUEST = "BAD_REQUEST_400"


@dataclass
class ModelResponse:
    """What a model caller returns; status 0 means a network error / timeout."""
    status: int
    headers: Dict[str, str] = field(default_factory=dict)
    body: Any = None            # parsed JSON (dict) or raw text
    text: str = ""              # model output text when status == 200
    served_model: str = ""

    def header(self, name: str) -> Optional[str]:
        low = name.lower()
        for k, v in (self.headers or {}).items():
            if k.lower() == low:
                return v
        return None

    @property
    def error(self) -> Dict[str, Any]:
        if isinstance(self.body, dict) and isinstance(self.body.get("error"), dict):
            return self.body["error"]
        return {}


@dataclass
class Classified:
    group: str
    reset_at: Optional[float] = None     # epoch seconds (X-RateLimit-Reset / Retry-After)
    detail: str = ""


def _reset_at(resp: ModelResponse, now: float) -> Optional[float]:
    raw = resp.header("X-RateLimit-Reset")
    if raw:
        try:
            v = float(raw)
            return v / 1000.0 if v > 1e11 else v   # docs: milliseconds since the Unix epoch
        except ValueError:
            pass
    ra = resp.header("Retry-After")
    if ra:
        try:
            return now + float(ra)
        except ValueError:
            pass
    return None


def _has(markers, *texts) -> bool:
    blob = " ".join(t for t in texts if t).lower()
    return any(m.lower() in blob for m in markers or [])


def valid_json_output(text: str) -> bool:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    try:
        return isinstance(json.loads(t), (dict, list))
    except (json.JSONDecodeError, TypeError):
        return False


def classify(resp: ModelResponse, now: float, rpm_limit: int, daily_limits=(50, 1000),
             hints: Optional[Dict[str, Any]] = None) -> Classified:
    hints = hints or {}
    s = resp.status
    err = resp.error
    msg = str(err.get("message", "")) if err else (resp.body if isinstance(resp.body, str) else "")
    meta = err.get("metadata") or {} if err else {}
    if s == 200:
        return Classified(OK) if valid_json_output(resp.text) else Classified(JSON_ERROR, detail="invalid JSON")
    if s == 0 or s == 408 or s >= 500:
        return Classified(TRANSIENT, detail=f"HTTP {s}" if s else "network/timeout")
    if s == 401:
        return Classified(AUTH_401, detail=msg[:200])
    if s == 402:
        if str(meta.get("limit_source", "")).endswith("in_flight_budget") or meta.get("reason") == "in_flight_budget_exhausted":
            return Classified(IN_FLIGHT_402, reset_at=_reset_at(resp, now), detail=msg[:200])
        return Classified(BILLING_402, detail=msg[:200])
    if s == 403 and (meta.get("reasons") or meta.get("flagged_input")):
        return Classified(MODERATION, detail=msg[:200])
    if s in (403, 404):
        return Classified(MODEL_GONE, detail=f"HTTP {s}: {msg[:180]}")
    if s == 400:
        if "context" in msg.lower() and ("length" in msg.lower() or "window" in msg.lower() or "token" in msg.lower()):
            return Classified(CONTEXT_LIMIT, detail=msg[:200])
        return Classified(BAD_REQUEST, detail=msg[:200])
    if s == 429:
        reset = _reset_at(resp, now)
        limit_raw = resp.header("X-RateLimit-Limit")
        origin = (resp.header(hints.get("origin_header", "x-openrouter-error-origin")) or "").lower()
        try:
            limit = int(float(limit_raw)) if limit_raw else None
        except ValueError:
            limit = None
        if limit is not None or origin == "client":
            if limit == rpm_limit or _has(hints.get("per_minute_markers"), msg):
                return Classified(RPM_429, reset_at=reset, detail=msg[:200])
            if limit in daily_limits or _has(hints.get("per_day_markers"), msg):
                return Classified(DAILY_429, reset_at=reset, detail=msg[:200])
            if reset is not None and reset - now > 600:   # resets in > 10 min: daily window
                return Classified(DAILY_429, reset_at=reset, detail=msg[:200])
            return Classified(RPM_429, reset_at=reset, detail=msg[:200])
        if _has(hints.get("per_day_markers"), msg) and not meta.get("provider_name"):
            return Classified(DAILY_429, reset_at=reset, detail=msg[:200])
        return Classified(UPSTREAM_429, reset_at=reset,
                          detail=f"{meta.get('provider_name', 'provider')}: {msg[:160]}")
    return Classified(BAD_REQUEST, detail=f"HTTP {s}: {msg[:180]}")
