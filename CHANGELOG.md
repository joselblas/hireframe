# Changelog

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
