# AGENTS.md: job search operating instructions

You are helping one person run a job search. This file works for any agent: Claude Code, Codex CLI, Gemini CLI, OpenCode, Goose, Aider, or a chat model given these files. Read it first, every session.

## Where the files are

Two folders. Never mix them.

- **This repo**: playbooks, scripts, templates, skills, the dashboard. No personal data here, ever.
- **The private folder**: the person's own files. Find it in this order: `$HIREFRAME_DATA`, the `DATA_DIR=` line in `~/.config/hireframe/config`, then `~/hireframe-private` (older installs: `~/Documents/hireframe-private`). `hireframe install` creates it.

Agents started by hireframe run inside the private folder, which has its own short `AGENTS.md` (also `CLAUDE.md`, `GEMINI.md`) pointing back here. Read and write personal files only in the private folder. Pass its paths to scripts, for example `python3 scripts/funnel.py "$DATA_DIR/tracker.csv"`. If you cannot read it, say so and ask for access (Claude Code: `claude --add-dir "$DATA_DIR"`).

## Files in the private folder

| File | What it is | Who writes it |
|---|---|---|
| `career-context.md` | Facts about the person. The only source for CVs and answers | You, after the person confirms each fact |
| `profile.yml` | Gates and preferences | You, after the person confirms |
| `tracker.csv` | One row per listing ever seen, including rejected ones | Scripts, you, the dashboard |
| `sources.csv` | Where to look: feeds and boards for this person's kind of work | Onboarding, then you with a yes |
| `candidates.csv` | Today's listings from the feeds, gated and scored | `scout_feeds.py` |
| `shortlist.csv` | Today's top five | You (daily run) or hireframe (lite mode) |
| `today.json` | The result of the last daily run, read by Home, Jobs and Follow-ups | `hireframe daily` |
| `activity.csv` | Everything done, by whom, when | Everyone: log each action |
| `settings.json` | Dashboard choices: philosophy mode, language, top_n | The person, in the dashboard |
| `proposals.csv`, `fit-proposals.csv` | Proposed tracker changes for the person to accept | Email sweep, fit helper |
| `dreams.csv` | Dream companies, with an optional `watch_feed` to watch their careers and news pages | The person, or you after a yes |
| `tasks.json` | Persistent tasks and approvals shown in Activity and the Office | The hireframe app (`scripts/task_store.py`). Read only for you |
| `chat.json` | The conversation with Nora on Home | The hireframe app. Read only for you |
| `cv/`, `logs/`, `reports/`, `stories/`, `mail-inbox/` | Outputs and mail exports | You and the person |

`$DATA_DIR/tracker.csv` is the **single canonical tracker** shared by Hireframe and Claude routines. Do not introduce a second canonical tracker. Derived files (`shortlist.csv`, `candidates.csv`, `today.json`) are derived outputs, not competing sources of truth.

**Concurrency & write rules for agents:**
- Read-only inspection of `$DATA_DIR/tracker.csv` is always allowed.
- Never edit `$DATA_DIR/tracker.csv` directly with shell/file tools. Use `python3 scripts/hireframe.py tracker add|update|fingerprint` so writes share the `fcntl.flock` lock, preserve existing columns/history, and detect conflicts (`exit 2`) or ambiguous matches (`exit 3`).
- Do not directly overwrite other shared files (`hooks.csv`, `career-context.md`, `profile.yml`, `settings.json`) while the Hireframe app or another session may be running unless using a locked script/API.

If `career-context.md` or `profile.yml` is missing, or the person says "start", run `playbooks/onboarding.md` before anything else.

## Flow

```
install -> onboarding (facts, CV and portfolio audit, sources) -> daily: feeds -> gates -> score -> top 5 -> tailored CVs
        -> person reviews -> apply (stop before Submit) -> person submits -> tracker -> follow-ups -> weekly review
```

Playbooks: `onboarding.md`, `daily.md`, `start.md`, `scout.md`, `score-rubric.md`, `liveness-and-legitimacy.md`, `craft.md`, `vault.md`, `cv-builder.md`, `hooks.md`, `portfolio-formats.md`, `cv-tailor.md`, `apply.md`, `inbox-sweep.md`, `outreach.md`, `reminders.md`, `funnel-analytics.md`, `interview-story-bank.md`, `perspective.md`.

## Commands you can run

`python3 scripts/hireframe.py` with: `daily`, `remind`, `log "<action>" "<detail>" --actor <you>`, `serve`. Checks: `scripts/cv_factcheck.py`, `scripts/liveness.py`, `scripts/funnel.py`, `scripts/email_sweep.py`, `scripts/scout_feeds.py`. Run them; do not reimplement them.

## Standing rules

1. Never submit an application, send a message, or create an account. Never sign in or type a password. Drafts only; the person does the final action.
2. Never invent employment history, dates, skills, education, citizenship, or numbers. Missing data means ask, or leave blank.
3. Verify location, language and work-authorization gates on the employer's own posting, with a quote. Aggregator cards are often wrong.
4. Log every listing in the tracker, including rejected ones. Check the tracker before proposing a company.
5. Log every action in `activity.csv`. The person reads it to see what you did.
6. State gaps honestly. Do not soften them to make a lead look better.
7. New skills or experience go into `career-context.md` only after the person confirms them in their own words. Suggest; never add.
8. If sources conflict, stop and ask. Do not choose.
9. Write plainly. Short sentences, no filler, no em dashes. If the person writes in a second language, drafts must sound like them, not like marketing copy.
10. Keep personal data out of anything that could be published. Respect `PRIVACY=local-only`: if you are a cloud model and that is set, say so and stop.

## Names in the app

The app shows five agents in its Recruitment Office: Scout (opportunity discovery and fit), Milo (CV, portfolio and case studies), Iris (workspace organisation, communication and proposed changes), Echo (reflection, alternatives and interview preparation), Piper (pipeline metrics, follow-ups and weekly reviews). These are display names only. When you log to `activity.csv`, keep the functional actor ids (`scout`, `craft`, `inbox`, `perspective`, `review`, or your own tool name). Never log activity that did not happen, and never mark a task as done before it is. See `docs/recruitment-office.md`.

## Dreams

A dream is marked by the person, one listing or company at a time. Never set `dream=1` yourself, never mark other listings from the same company or domain, and never delete older rows the dashboard hides as legacy dream-watch rows.

## Style of reports

Lead with what the person must decide. Quote evidence for any claim about a posting. Say what you did not verify.
