"""Speed-Core: 30-second 3-tier LLM orchestrator, circuit breaker, and 0-token fallbacks.

Implements an automatic, strictly bounded 30-second execution budget for REZC:
  - Tier 1 (0 -> 12s)   : Primary model (1 attempt, hard timeout=12.0s, optional disable_thinking=True).
  - Tier 2 (12 -> 24s)  : Backup model from a different available provider (1 attempt, timeout=12.0s).
  - Tier 3 (~25 -> 30s) : 0-token deterministic/OpenAlex fallback (`fallback_fn()`).

Includes:
  - `ModelCooldownRegistry`: in-memory 5-minute circuit breaker with automatic oldest-entry reset
    when all tracked models are in cooldown so callers never deadlock.
  - `is_ready_search_query`: routes structured Boolean / short English queries straight through while
    sending all Vietnamese descriptive inputs to semantic understanding.
  - `discover_dynamic_concepts_from_openalex`: dynamic seed extraction + live OpenAlex Top-15 cited
    works concept/topic/keyword aggregation (never hard-locks domain keywords), returning natural
    discovery notes for Alvin in VI / EN / Traditional Chinese (`zh`, `zh-TW`, `繁體中文`).
  - `extract_fast_column_fallback`: 0-token BM25/keyword sentence & passage extractor for Bella's
    Section 3 synthesis matrix (`summary`, `draft_text`, `page_num`, `evidence_quote`, `is_fast_fallback`).
"""

from __future__ import annotations

import inspect
import math
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from core import llm as core_llm

DEFAULT_TIER_TIMEOUT_SEC = 12.0
DEFAULT_COOLDOWN_SEC = 300
STAGE_PRIMARY = "primary"
STAGE_BACKUP = "backup_provider"
STAGE_FALLBACK = "dynamic_discovery"


def _norm_provider(provider: str) -> str:
    return (provider or "").strip().lower()


def _norm_model(model: str) -> str:
    return (model or "").strip()


