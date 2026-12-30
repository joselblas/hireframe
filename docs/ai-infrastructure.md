# Shared AI Infrastructure & Hireframe Responsibilities

Hireframe shares the provider-neutral AI architecture direction established in Criterio Studio, while keeping its recruitment domain logic, local-first storage, and user-approval gates specific to Hireframe.

## Reusable Provider-Neutral Layer

1. **Provider Detection & Discovery (`scripts/providers.py`)**
   - Scans local inference endpoints (Ollama, LM Studio, llama.cpp, local OpenAI-compatible servers) and installed CLI executables (`claude`, `codex`, `gemini`, `opencode`, `goose`, `aider`, `agy`).
2. **Authentication & Secrets (`scripts/secrets_store.py`)**
   - Stores API keys in OS Keychain (`io.hireframe.secrets`), Linux `secret-tool`, or `0600` local fallback; never stores secrets in `providers.json` or `tasks.json`.
   - CLI agents use their own authentication; Hireframe never assumes `authenticated: true` from executable presence.
3. **Honest 5-State Status (`status_honest`)**
   - Every provider and CLI agent exposes five distinct booleans/states:
     - `installed`: executable or local runtime found
     - `authenticated`: `true`, `false`, or `null` (unverified)
     - `available`: enabled and permitted by current `PRIVACY` mode (`local-only` vs `cloud-ok`)
     - `tested`: an explicit connection/smoke test has been run
     - `working`: tested OK and currently available
4. **Execution & Isolation (`scripts/llm.py`, `scripts/cli_agent_runner.py`, `scripts/router.py`)**
   - `PRIVACY=local-only` blocks external APIs and cloud CLIs with no silent fallback.
   - CLI runner enforces `shell=False`, environment allowlist, disposable temp `cwd`, output/timeout bounds, and fails closed for agents without a verified tool-disabled `text_only` contract (supported today: `claude`, `codex`, `gemini`, `opencode`, `mistral_vibe`).
5. **Usage & Efficiency (`scripts/usage.py`, `scripts/cache_store.py`, `scripts/context_engine.py`)**
   - Records per-execution token/latency telemetry when measurable, distinguishes unmeasured/zero from configured runs, and caches deterministic prompts via SHA-256.

## Hireframe-Specific Application Layer

- **Recipe Catalogue & Guided Runner (`scripts/recipes.py`, `app/recipes.js`)**: Maps user-facing recruitment activities (Discover, Prepare, Manage, Prepare for interviews, Improve) to specialists (Scout, Milo, Iris, Echo, Piper), deterministic local rules, or routed AI providers.
- **Canonical Data & Approval Gates (`scripts/hfcore.py`, `scripts/task_store.py`, `scripts/cv_factcheck.py`)**: Never silently mutates `$DATA_DIR/tracker.csv` or `career-context.md`; all AI-assisted changes produce reviewable diffs and require explicit user confirmation before locked writes.
