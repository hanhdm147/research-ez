# tests/mock_openrouter.py
"""Mock OpenRouter + simulated clock for the queue tests (no network, no real time).

MockOpenRouter is a `caller` for core.queue_worker.QueueWorker. Each call is offered to the
rules in order; the first rule that returns a ModelResponse wins, else the call succeeds
with a small valid JSON answer. Every call is recorded with the simulated time.
Response headers and error bodies follow the shapes in the official OpenRouter docs
(X-RateLimit-* on OpenRouter's own 429s, error.metadata.provider_name on provider errors).
"""

import json
from datetime import datetime, timedelta, timezone

from core.queue_errors import ModelResponse


class FakeClock:
    def __init__(self, start: float):
        self.t = float(start)

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            self.t += seconds

    def advance(self, seconds: float) -> None:
        self.t += seconds


class SimulatedCrash(BaseException):
    """Raised inside a call to simulate the worker process dying (power loss / kill)."""


def _next_midnight_ms(now: float) -> int:
    dt = datetime.fromtimestamp(now, tz=timezone.utc)
    nxt = (dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(nxt.timestamp() * 1000)


def ok(payload: str, model: str = "") -> ModelResponse:
    return ModelResponse(200, {}, {"model": model}, text=json.dumps({"relationships": [{"src": payload}]}),
                         served_model=model)


def bad_json(model: str = "") -> ModelResponse:
    return ModelResponse(200, {}, {"model": model}, text="Sure! Here are the relationships: {oops", served_model=model)


def upstream_429(provider: str = "SomeProvider") -> ModelResponse:
    return ModelResponse(429, {}, {"error": {"code": 429, "message": "Provider returned error",
                                             "metadata": {"provider_name": provider, "error_type": "rate_limit_exceeded",
                                                          "provider_code": "rate_limited"}}})


def rpm_429(now: float) -> ModelResponse:
    reset_ms = int((now // 60 + 1) * 60 * 1000)
    return ModelResponse(429, {"X-RateLimit-Limit": "20", "X-RateLimit-Remaining": "0",
                               "X-RateLimit-Reset": str(reset_ms)},
                         {"error": {"code": 429, "message": "Rate limit exceeded",
                                    "metadata": {"error_type": "rate_limit_exceeded"}}})


def daily_429(now: float, limit: int = 50) -> ModelResponse:
    return ModelResponse(429, {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": "0",
                               "X-RateLimit-Reset": str(_next_midnight_ms(now))},
                         {"error": {"code": 429, "message": "Rate limit exceeded",
                                    "metadata": {"error_type": "rate_limit_exceeded"}}})


def http(status: int, message: str = "error", metadata=None) -> ModelResponse:
    return ModelResponse(status, {}, {"error": {"code": status, "message": message, "metadata": metadata or {}}})


class MockOpenRouter:
    def __init__(self, clock: FakeClock, latency: float = 2.0):
        self.clock = clock
        self.latency = latency
        self.rules = []
        self.calls = []   # dicts: t, model, chunk_id, payload, status

    def add_rule(self, fn):
        self.rules.append(fn)
        return self

    def __call__(self, model_spec, chunk):
        idx = len(self.calls) + 1
        t = self.clock.now()
        resp = None
        for rule in self.rules:
            resp = rule(idx, model_spec.id, chunk, t)
            if resp is not None:
                break
        if resp is None:
            resp = ok(chunk["payload"], model_spec.id)
        self.calls.append({"i": idx, "t": t, "model": model_spec.id, "chunk_id": chunk["chunk_id"],
                           "payload": chunk["payload"], "status": resp.status})
        self.clock.advance(self.latency)
        return resp

    def successes_per_chunk(self):
        out = {}
        for c in self.calls:
            if c["status"] == 200:
                out[c["chunk_id"]] = out.get(c["chunk_id"], 0) + 1
        return out
