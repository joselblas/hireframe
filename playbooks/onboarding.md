# Onboarding: from a fresh install to the first five jobs

Run this once, right after `hireframe install`, when the person types `hireframe start` or says "start". It chains the existing playbooks in order. Each part ends with something saved in the private folder, so the person can stop and come back. Tell them that at the start.

Time: about 15 minutes of questions, then the assistant works on its own for a few minutes.

## Say this first

"I will do five things with you: write down your facts, look at your CV and portfolio, suggest improvements, find the best places to look for your kind of work, and pick your first five jobs. You confirm every fact. I never invent anything, and I never press Submit. You can stop at any point and your progress is saved."

Then the privacy line for their setup. Read `PRIVACY` in `~/.config/hireframe/config`:
- `local-only`: "Your files stay on this computer. The model runs here too."
- `cloud-ok`: "Your folder stays on this computer. What I read is processed by my provider under your account settings. Tell me anything you want kept out."

Ask which language they want to work in. Use it for every message.

## 1. Facts (playbooks/start.md)

Run the setup interview in `start.md`. If they have a CV, read it first and propose each section for confirmation. Save confirmed updates to `career-context.md` and `profile.yml` through the safe locked mechanism (`profile_store.save_profile()` / `PUT /api/profile` with `expected_fingerprints`, or Hireframe Settings > Profile) so unknown `profile.yml` keys, existing sections, and non-empty fields are preserved (never overwrite directly with raw file writes). Use `python3 scripts/hireframe.py tracker ...` for any tracker operation, and never replace `tracker.csv`.

Log: `hireframe log "facts written" "career-context.md, profile.yml" --actor <your name>` or add a row to `activity.csv`.

## 2. CV and portfolio audit (playbooks/craft.md, parts A and B)

Ask where the CV file and the portfolio are (a file in `cv/`, a URL, a PDF). Run the CV audit and the portfolio audit. Write `reports/cv-portfolio-audit-YYYY-MM-DD.md`:

- Three fixes for the CV and three for the portfolio, ranked must, should, nice, each with the line or page it applies to.
- What a recruiter sees in six seconds today (see the signal check in `hooks.md`).
- Gaps you found, written as questions: "Do you have evidence of X? If yes, tell me and I will add it." Never fill them yourself.

Do not edit the master CV or the live portfolio. Propose. The person changes them, or asks you to write a new version in `cv/`.

If the CV feels thin, offer the vault interview (`vault.md`) as a separate session. Do not start it unasked.

## 3. Sources for this person's kind of work

The best places to look depend on the role, the sector, the country and the language. Research them, then write `sources.csv` (format in `templates/sources.example.csv`).

1. From `profile.yml` and `career-context.md`, write the search map: two to four titles, sectors, seniority, region, languages. Show it in five lines and ask for a yes.
2. Find sources in this order: company career pages on Greenhouse, Lever or Ashby for companies that fit (their public feeds are free and exact); specialist boards for the field and region; remote boards with feeds (Remotive, Remote OK, We Work Remotely); curated newsletters; general boards last. For each, check with one fetch that it lists relevant roles now.
3. Prefer sources with a feed hireframe can read on its own (`greenhouse`, `lever`, `ashby`, `remotive`, `remoteok`, `rss`). For good sources without a feed, add a row with `enabled` set to `manual`: the daily playbook visits those in the browser.
4. Add 10 to 30 company boards. Explain in one line why each company fits. Skip companies in `never_apply`.
5. Show the list. Write `sources.csv` after the person agrees. Keep the starter rows that still make sense.

Log the number of sources added.

## 4. First run

Run `python3 <repo>/scripts/scout_feeds.py` from the private folder, or `hireframe daily --lite`. Then follow `daily.md` steps 3 to 6 for today: verify the top candidates on the employer's page, score, and write `shortlist.csv` with up to five. Fewer is fine. Never pad the list with weak roles.

## 5. Hand-over

Tell the person, in four lines:
- where their files are and what each one is for;
- that the daily run happens at `DAILY_TIME` and leaves up to five jobs in the dashboard under Today;
- how to fill forms: `hireframe apply` (the assistant opens each form, fills it and stops; they press Submit);
- how to change anything: edit a file, or say it.

Then open the dashboard: `hireframe serve`.

## Rules

All standing rules in `AGENTS.md` apply. In particular: facts only from the person; a blank is safe and a guess is not; quote the posting for every gate; nothing is submitted or sent by you.