class ModelCooldownRegistry:
    """Process/session in-memory circuit breaker (5-minute default cooldown).

    If every tracked model is simultaneously in active cooldown, `is_available` (and
    `ensure_not_deadlocked`) automatically resets the oldest unhealthy model so the
    orchestrator never gets permanently stuck.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        # key: (norm_provider, norm_model) -> (marked_at, expires_at)
        self._entries: Dict[Tuple[str, str], Tuple[float, float]] = {}
        self._timeouts: Dict[Tuple[str, str], int] = {}

    def _purge_expired_locked(self, now: float) -> None:
        expired = [key for key, (_marked, exp) in self._entries.items() if now >= exp]
        for key in expired:
            self._entries.pop(key, None)

    def mark_unhealthy(self, provider: str, model: str, cooldown_sec: int = DEFAULT_COOLDOWN_SEC) -> None:
        """Place `(provider, model)` into cooldown for `cooldown_sec` seconds."""
        key = (_norm_provider(provider), _norm_model(model))
        if not key[0] and not key[1]:
            return
        duration = max(0.0, float(cooldown_sec))
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            if duration <= 0.0:
                self._entries.pop(key, None)
                return
            self._entries[key] = (now, now + duration)

    def record_attempt(self, provider: str, model: str, exc, cooldown_sec: int) -> None:
        key = (_norm_provider(provider), _norm_model(model))
        with self._lock:
            if exc is not None and _should_cooldown_exception(exc):
                self._timeouts.pop(key, None)
                self.mark_unhealthy(provider, model, cooldown_sec)
            elif exc is not None and (
                isinstance(exc, TimeoutError) or re.search(r"timed?\s*out|timeout", str(exc), re.I)
            ):
                count = self._timeouts.get(key, 0) + 1
                if count >= 2:
                    self._timeouts.pop(key, None)
                    self.mark_unhealthy(provider, model, min(30, cooldown_sec))
                else:
                    self._timeouts[key] = count
            else:
                self._timeouts.pop(key, None)

    def _reset_oldest_if_all_blocked_locked(
        self,
        candidates: Optional[Sequence[Tuple[str, str]]] = None,
    ) -> Optional[Tuple[str, str]]:
        if not self._entries:
            return None
        pool = (
            [(_norm_provider(p), _norm_model(m)) for p, m in candidates if _norm_provider(p) or _norm_model(m)]
            if candidates
            else list(self._entries.keys())
        )
        if not pool:
            return None
        if all(k in self._entries for k in pool):
            oldest_key = min(
                (k for k in pool if k in self._entries),
                key=lambda k: (self._entries[k][0], self._entries[k][1]),
            )
            self._entries.pop(oldest_key, None)
            return oldest_key
        return None

    def ensure_not_deadlocked(
        self,
        candidates: Optional[Sequence[Tuple[str, str]]] = None,
    ) -> Optional[Tuple[str, str]]:
        """Ensure at least one model in `candidates` (or in the registry) is available."""
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            return self._reset_oldest_if_all_blocked_locked(candidates)

    def is_available(
        self,
        provider: str,
        model: str,
        candidates: Optional[Sequence[Tuple[str, str]]] = None,
    ) -> bool:
        """Return True if `(provider, model)` is healthy (or auto-reopened after cooldown / deadlock reset)."""
        key = (_norm_provider(provider), _norm_model(model))
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            if candidates:
                self._reset_oldest_if_all_blocked_locked(candidates)
            elif len(self._entries) > 1 and key in self._entries:
                # When queried without an explicit candidate pool, check if multiple known models exist
                # and every registered model is currently locked; callers passing `candidates` get exact pool checks.
                pass
            return key not in self._entries

    def select_available(
        self,
        candidates: Sequence[Tuple[str, str]],
        exclude_provider: str = "",
    ) -> Optional[Tuple[str, str]]:
        """Pick the first healthy `(provider, model)` from `candidates` (optionally excluding a provider).

        If every candidate is in cooldown, resets the oldest candidate first so a model is always returned
        when `candidates` has at least one matching entry.
        """
        excl = _norm_provider(exclude_provider)
        filtered = [
            (p, m)
            for p, m in candidates
            if (_norm_provider(p) != excl or not excl) and (_norm_provider(p) or _norm_model(m))
        ]
        if not filtered:
            return None
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            norm_pool = [(_norm_provider(p), _norm_model(m)) for p, m in filtered]
            if all(nk in self._entries for nk in norm_pool):
                self._reset_oldest_if_all_blocked_locked(filtered)
            for orig_p, orig_m in filtered:
                if (_norm_provider(orig_p), _norm_model(orig_m)) not in self._entries:
                    return (orig_p, orig_m)
        return filtered[0]

    def clear(self) -> None:
        """Clear all cooldown entries."""
        with self._lock:
            self._entries.clear()
            self._timeouts.clear()

    def snapshot(self) -> Dict[Tuple[str, str], float]:
        """Return remaining cooldown seconds for currently unhealthy models."""
        with self._lock:
            now = self._clock()
            self._purge_expired_locked(now)
            return {k: round(exp - now, 3) for k, (_m, exp) in self._entries.items()}


GLOBAL_COOLDOWN_REGISTRY = ModelCooldownRegistry()


def discover_configured_candidates(task: str = "fast") -> List[Tuple[str, str]]:
    """Inspect configured providers/models in `.env` following `core/llm.py` priority without network calls."""
    tier = "fast" if task == "fast" else "standard"
    gm_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    or_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()

    gm_env = [m.strip() for m in (os.getenv("GEMINI_MODEL", ""), os.getenv("GEMINI_FALLBACK_MODEL", "")) if m.strip()]
    gm_models = gm_env or list(core_llm.GEMINI_FALLBACK[tier])

    or_env = [m.strip() for m in os.getenv("OPENROUTER_MODELS", "").split(",") if m.strip()]
    or_models = or_env or ["openrouter:free"]

    order = ["gemini", "openrouter"] if core_llm.main_provider() == "gemini" else ["openrouter", "gemini"]
    candidates: List[Tuple[str, str]] = []
    for prov in order:
        if prov == "gemini" and gm_key:
            candidates.extend(("gemini", m) for m in gm_models)
        elif prov == "openrouter" and or_key:
            candidates.extend(("openrouter", m) for m in or_models)

    bcfg = core_llm.backup_config()
    bprov = bcfg.get("provider") or ""
    if bprov and bcfg.get("key"):
        if bprov == "custom" and bcfg.get("model"):
            bmodels = [bcfg["model"]]
        elif bprov == "openai":
            bmodels = list(core_llm.OPENAI_FALLBACK[tier])
        elif bprov == "groq":
            bmodels = list(core_llm.GROQ_FALLBACK[tier])
        elif bprov == "anthropic":
            bmodels = list(core_llm.ANTHROPIC_FALLBACK[tier])
        elif bprov == "gemini":
            bmodels = gm_models
        elif bprov == "openrouter":
            bmodels = or_models
        else:
            bmodels = [bcfg.get("model") or "backup-default"]
        for bm in bmodels:
            pair = (bprov, bm)
            if pair not in candidates:
                candidates.append(pair)
    return candidates


def configured_model_calls(prompt, schema) -> dict:
    """Bind the configured models to single-request calls for the guard."""
    from functools import partial

    candidates = discover_configured_candidates(task="standard")
    if not candidates:
        return {"primary_call": None}

    def bind(provider, model):
        return partial(core_llm.ask_json_once, prompt, schema, provider=provider, model=model)

    provider, model = candidates[0]
    return {
        "primary_call": bind(provider, model),
        "primary_provider": provider,
        "primary_model": model,
        "backup_candidates": [(p, m, bind(p, m)) for p, m in candidates if p != provider],
    }


def _should_cooldown_exception(exc: BaseException) -> bool:
    """Only persistent connection, authentication and throttling failures trip the long cooldown."""
    response = getattr(exc, "response", None)
    status = getattr(exc, "status_code", getattr(response, "status_code", None))
    return bool(
        status in (401, 403, 404, 429)
        or isinstance(exc, ConnectionRefusedError)
        or re.search(r"\b(?:401|403|404|429)\b|invalid (?:api )?key|connection refused",
                     str(exc), re.I)
    )


def _invoke_callable_adapting_kwargs(
    fn: Callable[..., Any],
    *,
    timeout: float,
    disable_thinking: bool,
    provider: str,
    model: str,
) -> Any:
    """Call `fn` passing only the keyword arguments its signature accepts (or `**kwargs`)."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn()

    params = sig.parameters
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    offered = {
        "timeout": timeout,
        "disable_thinking": disable_thinking,
        "provider": provider,
        "model": model,
    }
    accepted = {k: v for k, v in offered.items() if has_var_kw or k in params}
    return fn(**accepted)


def _run_with_hard_timeout(
    fn: Callable[..., Any],
    *,
    timeout_sec: float,
    disable_thinking: bool,
    provider: str,
    model: str,
) -> Any:
    """Execute `fn` in a daemon worker thread so a hung network call never blocks past `timeout_sec`."""
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="speed_guard")
    future = executor.submit(
        _invoke_callable_adapting_kwargs,
        fn,
        timeout=timeout_sec,
        disable_thinking=disable_thinking,
        provider=provider,
        model=model,
    )
    try:
        return future.result(timeout=max(0.001, float(timeout_sec)))
    except FuturesTimeoutError as exc:
        future.cancel()
        raise TimeoutError(f"{provider}/{model} exceeded {timeout_sec:.1f}s hard budget") from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _emit_stage(on_stage_change: Optional[Callable[[str], None]], stage: str) -> None:
    if on_stage_change is not None:
        try:
            on_stage_change(stage)
        except Exception:  # noqa: BLE001 - UI status callback must never abort core execution
            pass


