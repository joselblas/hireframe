# Changelog

All notable changes to hireframe. Dates are when the release commit was made. A version is only "published" once its GitHub Release exists with desktop builds; until then it is tagged in Git only.

## 0.13.0 - Nora Reception coordinates the agents (2026-12-20)

- **Natural-language coordination.** Reception interprets a request through your configured Smart Router model, then validates the result in code (unknown goals dropped, counts clamped). Without a model it falls back to an offline English and Spanish interpreter and says so. No paid provider is required or used silently.
- **Multi-step planning.** "Apply to the 3 top opportunities" becomes a plan: rank by your gates and score, verify the listing is open, tailor the CV, open and fill the application form, update the tracker, present the result. Thresholds are never relaxed to reach the count; shortfalls and failed steps are reported as they are.
- **Specialist delegation.** Steps reuse Scout, Milo, Agent Browser, Iris and the daily engine code instead of new copies. Steps whose prerequisites failed are marked blocked, not completed. A plan with nothing eligible ends as blocked with the reason.
- **Conversational continuity.** Follow-ups work on the previous result: "show me the second one", "skip that company", "continue with the other two", "why did you rank this one first?".
- **Human approval before submission.** Forms are filled for review only and Submit is never clicked. Prepared items are tracked as `ready to review` and wait in the review queue; Nora cannot approve them, only you can.
- **Panel.** The clarification question is shown once, plans show what Nora understood and the status of each step, results render as review cards or a comparison, and there is a plan-first option.
- **Fix.** Drafting a follow-up through Reception always failed with "Select an application"; it now passes the application correctly.
- **Known limitations.** Tested with a mock model, a recording mock browser worker and render tests. Not validated with a real model, real Chromium through Nora, a real job site, or by eye in the app. Code signing and notarization are still not configured.

## 0.12.0 - One daily engine: resume, OS schedule, form preparation with human review (2026-12-20)

- **One daily workflow.** `hireframe daily --engine` is the single path. New: `--resume [ID]` continues an interrupted or failed run, `--status` reports state, last run and next run, `--scheduled` is what the OS scheduler calls, `--prepare-forms` opens application pages, `--json` for scripts. The in-app routine "Autonomous daily workflow" calls the same engine, and the older discovery routines skip their search while it is enabled.
- **Safe to run unattended.** A second run never queues behind the first: it is skipped (`EngineBusy`), in the same process or another. A scheduled run skips when today already completed, resumes today's interrupted run instead of starting another, and defers when there is no network. A run whose process died is detected and shown as resumable. Rejected and below-threshold listings are written to the tracker with the reason, and a status you set yourself (applied, interview, closed) is never overwritten by the engine. Runs that finish with source failures, CV failures or handoffs are reported as `completed_with_warnings`, not as plain success.
- **OS scheduling that is checked.** New `scripts/os_scheduler.py`: launchd (macOS), Task Scheduler with catch-up and wait-for-network (Windows), systemd user timer with `Persistent=true` (Linux), cron as a fallback. One unit per workspace, so DEV and LIVE never share one. The unit names the workspace explicitly and runs the engine, not the legacy `daily`. A schedule is reported active only when the OS says so (`launchctl print`, `schtasks /Query`, `systemctl is-enabled`, `crontab -l`); otherwise Settings shows the reason. `hireframe schedule install|status|remove [--time HH:MM] [--frequency daily|weekdays]`. Installing replaces the old `com.hireframe.daily` unit.
- **Form preparation, human review.** `scripts/form_mapper.py` fills a field only on an exact match with a verified profile value. Salary, consent, eligibility, free-text motivation, checkboxes, selects, phone numbers the profile lacks and anything unrecognised stay empty with a reason. Login walls, CAPTCHAs, pages with no form and unreachable pages become a manual handoff; after a login or CAPTCHA the browser is left to you. Submit buttons are never clicked. Prepared applications go to `review-queue.json`; approving, requesting changes, dismissing and "I submitted it" need an explicit confirmation from you, and only the last one updates the tracker.
- **CVs that fail loudly.** `generate_tailored_cv` now refuses to build without confirmed facts or a name (no more "Candidate"), returns an explicit error when a requested PDF cannot be produced (the old export printed whatever page was open), validates .md, .docx and .pdf, and writes `cv/<name>.provenance.json` (master hash, source file hashes, listing, evidence, model or deterministic, output hashes). A master .docx without `{{TARGET_ROLE}}` style placeholders no longer yields an unchanged copy labelled "tailored". The engine uploads only a PDF or a tailored .docx, never a Markdown draft.
- **Dashboard.** Today shows the engine: state, stage progress, funnel (discovered, evaluated, shortlisted, prepared, ready for review, reviewed and submitted by you), warnings, sources with problems, rejected listings with reasons, failed CVs, next run, resume button and the review queue. Settings > Automation has a schedule card with the OS-confirmed status, next run, last scheduled event, log path and diagnostics. New endpoints: `/api/engine/status|run|resume|runs/<id>`, `/api/review`, `/api/schedule`.
- **Chrome attach and tabs** (from the earlier CDP work): attach to an existing Chrome on loopback, new/list/switch tab, file upload restricted to `cv/`.
- **Release pipeline.** The build jobs now have a 60 minute limit: in v0.11.1 the macOS job was cancelled after 15 minutes and left an incomplete draft release with no `latest.json`.
- **Tests.** Real headless Chromium against local mock pages (the mock server counts form POSTs: zero), scheduler logic for all four backends against a fake OS, the real CLI against a local feed, cross-process lock, CV integrity and validation, API and panel rendering.
- **Known limitations.** The schedule installers were exercised against a fake OS and, on macOS, only for plist generation; no real launchd, Task Scheduler or systemd unit was installed during development, and Windows and Linux were not run on hardware. A launchd job that runs a repository under `~/Documents` may need Files and Folders permission. The v0.11.0 `latest.json` on GitHub still lacks the Windows entry, so Windows installs of v0.11.0 will not see updates until a release with a validated manifest is published. v0.11.1 exists only as an incomplete draft. macOS/Windows code signing and notarization are not configured. The dashboard panel was checked by rendering tests, not by eye.

