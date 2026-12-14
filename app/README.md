# Dashboard

A full-screen, no-dependency dashboard for `tracker.csv`. Blueprint Desk style (square corners, hairline frames), a left menu in three groups, light by default with a dark option, English and Spanish. It runs in the desktop app or your browser, against a local server on `127.0.0.1`. Nothing is uploaded.

> Screenshots on this page are from v0.5 (earlier rounded style, older menu). They will be refreshed.

![Overview, light](../docs/screenshots/overview-light.png)

## Use

1. **Recommended (any browser, auto-connected):** Install once (`curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash`), then run `hireframe serve` or double-click `hireframe.command` on macOS. It starts a local-only Python server (`127.0.0.1`) with a per-session token and opens the dashboard already connected to your private folder (`~/hireframe-private` by default, configured in `~/.config/hireframe/config`). No folder permission prompts after restarts, and it works in Safari, Firefox, Chrome, or Edge.
2. **Desktop app (macOS; Windows beta):** download it from [Releases](https://github.com/joselblas/hireframe/releases/latest). It starts the same local server for you.
3. **Direct file mode (Chrome or Edge):** Open `index.html` directly, press **Connect folder** in the left menu, and pick the folder that holds your `tracker.csv`.
4. **Demo / other browsers without `serve.py`:** First load shows fictional sample data (`sample-tracker.csv`). Use **Load tracker.csv** or drop the file on the page.

## Menu

Three groups since v0.6.2.

**Daily**

| Page | State | What it does |
|---|---|---|
| Today | Live | A point of view for the week, then up to five jobs with score, gates, match and gap. Actions per job: Prepare CV draft, Log applied, Skip. Dreams and follow-ups due |
| Workspace | Live | Two views of the same workspace: **Office** (the Recruitment Office, five agents with states from real tasks, see [docs/recruitment-office.md](../docs/recruitment-office.md)) and **Tracker** (filter, search, sort and edit every listing, or add one). Switching keeps your data |
| Activity | Live | Everything done and by whom, persistent tasks, and the approval queue |
| Proposed updates | Live | Load a `proposals.csv` from an email sweep. Each change shows the evidence. Accept or skip, one by one or all matched at once |
| Follow-ups | Live | Applications silent for 21 days or more, with an editable draft. Copy it and send it yourself |

**Tools**

| Page | State | What it does |
|---|---|---|
| Overview | Live | Key numbers, funnel, odds of an interview, fit radar, score against outcome, waiting list, gates, sources |
| Log an update | Live | One question per step: a reply arrived, I applied, an interview happened |
| CV and portfolio | Live | Groups applications by `cv_version` and `portfolio_lead`, shows reply rate with a range, and says when there are too few to compare. Copy-ready prompts for the hireframe-craft skill |
| Proof | Live | A six-point checklist, your career vault by evidence grade, and your hook ledger with checks |
| Weekly review | Live | Four steps: the week in numbers, what is still waiting, one thing that went well, next week's focus |
| Steady | Preview | Your own odds in plain words, a pacing guard, a dated trail, and a feedback request draft |
| Interview prep | Soon | Describes what it will do; the skill works through an agent today |

**App**

| Page | State | What it does |
|---|---|---|
| Settings | Live | General, Profile, AI Providers, Browser & Agents (Detected, Configured, Test status, Text-only), Automation, Usage & Efficiency, Privacy & Security, and a first-run setup checklist |
| About | Live | Version and credits, inside the app |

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