def call_with_speed_guard(
    primary_call: Optional[Callable[..., Any]],
    fallback_fn: Callable[[], Any],
    *,
    backup_call: Optional[Callable[..., Any]] = None,
    backup_candidates: Optional[Sequence[Tuple[str, str, Callable[..., Any]]]] = None,
    primary_provider: str = "gemini",
    primary_model: str = "primary",
    backup_provider: str = "openrouter",
    backup_model: str = "backup",
    tier_timeout_sec: float = DEFAULT_TIER_TIMEOUT_SEC,
    backup_timeout_sec: Optional[float] = None,
    cooldown_sec: int = DEFAULT_COOLDOWN_SEC,
    disable_thinking: bool = True,
    on_stage_change: Optional[Callable[[str], None]] = None,
    registry: Optional[ModelCooldownRegistry] = None,
    reset_if_all_cooling: bool = True,
    clock: Callable[[], float] = time.monotonic,
) -> Tuple[Any, Dict[str, Any]]:
    """Try a primary and a different backup provider before invoking the local fallback."""
    reg = registry if registry is not None else GLOBAL_COOLDOWN_REGISTRY
    t0 = clock()

    # Build the list of backup options from different providers
    prim_prov_norm = _norm_provider(primary_provider)
    resolved_backups: List[Tuple[str, str, Callable[..., Any]]] = []
    if backup_candidates:
        for b_prov, b_mod, b_fn in backup_candidates:
            if b_fn is not None and (_norm_provider(b_prov) != prim_prov_norm or not prim_prov_norm):
                resolved_backups.append((b_prov, b_mod, b_fn))
    if backup_call is not None:
        b_prov = backup_provider
        if _norm_provider(b_prov) == prim_prov_norm and prim_prov_norm:
            b_prov = f"{backup_provider}_backup"
        resolved_backups.append((b_prov, backup_model, backup_call))

    # Candidate pool for deadlock prevention (only when no Tier-3 fallback were possible, wait:
    # `ModelCooldownRegistry` guarantees if ALL tracked models are in cooldown, the oldest resets!)
    all_pairs: List[Tuple[str, str]] = []
    if primary_call is not None:
        all_pairs.append((primary_provider, primary_model))
    for b_prov, b_mod, _ in resolved_backups:
        all_pairs.append((b_prov, b_mod))
    if all_pairs and reset_if_all_cooling:
        reg.ensure_not_deadlocked(all_pairs)

    # ------------------------------ Tier 1: Primary
    if primary_call is not None and reg.is_available(primary_provider, primary_model):
        _emit_stage(on_stage_change, STAGE_PRIMARY)
        try:
            res = _run_with_hard_timeout(
                primary_call,
                timeout_sec=tier_timeout_sec,
                disable_thinking=disable_thinking,
                provider=primary_provider,
                model=primary_model,
            )
            reg.record_attempt(primary_provider, primary_model, None, cooldown_sec)
            elapsed = round(max(0.0, clock() - t0), 4)
            return res, {
                "tier": "primary",
                "elapsed_sec": elapsed,
                "provider": primary_provider,
                "model": primary_model,
            }
        except Exception as exc:  # noqa: BLE001
            reg.record_attempt(primary_provider, primary_model, exc, cooldown_sec)

    # ------------------------------ Tier 2: Backup provider
    chosen_backup: Optional[Tuple[str, str, Callable[..., Any]]] = None
    for b_prov, b_mod, b_fn in resolved_backups:
        if reg.is_available(b_prov, b_mod):
            chosen_backup = (b_prov, b_mod, b_fn)
            break

    if chosen_backup is not None:
        b_prov, b_mod, b_fn = chosen_backup
        _emit_stage(on_stage_change, STAGE_BACKUP)
        try:
            res = _run_with_hard_timeout(
                b_fn,
                timeout_sec=backup_timeout_sec if backup_timeout_sec is not None else tier_timeout_sec,
                disable_thinking=disable_thinking,
                provider=b_prov,
                model=b_mod,
            )
            reg.record_attempt(b_prov, b_mod, None, cooldown_sec)
            elapsed = round(max(0.0, clock() - t0), 4)
            return res, {
                "tier": "backup",
                "elapsed_sec": elapsed,
                "provider": b_prov,
                "model": b_mod,
            }
        except Exception as exc:  # noqa: BLE001
            reg.record_attempt(b_prov, b_mod, exc, cooldown_sec)

    # ------------------------------ Tier 3: Local fallback
    _emit_stage(on_stage_change, STAGE_FALLBACK)
    res = fallback_fn()
    elapsed = round(max(0.0, clock() - t0), 4)
    return res, {
        "tier": "dynamic_fallback",
        "elapsed_sec": elapsed,
        "provider": "local",
        "model": "0-token-fallback",
    }


# ==============================================================================
# 2. Input Classifier & Dynamic Concept Discovery from OpenAlex (Section 1)
# ==============================================================================

# Vietnamese diacritic characters (precomposed NFC + combining marks + đ/Đ)
_VI_CHARS = frozenset(
    "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợ"
    "ùúủũụưừứửữựỳýỷỹỵđ"
    "ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢ"
    "ÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ"
)
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")

# Common unaccented Vietnamese function/sentence words so unaccented Vietnamese descriptions
# (e.g. "em muon nghien cuu ve nhan vien nghi viec") are still routed through semantic AI.
_VI_UNACCENTED_MARKERS = frozenset({
    "nghien", "cuu", "nhan", "vien", "doanh", "nghiep", "khach", "hang",
    "anh", "huong", "tac", "dong", "giua", "cua", "nhung", "trong",
    "viec", "nghi", "muon", "tim", "hieu", "bai", "bao", "chuyen",
    "nganh", "quan", "tri", "du", "lich", "nguoi", "tieu", "dung",
    "toi", "thay", "minh", "chung", "dang", "nhieu", "lam", "nao",
})

# Conversational / descriptive English sentence starters or verbs that indicate natural prose, not a keyword query
_EN_PROSE_WORDS = frozenset({
    "i", "we", "my", "want", "would", "like", "study", "explore", "investigate",
    "how", "why", "what", "when", "where", "does", "do", "can", "could", "should",
    "help", "find", "papers", "about", "looking", "interested", "understand",
    "explain", "whether",
})

_BOOLEAN_OP_RE = re.compile(r"\b(?:AND|OR)\b")

