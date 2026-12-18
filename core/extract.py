# core/extract.py
"""Step 2: extract one paper. OpenRouter free models first, Gemini as backup.

Order of attempts:
  1. OpenRouter: the chosen ':free' models (OpenRouter falls back between them itself)
  2. Gemini PRIMARY model, then Gemini BACKUP model
Every provider reads the whole paper in one call, with the same prompt (core/extract_common.py),
and streams its answer so the app can show real progress. Each step is reported as an event
(code + values, translated in ui/classic_tools.py) and printed in the terminal.
"""

import os
import time
from typing import List, Optional, Tuple

from dotenv import load_dotenv
from google.genai import errors, types

from core.extract_common import (LAST_PARSE_DROPPED, PROMPT_VERSION, StatusFn, build_prompt,
                                 count_relationships_so_far, dedupe, emit, input_stats,
                                 no_status, paper_text, parse_chunk, parse_plan)
from core.extract_openrouter import OpenRouterUnavailable, extract_with_openrouter, openrouter_key
from core.gemini_client import is_daily_quota, make_client, short_name
from core.extract_check import self_check, summary as check_summary
from core.schema import ExtractionResult, PaperExtraction, RunInfo

MAX_ATTEMPTS = 2          # per Gemini model; then the next model
GEMINI_TIMEOUT_MS = 180000
RETRYABLE_CODES = {429, 500, 502, 503, 504}
STREAM_EVENT_EVERY_S = 1.0


class GeminiUnavailable(Exception):
    """Gemini could not give a usable answer."""


def _gemini_models(chosen: Optional[List[str]] = None) -> List[str]:
    """Models chosen in the app; otherwise the names in .env."""
    if chosen:
        return [m for i, m in enumerate(chosen) if m and m not in chosen[:i]]
    primary = os.getenv("GEMINI_MODEL", "")
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "")
    return [m for i, m in enumerate((primary, fallback)) if m and m not in (primary, fallback)[:i]]


def _gemini_key() -> Optional[str]:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def _stream_gemini(client, model: str, prompt: str, on_status: StatusFn) -> str:
    """Stream the answer (schema-constrained JSON) and report progress. Returns the full text."""
    parts: List[str] = []
    received, last_event = 0, 0.0
    stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=PaperExtraction,
            temperature=0.0,
        ),
    )
    for chunk in stream:
        piece = chunk.text or ""
        if piece:
            parts.append(piece)
            received += len(piece)
        now = time.time()
        if received and now - last_event >= STREAM_EVENT_EVERY_S:
            last_event = now
            emit(on_status, "stream", model=model, chars=received,
                 rels=count_relationships_so_far("".join(parts)))
    return "".join(parts)


def extract_with_gemini(citekey: str, models: Optional[List[str]] = None,
                        on_status: StatusFn = no_status) -> Tuple[PaperExtraction, str]:
    """Returns (extraction, model that answered)."""
    api_key = _gemini_key()
    if not api_key:
        raise GeminiUnavailable("GEMINI_API_KEY is missing")
    models = _gemini_models(models)
    if not models:
        raise GeminiUnavailable("no Gemini model selected")

    client = make_client(api_key, GEMINI_TIMEOUT_MS)  # keep the client in a variable
    prompt = build_prompt(citekey, paper_text(citekey))

    last_error = None
    for model in models:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            emit(on_status, "try", provider="Gemini", model=model, attempt=attempt, max=MAX_ATTEMPTS)
            started = time.time()
            try:
                emit(on_status, "waiting", model=model)
                text = _stream_gemini(client, model, prompt, on_status)
                info, rels, dropped = parse_chunk(text)
                if info is None:
                    raise GeminiUnavailable("answer had no valid paper_info")
                result = PaperExtraction(citekey=citekey, paper_info=info,
                                         tested_relationships=dedupe(rels), **parse_plan(text))
                emit(on_status, "answer", provider="Gemini", model=model,
                     secs=round(time.time() - started), rels=len(result.tested_relationships))
                return result, model
            except errors.APIError as e:
                last_error = f"{model}: error {e.code}"
                took = round(time.time() - started)
                if e.code == 429 and is_daily_quota(e):
                    emit(on_status, "daily_quota", provider="Gemini", model=model)
                    break  # retrying cannot help today
                emit(on_status, "attempt_failed", provider="Gemini", model=model,
                     err=f"error {e.code}", secs=took)
                if e.code in RETRYABLE_CODES and attempt < MAX_ATTEMPTS:
                    wait = 5 * attempt
                    emit(on_status, "retry_wait", provider="Gemini", secs=wait)
                    time.sleep(wait)
                    continue
                break  # 404 (wrong name), overloaded twice, other errors: try the next model
            except Exception as e:  # noqa: BLE001 - bad JSON, timeout on our side...: next model
                last_error = f"{model}: {type(e).__name__}: {str(e)[:150]}"
                emit(on_status, "attempt_failed", provider="Gemini", model=model,
                     err=f"{type(e).__name__}: {str(e)[:100]}", secs=round(time.time() - started))
                break
    raise GeminiUnavailable(f"All Gemini models failed. Last error: {last_error}")


