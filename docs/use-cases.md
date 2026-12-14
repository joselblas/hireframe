# Use cases: what hireframe does with what you have

Spanish version: [use-cases.es.md](use-cases.es.md). Review of 5 December 2026, before testing with the first users. Since then the desktop app, the Recruitment Office and the in-app CLI runner were added (v0.6); see [roadmap-and-limitations.md](roadmap-and-limitations.md) for the current limits.

hireframe has to serve someone who pays for no AI at all and someone who already has a plan with an agent and a browser. This page says, case by case, what works today in each setup, what you do by hand, and what is still to build. It is the checklist for the onboarding review.

## The five paths

| Path | What you have | Cost | What it does for you |
|---|---|---|---|
| 1. No AI | Only hireframe | 0 | Reads public sources every morning, drops what does not fit with fixed rules, ranks by keywords, keeps the history |
| 2. AI on your computer | Ollama or LM Studio, 16 GB of memory or more | 0 | The same, with a better fit score. Nothing leaves your computer |
| 3. Free chat | ChatGPT, Gemini or Claude in the browser, unpaid | 0 | Path 1, plus copy and paste into the chat for what needs judgment: your facts, the CV for each job, the answers |
| 4. Free agent | Gemini CLI with your Google account | 0 (Google's daily limit) | An agent that works on its own: verifies postings, tailors CVs, researches sources. No browser of its own |
| 5. Paid plan with a browser | Claude Pro with Claude Code and Claude in Chrome, or ChatGPT Plus with Codex and a browser tool | From about 20 USD a month | Everything, on autopilot: also LinkedIn, Indeed and other sites with your login, and forms filled up to Submit |

Provider facts as of 5 December 2026 (they change often, check before publishing): Gemini CLI with a Google account gives up to 1,000 requests a day for free; Claude in Chrome is on paid plans only; Codex in the terminal starts at ChatGPT Plus.

**What never changes, on any path:** hireframe does not submit applications, send messages, create accounts or type passwords, and it invents nothing about you. You press Submit.

## Use cases

Key: **Yes** works today. **By hand** you do it with hireframe's help. **To build** see the list below. **To test** should work, not yet checked.

| # | I want to... | 1 No AI | 2 Local AI | 3 Free chat | 4 Free agent | 5 Paid |
|---|---|---|---|---|---|---|
| 1 | Install and see the dashboard | Yes | Yes | Yes | Yes | Yes |
| 2 | Turn my CV into confirmed facts (`career-context.md`) | With a free chat | With a free chat | Yes (Start with any chat) | Yes | Yes |
| 3 | Know where to look for my profile and country | With a free chat | With a free chat | Yes (same chat) | Yes | Yes |
| 4 | Get new jobs every morning without searching | Yes | Yes | Yes | Yes | Yes |
| 5 | Drop jobs whose title fits but whose description does not (remote, country, language) | Yes | Yes | Yes | Yes, and checks the employer's page | Yes, and checks |
| 6 | Know how well each job fits my CV | Rough (keywords) | Yes | By hand | Yes | Yes |
| 7 | Never read or apply to the same job twice: history | Yes | Yes | Yes | Yes | Yes |
| 8 | Search sites behind a login: LinkedIn, Indeed, InfoJobs | Yes, by email alerts | Yes, by email alerts | Yes, by email alerts | Yes, by email alerts | Yes |
| 9 | Check the posting is still open | By hand | By hand | By hand | Yes | Yes |
| 10 | A CV tailored to each job, inventing nothing | With a free chat | With a free chat | Yes (Copy for chat, fact checked) | Yes | Yes |
| 11 | True hooks in the CV (details that make people ask) | With a free chat | With a free chat | Yes | Yes | Yes |
| 12 | Answers for the form and a cover note | With a free chat | With a free chat | Yes | Yes | Yes |
| 13 | Forms filled up to Submit | By hand (opens the posting) | By hand | By hand | To test | Yes |
| 14 | Learn about rejections and replies by email | Yes (mailbox export) | Yes | Yes | Yes | Yes, also Gmail |
| 15 | Reminders at 14 and 30 days | Yes | Yes | Yes | Yes | Yes |
| 16 | Drafts for recruiters | No | To build | To build | Yes | Yes |
| 17 | Improve CV and portfolio (audit) | No | No | To build | Yes | Yes |
| 18 | Know which skill jobs keep asking for that my CV lacks | Yes | Yes | Yes | Yes | Yes |
| 19 | See my funnel: seen, filtered, applied, replies | Yes | Yes | Yes | Yes | Yes |
| 20 | Be asked for new sources | Yes (dashboard) | Yes | Yes | Yes | Yes |
| 21 | Prepare for an interview | To build | To build | To build | To build | To build |
| 22 | A point of view to keep my head | Yes | Yes | Yes | Yes | Yes |

## Common questions

**Does it work without paying for any AI?** Yes, and it is not a trial mode. The daily search is started by your own computer's scheduler, not by an AI plan. It reads public sources (Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS), applies the remote, country and language rules to the full description, scores, and leaves the best five in the dashboard, with history. What needs judgment (writing your facts, tailoring the CV, drafting answers) it does with any chat you paste into, free ones included.

**Does the daily scheduled run need a paid plan?** No. Your computer runs it (launchd, systemd, cron or Windows Task Scheduler). What changes with the path is what happens inside: on paths 1 to 3, search, rules and scoring; on 4 and 5 it also verifies on the employer's page and prepares the CVs.

**Do I need a browser agent to add sources?** To research where to look, no: any chat with web search works, a free one included, and the result is a list you copy into `sources.csv`. A browser is only needed to search inside sites with a login (LinkedIn, Indeed, InfoJobs). For those there is a free path: their job alert emails ([job-alerts.md](job-alerts.md)).

**And filling forms?** With a browser, an agent does it (path 5, maybe 4). Without one, hireframe opens each posting and gives you an answer pack to copy. With 'Copy for chat' on each job, any chat drafts the CV summary and the answers, and the fact check runs on what comes back.

## What is missing, by priority

### P1: before testing with friends

Status on 5 December 2026: 1 to 5 built and tested with sample data, and the illustrated setup page shows the five paths.

1. **Choose a path at install, in plain words.** One question, "What do you have?", with the five paths, their cost and what you will do yourself. The installer already detects what is there; it needs to explain it and recommend one. The setup page shows the same five paths.
2. **Onboarding without an agent (cases 2 and 3).** `hireframe start --chat` and a dashboard button: it prepares a text to paste into any free chat, with your CV and the onboarding instructions. You paste the answer back into the dashboard, see and confirm each fact, and hireframe saves `career-context.md`, `profile.yml` and a proposed `sources.csv`.
3. **"Copy for chat" on each job (cases 10 to 12, 16).** On Today, one button per job: it copies the posting, your confirmed facts and your hooks with clear instructions. You paste the answer into the dashboard, the fact check (`cv_factcheck.py`) runs, and it builds the CV and answers. With a local model, the same without copy and paste.
4. **Job alert emails (case 8).** LinkedIn, Indeed and InfoJobs send job alerts by email for free. Today `email_sweep.py` drops them as noise. Reading them as candidates, with their links, gives free access to login sites without an agent or a browser. One-page guide to set up the alerts.
5. **Dashboard asks for new sources (case 20)** on every path, with a field to add one.

### P2: so word of mouth works

6. **Paste a job** (a link or the text) into the dashboard: rules, score and a history row at once. It is the first thing people try.
7. **Gemini CLI as the recommended free agent.** Test the full daily run with a Google account and document the real limit.
8. **A free browser.** Test the Playwright MCP server with Gemini CLI or OpenCode for forms and login sites (cases 8 and 13 on path 4).
9. **Email for Gmail users without Claude.** Exporting is easy with Apple Mail or Thunderbird. For Gmail, an export guide or read-only IMAP set up by the person.
10. **A useful answer pack without AI:** copy-ready basics (name, links, availability, work authorization) on a dashboard card.

### P3: later

11. Interview preparation (case 21) from the hooks and the story behind each one.
12. The Windows installer tested on a real Windows machine.
13. A way to install without Terminal for people who have never opened it (on a Mac, double-clicking `hireframe.command` already works).

## Where hireframe has to stand out

[career-ops](https://github.com/santifer/career-ops) is the reference: very complete, widely used, built for people who already work with an AI in the terminal. hireframe does not compete on the number of features. It competes on these four points. They are the goal: the table above says where we are today.

- **Easy:** used from a visual dashboard, in English or Spanish, without knowing what a repository is. Terminal only to install (on a Mac, a double-click after download). Today onboarding still needs an agent in the terminal or Claude on the web: that is P1-2.
- **Affordable:** works end to end without paying for any AI (paths 1 to 4). Paying improves the autopilot; it does not unlock the basics.
- **Flexible:** any AI, local or cloud, and you can switch path without losing anything. Your files are text on your computer.
- **Made for people:** rules before scores, plain language, accessible (WCAG 2.1 AA), never inventing anything, and a point of view for the hard days. Built for designers and for people searching from outside the US.

## Test with the first users

Two people, one 45-minute session each, by video call with screen sharing. Do not help unless they are fully stuck; write down where.

| Person | Path | Tasks |
|---|---|---|
| A | 1 or 3 (unpaid) | Install, enter their facts, see their first five jobs, prepare a CV for one |
| B | 5, or 4 if unpaid | The same, plus fill one form up to Submit |

What to measure: minutes to the first five jobs; where they stop and for how long; words they do not understand; whether they know what to do tomorrow without asking. At the end, three questions: what surprised you, what confused you, would you use it next week and why.

Results go in `docs/tests/YYYY-MM-DD-name.md`, with no personal data.