# words that end a search phrase when an English sentence is cut into queries without any model
_PHRASE_GAPS = _EN_PROSE_WORDS | frozenset(
    "a an and or the of in on at to for from with without by as is are was were be been being am it its this that "
    "these those their there they them he she you your our us me if but so than then not no nor into onto over under "
    "between among toward towards during after before because while will may might must has have had did done get "
    "gets make makes affect affects affected influence influences influenced impact impacts lead leads use uses "
    "using avoid avoids resist resists accept accepts want wants need needs new research directions topic topics "
    "suggest recommend journal journals articles article paper literature review key some more most which who whom "
    "whose some any each both very also relationship effect effects role see know look".split())


def _has_vietnamese_diacritics(text: str) -> bool:
    nfc = unicodedata.normalize("NFC", text)
    if any(ch in _VI_CHARS for ch in nfc):
        return True
    nfd = unicodedata.normalize("NFD", text)
    return any(unicodedata.combining(ch) for ch in nfd if "\u0300" <= ch <= "\u036f")


def _looks_like_vietnamese(text: str) -> bool:
    if _has_vietnamese_diacritics(text):
        return True
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if len(words) >= 2:
        hits = sum(1 for w in words if w in _VI_UNACCENTED_MARKERS)
        if hits >= 2:
            return True
    return False


def is_ready_search_query(user_input: str) -> bool:
    """Return True ONLY when `user_input` is already a structured English search query.

    Rules:
      - Any Vietnamese sentence/phrase (short or long, accented or clear unaccented markers) -> `False`.
      - Any CJK text -> `False`.
      - Empty / punctuation-only -> `False`.
      - Structured Boolean query containing uppercase `AND` / `OR` (without Vietnamese/CJK and <= 18 words) -> `True`.
      - Short English keyword phrase (`<= 6` words, no Vietnamese diacritics, not a natural question/sentence) -> `True`.
    """
    raw = (user_input or "").strip()
    if not re.search(r"[A-Za-z]", raw):
        return False
    if _looks_like_vietnamese(raw) or _CJK_RE.search(raw):
        return False
    if "?" in raw:
        return False

    # Strip quotes and parentheses for word tokenization
    cleaned_for_words = re.sub(r'["()+,;/\-]+', " ", raw)
    words = [w for w in cleaned_for_words.split() if w]
    if not words:
        return False

    # Must be ASCII / Latin English characters
    if any(ord(ch) > 127 for ch in raw):
        return False

    # Structured Boolean query (e.g. `quiet quitting AND Gen Z`, `"remote work" OR telework`)
    if _BOOLEAN_OP_RE.search(raw):
        non_op = [w for w in words if w not in ("AND", "OR", "NOT")]
        if 2 <= len(non_op) <= 16:
            return True
        return False

    # Short English keyword phrase (<= 6 words), excluding conversational prose
    if len(words) <= 6:
        low_words = [w.lower().strip(".,:!?'") for w in words]
        # Reject conversational starters ("I want to...", "How does...", "Papers about...")
        if low_words[0] in _EN_PROSE_WORDS:
            return False
        prose_hits = sum(1 for w in low_words if w in _EN_PROSE_WORDS)
        if prose_hits >= 2:
            return False
        return True

    return False


# Broad cross-domain Vietnamese -> English seed glosses used ONLY to build OpenAlex search seeds
# so OpenAlex's own live corpus reveals the real academic `topics` / `concepts` / `keywords`.
_VI_PHRASE_SEEDS: Tuple[Tuple[str, str], ...] = (
    # Work, HR & Organizational Behavior
    ("nghỉ việc trong im lặng", "quiet quitting"),
    ("rời bỏ công việc", "turnover intention"),
    ("ý định nghỉ việc", "turnover intention"),
    ("nghỉ việc", "employee turnover"),
    ("kiệt sức", "burnout"),
    ("gắn kết nhân viên", "employee engagement"),
    ("sự gắn kết", "work engagement"),
    ("hài lòng công việc", "job satisfaction"),
    ("công bằng tổ chức", "organizational justice"),
    ("văn hóa doanh nghiệp", "organizational culture"),
    ("lãnh đạo", "leadership"),
    ("nhân sự", "human resource"),
    ("nhân viên", "employees"),
    ("người lao động", "workers"),
    ("làm việc từ xa", "remote work"),
    ("làm thêm giờ", "overwork"),
    ("cân bằng công việc", "work life balance"),
    ("động lực làm việc", "work motivation"),
    ("hiệu suất làm việc", "job performance"),
    ("sức khỏe tinh thần", "mental health"),
    ("căng thẳng", "stress"),
    # Marketing, Consumer, E-commerce & Tourism
    ("du lịch tâm linh", "spiritual tourism"),
    ("du lịch bền vững", "sustainable tourism"),
    ("du lịch", "tourism"),
    ("ý định mua lại", "repurchase intention"),
    ("ý định mua", "purchase intention"),
    ("hành vi mua", "consumer behavior"),
    ("người tiêu dùng", "consumer behavior"),
    ("khách hàng", "customer"),
    ("lòng trung thành", "customer loyalty"),
    ("trải nghiệm khách hàng", "customer experience"),
    ("truyền miệng", "word of mouth"),
    ("thương mại điện tử", "e-commerce"),
    ("mua sắm trực tuyến", "online shopping"),
    ("trả hàng", "product return"),
    ("mạng xã hội", "social media"),
    ("thương hiệu", "brand"),
    ("niềm tin", "trust"),
    ("rủi ro cảm nhận", "perceived risk"),
    # Technology, AI, Finance, Education, Sustainability & Healthcare
    ("trí tuệ nhân tạo", "artificial intelligence"),
    ("chuyển đổi số", "digital transformation"),
    ("chuỗi cung ứng", "supply chain"),
    ("phát triển bền vững", "sustainability"),
    ("trách nhiệm xã hội", "corporate social responsibility"),
    ("kinh tế tuần hoàn", "circular economy"),
    ("tài chính xanh", "green finance"),
    ("ngân hàng", "banking"),
    ("doanh nghiệp nhỏ và vừa", "SMEs"),
    ("doanh nghiệp", "firms"),
    ("khởi nghiệp", "entrepreneurship"),
    ("đổi mới sáng tạo", "innovation"),
    ("sinh viên", "university students"),
    ("giáo dục đại học", "higher education"),
    ("giáo dục", "education"),
    ("bệnh viện", "hospital"),
    ("y tế", "healthcare"),
    ("thế hệ trẻ", "young generation"),
    ("giới trẻ", "young adults"),
)

