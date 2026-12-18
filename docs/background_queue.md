# Background extraction queue (overnight runs)

Status: core engine + tests (cloud PR). Not wired into the UI yet.

## Files

| File | Role |
|---|---|
| `config/queue_limits.yaml` | limits, model chain, cooldowns, backoff, Windows options |
| `core/queue_config.py` | loads + validates the YAML; `strict_free_only_guard` refuses non-free ids |
| `core/queue_store.py` | `queue_state.db` schema and paper-level transitions (ingest, enqueue, retry, supplement, re-extract, control signals) |
| `core/queue_errors.py` | classifies one OpenRouter answer into reaction groups |
| `core/queue_worker.py` | worker loop: lease, reaper, quota throttle, model routing, chunk transitions, atomic commit hook, PID lock, Windows sleep guard, real OpenRouter caller |
| `tests/mock_openrouter.py`, `tests/test_queue_state_machine.py` | mock OpenRouter + simulated clock, 28 tests |

`queue_state.db` is a separate SQLite file (WAL, busy_timeout 5000 ms). It does not share
tables with `research_gap.db` or the Zotero sidecar.

## State machines

paper_jobs: `INGESTED -> QUEUED -> EXTRACTING -> EXTRACTED`, plus `FAILED` (recoverable,
manual retry), `DEAD_LETTER` (non-recoverable codes from the YAML), `FAILED/DEAD_LETTER -> QUEUED`
(retry; DONE chunks kept), `EXTRACTED -> QUEUED` (SUPPLEMENT_ONLY adds appendix chunks only;
FULL_REEXTRACT archives old chunks). REVIEWED / NORMALIZED stay derived from the research DB.

chunk_tasks: `SKIPPED_LOW_SIGNAL`, `PENDING -> LEASED -> DONE`, `LEASED -> PENDING` (daily
quota, 401/402, crash/expired lease: no attempt counted), `LEASED -> RETRY_WAIT` (429
per-minute / upstream: `throttle_retries`; 5xx / timeout / bad JSON: `attempt_count`),
`-> FAILED` at `max_attempts` (4; targeted table retry: 1).

worker_runtime.state: `OFFLINE, IDLE, RUNNING, PAUSED_USER, PAUSED_DAILY_QUOTA, PAUSED_AUTH_BILLING`.
The UI only writes `control_signal = PAUSE | STOP`; the worker applies it between chunks.

## OpenRouter error groups

| Group | Detected by | Worker | Chunk / model |
|---|---|---|---|
| 1 per-minute 429 | `X-RateLimit-Limit` = per-minute limit (20) | global wait until `X-RateLimit-Reset` + 2-5 s | RETRY_WAIT, no attempt |
| 2 daily 429 | `X-RateLimit-Limit` = 50/1000, or reset > 10 min away | PAUSED_DAILY_QUOTA until next 00:00 UTC (or the header reset) + 60-180 s | PENDING, no attempt, no model switch |
| 3 upstream 429 | 429 without `X-RateLimit-*` or with `metadata.provider_name` | keeps RUNNING | model cooldown 120 s (doubling to 900 s), RETRY_WAIT ~5 s |
| 4 401 / 402 | status | PAUSED_AUTH_BILLING until RESUME | PENDING, no attempt |
| 5 403 / 404 | status (403 with moderation metadata = content flagged -> chunk FAILED) | RUNNING; PAUSED_USER if no model left | model cooldown 24 h, next model, last `openrouter/free` |
| 6 5xx / 408 / network / bad JSON | status / JSON check | RUNNING | RETRY_WAIT with exponential backoff + jitter, attempt +1; 2 JSON failures on one model -> next model |

Only the `X-RateLimit-*` headers, `Retry-After`, the error JSON shape and the free limits are
documented by OpenRouter (checked 2026-12-02). `x-openrouter-error-origin` and the strings
`free-models-per-min/day` are not in the docs; they are optional hints in the YAML.

## Injected parts (local follow-ups)

- `chunker(job) -> [chunk spec]`: pdf_sectioner + table_extractor + chunk_filter (module 2).
- `committer(job, outputs)`: writes research_gap.db in ONE transaction, runs effect_classifier,
  restores manual labels by relation_fingerprint after FULL_REEXTRACT.
- `auditor(job, outputs) -> [targeted retry spec with table_ref]`: table_auditor.
- ui/classic_tools.py: queue table with progress, "Queue", "Retry failed", PAUSE/STOP/RESUME buttons,
  3-language strings; a launcher for the worker process (`PidLock` + `SleepGuard`).
