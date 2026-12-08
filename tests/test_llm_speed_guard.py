"""Unit tests for `core/llm_speed_guard.py` (Speed-Core 30-second budget & 0-token fallbacks).

Zero real network calls; uses deterministic mock clocks and scaled/mocked callables.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List

import pytest

from core import llm_speed_guard as sg
from core.llm import LLMUnavailable
from core import llm_errors


class FakeClock:
    """Controllable monotonic clock for fast, deterministic circuit-breaker and elapsed-time tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            return self.now

    def advance(self, seconds: float) -> None:
        with self._lock:
            self.now += seconds


# ==============================================================================
# 1. ModelCooldownRegistry & 3-Tier 30-Second Budget (`call_with_speed_guard`)
# ==============================================================================


def test_cooldown_registry_5_min_expiry_and_deadlock_auto_reset():
    clock = FakeClock()
    reg = sg.ModelCooldownRegistry(clock=clock)

    assert reg.is_available("gemini", "gemini-3.5-flash-lite")
    reg.mark_unhealthy("gemini", "gemini-3.5-flash-lite", cooldown_sec=300)
    assert not reg.is_available("gemini", "gemini-3.5-flash-lite")

    # Still unhealthy at 299s, automatically re-opens at 300s
    clock.advance(299.0)
    assert not reg.is_available("gemini", "gemini-3.5-flash-lite")
    clock.advance(1.5)
    assert reg.is_available("gemini", "gemini-3.5-flash-lite")

    # Deadlock prevention: when ALL candidate models are in cooldown, the oldest resets automatically
    reg.mark_unhealthy("gemini", "gemini-3.8-flash", cooldown_sec=300)
    clock.advance(10.0)
    reg.mark_unhealthy("openrouter", "qwen/qwen3:free", cooldown_sec=300)

    candidates = [("gemini", "gemini-3.8-flash"), ("openrouter", "qwen/qwen3:free")]
    assert reg.is_available("gemini", "gemini-3.8-flash", candidates=candidates) is True
    # The newer unhealthy model remains in cooldown while the oldest was freed
    assert reg.is_available("openrouter", "qwen/qwen3:free") is False


def test_tier1_fast_success_returns_primary_immediately():
    clock = FakeClock()
    reg = sg.ModelCooldownRegistry(clock=clock)
    stages: List[str] = []
    received_kwargs: Dict[str, Any] = {}

    def primary_call(*, timeout: float, disable_thinking: bool, provider: str, model: str):
        received_kwargs.update(
            timeout=timeout,
            disable_thinking=disable_thinking,
            provider=provider,
            model=model,
        )
        clock.advance(1.0)
        return {"keywords": ["quiet quitting", "burnout"]}

    def backup_call():
        pytest.fail("Backup must not be called when primary succeeds")

    def fallback_fn():
        pytest.fail("Fallback must not be called when primary succeeds")

    result, meta = sg.call_with_speed_guard(
        primary_call,
        fallback_fn,
        backup_call=backup_call,
        primary_provider="gemini",
        primary_model="gemini-3.5-flash-lite",
        backup_provider="openrouter",
        backup_model="meta-llama/llama-3.3-70b-instruct:free",
        on_stage_change=stages.append,
        registry=reg,
        clock=clock,
    )

    assert result == {"keywords": ["quiet quitting", "burnout"]}
    assert meta["tier"] == "primary"
    assert meta["provider"] == "gemini"
    assert meta["model"] == "gemini-3.5-flash-lite"
    assert meta["elapsed_sec"] == pytest.approx(1.0, abs=0.2)
    assert received_kwargs["timeout"] == 12.0
    assert received_kwargs["disable_thinking"] is True
    assert stages == ["primary"]