_GENERIC_CONCEPT_BLACKLIST = frozenset({
    "computer science", "psychology", "business", "medicine", "sociology",
    "economics", "political science", "geography", "biology", "engineering",
    "mathematics", "philosophy", "art", "history", "law", "physics", "chemistry",
    "materials science", "environmental science", "humanities", "social science",
    "general", "article", "study", "research",
})


def search_acronyms(text: str) -> List[str]:
    return list(dict.fromkeys(
        word for word in re.findall(r"\b[A-Z]{2,6}\b", text)
        if word not in {"AND", "OR", "NOT"}
    ))


def sanitize_search_queries(queries, *, min_words: int = 1, expanded: bool = False) -> List[str]:
    clean = []
    seen = set()
    for query in queries:
        query = query.strip()
        words = [word for word in re.findall(r"[A-Za-z]+", query.lower()) if word not in {"and", "or", "not"}]
        acronyms = search_acronyms(query)
        if (len(words) < min_words or _has_vietnamese_diacritics(query) or _CJK_RE.search(query)
                or set(words) & {"tinh", "sinh", "khong", "hoc", "muon", "ngan", "nguoi", "hien", "tuong"}
                or _looks_like_vietnamese(query) or (acronyms and (expanded or len(words) == 1))):
            continue
        if query.casefold() not in seen:
            seen.add(query.casefold())
            clean.append(query)
    return clean


def sentence_queries(idea: str, limit: int = 3) -> List[str]:
    """Search phrases cut out of an English sentence at its function words, for use without an AI key (FB-142).
    Only the user's own words, nothing translated; [] for Vietnamese or Chinese input."""
    raw = (idea or "").strip()
    if not raw or _looks_like_vietnamese(raw) or _CJK_RE.search(raw) or any(ord(c) > 127 and c.isalpha() for c in raw):
        return []
    chunks: List[List[str]] = [[]]
    for token in re.findall(r"[A-Za-z][A-Za-z\-]*|[.,;:?!()]", raw):
        if token.lower() in _PHRASE_GAPS or not token[0].isalpha():
            chunks.append([])
        else:
            chunks[-1].append(token)
    chunks = [c for c in chunks if c]
    out = [" ".join(c[:4]) for c in chunks if len(c) >= 2]
    if len(out) < 2:
        out += [word for c in chunks for word in c if len(word) >= 6 and word not in out]
    return list(dict.fromkeys(out))[:limit]


def build_seed_queries_from_input(user_input: str) -> List[str]:
    """Propose local seeds from known phrases and explicit English terms."""
    raw = unicodedata.normalize("NFC", (user_input or "").strip())
    low = raw.lower()
    folded = "".join(c for c in unicodedata.normalize("NFD", low.replace("?", "d"))
                     if not unicodedata.combining(c))
    # Match complete phrases. Never transliterate unknown Vietnamese fragments into seeds.
    seeds = []
    if "OIA" in search_acronyms(raw) and re.search(r"scholarship|international student|hoc bong|du hoc sinh", folded):
        seeds.append("Office of International Affairs")
    if re.search(r"giai ngan|disbursement", folded) and re.search(r"hoc bong|scholarship", folded):
        seeds.append("scholarship disbursement delay")
    if "suc khoe tinh than" in folded and "du hoc sinh" in folded:
        seeds.append("international student mental health")
    for vi_phrase, en_seed in _VI_PHRASE_SEEDS:
        if re.search(r"(?<!\w)" + re.escape(vi_phrase) + r"(?!\w)", low):
            seeds.append(en_seed)
    english = sanitize_search_queries([raw], min_words=2) if is_ready_search_query(raw) else []
    explicit = re.findall(r'"([^"]+)"|\b(Gen [XYZ])\b', raw)
    terms = sanitize_search_queries([a or b for a, b in explicit])
    if terms and seeds:
        seeds.insert(0, f"{terms[0]} {seeds[0]}")
    return sanitize_search_queries([*english, *seeds])[:3]


def _extract_work_concepts(work: Dict[str, Any]) -> List[Tuple[str, float]]:
    """Extract `(display_name, weight)` from an OpenAlex work's `topics`, `concepts`, and `keywords`."""
    found: List[Tuple[str, float]] = []

    for topic in work.get("topics") or []:
        if isinstance(topic, dict):
            name = (topic.get("display_name") or topic.get("name") or "").strip()
            score = float(topic.get("score") if isinstance(topic.get("score"), (int, float)) else 1.0)
            if name:
                found.append((name, 1.25 * max(0.2, score)))
            # Subfield can also carry clean academic framing if specific enough
            sub = topic.get("subfield")
            if isinstance(sub, dict) and sub.get("display_name"):
                found.append((str(sub["display_name"]).strip(), 0.45))
        elif isinstance(topic, str) and topic.strip():
            found.append((topic.strip(), 1.0))

    for kw in work.get("keywords") or []:
        if isinstance(kw, dict):
            name = (kw.get("display_name") or kw.get("keyword") or kw.get("name") or "").strip()
            score = float(kw.get("score") if isinstance(kw.get("score"), (int, float)) else 0.9)
            if name:
                found.append((name, 1.15 * max(0.2, score)))
        elif isinstance(kw, str) and kw.strip():
            found.append((kw.strip(), 1.0))

    for concept in work.get("concepts") or []:
        if isinstance(concept, dict):
            name = (concept.get("display_name") or concept.get("name") or "").strip()
            level = concept.get("level")
            # Level 0 broad disciplines ("Psychology", "Business") are down-weighted / filtered
            if isinstance(level, int) and level == 0:
                continue
            score = float(concept.get("score") if isinstance(concept.get("score"), (int, float)) else 0.8)
            if name:
                found.append((name, 1.0 * max(0.2, score)))
        elif isinstance(concept, str) and concept.strip():
            found.append((concept.strip(), 0.9))

    return found


