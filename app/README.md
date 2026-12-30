# The app

The interface of hireframe, in plain HTML, CSS and JavaScript with no dependency. It opens on a chat, light by default with a dark option, in English and Spanish. It runs in the desktop app or your browser, against a local server on `127.0.0.1`. Nothing is uploaded.

![Home: a chat with Nora on the left, the team in their office on the right](../docs/screenshots/home/home-light-en.png)

The chat needs the local server. The demo and the direct file mode show the other pages with sample data.

## Use

1. **Recommended (any browser, auto-connected):** Install once (`curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash`), then run `hireframe serve` or double-click `hireframe.command` on macOS. It starts a local-only Python server (`127.0.0.1`) with a per-session token and opens the dashboard already connected to your private folder (`~/hireframe-private` by default, configured in `~/.config/hireframe/config`). No folder permission prompts after restarts, and it works in Safari, Firefox, Chrome, or Edge.
2. **Desktop app (macOS; Windows and Linux beta):** download it from [Releases](https://github.com/joselblas/hireframe/releases/latest). It starts the same local server for you.
3. **Direct file mode (Chrome or Edge):** Open `index.html` directly, press **Connect folder**, and pick the folder that holds your `tracker.csv`.
4. **Demo / other browsers without `serve.py`:** First load shows fictional sample data (`sample-tracker.csv`). Use **Load tracker.csv** or drop the file on the page.

## Menu

| Page | What it does |
|---|---|
| Home | The chat with Nora: drop your CV, search, prepare, ask, change the AI. The office sits next to it and shows the real steps as they run |
| Jobs | Jobs to review, dreams, in progress and closed. What the listing says next to your fit. Prepare, open or skip. Ready-made searches for boards that cannot be read automatically |
| CV and portfolio | Your CV versions and which ones get replies, with a warning when there are too few to compare |
| Follow-ups | Interviews, and applications with no answer, with an editable draft. Copy it and send it yourself |
| Office and tracker | Three views of the same data: **Office** (see [docs/recruitment-office.md](../docs/recruitment-office.md)), **Tracker** (filter, search, sort, edit) and **Board** (by stage) |
| Numbers | Funnel, weekly activity, the main bottleneck, and the full application workflow |
| Activity | Tasks, proposed updates with their evidence, and the log of everything done and by whom |
| Steady | Your own odds in plain words, a pacing guard and the daily point of view |
| Settings | AI, Profile, Automation, Notifications, Privacy, General. Under Advanced: AI per task, Browser and agents, Usage |

**Cmd or Ctrl + K** jumps to any page, or sends what you type to Nora. Log an update, Weekly review, Proof and About open from buttons inside the pages.

## Log an update

One question at a time, big choices that move on when you pick them, Enter to continue, a progress bar and a review step before saving. Pick **A reply arrived** and choose the application, then the kind of reply (rejected, rejected within a day or two, interview invite, offer, no reply, withdrew), the date and an optional note. After a rejection you get a Steady card with your own base rate and one line to carry.

## Your folder

When launched via `hireframe.command` or `scripts/serve.py` (in any browser) or connected once via **Connect folder** (in Chrome or Edge), the dashboard does the carrying for you.

- **Reads on its own:** `tracker.csv`, `proposals.csv`, `fit-proposals.csv` (optional), `career-vault.md` and `hooks.csv` (optional). No loading, no importing.
- **Stays current:** it checks the folder when you come back to the tab and every 15 seconds. If Claude or a script changed a file, the page updates and tells you which.
- **Saves straight back:** every change you make is written to `tracker.csv`. Before the first write each day, the old file is copied to `tracker.before-dashboard-YYYY-MM-DD.csv`.
- **Never overwrites silently:** if `tracker.csv` changed on disk while you were editing, you choose between loading the new file and saving yours over it.
- **Remembers decisions:** proposals you accepted or skipped do not come back as pending when the file is read again.
- **Stays connected across restarts:** via `hireframe.command` / `scripts/serve.py`, it reconnects automatically without browser permission prompts. In direct file mode (Chrome/Edge), the browser asks you to confirm access once after a restart.
- **Private:** your folder stays on your computer (`~/hireframe-private` by default). Nothing is uploaded.

No folder yet? Connect an empty one and press **Create tracker.csv here**.

## Saving

With a folder connected, saving is automatic. Without one, use **Download CSV** or, in Chrome and Edge, open the file. The page warns you before closing with unsaved changes.

## Accessibility

The target is WCAG 2.1 AA. The last full check was in November 2026 (v0.5) and found no automated violations; the current version has not had it. Screen readers are not tested yet. See [`docs/accessibility.md`](../docs/accessibility.md) for the method, the fixes and how to re-run the check.

## Columns

The base columns are the same as `templates/tracker.example.csv`. Outcome values: `rejected`, `rejected-auto`, `interview`, `offer`, `withdrawn`, `no-response`. For the fit profile, add five optional columns with values from 1 to 5, matching `playbooks/score-rubric.md`:

`domain, skill, level, evidence, terms`

Rows without them still work. `scripts/funnel.py` ignores the extra columns.

## Language and theme

Use the switches at the bottom of the menu. Your choice is remembered in this browser only.

## Privacy

Your real tracker lives outside the repository (`~/hireframe-private` by default) so updates never touch your data. The sample data is invented. When run via `scripts/serve.py`, the page only talks to `127.0.0.1` using a per-session random token; it makes zero external network requests. Its fonts are bundled.

## Proposed updates

Columns: `kind` (`outcome`, `applied` or `fit`), `company`, `role`, `outcome`, `date`, `evidence`, `source`. See `templates/proposals.example.csv` and `playbooks/inbox-sweep.md`. Proposals that match no tracker row cannot be accepted, so nothing is created by accident.

### Fit proposals

A `fit` row proposes the five ratings (`domain`, `skill`, `level`, `evidence`, `terms`, each 1 to 5) with a `reason`. In a fit row the `evidence` column is the rating, not a quote. Accepting writes the ratings, and sets the overall score to the average rounded to a half point if the row has none. See `playbooks/fit-helper.md` and `templates/fit-proposals.example.csv`.
