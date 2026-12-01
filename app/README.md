# Dashboard

A full-screen, no-dependency dashboard for `tracker.csv`. Rounded cards, a left menu, light by default with a dark option, English and Spanish. Everything runs in your browser. Nothing is uploaded.

![Overview, light](../docs/screenshots/overview-light.png)

## Use

1. **Recommended (any browser, auto-connected):** Install once (`curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash`), then run `hireframe serve` or double-click `hireframe.command` on macOS. It starts a local-only Python server (`127.0.0.1`) with a per-session token and opens the dashboard already connected to your private folder (`~/hireframe-private` by default, configured in `~/.config/hireframe/config`). No folder permission prompts after restarts, and it works in Safari, Firefox, Chrome, or Edge.
2. **Direct file mode (Chrome or Edge):** Open `index.html` directly, press **Connect folder** in the left menu, and pick the folder that holds your `tracker.csv`.
3. **Demo / other browsers without `serve.py`:** First load shows fictional sample data (`sample-tracker.csv`). Use **Load tracker.csv** or drop the file on the page.

## Menu

| Page | State | What it does |
|---|---|---|
| Overview | Live | Key numbers, funnel, odds of an interview, fit radar, score against outcome, waiting list, gates, sources |
| Tracker | Live | Filter, search, sort and edit every listing, or add one |
| Log an update | Live | One question per step: a reply arrived, I applied, an interview happened |
| CV and portfolio | Live | Tag applications with `cv_version` and `portfolio_lead` in the tracker editor. The page groups them and shows reply rate with a range, leaves out applications under 21 days old with no reply, and says when there are too few to compare. It also gives copy-ready prompts for the hireframe-craft skill: audit the CV, audit the portfolio, tune for a listing |
| Follow-ups | Live | Applications silent for 21 days or more. Each has an editable draft in English or Spanish, a check-in or close-the-loop tone, and your name and portfolio link (kept in this browser only). Copy it and send it yourself. Mark as sent adds a dated note to the row, or close it as no reply |
| Proposed updates | Live | Load a `proposals.csv` from an email sweep. Each change shows the evidence. Accept or skip, one by one or all matched at once |
| Weekly review | Live | Four steps: the week in numbers, what is still waiting (close old ones as no reply), one thing that went well, next week's focus. Wins show in Steady, stored in this browser only |
| Proof | Live | A six-point checklist, your career vault by evidence grade with the high-relevance facts to firm up first, and your hook ledger with checks (placed on an unconfirmed fact, strength under 4, no story, fact missing or graded differently in the vault, too many plants). Load `career-vault.md` and `hooks.csv`. Your ticks are kept in this browser only |
| Steady | Preview | Your own odds in plain words, a pacing guard, a dated trail and one dry line after a rejection, and a feedback request draft you copy and send yourself |
| Scout, Apply, Interview prep | Coming | Placeholder pages showing what each will do and in which roadmap phase |

## Log an update

One question at a time, big choices that move on when you pick them, Enter to continue, a progress bar and a review step before saving. Pick **A reply arrived** and choose the application, then the kind of reply (rejected, rejected within a day or two, interview invite, offer, no reply, withdrew), the date and an optional note. After a rejection you get a Steady card with your own base rate and one line to carry.

![Log an update](../docs/screenshots/log-step.png)

## Your folder

When launched via `hireframe.command` or `scripts/serve.py` (in any browser) or connected once via **Connect folder** (in Chrome or Edge), the dashboard does the carrying for you.

- **Reads on its own:** `tracker.csv`, `proposals.csv`, `fit-proposals.csv` (optional), `career-vault.md` and `hooks.csv` (optional). No loading, no importing.
- **Stays current:** it checks the folder when you come back to the tab and every 15 seconds. If Claude or a script changed a file, the page updates and tells you which.
- **Saves straight back:** every change you make is written to `tracker.csv`. Before the first write each day, the old file is copied to `tracker.before-dashboard-YYYY-MM-DD.csv`.
- **Never overwrites silently:** if `tracker.csv` changed on disk while you were editing, you choose between loading the new file and saving yours over it.
- **Remembers decisions:** proposals you accepted or skipped do not come back as pending when the file is read again.
- **Stays connected across restarts:** via `hireframe.command` / `scripts/serve.py`, it reconnects automatically without browser permission prompts. In direct file mode (Chrome/Edge), the browser asks you to confirm access once after a restart.
- **Private:** your folder stays on your computer (`~/hireframe-private` by default). Nothing is uploaded.

![Your folder](../docs/screenshots/folder.png)

No folder yet? Connect an empty one and press **Create tracker.csv here**.

## Saving

With a folder connected, saving is automatic. Without one, use **Download CSV** or, in Chrome and Edge, open the file. The page warns you before closing with unsaved changes.

## Accessibility

Checked against WCAG 2.1 AA: no automated violations on any page, full keyboard use, contrast calculated for both themes, no sideways scroll at 320 px. Screen readers are not tested yet. See [`docs/accessibility.md`](../docs/accessibility.md) for the method, the fixes and how to re-run the check.

## Columns

The base columns are the same as `templates/tracker.example.csv`. Outcome values: `rejected`, `rejected-auto`, `interview`, `offer`, `withdrawn`, `no-response`. For the fit profile, add five optional columns with values from 1 to 5, matching `playbooks/score-rubric.md`:

`domain, skill, level, evidence, terms`

Rows without them still work. `scripts/funnel.py` ignores the extra columns.

## Language and theme

Use the switches at the bottom of the menu. Your choice is remembered in this browser only.

## Privacy

Your real tracker lives outside the repository (`~/hireframe-private` by default) so updates never touch your data. The sample data is invented. When run via `scripts/serve.py`, the page only talks to `127.0.0.1` using a per-session random token; it makes zero external network requests and uses system fonts.

## Proposed updates

Columns: `kind` (`outcome`, `applied` or `fit`), `company`, `role`, `outcome`, `date`, `evidence`, `source`. See `templates/proposals.example.csv` and `playbooks/inbox-sweep.md`. Proposals that match no tracker row cannot be accepted, so nothing is created by accident.

![Proposed updates](../docs/screenshots/inbox.png)

## Weekly review

![Weekly review](../docs/screenshots/review.png)

### Fit proposals

A `fit` row proposes the five ratings (`domain`, `skill`, `level`, `evidence`, `terms`, each 1 to 5) with a `reason`. In a fit row the `evidence` column is the rating, not a quote. Accepting writes the ratings, and sets the overall score to the average rounded to a half point if the row has none. See `playbooks/fit-helper.md` and `templates/fit-proposals.example.csv`.

![Fit proposal](../docs/screenshots/fit.png)
