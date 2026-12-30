# Job sources and records

Moved here from the README on 2026-12-30. How Scout finds jobs, what is stored, and where the code is.

## Web Intelligence (WI1)

Scout pairs deterministic feed discovery with an additive provenance layer (`scripts/web_intel.py`):

- **Supported public connectors:** Greenhouse, Lever, Ashby, Remotive, Remote OK, RSS/Atom, `schema.org/JobPosting` JSON-LD (`jsonld`), Workable (`workable`), SmartRecruiters (`smartrecruiters`), and Recruitee (`recruitee`).
- **Manual/authenticated sources:** Boards marked `enabled=manual` in `sources.csv` (such as LinkedIn or Indeed) are explicitly reported as `skipped_manual` during automated runs rather than scraping behind logins or bypassing CAPTCHAs.
- **URL normalization & conservative reconciliation:** URLs are normalized via `cache_store.normalize_url()`. Matching normalized URLs or `(company, role)` pairs are deduplicated; similar roles at the same company across different URLs are flagged with `possible_duplicate_of` rather than silently merged.
- **Snapshots & run history:** `$DATA_DIR/intel/records.json` preserves `first_discovered_at`, bounded posting excerpts, and SHA-256 hashes to detect posting changes. `$DATA_DIR/intel/runs.jsonl` and `today.json` (`GET /api/intel/summary`) power the **Scout Run Summary** in Opportunities and Scout's status in Office.
- **Source facts vs AI fit assessments:** Verifiable posting facts, evidence quotes, and deterministic gate outcomes are stored separately from AI fit assessments. Under Usage Level 1, `PRIVACY=local-only`, or exceeded budgets, scoring falls back deterministically to `rough_score`.
- **Explicit Dream feed subscriptions:** Saving a Dream company in `dreams.csv` never automatically subscribes it to Scout feeds; only rows with explicit `watch_feed=1` are polled.


## Canonical tracker vs additive intelligence

- **`$DATA_DIR/tracker.csv` is the single canonical tracker** (27 columns, including cumulative historical milestones `reached_response`, `reached_interview`, `reached_offer` and optional dates).
- **`$DATA_DIR/intel/records.json` and `runs.jsonl` are additive sidecars**, never a competing tracker.
- All mutations to `tracker.csv` and `intel/` use cross-platform file locking (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows, and per-path `threading.RLock` in-process) and atomic temporary-file replacement (`scripts/hfcore.py`).

## Code map and known limitations

| Layer | Location | Notes |
|---|---|---|
| Agent rules & playbooks | `AGENTS.md`, `playbooks/`, `skills/` | Shared instructions across CLI agents and skills |
| Python backend | `scripts/` | Python 3.8+ standard library only (`hireframe.py`, `scout_feeds.py`, `web_intel.py`, `serve.py`, `hfcore.py`, `recipes.py`, `task_store.py`, `providers.py`, `router.py`, `usage.py`, `cv_factcheck.py`, `tracker_cli.py`, etc.) |
| Frontend | `app/` | Vanilla JS/CSS (`tokens.css`, `style.css`, `app.js`, `office.js`, `settings.js`, `recipes.js`, `eligibility.js`, `agents.js`, `onboarding.js`, `philosophy.js`, `fonts/`) |
| Desktop shell | `desktop/` | Tauri v2 (`macOS`, `Windows`, `Linux`) |
| Test suites | `tests/` | `node tests/test_frontend_continuity.js` (18), `python3 -m unittest discover -s tests -v` (162), `cargo test` in `desktop/src-tauri` (6) |

### Known limitations

- **Native Windows & Linux runtimes:** Windows and Linux installers are built and packaged in CI via GitHub Actions, but native Windows 10/11 and Linux desktop runtimes have not been manually verified on physical hardware (cross-platform locking and atomic-write retries are verified via mocked unit tests on macOS).
- **Responsive layout refinements:** At ~`960px` viewport widths, the 4-card Dashboard KPI grid wraps its 4th card and the 9-column Tracker table scrolls horizontally inside `.table-wrap`; both fit without wrapping or clipping at `1280×860`.
- **Other limits:** See [docs/roadmap-and-limitations.md](roadmap-and-limitations.md) and [docs/job-alerts.md](job-alerts.md) for email alert parsing and connector notes.


