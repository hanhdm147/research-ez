"""One short JSON question to an AI. A main key, an optional backup key, several providers (UX-3, item 10).

Providers and how they are reached (no heavy library: `requests` + google-genai, both already installed):
  Gemini        google-genai (Developer API or Vertex express, see core/gemini_client.py)
  OpenRouter    OpenAI-compatible HTTP, ':free' models only (nothing is ever charged)
  OpenAI, Groq, Custom URL   ONE shared OpenAI-compatible adapter (POST {base}/chat/completions)
  Anthropic     a thin adapter for POST https://api.anthropic.com/v1/messages (x-api-key, anthropic-version)
Every answer goes through the same Pydantic validation (a bad answer counts as a failed attempt).

Order: the main provider (Settings), every model of it in turn, THEN the backup key. With only one Gemini key
the app works on its own: the OpenRouter step is simply skipped. `task` picks the speed tier:
  "fast"      translation / one-line Motivation: light models (Flash-Lite, thinking off), short timeouts, no waiting
              between attempts (a failure moves on at once)
  "standard"  intake, PDF reading and the rest: the Flash tier, as before.
Model names are never typed by the user: they are read from the provider's live model list (cached) by family
(Flash-Lite / Flash, Haiku / Sonnet, mini ...). The names in the *_FALLBACK tables are used only when the list
cannot be read. The standard task honors the models set in .env.

Failures carry a code (core/llm_errors.py): rate_limit_minute, quota_daily_or_credit, auth_invalid, network_error.

OpenRouter facts (see core/extract_openrouter.py): POST /chat/completions, "models" = fallback list (only ':free'
IDs are sent), some models refuse response_format -> asked again without it. Gemini: generate_content with
response_schema. Anthropic: the Messages API has no JSON mode, so the system prompt asks for raw JSON.
"""

import hashlib
import json
import os
import re
import time
from typing import Callable, Dict, List, Optional, Tuple, Type

import requests
from pydantic import BaseModel, ValidationError

from core import llm_errors
from core.extract_openrouter import _strip_fences, free_only
from core.openrouter_models import OPENROUTER_API

StatusFn = Callable[[str, dict], None]
TIMEOUT_S = (20, 180)
FAST_TIMEOUT_S = (10, 30)
MAX_ATTEMPTS = 2
RETRYABLE = {429, 500, 502, 503, 504}
ANTHROPIC_API = "https://api.anthropic.com/v1"
ANTHROPIC_VERSION = "2023-06-01"
BASE_URLS = {"openai": "https://api.openai.com/v1", "groq": "https://api.groq.com/openai/v1",
             "openrouter": OPENROUTER_API}
LABELS = {"gemini": "Gemini", "openrouter": "OpenRouter", "openai": "OpenAI", "anthropic": "Anthropic",
          "groq": "Groq", "custom": "Custom"}
MAIN_PROVIDERS = ("gemini", "openrouter")
BACKUP_PROVIDERS = ("openai", "anthropic", "groq", "gemini", "openrouter", "custom")
# Fallback names, used only when the provider's live model list cannot be read (Handoff section 4 and a web check
# of 05/12/2026). They are tried in this order when discovery is unavailable.
GEMINI_FALLBACK = {"fast": ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
                   "standard": ["gemini-3.8-flash", "gemini-3.5-flash-lite"]}
OPENAI_FALLBACK = {"fast": ["gpt-4.1-mini", "gpt-4o-mini"], "standard": ["gpt-4.1", "gpt-4o"]}
GROQ_FALLBACK = {"fast": ["llama-3.1-8b-instant", "llama-3.3-70b-versatile"],
                 "standard": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]}
ANTHROPIC_FALLBACK = {"fast": ["claude-haiku-5-5"], "standard": ["claude-sonnet-5-5", "claude-haiku-5-5"]}
MODEL_LIST_TTL_S = 6 * 3600


class LLMUnavailable(Exception):
    """No provider gave a usable answer. The message lists what was tried; `code` is the most actionable cause
    (rate_limit_minute / quota_daily_or_credit / auth_invalid / network_error / other)."""

    def __init__(self, message: str = "", code: str = llm_errors.OTHER):
        super().__init__(message)
        self.code = code


class NotConfigured(LLMUnavailable):
    """This provider has no key / no model: it is skipped, never reported as a failure."""


def _no_status(code: str, params: dict) -> None:
    pass


# The functions below are the only places that reach the network: tests replace them.
def _post(url: str, body: dict, api_key: str, timeout=None) -> requests.Response:
    return requests.post(url, json=body, timeout=timeout or TIMEOUT_S,
                         headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                  "X-Title": "Research EZ"})


