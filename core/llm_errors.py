"""Plain classification of LLM failures into four causes the user can act on (UX-3, item 10). No UI text.

    rate_limit_minute      429 per minute (RPM) or 503 / overloaded: wait a little and try again
    quota_daily_or_credit  429 per day (RPD), quota used up, or 402 / no credit: wait for tomorrow or add a key
    auth_invalid           401 / 403 / wrong or revoked key: check the key in Settings
    network_error          timeout / connection problem: check the internet and try again
    other                  anything else (an answer that did not fit the schema, ...); never shown as one of the four

The UI turns a code into a sentence (keys llm_err_<code>); core code only passes the code around.
"""

from __future__ import annotations

import re
from typing import Optional

RATE_LIMIT_MINUTE = "rate_limit_minute"
QUOTA_DAILY_OR_CREDIT = "quota_daily_or_credit"
AUTH_INVALID = "auth_invalid"
NETWORK_ERROR = "network_error"
OTHER = "other"
CODES = (RATE_LIMIT_MINUTE, QUOTA_DAILY_OR_CREDIT, AUTH_INVALID, NETWORK_ERROR)   # the four the UI explains
# when several providers failed for different reasons, the most actionable one is reported first
PRIORITY = (AUTH_INVALID, QUOTA_DAILY_OR_CREDIT, RATE_LIMIT_MINUTE, NETWORK_ERROR, OTHER)

_AUTH = re.compile(r"\b(401|403)\b|unauthori[sz]ed|unauthenticated|permission[_ ]denied|invalid[_ ]api[_ ]key|"
                   r"api key not valid|incorrect api key|invalid x-api-key|authentication[_ ]error|forbidden", re.I)
_DAILY = re.compile(r"\b402\b|per[_ ]?day|requestsperday|daily|payment required|insufficient[_ ](credit|fund|quota)|"
                    r"out of credit|no credit|credit balance|add more credits", re.I)
_MINUTE = re.compile(r"\b(429|503)\b|per[_ ]?minute|requestsperminute|\brpm\b|rate[_ ]?limit|too many requests|"
                     r"overloaded|unavailable|high demand|try again later|resource[_ ]exhausted", re.I)
_QUOTA = re.compile(r"quota|exhausted", re.I)
_NETWORK = re.compile(r"timed? ?out|timeout|connection|connect(ion)? (error|reset|refused|aborted)|network|dns|"
                      r"name or service|ssl|max retries|getaddrinfo|remote end closed|winerror", re.I)


def classify_text(text: str, status: Optional[int] = None) -> str:
    """Code of an error message (and the HTTP status when known)."""
    msg = str(text or "")
    if status in (401, 403):
        return AUTH_INVALID
    if status == 402:
        return QUOTA_DAILY_OR_CREDIT
    if _AUTH.search(msg):
        return AUTH_INVALID
    # Google names the quota in the 429 text (GenerateRequestsPerDay... / ...PerMinute...): read it before "quota"
    if _DAILY.search(msg):
        return QUOTA_DAILY_OR_CREDIT
    if status in (429, 503) or _MINUTE.search(msg):
        return RATE_LIMIT_MINUTE
    if _QUOTA.search(msg):
        return QUOTA_DAILY_OR_CREDIT
    if _NETWORK.search(msg):
        return NETWORK_ERROR
    return OTHER


def classify_error(err) -> str:
    """Code of an exception (or message). An exception that already carries a `.code` keeps it."""
    code = getattr(err, "code", None)
    if isinstance(code, str) and code in PRIORITY:
        return code
    status = None
    for attr in ("status_code", "code", "status"):
        val = getattr(err, attr, None)
        if isinstance(val, int):
            status = val
            break
    resp = getattr(err, "response", None)
    if status is None and resp is not None and isinstance(getattr(resp, "status_code", None), int):
        status = resp.status_code
    try:
        import requests
        if isinstance(err, (requests.Timeout, requests.ConnectionError)) and status is None:
            return NETWORK_ERROR
    except ImportError:  # pragma: no cover
        pass
    if isinstance(err, (TimeoutError, ConnectionError)) and status is None:
        return NETWORK_ERROR
    return classify_text(str(err), status)


def most_actionable(codes) -> str:
    codes = set(codes or ())
    for c in PRIORITY:
        if c in codes:
            return c
    return OTHER