def test_tier1_429_switches_to_tier2_marks_cooldown_and_skips_tier1_next_time():
    clock = FakeClock()
    reg = sg.ModelCooldownRegistry(clock=clock)
    stages: List[str] = []
    calls = {"primary": 0, "backup": 0}

    def primary_429():
        calls["primary"] += 1
        clock.advance(0.4)
        raise LLMUnavailable("Gemini HTTP 429: Resource exhausted", code=llm_errors.RATE_LIMIT_MINUTE)

    def backup_ok():
        calls["backup"] += 1
        clock.advance(1.1)
        return {"keywords": ["organizational justice"]}

    res1, meta1 = sg.call_with_speed_guard(
        primary_429,
        lambda: {"keywords": ["fallback"]},
        backup_call=backup_ok,
        primary_provider="gemini",
        primary_model="gemini-3.8-flash",
        backup_provider="openrouter",
        backup_model="qwen/qwen3:free",
        on_stage_change=stages.append,
        registry=reg,
        clock=clock,
    )

    assert res1 == {"keywords": ["organizational justice"]}
    assert meta1["tier"] == "backup"
    assert meta1["provider"] == "openrouter"
    assert meta1["elapsed_sec"] < 13.0
    assert calls == {"primary": 1, "backup": 1}  # Strictly 1 attempt on primary (no retry loop)
    assert stages == ["primary", "backup_provider"]
    assert not reg.is_available("gemini", "gemini-3.8-flash")

    # Second call within the 5-minute cooldown skips Tier 1 straight to Tier 2
    stages.clear()
    clock.advance(30.0)
    res2, meta2 = sg.call_with_speed_guard(
        primary_429,
        lambda: {"keywords": ["fallback"]},
        backup_call=backup_ok,
        primary_provider="gemini",
        primary_model="gemini-3.8-flash",
        backup_provider="openrouter",
        backup_model="qwen/qwen3:free",
        on_stage_change=stages.append,
        registry=reg,
        clock=clock,
    )
    assert res2 == {"keywords": ["organizational justice"]}
    assert meta2["tier"] == "backup"
    assert calls["primary"] == 1  # Primary was NOT called again during cooldown!
    assert calls["backup"] == 2
    assert stages == ["backup_provider"]


def test_tier1_hang_over_budget_cuts_off_to_tier2_under_13s_simulated(monkeypatch):
    """Verify hard timeout cutoff when Tier 1 hangs past 12s (using fast real thread timeout + simulated 12s budget)."""
    clock = FakeClock()
    reg = sg.ModelCooldownRegistry(clock=clock)
    stages: List[str] = []
    release_hang = threading.Event()

    # Patch `_run_with_hard_timeout` wrapper only to advance FakeClock by 12.0s on real thread timeout
    # while running the actual ThreadPoolExecutor timeout with a crisp 0.08s wall-clock wait so pytest finishes fast.
    orig_runner = sg._run_with_hard_timeout

    def fast_hard_timeout(fn, *, timeout_sec, disable_thinking, provider, model):
        assert timeout_sec == 12.0
        try:
            return orig_runner(
                fn,
                timeout_sec=0.08,
                disable_thinking=disable_thinking,
                provider=provider,
                model=model,
            )
        except TimeoutError:
            clock.advance(12.0)
            raise

    monkeypatch.setattr(sg, "_run_with_hard_timeout", fast_hard_timeout)

    def hanging_primary():
        release_hang.wait(timeout=1.0)
        return "too_late"

    def fast_backup():
        clock.advance(0.6)
        return "backup_saved_the_day"

    try:
        res, meta = sg.call_with_speed_guard(
            hanging_primary,
            lambda: "fallback",
            backup_call=fast_backup,
            primary_provider="gemini",
            primary_model="gemini-3.8-flash",
            backup_provider="groq",
            backup_model="llama-3.3-70b-versatile",
            tier_timeout_sec=12.0,
            on_stage_change=stages.append,
            registry=reg,
            clock=clock,
        )
    finally:
        release_hang.set()

    assert res == "backup_saved_the_day"
    assert meta["tier"] == "backup"
    assert meta["provider"] == "groq"
    assert meta["elapsed_sec"] < 13.0
    assert reg.is_available("gemini", "gemini-3.8-flash")
    assert stages == ["primary", "backup_provider"]