def _post_json(url: str, body: dict, headers: dict, timeout=None) -> requests.Response:
    """Shared POST of the OpenAI-compatible and Anthropic adapters."""
    return requests.post(url, json=body, headers=headers, timeout=timeout or TIMEOUT_S)


def _get_json(url: str, headers: dict, timeout: int = 15) -> requests.Response:
    return requests.get(url, headers=headers, timeout=timeout)


def _gemini_generate(api_key: str, model: str, prompt: str, schema: Type[BaseModel], fast: bool = False,
                     timeout: float | None = None) -> str:
    from google.genai import types

    from core.gemini_client import make_client
    client = (make_client(api_key, int(timeout * 1000), attempts=1) if timeout is not None
              else make_client(api_key, 30000 if fast else 180000))  # keep the client in a variable while the call runs
    kwargs = dict(response_mime_type="application/json", response_schema=schema, temperature=0.0)
    if fast:
        kwargs["thinking_config"] = _thinking_off(model)
    resp = client.models.generate_content(model=model, contents=prompt,
                                          config=types.GenerateContentConfig(**kwargs))
    return resp.text or ""


def _thinking_off(model: str):
    """Choose the lowest thinking setting supported by the Gemini model."""
    from google.genai import types
    version = re.search(r"gemini-(\d+)(?:\.(\d+))?", model or "")
    if version:
        major, minor = (int(value or 0) for value in version.groups())
        if major >= 3:
            level = types.ThinkingLevel.LOW
            if major == 3 and minor <= 6 and "flash" in model:
                level = types.ThinkingLevel.MINIMAL
            return types.ThinkingConfig(thinking_level=level)
    return types.ThinkingConfig(thinking_budget=128 if "2.5-pro" in model else 0)


def _get_models() -> list:
    """The public OpenRouter model list (no key needed). Replaced in tests."""
    r = requests.get(f"{OPENROUTER_API}/models", timeout=20)
    r.raise_for_status()
    return r.json().get("data") or []


_CAPS: dict = {"t": 0.0, "by_id": {}}
CAPS_TTL_S = 6 * 3600


def model_caps(model_id: str) -> dict:
    """{supported_parameters, reasoning} of one OpenRouter model from the live list (cached 6 h).
    Empty when the list cannot be read: the caller then uses the plain JSON mode."""
    if time.time() - _CAPS["t"] > CAPS_TTL_S:
        try:
            _CAPS["by_id"] = {m.get("id"): m for m in _get_models() if m.get("id")}
            _CAPS["t"] = time.time()
        except (requests.RequestException, ValueError):
            # Avoid querying the same unavailable catalog once per fallback model.
            _CAPS["t"] = time.time() - CAPS_TTL_S + 60
    return _CAPS["by_id"].get(model_id) or {}


def strict_schema(schema: Type[BaseModel]) -> dict:
    """The Pydantic JSON schema in the shape strict structured outputs ask for: $refs inlined, every
    property required, no extra properties, no defaults or titles."""
    raw = schema.model_json_schema()
    defs = raw.pop("$defs", {})

    def fix(node):
        if isinstance(node, list):
            return [fix(x) for x in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return fix(dict(defs[node["$ref"].split("/")[-1]]))
        out = {k: fix(v) for k, v in node.items() if k not in ("default", "title")}
        if out.get("type") == "object" and "properties" in out:
            out["required"] = list(out["properties"])
            out["additionalProperties"] = False
        return out
    return fix(raw)


def _reasoning_off(caps: dict) -> Optional[dict]:
    """The smallest reasoning setting the model accepts (OpenRouter docs: effort "none" disables reasoning;
    a model marked mandatory rejects it). None: send nothing."""
    info = caps.get("reasoning") or {}
    if not info or info.get("mandatory"):
        return None
    efforts = info.get("supported_efforts") or []
    for effort in ("none", "minimal", "low"):
        if effort in efforts:
            return {"effort": effort}
    return None


def is_slow_reasoner(caps: dict) -> bool:
    """A free model that always thinks (cannot be turned off): slow and often empty on long inputs."""
    info = caps.get("reasoning") or {}
    return bool(info.get("mandatory"))


def _caps_safe(model_id: str) -> dict:
    try:
        return model_caps(model_id)
    except Exception:  # noqa: BLE001 - capabilities are a speed hint, never a reason to fail
        return {}


def grounded_body(model: str, prompt: str, schema: Type[BaseModel], max_tokens: int) -> dict:
    """One request for one pinned model: strict JSON schema when the model supports it (then
    provider.require_parameters, so the request only goes to an endpoint that honours it), else JSON
    mode; temperature 0; reasoning off when the model allows it."""
    caps = model_caps(model)
    params = set(caps.get("supported_parameters") or [])
    body = {"model": model, "temperature": 0.0, "stream": False, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
                         {"role": "user", "content": prompt}]}
    if "structured_outputs" in params:
        body["response_format"] = {"type": "json_schema",
                                   "json_schema": {"name": schema.__name__, "strict": True,
                                                   "schema": strict_schema(schema)}}
        body["provider"] = {"require_parameters": True}
    elif not params or "response_format" in params:
        body["response_format"] = {"type": "json_object"}
    off = _reasoning_off(caps)
    if off:
        body["reasoning"] = off
    return body


