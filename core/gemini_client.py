# core/gemini_client.py
"""One place that creates the Gemini client, for both kinds of Google API key.

There are two Google endpoints that accept an API key:
  - Gemini Developer API (keys from aistudio.google.com)
  - Vertex AI express mode (vertexai=True)
We do not guess from the key prefix any more. check_key() TRIES both, remembers
which one worked in GEMINI_USE_VERTEX (0 or 1), and make_client() uses it.
"""

import os
from typing import List, Optional, Tuple

from google import genai

# Models used only to TEST a Vertex key (Vertex does not let API keys list models).
VERTEX_TEST_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]


def use_vertex() -> bool:
    return os.getenv("GEMINI_USE_VERTEX", "0").strip() == "1"


def make_client(api_key: str, timeout_ms: int = 120000, vertex: Optional[bool] = None,
                *, attempts: Optional[int] = None) -> genai.Client:
    vertex = use_vertex() if vertex is None else vertex
    options = {"timeout": timeout_ms}
    if attempts is not None:
        options["retry_options"] = {"attempts": attempts}
    if vertex:
        return genai.Client(vertexai=True, api_key=api_key, http_options=options)
    return genai.Client(api_key=api_key, http_options=options)


def _short(e: Exception) -> str:
    return str(e)[:220]


def check_key(api_key: str) -> Tuple[bool, str]:
    """Try Developer API, then Vertex AI. On success, set GEMINI_USE_VERTEX in os.environ.

    Returns (ok, detail). detail names the endpoint that worked, or both errors.
    """
    problems: List[str] = []

    # 1) Gemini Developer API: listing models is free.
    try:
        client = make_client(api_key, 20000, vertex=False)  # keep a reference (see note below)
        next(iter(client.models.list()), None)
        os.environ["GEMINI_USE_VERTEX"] = "0"
        return True, "Gemini Developer API"
    except Exception as e:
        problems.append(f"Developer API → {_short(e)}")

    # 2) Vertex AI express: API keys cannot list models, so count tokens on a model.
    client = make_client(api_key, 20000, vertex=True)
    candidates = [m for m in [os.getenv("GEMINI_MODEL", "")] + VERTEX_TEST_MODELS if m]
    for model in dict.fromkeys(candidates):
        try:
            client.models.count_tokens(model=model, contents="ping")
            os.environ["GEMINI_USE_VERTEX"] = "1"
            return True, f"Vertex AI (tested with {model})"
        except Exception as e:
            last = _short(e)
    problems.append(f"Vertex AI → {last}")
    return False, "\n\n".join(problems)

# Note: the client must stay in a variable while the request runs.
# `make_client(...).models.list()` on one line lets Python close the client too early.


def is_daily_quota(error: Exception) -> bool:
    """True when a 429 error means "requests per DAY used up" (free tier).
    Retrying the same model is useless then; the caller should move on at once.
    Google names the quota e.g. 'GenerateRequestsPerDayPerProjectPerModel-FreeTier'."""
    msg = str(error)
    return "PerDay" in msg or "per day" in msg.lower()


def short_name(name: str) -> str:
    """'models/gemini-x' or 'publishers/google/models/gemini-x' -> 'gemini-x'."""
    return name.split("/")[-1]