## 0.11.1 - Version display and updater manifest fixes (2026-12-18)

- **Installed version shown consistently.** The footer, the About card and Settings > Updates showed a hardcoded 0.10.0 or older fallback in v0.11.0. The desktop shell now passes its own build version (`CARGO_PKG_VERSION`) to the local server as `HIREFRAME_APP_VERSION`; `scripts/serve.py` exposes it as `app_version()` (dev fallback: `tauri.conf.json`), and the UI reads it from the Tauri `get_update_status` call or `system/status`. No release version is hardcoded in the frontend. The latest available version still comes only from the updater check. Regression test: `tests/test_app_version.py`.
- **Updater manifest includes Windows.** In v0.11.0 the three matrix jobs each downloaded, merged and re-uploaded `latest.json`; the Linux upload overwrote the Windows entry (`windows-x86_64` missing). `latest.json` is now assembled once, after all builds, by `scripts/build_updater_manifest.py` from the release's real `.sig` files, and the release stays a draft until `scripts/validate_updater_manifest.py` passes (required platforms, URLs that match release assets, signatures for the expected version). Tests: `tests/test_updater_manifest.py`.
- **Known limitations.** v0.11.0 on GitHub keeps its original `latest.json`. macOS/Windows OS-level code signing and notarization are still not configured. The browser/CDP work remains excluded. Screenshots in the docs are from v0.9.0.

## 0.11.0 - Autonomous Daily Engine Integration (2026-12-17)

- **Autonomous Daily Engine.** Added `scripts/daily_engine.py`, a checkpointed 7-stage engine (preflight, discover, verify_filter, fit_assessment, cv_generation, form_preparation, record_and_notify) reachable via `hireframe daily --engine`. Runs persist to `$DATA_DIR/runs/daily-<id>.json` so interrupted runs resume without duplicating tracker rows or CVs. Discovery reuses `scout_feeds.run` (Web Intelligence provenance, dedup, gates, scoring, usage accounting); tracker mutations go through `tracker_cli` (locking, backup, fingerprint, update-or-add); the whole run is serialized across processes with `hfcore.locked_file`.
- **Fact-checked tailored CVs.** Added `scripts/cv_generator.py`: generates tailored `.md` (and optional `.docx`/`.pdf`) strictly from `career-context.md`, verifies the master CV is never modified (SHA-256 before/after), runs `cv_factcheck` before writing, and falls back to a deterministic CV when no model is available. `tracker_cli` gained `cv_version`.
- **Workspace readiness.** Added `scripts/workspace_discovery.py`: read-only inspection of tracker schema, hooks, sources, master CVs, providers and browser runtime, reporting a readiness score and missing resources.
- **Tests.** Synthetic coverage for the engine (resume/recovery, concurrent-run guard, idempotent tracker writes, rejected-listing logging, `today.json`), workspace discovery, and CV generation; made the scheduler idempotency test time-independent.
- **Known Limitations.** The authenticated-browser / Chrome CDP work (`browser_runtime.py`, `browser_worker.py`, `test_browser_cdp.py`) is intentionally not part of this release. macOS/Windows code signing and notarization remain unconfigured (updater bundles are signed with the Tauri updater key only). The engine never clicks Submit; form preparation stops before final submission and scheduled autonomous runs stay disabled by default.

