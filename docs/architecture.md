# Hireframe Architecture & Feature Status (v0.5.0)

Hireframe is a **local-first, AI-assisted job-search workspace** (desktop app via Tauri v2, CLI, and local loopback web dashboard). It helps users discover opportunities, check hard eligibility gates, evaluate fit, prepare fact-checked CVs and answers, manage follow-ups, and track outcomes—without mandatory paid APIs or SaaS backends.

## System Architecture

```mermaid
flowchart LR
  UI["Desktop App (Tauri v2) / Browser\napp/index.html, app.js, onboarding.js,\nsettings.js, philosophy.js"] -->|Loopback HTTP + Session Token\n127.0.0.1| SRV["Local Server\nscripts/serve.py"]
  SRV --> DATA["Private Data Folder\n~/hireframe-private\n(tracker.csv, profile.yml,\ncareer-context.md, dreams.csv,\nautomation.json, executions.jsonl)"]
  SRV --> CFG["Config & Secrets\n~/.config/hireframe/\n(config, providers.json,\nOS Keychain / 0600 secrets)"]
  SRV --> ENG["Efficiency & Orchestration\ncontext_engine.py, cache_store.py,\nrouter.py, automation.py, usage.py"]
  ENG --> LOCAL["Local Inference\nOllama, LM Studio, llama.cpp"]
  ENG --> API["External APIs (Optional)\nOpenAI, Anthropic, Gemini"]
  ENG --> CLI["CLI Agents (Optional)\nClaude Code, Codex, Gemini CLI,\nOpenCode, Goose, Aider"]
```

## Efficiency & Task Routing Pipeline

```mermaid
flowchart TD
  IN["Job Listing / Workflow"] --> NORM["1. URL Normalization & Dedup\n(cache_store.normalize_url)"]
  NORM --> GATE["2. Fixed-Rule Gates\n(scout_feeds.gate: remote, region, lang, never_apply)"]
  GATE --> PRE["3. Preliminary Rough Score\n(scout_feeds.rough_score)"]
  PRE -->|"< 2.2 and not Dream"| SKIP["Skip Model Call\n(scorer: rough-prefilter)"]
  PRE -->|">= 2.2 or Dream"| CACHE{"4. Exact Cache Hit?\n(SHA-256 + profile_signature)"}
  CACHE -->|Yes| RET["Return Cached Result\n(0 model calls)"]
  CACHE -->|No| CTX["5. Context Engine\n(task profile + budget)"]
  CTX --> ROUTE["6. Task Router\n(policy + privacy check)"]
  ROUTE --> PROV["Execute on Local / External Provider"]
  PROV --> TEL["Record Telemetry & Cache\n(usage.py + cache_store.py)"]
```

## Feature Status Matrix