def _retry_wait(r, attempt: int, base: int) -> float:
    try:
        return float(r.headers.get("retry-after") or base * attempt)
    except (TypeError, ValueError):
        return float(base * attempt)


def _ask_openrouter_grounded(prompt: str, schema: Type[BaseModel], models: List[str], on_status: StatusFn,
                             max_tokens: int, api_key: Optional[str] = None) -> Tuple[BaseModel, str]:
    """Pinned models one after the other (each with its own capabilities), 1 retry on an unusable answer.
    Models that cannot turn their reasoning off go last."""
    api_key = api_key or os.getenv("OPENROUTER_API_KEY")
    models = free_only(models)
    if not api_key or not models:
        raise NotConfigured("OpenRouter: no key or no ':free' model")
    models = sorted(models, key=lambda m: is_slow_reasoner(model_caps(m)))   # stable: user order otherwise
    last, last_code = "", llm_errors.OTHER
    for model in models:
        body = grounded_body(model, prompt, schema, max_tokens)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            on_status("llm_try", {"provider": "OpenRouter", "model": model, "attempt": attempt})
            try:
                r = _post(f"{OPENROUTER_API}/chat/completions", body, api_key)
            except requests.RequestException as e:
                last, last_code = f"OpenRouter network error: {str(e)[:150]}", llm_errors.NETWORK_ERROR
                break
            if r.status_code != 200:
                last = f"OpenRouter {model} HTTP {r.status_code}: {r.text[:150]}"
                last_code = llm_errors.classify_text(r.text, r.status_code)
                if r.status_code == 400 and body.get("response_format", {}).get("type") == "json_schema":
                    body["response_format"] = {"type": "json_object"}   # schema refused: plain JSON mode
                    body.pop("provider", None)
                    continue
                if r.status_code in RETRYABLE and attempt < MAX_ATTEMPTS:
                    wait = _retry_wait(r, attempt, 5)
                    if wait <= 30:
                        time.sleep(wait)
                        continue
                break
            try:
                data = r.json()
                if data.get("error"):
                    raise ValueError(str(data["error"])[:150])
                content = data["choices"][0]["message"]["content"] or ""
                if not content.strip():
                    raise ValueError("empty answer (the model may have spent its tokens thinking)")
                return _parse(content, schema), data.get("model", model)
            except (ValueError, KeyError, IndexError, TypeError, ValidationError, json.JSONDecodeError) as e:
                last, last_code = f"OpenRouter {model} unusable answer: {str(e)[:150]}", llm_errors.OTHER
                continue   # 1 retry on the same model, then the next model
    raise LLMUnavailable(last or "OpenRouter: unknown error", last_code)


def _parse(text: str, schema: Type[BaseModel]) -> BaseModel:
    return schema.model_validate_json(_strip_fences(text))