def test_tier1_and_tier2_both_timeout_lands_on_tier3_under_26s(monkeypatch):
    """When both Tier 1 (>12s) and Tier 2 (>12s) hang, orchestrator lands on Tier 3 (`dynamic_discovery`) in <26s."""
    clock = FakeClock()
    reg = sg.ModelCooldownRegistry(clock=clock)
    stages: List[str] = []
    release_hang = threading.Event()

    orig_runner = sg._run_with_hard_timeout

    def fast_hard_timeout(fn, *, timeout_sec, disable_thinking, provider, model):
        assert timeout_sec == 12.0
        try:
            return orig_runner(
                fn,
                timeout_sec=0.06,
                disable_thinking=disable_thinking,
                provider=provider,
                model=model,
            )
        except TimeoutError:
            clock.advance(12.0)
            raise

    monkeypatch.setattr(sg, "_run_with_hard_timeout", fast_hard_timeout)

    def hung_tier1():
        release_hang.wait(timeout=1.0)

    def hung_tier2():
        release_hang.wait(timeout=1.0)

    def local_fallback():
        clock.advance(0.8)
        return {"discovered_concepts": ["Employee Engagement", "Burnout"]}

    try:
        t_wall_start = time.perf_counter()
        res, meta = sg.call_with_speed_guard(
            hung_tier1,
            local_fallback,
            backup_call=hung_tier2,
            primary_provider="gemini",
            primary_model="gemini-3.8-flash",
            backup_provider="openrouter",
            backup_model="deepseek/deepseek-r1:free",
            tier_timeout_sec=12.0,
            on_stage_change=stages.append,
            registry=reg,
            clock=clock,
        )
        wall_elapsed = time.perf_counter() - t_wall_start
    finally:
        release_hang.set()

    assert res == {"discovered_concepts": ["Employee Engagement", "Burnout"]}
    assert meta["tier"] == "dynamic_fallback"
    assert meta["elapsed_sec"] < 26.0
    assert wall_elapsed < 2.0
    assert stages == ["primary", "backup_provider", "dynamic_discovery"]


# ==============================================================================
# 2. Input Classifier & Dynamic Concept Discovery from OpenAlex (Section 1)
# ==============================================================================


@pytest.mark.parametrize(
    "vi_input",
    [
        "du lịch tâm linh",
        "nghỉ việc",
        "Em muốn nghiên cứu về tình trạng nhân viên Gen Z làm việc cầm chừng trong doanh nghiệp tại Việt Nam",
        "Tác động của trí tuệ nhân tạo AI đến ý định mua sắm trực tuyến",
        "em muon nghien cuu ve nhan vien nghi viec",
        "Sự gắn kết nhân viên?",
    ],
)
def test_is_ready_search_query_vietnamese_always_false(vi_input: str):
    assert sg.is_ready_search_query(vi_input) is False


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("quiet quitting AND Gen Z", True),
        ('"spiritual tourism" OR pilgrimage', True),
        ("employee burnout", True),
        ("algorithmic management gig economy", True),
        ("I want to study how employees quit their jobs quietly in modern firms", False),
        ("How does leadership affect burnout?", False),
        ("", False),
        ("台灣旅遊研究", False),
    ],
)
def test_is_ready_search_query_english_and_edge_cases(query: str, expected: bool):
    assert sg.is_ready_search_query(query) is expected


