# AI provider setup and Free Starter

## Status words

These are separate facts and the app never merges them.

| Word | Meaning |
|---|---|
| Installed | The program is found on this computer. |
| Authenticated | A real request was answered, so the sign-in works. Not checked until a test runs. |
| Available | Installed, enabled, allowed by your privacy setting and usable by Hireframe. |
| Tested | A real, harmless text request was sent and answered. |
| Working | Tested, authenticated and available together. Only then is a provider shown as Ready. |

## Which tools Hireframe can run

Hireframe runs a CLI agent only through a text-only contract it has verified (`scripts/cli_agent_runner.py`, `AGENT_CONTRACTS`).

- Supported: Claude Code, Codex CLI, Gemini CLI, OpenCode (2.x or later) and Mistral Vibe.
- Detected but not run: Antigravity CLI. In plan mode it wrote a plan file instead of answering, and no flag turns its tools off.
- Goose and Aider are listed only if already installed, and are not run: they are file-editing agents.

## Installing

Install uses the official package (npm, `uv` for Mistral Vibe) with a private prefix in `~/.hireframe/tools`. It needs your explicit consent, shows the exact command, uses no sudo and does not edit shell profiles. Sign-in is done in the provider's own terminal or browser flow. Hireframe never sees passwords or tokens.

## Switching

The button at the top of Home (`scripts/ai_switch.py`) sits on top of all this: Automatic, one named AI, or none. It asks before the first use of an online or paid AI. If the current one fails, only a free or included provider that has passed its test can take over.

## Free Starter: not yet validated with real providers

Free Starter has only been tested with fake executables and a temporary config. It has not been run against a real Codex, Gemini or Claude account. Until it has:

- Do not read its routing as proven. Run "Test" on each provider first and check Activity after the first tasks.
- Quota figures are estimates from a stated scenario. Providers do not report remaining quota. Measured values appear only after requests are recorded.

Rules it follows: no paid API model is selected, a subscription only counts after you confirm you are not using an API key, cloud-backed CLIs need your OK to send task text, and scheduled runs do not use CLI agents unless you allow that in Automation.

## Known debt

- None recorded here. The release-workflow race seen in v0.14.0 was fixed in v0.15.0 (see `docs/release-process.md`).