def _title_case_concept(name: str) -> str:
    clean = " ".join((name or "").split()).strip(" .,;:-")
    if not clean:
        return ""
    # Preserve existing mixed/upper casing (e.g. "PLS-SEM", "Gen Z", "Organizational Justice")
    if any(ch.isupper() for ch in clean):
        return clean
    small = {"of", "in", "and", "or", "for", "to", "on", "at", "by", "with"}
    parts = clean.split()
    return " ".join(w if (idx > 0 and w in small) else w.capitalize() for idx, w in enumerate(parts))


def _call_openalex_search_fn(
    openalex_search_fn: Callable[..., Any],
    seed_queries: List[str],
    limit: int,
    timeout_sec: float,
) -> List[Dict[str, Any]]:
    """Invoke `openalex_search_fn` with hard timeout and flexible signature support."""

    def _run() -> List[Dict[str, Any]]:
        try:
            sig = inspect.signature(openalex_search_fn)
            params = sig.parameters
            has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        except (TypeError, ValueError):
            params, has_kw = {}, False

        collected: List[Dict[str, Any]] = []
        # Check if the search fn accepts a list of queries at once or a single query string
        first_param = next(iter(params.values()), None)
        first_name = first_param.name if first_param else ""

        if first_name in ("queries", "seed_queries"):
            kwargs: Dict[str, Any] = {}
            if "limit" in params or has_kw:
                kwargs["limit"] = limit
            if "timeout" in params or has_kw:
                kwargs["timeout"] = timeout_sec
            elif "timeout_sec" in params:
                kwargs["timeout_sec"] = timeout_sec
            raw_res = openalex_search_fn(seed_queries, **kwargs)
            if isinstance(raw_res, dict):
                collected.extend(raw_res.get("results") or raw_res.get("rows") or [])
            elif isinstance(raw_res, list):
                collected.extend(raw_res)
        else:
            for q in seed_queries:
                kwargs = {}
                if "limit" in params or has_kw:
                    kwargs["limit"] = limit
                elif "per_page" in params:
                    kwargs["per_page"] = limit
                if "timeout" in params or has_kw:
                    kwargs["timeout"] = timeout_sec
                elif "timeout_sec" in params:
                    kwargs["timeout_sec"] = timeout_sec
                if "sort" in params:
                    kwargs["sort"] = "cited_by_count:desc"
                raw_res = openalex_search_fn(q, **kwargs)
                if isinstance(raw_res, dict):
                    collected.extend(raw_res.get("results") or raw_res.get("rows") or [])
                elif isinstance(raw_res, list):
                    collected.extend(raw_res)
        return collected

    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oa_dynamic")
    fut = executor.submit(_run)
    try:
        works = fut.result(timeout=max(0.05, float(timeout_sec)))
    except Exception:  # noqa: BLE001 - graceful degradation on timeout / network failure
        fut.cancel()
        works = []
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    # Deduplicate by id / doi / title and take Top 15 highest-cited papers
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for w in works or []:
        if not isinstance(w, dict):
            continue
        key = (
            w.get("id")
            or w.get("openalex_id")
            or w.get("doi")
            or (w.get("title") or w.get("display_name") or "").strip().lower()
        )
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        deduped.append(w)

    deduped.sort(key=lambda w: int(w.get("cited_by_count") or 0), reverse=True)
    return deduped[:limit]


def _format_alvin_notes(concepts: List[str], seed_queries: List[str]) -> Dict[str, str]:
    preview = ", ".join(concepts[:6]) if concepts else ", ".join(seed_queries[:3])
    vi_note = (
        f"Từ các bài báo trích dẫn cao trên OpenAlex sát với mô tả của bạn, Alvin phát hiện các hướng khái niệm "
        f"& biến số nổi bật: {preview}. Bạn muốn chọn hướng nào để nhóm đào sâu tiếp?"
    )
    en_note = (
        f"From highly cited OpenAlex papers matching your idea, Alvin discovered these prominent academic concepts "
        f"& variable directions: {preview}. Which direction would you like to explore further?"
    )
    zh_note = (
        f"根據 OpenAlex 上與您描述相關的高被引論文，Alvin 發掘出以下熱門學術概念與變項方向："
        f"{preview}。您想選擇哪個方向進一步深入探討？"
    )
    return {
        "vi": vi_note,
        "en": en_note,
        "zh": zh_note,
        "zh-TW": zh_note,
        "繁體中文": zh_note,
    }


