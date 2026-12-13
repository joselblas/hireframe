# Hireframe Efficiency Engine

The Efficiency Engine (`v0.4.0+`) maximizes useful work per token and per unit of compute without adding external dependencies or mandatory paid services.

## Components

1. **Context Engineering (`scripts/context_engine.py`)**
   - Defines 8 task-specific context profiles: `job_analysis`, `job_matching`, `company_research`, `cv_adaptation`, `cover_letter`, `application_answers`, `interview_prep`, and `career_strategy`.
   - Parses `career-context.md` by `##` headings and includes only the required and optional sections that fit the profile's character budget (`max_chars`).
   - Deduplicates repeated lines in job descriptions (`clean_job_text`) and preserves `Do not claim` constraints and verified facts.

2. **Exact Caching & URL Normalization (`scripts/cache_store.py`)**
   - `normalize_url()` lowercases scheme/host and strips tracking query parameters (`utm_*`, `ref`, `fbclid`, `gclid`, `gh_src`, `lever-source`, `trk`, `source`).
   - Stores results in `<DATA_DIR>/cache/efficiency-cache.json` (max 500 entries, LRU eviction, 7-day TTL) keyed by SHA-256 over task, normalized payload, `profile_signature(data_dir)`, and `PROMPT_VERSION`.
   - Automatically invalidates when `profile.yml` or `career-context.md` changes. Never caches consequential actions (`submit_application`, `send_message`, `create_account`, `make_payment`).

3. **Intelligent Task Router (`scripts/router.py`)**
   - Routes deterministic tasks (`url_normalization`, `deduplication`, `gate_filtering`) to code, never to an LLM.
   - Supports 5 user-configurable routing policies: `local_first` (default), `lowest_cost`, `lowest_latency`, `quality_first`, and `user_selected`.
   - Strictly enforces `PRIVACY=local-only` and **never silently falls back to a paid external provider**.

4. **Prompt Caching & Bounded Retries (`scripts/llm.py`)**
   - For Anthropic, sends stable system prefixes (`>= 200` chars) with `cache_control: {"type": "ephemeral"}` to enable provider-side prompt caching.
   - Performs at most 1 bounded retry on transient HTTP errors (`429`, `500`, `502`, `503`, `504`) and records `retries` in usage telemetry.

5. **Observability (`scripts/usage.py` & Settings → Usage & Efficiency)**
   - Records `cache_hit`, `context_chars_raw`, `context_chars_sent`, `retries`, `prompt_version`, `routing_policy`, tokens, and estimated cost (or `unavailable` / `local_hardware`).
   - Computes `cache_hit_rate_pct`, `calls_avoided`, `local_share_pct`, `avg_context_reduction_pct`, and `tokens_per_successful_task`.

## Design Decision: Zero External Proxies

External token-compression proxies or Rust/Node wrappers (such as RTK or Headroom) were evaluated and intentionally not added. Hireframe's Python stdlib modules (`context_engine.py`, `cache_store.py`, `router.py`) achieve context budgeting, deduplication, deterministic pre-filtering, and exact caching with zero extra dependencies or background processes. Semantic caching remains **Exploratory** to avoid false-positive reuse.

## Repeatable Offline Benchmark

Run the offline fixture benchmark:

```sh
python3 scripts/benchmark_efficiency.py
```

This compares naive full-context uncached scoring against the Efficiency Engine on representative fixture data (3 listings, 1 weak match pre-filtered, 1 duplicate normalized URL). Note: benchmark figures reflect the offline fixture scenario rather than universal production guarantees.
