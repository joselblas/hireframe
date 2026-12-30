# Hireframe Architecture & Feature Status (v0.20.0)

Hireframe is a **local-first, AI-assisted job-search workspace** (desktop app via Tauri v2, CLI, and local loopback web dashboard). It started as a local job-search helper and now coordinates workflows, agents, data, providers and the AI tools a person already has. It helps users discover opportunities, check hard eligibility gates, evaluate fit, prepare fact-checked CVs and answers, manage follow-ups, and track outcomes, without mandatory paid APIs, cloud infrastructure or a SaaS backend.

Central principle: **Hireframe adapts to each person's AI ecosystem, not the other way round.** Local models, CLI agents and APIs are interchangeable from one switch, and everything basic works with none of them.

Related: [recruitment-office.md](recruitment-office.md), [efficiency.md](efficiency.md), [models.md](models.md), [privacy.md](privacy.md), [release-process.md](release-process.md), [roadmap-and-limitations.md](roadmap-and-limitations.md).

## System Architecture

```mermaid
flowchart LR
  UI["Desktop App (Tauri v2) / Browser\napp/index.html, home.js, app.js,\nreception.js, office.js, agents.js,\nsettings.js, philosophy.js"] -->|Loopback HTTP + Session Token\n127.0.0.1| SRV["Local Server\nscripts/serve.py"]
  SRV --> DATA["Private Data Folder\n~/hireframe-private\n(tracker.csv, profile.yml,\ncareer-context.md, dreams.csv,\nautomation.json, tasks.json,\nexecutions.jsonl)"]
  SRV --> CFG["Config & Secrets\n~/.config/hireframe/\n(config, providers.json,\nOS Keychain / 0600 secrets)"]
  SRV --> ENG["Efficiency & Orchestration\ncontext_engine.py, cache_store.py,\nrouter.py, automation.py, usage.py"]
  ENG --> LOCAL["Local Inference\nOllama, LM Studio, llama.cpp"]
  ENG --> API["External APIs (Optional)\nOpenAI, Anthropic, Gemini"]
  ENG --> CLI["CLI Agent Runner (Optional)\ncli_agent_runner.py\nClaude Code, Codex, Gemini,\nOpenCode, Mistral Vibe; others fail closed"]
  SRV --> TASKS["Tasks & Approvals\ntask_store.py -> tasks.json"]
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
| Home chat (`#home`) | **Implemented** | `app/home.js`, `app/home.css`, `scripts/concierge.py`, `scripts/receptionist.py` | The first page. Nora answers, takes preferences, reads a CV, starts plans and shows progress next to the office. Fixed rules, no AI needed. The conversation is kept in `chat.json`. |
| CV and portfolio reading | **Implemented** | `scripts/cv_import.py`, `scripts/pdf_text.py` | PDF, Word and text with no dependency. Scanned PDFs have no text to read. Nothing is saved before the person confirms the card. |
| Sources by role and country | **Implemented** | `scripts/source_finder.py` | Chosen when the profile is confirmed, or at the first search from the chat. A list the person edited is left alone. Mostly remote boards. |
| One AI switch | **Implemented** | `scripts/ai_switch.py`, `scripts/providers.py` | Automatic, one named AI, or none. Asks before online or paid use. Tested with stand-ins, not yet with a real online AI. |
| Progressive Onboarding (`#onboarding`) | **Implemented** | `app/onboarding.js`, `scripts/profile_store.py` | 5-step guided setup (EN/ES); optional AI configuration. |
| Settings (`#settings`) | **Implemented** | `app/settings.js`, `scripts/serve.py` | AI, Profile, Automation, Notifications, Privacy, General. Under Advanced: AI per task, Browser and agents, Usage. |
| Local-First Data & Loopback Server | **Implemented** | `scripts/serve.py`, `scripts/hfcore.py` | Listens on `127.0.0.1` only with per-session token and `Host`/`Origin` checks. |
| Multi-Provider Registry | **Implemented** | `scripts/providers.py`, `scripts/llm.py` | Local (Ollama, LM Studio, llama.cpp, OpenAI-compatible), External APIs (OpenAI, Anthropic, Gemini), CLI agents (Claude Code, Codex, Gemini, OpenCode, Mistral Vibe). |
| OS Credential Storage | **Implemented** | `scripts/secrets_store.py` | macOS Keychain (`io.hireframe.secrets`), Linux `secret-tool`, or `0600` file fallback. |
| 4 Automation Levels & Locked Approval Rules | **Implemented** | `scripts/automation.py` | `submit_application`, `send_message`, `create_account`, `enter_password`, `make_payment`, `accept_legal_declarations`, `submit_unverified_info` are locked to `explicit_approval`. |
| Efficiency Engine | **Implemented** | `scripts/context_engine.py`, `cache_store.py`, `router.py`, `usage.py` | Task-specific context profiles, exact SHA-256 caching, policy routing, Anthropic ephemeral prompt caching, and telemetry. |
| Contextual Philosophy Experience | **Implemented** | `app/philosophy.js`, `app/philosophy-voices.json`, `scripts/perspective.py` | 12 voices with pixel portraits, adaptive visual variants, 7-day dismiss cooldown, saved reflections, honest attribution labels. The daily point of view and its mode live in Steady. |
| Dreams Company Tracking | **Implemented** | `app/app.js`, `scripts/scout_feeds.py`, `scripts/perspective.py` | Watchlist (`dreams.csv`), dream-specific perspective guards. Since v0.6.3: no bulk marking by company or domain, feeds watched only with explicit `watch_feed`, scraping never sets `dream="1"`, legacy auto rows hidden (`isLegacyDreamWatchRow`) but never deleted. |
| Desktop App (Tauri v2) | **Implemented** | `desktop/` | Packaged macOS app tested by hand; Windows 10/11 runtime not tested by hand. Native menu with Check for Updates; startup check; installs only after explicit confirmation; updater artifacts signed (no Apple notarization). See [Desktop security](#desktop-app-security-tauri). |
| Navigation | **Implemented** | `app/app.js` (`NAV`) | Home, Jobs, CV and portfolio, Follow-ups. More: Office and tracker, Numbers, Activity, Steady. Settings. Cmd or Ctrl + K jumps to any page. |
| Workspace: Office / Tracker / Board | **Implemented** | `app/office.js`, `app/agents.js`, `app/app.js` | Three views of one workspace, switched in place without losing data. |
| Recruitment Office | **Implemented** | `app/office.js`, `app/agents.js` | Nora and five agents (Scout, Milo, Iris, Echo, Piper); states derived only from real tasks and data. See [recruitment-office.md](recruitment-office.md). |
| Persistent Tasks, Approval Queue & Safe Resume | **Implemented** | `scripts/task_store.py`, `scripts/serve.py`, Activity view | `tasks.json` with locked atomic writes; boot reconciliation; statuses `queued`, `running`, `paused_for_approval`, `fact_check_failed`, `interrupted`, `completed`, `cancelled`, `error`; fail-closed freshness and rejected-retry guard. |
| CLI Agent Runner | **Implemented** | `scripts/cli_agent_runner.py`, `scripts/providers.py` | `text_only` for Claude Code, Codex, Gemini, OpenCode and Mistral Vibe; `agent_execution` for the first three. `shell=False`; environment allowlist; throwaway working folder; output, prompt and timeout bounds. Antigravity, Aider and Goose fail closed. |
| Provider state | **Implemented** | `scripts/provider_setup.py`, `app/providers-ui.js` | Found, installed, signed in, usable, tested and ready are separate facts. Ready needs a real answered request. |
| Job actions | **Implemented** | `app/app.js` | Prepare, Log applied, Skip. Exact URL match first, then normalised company + role; never edits another row on a loose match. |
| Scout discovery (feeds) | **Implemented** | `scripts/scout_feeds.py` | Tolerant RSS/XML parsing, per-source error reporting, partial status, `date_found` and `is_new_today`. Feeds are not a personalised Claude web search. |
| Browser form filling | **Partially implemented** | `scripts/form_mapper.py`, `scripts/daily_engine.py`, `scripts/agent_workflows.py` | Fills known fields and stops before Submit, in a browser Hireframe starts or through Claude Code with Claude in Chrome. Verified on local test forms only. If the page does not open or has no form, the person gets the CV and the link. See [application-preparation.md](application-preparation.md). |
| Interviews and follow-ups (`#prepare`) | **Implemented** | `app/app.js` | Follow-ups with drafts, and interview preparation. The longer story bank works through an agent (`playbooks/interview-story-bank.md`). |
| Semantic Caching | **Exploratory** | — | Evaluated; exact SHA-256 caching is implemented first to avoid false-positive reuse. |

## Desktop App Security (Tauri)

- The app starts `scripts/serve.py` and loads the dashboard from `http://127.0.0.1:<port>`. The webview is a remote origin for Tauri.
- **Capability** `desktop/src-tauri/capabilities/default.json`: window `main`, remote URL pattern `http://127.0.0.1:*` (Tauri 2.13 compares the IPC origin from the HTTP `Origin` header, which carries no path), and explicit permissions for exactly four commands: `get_update_status`, `check_for_updates`, `install_available_update`, `open_external_url`.
- **Every command** calls `verify_command_origin(&window, &app)?` before doing anything.
- **External links** go through `validate_external_http_url()`: only `http` and `https` are opened, in the default browser.
- **Updater:** endpoint `releases/latest/download/latest.json`, signatures checked against `plugins.updater.pubkey`. Checks at start and from the native menu; a dialog asks before any install.
- Rust unit tests in `desktop/src-tauri/src/lib.rs` cover the permission and URL rules.

## Workspace State & Data Ownership (`v0.5+`)

`GET /api/workspace/state` (`scripts/workspace_state.py`) derives a single read-only snapshot from authoritative files on disk without duplicating state:

- **Tracker & follow-ups:** `tracker.csv` (authoritative).
- **Proposals:** `proposals.csv` and `fit-proposals.csv` (authoritative).
- **Profile & career facts:** `profile.yml` + `career-context.md` (`scripts/profile_store.py` parses both legacy top-level/bold/EN/ES formats and `## Basics`, and never overwrites non-empty fields with blanks unless explicitly cleared).
- **Returning-user detection:** `experience_state` (`first_time_user`, `returning_user`, `incomplete_setup`, `needs_attention`, `ready`) is inferred from existing `tracker.csv`, `proposals.csv`, and profile files so returning users are never treated as first-time users when `onboarding_completed` is absent.
- **Tasks:** `tasks.json` (`scripts/task_store.py`) keeps active and attention tasks plus the newest 200 finished ones. It never touches `executions.jsonl` or `activity.csv`, and strips fields whose names look like secrets.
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
- **Agent (Recruitment Office):** a visual identity (Nora, Scout, Milo, Iris, Echo, Piper) for a group of real workflows. Internal workflow ids and `activity.csv` actor ids do not change.
- **Text-only mode:** a CLI agent run with all tools disabled; it can only return text. The other mode, `agent_execution`, allows files and a browser for application preparation.
- **Contextual guidance:** Philosophy triggered by the user's current workflow or tracker state rather than shown as static documentation.

## Canonical Tracker & Multi-Client Concurrency

- **Canonical tracker source of truth:** `$DATA_DIR/tracker.csv` is the single canonical tracker shared by the live Hireframe application and Claude routines. Do not introduce a second canonical tracker or migrate `tracker.csv` to another format; preserve existing columns, identifiers, and history.
- **Derived outputs:** `shortlist.csv`, `candidates.csv`, and `today.json` are derived outputs, not competing sources of truth.
- **Optimistic concurrency & atomic writes:** Shared file writes (`tracker.csv`, `settings.json`, `dreams.csv`, `profile.yml`, `career-context.md`, `hooks.csv`, `proposals.csv`, `candidates.csv`) use cross-process `fcntl.flock` advisory locks on sibling `.<name>.lock` files (never deleted after use, deterministic sorted lock order for multi-file updates) combined with SHA-256 file fingerprints (`X-File-Fingerprint` / `X-Expected-Fingerprint`, and `expected_fingerprints` in `profile_store.save_profile`). Fingerprint validation and atomic replacement (`mkstemp` + `fsync` + `os.replace`) execute inside the same lock, preventing TOCTOU lost updates and returning `409 Conflict` when stale. (On Windows, where `fcntl` is unavailable, `msvcrt` byte-range locks are used. Not tested on real Windows machines.)
- **Safe CLI for Claude & external agents:** `python3 scripts/hireframe.py tracker <fingerprint|add|update>` (`scripts/tracker_cli.py`) shares the exact same `fcntl.flock` protocol, preserves existing CSV columns/history, and rejects ambiguous matches (`exit 3`) or stale fingerprints (`exit 2`). Direct filesystem edits to `tracker.csv` by agents are prohibited.
- **Workspace versioning:** `settings.json` supports an optional, backward-compatible `workspace_version` field (`1` when saved). Its absence never triggers automatic migrations or alters existing data.
- **Current state vs Historical milestones (`v0.7.2+`):** `tracker.csv` separates mutable current state (`status`, `outcome`, `date_outcome` for Tracker, Board, Follow-ups, and active Opportunities CTAs) from six additive cumulative milestone columns: `reached_response`, `date_responded`, `reached_interview`, `date_interview`, `reached_offer`, `date_offer`. Confirmation flags use `1` or empty, while `date_*` columns hold optional ISO `YYYY-MM-DD` dates (empty means unknown, never fabricated). All write paths (`app/app.js`, `scripts/recipes.py`, `scripts/tracker_cli.py`) latch milestones additively so later `rejected`, `withdrawn`, `closed`, or `no-response` updates never erase historical funnel progress, while manual edits in the Edit dialog (`#editForm`) or CLI can explicitly clear or adjust them. Inbound opportunities (`!isAppliedRecord` with a reached milestone) count toward Responses, Interviews, and Offers without inflating Applications sent. Older `tracker.csv` files without the six columns remain fully supported.
- **LIVE vs DEV separation:** Development, tests, and QA must run against an isolated DEV copy (`--data <your DEV folder>` or `HIREFRAME_DATA`), never against the LIVE workspace.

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