## 0.10.0 - Workspace Surface, Nora Receptionist, Smart Routing & Scheduler (2026-12-17)

- **Workspace Surface & Document Viewer.** Added a reusable ~80% viewport overlay (`app/workspace-surface.js`, `app/style.css`) with minimize/restore pill, maximize mode, and responsive full-screen support, plus a safe allowlisted workspace document backend (`scripts/workspace_docs.py`) supporting Markdown (XSS-escaped), JSON, CSV, text, inline PDF viewing, and contextual draft approval/rejection.
- **Playwright Agent Browser & Human-Control Safeguards.** Added a persistent isolated Chromium worker (`scripts/browser_worker.py`, `scripts/browser_runtime.py`) using `$DATA_DIR/browser-profile/`. Supports visible/headless navigation, structured page inspection, live viewport snapshots, pause/resume, manual control handoff, CAPTCHA/login detection, and hard blocks on sensitive fields (`password`, `otp`, `cvv`, `token`) and agent `submit` clicks.
- **Nora Receptionist & Multi-Agent Coordination.** Added Nora (`scripts/receptionist.py`, `app/reception.js`, `app/office.js`, `app/agents.js`) as the Recruitment Office coordinator. Parses ES/EN requests deterministically before calling models, decomposes work into parallel or dependent waves across `Scout`, `Milo`, `Iris`, `Echo`, `Piper`, and the Agent Browser, and consolidates results and human decisions.
- **Smart Routing & Integration Recommendations.** Upgraded `scripts/router.py` with `classify_access_kind()` (`deterministic`, `local`, `api_key`, `subscription_cli`), budget-aware fallback without silent paid API fallbacks, `recommend_configuration()` (including non-mutating simulation), `apply_recommended_configuration()`, and `get_control_centre_state()`.
- **Usage Provenance & Consumption Visibility.** Enriched `scripts/usage.py` with per-provider access kind, error and 429 rate-limit counts, cache hit counts, last activity timestamps, measured vs estimated cost provenance, and recent execution history.
- **Persistent Scheduled Routines & Granular Permissions.** Added `scripts/scheduler.py` (`$DATA_DIR/scheduler.json`, all routines disabled by default) with `daily`/`weekdays`/`weekly`/`manual` schedules, overlap prevention, daily idempotency, pause/permission enforcement (`automatic` required for unattended scheduled runs), failed-step retries, in-app daemon (`SchedulerDaemon` in `scripts/serve.py`), and honest separation between in-app and OS scheduling.
- **Settings Control Centre.** Added the **Smart Routing** tab (`app/settings.js`) with level quick-switching, 3 integration health cards, live browser test (`POST /api/browser/test`), level capability guide, routing simulation, restore-recommended action, and Scheduled Routines management.
- **Known Limitations.** The Agent Browser requires a local Python interpreter with Playwright and Chromium installed; unattended execution while the desktop app is closed requires configuring the OS scheduler; macOS/Windows code signing and notarization are not configured; Windows and Linux desktop binaries are built in CI and have not been manually verified on physical hardware.

## 0.9.1 - Opportunities vs Application Pipeline (2026-12-17)

- **Opportunities vs Application Pipeline.** Separated unapplied opportunities (`New / To review`) from submitted and active processes (`Application pipeline`, with direct links to Tracker, Board, and Follow-ups), `Dream jobs`, `Closed`, and conditional `Needs review` for blank or unrecognized statuses (`app/eligibility.js`, `app/app.js`).
- **Cross-Source Duplicate & Shortlist Alignment.** Added canonical URL normalization (`normalizeUrl` in `app/eligibility.js` and `cache_store.normalize_url` in `scripts/cache_store.py`) and `(company, role)` matching so already-applied jobs do not reappear as new opportunities or in `build_shortlist` (`scripts/hireframe.py`, `scripts/hfcore.py`).
- **Contextual Actions & Status Transitions.** Updated primary actions (`Prepare application`, `Prepare follow-up`, `Prepare interview`, `Review status`, `View in Tracker`) and editor status handling (`openEditor`, `saveEditor`) so status transitions move records across views immediately without losing application history.

## 0.9.0 - Web Intelligence WI1 & Visual Design Alignment (2026-12-17)

