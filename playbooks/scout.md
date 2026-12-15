# Scout playbook

Role: find and screen listings. Sourcing and scoring only. Never apply.

## Before searching

1. Read `profile.yml` (gates, targets) and the tracker. Search the tracker for any company or role before proposing it, so nothing is scored twice.
2. Check the person's "never apply" list.

## Search map

Search terms and sources come from the fact file, not from habit. When `career-context.md` changes, propose an updated search map first (see `reminders.md`, loop 1): new titles, skills, sectors and sources, and ones to drop. The person approves it.

## Sources, best first

1. Company careers pages and ATS boards (Greenhouse, Lever, Ashby, Workable) for companies on the target list.
2. Specialist remote boards for your field and region.
3. Curated weekly lists and newsletters for your field, when they tag roles by country. Good yield, and each entry links to the employer's page.
4. Job boards with filters (remote, region, last 48 hours).
   Open job feeds by country (daily JSON lists from community-run company directories). Filter by title, drop engineering titles, mark companies already in the tracker.
5. LinkedIn and Indeed, in the person's own logged-in browser session (for example Claude in Chrome). Logged in, they show far more roles than a logged-out search, which is rate-limited after a few queries. Filter by remote or region and the last 2 days. Treat cards as pointers only and verify each role on the employer's page.
6. National job boards for the person's country and language (for Spain, for example: InfoJobs, Tecnoempleo, Manfred, Domestika Empleo, Get on Board). Same login rules as LinkedIn.

Also check job cards for people you can reach (former colleagues, recruiters you know). Note them in the scout output. A warm message beats a cold form.

If a posting has been open for months, treat it as a talent pool. Suggest asking the recruiter whether the role is active.

## Logins

Some sources only work, or work much better, when the person is logged in (LinkedIn, Indeed, national boards).

- Use the person's own browser session. Never type a password or a one-time code, never use saved credentials, and never create an account.
- If a source shows a login wall and the person is present, open the login page in a tab and ask them to log in there. Wait, then continue.
- If the run is unattended, skip that source, note it in the scout output, and ask the person to log in before the next run.
- If several browsers are connected, use the one the person chose for job search (its id is stored in the private notes). Do not guess.

## Always ask for more sources

The search map is never finished. At the end of every scout note and every daily summary, ask the person one short question: "Any other source I should check? A job board, newsletter, community, recruiter or list of companies."

- Add what they name to `sources.csv` after they confirm it, with how to reach it and whether it needs a login.
- Say which sources gave nothing useful in the last two weeks, so the person can drop them.
- Suggest one new source you found yourself, when you have one.

## For each listing

1. Find the posting on the employer's own page. See `liveness-and-legitimacy.md`. Fetch one page per job site at a time. A rate-limited or failed fetch is `unclear`, not closed.
2. Run the gates in `score-rubric.md`. Quote the evidence.
3. If no gate failed, give the fit score and the one-line strongest match and biggest gap.
4. Write a tracker row. Log every listing, including failures. A failed listing that is not logged will be re-checked next week.

## Output

A dated scout note `logs/scout-YYYY-MM-DD.md`:

- New leads for the person's decision (company, role, URL, score, gate summary, gap).
- Closed or not suitable, with the reason code, in one line each.
- Open items that need an answer from the person.

Keep it short. The person should be able to decide in two minutes.

## Automated search tools and workflow builders

Hosted workflow tools can run a daily search, but they have limits that were measured in a trial:

- They do not know your tracker. In one export, 14 of 32 results were jobs already applied to, rejected, skipped or known to fail a gate. Dedupe the export against `tracker.csv` before reading it.
- Let the tool collect and extract facts. Keep pass or fail gates as fixed rules. When a model decided the gates, the same job got different verdicts on different runs, and fit scores crept up over three rounds.
- Cover letters or answers written by the tool are unverified drafts. Run the fact check against `career-context.md` before any use.
- Credits run out fast and permission prompts can stall an unattended run for an hour. Check the cost of one run before scheduling it.
- Do not publish a report page that holds tracker or personal data.

## Do not

- Apply, message, or create accounts.
- Trust a location, salary or level from an aggregator without the employer's page.
- Soften a gap to make a lead look better.

## Dream companies (`dreams.csv`)

Some roles appear on a company's own news or careers page before they ever reach a job board. Keep a `dreams.csv` file in `$DATA_DIR` (`company,careers_url,news_url,why,added`, plus an optional `watch_feed` column).

- A dream is something the person marks, one listing or one company at a time. Never mark other listings from the same company or domain because one of them is a dream.
- `scout_feeds.py` checks a dream company's `careers_url` and `news_url` only when its row has `watch_feed` set to `1`, `true` or `yes`. Without it, the company is kept on the list but not watched.
- Postings found that way are logged as suggestions (`notes` start with `dream watch suggestion`). They are **not** marked `dream=1`. Only the person makes a listing a dream.
- New postings found there still go through the normal gates on the employer's own page. A dream never skips a gate.
- Older runs (before v0.6.3) wrote rows with `source="dream:<company>"`, `notes` starting with `dream watch` and `dream="1"`. The dashboard hides those from Dreams. Do not delete or rewrite them in `tracker.csv`.
- A company can stay on `dreams.csv` even when it has no open role.

## Short read-only social sweep (LinkedIn and X)

Once per run, you can do a short read-only sweep of LinkedIn and X post search in the person's own logged-in browser session, at human pace:

- Search terms: `"hiring"`, `"we're hiring"`, `"urgent"`, `"join my team"` combined with the target role and `"remote"`.
- Read-only only: never like, comment, connect, send messages, or run bulk scraping.
- Verify any lead on the employer's own page before logging it.
- Plain warning: aggressive automation can get a LinkedIn account limited. Keep sweeps short, manual-paced, and read-only.
