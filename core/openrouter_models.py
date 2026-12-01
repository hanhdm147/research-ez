# core/openrouter_models.py
"""OpenRouter: key check, free-quota counter and the list of free long-context models.

API facts used (OpenRouter docs):
- GET https://openrouter.ai/api/v1/key  -> info on the key; 'free_model_daily_requests'
  (used / limit / remaining) is reported there for free-model limits.
- GET https://openrouter.ai/api/v1/models -> {"data": [{"id", "context_length", "pricing", ...}]}
Only model IDs ending in ':free' are kept, so the app can never be charged.
"""

from typing import Dict, List, Optional, Tuple

import requests

OPENROUTER_API = "https://openrouter.ai/api/v1"
MIN_CONTEXT = 100_000  # a whole paper is about 20-40k tokens; keep a safe margin


def _headers(api_key: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"}


def _key_info(api_key: str) -> dict:
    r = requests.get(f"{OPENROUTER_API}/key", headers=_headers(api_key), timeout=15)
    r.raise_for_status()
    body = r.json()
    return body.get("data", body) if isinstance(body, dict) else {}


def check_openrouter_key(api_key: str) -> Tuple[bool, str]:
    """Returns (ok, detail). Uses GET /key, which costs nothing."""
    try:
        _key_info(api_key)
        return True, "OpenRouter API"
    except requests.HTTPError as e:
        return False, f"HTTP {e.response.status_code}: {e.response.text[:200]}"
    except (requests.RequestException, ValueError) as e:
        return False, str(e)[:200]


def free_quota(api_key: str) -> Optional[Dict[str, int]]:
    """{'used', 'limit', 'remaining'} for today's free-model requests, or None if unknown."""
    try:
        q = _key_info(api_key).get("free_model_daily_requests")
        return q if isinstance(q, dict) and "remaining" in q else None
    except (requests.RequestException, ValueError):
        return None


def list_free_models(api_key: str) -> List[str]:
    """IDs of ':free' text models with a long enough context, sorted by name."""
    r = requests.get(f"{OPENROUTER_API}/models", headers=_headers(api_key), timeout=20)
    r.raise_for_status()
    body = r.json()
    items = body.get("data", []) if isinstance(body, dict) else body
    ids = []
    for m in items:
        mid = m.get("id", "")
        try:
            ctx = int(m.get("context_length") or 0)
        except (TypeError, ValueError):
            ctx = 0
        if mid.endswith(":free") and ctx >= MIN_CONTEXT:
            ids.append(mid)
    return sorted(set(ids))
