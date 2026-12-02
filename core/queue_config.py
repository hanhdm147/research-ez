# core/queue_config.py
"""Load and validate config/queue_limits.yaml for the background extraction queue.

The worker refuses to start when the file is invalid. In particular, with
`strict_free_only_guard: true` every model id must end in ':free' or be the Free Models
Router 'openrouter/free', so the queue can never call a paid model by mistake.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import yaml  # PyYAML, installed with langchain-core (see requirements.txt)

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "queue_limits.yaml"
FREE_ROUTER_ID = "openrouter/free"


class QueueConfigError(ValueError):
    """The queue configuration is invalid; the worker must not start."""


@dataclass
class ModelSpec:
    id: str
    role: str = ""
    min_context_tokens: int = 0
    request_timeout_sec: float = 90.0


@dataclass
class QueueConfig:
    raw: Dict[str, Any]
    profile_name: str
    rpm_hard_limit: int
    rpm_soft_cap: int
    rpd_hard_limit: int
    rpd_soft_cap: int
    min_interval_sec: float
    daily_reset_hour: int
    daily_reset_minute: int
    daily_reset_jitter: Sequence[float]
    chain: List[ModelSpec] = field(default_factory=list)

    # shortcuts into the raw tree -------------------------------------------------
    def section(self, *path: str) -> Dict[str, Any]:
        node: Any = self.raw
        for p in path:
            node = (node or {}).get(p, {})
        return node or {}

    @property
    def lease_sec(self) -> float:
        return float(self.section("concurrency_and_lease").get("chunk_lease_duration_sec", 300))

    @property
    def retry(self) -> Dict[str, Any]:
        return self.section("retry_policy")

    @property
    def cooldowns(self) -> Dict[str, Any]:
        return self.section("model_routing", "model_cooldowns")

    def backoff(self, name: str) -> Dict[str, Any]:
        return self.section("retry_policy", "backoff_profiles", name)

    @property
    def non_recoverable(self) -> List[str]:
        return list(self.section("retry_policy", "error_classification")
                    .get("non_recoverable_to_dead_letter", []))

    @property
    def hints(self) -> Dict[str, Any]:
        return self.section("retry_policy", "error_hints")


def is_free_model(model_id: str) -> bool:
    return model_id.endswith(":free") or model_id == FREE_ROUTER_ID


def _need(d: Dict[str, Any], key: str, where: str) -> Any:
    if key not in d:
        raise QueueConfigError(f"missing '{key}' in {where}")
    return d[key]


def models_from_env(env_value: Optional[str] = None) -> List[str]:
    """Models chosen in the app sidebar (OPENROUTER_MODELS, comma-separated)."""
    value = os.getenv("OPENROUTER_MODELS", "") if env_value is None else env_value
    return [m.strip() for m in value.split(",") if m.strip()]


def build_config(raw: Dict[str, Any], sidebar_models: Optional[List[str]] = None) -> QueueConfig:
    if not isinstance(raw, dict):
        raise QueueConfigError("queue config must be a mapping")
    acct = _need(raw, "openrouter_account", "root")
    name = _need(acct, "active_profile", "openrouter_account")
    profiles = _need(acct, "profiles", "openrouter_account")
    if name not in profiles:
        raise QueueConfigError(f"active_profile '{name}' is not defined in profiles")
    p = profiles[name]
    rpm_hard, rpm_soft = int(_need(p, "rpm_hard_limit", name)), int(_need(p, "rpm_soft_cap", name))
    rpd_hard, rpd_soft = int(_need(p, "rpd_hard_limit", name)), int(_need(p, "rpd_soft_cap", name))
    if not (0 < rpm_soft <= rpm_hard) or not (0 < rpd_soft <= rpd_hard):
        raise QueueConfigError("soft caps must be > 0 and not above the hard limits")

    routing = raw.get("model_routing") or {}
    chain: List[ModelSpec] = []
    for m in routing.get("primary_chain") or []:
        if not isinstance(m, dict) or not m.get("id"):
            raise QueueConfigError("every primary_chain entry needs an 'id'")
        chain.append(ModelSpec(str(m["id"]).strip(), m.get("role", ""),
                               int(m.get("min_context_tokens", 0)),
                               float(m.get("request_timeout_sec", 90))))
    if not chain:   # no ids in the repository: use the sidebar choice
        default_ctx = int(routing.get("default_min_context_tokens", 0))
        default_to = float(routing.get("default_request_timeout_sec", 90))
        for mid in (sidebar_models if sidebar_models is not None else models_from_env()):
            chain.append(ModelSpec(mid, "sidebar", default_ctx, default_to))
    last = routing.get("last_resort_auto_router") or {}
    if last.get("enabled"):
        lid = str(last.get("id", FREE_ROUTER_ID)).strip()
        if lid not in [m.id for m in chain]:
            chain.append(ModelSpec(lid, "last_resort", int(last.get("min_context_tokens", 0)),
                                   float(last.get("request_timeout_sec", 90))))

    if acct.get("strict_free_only_guard", True):
        paid = [m.id for m in chain if not is_free_model(m.id)]
        if paid:
            raise QueueConfigError(f"strict_free_only_guard: non-free model ids refused: {paid}")
    if not chain:
        raise QueueConfigError("no model to call: primary_chain and OPENROUTER_MODELS are both empty")

    conc = raw.get("concurrency_and_lease") or {}
    if int(conc.get("max_concurrent_chunks", 1)) != 1:
        raise QueueConfigError("max_concurrent_chunks must be 1 (the worker is sequential)")

    jitter = acct.get("daily_reset_jitter_sec", [60, 180])
    return QueueConfig(raw=raw, profile_name=name, rpm_hard_limit=rpm_hard, rpm_soft_cap=rpm_soft,
                       rpd_hard_limit=rpd_hard, rpd_soft_cap=rpd_soft,
                       min_interval_sec=float(p.get("min_interval_between_requests_sec", 0)),
                       daily_reset_hour=int(acct.get("daily_reset_utc_hour", 0)),
                       daily_reset_minute=int(acct.get("daily_reset_utc_minute", 0)),
                       daily_reset_jitter=jitter, chain=chain)


def load_config(path: Optional[Path] = None, sidebar_models: Optional[List[str]] = None) -> QueueConfig:
    path = Path(path or DEFAULT_PATH)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise QueueConfigError(f"cannot read {path.name}: {e}") from e
    return build_config(raw, sidebar_models)
