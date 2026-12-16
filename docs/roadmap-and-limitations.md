# Roadmap, technical debt and known limitations

Status at v0.6.3 (December 2026). Three separate lists: what is known not to work or not to be tested, what is planned, and the debt we know about. Nothing here is implemented unless it says so.

## Known limitations

- **Windows:** the desktop app and `install.ps1` are built for Windows, but the Windows 10/11 runtime has not been tested by hand. Treat it as beta.
- **macOS signing:** the app is not signed with an Apple Developer ID or notarized. macOS may warn the first time it is opened. Updater artifacts are signed (see [release-process.md](release-process.md)).
- **Desktop builds:** macOS builds are Apple silicon (`aarch64`) only. No Linux desktop build; on Linux use the installer and the browser dashboard.
- **CLI agents inside the app:** only Claude Code is supported by the in-app runner, in `text_only` mode (no tools). Gemini CLI, Codex CLI, Aider, OpenCode and Goose fail closed in the app because they have no verified, enforceable tool-disabled mode. They can still run the daily playbook as your own agent outside the app (see [models.md](models.md)).
- **Sign-in checks:** finding a CLI (`--version`) does not prove it is signed in. `auth_verified` stays false until there is real evidence; today nothing sets it to true.
- **Throwaway working folder is not a sandbox.** The CLI runner uses an empty temporary folder and a safe environment, but that is not an OS sandbox. That is why only tool-disabled modes are allowed.
- **Discovery:** RSS and ATS feeds (Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS) are not the same as a personalised web search by Claude. LinkedIn, Indeed and national boards need a browser agent or job alert emails.
- **Dreams:** company feeds are watched only with an explicit `watch_feed`. Older auto-generated dream rows stay in `tracker.csv` and are hidden from Dreams, not deleted.
- **Form filling** is not built into the app. A browser-capable agent fills forms and stops before Submit.
- **Interview prep view** (`#prepare`) is marked Soon. The skill and playbook work through an agent.
- **Locks on Windows:** `fcntl.flock` is not available on Windows. Atomic replacement still runs, without cross-process locking.
- **Accessibility:** the axe-core audit was last recorded for v0.5. It has not been re-run on the Office and the v0.6 navigation. Screen readers have not been tested.
- **Screenshots** in `docs/screenshots/`: `overview-light.png`, `overview-dark.png`, `today-light.png`, and `tracker.png` are updated for v0.7.2 (synthetic data); other secondary screenshots remain from earlier releases.
- **Metrics:** the efficiency benchmark (`scripts/benchmark_efficiency.py`) uses offline fixtures. It is not a measured saving on real use, and no token or cost savings are claimed.

## Planned (not implemented)

- Interview prep view in the dashboard.
- More CLI agents in the in-app runner, each only after its tool-disabled mode is verified.
- Re-run the accessibility audit and refresh screenshots for v0.6.
- Restyle the GitHub Pages (setup, story, design) to Blueprint Desk. Their content is current; their styling is the earlier rounded one.
- Bundled Poppins and IBM Plex fonts, a compact density setting and a command palette (see [design-system.md](design-system.md)).
- Apple Developer ID signing and notarization.
- Scouting from LinkedIn and X posts (read-only, through the person's own browser).

## Technical debt

- The version number is repeated in six files (see [release-process.md](release-process.md)).
- `app/app.js` is one large file with inline UI strings for both languages.
- Some GitHub Pages carry their own CSS instead of the product stylesheet.
- `app/README.md` still describes a direct-file mode (Chrome folder access) next to the server mode; the server and desktop paths are the main ones now.
- Exploratory: semantic caching (not built; exact SHA-256 caching is used to avoid false reuse).
