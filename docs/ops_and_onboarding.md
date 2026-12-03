# Operations and first-run UX advice (2026-12-03)

External AI answer sent by Hân, kept verbatim. Header and endpoint names (`limit_source`,
`X-RateLimit-Reset`, `/api/v1/key`, `upstream_provider_shared_pool`) are the external AI's and must be
checked in the official OpenRouter documentation before use. Logged as FB-44 to FB-51 in
`docs/feedback_backlog.md`.

## The answer, verbatim

A. Operations
1. Batch Extraction, Retries & Background Runs (Effort: M)

* Cache raw LLM JSON in SQLite by `(sha256, prompt_version)` with `pending/running/done/failed` states so restarts resume cleanly.
* Inspect OpenRouter `limit_source` and `Retry-After` / `X-RateLimit-Reset`: back off on per-minute 429s, but pause the batch on daily caps (00:00 UTC) so retries do not burn quota.
* Run extraction in a Python background thread; poll progress and rolling-average ETA via `@st.fragment(run_every="3s")`.
* Test: Kill app at 3/10 PDFs; restart resumes at PDF 4 with 0 re-calls while Screen 2 stays usable.

2. Free-Model Fallback & Provenance (Effort: S)

* Maintain an ordered free-model list (OpenRouter `:free` → Gemini free tier); switch model on `upstream_provider_shared_pool` 429 and switch provider on daily cap.
* Pre-check `GET /api/v1/key` before batch start to warn if remaining daily calls < queued PDFs.
* Log returned `actual_model_id`, `prompt_version`, and `extracted_at` on `papers` and `relationships` rows.
* Test: Simulated 429 on model 1 falls back to model 2 and logs its exact `actual_model_id` and `prompt_version`.

3. Scaling to 50–100 Papers (Effort: S)

* Enable SQLite `PRAGMA journal_mode=WAL` + `busy_timeout=5000` for safe background writes; index `(citekey, verify_status)` and `(iv_construct, dv_construct)`.
* Wrap read queries in `@st.cache_data` (cleared via a DB version counter) and isolate editors inside `@st.fragment` to avoid full reruns.
* Test: With 100 papers (~1,500 rows), toggling one flag updates in <300 ms without resetting scroll.

4. API Keys & Privacy (Effort: S)

* Keep keys in a gitignored `.env`, render inputs with `type="password"`, and strip `Authorization` headers and PDF prose from logs.
* Display a Settings notice: "PDF text is sent to your chosen LLM API."
* Test: Repo scan finds 0 keys; forced error logs contain only status code, timestamp, and model ID.

B. First-Run UX
5. Empty-Library Onboarding (Effort: S)

* Skip pop-up tours. Show one starter card: "Load 5-Paper OA Demo (No Key)", an inline API-key status pill, and a PDF dropzone.
* Test: First-time user reaches a cited Screen 4 model from the demo in <2 minutes without entering an API key.

6. Empty States, Errors & "AI Working" (Effort: S)

* Empty views state the missing prerequisite + 1 action button ("Extract ≥5 papers first").
* Translate raw HTTP errors ("Daily free cap hit — switch to Gemini or resume after 00:00 UTC"); show `st.status` stages (`PDF → LLM → Quote Check`) + elapsed timer.
* Test: Forced 429 shows plain-language recovery and preserves all completed papers.

7. Linear Flow Without Blocking (Effort: S)

* Keep a clickable top stepper (`1. Corpus → 2. Audit (14) → 3. Gaps → 4. Model`) paired with a bottom-right "Next →" CTA and per-paper status dots.
* Test: Power user jumps directly to Screen 4; novice finishes 1 → 4 using only "Next" buttons.

8. Dense-UI Readability (3 Languages) (Effort: S)

* Truncate table quotes (~120 chars); open full quote + yellow-boxed PDF page in an expander/drawer.
* Pair icons + text (`⚠️ Unverified`, `✓ Verified`, `⇄ Alias`) instead of color alone; keep labels brief for VI/zh-TW expansion.
* Test: EN/VI/zh-TW render at 1280px width with 0 clipped buttons and 1-click full quotes.