def _ask_openrouter(prompt: str, schema: Type[BaseModel], models: List[str], on_status: StatusFn,
                    api_key: Optional[str] = None, fast: bool = False, timeout: float | None = None) -> Tuple[BaseModel, str]:
    api_key = api_key or os.getenv("OPENROUTER_API_KEY")
    models = free_only(models)
    if not api_key or not models:
        raise NotConfigured("OpenRouter: no key or no ':free' model")
    if fast and timeout is None:   # models that always think go last; reasoning off where the first model allows it
        models = sorted(models, key=lambda m: is_slow_reasoner(_caps_safe(m)))
    body = {"model": models[0], "models": models, "temperature": 0.0, "stream": False,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
                         {"role": "user", "content": prompt}]}
    if fast and timeout is not None:
        body["reasoning"] = {"effort": "none"}
    elif fast:
        off = _reasoning_off(_caps_safe(models[0]))
        if off:
            body["reasoning"] = off
    last, last_code, attempt = "", llm_errors.OTHER, 0
    attempts = MAX_ATTEMPTS if timeout is None else 1
    while attempt < attempts:
        attempt += 1
        on_status("llm_try", {"provider": "OpenRouter", "model": ", ".join(models), "attempt": attempt})
        try:
            r = _post(f"{OPENROUTER_API}/chat/completions", body, api_key, timeout=timeout or FAST_TIMEOUT_S) if fast or timeout \
                else _post(f"{OPENROUTER_API}/chat/completions", body, api_key)
        except requests.RequestException as e:
            raise LLMUnavailable(f"OpenRouter network error: {str(e)[:150]}", llm_errors.NETWORK_ERROR) from e
        if r.status_code != 200:
            if timeout is None and r.status_code == 400 and "response_format" in r.text and "response_format" in body:
                body.pop("response_format")  # model without JSON mode: ask again (not counted)
                attempt -= 1
                continue
            last = f"OpenRouter HTTP {r.status_code}: {r.text[:150]}"
            last_code = llm_errors.classify_text(r.text, r.status_code)
            if r.status_code in RETRYABLE and attempt < attempts and not fast:
                wait = _retry_wait(r, attempt, 10)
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
            last, last_code = f"OpenRouter unusable answer: {str(e)[:150]}", llm_errors.OTHER
            continue
    raise LLMUnavailable(last or "OpenRouter: unknown error", last_code)


def _ask_gemini(prompt: str, schema: Type[BaseModel], models: List[str], on_status: StatusFn,
                api_key: Optional[str] = None, fast: bool = False, timeout: float | None = None) -> Tuple[BaseModel, str]:
    """Models of one key in turn. A 429 per day or any failure moves to the next model at once; a 429 per minute
    waits a few seconds once (not for fast tasks). A model that refuses the thinking setting is asked again without."""
    api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    models = [m for i, m in enumerate(models or []) if m and m not in (models or [])[:i]]
    if not api_key or not models:
        raise NotConfigured("Gemini: no key or no model")
    last, last_code = "", llm_errors.OTHER
    attempts = MAX_ATTEMPTS if timeout is None else 1
    for model in models:
        use_fast = fast
        for attempt in range(1, attempts + 1):
            on_status("llm_try", {"provider": "Gemini", "model": model, "attempt": attempt})
            try:
                if timeout is not None:
                    text = _gemini_generate(api_key, model, prompt, schema, fast=fast, timeout=timeout)
                    return _parse(text, schema), model
                text = _gemini_generate(api_key, model, prompt, schema, fast=True) if use_fast \
                    else _gemini_generate(api_key, model, prompt, schema)
                return _parse(text, schema), model
            except (ValidationError, ValueError, json.JSONDecodeError) as e:
                last, last_code = f"Gemini {model}: unusable answer ({str(e)[:120]})", llm_errors.OTHER
                break  # same model, same prompt: try the next model
            except Exception as e:  # noqa: BLE001 - API errors (quota, overload, wrong name, network)
                code = getattr(e, "code", None)
                last = f"Gemini {model}: {code or type(e).__name__} {str(e)[:120]}"
                last_code = llm_errors.classify_error(e)
                if use_fast and code == 400 and "think" in str(e).lower():
                    use_fast = False          # this model does not take the thinking setting: ask again plainly
                    continue
                per_day = last_code == llm_errors.QUOTA_DAILY_OR_CREDIT
                if code in RETRYABLE and not per_day and attempt < attempts and not fast:
                    time.sleep(5 * attempt)
                    continue
                break
    raise LLMUnavailable(last or "Gemini: unknown error", last_code)


