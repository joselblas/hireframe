<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe: the AI job search kit for designers

*Find your dream job, without pausing the rest of your search.* hireframe runs a careful, private job search on your own computer. Every morning it leaves up to five jobs that fit your CV, with tailored CVs ready. It fills the forms. **You review everything and press Submit.** It never invents anything about you.

For UX, UI and product designers who have never used Git, code or an AI agent. Works with Claude, Codex, Gemini, or a model running on your own computer.

What started as a local job search helper is now a personal workspace that coordinates workflows, agents, your data, AI providers and the tools you already have. **hireframe adapts to your AI setup, not the other way round.** It is local-first: no SaaS, no paid cloud service needed to run it.

[Español](README.es.md) · [Live demo](https://joselblas.github.io/hireframe/app/) · [Set up](https://joselblas.github.io/hireframe/setup/) · [Story](https://joselblas.github.io/hireframe/story/) · [Desktop app](https://github.com/joselblas/hireframe/releases/latest) · [Changelog](CHANGELOG.md) · [Recruitment Office](docs/recruitment-office.md) · [Architecture](docs/architecture.md) · [Efficiency](docs/efficiency.md) · [Privacy](docs/privacy.md) · [Models](docs/models.md)

![Opportunities: active roles ready to prepare](docs/screenshots/today-light.png)

*Primary screenshots (`overview-light.png`, `overview-dark.png`, `today-light.png`, `tracker.png`) updated for v0.7.2 using synthetic data. Secondary screenshots remain from earlier releases.*

## Install in one step

macOS or Linux, in Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

Windows (beta), in PowerShell:

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

Already downloaded the folder? Double-click `hireframe.command` (Mac) or run `./install.sh`.

The install takes about two minutes and asks a few questions with sensible defaults (add `--yes` to accept them all: `curl ... | bash -s -- --yes`). It needs Python 3.8 or later, which macOS offers to install for you.

### Desktop app

Prefer an app? Download **v0.9.0** from the [latest release](https://github.com/joselblas/hireframe/releases/latest):

- **macOS (Apple silicon):** `Hireframe_0.9.0_aarch64.dmg` (plus `Hireframe_aarch64.app.tar.gz` updater archive).
- **Windows (x64):** `Hireframe_0.9.0_x64-setup.exe` or `Hireframe_0.9.0_x64_en-US.msi`.
- **Linux (x86_64):** `Hireframe_0.9.0_amd64.AppImage`, `Hireframe_0.9.0_amd64.deb`, or `Hireframe-0.9.0-1.x86_64.rpm`.

The desktop app runs the same local dashboard and Python server (`127.0.0.1`), and needs Python 3.8 or later on your computer (the `.deb`/`.rpm` packages declare `python3`).

- **Updates:** the app checks on startup, and you can choose **Check for Updates…** in the menu or **Settings → General**. It always asks before installing anything. Updates are signature-checked via `latest.json`.
- **macOS:** the app is not notarized by Apple yet, so macOS may warn you the first time you open it.
- **Windows & Linux:** CI installers are built and published via GitHub Actions, but native Windows 10/11 and Linux desktop runtimes have not been manually verified on hardware yet. Treat them as beta.

## What happens

1. **It looks at your computer.** Which agents you have (Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose, Aider), which local models are running (Ollama, LM Studio, llama.cpp), your browsers, your mail app, your scheduler.
2. **It sets everything up.** A private folder outside the repo (`~/hireframe-private`), agent instructions in it, the skills for Claude Code, skill zips for Claude on the web, a `hireframe` command, and a daily run on your computer (launchd, systemd, cron or Task Scheduler).
3. **It opens the dashboard** on your own computer, at `127.0.0.1` (or in the Tauri v2 desktop app), with a **5-step progressive onboarding** (`#onboarding`) and a **7-section Settings hub** (`#settings`). Nothing is uploaded.
4. **`hireframe start`: it gets to know you** (about 15 minutes). It reads your CV and portfolio, asks you to confirm each fact, and writes your fact file. It audits the CV and portfolio and recommends what to fix first.
5. **It researches where to look** for your kind of work, region and language: company career boards, specialist boards, remote boards. They go into `sources.csv`, which you approve.
6. **Every morning it finds and filters jobs.** It reads the feeds, checks the gates first (remote, region, language, never-apply list) as fixed rules with quoted evidence, scores fit against your CV, and keeps the five best. Fewer if only fewer are good.
7. **`hireframe apply`: it opens the forms and fills them**, one at a time, and stops before Submit. You read every answer and press the button yourself.
8. **It keeps your CV honest and growing.** When listings keep asking for a skill your facts do not mention, it asks whether you have it. It adds nothing until you confirm, in your own words.
9. **It helps you follow up.** Reminders at 14 and 30 days, drafts for recruiters and hiring managers, and replies found in your email (manual, a mailbox export, or a Gmail connector). You send every message.
10. **It logs everything** in `activity.csv` and shows it in the dashboard under Activity.
11. **It keeps your head clear.** A contextual philosophical presence (`app/philosophy.js`) offers reflections from design and philosophical voices matched to your current workflow and tracker state. Not therapy, and you can dismiss or turn it off.

## Any AI, including one on your computer

| You have | What runs the daily search | Where your data goes |
|---|---|---|
| Claude Code, Codex CLI or Gemini CLI | The agent, following `playbooks/daily.md` | To that provider, under your account settings |
| OpenCode, Goose or Aider with Ollama or LM Studio | The agent, with your local model | Nowhere. It stays on your computer |
| Only Ollama, LM Studio or llama.cpp | hireframe lite: feeds, fixed gates, scoring with your model | Nowhere |
| OpenAI, Anthropic or Google Gemini API | Your own API key (stored in OS Keychain / `0600` file) | To that provider, under your account |
| Nothing yet | hireframe lite with a rough keyword score, or Claude on the web with the skill zips | Nowhere, or Claude under your account |

Inside the app, single tasks can also route to supported CLI agents (`Claude Code`, `Codex CLI`, `Antigravity CLI`) in restricted, approval-gated modes; unsupported agents or cloud-backed CLIs under `PRIVACY=local-only` fail closed without silent paid fallback. Settings shows separately whether each provider or agent is `Installed`, `Authenticated`, `Available`, `Tested`, and `Working` via a unified status contract. Details: [docs/models.md](docs/models.md#cli-agents-inside-the-app-v06).

Set `PRIVACY=local-only` (the default when you have no cloud agent) and the code refuses to send your files to any model that is not on your computer. Details and model suggestions: [docs/models.md](docs/models.md).

## Web Intelligence (WI1) & Data Architecture

Scout combines deterministic feed discovery with an additive provenance layer (`scripts/web_intel.py`) while keeping `tracker.csv` as the single canonical source of truth:

- **Supported public connectors:** Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS/Atom, `schema.org/JobPosting` JSON-LD (`jsonld`), Workable (`workable`), SmartRecruiters (`smartrecruiters`), and Recruitee (`recruitee`). Manual/authenticated boards (`enabled=manual` in `sources.csv`) are explicitly reported as `skipped_manual` rather than scraping behind logins or bypassing CAPTCHAs.
- **Source-level reporting & run history:** Every run records per-source status (`ok`, `failed`, `skipped_manual`), fetched, duplicate, gated, and new counts, durations, and error details in `$DATA_DIR/intel/runs.jsonl` and `today.json` (`GET /api/intel/summary`), surfaced in the **Opportunities** `Scout Run Summary` banner and on **Scout** in the Recruitment Office.
- **URL normalization, reconciliation & change detection:** URLs are normalized via `cache_store.normalize_url()`. Matching normalized URLs or `(company, role)` pairs are deduplicated; similar roles at the same company across different URLs are flagged conservatively with `possible_duplicate_of` rather than silently merged. Additive intelligence records in `$DATA_DIR/intel/records.json` preserve `first_discovered_at`, bounded posting snapshots, and SHA-256 hashes to flag posting text changes.
- **Source facts vs AI assessments:** Verifiable posting facts, evidence quotes, and deterministic gate outcomes are stored separately from AI fit assessments (`rough_score` vs model scoring). Under Usage Level 1, `PRIVACY=local-only`, or exceeded usage budgets, discovery scoring falls back deterministically to `rough_score`.
- **Dream Jobs isolation:** Saving a company in `dreams.csv` never automatically subscribes it to Scout feeds; only rows with explicit `watch_feed=1` are polled.
- **Canonical tracker & concurrency safety:** `tracker.csv` remains the single canonical opportunity tracker. All writes to `tracker.csv` and `intel/` sidecars use cross-platform file locking (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows, per-path `threading.RLock` in-process) and atomic temporary-file replacement.

## Commands

| Command | What it does |
|---|---|
| `hireframe start` | First-run interview, CV and portfolio audit, sources |
| `hireframe daily` | Today's run (the scheduler does this for you) |
| `hireframe apply` | Fill today's forms, stop before Submit |
| `hireframe serve` | Open the dashboard |
| `hireframe chat start` / `chat job N` | No agent? Use any chat, free ones included, by copy and paste |
| `hireframe remind` | What is due today |
| `hireframe doctor` | What hireframe found on this computer, and your settings |
| `hireframe model` | Choose or test the model, local or cloud |
| `hireframe schedule install / status / remove` | The daily run |

Settings live in `~/.config/hireframe/config`. Change one line, and hireframe follows it.

## Private by design, honest about where the line is

- **On your computer:** the dashboard, your private folder, the daily run, the gates and, with a local model, the scoring. The dashboard server listens on `127.0.0.1` only, with a random token per session. No accounts, no analytics, no telemetry.
- **Feeds:** the daily run downloads public job listings from the sources you approved. Nothing about you is sent to them.
- **With a cloud agent or model:** what it reads is processed by that provider under your account settings. You choose this at install, and you can switch to local at any time with `hireframe model`.
- **Never, in any mode:** submitting, sending a message, creating an account, entering a password, or inventing a fact.

Read [docs/privacy.md](docs/privacy.md) (two minutes).

## Philosophy, not pep talks

A job search can lock you into one way of seeing it: "I am not good enough", "the market is broken", "I must apply to more". Encouragement does not fix that. A different point of view sometimes does.

At the top of **Today**, hireframe offers one line, one question and one small action a day. On **Auto** it reads your tracker on your computer, names your week (several rejections, a long silence, too many applications, a quiet week, an interview, just starting) and picks a lens that tends to help there: critical thinking after rejections, Stoic acceptance in a long silence, life balance when you are overdoing it. Or choose one yourself: Stoic, ikigai, critical thinking, life balance, Socratic, pragmatist, Epicurean, Taoist, existentialist, ubuntu. Mark the ones you never want (some people find Stoicism cold on a bad day), or turn it off.

![A point of view, in Steady](docs/screenshots/perspective-light.png)

Your choice is saved in `settings.json` in your folder, so the daily run, the card after a rejection and your assistant all follow it. The lines are in plain words, in English and Spanish, in `app/perspective-lines.json`: add your own. Not therapy: if the search is making you feel low for weeks, your assistant drops the lenses and says so. More in [playbooks/perspective.md](playbooks/perspective.md) and on the [design page](https://joselblas.github.io/hireframe/design/#voice).

## Recruitment Office

hireframe works like a small recruitment agency at your side. You are the Director of your search; five agents are your team, drawn as pixel-art characters in an isometric office inspired by ZX Spectrum games.

| Agent | Does |
|---|---|
| **Scout** | Opportunity discovery, gate checks, fit evaluation, and source health |
| **Milo** | CV, portfolio, case studies and hooks: everything that prepares an application |
| **Iris** | Workspace organisation, mail triage, and proposed tracker updates with evidence |
| **Echo** | Reflection, perspective, alternatives, and interview preparation |
| **Piper** | Pipeline metrics, funnel health, follow-ups, and weekly reviews |

What you see in the office comes from real tasks only. Nobody pretends to work, and nothing is shown as done before it is. Sensitive steps wait for your approval. More in [docs/recruitment-office.md](docs/recruitment-office.md).

## The dashboard

Light by default with a dark option, English and Spanish, built for keyboard and screen readers to WCAG 2.1 AA. The axe-core check last passed on every page in v0.5; it has not been re-run on the v0.6 Office and navigation yet.

| Dashboard (Light) | Dashboard (Dark) | Tracker |
|---|---|---|
| ![Dashboard Light](docs/screenshots/overview-light.png) | ![Dashboard Dark](docs/screenshots/overview-dark.png) | ![Tracker](docs/screenshots/tracker.png) |

The sidebar is organized into three areas plus bottom utility controls:

- **Primary.** **Dashboard**: cumulative historical funnel (distinguishing sent applications from inbound opportunities), KPI cards, weekly activity, bottleneck analysis, and contextual Philosophy presence. **Workspace**: unified **Office | Tracker | Board** view switcher sharing the same `tracker.csv` records, status filters, and search.
- **Work.** **Opportunities**: **Active opportunities** (with **Scout Run Summary**, `New today` vs `Earlier` indicators, `Source facts & hard gates` vs `Fit assessment`, and state-aware actions) and the deduplicated **Dreams** tab. **CV and portfolio**: CV/case-study preparation and Proof vault. **Interviews & Follow-ups**: interview prep, story bank, and due follow-up reminders.
- **Operations.** **Activity & Proposals**: **Tasks & Log** (live/background tasks with approval checkpoints and audit log) and **Proposed Updates** (`Accept`, `Edit`, `Skip`). **Steady**: reflection and pacing guidance.
- **Utility.** **Settings** (anchored at the bottom: General with `Your folder` and updater, Profile, AI Providers, Browser & Agents, Automation Levels 1–4, Usage & Efficiency, Privacy & Security), **Light / Dark** theme toggle, and **EN / ES** language switch. **About** is linked from Settings → General.

## Under the hood

Everything is context, written as text. Claude or any agent works from plain files: who you are (`career-context.md`), what you want (`profile.yml`), what you have done (`tracker.csv`), where to look (`sources.csv`). Change a file, change what happens.

| Part | Where |
|---|---|
| Agent rules for any tool | `AGENTS.md` |
| Playbooks: onboarding, daily, scout, gates, craft, CV, apply, inbox, outreach, reminders, perspective | `playbooks/` |
| Claude skills (same playbooks, condensed) | `skills/`, zipped to `dist/skills/` by the installer |
| Scripts, Python standard library only | `scripts/`: `hireframe.py`, `scout_feeds.py`, `web_intel.py`, `llm.py`, `providers.py`, `secrets_store.py`, `profile_store.py`, `automation.py`, `context_engine.py`, `cache_store.py`, `router.py`, `usage.py`, `cv_factcheck.py`, `liveness.py`, `email_sweep.py`, `funnel.py`, `perspective.py`, `recipes.py`, `serve.py`, `task_store.py`, `cli_agent_runner.py`, `tracker_cli.py`, `workspace_state.py`, `hfcore.py`, `career_parser.py`, `privacy_check.py` |
| Dashboard, no framework | `app/` (`tokens.css`, `style.css`, `app.js`, `eligibility.js`, `recipes.js`, `office.js`, `agents.js`, `onboarding.js`, `settings.js`, `philosophy.js`, `philosophy-voices.json`, `perspective-lines.json`, `fonts/`) |
| Desktop wrapper (macOS, Windows & Linux) | `desktop/` (Tauri v2) |
| Tests | `node tests/test_frontend_continuity.js` (18), `python3 -m unittest discover -s tests -v` (162), and `cargo test` in `desktop/src-tauri` (6) |
| Docs for developers | [architecture](docs/architecture.md), [release process](docs/release-process.md), [roadmap and limitations](docs/roadmap-and-limitations.md) |

## Principles

- **Gates before scores.** Remote mode, geography, language, work authorization and legitimacy, checked on the employer's own posting, with quoted evidence, before any CV work.
- **Facts only.** Every CV and answer comes from `career-context.md`. `cv_factcheck.py` flags numbers, dates and names it does not contain.
- **Works from outside the US.** Country lists are verified, not assumed from the word "remote".
- **Honest about gaps.** Gaps in fit are stated, not softened. Five weak jobs are not better than two good ones.
- **You press the button.** Always.

## Limits

- Feeds cover Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS/Atom, `schema.org/JobPosting` JSON-LD, Workable, SmartRecruiters, and Recruitee. Other boards, including LinkedIn, Indeed and national job boards, require manual/logged-in browsing (`enabled=manual` in `sources.csv`, reported as `skipped_manual` during automated runs).
- Rule gates catch the common cases. Unclear ones are marked `unclear`, not passed. Read them.
- Small local models (under about 14B parameters) score unevenly. The dashboard says which scorer was used.
- Form filling needs an agent with a browser. Without one, `hireframe apply` opens each posting, and **Copy for chat** on each job gets a CV summary and answers from any chat, fact checked.
- LinkedIn, Indeed, InfoJobs and Tecnoempleo also come in for free through their job alert emails ([docs/job-alerts.md](docs/job-alerts.md)). LinkedIn alerts are tested; the others are best effort.
- `cv_factcheck.py` catches unsupported numbers, dates and names, not rewording that changes meaning. Read every CV.
- **Platform & responsive limitations:** Windows and Linux installers are built by GitHub Actions, but native Windows 10/11 and Linux desktop runtimes have not been manually verified on physical hardware (Windows file locking and atomic-write retries are verified via mocked unit tests on macOS). Responsive refinements for 4-card KPI wrapping around `960px` viewport widths and narrower Tracker table ergonomics remain deferred to a follow-up pass.
- Inside the app, supported CLI agents (`Claude Code`, `Codex CLI`, `Antigravity CLI`) run in restricted text-only/approval-gated modes; full details are in [docs/roadmap-and-limitations.md](docs/roadmap-and-limitations.md).
- No tool fixes a weak portfolio or a poor fit. This one stops you wasting effort on the wrong listings.

## Why this exists

I am a UX designer. I used AI to look for work and the results were poor: many rejections, and applications asking how I use AI in my job. I wanted to bring UX craft to the big agent-workflow repos and make something useful from day one, easy for creatives with no AI background. This is that, built with Claude and used on my own search. It is also my portfolio. [Read the story](https://joselblas.github.io/hireframe/story/).

My own search, 3 August to 30 November 2026: 402 listings logged, 167 stopped at a gate, 150 applications, 68 rejections, 1 interview. One person's data. The tool did not fix the market. It made the search clearer.

Built by [Jose L. Blas](https://joselblas.com), product designer, during a real search for remote roles from Spain.

## Credits and license

Inspired by [career-ops](https://github.com/career-ops-hq/career-ops), which takes a similar markdown-and-CLI approach. hireframe is a smaller, independent work with a different focus: gate-first screening, geography checks for non-US applicants, fact-checked CVs, any model including local ones, and a calm dashboard.

MIT license. See `LICENSE`. Formerly `jobops-kit`: if you installed `jobops-` or `faind-` skills, remove them; your private folder keeps working.

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Accessibility](ACCESSIBILITY.md) · [Audit, 1 December 2026 (historical)](docs/audit-2026-12.md) · [Use cases](docs/use-cases.md)