| Feature | Status | Where | Notes & Known Limitations |
|---|---|---|---|
| Progressive Onboarding (`#onboarding`) | **Implemented** | `app/onboarding.js`, `scripts/profile_store.py` | 5-step guided setup (EN/ES); optional AI configuration. |
| 7-Section Settings Hub (`#settings`) | **Implemented** | `app/settings.js`, `scripts/serve.py` | General, Profile, AI Providers, Browser & Agents, Automation, Usage & Efficiency, Privacy & Security. |
| Local-First Data & Loopback Server | **Implemented** | `scripts/serve.py`, `scripts/hfcore.py` | Listens on `127.0.0.1` only with per-session token and `Host`/`Origin` checks. |
| Multi-Provider Registry | **Implemented** | `scripts/providers.py`, `scripts/llm.py` | Local (Ollama, LM Studio, llama.cpp, OpenAI-compatible), External APIs (OpenAI, Anthropic, Gemini), CLI Agents (Claude, Codex, Gemini, OpenCode, Goose, Aider). |
| OS Credential Storage | **Implemented** | `scripts/secrets_store.py` | macOS Keychain (`io.hireframe.secrets`), Linux `secret-tool`, or `0600` file fallback. |
| 4 Automation Levels & Locked Approval Rules | **Implemented** | `scripts/automation.py` | `submit_application`, `send_message`, `create_account`, `enter_password`, `make_payment`, `accept_legal_declarations`, `submit_unverified_info` are locked to `explicit_approval`. |
| Efficiency Engine | **Implemented** | `scripts/context_engine.py`, `cache_store.py`, `router.py`, `usage.py` | Task-specific context profiles, exact SHA-256 caching, policy routing, Anthropic ephemeral prompt caching, and telemetry. |
| Contextual Philosophy Experience | **Implemented** | `app/philosophy.js`, `app/philosophy-voices.json`, `scripts/perspective.py` | 12 voices, 4 adaptive visual variants, 7-day dismiss cooldown, saved reflections, and honest attribution labels. |
| Dreams Company Tracking | **Implemented** | `app/app.js`, `scripts/scout_feeds.py`, `scripts/perspective.py` | Watchlist (`dreams.csv`), smart tracker matching, and dream-specific perspective guards. |
| Desktop App (Tauri v2) | **Implemented** | `desktop/` | macOS tested; Windows installer is beta. Signed auto-updater enabled. |
| Autonomous Browser Form Filling | **Partially implemented** | `playbooks/apply.md`, `scripts/hireframe.py` | Delegated to browser-capable CLI agents (e.g., Claude Code with browser extension). Built-in app prepares fact-checked drafts and pauses before Submit. |
| Interview Prep Dashboard View (`#prepare`) | **Planned** | `app/app.js` | Playbook/skill (`hireframe-review` / `playbooks/interview-story-bank.md`) works via agents; dashboard view is marked Soon. |
| Semantic Caching | **Exploratory** | — | Evaluated; exact SHA-256 caching is implemented first to avoid false-positive reuse. |

## Workspace State & Data Ownership (`v0.5+`)

`GET /api/workspace/state` (`scripts/workspace_state.py`) derives a single read-only snapshot from authoritative files on disk without duplicating state:

- **Tracker & follow-ups:** `tracker.csv` (authoritative).
- **Proposals:** `proposals.csv` and `fit-proposals.csv` (authoritative).
- **Profile & career facts:** `profile.yml` + `career-context.md` (`scripts/profile_store.py` parses both legacy top-level/bold/EN/ES formats and `## Basics`, and never overwrites non-empty fields with blanks unless explicitly cleared).
- **Returning-user detection:** `experience_state` (`first_time_user`, `returning_user`, `incomplete_setup`, `needs_attention`, `ready`) is inferred from existing `tracker.csv`, `proposals.csv`, and profile files so returning users are never treated as first-time users when `onboarding_completed` is absent.
- **Automation & telemetry:** `automation.json` tracks `explicitly_configured` (`False` when using defaults); `executions.jsonl` distinguishes `not_configured` (*No runs yet*) from measured zeros.

## Terminology Reference

- **Local-first:** User data (`tracker.csv`, `career-context.md`, `profile.yml`, `executions.jsonl`) lives on the user's computer in a private folder outside the repo, and core workflows run locally without a SaaS backend.
- **AI provider:** A configured model inference endpoint (local or external API) registered in `~/.config/hireframe/providers.json`.
- **Local inference:** Running models on the user's own hardware (Ollama, LM Studio, llama.cpp, or local OpenAI-compatible servers).
- **CLI agent:** A terminal-based autonomous coding/workflow tool (Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose, Aider) with its own authentication and file/tool execution model, distinct from an inference API.
- **Automation level:** One of four user-selected control tiers (`1: Manual`, `2: AI Assisted`, `3: Agentic`, `4: Maximum automation`).
- **Human approval:** Explicit user confirmation required before consequential actions (submitting applications, sending messages, creating accounts, entering passwords, payments, legal declarations).
- **Task routing:** Selecting deterministic code, a local model, or an external model for a task based on complexity, privacy mode, and routing policy (`scripts/router.py`).
- **Context engineering:** Building compact, task-specific prompts from relevant sections of `career-context.md` and `profile.yml` within a character/token budget (`scripts/context_engine.py`).
- **Efficiency engine:** The combined system of `context_engine.py`, `cache_store.py`, `router.py`, prompt caching in `llm.py`, and observability in `usage.py`.
- **Philosophical presence:** A contextual, human intervention represented by a thinker's portrait, discipline, and question/reflection (`app/philosophy.js`).
- **Contextual guidance:** Philosophy triggered by the user's current workflow or tracker state rather than shown as static documentation.

