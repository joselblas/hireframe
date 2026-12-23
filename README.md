<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe

**A personal, AI-assisted job-search desktop application for macOS, Windows, and Linux — built around a local-first Recruitment Office, structured opportunity tracking, and transparent Web Intelligence.**

Hireframe (`v0.19.0`) helps you run your entire job search from your own computer: discovering and verifying opportunities, tracking applications across a unified workspace, tailoring fact-checked CVs, preparing for interviews, and managing follow-ups. **You review every proposed change and press Submit yourself.**

[Release v0.19.0](https://github.com/joselblas/hireframe/releases/tag/v0.19.0) · [GitHub Pages](https://joselblas.github.io/hireframe/) · [Set up](https://joselblas.github.io/hireframe/setup/) · [Changelog](CHANGELOG.md) · [Español](README.es.md) · [Application Preparation](docs/application-preparation.md) · [Recruitment Office](docs/recruitment-office.md) · [Architecture](docs/architecture.md) · [Privacy](docs/privacy.md) · [Models](docs/models.md)

![Hireframe v0.9.0 Recruitment Office in Light Mode](docs/screenshots/v0.9.0/office-light.png)

*Captured from Hireframe v0.9.0 — Recruitment Office (`#office`) in Light Mode (synthetic workspace data).*

---

## What's new in v0.19.0

- **v0.19.0:** Adaptive multi-source job discovery (`scripts/adaptive_discovery.py`), browser-based discovery via Claude Code + Claude in Chrome with canonical LinkedIn URL extraction and `needs_url` readiness gating, explicit 60s discovery timeout budgets with partial-result persistence, uniform `never_apply` merging, and strict `ready_for_review` lifecycle invariants.
- **v0.18.1:** Fixes real Claude in Chrome form filling from `Prepare & fill` (`ToolSearch` + full `Bash` in `allowed_tools`, parent-directory master CV discovery + `--add-dir`, `--chrome`/`allowed_tools` preserved on `--resume`, `review_queue` registration, and non-blocking `async: true` UI execution).
- **v0.18.0:** Native end-to-end **Application Preparation** (`Prepare & fill` → `POST /api/opportunities/prepare-full-application`): capability-based provider routing, persistent interactive agent sessions (`--resume`, live phases, inline user replies, real cost tracking), master-preserving DOCX/PDF tailoring with strict validation, browser mode preference (`Use my browser` vs `Use Hireframe browser`), safe live-rediscovery rehydration, and strict human-in-control (`ready_for_review`, never clicks Submit). See [docs/application-preparation.md](docs/application-preparation.md).
- **v0.17.0:** End-to-end application workflow, Dashboard action centre, responsive 4K/1080p/laptop layout, mailbox discovery, and simplified AI setup.
- **v0.16.0:** AI Providers is a guided setup with one state per provider (available, found, installed, authenticated, usable, tested, ready), reuse of sessions you already have, and a remote-model card for OpenCode over Tailscale (for example Lemonade). OpenCode and Mistral Vibe now run text-only tasks. Free Starter only uses what is proven signed in and spreads the work.
- **v0.15.1:** Fixes Settings failing to open with "Can't find variable: ver".
- **v0.15.0:** AI Providers is rebuilt around a guided setup: install, sign in, test and route, with a Free Starter profile and a usage estimate. One record per provider, no duplicates.
- **v0.14.0:** Daily-run alerts are replaced by proper notifications: one per run, counts only, with a Notifications tab in Settings (summary, new opportunities, failures, action required). Nora's panel is compact and answers in plain language, and form preparation now says whether a form was actually found and filled.
- **v0.13.0:** Nora Reception coordinates the specialist agents from a plain request ("apply to the 3 top opportunities"): it plans the steps, runs them, answers follow-ups, and stops for your approval before anything is submitted.
- **v0.12.0:** one daily engine (`hireframe daily --engine`) with resume, status and a checked OS schedule; prepared application forms wait in a review queue and nothing is submitted without you; the CV generator fails loudly and records provenance. The Windows updater entry missing in v0.11.0 is back and validated.
- **v0.11.1 (never published):** installed version shown from the app build; updater manifest assembled once after all builds.
- **v0.11.0:** checkpointed autonomous daily engine (`hireframe daily --engine`), fact-checked tailored CVs, and a read-only workspace readiness check. The engine never clicks Submit.
- **v0.10.0:** workspace document viewer, Nora receptionist, smart routing and scheduler.
- **v0.9.0:** Web Intelligence connectors and the visual design alignment (below).

Details: [CHANGELOG.md](CHANGELOG.md).

### v0.9.0 highlights

- **Web Intelligence (WI1):** Public job-source discovery (`schema.org/JobPosting` JSON-LD, Workable, SmartRecruiters, Recruitee, plus ATS/RSS feeds), canonical URL normalization, conservative duplicate flagging (`possible_duplicate_of`), bounded posting snapshots with SHA-256 change detection, source-level run reporting (`Scout Run Summary`), and explicit separation between observed source facts and AI fit assessments.
- **Visual design & navigation alignment:** Unified Light and Dark theme tokens (`app/tokens.css`, `app/style.css`), crisp sidebar icons with `Work` / `Operations` grouping, unified `Office | Tracker | Board` workspace switching, single-row Dashboard KPI layout at `1280×860`, and cleaner table density.
- **Cross-platform locking & server reliability:** Added Windows `msvcrt.locking` + per-path `threading.RLock` alongside POSIX `fcntl.flock`, bounded `PermissionError` retries on atomic file replacement (`scripts/hfcore.py`), raised HTTP listen backlog (`request_queue_size = 128` in `scripts/serve.py`), and resilient per-section Settings loading with explicit error notices and `Retry`.

---

## Visual tour

All screenshots below are captured from Hireframe v0.9.0 running against an isolated synthetic workspace at `1280×860`.

| Dashboard (`#dashboard`) | Web Intelligence & Opportunities (`#opportunities`) |
|---|---|
| ![Dashboard Light](docs/screenshots/v0.9.0/dashboard-light.png) | ![Opportunities Light](docs/screenshots/v0.9.0/opportunities-light.png) |

| Tracker (`#tracker`) | Pipeline Board (`#board`) |
|---|---|
| ![Tracker Light](docs/screenshots/v0.9.0/tracker-light.png) | ![Board Light](docs/screenshots/v0.9.0/board-light.png) |

| Activity & Proposals (`#activity`) | Settings (`#settings`) | Recruitment Office (Dark) |
|---|---|---|
| ![Activity Light](docs/screenshots/v0.9.0/activity-light.png) | ![Settings Light](docs/screenshots/v0.9.0/settings-light.png) | ![Recruitment Office Dark](docs/screenshots/v0.9.0/office-dark.png) |

---

## What Hireframe does

- **Recruitment Office & Workspace:** Switch seamlessly between **Office** (interactive isometric workstations and guided specialist launchers), **Tracker** (searchable, sortable application table), and **Board** (5-stage pipeline view) backed by the same canonical `tracker.csv`.
- **Web Intelligence & Gate-First Screening:** Scout polls approved public feeds, checks remote/region/language/never-apply rules with quoted evidence before scoring fit, and records source provenance in `$DATA_DIR/intel/`.
- **CV, Portfolio & Fact-Checking:** Tailor CVs and screening answers strictly from your confirmed `career-context.md`, with `cv_factcheck.py` flagging unsupported numbers, dates, or names before you approve.
- **Interviews, Follow-ups & Steady:** Track due follow-ups, prepare interview briefs and story banks, review proposed tracker updates from email/inbox sweeps (`Accept`, `Edit`, `Skip`), and use **Steady** for grounded pacing and perspective.
- **Human-in-Control:** Hireframe never submits an application, sends a message, creates an account, or enters a password on your behalf.

---

## The Recruitment Office and five-agent team

Hireframe puts you in the Director's seat with five specialized agents whose statuses come directly from real tasks and workspace state:

| Agent | Owns |
|---|---|
| **Scout** | Opportunity discovery, gate checks, fit evaluation, and source health |
| **Milo** | CV, portfolio, case studies, and application hooks |
| **Iris** | Workspace organisation, mail triage, and proposed tracker updates with evidence |
| **Echo** | Reflection, perspective, alternatives, and interview preparation |
| **Piper** | Pipeline metrics, cumulative funnel health, follow-ups, and weekly reviews |

More in [docs/recruitment-office.md](docs/recruitment-office.md).

---

## Web Intelligence (WI1)

Scout pairs deterministic feed discovery with an additive provenance layer (`scripts/web_intel.py`):

- **Supported public connectors:** Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS/Atom, `schema.org/JobPosting` JSON-LD (`jsonld`), Workable (`workable`), SmartRecruiters (`smartrecruiters`), and Recruitee (`recruitee`).
- **Manual/authenticated sources:** Boards marked `enabled=manual` in `sources.csv` (such as LinkedIn or Indeed) are explicitly reported as `skipped_manual` during automated runs rather than scraping behind logins or bypassing CAPTCHAs.
- **URL normalization & conservative reconciliation:** URLs are normalized via `cache_store.normalize_url()`. Matching normalized URLs or `(company, role)` pairs are deduplicated; similar roles at the same company across different URLs are flagged with `possible_duplicate_of` rather than silently merged.
- **Snapshots & run history:** `$DATA_DIR/intel/records.json` preserves `first_discovered_at`, bounded posting excerpts, and SHA-256 hashes to detect posting changes. `$DATA_DIR/intel/runs.jsonl` and `today.json` (`GET /api/intel/summary`) power the **Scout Run Summary** in Opportunities and Scout's status in Office.
- **Source facts vs AI fit assessments:** Verifiable posting facts, evidence quotes, and deterministic gate outcomes are stored separately from AI fit assessments. Under Usage Level 1, `PRIVACY=local-only`, or exceeded budgets, scoring falls back deterministically to `rough_score`.
- **Explicit Dream feed subscriptions:** Saving a Dream company in `dreams.csv` never automatically subscribes it to Scout feeds; only rows with explicit `watch_feed=1` are polled.

---

## Data architecture, privacy, and AI controls

### Canonical tracker vs additive intelligence

- **`$DATA_DIR/tracker.csv` is the single canonical tracker** (27 columns, including cumulative historical milestones `reached_response`, `reached_interview`, `reached_offer` and optional dates).
- **`$DATA_DIR/intel/records.json` and `runs.jsonl` are additive sidecars**, never a competing tracker.
- All mutations to `tracker.csv` and `intel/` use cross-platform file locking (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows, and per-path `threading.RLock` in-process) and atomic temporary-file replacement (`scripts/hfcore.py`).

### Any AI, including local-only

| Setup | Daily discovery & scoring | Where data goes |
|---|---|---|
| Claude Code, Codex CLI, or Antigravity CLI | Guided CLI execution (text-only / approval-gated) | To that provider under your account |
| OpenCode, Goose, or Aider + Ollama / LM Studio | Local agent + local model | Nowhere — stays on your computer |
| Ollama, LM Studio, or llama.cpp only | `hireframe` feeds, rule gates, and local model scoring | Nowhere — stays on your computer |
| OpenAI, Anthropic, or Google Gemini API | API key stored in OS Keychain / `0600` file | To that provider under your account |
| No AI configured | Deterministic rule gates and `rough_score` | Nowhere — stays on your computer |

Set `PRIVACY=local-only` (configurable in **Settings → Privacy & Security** or `~/.config/hireframe/config`) to block all external/cloud providers and cloud-backed CLIs without silent paid fallback. Details: [docs/models.md](docs/models.md) and [docs/privacy.md](docs/privacy.md).

---

## Installation

### Desktop app (v0.16.0)

Download the installer for your platform from [GitHub Releases v0.16.0](https://github.com/joselblas/hireframe/releases/tag/v0.16.0) (requires Python 3.8+ on your computer; `.deb`/`.rpm` declare `python3`):

- **macOS (Apple Silicon):** `Hireframe_0.11.1_aarch64.dmg` (updater archive: `Hireframe_aarch64.app.tar.gz`). Not yet Apple-notarized, so macOS may prompt on first launch.
- **Windows (x64):** `Hireframe_0.11.1_x64-setup.exe` or `Hireframe_0.11.1_x64_en-US.msi`.
- **Linux (x86_64):** `Hireframe_0.11.1_amd64.AppImage`, `Hireframe_0.11.1_amd64.deb`, or `Hireframe-0.11.1-1.x86_64.rpm`.

The desktop app checks the release `latest.json` for updates signed with the Tauri updater key and always asks before installing. OS-level code signing and notarization are not configured. Updater entries exist for macOS Apple Silicon, Windows x64 and Linux x86_64.

### CLI & local install

macOS or Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

Windows PowerShell (beta):

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

From a local clone: run `./install.sh` (or double-click `hireframe.command` on macOS).

### Core commands

| Command | Purpose |
|---|---|
| `hireframe start` | Onboarding interview, CV & portfolio audit, initial sources |
| `hireframe daily` | Run daily discovery, gates, scoring, and `today.json` |
| `hireframe serve` | Start the local dashboard on `127.0.0.1` with session token |
| `hireframe apply` | Open/fill application forms and pause before Submit |
| `hireframe remind` | Show due follow-ups |
| `hireframe doctor` | Inspect detected tools, providers, and config |
| `hireframe model` | Select or test local/cloud models |
| `hireframe schedule install \| status \| remove` | Manage scheduled daily runs |

---

## Architecture, testing, and known limitations

| Layer | Location | Notes |
|---|---|---|
| Agent rules & playbooks | `AGENTS.md`, `playbooks/`, `skills/` | Shared instructions across CLI agents and skills |
| Python backend | `scripts/` | Python 3.8+ standard library only (`hireframe.py`, `scout_feeds.py`, `web_intel.py`, `serve.py`, `hfcore.py`, `recipes.py`, `task_store.py`, `providers.py`, `router.py`, `usage.py`, `cv_factcheck.py`, `tracker_cli.py`, etc.) |
| Frontend | `app/` | Vanilla JS/CSS (`tokens.css`, `style.css`, `app.js`, `office.js`, `settings.js`, `recipes.js`, `eligibility.js`, `agents.js`, `onboarding.js`, `philosophy.js`, `fonts/`) |
| Desktop shell | `desktop/` | Tauri v2 (`macOS`, `Windows`, `Linux`) |
| Test suites | `tests/` | `node tests/test_frontend_continuity.js` (18), `python3 -m unittest discover -s tests -v` (162), `cargo test` in `desktop/src-tauri` (6) |

### Known limitations

- **Native Windows & Linux runtimes:** Windows and Linux installers are built and packaged in CI via GitHub Actions, but native Windows 10/11 and Linux desktop runtimes have not been manually verified on physical hardware (cross-platform locking and atomic-write retries are verified via mocked unit tests on macOS).
- **Responsive layout refinements:** At ~`960px` viewport widths, the 4-card Dashboard KPI grid wraps its 4th card and the 9-column Tracker table scrolls horizontally inside `.table-wrap`; both fit without wrapping or clipping at `1280×860`.
- **Other limits:** See [docs/roadmap-and-limitations.md](docs/roadmap-and-limitations.md) and [docs/job-alerts.md](docs/job-alerts.md) for email alert parsing and connector notes.

---

## License & credits

MIT License — see [LICENSE](LICENSE). Built by [Jose L. Blas](https://joselblas.com). Inspired by [career-ops](https://github.com/career-ops-hq/career-ops).

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Accessibility](ACCESSIBILITY.md) · [Use cases](docs/use-cases.md)
