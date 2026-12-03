# core/extract_openrouter.py
"""Step 2 with OpenRouter free models (main provider): whole paper in one call, same prompt.

API facts used (OpenRouter docs):
- POST https://openrouter.ai/api/v1/chat/completions, 'Authorization: Bearer <key>'.
- 'models' = list of model IDs in priority order: if the first one errors (rate limit,
  downtime, context too long...), OpenRouter tries the next. The 'model' field of the
  answer tells which model really answered. Only ':free' IDs are sent, because a fallback
  to a paid model would be charged.
- Streaming ('stream': true): server-sent events, one 'data: {json}' line per chunk, text in
  choices[0].delta.content, ': OPENROUTER PROCESSING' comment lines to keep the connection
  alive, 'data: [DONE]' at the end. An error in the middle arrives as a chunk with an
  'error' object and finish_reason 'error' while the HTTP status stays 200.
Streaming lets the app show real progress (characters / relationships received so far).
"""

import json
import os
import time
from typing import List, Optional, Tuple

import requests

from core.extract_common import (StatusFn, build_prompt, count_relationships_so_far, dedupe,
                                 emit, no_status, paper_text, parse_chunk, parse_plan)
from core.openrouter_models import OPENROUTER_API
from core.schema import PaperExtraction

MAX_ATTEMPTS = 2        # OpenRouter already falls back between the listed models
CONNECT_TIMEOUT_S = 20
READ_TIMEOUT_S = 180    # longest silence allowed between two pieces of the stream
TOTAL_LIMIT_S = 900     # give up on one attempt after 15 minutes in total
STREAM_EVENT_EVERY_S = 1.0
RETRYABLE = {429, 500, 502, 503, 504}


class OpenRouterUnavailable(Exception):
    """OpenRouter could not give a usable answer; the caller should try Gemini."""


class _StreamError(Exception):
    """The stream started but broke or carried an error chunk."""


def openrouter_key() -> Optional[str]:
    return os.getenv("OPENROUTER_API_KEY")


def free_only(models: List[str]) -> List[str]:
    """Keep ':free' IDs only, in order, without duplicates."""
    out = []
    for m in models or []:
        m = m.strip()
        if m.endswith(":free") and m not in out:
            out.append(m)
    return out


def _strip_fences(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


def _open_stream(api_key: str, body: dict) -> requests.Response:
    return requests.post(
        f"{OPENROUTER_API}/chat/completions", json=body, stream=True,
        timeout=(CONNECT_TIMEOUT_S, READ_TIMEOUT_S),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "X-Title": "Research EZ"},
    )


def _read_stream(r: requests.Response, on_status: StatusFn, started: float) -> Tuple[str, str]:
    """Collect the streamed text. Returns (served_model, content)."""
    parts: List[str] = []
    served = "?"
    received = 0
    last_event = 0.0
    # Read raw bytes and decode them as UTF-8 ourselves. With decode_unicode=True, requests
    # uses r.encoding, which is ISO-8859-1 when the server sends 'text/event-stream' without
    # a charset: then "β" arrived as "Î²" and "–" as "â€“" (bug seen in Kim_2023, Park_2019).
    # Splitting on b"\n" is safe: a UTF-8 multi-byte character never contains that byte.
    for raw_bytes in r.iter_lines():
        raw = raw_bytes.decode("utf-8", errors="replace") if raw_bytes else ""
        if time.time() - started > TOTAL_LIMIT_S:
            raise _StreamError(f"no complete answer after {TOTAL_LIMIT_S} s")
        if not raw or raw.startswith(":"):  # keep-alive comments
            continue
        if not raw.startswith("data:"):
            continue
        payload = raw[5:].strip()
        if payload == "[DONE]":
            break
        try:
            chunk = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if chunk.get("error"):
            raise _StreamError(f"error in stream: {str(chunk['error'])[:200]}")
        served = chunk.get("model", served)
        for choice in chunk.get("choices") or []:
            if choice.get("finish_reason") == "error":
                raise _StreamError(f"error in stream: {str(choice.get('error', ''))[:200]}")
            piece = (choice.get("delta") or {}).get("content") or ""
            if piece:
                parts.append(piece)
                received += len(piece)
        now = time.time()
        if received and now - last_event >= STREAM_EVENT_EVERY_S:
            last_event = now
            emit(on_status, "stream", model=served, chars=received,
                 rels=count_relationships_so_far("".join(parts)))
    return served, "".join(parts)