## Canonical Tracker & Multi-Client Concurrency

- **Canonical tracker source of truth:** `$DATA_DIR/tracker.csv` is the single canonical tracker shared by the live Hireframe application and Claude routines. Do not introduce a second canonical tracker or migrate `tracker.csv` to another format; preserve existing columns, identifiers, and history.
- **Derived outputs:** `shortlist.csv`, `candidates.csv`, and `today.json` are derived outputs, not competing sources of truth.
- **Optimistic concurrency & atomic writes:** Shared file writes (`tracker.csv`, `settings.json`, `dreams.csv`, `profile.yml`, `career-context.md`, `hooks.csv`, `proposals.csv`, `candidates.csv`) use cross-process `fcntl.flock` advisory locks on sibling `.<name>.lock` files (never deleted after use, deterministic sorted lock order for multi-file updates) combined with SHA-256 file fingerprints (`X-File-Fingerprint` / `X-Expected-Fingerprint`, and `expected_fingerprints` in `profile_store.save_profile`). Fingerprint validation and atomic replacement (`mkstemp` + `fsync` + `os.replace`) execute inside the same lock, preventing TOCTOU lost updates and returning `409 Conflict` when stale. (On Windows where `fcntl` is unavailable, atomic replacement still runs without cross-process `flock`.)
- **Safe CLI for Claude & external agents:** `python3 scripts/hireframe.py tracker <fingerprint|add|update>` (`scripts/tracker_cli.py`) shares the exact same `fcntl.flock` protocol, preserves existing CSV columns/history, and rejects ambiguous matches (`exit 3`) or stale fingerprints (`exit 2`). Direct filesystem edits to `tracker.csv` by agents are prohibited.
- **Workspace versioning:** `settings.json` supports an optional, backward-compatible `workspace_version` field (`1` when saved). Its absence never triggers automatic migrations or alters existing data.
- **LIVE vs DEV separation:** Development, tests, and QA must run against an isolated DEV copy (`--data ~/Documents/CV/hireframe-dev` or `HIREFRAME_DATA`), never against the LIVE workspace.

## Configuration Ownership & Precedence

| Store | Owner / Scope | Authoritative Keys |
|---|---|---|
| `~/.config/hireframe/config` | Machine-level defaults | `DATA_DIR`, `PRIVACY` (`local-only` \| `cloud-ok`), `LANG`, `TOP_N`, `NOTIFY`, `DAILY_TIME` (fallback), `PHILOSOPHY` (fallback) |
| `<DATA_DIR>/settings.json` | Workspace UI preferences | `philosophy`, `avoid`, `onboarding_completed`, `workspace_version` |
| `~/.config/hireframe/providers.json` | AI provider registry | Provider endpoints, models, `default_provider_id`, `default_agent_id` (secrets live in OS Keychain / secrets store, never duplicated) |
| `<DATA_DIR>/automation.json` | Workspace automation | `level`, `paused`, `permissions`, `constraints.daily_time`, `explicitly_configured` |

- **Precedence:** Explicit workspace setting > global `~/.config/hireframe/config` fallback > built-in default.
- **No silent persistence:** Inherited global values (such as `DAILY_TIME` when `automation.json` is absent) are shown with their source (`inherited_global` vs `workspace` vs `default`) and are never silently written into `automation.json` or back into `~/.config/hireframe/config`.
- **Backward compatibility:** Unknown keys in `profile.yml` and `settings.json` are preserved; missing `automation.json` or `workspace_version` never triggers automatic migration.