def test_discover_dynamic_concepts_from_openalex_ranks_topics_and_returns_3_languages():
    sample_works = [
        {
            "id": "https://openalex.org/W1",
            "title": "Quiet Quitting and Burnout among Gen Z Employees",
            "cited_by_count": 420,
            "topics": [
                {"display_name": "Employee Engagement", "score": 0.98},
                {"display_name": "Burnout", "score": 0.95},
            ],
            "concepts": [
                {"display_name": "Psychology", "level": 0, "score": 0.99},  # level 0 generic -> filtered out
                {"display_name": "Organizational Justice", "level": 2, "score": 0.88},
                {"display_name": "Leadership Style", "level": 2, "score": 0.82},
            ],
            "keywords": [
                {"display_name": "Quiet Quitting", "score": 0.94},
                {"display_name": "Turnover Intention", "score": 0.86},
            ],
        },
        {
            "id": "https://openalex.org/W2",
            "title": "Organizational Justice, Burnout, and Employee Engagement",
            "cited_by_count": 310,
            "topics": [
                {"display_name": "Employee Engagement", "score": 0.96},
                {"display_name": "Organizational Justice", "score": 0.91},
            ],
            "concepts": [
                {"display_name": "Burnout", "level": 2, "score": 0.90},
                {"display_name": "Work-Life Balance", "level": 2, "score": 0.80},
            ],
            "keywords": [
                {"display_name": "Job Satisfaction", "score": 0.85},
            ],
        },
        {
            "id": "https://openalex.org/W3",
            "title": "Leadership Style and Employee Engagement in Hybrid Work",
            "cited_by_count": 195,
            "topics": [
                {"display_name": "Employee Engagement", "score": 0.93},
                {"display_name": "Leadership Style", "score": 0.89},
            ],
            "concepts": [
                {"display_name": "Burnout", "level": 2, "score": 0.84},
                {"display_name": "Perceived Organizational Support", "level": 2, "score": 0.79},
            ],
        },
    ]

    recorded_queries: List[str] = []

    def fake_openalex_search(query: str, limit: int = 15, timeout: float = 6.0):
        recorded_queries.append(query)
        return sample_works

    user_vi = (
        "Em muốn nghiên cứu về tình trạng nghỉ việc trong im lặng và kiệt sức của nhân viên Gen Z "
        "dưới tác động của lãnh đạo và công bằng tổ chức"
    )
    out = sg.discover_dynamic_concepts_from_openalex(user_vi, fake_openalex_search, timeout_sec=6.0)

    # 1. Seed queries extracted dynamically from Vietnamese + preserved English "Gen Z"
    assert 2 <= len(out["seed_queries"]) <= 3
    assert any("Gen Z" in q for q in out["seed_queries"])
    assert recorded_queries

    # 2. Top 6-8 concepts ranked by frequency across the mocked OpenAlex corpus (excluding level-0 "Psychology")
    concepts = out["discovered_concepts"]
    assert 6 <= len(concepts) <= 8
    assert concepts[0] == "Employee Engagement"  # appears in all 3 works
    assert "Burnout" in concepts[:3]             # appears in all 3 works
    assert "Organizational Justice" in concepts
    assert "Leadership Style" in concepts
    assert "Psychology" not in concepts

    # 3. 3 suggested queries combining the discovered concepts
    assert len(out["suggested_queries"]) == 3
    assert all("AND" in q for q in out["suggested_queries"])
    assert '"Employee Engagement"' in out["suggested_queries"][0]

    # 4. Alvin's natural discovery note returned for all 3 UI languages (VI / EN / 繁體中文)
    notes = out["alvin_discovery_note"]
    assert isinstance(notes, dict)
    assert "Employee Engagement" in notes["vi"] and "Alvin" in notes["vi"]
    assert "Employee Engagement" in notes["en"] and "Alvin" in notes["en"]
    assert "Employee Engagement" in notes["zh"] and "Alvin" in notes["zh"]
    assert notes["繁體中文"] == notes["zh"]


# ==============================================================================
# 3. 0-Token Fallback for `Bella · Editor` (Section 3 Key Paper Reader)
# ==============================================================================


def test_extract_fast_column_fallback_picks_best_passage_and_page_number():
    pages = [
        {
            "page_num": 2,
            "text": (
                "Literature Review. Social exchange theory explains reciprocal obligations between "
                "employees and organizations in service industries."
            ),
        },
        {
            "page_num": 5,
            "text": (
                "Methodology and Sample. We collected survey data from 412 full-time hotel employees "
                "in Vietnam and analyzed the structural model using PLS-SEM in SmartPLS 4."
            ),
        },
        {
            "page_num": 9,
            "text": (
                "Limitations and Future Research. First, our cross-sectional survey design prevents "
                "causal inference; future research should adopt a longitudinal panel design."
            ),
        },
    ]

    # Querying in Vietnamese for Methodology ("Phương pháp nghiên cứu" + hint "cỡ mẫu, công cụ phân tích")
    method_draft = sg.extract_fast_column_fallback(
        pages,
        column_name="Phương pháp nghiên cứu",
        ai_hint="cỡ mẫu, khảo sát, PLS-SEM",
        lang="vi",
    )
    assert method_draft["is_fast_fallback"] is True
    assert method_draft["page_num"] == 5
    assert "412 full-time hotel employees" in method_draft["evidence_quote"]
    assert "PLS-SEM" in method_draft["evidence_quote"]
    assert "(p.5)" in method_draft["draft_text"]
    assert "5" in method_draft["summary"]

    # Querying for Limitations in Traditional Chinese
    lim_draft = sg.extract_fast_column_fallback(
        pages,
        column_name="研究限制",
        ai_hint="future research longitudinal",
        lang="zh",
    )
    assert lim_draft["is_fast_fallback"] is True
    assert lim_draft["page_num"] == 9
    assert "cross-sectional survey design" in lim_draft["evidence_quote"]
    assert "(p.9)" in lim_draft["draft_text"]
    assert "9" in lim_draft["summary"]


@pytest.mark.parametrize("query", ["!!!", "2026", "toi thay nhieu nguoi", "chung toi dang lam viec"])
def test_speed_wire_bypass_requires_english_keywords(query):
    assert sg.is_ready_search_query(query) is False