- **Web Intelligence (WI1).** Added `scripts/web_intel.py` with public connectors for `schema.org/JobPosting` JSON-LD, Workable, SmartRecruiters, and Recruitee alongside existing feeds. Added per-source discovery reporting (`ok`, `failed`, `skipped_manual`), canonical URL normalization (`cache_store.normalize_url`), conservative duplicate flagging (`possible_duplicate_of` without silent merging), bounded posting snapshots with SHA-256 change detection in `$DATA_DIR/intel/records.json` and `$DATA_DIR/intel/runs.jsonl`, `GET /api/intel/summary`, explicit separation of verifiable source facts from AI fit assessments, and usage-level / `PRIVACY=local-only` / budget-aware discovery scoring in `scripts/scout_feeds.py`. `tracker.csv` remains the single canonical tracker, and saving a Dream in `dreams.csv` never automatically subscribes it (`watch_feed=1` must be explicit).
- **Visual Design & Navigation Alignment.** Introduced unified layout, spacing, radius, control, badge, and origin-pill tokens across Light and Dark themes (`app/tokens.css`, `app/style.css`), added consistent 16px stroke icons and `Work` / `Operations` grouping in the sidebar (`app/app.js`), unified `Office | Tracker | Board` and segmented switchers, verified `768×900` responsive navigation without horizontal overflow, improved Dashboard KPI grid alignment and fixed Tracker/Activity table clipping at `1280×860`, and surfaced `Scout Run Summary`, `New today` / `Earlier` badges, `Source facts` vs `Fit assessment`, and `Scout` office status (`app/office.js`).
- **Reliability & Cross-Platform Safety.** Added cross-platform file locking in `scripts/hfcore.py` (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows, and per-path `threading.RLock`) plus bounded `PermissionError` retries in `write_bytes_atomic()`. Raised `_HireframeHTTPServer.request_queue_size` to `128` in `scripts/serve.py` to prevent TCP connection resets under concurrent browser loads, made `app/settings.js` load each section independently with a visible error notice and `Retry` button, and added a reload fallback in `app/app.js` if `HireframeSettings` is unavailable.
- **Known Limitations.** Native Windows and Linux desktop runtimes have not been manually verified on physical hardware in this release (cross-platform locking and atomic-write retries were verified via mocked unit tests on macOS, and platform installers are built via GitHub Actions). Responsive refinements for 4-card KPI wrapping around `960px` viewport widths and narrower Tracker table ergonomics are deferred to a follow-up pass.

## 0.8.0 - AI Execution Recovery, Design System & Linux Targets (2026-12-16)

- **Design System & Local Typography.** Replaced the Blueprint & Burnt Orange tokens with a white-dominant Light Mode (`#FFFFFF` / `#FAF8F4` / `#2457D6`), deep cool-charcoal Dark Mode (`#101217` / `#1A1E28` / `#7EA3FF`), semantic status indicators (green done, red error, blue waiting/review, neutral graphite idle/working/paused), and independent agent identity tokens (`Scout`, `Milo`, `Iris`, `Echo`, `Piper`). Bundled official SIL OFL 1.1 variable WOFF2 fonts (`Instrument Sans`, `JetBrains Mono`, `Pixelify Sans`) in `app/fonts/` with `font/woff2` MIME registration in `scripts/serve.py`.
- **Responsive Navigation, Tracker & Board.** Fixed collapsed narrow-viewport navigation (`390px`–`845px`) to wrap cleanly without clipping or stray dividers, improved Tracker `.table-wrap` scrolling and single-line ISO dates, and tuned `.board-grid` column sizing so all five pipeline columns fit cleanly at desktop widths.
- **AI Execution Recovery & Usage Levels 1–4.** Restored end-to-end CLI and model routing (`Claude Code`, `Codex CLI`, `Antigravity CLI`), added explicit `provider_id` passthrough from `#recipeDialog` to `TaskManager`, persisted `routing_policy`, `routing_reason`, `escalated`, and `usage` provenance on task records, fixed Level 3 permission UI sync, and fixed `#office` / `#steady` (`tl(k)` / `persMode()`) and `AI Providers` (`renderProviderGroup` / `local_llm`) crashes.
- **Unified Provider Status Contract.** Consolidated `/api/providers` and `/api/browser-agents` onto `providers.compute_provider_status()` so `Installed`, `Authenticated`, `Available`, `Tested`, and `Working` states stay consistent across Settings tabs, and propagated real execution outcomes via `record_execution_outcome()`.
- **Linux Release Targets.** Added `ubuntu-22.04` to `.github/workflows/desktop-release.yml` and configured `deb`/`rpm` `python3` runtime dependencies in `desktop/src-tauri/tauri.conf.json` to produce `.deb`, `.AppImage`, and `.rpm` artifacts alongside macOS and Windows.
- **Known Limitations.** Windows 10/11 and Linux desktop runtimes have not been manually verified on hardware in this release (built and packaged via GitHub Actions).

## 0.7.2 - Cumulative Historical Milestones & Funnel Continuity (2026-12-16)