# ------------------------------------------------------------------ OpenAI-compatible adapter (OpenAI, Groq, Custom)
def _ask_openai_compat(prompt: str, schema: Type[BaseModel], base_url: str, api_key: str, models: List[str],
                       on_status: StatusFn, label: str, fast: bool = False,
                       send_temperature: bool = True, timeout: float | None = None) -> Tuple[BaseModel, str]:
    """POST {base_url}/chat/completions, JSON mode, one model after the other. A wrong / unpaid key ends the
    provider at once (every model would fail the same way)."""
    models = [m for i, m in enumerate(models or []) if m and m not in (models or [])[:i]]
    if not api_key or not base_url or not models:
        raise NotConfigured(f"{label}: no key, URL or model")
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    request_timeout = timeout or (FAST_TIMEOUT_S if fast else TIMEOUT_S)
    last, last_code = "", llm_errors.OTHER
    attempts = MAX_ATTEMPTS if timeout is None else 1
    for model in models:
        body = {"model": model, "stream": False, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
                             {"role": "user", "content": prompt}]}
        if send_temperature:
            body["temperature"] = 0.0
        for attempt in range(1, attempts + 1):
            on_status("llm_try", {"provider": label, "model": model, "attempt": attempt})
            try:
                r = _post_json(url, body, headers, request_timeout)
            except requests.RequestException as e:
                raise LLMUnavailable(f"{label} network error: {str(e)[:150]}", llm_errors.NETWORK_ERROR) from e
            if r.status_code != 200:
                last = f"{label} {model} HTTP {r.status_code}: {r.text[:150]}"
                last_code = llm_errors.classify_text(r.text, r.status_code)
                if r.status_code == 400 and "response_format" in body and (
                        "response_format" in r.text or "json" in r.text.lower()):
                    body.pop("response_format")      # no JSON mode on this model: ask again plainly
                    continue
                if r.status_code == 400 and "temperature" in body and "temperature" in r.text:
                    body.pop("temperature")
                    continue
                if last_code in (llm_errors.AUTH_INVALID, llm_errors.QUOTA_DAILY_OR_CREDIT) and r.status_code != 429:
                    raise LLMUnavailable(last, last_code)
                if r.status_code in RETRYABLE and attempt < attempts and not fast \
                        and last_code == llm_errors.RATE_LIMIT_MINUTE:
                    wait = _retry_wait(r, attempt, 5)
                    if wait <= 30:
                        time.sleep(wait)
                        continue
                break
            try:
                data = r.json()
                if data.get("error"):
                    raise ValueError(str(data["error"])[:150])
                content = data["choices"][0]["message"]["content"] or ""
                if not content.strip():
                    raise ValueError("empty answer")
                return _parse(content, schema), data.get("model", model)
            except (ValueError, KeyError, IndexError, TypeError, ValidationError, json.JSONDecodeError) as e:
                last, last_code = f"{label} {model} unusable answer: {str(e)[:150]}", llm_errors.OTHER
                continue
    raise LLMUnavailable(last or f"{label}: unknown error", last_code)


