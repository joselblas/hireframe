# Set up hireframe

Spanish version: [setup.es.md](setup.es.md). Illustrated version: https://joselblas.github.io/hireframe/setup/

One command installs everything in about two minutes. Then a 15-minute conversation gets hireframe to know you. You do not write code and you do not fill in templates. **Everything is context, written as text:** a few files describe you and what you want, and the assistant reads them. It never guesses.

## What you need

| You need | Why |
|---|---|
| A Mac, a Linux computer, or Windows (beta) | hireframe runs on your own computer |
| Python 3.8 or later | The installer and the scripts. A Mac offers to install it the first time |
| Your CV, as a file | hireframe starts from it and asks you to confirm each fact |
| An AI, any of these | Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose or Aider; or a local model in Ollama or LM Studio; or Claude on the web. See [models.md](models.md) |

## 1. Install (one step, about two minutes)

macOS or Linux, in Terminal:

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

You should see the dashboard on the Today page, saying setup is not finished yet.

To accept every default without questions: `curl -fsSL .../install.sh | bash -s -- --yes`.

### Or use the desktop app

Download the app from the [latest release](https://github.com/joselblas/hireframe/releases/latest): `.dmg` for macOS (Apple silicon), `.msi` or `-setup.exe` for Windows. It opens the same dashboard with its own local server. It checks for updates when it starts and from **Check for Updates…** in the menu, and always asks before installing. The app is not notarized by Apple yet, so macOS may warn you the first time. The Windows app has not been tested by hand yet.

The app needs Python 3.8 or later on your computer, because it runs the same local server. The `hireframe` terminal command, the agent instructions and the Claude skills come from the install command above.

## 2. Say start (about 15 minutes)

In Terminal:

```sh
hireframe start
```

Your agent opens and follows `playbooks/onboarding.md` with you:

1. **Your facts.** It reads your CV and proposes each section. You confirm, fix or leave blank. A blank is safe. A guess is not. It writes `career-context.md` and `profile.yml` in your private folder.
2. **CV and portfolio audit.** Three fixes for each, ranked, with the line they apply to, saved in `reports/`. It changes nothing on its own.
3. **Where to look.** It researches sources for your kind of work, region and language, shows you the list, and writes `sources.csv` when you agree.
4. **First five jobs.** It runs the first search and leaves up to five in the dashboard.

If `hireframe` is not found, use `python3 ~/hireframe/scripts/hireframe.py start`, or add `~/.local/bin` to your PATH.

**No agent? Use any chat, free ones included.** Open the dashboard (`hireframe serve`), go to Today and press **Start with any chat**: copy the text, paste it into ChatGPT, Gemini or Claude, answer its questions, and paste its final answer back. You read and fix each file before it is saved. In Terminal the same is `hireframe chat start`. Later, each job on Today has **Copy for chat** for a tailored CV summary and answers, fact checked when you paste them back. Which path fits you: [use-cases.md](use-cases.md). For LinkedIn and Indeed without a browser: [job-alerts.md](job-alerts.md).

**Using Claude on the web instead of an agent?** In Claude open **Settings, Skills**, add the zips from `~/hireframe/dist/skills/`, make a Project called "Job search", attach your CV and type `Start`. Save the files it gives you in your private folder. The daily run on your computer then uses lite mode.

## 3. Every day

| When | What happens | What you do |
|---|---|---|
| Morning, on its own | `hireframe daily`: feeds, gates, scores, up to five jobs, tailored CVs, reminders, a point of view | Nothing. You get a notification |
| When you have time | Open the dashboard (`hireframe serve`), read Today | Pick what to send |
| Applying | `hireframe apply`: the agent opens each form, fills it, stops before Submit | Read every answer. Press Submit yourself |
| Replies arrive | With `MAIL=mbox`, export your inbox into `mail-inbox/` in your folder; the next run proposes updates | Accept or skip each under Proposed updates |
| After 14 and 30 days of silence | A reminder with a draft | Send it yourself, or not |
| Mondays | A reminder for the weekly review | Five minutes |

Everything the assistant and hireframe do is listed under **Activity**.

## Change anything

| To change | Do this |
|---|---|
| Agent or model | `hireframe install --reconfigure` or `hireframe model` |
| Daily time | Edit `DAILY_TIME=` in `~/.config/hireframe/config`, then `hireframe schedule install` |
| Number of jobs a day | `top_n` in `settings.json` in your folder |
| Point of view | Top of Today, or Steady: Mode, and Never show me for traditions you do not want |
| Your gates | Say it to your agent, or edit `profile.yml` |
| Where it looks | Say it to your agent, or edit `sources.csv` |
| Stop the daily run | `hireframe schedule remove` |

Update hireframe by running the install command again. Your folder is never touched. The desktop app updates itself, after asking you.

## The rules the assistant follows

It never submits an application, sends a message, creates an account or types a password. You press the final button every time. It never invents anything about you. See `AGENTS.md`.

## If something looks wrong

| You see | Try |
|---|---|
| `hireframe: command not found` | Use `python3 ~/hireframe/scripts/hireframe.py ...`, or add `~/.local/bin` to your PATH |
| `hireframe doctor` finds no agent | Install one (see [models.md](models.md)), then `hireframe install --reconfigure`. Lite mode works meanwhile |
| The daily run did not happen on a Mac | If your folder is in Documents, macOS blocks background access. Move it to `~/hireframe-private` and reinstall, or give python3 Full Disk Access |
| Today says the agent was refused | `PRIVACY=local-only` is set and your agent is a cloud one. Choose a local model, or allow it with `hireframe model` |
| A source keeps failing | See Activity. Turn it off with `enabled=no` in `sources.csv` |
| The scores look odd | Check which scorer was used under each job. A rough keyword score is only a hint |
| The assistant invents a fact | It should not. Correct it, and fix `career-context.md` |
| A listing said remote but is not | Expected. Gates are checked on the employer's page. The row records the reason |

## Keep your data private

Your files live outside the repo and are gitignored by name too. Run `python3 scripts/privacy_check.py` before you publish a fork. See [privacy.md](privacy.md).
