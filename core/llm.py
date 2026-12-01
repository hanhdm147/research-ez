"""One short JSON question to an AI: OpenRouter free models first, then Gemini.

Used by tasks smaller than the paper extraction (e.g. variable normalization). Same providers,
same keys and same model choice (sidebar) as the extraction, but no streaming: the answer is
short. The answer must fit a Pydantic schema; a bad answer counts as a failed attempt.

OpenRouter facts (see core/extract_openrouter.py): POST /chat/completions, "models" = fallback
list (only ':free' IDs are sent, so nothing is ever charged), some models refuse
response_format -> asked again without it. Gemini: generate_content with response_schema.
"""

import json
import os
import time
from typing import Callable, List, Optional, Tuple, Type

import requests
from pydantic import BaseModel, ValidationError

from core.extract_openrouter import _strip_fences, free_only
from core.openrouter_models import OPENROUTER_API

StatusFn = Callable[[str, dict], None]
TIMEOUT_S = (20, 180)
MAX_ATTEMPTS = 2
RETRYABLE = {429, 500, 502, 503, 504}


class LLMUnavailable(Exception):
    """No provider gave a usable answer. The message lists what was tried."""


def _no_status(code: str, params: dict) -> None:
    pass


# The two functions below are the only places that reach the network: tests replace them.
def _post(url: str, body: dict, api_key: str) -> requests.Response:
    return requests.post(url, json=body, timeout=TIMEOUT_S,
                         headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                  "X-Title": "Research EZ"})


def _gemini_generate(api_key: str, model: str, prompt: str, schema: Type[BaseModel]) -> str:
    from google.genai import types

    from core.gemini_client import make_client
    client = make_client(api_key, 180000)  # keep the client in a variable while the call runs
    resp = client.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json",
                                           response_schema=schema, temperature=0.0))
    return resp.text or ""


def _parse(text: str, schema: Type[BaseModel]) -> BaseModel:
    return schema.model_validate_json(_strip_fences(text))


def _ask_openrouter(prompt: str, schema: Type[BaseModel], models: List[str],
                    on_status: StatusFn) -> Tuple[BaseModel, str]:
    api_key = os.getenv("OPENROUTER_API_KEY")
    models = free_only(models)
    if not api_key or not models:
        raise LLMUnavailable("OpenRouter: no key or no ':free' model")
    body = {"model": models[0], "models": models, "temperature": 0.0, "stream": False,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
                         {"role": "user", "content": prompt}]}
    last, attempt = "", 0
    while attempt < MAX_ATTEMPTS:
        attempt += 1
        on_status("llm_try", {"provider": "OpenRouter", "model": ", ".join(models), "attempt": attempt})
        try:
            r = _post(f"{OPENROUTER_API}/chat/completions", body, api_key)
        except requests.RequestException as e:
            raise LLMUnavailable(f"OpenRouter network error: {str(e)[:150]}") from e
        if r.status_code != 200:
            if r.status_code == 400 and "response_format" in r.text and "response_format" in body:
                body.pop("response_format")  # model without JSON mode: ask again (not counted)
                attempt -= 1
                continue
            last = f"OpenRouter HTTP {r.status_code}: {r.text[:150]}"
            if r.status_code in RETRYABLE and attempt < MAX_ATTEMPTS:
                wait = float(r.headers.get("retry-after") or 10 * attempt)
                if wait > 60:
                    break
                time.sleep(wait)
                continue
            break
        try:
            data = r.json()
            if data.get("error"):
                raise ValueError(str(data["error"])[:150])
            content = data["choices"][0]["message"]["content"] or ""
            return _parse(content, schema), data.get("model", models[0])
        except (ValueError, KeyError, IndexError, TypeError, ValidationError, json.JSONDecodeError) as e:
            last = f"OpenRouter unusable answer: {str(e)[:150]}"
            continue
    raise LLMUnavailable(last or "OpenRouter: unknown error")


def _ask_gemini(prompt: str, schema: Type[BaseModel], models: List[str],
                on_status: StatusFn) -> Tuple[BaseModel, str]:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    models = [m for i, m in enumerate(models or []) if m and m not in (models or [])[:i]]
    if not api_key or not models:
        raise LLMUnavailable("Gemini: no key or no model")
    last = ""
    for model in models:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            on_status("llm_try", {"provider": "Gemini", "model": model, "attempt": attempt})
            try:
                return _parse(_gemini_generate(api_key, model, prompt, schema), schema), model
            except (ValidationError, ValueError, json.JSONDecodeError) as e:
                last = f"Gemini {model}: unusable answer ({str(e)[:120]})"
                break  # same model, same prompt: try the next model
            except Exception as e:  # noqa: BLE001 - API errors (quota, overload, wrong name)
                code = getattr(e, "code", None)
                last = f"Gemini {model}: {code or type(e).__name__} {str(e)[:120]}"
                per_day = "PerDay" in str(e) or "per day" in str(e).lower()
                if code in RETRYABLE and not per_day and attempt < MAX_ATTEMPTS:
                    time.sleep(5 * attempt)
                    continue
                break
    raise LLMUnavailable(last or "Gemini: unknown error")


def ask_json(prompt: str, schema: Type[BaseModel], openrouter_models: Optional[List[str]] = None,
             gemini_models: Optional[List[str]] = None,
             on_status: StatusFn = _no_status) -> Tuple[BaseModel, str, str]:
    """Ask one question, get an answer that fits `schema`.
    Returns (parsed answer, provider, model). Raises LLMUnavailable if every provider failed."""
    problems = []
    for provider, fn, models in (("OpenRouter", _ask_openrouter, openrouter_models),
                                 ("Gemini", _ask_gemini, gemini_models)):
        try:
            answer, model = fn(prompt, schema, models or [], on_status)
            return answer, provider, model
        except LLMUnavailable as e:
            problems.append(str(e))
            on_status("llm_switch", {"provider": provider, "err": str(e)[:150]})
    raise LLMUnavailable(" | ".join(problems))