- **Cumulative Historical Milestones.** Added six additive, backwards-compatible columns to `tracker.csv` (`reached_response`, `date_responded`, `reached_interview`, `date_interview`, `reached_offer`, `date_offer`). Milestone flags use `1` or empty, and `date_*` columns store optional ISO dates (`YYYY-MM-DD`; empty means unknown, never fabricated). Reaching a response, interview, or offer now latches additively so later rejections, withdrawals, closures, or `no-response` updates never erase historical funnel milestones.
- **Current State vs Historical Funnel.** Separated operational current state (`status`, `outcome`, `date_outcome` for Tracker, Board, Follow-ups, and active Opportunities CTAs) from cumulative historical milestones used by Dashboard KPIs, Pipeline health, Odds, Sources, Swarm, Weekly activity, and backend/CLI funnel analytics. Multiple interview rounds on a single row count as one unique application in the funnel.
- **Inbound Opportunities vs Applications Sent.** Distinguished inbound recruiter/company opportunities (no submitted application) from submitted applications (`date_applied` or active application status). Inbound opportunities count in Responses, Interviews, and Offers without inflating Applications sent.
- **Manual Milestone Editing & Full Parity.** Added a **Historical milestones** fieldset to the Edit dialog (`#editForm`) and `--reached-*` / `--date-*` flags to `tracker update` (`scripts/tracker_cli.py`), and aligned `app/eligibility.js`, `app/app.js`, `scripts/hfcore.py`, `scripts/recipes.py`, and `scripts/funnel.py` so frontend, backend, and CLI funnel metrics agree.
- **Backwards Compatibility & Regression Tests.** Legacy `tracker.csv` files without the six milestone columns continue to load and save cleanly. Added frontend continuity tests (15–17) and `tests/test_funnel_history.py` (4 tests).
- **Known Limitations.** Windows 10/11 runtime has not been manually verified.

## 0.7.1 - Product Continuity & Regression Fixes (2026-12-15)

- **Canonical Application-State & State-Aware CTAs.** Added `app/eligibility.js` (`isAppliedRecord`, `primaryActionForOpportunity`) and aligned `normalise()` (`app/app.js`) and `_run_pipeline_analytics()` (`scripts/recipes.py`) so records with populated `date_applied` or later statuses (`applied`, `screen`, `interview`, `in conversation*`, `offer`) are recognized as applied while preserving terminal outcomes (`rejected`, `withdrawn`, `no-response`). Already-applied opportunities in **Opportunities** no longer show `Prepare application` and instead offer `Prepare follow-up`, `Prepare interview`, or `View in Tracker`.
- **Shared Eligibility & Exclusion Policies.** Unified `isLegacyDreamWatchRow`, `isClosedOrIneligible` (including `not eligible` and `gated`), and `never_apply` matching (`companyMatches`, including `NN/g` ↔ `Nielsen Norman Group (NN/G)`) across Tracker/Board Dreams filter, Dream Jobs, Opportunities, CV/Portfolio case-study selector (`craftCandidates`), and Recipe opportunity selectors (`app/recipes.js`) without deleting historical records.
- **Dream Jobs Restoration & Deduplication.** Restored `dreamsStrip()` inside a dedicated **Dream Jobs** tab in **Opportunities** (`#dreams` alias) and added `resolveDreamItems()` so the tab badge and rendered Dream Jobs list deduplicate companies appearing in both `tracker.csv` (`dream=1`) and `dreams.csv`.
- **Philosophy / Steady & Proposed Updates.** Restored **Steady** (`#steady`) to main navigation, restored the calm Philosophy reflection block on **Dashboard**, and restored **Proposed Updates** (`viewInbox()`) inside **Activity & Proposals** (`Tasks & Log | Proposed Updates` tabs, `#inbox` alias, and Dashboard `Review proposals` link) with mandatory user approval.
- **Navigation & Settings Improvements.** Aligned main navigation to 7 destinations (`Dashboard`, `Workspace`, `Opportunities`, `CV & Portfolio`, `Interviews & Follow-ups`, `Activity & Proposals`, `Steady`), visually separated **Settings** at the bottom of the sidebar (`#sideUtil`), relocated `Your folder` from the sidebar into **Settings → General**, and added discoverable links for `Weekly review`, `Proof`, `Log an update`, and `About`.
- **Regression Tests.** Added `tests/test_frontend_continuity.js` (14 continuity tests) alongside existing Python (138) and Rust (6) suites.
- **Known Limitations & Unverified Scope.** Windows 10/11 runtime has not been manually verified. Live end-to-end browser verification of the `Accept all` proposal button and canonical `proposals.csv` (`kind=outcome, outcome=interview`) transition was not executed (inspected in code only).

