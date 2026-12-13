<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe: the AI job search kit for designers

*Find your dream job, without pausing the rest of your search.* hireframe runs a careful, private job search on your own computer. Every morning it leaves up to five jobs that fit your CV, with tailored CVs ready. It fills the forms. **You review everything and press Submit.** It never invents anything about you.

For UX, UI and product designers who have never used Git, code or an AI agent. Works with Claude, Codex, Gemini, or a model running on your own computer.

[Español](README.es.md) · [Live demo](https://joselblas.github.io/hireframe/app/) · [Set up](https://joselblas.github.io/hireframe/setup/) · [Story](https://joselblas.github.io/hireframe/story/) · [Architecture](docs/architecture.md) · [Efficiency](docs/efficiency.md) · [Privacy](docs/privacy.md) · [Models](docs/models.md)

![Today: five jobs ready to send](docs/screenshots/today-light.png)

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

Set `PRIVACY=local-only` (the default when you have no cloud agent) and the code refuses to send your files to any model that is not on your computer. Details and model suggestions: [docs/models.md](docs/models.md).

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

## The dashboard

Light by default with a dark option, English and Spanish, keyboard and screen reader friendly (axe-core checks pass on every page, WCAG 2.1 AA).

| Today | Activity | Dark |
|---|---|---|
| ![Today](docs/screenshots/today-light.png) | ![Activity](docs/screenshots/activity-light.png) | ![Dark](docs/screenshots/today-dark.png) |

- **Today**: a point of view for your week at the top, then up to five jobs with score, gates, match, gap and the tailored CV; reminders; skills to check.
- **Overview**: funnel, odds of an interview with an honest range, fit, score against outcome, sources.
- **Tracker**: every listing ever seen, editable, saved straight to your file.
- **Settings (`#settings`)**: General, Profile, AI Providers (with workflow routing), Browser & Agents, Automation (4 levels + locked approval rules), Usage & Efficiency, and Privacy & Security.
- **Log an update**, **Follow-ups**, **Proposed updates**, **CV and portfolio**, **Proof**, **Weekly review**, **Activity**, **Steady**.

## Under the hood

Everything is context, written as text. Claude or any agent works from plain files: who you are (`career-context.md`), what you want (`profile.yml`), what you have done (`tracker.csv`), where to look (`sources.csv`). Change a file, change what happens.

| Part | Where |
|---|---|
| Agent rules for any tool | `AGENTS.md` |
| Playbooks: onboarding, daily, scout, gates, craft, CV, apply, inbox, outreach, reminders, perspective | `playbooks/` |
| Claude skills (same playbooks, condensed) | `skills/`, zipped to `dist/skills/` by the installer |
| Scripts, Python standard library only | `scripts/`: `hireframe.py`, `scout_feeds.py`, `llm.py`, `providers.py`, `secrets_store.py`, `profile_store.py`, `automation.py`, `context_engine.py`, `cache_store.py`, `router.py`, `usage.py`, `cv_factcheck.py`, `liveness.py`, `email_sweep.py`, `funnel.py`, `perspective.py`, `serve.py`, `privacy_check.py` |
| Dashboard, no framework | `app/` (`app.js`, `onboarding.js`, `settings.js`, `philosophy.js`, `philosophy-voices.json`, `perspective-lines.json`) |
| Desktop wrapper (macOS & Windows beta) | `desktop/` (Tauri v2) |
| Tests | `python3 -m unittest discover -s tests -v` |

## Principles

- **Gates before scores.** Remote mode, geography, language, work authorization and legitimacy, checked on the employer's own posting, with quoted evidence, before any CV work.
- **Facts only.** Every CV and answer comes from `career-context.md`. `cv_factcheck.py` flags numbers, dates and names it does not contain.
- **Works from outside the US.** Country lists are verified, not assumed from the word "remote".
- **Honest about gaps.** Gaps in fit are stated, not softened. Five weak jobs are not better than two good ones.
- **You press the button.** Always.

## Limits

- Feeds cover Greenhouse, Lever, Ashby, Remotive, Remote OK and RSS. Other boards, including LinkedIn, Indeed and national job boards, need an agent with a browser (`enabled=manual` in `sources.csv`). They run in your own logged-in browser: the agent asks you to log in when needed and never types a password for you. Every daily summary also asks you for more sources.
- Rule gates catch the common cases. Unclear ones are marked `unclear`, not passed. Read them.
- Small local models (under about 14B parameters) score unevenly. The dashboard says which scorer was used.
- Form filling needs an agent with a browser. Without one, `hireframe apply` opens each posting, and **Copy for chat** on each job gets a CV summary and answers from any chat, fact checked.
- LinkedIn, Indeed, InfoJobs and Tecnoempleo also come in for free through their job alert emails ([docs/job-alerts.md](docs/job-alerts.md)). LinkedIn alerts are tested; the others are best effort.
- `cv_factcheck.py` catches unsupported numbers, dates and names, not rewording that changes meaning. Read every CV.
- The Windows installer is new and not yet tested on Windows.
- No tool fixes a weak portfolio or a poor fit. This one stops you wasting effort on the wrong listings.

## Why this exists

I am a UX designer. I used AI to look for work and the results were poor: many rejections, and applications asking how I use AI in my job. I wanted to bring UX craft to the big agent-workflow repos and make something useful from day one, easy for creatives with no AI background. This is that, built with Claude and used on my own search. It is also my portfolio. [Read the story](https://joselblas.github.io/hireframe/story/).

My own search, 3 August to 30 November 2026: 402 listings logged, 167 stopped at a gate, 150 applications, 68 rejections, 1 interview. One person's data. The tool did not fix the market. It made the search clearer.

Built by [Jose L. Blas](https://joselblas.com), product designer, during a real search for remote roles from Spain.

## Credits and license

Inspired by [career-ops](https://github.com/career-ops-hq/career-ops), which takes a similar markdown-and-CLI approach. hireframe is a smaller, independent work with a different focus: gate-first screening, geography checks for non-US applicants, fact-checked CVs, any model including local ones, and a calm dashboard.

MIT license. See `LICENSE`. Formerly `jobops-kit`: if you installed `jobops-` or `faind-` skills, remove them; your private folder keeps working.

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Accessibility](ACCESSIBILITY.md) · [Audit, December 2026](docs/audit-2026-12.md) · [Use cases](docs/use-cases.md)