# ------------------------------------------------------------------ Anthropic adapter (Messages API)
def _ask_anthropic(prompt: str, schema: Type[BaseModel], api_key: str, models: List[str], on_status: StatusFn,
                   fast: bool = False, max_tokens: int = 4096,
                   timeout: float | None = None) -> Tuple[BaseModel, str]:
    """POST /v1/messages. No temperature is sent (newer models refuse it); the system prompt asks for raw JSON."""
    models = [m for i, m in enumerate(models or []) if m and m not in (models or [])[:i]]
    if not api_key or not models:
        raise NotConfigured("Anthropic: no key or no model")
    url = ANTHROPIC_API + "/messages"
    headers = {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"}
    request_timeout = timeout or (FAST_TIMEOUT_S if fast else TIMEOUT_S)
    last, last_code = "", llm_errors.OTHER
    attempts = MAX_ATTEMPTS if timeout is None else 1
    for model in models:
        body = {"model": model, "max_tokens": min(int(max_tokens), 8192),
                "system": "You are a JSON-only API. Output raw valid JSON that fits the requested shape, no markdown.",
                "messages": [{"role": "user", "content": prompt}]}
        if fast:
            body["thinking"] = {"type": "disabled"}
        for attempt in range(1, attempts + 1):
            on_status("llm_try", {"provider": "Anthropic", "model": model, "attempt": attempt})
            try:
                r = _post_json(url, body, headers, request_timeout)
            except requests.RequestException as e:
                raise LLMUnavailable(f"Anthropic network error: {str(e)[:150]}", llm_errors.NETWORK_ERROR) from e
            if r.status_code != 200:
                last = f"Anthropic {model} HTTP {r.status_code}: {r.text[:150]}"
                last_code = llm_errors.classify_text(r.text, r.status_code)
                if r.status_code == 529:      # Anthropic's "overloaded"
                    last_code = llm_errors.RATE_LIMIT_MINUTE
                if last_code in (llm_errors.AUTH_INVALID, llm_errors.QUOTA_DAILY_OR_CREDIT) and r.status_code != 429:
                    raise LLMUnavailable(last, last_code)
                if (r.status_code in RETRYABLE or r.status_code == 529) and attempt < attempts and not fast:
                    wait = _retry_wait(r, attempt, 5)
                    if wait <= 30:
                        time.sleep(wait)
                        continue
                break
            try:
                data = r.json()
                parts = [b.get("text", "") for b in (data.get("content") or []) if b.get("type") == "text"]
                content = "".join(parts)
                if not content.strip():
                    raise ValueError("empty answer")
                return _parse(content, schema), data.get("model", model)
            except (ValueError, KeyError, IndexError, TypeError, ValidationError, json.JSONDecodeError) as e:
                last, last_code = f"Anthropic {model} unusable answer: {str(e)[:150]}", llm_errors.OTHER
                continue
    raise LLMUnavailable(last or "Anthropic: unknown error", last_code)


# ------------------------------------------------------------------ models by task (no names typed by the user)
_LIST_CACHE: Dict[tuple, tuple] = {}


def _key_id(api_key: str) -> str:
    return hashlib.sha1((api_key or "").encode("utf-8")).hexdigest()[:10]


def _cached_list(provider: str, api_key: str, fetch: Callable[[], List[str]]) -> List[str]:
    """The provider's live model ids, cached 6 h per key (an empty answer is cached 10 minutes)."""
    ck = (provider, _key_id(api_key))
    hit = _LIST_CACHE.get(ck)
    now = time.time()
    if hit and now - hit[0] < (MODEL_LIST_TTL_S if hit[1] else 600):
        return hit[1]
    try:
        ids = list(fetch())
    except Exception:  # noqa: BLE001 - listing is optional; the fallback names are used then
        ids = []
    _LIST_CACHE[ck] = (now, ids)
    return ids


def _version(name: str) -> tuple:
    nums = re.findall(r"\d+(?:\.\d+)?", name or "")
    return tuple(float(n) for n in nums[:3]) or (0.0,)


def _newest_first(names: List[str]) -> List[str]:
    stable = sorted((n for n in names if not re.search(r"preview|exp|latest|-\d{3,}$", n)), key=_version, reverse=True)
    other = sorted((n for n in names if n not in stable), key=_version, reverse=True)
    return stable + other


def default_gemini_models(api_key: str, task: str = "standard") -> List[str]:
    """Use configured models for standard calls and prefer available Flash-Lite for fast calls."""
    env = [m for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m]
    if env and (task != "fast" or "flash-lite" in env[0]):
        return env
    from core import gemini_models as gm
    live = _cached_list("gemini", api_key, lambda: gm.list_gemini_models(api_key))
    lite = _newest_first([m for m in live if "flash" in m and "lite" in m])
    flash = _newest_first([m for m in live if "flash" in m and "lite" not in m])
    order = (lite[:1] + flash[:1] + lite[1:2]) if task == "fast" else (flash[:1] + lite[:1] + flash[1:2])
    discovered = order or GEMINI_FALLBACK["fast" if task == "fast" else "standard"]
    return list(dict.fromkeys(discovered + env))


def default_openrouter_models(api_key: str) -> List[str]:
    """OPENROUTER_MODELS when set (older choice); else up to three long-context ':free' models from the live list,
    those that cannot switch their thinking off last."""
    saved = [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",") if m.strip()]
    if saved:
        return saved
    from core import openrouter_models as orm
    live = _cached_list("openrouter", api_key, lambda: orm.list_free_models(api_key))
    return sorted(live, key=lambda m: is_slow_reasoner(_caps_safe(m)))[:3]


def _live_ids_openai_style(base_url: str, api_key: str) -> List[str]:
    r = _get_json(base_url.rstrip("/") + "/models", {"Authorization": f"Bearer {api_key}"})
    r.raise_for_status()
    return [m.get("id", "") for m in (r.json().get("data") or []) if m.get("id")]


def _live_ids_anthropic(api_key: str) -> List[str]:
    r = _get_json(ANTHROPIC_API + "/models", {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION})
    r.raise_for_status()
    return [m.get("id", "") for m in (r.json().get("data") or []) if m.get("id")]


def _pick(prefs: List[str], live: List[str], hint: str = "") -> List[str]:
    """The preferred names that exist in the live list; if none, live names containing `hint`; else the prefs."""
    if live:
        have = [p for p in prefs if p in live]
        if have:
            return have
        if hint:
            near = _newest_first([m for m in live if hint in m])
            if near:
                return near[:2]
    return list(prefs)