## 0.7.0 - Integrated Workspace, Guided Recipes & Board (2026-12-15)

- **Workspace & Navigation.** Consolidated navigation into **Workspace** (`Dashboard`, `Workspace`, `Opportunities`, `CV & Portfolio`, `Interviews & Follow-ups`) and **Operations** (`Activity & Proposals`, `Settings`), preserving legacy hash aliases. Added an accessible 3-way **Office | Tracker | Board** view switcher sharing `state.rows`, `state.filter`, and `#q` search without duplicating data.
- **Definitive Specialist Alignment.** Aligned code, UI labels, recipes, and docs: **Scout** (opportunity discovery & fit), **Milo** (CV, portfolio & case studies), **Iris** (workspace organisation, communication & proposed changes), **Echo** (reflection, alternatives & interview preparation), and **Piper** (pipeline metrics, follow-ups & weekly reviews).
- **Guided Recipe System (14 activities across 5 phases).** Added `scripts/recipes.py` and `app/recipes.js` with a Guided Recipe Runner supporting live task polling, cancellation, and explicit 3-state human review (**Pending review**, **Accept**, **Edit**, **Reject** — no automatic writes or silent acceptance).
- **Dashboard, Opportunities, CV & Interviews.** Redesigned `Dashboard` with real denominators, bottleneck diagnosis, weekly activity, response patterns, and single-primary-action **Actions today**. `Opportunities` filters out closed/rejected/gated roles by default, adds role-family chips, and separates hard gates from inferred fit. `CV & Portfolio` removes the Montaigne banner and integrates CV review and case-study selection. `Interviews & Follow-ups` connects interview prep (Echo) and follow-ups (Piper) to the canonical tracker.
- **Provider Honesty & Usage Provenance.** Separated 5 provider states (`Installed`, `Authenticated`, `Available`, `Tested`, `Working`), added `Antigravity CLI` (`agy`) failing closed (`supported: False`), and added explicit usage provenance tags (`Measured`, `Estimated`, `Not reported`).
- **Design System Integration Layer.** Extracted semantic tokens into `app/tokens.css` and documented the integration map in `docs/design-system-integration.md`. Fonts remain local system stacks (no external Google Fonts requests) pending the revised Claude Design artefact.
- **Known Limitations.** Windows 10/11 runtime and interactive browser click-through are not tested by hand in this release candidate.

## 0.6.3 - Runtime ACL, external links and Dreams isolation (2026-12-15)