def extract_with_openrouter(citekey: str, models: List[str],
                            on_status: StatusFn = no_status) -> Tuple[PaperExtraction, str]:
    """Returns (extraction, model that answered)."""
    api_key = openrouter_key()
    if not api_key:
        raise OpenRouterUnavailable("OPENROUTER_API_KEY is missing")
    models = free_only(models)
    if not models:
        raise OpenRouterUnavailable("no ':free' OpenRouter model selected")

    body = {
        "model": models[0],
        "models": models,
        "temperature": 0.0,
        "stream": True,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "You are a JSON-only API. Output raw valid JSON, no markdown."},
            {"role": "user", "content": build_prompt(citekey, paper_text(citekey))},
        ],
    }

    last = None
    attempt = 0
    while attempt < MAX_ATTEMPTS:
        attempt += 1
        emit(on_status, "try", provider="OpenRouter", model=", ".join(models),
             attempt=attempt, max=MAX_ATTEMPTS)
        started = time.time()
        try:
            r = _open_stream(api_key, body)
        except requests.Timeout:
            last = f"no answer after {READ_TIMEOUT_S} s"
            emit(on_status, "attempt_failed", provider="OpenRouter", model=models[0], err=last,
                 secs=round(time.time() - started))
            continue
        except requests.RequestException as e:
            raise OpenRouterUnavailable(f"network error: {str(e)[:200]}") from e

        if r.status_code != 200:
            text = r.text
            took = round(time.time() - started)
            # Some models do not accept response_format: retry once without it (not counted).
            if r.status_code == 400 and "response_format" in text and "response_format" in body:
                emit(on_status, "no_json_mode", model=models[0])
                body.pop("response_format")
                attempt -= 1
                continue
            last = f"HTTP {r.status_code}: {text[:200]}"
            emit(on_status, "attempt_failed", provider="OpenRouter", model=models[0],
                 err=f"HTTP {r.status_code}", secs=took)
            if r.status_code in RETRYABLE and attempt < MAX_ATTEMPTS:
                wait = float(r.headers.get("retry-after") or 10 * attempt)
                if wait > 60:  # e.g. daily free limit reached: waiting will not help today
                    break
                emit(on_status, "retry_wait", provider="OpenRouter", secs=round(wait))
                time.sleep(wait)
                continue
            break  # 401 (key), 402 (balance), 400 (bad request), or out of attempts

        emit(on_status, "waiting", model=", ".join(models))
        try:
            served, content = _read_stream(r, on_status, started)
            info, rels, dropped = parse_chunk(_strip_fences(content))
            plan = parse_plan(_strip_fences(content))
        except (_StreamError, requests.RequestException, ValueError, json.JSONDecodeError) as e:
            last = f"unusable answer ({str(e)[:150]})"
            emit(on_status, "attempt_failed", provider="OpenRouter", model=models[0],
                 err=str(e)[:120], secs=round(time.time() - started))
            continue
        finally:
            r.close()
        if info is None:
            last = "answer had no valid paper_info"
            emit(on_status, "attempt_failed", provider="OpenRouter", model=served, err=last,
                 secs=round(time.time() - started))
            continue
        result = PaperExtraction(citekey=citekey, paper_info=info, tested_relationships=dedupe(rels), **plan)
        emit(on_status, "answer", provider="OpenRouter", model=served,
             secs=round(time.time() - started), rels=len(result.tested_relationships))
        return result, served

    raise OpenRouterUnavailable(last or "unknown error")
