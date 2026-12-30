<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="design/brand/assets/wordmark-dark.svg"><img src="design/brand/assets/wordmark-light.svg" alt="hireframe" height="64"></picture></p>

# hireframe

**Your job search, run from one chat on your own computer.**

Drop your CV. Hireframe reads it, looks for jobs that fit, writes a CV for each one and fills in the application form. You check it and press Submit.

![Hireframe Home: a chat with Nora on the left, the team working in their office on the right](docs/screenshots/home/home-light-en.png)

*Example data. The person and the companies are made up.*

[Download](https://github.com/joselblas/hireframe/releases/latest) · [Try the demo](https://joselblas.github.io/hireframe/app/) · [Setup guide](https://joselblas.github.io/hireframe/setup/) · [Español](README.es.md)

## Start

1. **Install.** Get the app from the [latest release](https://github.com/joselblas/hireframe/releases/latest): `.dmg` for Mac (Apple silicon), `-setup.exe` or `.msi` for Windows, `.AppImage`, `.deb` or `.rpm` for Linux. It needs Python 3.8 or later.
2. **Drop your CV** in the chat. PDF, Word or text. Check what Nora read and correct it. Nothing is saved before you confirm.
3. **Say what you want.** "Find new jobs." "Only remote, from 45k." "Prepare the best 3." "Switch to Ollama."

The Mac app is not notarized by Apple yet, so macOS warns you the first time. The Windows and Linux apps are built automatically and have not been tested by hand on real machines.

Prefer the terminal? This installs the same thing plus the `hireframe` command:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

## What it does

- **Reads your CV and portfolio.** Your facts go to a text file you own. Every CV is built from that file and checked against it. What you have not confirmed is not written.
- **Looks in the right places.** Sources are chosen for your job and country. Your conditions (remote, region, language, companies to avoid) are applied before any score, with the sentence from the listing as proof.
- **Prepares the application.** A CV for that job, answers to the questions, and the form filled in a browser on your computer. Missing answers are left blank and shown to you.
- **Stops before Submit.** It never submits, sends a message, creates an account or types a password.
- **Keeps track.** What you sent, who has not answered, and what is waiting for you.

Job boards that allow automatic reading mostly list remote work. For jobs near you, Hireframe opens ready-made searches on LinkedIn, Indeed and local boards, and you paste the link of the one you like.

## The office

You talk to **Nora**. She hands the work to the team, and you see them do it.

| | |
|---|---|
| **Scout** | finds jobs, checks your conditions, scores the fit |
| **Milo** | CVs, portfolio, applications |
| **Iris** | tracker and mail, with proposed changes for you to accept |
| **Echo** | interview practice and a second point of view |
| **Piper** | numbers, follow-ups, weekly review |

Characters move only when real work runs. Steps that finish too fast to see are shown one after the other. If your system asks for less motion, they stay still. More in [docs/recruitment-office.md](docs/recruitment-office.md).

## Use the AI you have

Change it in the chat or with the button at the top. Your profile, history and drafts stay the same.

| You have | Where your data goes |
|---|---|
| Ollama, LM Studio or llama.cpp | Nowhere. It stays on your computer |
| Claude Code, Codex CLI, Gemini CLI, OpenCode, Mistral Vibe | To that provider, under your account |
| An API key (OpenAI, Anthropic, Google, Mistral) | To that provider, and it charges you per use |
| Nothing | Nowhere. Search, filters, tracking and CVs work with fixed rules |

The first time you pick an AI that works online, or one that charges, Hireframe asks. If the one you use fails, a free or included one that you have already tested takes over. It never moves to a paid one by itself. Details: [docs/models.md](docs/models.md).

## Your data

Everything is in one folder on your computer, as text and CSV files you can open. No account, no analytics, no telemetry. The app only listens on your own machine. With `PRIVACY=local-only`, the default, nothing about you goes to an online AI. See [docs/privacy.md](docs/privacy.md).

## If you want more control

- **Cmd or Ctrl + K** jumps to any page or sends a request.
- **Show me the plan first** lists the steps before anything runs.
- **Jobs, Tracker, Board and Numbers** show the same data in full.
- **Settings, Advanced** picks an AI per task and sets the browser and usage limits.
- **Terminal:**

| Command | What it does |
|---|---|
| `hireframe daily` | Today's search, filters and scores |
| `hireframe serve` | Open the app in your browser |
| `hireframe apply` | Fill in forms, stopping before Submit |
| `hireframe remind` | Follow-ups due |
| `hireframe doctor` | What was found on your computer |
| `hireframe model` | Choose or test a model |
| `hireframe schedule install \| status \| remove` | The daily run |

Any agent can also work on your folder directly: [AGENTS.md](AGENTS.md) has the rules and `playbooks/` the steps.

## Documentation

[Usage](docs/usage.md) · [Use cases](docs/use-cases.md) · [Application preparation](docs/application-preparation.md) · [Job sources and records](docs/web-intelligence.md) · [Architecture](docs/architecture.md) · [Limitations](docs/roadmap-and-limitations.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Accessibility](ACCESSIBILITY.md)

MIT License, see [LICENSE](LICENSE). Built by [Jose L. Blas](https://joselblas.com). Inspired by [career-ops](https://github.com/career-ops-hq/career-ops).