Published as a [GitHub Release](https://github.com/joselblas/hireframe/releases/tag/v0.6.3) on 2026-12-15 by the `Desktop Release` workflow: `Hireframe_0.6.3_aarch64.dmg`, the Windows `.msi` and `-setup.exe`, the signed macOS updater bundle, and `latest.json` (the in-app updater now offers 0.6.3 on macOS and Windows).

- **Tauri ACL and external links.** The updater and link commands failed with `Command ... not allowed by ACL`. Tauri 2.13 compares the IPC origin taken from the HTTP `Origin` header, which has no `/app/` path, with the configured pattern. The remote pattern in `desktop/src-tauri/capabilities/default.json` is now `http://127.0.0.1:*`. The four commands keep explicit permissions (`get_update_status`, `check_for_updates`, `install_available_update`, `open_external_url`). `verify_command_origin` still runs on every command and external URLs are still limited to HTTP and HTTPS by `validate_external_http_url()`. Rust tests cover the permission behaviour.
- **Today actions.** `matchTodayRow()` finds the tracker row for a job by exact URL first, then by normalised company and role. It never edits another application on a loose match. **Log applied** and **Skip** work and their state persists. New visible actions: **Prepare CV draft**, **Log applied**, **Skip**. When no safe match exists, the app says so.
- **Scout.** More tolerant RSS and XML parsing, with source errors still reported and a partial status when some sources fail. Clearer explanation of the selection gates. New fields `date_found` and `is_new_today` separate new listings from ones already selected. Activity shows readable text instead of internal workflow ids.
- **Dreams isolation.** Marking one listing as a Dream no longer marks other listings from the same company or domain. Feeds are only watched when a dream entry has `watch_feed` set explicitly, and scraping never sets `dream="1"`. Older rows written by previous runs (`source="dream:..."`, notes starting with `dream watch`, `dream="1"`) are recognised by `isLegacyDreamWatchRow()` and hidden from Dreams. They are not deleted or rewritten in `tracker.csv`, and the app says when some are hidden.
- **Browser & Agents.** Separate states for Detected, Configured, Test status and Text-only. `cli_tested_ok` is separate from `auth_verified`. Finding a CLI with `--version` does not mean its sign-in is verified, and `auth_verified` stays false without real evidence. A direct link to Configure in Automation, and a clearer reason when scheduled runs are disabled.
- **Philosophy and Point of View.** Principle and Point of View get a clearer editorial treatment. Today shows one reflection block, not two.
- **Verification.** 133/133 Python tests, 6/6 Rust tests, JavaScript syntax checks on the five checked files, and a manual test of the packaged macOS app (Check for Updates, opening HTTPS links, Dreams and feed isolation, the new Today actions). The Windows 10/11 runtime has not been tested by hand.

## 0.6.2 - Navigation, Office/Tracker switch and About (2026-12-14)

- **Navigation in three groups:** Daily (Today, Workspace, Activity, Proposed updates, Follow-ups), Tools (Overview, Log an update, CV and portfolio, Proof, Weekly review, Steady, Interview prep) and App (Settings, About).
- **Workspace:** Office and Tracker are two views of the same workspace, switched in place without losing data.
- **About** loads inside the app.
- **Office polish:** contrast, nameplates, design tokens, and one office instead of several. Philosophy voices get pixel portraits and full frames.
- **Fixes:** Today, Scout feed handling and the Claude Code CLI runner.

## 0.6.1 - First-run checklist and reliability (2026-12-14)

- **First-run setup checklist** in Settings: choose your AI setup and complete one working integration at your own pace. It updates while a task runs and can be hidden.
- **Provider template isolation:** adding the Claude Code CLI provider no longer inherits fields from an Ollama provider template.
- **stdout pipe fix:** the daily scout no longer fails when its output pipe closes early (`BrokenPipeError`).
- **Desktop start:** the app navigates once, on the first ready signal from the local server.

## 0.6.0 - Recruitment Office, Blueprint Desk and manual updater (2026-12-14)

- **Recruitment Office.** An isometric pixel-art office where five agents work beside you: Scout, Milo, Iris, Echo and Piper. Their states come from real tasks only. See [docs/recruitment-office.md](docs/recruitment-office.md).
- **Blueprint Desk.** New visual direction: square corners, hairline frames, steel corner brackets and a new square logo across the app, pages and desktop icons. See [docs/design-system.md](docs/design-system.md).
- **Desktop updater.** Check for Updates in the native menu. The app also checks when it starts. Nothing is installed without your explicit confirmation.
- **Persistent tasks and approvals.** Tasks are stored in `tasks.json` in your folder, reconciled at start, and shown in Activity. Sensitive steps wait in an approval queue. Interrupted or failed tasks can be resumed safely; stale results fail closed.
- **CLI agents.** An isolated runner for CLI agents (`scripts/cli_agent_runner.py`). Claude Code is the first supported agent, in `text_only` mode, through argument arrays (no shell), an environment allowlist and a throwaway working folder. Agents without an enforceable tool-disabled mode fail closed. Opt-in routing and local-only privacy hardening.
- **Context and efficiency.** A shared career parser, context engine alignment, caching of fact-checked drafts only, and usage metrics that leave out failed fact checks.
- **Data integrity.** Workspace continuity, optimistic concurrency with SHA-256 fingerprints and HTTP 409 on stale saves, atomic writes, cross-process `fcntl.flock` locks, a safe tracker CLI for agents, and `tracker.csv` as the single canonical tracker.
- **Configuration ownership.** Clear owners for machine config, workspace preferences, providers and automation, with no silent persistence of inherited values.

## 0.5.0 - Contextual Philosophy Experience

- **Philosophical presence:** Replaced static philosophy boxes with `app/philosophy.js` and `app/philosophy-voices.json`, featuring minimalist editorial SVG portraits, honest attribution labels (`inspired_by`, `paraphrased_idea`, `hireframe_principle`), and four adaptive visual layouts (`conversational`, `inline`, `editorial`, `quiet`).
- **Design & philosophical voices:** Integrated Donald Norman, Jakob Nielsen, Steve Krug, Alan Cooper, and Steve Jobs alongside Socrates, Epictetus, Hannah Arendt, William James, Michel de Montaigne, Laozi, and Hireframe's own principles.
- **Organic workflow integration:** Context-triggered interventions in Today, Steady, Craft, Follow-ups, Onboarding, and Settings (Automation & AI Providers), with `Read more`, `Another perspective`, `Why this?`, `Save`, and 7-day `Dismiss` cooldowns.

## 0.4.0 - Efficiency Engine

- **Context engineering:** Task-specific context profiles (`scripts/context_engine.py`) with size budgeting, job text deduplication, and strict preservation of verified facts and `Do not claim` constraints.
- **Exact caching & URL normalization:** SHA-256 fingerprinted cache (`scripts/cache_store.py`) with automatic invalidation on profile/prompt changes and tracking-parameter stripping.
- **Intelligent task router:** Policy-driven routing (`scripts/router.py`: `local_first`, `lowest_cost`, `lowest_latency`, `quality_first`, `user_selected`) with deterministic pre-filtering in `scout_feeds.py` and no silent paid fallback.
- **Prompt caching, retries & observability:** Anthropic ephemeral prompt caching, bounded retries, and efficiency metrics (`cache_hit_rate_pct`, `calls_avoided`, `local_share_pct`, `avg_context_reduction_pct`) surfaced in Settings → Usage & Efficiency.

## 0.3.0 - Onboarding, Settings & Automation Architecture

- **Progressive onboarding:** 5-step guided setup (`#onboarding`) covering Welcome, Job-search profile, optional AI configuration (local models, external APIs, or CLI agents), Automation preferences, and Review & finish.
- **Settings hub:** 7-section Settings (`#settings`) for General, Profile, AI Providers (with workflow routing and connection testing), Browser & Agents, Automation, Usage & Costs, and Privacy & Security.
- **Provider abstraction & Keychain storage:** Multi-provider registry (`scripts/providers.py`), Google Gemini API support (`scripts/llm.py`), OS-native Keychain/Secret Service credential storage (`scripts/secrets_store.py`), and strict no-silent-paid-fallback routing.
- **Automation & transparency:** 4 automation levels with locked non-negotiable approval rules (`scripts/automation.py`) and honest execution/cost telemetry (`scripts/usage.py`).

## 0.2.4 - Today screen improvements

- **Dynamic headline & layout:** Today's headline reflects `today.json` and pending follow-ups, with cards reordered by actionability (jobs/empty state, compact Follow-ups due, Dreams, collapsible Point of view, and setup chat when needed).
- **Setup & CV/Portfolio:** "Start with any chat" only appears when `career-vault.md` or `hooks.csv` is missing, and a "Rebuild from a chat" link on CV and portfolio reopens the flow.
- **Privacy, contrast & controls:** Updated privacy copy to "computer", enforced one primary button per view, cleaned up Dream cards (merged waiting chip, neutral note, >= 3:1 heart contrast), and replaced the Point of view native select with a styled dropdown using plain-language labels.

## 0.2.3 - Smart dream company matching

- **Live tracker search:** Typing a company name in "Add dream company" suggests matching companies already in your tracker so you can click to link them.
- **Fuzzy & domain matching:** Dream companies (e.g. `NN/g`) automatically match and merge with tracked roles (e.g. `Nielsen Norman Group (NN/G)`) in the Dreams panel and `scout_feeds.py`.

## 0.2.2 - Footer metadata & update confirmation

- **Footer:** Displays app version, release date, copyright, and MIT License at the bottom of the app (EN and ES).
- **Update confirmation:** Prompts the user with a native "Update now" / "Later" dialog before downloading and installing an update.

## 0.2.1 - Desktop fixes

- **No leftover sample data:** Connected desktop sessions no longer show fictional `SAMPLE_DREAMS` or fictional `Your top 4` when `dreams.csv`, `today.json`, or `tracker.csv` are absent.
- **Clickable external links:** Handled `target="_blank"` links in the Tauri webview via `on_new_window` so "Open posting", "Careers", "News", and "Design and story" open in the default browser.
- **Design & Story route:** Served `/design/` and `/story/` in `scripts/serve.py` and bundled them in `tauri.conf.json`.

## 0.2.0 - Dreams

- **Data:** Added `dream` and `dream_why` columns to `tracker.csv` (backwards-compatible migration: missing columns read as empty, existing rows are never rewritten on read) and `dreams.csv` for watching dream companies even with no open role.
- **Scouting:** Added daily checks of `careers_url` and `news_url` for dream companies in `scripts/scout_feeds.py`, plus a read-only LinkedIn/X social sweep guide in `playbooks/scout.md`.
- **Dashboard:** Added gold heart toggles with `aria-pressed` and keyboard support, a **Dreams** strip at the top of Today (with empty state and inline company form), and a **Dreams only** filter in the Tracker.
- **Perspective:** Added `dream_marked`, `dream_waiting` (with tunnel-vision guard pointing to other active opportunities), and `dream_rejected` (day-one acknowledgement, day-two+ lens) across all 10 modes in EN and ES.
- **Skills & playbooks:** Added "propose, never decide" dream detection rules.

## 0.1.0 - Desktop wrapper

- Initial Tauri v2 desktop wrapper for macOS and Windows (`desktop/`), bundling `app/` and `scripts/serve.py` with GitHub Releases workflow and updater scaffolding.