def discover_dynamic_concepts_from_openalex(
    user_input: str,
    openalex_search_fn: Callable[..., Any],
    timeout_sec: float = 6.0,
    lang: Optional[str] = None,
) -> Dict[str, Any]:
    """Dynamically discover academic concepts from Top-15 cited OpenAlex papers without hard-locking keywords.

    Steps:
      1. Extract 2-3 broad English seed queries from the Vietnamese / mixed input (preserving English terms/numbers).
      2. Fetch up to Top 15 most-cited papers via `openalex_search_fn` within `timeout_sec` (default 6.0s).
      3. Aggregate & rank `topics`, `concepts`, and `keywords` across those real papers to produce:
         - `discovered_concepts`: Top 6-8 prominent academic concepts.
         - `suggested_queries`: 3 search queries combining the newly discovered concepts for MiMi/Leo.
         - `alvin_discovery_note`: dict with `"vi"`, `"en"`, `"zh"` / `"繁體中文"` (or string if `lang` is specified,
           while `alvin_discovery_notes` always holds all 3 languages).
    """
    seed_queries = build_seed_queries_from_input(user_input)
    top_works = _call_openalex_search_fn(openalex_search_fn, seed_queries, limit=15, timeout_sec=timeout_sec)

    freq_counts: Counter = Counter()
    weighted_scores: Dict[str, float] = {}
    canonical_name: Dict[str, str] = {}

    for rank_idx, work in enumerate(top_works):
        cites = max(0, int(work.get("cited_by_count") or 0))
        cite_boost = 1.0 + min(0.6, math.log1p(cites) / 15.0)
        seen_in_work = set()
        for raw_name, weight in _extract_work_concepts(work):
            norm = " ".join(raw_name.lower().split())
            if not norm or len(norm) < 2 or norm in _GENERIC_CONCEPT_BLACKLIST:
                continue
            if norm not in canonical_name:
                canonical_name[norm] = _title_case_concept(raw_name)
            if norm not in seen_in_work:
                freq_counts[norm] += 1
                seen_in_work.add(norm)
            # Slight rank tie-breaker for higher-cited papers
            weighted_scores[norm] = weighted_scores.get(norm, 0.0) + (weight * cite_boost) - (rank_idx * 0.001)

    ranked_keys = sorted(
        freq_counts.keys(),
        key=lambda k: (freq_counts[k], weighted_scores.get(k, 0.0)),
        reverse=True,
    )
    discovered_concepts = [canonical_name[k] for k in ranked_keys[:8]]

    # Fallback if OpenAlex returned 0 papers or papers lacked topic/concept metadata
    if not discovered_concepts:
        discovered_concepts = [_title_case_concept(q) for q in seed_queries if _title_case_concept(q)]

    # Build 3 suggested queries combining the discovered concepts
    def _q_fmt(term: str) -> str:
        t = term.strip()
        return f'"{t}"' if " " in t else t

    suggested_queries: List[str] = []
    if len(discovered_concepts) >= 4:
        suggested_queries = [
            f"{_q_fmt(discovered_concepts[0])} AND {_q_fmt(discovered_concepts[1])}",
            f"{_q_fmt(discovered_concepts[0])} AND {_q_fmt(discovered_concepts[2])}",
            f"{_q_fmt(discovered_concepts[1])} AND {_q_fmt(discovered_concepts[3])}",
        ]
    elif len(discovered_concepts) == 3:
        suggested_queries = [
            f"{_q_fmt(discovered_concepts[0])} AND {_q_fmt(discovered_concepts[1])}",
            f"{_q_fmt(discovered_concepts[0])} AND {_q_fmt(discovered_concepts[2])}",
            f"{_q_fmt(discovered_concepts[1])} AND {_q_fmt(discovered_concepts[2])}",
        ]
    elif len(discovered_concepts) == 2:
        suggested_queries = [
            f"{_q_fmt(discovered_concepts[0])} AND {_q_fmt(discovered_concepts[1])}",
            _q_fmt(discovered_concepts[0]),
            _q_fmt(discovered_concepts[1]),
        ]
    elif len(discovered_concepts) == 1:
        suggested_queries = [
            _q_fmt(discovered_concepts[0]),
            *seed_queries[:2],
        ][:3]
    else:
        suggested_queries = list(seed_queries[:3])

    # Ensure exactly up to 3 distinct non-empty suggested queries
    dedup_suggested: List[str] = []
    for sq in [*suggested_queries, *seed_queries]:
        if sq and sq.lower() not in {x.lower() for x in dedup_suggested}:
            dedup_suggested.append(sq)
        if len(dedup_suggested) >= 3:
            break

    notes_by_lang = _format_alvin_notes(discovered_concepts, seed_queries)
    if lang:
        norm_lang = lang.strip()
        if norm_lang.lower().startswith("vi") or "việt" in norm_lang.lower():
            note_out: Any = notes_by_lang["vi"]
        elif norm_lang.lower().startswith("zh") or "繁" in norm_lang or "中" in norm_lang:
            note_out = notes_by_lang["zh"]
        elif norm_lang.lower().startswith("en"):
            note_out = notes_by_lang["en"]
        else:
            note_out = notes_by_lang
    else:
        note_out = notes_by_lang

    return {
        "seed_queries": seed_queries,
        "papers_analyzed": len(top_works),
        "discovered_concepts": discovered_concepts,
        "suggested_queries": dedup_suggested,
        "alvin_discovery_note": note_out,
        "alvin_discovery_notes": notes_by_lang,
    }


# ==============================================================================
# 3. 0-Token Fallback for Bella · Editor (Section 3 Key Paper Reader)
# ==============================================================================

_READER_SYNONYM_GROUPS: Tuple[Tuple[str, ...], ...] = (
    ("giả thuyết", "hypothesis", "hypotheses", "h1", "h2", "h3", "propose", "posit", "predict", "假設", "研究假設"),
    (
        "phương pháp", "method", "methods", "methodology", "sample", "survey", "participants",
        "data", "regression", "pls", "sem", "spss", "anova", "interview", "experiment", "方法", "研究方法",
    ),
    (
        "hạn chế", "limitation", "limitations", "future research", "future direction",
        "avenue", "caveat", "shortcoming", "限制", "研究限制", "未來研究",
    ),
    (
        "biến", "variable", "variables", "mediator", "mediation", "moderator", "moderation",
        "independent", "dependent", "construct", "measure", "scale", "變項", "變數",
    ),
    (
        "kết quả", "finding", "findings", "result", "results", "significant", "supported",
        "effect", "impact", "relationship", "p <", "p<", "beta", "結果", "研究結果",
    ),
    (
        "lý thuyết", "theory", "theoretical", "framework", "model", "lens", "perspective",
        "자원", "理論", "理論架構",
    ),
    (
        "bối cảnh", "context", "country", "industry", "sector", "setting", "vietnam",
        "情境", "研究情境",
    ),
)

