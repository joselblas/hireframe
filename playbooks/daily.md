# Daily run: five jobs ready to send

The scheduler runs `hireframe daily` once a day. hireframe first reads the public feeds in `sources.csv`, runs the gates as fixed rules and writes `candidates.csv`. If an agent is set, it then starts the agent with this playbook. If not, hireframe scores the candidates itself (with a local or cloud model, or a rough keyword score) and stops at step 6.

This run is **unattended**. Nobody is watching. Do not ask questions: when something needs the person, write it down for them. Never submit, send a message, sign in, create an account or enter a password.

## Inputs (all in the private folder)

`profile.yml`, `career-context.md`, `tracker.csv`, `sources.csv`, `candidates.csv` (today's feed results), `settings.json` (`top_n`, language).

## Steps

1. **Read.** `AGENTS.md`, then `profile.yml` and the last 30 rows of `activity.csv` so you know what happened recently.
2. **Manual sources.** For rows in `sources.csv` with `enabled` set to `manual`, visit each once, list new relevant roles, and add them to the candidates. Check the tracker first so nothing is logged twice. This includes LinkedIn, Indeed and national job boards, searched in the person's own logged-in browser (see `scout.md`, Logins). If a source shows a login wall, skip it and write in the summary which source needs the person to log in. Never log in for them.
3. **Verify.** For the best 10 candidates by score, open the employer's own posting (`liveness-and-legitimacy.md`). Run the gates in `score-rubric.md` with quoted evidence. Any listing you could not verify stays `unclear`, not `pass`.
4. **Score.** Give the fit score with the anchors in `docs/score-anchors.md`, the strongest match and the biggest gap, from `career-context.md` only. Update the tracker row via `python3 scripts/hireframe.py tracker update --company "..." --role "..." --score ... --gate-result ... --evidence "..." --url "..."` (never edit `tracker.csv` directly).
5. **Pick.** Choose up to `top_n` (default 5) that passed. Fewer is fine. Never add a weak role to reach the number.
6. **Write `shortlist.csv`** with the columns `company,role,url,score,gate_result,match,gap,scorer,cv,status,skills_missing`. Set the tracker `status` of each to `shortlisted` via `python3 scripts/hireframe.py tracker update --company "..." --role "..." --status shortlisted` (which handles locking and backups).
7. **Tailor.** For each shortlisted job, write a tailored CV with `cv-tailor.md` into `cv/` and run `scripts/cv_factcheck.py`. Put the file name in the `cv` column. If the fact check flags anything, do not fix it by guessing: set `status` to `needs your check` and say what was flagged.
8. **Drafts.** Draft any cover note or screening answer the posting shows up front, into `cv/answers-<Company>-YYYY-MM-DD.md`. Facts from `career-context.md` only.
9. **Skills to check.** If several listings ask for a skill that is not in `career-context.md`, list it in `skills_missing`. Never add it to the fact file. The dashboard asks the person whether they have it.
10. **Log** each step as a row in `activity.csv` (`time,actor,action,detail,file`), or run `hireframe log "<action>" "<detail>" --actor <agent>`.

11. **Ask for more sources.** End the summary with one question: which other source should be checked (a board, newsletter, community, recruiter or company list). List any source that needed a login and any that gave nothing in two weeks.

hireframe then adds reminders (follow-ups, decisions, weekly review), a point of view for the day, and writes `today.json` for the dashboard.

## What the person sees

In the app, Nora says what was found on Home and the list is under Jobs: up to five jobs with score, gates, match, gap and the tailored CV; reminders; skills to check; sources that need a login; the question about more sources; one line of perspective. They run `hireframe apply` when they are ready. That session is attended: see `apply.md`.

## Budget

Keep the run small. One fetch per site at a time. Stop verifying when five have passed. If the agent's plan is near its limit, verify fewer and say so in the log.

## Dreams

- Check `dreams.csv` during scouting: only companies with `watch_feed` set are watched (`careers_url` and `news_url`). Run any found role through the normal gates. Log it as a suggestion; never set `dream=1` yourself.
- If the person calls a role or company a "dream job" ("trabajo de mis sueños", "this is the one", "I've always followed..."), ask once: "Mark this as a dream?" Only set `dream=1` and save their unedited `why` after a yes.
- A dream company can be saved in `dreams.csv` with no open role.
