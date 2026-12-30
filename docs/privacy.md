# Privacy and security

Spanish version: [privacy.es.md](privacy.es.md).

**Short version.** hireframe has two layers. The dashboard, your files, the daily run and the gates are always local. The AI is your choice: a model on your own computer (nothing about you leaves it), or a cloud agent such as Claude, Codex or Gemini (what it reads is processed by that provider under your account's settings). With `PRIVACY=local-only` the code refuses to send your files to any model that is not on your computer. See [models.md](models.md).

## Layer 1: on your computer

| Thing | Where it lives | What leaves your computer |
|---|---|---|
| The dashboard (`app/`) | Your browser, via `hireframe.command` / `scripts/serve.py` (`127.0.0.1`), from a file, or from the demo page | Nothing external. No analytics, no accounts, no fonts or scripts from other sites |
| `tracker.csv`, `career-context.md`, `profile.yml`, `sources.csv`, `today.json`, `activity.csv`, `dreams.csv`, `automation.json`, `usage-limits.json`, `executions.jsonl`, `tasks.json`, `chat.json`, `cache/efficiency-cache.json` | Outside the repo at `~/hireframe-private` by default (older installs: `~/Documents/hireframe-private`; path stored in `~/.config/hireframe/config`) | Nothing |
| The daily run (`hireframe daily`, started by your computer's own scheduler) | Your computer | Requests for public job listings to the sources in `sources.csv`. They carry nothing about you |
| A local model (Ollama, LM Studio, llama.cpp) | Your computer, at `127.0.0.1` | Nothing |
| Reading your CV (`scripts/cv_import.py`, `scripts/pdf_text.py`) | Your computer | Nothing. No AI and no online service is used to read the file |
| Your portfolio | You give the link in the chat | One request to that page, as any browser would make |
| The scripts (`scripts/`) | Your computer | Requests to public job boards for postings, and to the page of a job when you ask to prepare it. Your answers go into a form only in the browser on your computer, and you press Submit |
| API credentials (`scripts/secrets_store.py`) | macOS Keychain (`io.hireframe.secrets`), Linux `secret-tool`, or `0600` file fallback (`~/.config/hireframe/secrets`) | Never returned to the frontend or stored in `localStorage`. Note: the `0600` file fallback relies on OS file permissions, not file-level encryption |
| The local server (`scripts/serve.py`) and folder link | Loopback only (`127.0.0.1`) with a per-session random token, or browser file handle | Nothing leaves your computer |
| The desktop app (`desktop/`, Tauri v2) | Your computer; runs the same local server | One request to GitHub Releases to check for updates (at start and when you ask). Nothing about you is sent. Updates install only after you confirm |
| CLI agents started by the app (`scripts/cli_agent_runner.py`) | A throwaway temporary folder on your computer, tools turned off for text tasks. When you ask an agent to prepare an application, it also gets your folder and the browser | The prompt goes to that agent's provider under your account. Your Hireframe API keys are not passed to it. Refused with `PRIVACY=local-only` |

How we checked: when opened directly as a file, we loaded nine dashboard pages and recorded every network request; there were four, all to the dashboard's own local files, with no external `fetch`, `XMLHttpRequest` or beacon. When launched via `hireframe.command` or `scripts/serve.py`, the page uses `fetch` strictly against the local loopback server (`127.0.0.1`) with a random per-session token and `Host`/`Origin` validation to read and write whitelisted files in your private folder. You can verify this in your browser's developer tools under **Network**.

One caveat. If you open the live demo at `joselblas.github.io`, the page itself is loaded from GitHub, as any web page is. Your tracker is never sent there. To avoid even that, run `hireframe.command` / `scripts/serve.py` locally or open `app/index.html`.

## Layer 2: the assistant

**With a local model** (`PRIVACY=local-only`), this layer is on your computer too. Skip to [the assistant's own limits](#the-assistants-own-limits).

**With a cloud agent or model**, for example Claude in your Claude account: What you type, the files you attach to a chat and the files you upload to a Project go to Anthropic's servers so Claude can read them. How they are kept, and whether they can be used to improve Claude, depends on your account type and your privacy settings.

Do this once:

1. In Claude, open **Settings, then Privacy**.
2. Read the **Help improve Claude** setting and choose what you want.
3. Know how to delete a chat or a Project file when you are done.

Anthropic explains the setting here: https://privacy.claude.com/en/articles/12109829-how-do-i-change-my-model-improvement-privacy-settings. Policies change, so read the current page rather than trusting a summary, including this one.

### What the assistant sees

Only what you give it: your CV, the facts you confirm in the interview, your search rules, your tracker if you upload it, and the listings it reads on the web. It cannot see the rest of your computer. It cannot reach your private folder unless you attach a file.

### What to keep out

You do not need these for a good search, so leave them out:

- Government ID numbers, bank details, health information.
- Details of a project under NDA. Write the method and your role, not the client or the numbers.
- References' phone numbers and private emails. Names and roles are enough.
- Salary history. Write the range you want, not what you earned.

`hireframe-start` asks you at the beginning what to keep out, and follows your answer.

## The assistant's own limits

These are rules in `AGENTS.md`, not guesses about behaviour:

- It never submits an application, sends a message or creates an account. You press the button.
- It never enters a password.
- It never invents a fact about you. Missing means blank, or a question.
- It logs what it checked, with the evidence, so you can see how it decided.

## If you want the most local setup

- Use the dashboard alone, with your own `tracker.csv`. Nothing is sent anywhere.
- Use the scripts alone. Same.
- Use a local model (Ollama or LM Studio) with `PRIVACY=local-only`, and a local agent (OpenCode or Goose pointed at that model) if you want forms filled too. Nothing about you leaves your computer. See [models.md](models.md).
- Use Claude Code, Codex or Gemini with your files on disk. The files stay on your computer, but the parts the agent reads are sent to its provider to be processed.

A cloud AI cannot work without the text it works on. hireframe keeps that to the minimum, lets you keep it all local, and tells you where the line is.

## Before you publish a fork

Run `python3 scripts/privacy_check.py`. Keep your real files out of the repo (`.gitignore` covers the standard paths), and check `git status` and the history before every push. The checklist is in [lessons-learned.md](lessons-learned.md).