def _with_run_info(result: PaperExtraction, provider: str, model: str,
                   seconds: float, on_status: StatusFn = no_status) -> ExtractionResult:
    """Run the deterministic self-check (prompt v5) and attach how this extraction was made
    (filled by our code, not by the AI)."""
    result, checks = self_check(result, LAST_PARSE_DROPPED.get("_last", 0))
    emit(on_status, "self_check", rels=len(result.tested_relationships), **check_summary(checks))
    info = RunInfo(prompt_version=PROMPT_VERSION, provider=provider, model=model,
                   seconds=round(seconds, 1), finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    return ExtractionResult(**result.model_dump(), run_info=info, checks=checks)


def extract_paper_data(
    citekey: str,
    openrouter_models: Optional[List[str]] = None,
    gemini_models: Optional[List[str]] = None,
    on_status: StatusFn = no_status,
) -> ExtractionResult:
    """Main entry used by the app: OpenRouter first, then Gemini.
    Progress is reported as events (code + values); ui/classic_tools.py translates them.
    The result carries run_info (prompt version, provider, model, seconds), which is
    saved with the extraction for the eval harness."""
    load_dotenv(override=True)  # pick up keys saved from the sidebar
    pages, tokens = input_stats(citekey)
    emit(on_status, "prepared", pages=pages, tokens=tokens)

    problems = []
    if openrouter_key() and openrouter_models:
        try:
            started = time.time()
            result, served = extract_with_openrouter(citekey, openrouter_models, on_status)
            emit(on_status, "extracted", provider="OpenRouter", model=served)
            return _with_run_info(result, "OpenRouter", served, time.time() - started, on_status)
        except OpenRouterUnavailable as e:
            problems.append(f"OpenRouter: {e}")
            emit(on_status, "switch", provider="OpenRouter", err=str(e)[:150])

    if _gemini_key():
        try:
            started = time.time()
            result, served = extract_with_gemini(citekey, gemini_models, on_status)
            emit(on_status, "extracted", provider="Gemini", model=served)
            return _with_run_info(result, "Gemini", served, time.time() - started, on_status)
        except GeminiUnavailable as e:
            problems.append(str(e))

    if not problems:
        raise RuntimeError("No provider is set up: add an OpenRouter or Gemini key in the sidebar.")
    raise RuntimeError("All providers failed. " + " | ".join(problems))


if __name__ == "__main__":
    # Quick check: which Gemini model names does your key really have?
    load_dotenv()
    client = make_client(_gemini_key())
    names = [short_name(m.name) for m in client.models.list()]
    print("Configured in .env:", _gemini_models())
    for n in _gemini_models():
        print(f"  {n}: {'OK' if n in names else 'NOT FOUND'}")
    print("Available flash models:", [n for n in names if "flash" in n])
