# Models and agents: any AI, including one on your computer

Spanish version: [models.es.md](models.es.md).

## The short way

Press the button at the top of Home, or write "Switch to Ollama" in the chat. You choose **Automatic** (what you already have, free or included first), one named AI for everything, or **no AI**. Your profile, history and drafts stay the same.

- The first time you pick an AI that works online, or one that charges, hireframe asks.
- If the one you use fails, a free or included one that you have already tested takes over. It never moves to a paid one by itself.
- A different AI for each kind of task: **Settings, AI per task**.

The rest of this page is for people who want the detail.

## Two parts

hireframe has two parts that can use AI, and you choose each one:

- **The agent** does the work that needs judgment and a browser: the first interview, verifying postings on the employer's page, tailoring CVs, filling forms. Set with `AGENT=` in `~/.config/hireframe/config`.
- **The model** scores listings in lite mode, when no agent runs the daily search. Set with `MODEL_PROVIDER=` and `MODEL=`.

`hireframe install` finds what you have and picks for you. Change it any time with `hireframe install --reconfigure` or `hireframe model`. See what you have with `hireframe doctor`.

## Agents

| Agent | `AGENT=` | Where its model runs | Daily run (unattended) | Forms (`hireframe apply`) |
|---|---|---|---|---|
| Claude Code | `claude` | Anthropic | `claude -p ... --permission-mode acceptEdits` | Yes, with Claude in Chrome |
| Codex CLI | `codex` | OpenAI | `codex exec --sandbox workspace-write ...` | With a browser tool |
| Gemini CLI | `gemini` | Google | `gemini --approval-mode auto_edit -p ...` | With a browser tool |
| OpenCode | `opencode` | Any, including Ollama and LM Studio | `opencode run ...` | With a browser tool |
| Goose | `goose` | Any, including Ollama | `goose run -t ...` | With a browser tool |
| Aider | `aider` | Any, including Ollama | `aider --message ...` | No (it edits files, it does not browse) |
| None | `none` | | hireframe lite | hireframe opens each posting for you |

Every agent reads the same rules: `AGENTS.md` (Claude Code also reads `CLAUDE.md`, Gemini CLI `GEMINI.md`; the installer writes all three in your private folder). Agents run inside your private folder, so the files they write stay there.

Tools change their flags. If a run fails, check the agent log in `logs/agent-YYYY-MM-DD.log` and your tool's `--help`. You can set your own commands in the config, with `{p}` where the prompt goes:

```
AGENT_DAILY_CMD=opencode run --model ollama/qwen3:14b {p}
AGENT_APPLY_CMD=opencode
```

Codex runs with its network turned off inside the sandbox unless you allow it in its own settings. Without network it cannot open postings, so the daily run falls back to the feeds.

**Browser for forms.** Filling forms needs an agent that can drive a browser: Claude Code with Claude in Chrome, or any agent with a browser tool such as the Playwright MCP server. The person signs in to every site. The agent never types a password and never presses Submit.

## CLI agents inside the app

The table above is about agents running the playbooks as **your** agent (the daily run, `hireframe start`, `hireframe apply`). Separately, the app itself can send a single task to a CLI agent through `scripts/cli_agent_runner.py`. That runner is stricter:

| Agent | In-app runner | Why |
|---|---|---|
| Claude Code | Text tasks, and full application preparation with files and a browser | Tools can be turned off for text tasks, and allowed one by one for preparation. The only one tested end to end with a form (a local test form) |
| Codex CLI, Gemini CLI | Text tasks, and work on files | Same two modes. Form filling is not verified |
| OpenCode, Mistral Vibe | Text tasks only | Every tool is denied. If a tool runs anyway, the request fails |
| Antigravity CLI, Goose, Aider | Detected, not run | No verified way to run them with every tool disabled |

How a text task runs: an argument array (no shell), the prompt on stdin, an environment allowlist (your Hireframe API keys are not passed on), an empty temporary working folder, and limits on time, prompt size and output size. The temporary folder is not an OS sandbox, so the runner refuses any agent that cannot be run with tools off.

**Settings, AI** shows one state and one next step for each. Found, installed, signed in and tested are separate facts: a program that is installed is not shown as ready until a real, harmless request has been answered. Hireframe asks each tool whether it is already signed in and never reads or copies a token. Details in [provider-setup.md](provider-setup.md). Scheduled runs do not use CLI agents unless you allow it in Automation.

## Models for lite mode

| `MODEL_PROVIDER=` | Default address | Leaves your computer? |
|---|---|---|
| `ollama` | `http://127.0.0.1:11434/v1` | No |
| `lmstudio` | `http://127.0.0.1:1234/v1` | No |
| `llamacpp` | `http://127.0.0.1:8080/v1` | No |
| `openai` (or any OpenAI-compatible service, with `MODEL_URL=`) | `https://api.openai.com/v1` | Yes |
| `anthropic` | `https://api.anthropic.com/v1` | Yes |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta` | Yes |
| `none` | | Rough keyword score, no model |

Keys come from the environment (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), OS credential storage (`io.hireframe.secrets` in macOS Keychain or Linux `secret-tool`), or `~/.config/hireframe/secrets` (`0600` file fallback). Never from the repo.

You can also manage multiple providers, test connections, assign workflow routing, and select Efficiency Engine routing policies (`local_first`, `lowest_cost`, `lowest_latency`, `quality_first`, `user_selected`) in **Settings**, under **AI** and **AI per task** (`~/.config/hireframe/providers.json`). See [architecture.md](architecture.md) and [efficiency.md](efficiency.md).

Test the model: `hireframe model --test`.

## Running a model on your own computer

1. Install [Ollama](https://ollama.com) or [LM Studio](https://lmstudio.ai).
2. Download a model. For scoring, an instruction model of about 14B parameters or more works well on a laptop with 16 GB of memory or more, for example `ollama pull qwen3:14b`. On 8 GB, try a 7B to 8B model and expect rougher scores.
3. Run `hireframe model` and pick it. hireframe sets `PRIVACY=local-only`.

For a local agent too, install OpenCode or Goose and point it at the same model in its own settings. Then `hireframe install --reconfigure`.

Honest limits: small local models miss nuance and sometimes break the JSON format. hireframe falls back to the rough score when that happens, and the dashboard says which scorer was used for each job. Gates are never decided by a model, so they stay the same whatever model you use.

## `PRIVACY=local-only`

With this setting the code refuses to:

- send anything to a model whose address is not `127.0.0.1`, `localhost` or `::1`;
- start Claude Code, Codex CLI or Gemini CLI for the daily run or for forms (they send what they read to their provider).

OpenCode, Goose and Aider are allowed, because they can run local models. hireframe cannot check which model they use: set it in their own settings. The only network requests left are the public job feeds you approved in `sources.csv`. Nothing about you is in them.

Switch with `hireframe model`, or edit the line in `~/.config/hireframe/config`.
