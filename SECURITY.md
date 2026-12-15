# Security policy

## What this project is

hireframe (formerly `jobops-kit`) is a local-first job search workspace. It runs on your own computer:

- a dashboard (`app/`) served by a small local server (`scripts/serve.py`) on `127.0.0.1` only, with a random token per session and `Host`/`Origin` checks;
- a desktop app (Tauri v2, `desktop/`) that wraps the same dashboard and server;
- Python scripts (standard library only), playbooks and skills for AI agents.

There is no hireframe account system, no hosted backend and no telemetry. Network requests happen only for: public job feeds you approved in `sources.csv`; AI providers you configure yourself (none if you use a local model); and, in the desktop app, the update check against GitHub Releases. The demo page uses fictional data.

### Security measures in place

- **Credentials:** API keys are stored in macOS Keychain (`io.hireframe.secrets`), Linux `secret-tool`, or a `0600` file as fallback. They are never returned to the frontend, written to logs or stored in `localStorage`.
- **Shared files:** atomic writes, cross-process `fcntl.flock` locks (not available on Windows), SHA-256 fingerprints and HTTP 409 on stale saves.
- **CLI agents:** run with argument arrays (no shell), an environment allowlist that drops Hireframe-managed keys, a throwaway working folder, and size and time limits. Only agents with an enforceable tool-disabled `text_only` mode are allowed (today: Claude Code). Others fail closed. The working folder is not an OS sandbox, which is why tools must be disabled.
- **Approvals:** submitting, sending messages, creating accounts, entering passwords, payments, legal declarations and unverified information always need explicit approval, at every automation level.
- **Desktop app:** four IPC commands, each with an explicit permission and an origin check (`verify_command_origin`); the remote origin is limited to `http://127.0.0.1:*`; external links are limited to HTTP and HTTPS; updates are signature-checked and installed only after you confirm. The app is not notarized by Apple.

That means the realistic security problems are:

- **Personal data leaking into the repository or a fork**, such as a real tracker, CV, career file, email export or name.
- **Local server or dashboard bugs**, for example unsafe handling of a CSV or markdown file, an injection through content loaded into the dashboard, or a way for another site to reach the local server.
- **Desktop IPC bugs**, such as a command reachable from an unexpected origin, or a link opener that accepts non-web schemes.
- **Agent escapes**, such as a CLI agent run with tools enabled, or credentials passed to a subprocess.
- **Skill or playbook instructions** that could make an assistant submit, send, create an account or reveal private files against the rules in `AGENTS.md`.

## Supported versions

Only the latest release and the current `master` branch are maintained. Desktop users get fixes through Check for Updates.

## How to report

Please do not open a public issue for a security problem.

Email ux@joselblas.com with:

- what you found and where (file, page or skill),
- how to reproduce it,
- what you think the impact is.

If private vulnerability reporting is enabled on the repository, you can use the Security tab instead.

You will get a first reply within about a week. This is a one-person project, so fixes depend on time, but anything that could expose personal data is treated as the highest priority.

## If you find your own data in the repository

Tell the maintainer the same way. Include the file and line and what should be removed. Run `python3 scripts/privacy_check.py` before publishing any fork of your own.

## What counts as out of scope

- Findings that need access to your own computer or your own browser profile.
- The behaviour of Claude, your browser, GitHub or other services. Report those to their owners.
- Missing HTTP headers on the demo site hosted by GitHub Pages.
- macOS Gatekeeper warnings caused by the app not being notarized (known, see `docs/roadmap-and-limitations.md`).
