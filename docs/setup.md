# Set up hireframe

Spanish version: [setup.es.md](setup.es.md). Illustrated version: https://joselblas.github.io/hireframe/setup/

Install the app or run one command. Then drop your CV in the chat and check what it understood. You do not write code and you do not fill in templates. **Everything is context, written as text:** a few files describe you and what you want, and the assistant reads them. It never guesses.

## What you need

| You need | Why |
|---|---|
| A Mac, a Linux computer, or Windows (beta) | hireframe runs on your own computer |
| Python 3.8 or later | The installer and the scripts. A Mac offers to install it the first time |
| Your CV, as a file (PDF, Word or text) | hireframe starts from it and asks you to confirm what it read |
| An AI, if you want one | Optional. Search, filters, tracking and CVs work with fixed rules. With an AI the text and the scores are better. See [models.md](models.md) |

## 1. Install

### The desktop app

Download it from the [latest release](https://github.com/joselblas/hireframe/releases/latest): `.dmg` for macOS (Apple silicon), `-setup.exe` or `.msi` for Windows, `.AppImage`, `.deb` or `.rpm` for Linux. It needs Python 3.8 or later on your computer. It checks for updates when it starts and from **Check for Updates…** in the menu, and always asks before installing.

The app is not notarized by Apple yet, so macOS warns you the first time. The Windows and Linux apps are built automatically and have not been tested by hand on real machines.

### Or one command, in Terminal

This opens the same app in your browser. It also adds the `hireframe` command, the instructions for agents and the Claude skills. macOS or Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
```

Windows (beta, not yet tested on Windows), in PowerShell:

```powershell
irm https://raw.githubusercontent.com/joselblas/hireframe/master/install.ps1 | iex
```

Prefer to download first? On GitHub press **Code**, then **Download ZIP**, unzip it, and double-click `hireframe.command` (Mac) or run `./install.sh`.

The installer tells you what it does at each of its seven steps:

1. **Looks at your computer:** agents, local models, browsers, mail app, scheduler.
2. **Your private folder:** `~/hireframe-private`, outside the hireframe folder so updates never touch your data.
3. **Your assistant and model:** it suggests what it found. If it is a cloud agent, it asks whether that agent may read your files. Say no to keep everything on your computer.
4. **Your preferences:** language, time of the daily run, the point of view you want on hard days, how to follow up on email.
5. **Files, skills and instructions:** your empty tracker, a starter `sources.csv`, agent instructions in your folder, skills for Claude Code, skill zips for Claude on the web, and a `hireframe` command.
6. **Daily schedule:** a run every morning on your computer.
7. **First run and dashboard:** it opens the dashboard at `127.0.0.1`.

You should see Home: a chat with Nora, who asks for your CV, and the team in their office next to it.

To accept every default without questions: `curl -fsSL .../install.sh | bash -s -- --yes`.

## 2. Drop your CV

1. **Drop the file in the chat**, or press **Add CV**. PDF, Word or text. No AI is needed for this.
2. **Check the card.** It shows what Nora read: name, role, place, experience, skills, languages. Correct what is wrong. A blank is safe, a guess is not. Nothing is saved before you confirm. Then hireframe writes `career-context.md` and `profile.yml` in your private folder and picks job sources for your role and country.
3. **Say what you want.** "Find new jobs." "Only remote, from 45k." "Here is my portfolio: https://..." "Prepare the best 3."

You can also paste the link of a job you found yourself.

### A longer interview, with an agent

If you use Claude Code, Codex, Gemini CLI or another agent, this goes deeper. In Terminal:

```sh
hireframe start
```

Your agent opens and follows `playbooks/onboarding.md` with you:

1. **Your facts.** It reads your CV and proposes each section. You confirm, fix or leave blank. A blank is safe. A guess is not. It writes `career-context.md` and `profile.yml` in your private folder.
2. **CV and portfolio audit.** Three fixes for each, ranked, with the line they apply to, saved in `reports/`. It changes nothing on its own.
3. **Where to look.** It researches sources for your kind of work, region and language, shows you the list, and writes `sources.csv` when you agree.
4. **First five jobs.** It runs the first search and leaves up to five in the dashboard.

If `hireframe` is not found, use `python3 ~/hireframe/scripts/hireframe.py start`, or add `~/.local/bin` to your PATH.

**Prefer a chat you already have, free ones included?** Run `hireframe chat start`: it copies a text for you to paste into ChatGPT, Gemini or Claude. Answer its questions, copy its final answer, and run `hireframe chat start --answer`. You read each file before it is saved. For a tailored CV summary and answers for one job, use `hireframe chat job 1` the same way. They are fact checked when you bring them back. Which path fits you: [use-cases.md](use-cases.md). For LinkedIn and Indeed without a browser: [job-alerts.md](job-alerts.md).

**Using Claude on the web instead of an agent?** In Claude open **Settings, Skills**, add the zips from `~/hireframe/dist/skills/`, make a Project called "Job search", attach your CV and type `Start`. Save the files it gives you in your private folder. The daily run on your computer then uses lite mode.

## 3. Every day

| When | What happens | What you do |
|---|---|---|
| Morning, on its own | `hireframe daily`: feeds, gates, scores, up to five jobs, tailored CVs, reminders, a point of view | Nothing. You get a notification |
| When you have time | Open the app. Home says what is new and what needs you | Pick what to send |
| Applying | "Prepare the best 3", or **Prepare** on a job: a CV for that job, and the form filled if the browser can open it. It stops before Submit. With an agent: `hireframe apply` | Read every answer. Press Submit yourself |
| Replies arrive | With `MAIL=mbox`, export your inbox into `mail-inbox/` in your folder; the next run proposes updates | Accept or skip each under Proposed updates |
| After 14 and 30 days of silence | A reminder with a draft | Send it yourself, or not |
| Mondays | A reminder for the weekly review | Five minutes |

Everything the assistant and hireframe do is listed under **Activity**.

## Change anything

| To change | Do this |
|---|---|
| Which AI | Say it in the chat ("Switch to Ollama"), or the button at the top of Home. In Terminal: `hireframe model` |
| Daily time | Edit `DAILY_TIME=` in `~/.config/hireframe/config`, then `hireframe schedule install` |
| Number of jobs a day | `top_n` in `settings.json` in your folder |
| Point of view | Steady: Mode, and Never show me for traditions you do not want |
| Your conditions | Say it in the chat ("Only remote"), or Settings, Profile, or edit `profile.yml` |
| Where it looks | Say it to your agent, or edit `sources.csv` |
| Stop the daily run | `hireframe schedule remove` |

Update hireframe by running the install command again. Your folder is never touched. The desktop app updates itself, after asking you.

## The rules the assistant follows

It never submits an application, sends a message, creates an account or types a password. You press the final button every time. It never invents anything about you. See `AGENTS.md`.

## If something looks wrong

| You see | Try |
|---|---|
| `hireframe: command not found` | Use `python3 ~/hireframe/scripts/hireframe.py ...`, or add `~/.local/bin` to your PATH |
| `hireframe doctor` finds no agent | You do not need one. To add it, see [models.md](models.md), then `hireframe install --reconfigure` |
| "I could not fill in the form" | The browser did not start, or the page has no form. The CV is ready: open the page and attach it |
| A search finds nothing | The sources that can be read automatically are mostly remote jobs. Use the ready-made LinkedIn, Indeed and local searches in Jobs, and paste a link in the chat |
| The daily run did not happen on a Mac | If your folder is in Documents, macOS blocks background access. Move it to `~/hireframe-private` and reinstall, or give python3 Full Disk Access |
| It says the agent was refused | `PRIVACY=local-only` is set and your agent is a cloud one. Choose a local model, or allow it with `hireframe model` |
| A source keeps failing | See Activity. Turn it off with `enabled=no` in `sources.csv` |
| The scores look odd | Check which scorer was used under each job. A rough keyword score is only a hint |
| The assistant invents a fact | It should not. Correct it, and fix `career-context.md` |
| A listing said remote but is not | Expected. Gates are checked on the employer's page. The row records the reason |

## Keep your data private

Your files live outside the repo and are gitignored by name too. Run `python3 scripts/privacy_check.py` before you publish a fork. See [privacy.md](privacy.md).
