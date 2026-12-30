# Roadmap, technical debt and known limitations

Status at v0.20.0 (30 December 2026). Three separate lists: what is known not to work or not to be tested, what is planned, and the debt we know about. Nothing here is implemented unless it says so.

## Known limitations

### Finding jobs

- **Mostly remote work.** Sources that can be read automatically (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Remotive, Remote OK, Jobicy, We Work Remotely, RSS) list mainly remote and office roles. For on-site work, and for many professions, a search can find nothing. The app then offers ready-made LinkedIn, Indeed and local searches, and you paste the link you like.
- **LinkedIn, Indeed and national boards** are not read automatically. Use job alert emails, a pasted link, or an agent with a browser.
- **Dreams:** company feeds are watched only with an explicit `watch_feed`. Older auto-generated dream rows stay in `tracker.csv` and are hidden from Dreams, not deleted.

### Preparing applications

- **Form filling** is verified on local test forms only, not on real employer sites. If the browser does not start, the page does not open or it has no form, you get the CV and the link.
- **Scanned CVs:** a PDF that is only an image has no text to read.
- **Without an AI,** a CV is your confirmed facts ordered for the job. It is complete, but the wording is yours, not rewritten.

### AI

- **The AI switch** has been tested with stand-ins, not with a real online AI.
- **Free Starter** has not been validated with real accounts (see [provider-setup.md](provider-setup.md)).
- **Antigravity CLI, Goose and Aider** are detected but not run inside the app, because there is no verified way to turn their tools off. Goose and Aider can still run the playbooks as your own agent outside it (see [models.md](models.md)).
- **A throwaway folder is not a sandbox.** Text tasks run in an empty temporary folder with a safe environment, but that is not an OS sandbox. That is why they run only with tools disabled.

### Installing

- **Python 3.8 or later** must be on the computer, also for the desktop app.
- **macOS:** the app is not signed with an Apple Developer ID or notarized, so macOS warns the first time. Apple silicon only. Updater artifacts are signed (see [release-process.md](release-process.md)).
- **Windows and Linux:** the apps are built automatically. Neither has been tested by hand on a real machine. Treat them as beta. File locks on Windows use `msvcrt` and are also untested there.

### Everything else

- **Accessibility:** the axe-core audit was last recorded for v0.5. For v0.20.0 the focus outline was checked by tabbing through Home, nothing more. Screen readers have not been tested.
- **Older pages:** Numbers, CV and portfolio, Follow-ups, Activity and the guided setup keep their earlier design.
- **Metrics:** the efficiency benchmark (`scripts/benchmark_efficiency.py`) uses offline fixtures. It is not a measured saving on real use, and no token or cost savings are claimed.

## Planned (not implemented)

- Manual tests of the desktop apps on real Windows and Linux machines.
- Re-run the accessibility audit on the current version.
- Apple Developer ID signing and notarization.
- Agents that are detected but not run, each only after its tool-disabled mode is verified.
- Scouting from LinkedIn and X posts (read-only, through the person's own browser).

## Technical debt

- The version number is repeated in several files (see [release-process.md](release-process.md)).
- `app/app.js` is one large file with inline UI strings for both languages. The old Today page is still in it but cannot be reached.
- The public pages carry their own copy of the CSS and tokens instead of using the product stylesheet.
- Four Python tests are known to fail on the maintainer's Mac since before v0.20.0: `test_master_without_placeholders_does_not_pretend_to_be_tailored` and `test_requested_pdf_without_runtime_fails_explicitly` every time, `test_real_playwright_iframe_embedded_form` and `test_real_playwright_master_cv_fill_verify_and_rehydrate` on some runs.
- Exploratory: semantic caching (not built; exact SHA-256 caching is used to avoid false reuse).