_TOKEN_RE = re.compile(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|\n{2,}")

_FALLBACK_SUMMARIES = {
    "vi": "Trích nhanh từ trang {page} (dự phòng 0-token cho cột «{col}» — sẵn sàng duyệt hoặc chỉnh tay).",
    "en": "Fast excerpt from p.{page} (0-token fallback for '{col}' — ready to approve or edit).",
    "zh": "快速摘錄自第 {page} 頁（「{col}」零 Token 備援草稿，可直接核准或手動修改）。",
}
_FALLBACK_EMPTY = {
    "vi": "Không có nội dung trang PDF để trích đoạn tự động.",
    "en": "No PDF page text available for fast extraction.",
    "zh": "沒有可供快速摘錄的 PDF 頁面文字。",
}


def _tokenize_unicode(text: str) -> List[str]:
    normalized = unicodedata.normalize("NFC", text or "").casefold()
    return _TOKEN_RE.findall(normalized)


def _norm_lang_key(lang: str) -> str:
    low = (lang or "vi").strip().lower()
    if low.startswith("zh") or "繁" in low or "中" in low:
        return "zh"
    if low.startswith("en"):
        return "en"
    return "vi"


def _expand_column_keywords(column_name: str, ai_hint: str) -> set:
    raw_query = f"{column_name or ''} {ai_hint or ''}"
    tokens = _tokenize_unicode(raw_query)
    joined = " " + " ".join(tokens) + " "
    expanded = {t for t in tokens if len(t) > 1 or "\u3400" <= t <= "\u9fff"}
    for group in _READER_SYNONYM_GROUPS:
        if any(f" {' '.join(_tokenize_unicode(term))} " in joined for term in group):
            for term in group:
                expanded.update(_tokenize_unicode(term))
    return expanded


def _split_passages(page_text: str) -> List[str]:
    text = " ".join((page_text or "").split())
    if not text:
        return []
    raw_sents = [s.strip() for s in _SENT_SPLIT_RE.split(text) if s and s.strip()]
    if not raw_sents:
        return [text[:450]]

    # Group very short fragments with their neighbor so evidence quotes remain meaningful
    merged: List[str] = []
    buf = ""
    for sent in raw_sents:
        if not buf:
            buf = sent
        elif len(buf) < 55:
            buf = f"{buf} {sent}"
        else:
            merged.append(buf)
            buf = sent
    if buf:
        merged.append(buf)
    return merged


def extract_fast_column_fallback(
    pages: List[Dict[str, Any]],
    column_name: str,
    ai_hint: str = "",
    lang: str = "vi",
) -> Dict[str, Any]:
    """0-token deterministic passage extractor for `Bella · Editor` in Section 3.

    Scans MiMi's selected evidence `pages` (`[{"page_num": int, "text": str}, ...]`), scores
    sentences and contiguous 2-sentence windows against `column_name + ai_hint` (with multilingual
    academic synonyms), and returns Bella's exact JSON shape:
        `{"summary", "draft_text", "page_num", "evidence_quote", "is_fast_fallback": True}`
    with `(p.X)` cited directly in `draft_text`.
    """
    lang_key = _norm_lang_key(lang)
    valid_pages = [
        p for p in (pages or [])
        if isinstance(p, dict) and str(p.get("text") or "").strip()
    ]
    if not valid_pages:
        first_page_num = None
        if pages and isinstance(pages[0], dict):
            pn = pages[0].get("page_num")
            first_page_num = pn if isinstance(pn, int) and pn > 0 else None
        msg = _FALLBACK_EMPTY[lang_key]
        return {
            "summary": msg,
            "draft_text": msg,
            "page_num": first_page_num,
            "evidence_quote": "",
            "is_fast_fallback": True,
        }

    keywords = _expand_column_keywords(column_name, ai_hint)
    # Build IDF weights across all candidate passages
    candidates: List[Tuple[int, int, str, Counter]] = []  # (page_num, order_idx, passage, term_counts)
    order_counter = 0
    for page in valid_pages:
        raw_pn = page.get("page_num") if "page_num" in page else page.get("page")
        page_num = int(raw_pn) if isinstance(raw_pn, int) and raw_pn > 0 else 1
        sents = _split_passages(str(page.get("text") or ""))
        for idx, sent in enumerate(sents):
            candidates.append((page_num, order_counter, sent, Counter(_tokenize_unicode(sent))))
            order_counter += 1
            # Also evaluate 2-sentence windows when adjacent sentences together cover more column keywords
            if idx + 1 < len(sents) and len(sent) + len(sents[idx + 1]) <= 520:
                window = f"{sent} {sents[idx + 1]}"
                candidates.append((page_num, order_counter, window, Counter(_tokenize_unicode(window))))
                order_counter += 1

    n_docs = len(candidates) or 1
    avg_len = sum(sum(c.values()) for _, _, _, c in candidates) / n_docs or 1.0
    idf: Dict[str, float] = {}
    for kw in keywords:
        df = sum(1 for _, _, _, c in candidates if kw in c)
        idf[kw] = math.log1p((n_docs - df + 0.5) / (df + 0.5)) + 0.25

    best_score = -1.0
    best_page = candidates[0][0]
    best_passage = candidates[0][2]

    for page_num, ord_idx, passage, counts in candidates:
        doc_len = sum(counts.values()) or 1
        norm = 1.2 * (0.25 + 0.75 * doc_len / avg_len)
        bm25 = 0.0
        distinct_hits = 0
        for kw, weight in idf.items():
            tf = counts.get(kw, 0)
            if tf:
                distinct_hits += 1
                bm25 += weight * (tf * 2.2) / (tf + norm)
        # Prefer passages hitting multiple distinct keywords; slight preference for concise single sentences on ties
        coverage_bonus = distinct_hits * 0.45
        conciseness = -0.05 if len(passage) > 320 else 0.0
        score = bm25 + coverage_bonus + conciseness - (ord_idx * 1e-6)
        if score > best_score:
            best_score = score
            best_page = page_num
            best_passage = passage

    quote = best_passage.strip()
    if len(quote) > 480:
        quote = quote[:477].rstrip() + "..."

    draft_text = f"{quote} (p.{best_page})"
    summary = _FALLBACK_SUMMARIES[lang_key].format(page=best_page, col=column_name or "Column")

    return {
        "summary": summary,
        "draft_text": draft_text,
        "page_num": best_page,
        "evidence_quote": quote,
        "is_fast_fallback": True,
    }