def default_backup_models(provider: str, api_key: str, task: str, base_url: str = "", custom_model: str = "") -> List[str]:
    tier = "fast" if task == "fast" else "standard"
    if provider == "custom":
        return [custom_model] if custom_model else []
    if provider == "gemini":
        return default_gemini_models(api_key, task)
    if provider == "openrouter":
        return default_openrouter_models(api_key)
    if provider == "openai":
        live = _cached_list("openai", api_key, lambda: _live_ids_openai_style(BASE_URLS["openai"], api_key))
        return _pick(OPENAI_FALLBACK[tier], live, "mini" if tier == "fast" else "gpt")
    if provider == "groq":
        live = _cached_list("groq", api_key, lambda: _live_ids_openai_style(BASE_URLS["groq"], api_key))
        return _pick(GROQ_FALLBACK[tier], live, "instant" if tier == "fast" else "versatile")
    if provider == "anthropic":
        live = _cached_list("anthropic", api_key, lambda: _live_ids_anthropic(api_key))
        hint = "haiku" if tier == "fast" else "sonnet"
        names = _newest_first([m for m in live if hint in m])[:2]
        return names or list(ANTHROPIC_FALLBACK[tier])
    return []


# ------------------------------------------------------------------ settings read from .env
def main_provider() -> str:
    """The main provider: LLM_PRIMARY_PROVIDER, else Gemini when only a Gemini key exists, else OpenRouter."""
    p = (os.getenv("LLM_PRIMARY_PROVIDER") or "").strip().lower()
    if p in MAIN_PROVIDERS:
        return p
    if (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")) and not os.getenv("OPENROUTER_API_KEY"):
        return "gemini"
    return ""


def backup_config() -> Dict[str, str]:
    """{provider, key, base_url, model} of the optional backup key ('' provider = none)."""
    provider = (os.getenv("LLM_BACKUP_PROVIDER") or "").strip().lower()
    key = (os.getenv("LLM_BACKUP_API_KEY") or "").strip()
    if provider not in BACKUP_PROVIDERS or not key:
        return {"provider": "", "key": "", "base_url": "", "model": ""}
    return {"provider": provider, "key": key, "base_url": (os.getenv("CUSTOM_LLM_BASE_URL") or "").strip(),
            "model": (os.getenv("CUSTOM_LLM_MODEL") or "").strip()}


def configured_count() -> int:
    """How many keys the user set up: main (Gemini or OpenRouter key) + backup. Used for the one-key reminder."""
    main = 1 if (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("OPENROUTER_API_KEY")) else 0
    return main + (1 if backup_config()["provider"] else 0)


def check_provider_key(provider: str, api_key: str, base_url: str = "", model: str = "") -> Tuple[bool, str]:
    """Test a key without spending anything: list the provider's models. (ok, detail)."""
    api_key = (api_key or "").strip()
    if not api_key:
        return False, "empty key"
    try:
        if provider == "gemini":
            from core import gemini_models as gm
            return gm.check_gemini_key(api_key)
        if provider == "openrouter":
            from core import openrouter_models as orm
            return orm.check_openrouter_key(api_key)
        if provider == "anthropic":
            r = _get_json(ANTHROPIC_API + "/models", {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION})
        elif provider in ("openai", "groq"):
            r = _get_json(BASE_URLS[provider] + "/models", {"Authorization": f"Bearer {api_key}"})
        elif provider == "custom":
            if not base_url:
                return False, "Base URL is empty"
            r = _get_json(base_url.rstrip("/") + "/models", {"Authorization": f"Bearer {api_key}"})
        else:
            return False, f"unknown provider {provider}"
    except requests.RequestException as e:
        return False, f"{llm_errors.NETWORK_ERROR}: {str(e)[:160]}"
    if r.status_code == 200:
        return True, LABELS.get(provider, provider)
    if provider == "custom" and r.status_code in (404, 405) and model:
        return True, f"{LABELS['custom']} (the URL has no /models; the model name is used as typed)"
    return False, f"HTTP {r.status_code}: {r.text[:160]}"


# ------------------------------------------------------------------ the one entry point
def _backup_step(prompt, schema, on_status, task: str, max_tokens: int):
    """(label, function) of the backup key, or None."""
    cfg = backup_config()
    prov = cfg["provider"]
    if not prov:
        return None
    key = cfg["key"]
    fast = task == "fast"
    if prov == "gemini":
        return ("Gemini", lambda: _ask_gemini(prompt, schema, default_gemini_models(key, task), on_status, api_key=key,
                                              fast=fast))
    if prov == "openrouter":
        return ("OpenRouter", lambda: _ask_openrouter(prompt, schema, default_openrouter_models(key), on_status,
                                                      api_key=key, fast=fast))
    if prov == "anthropic":
        return ("Anthropic", lambda: _ask_anthropic(prompt, schema, key, default_backup_models(prov, key, task),
                                                    on_status, fast=fast, max_tokens=max_tokens))
    base = cfg["base_url"] if prov == "custom" else BASE_URLS[prov]
    models = default_backup_models(prov, key, task, cfg["base_url"], cfg["model"])
    # OpenAI's newer models refuse a temperature other than the default: leave it out there
    return (LABELS[prov], lambda: _ask_openai_compat(prompt, schema, base, key, models, on_status, LABELS[prov],
                                                     fast=fast, send_temperature=prov != "openai"))


def ask_json(prompt: str, schema: Type[BaseModel], openrouter_models: Optional[List[str]] = None,
             gemini_models: Optional[List[str]] = None,
             on_status: StatusFn = _no_status, grounded: bool = False,
             max_tokens: int = 12000, task: str = "standard") -> Tuple[BaseModel, str, str]:
    """Ask one question, get an answer that fits `schema`.
    grounded=True (Key Paper Reader): pinned models one by one with a strict JSON schema where supported,
    reasoning off where possible, a generous max_tokens (reasoning tokens count against it).
    task="fast": light models, short timeouts, no waiting between attempts (translation, one-line drafts).
    The main provider runs first (LLM_PRIMARY_PROVIDER; default OpenRouter then Gemini, as before), then the other
    of the two when it has a key, then the backup key. Returns (parsed answer, provider, model). Raises
    LLMUnavailable (with .code) if every configured provider failed."""
    fast = task == "fast"
    or_key = os.getenv("OPENROUTER_API_KEY") or ""
    gm_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""

    def openrouter():
        models = openrouter_models or (default_openrouter_models(or_key) if or_key else [])
        if grounded:
            return _ask_openrouter_grounded(prompt, schema, models, on_status, max_tokens)
        return _ask_openrouter(prompt, schema, models, on_status, fast=fast)

    def gemini():
        if fast and gm_key and gemini_models and "flash-lite" not in gemini_models[0]:
            models = list(dict.fromkeys(default_gemini_models(gm_key, task) + gemini_models))
        else:
            models = gemini_models or (default_gemini_models(gm_key, task) if gm_key else [])
        return _ask_gemini(prompt, schema, models, on_status, fast=fast)

    steps = {"OpenRouter": openrouter, "Gemini": gemini}
    order = ["Gemini", "OpenRouter"] if main_provider() == "gemini" else ["OpenRouter", "Gemini"]
    chain = [(name, steps[name]) for name in order]
    backup = _backup_step(prompt, schema, on_status, task, max_tokens)
    if backup:
        same = backup[0] in steps and backup_config()["key"] == (gm_key if backup[0] == "Gemini" else or_key)
        if not same:       # the same key twice would only repeat the failure
            chain.append(backup)
    problems, codes = [], []
    for provider, fn in chain:
        try:
            answer, model = fn()
            return answer, provider, model
        except NotConfigured as e:
            problems.append(str(e))
            on_status("llm_switch", {"provider": provider, "err": str(e)[:150], "code": llm_errors.OTHER})
        except LLMUnavailable as e:
            problems.append(str(e))
            codes.append(e.code)
            on_status("llm_switch", {"provider": provider, "err": str(e)[:150], "code": e.code})
    # nothing configured at all: the cure is a key in Settings
    raise LLMUnavailable(" | ".join(problems), llm_errors.most_actionable(codes) if codes else llm_errors.AUTH_INVALID)


def ask_json_once(prompt: str, schema: Type[BaseModel], *, provider: str, model: str,
                  timeout: float, disable_thinking: bool) -> BaseModel:
    """Make one request to a pinned model for the Scout and Reader speed guard."""
    backup = backup_config()
    key = {
        "gemini": os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"),
        "openrouter": os.getenv("OPENROUTER_API_KEY"),
    }.get(provider)
    key = key or (backup["key"] if backup["provider"] == provider else "")
    options = {"fast": disable_thinking, "timeout": timeout}
    if provider == "gemini":
        answer, _ = _ask_gemini(prompt, schema, [model], _no_status, api_key=key, **options)
    elif provider == "openrouter":
        answer, _ = _ask_openrouter(prompt, schema, [model], _no_status, api_key=key, **options)
    elif provider == "anthropic":
        answer, _ = _ask_anthropic(prompt, schema, key, [model], _no_status, **options)
    else:
        url = backup["base_url"] if provider == "custom" else BASE_URLS[provider]
        answer, _ = _ask_openai_compat(prompt, schema, url, key, [model], _no_status,
                                       LABELS[provider], send_temperature=provider != "openai", **options)
    return answer
