# Hireframe Desktop

Tauri v2 app for macOS, Windows and Linux that wraps the app (`app/`) and the local server (`scripts/serve.py`). Current version: 0.20.0. It needs Python 3.8 or later on the computer.

## What it does

- Starts `scripts/serve.py` on `127.0.0.1` and opens the dashboard in the app window once the server reports it is ready.
- Bundles `app/`, `scripts/`, `design/`, `story/` and `templates/` as resources (see `bundle.resources` in `src-tauri/tauri.conf.json`). Your data stays in your private folder, never inside the app.
- Native menu with **Check for Updates…** (macOS: app menu; Windows: Help menu).
- Opens external links (postings, careers pages) in your default browser.

## Updates

- The app checks for an update when it starts, and when you choose Check for Updates.
- If one is found, a dialog asks you first. Nothing is downloaded or installed without your confirmation.
- Updates come from `https://github.com/joselblas/hireframe/releases/latest/download/latest.json` and must match the signing key in `plugins.updater.pubkey`.

## Security (Tauri ACL)

- Capability file: `src-tauri/capabilities/default.json`. Window `main`, remote URL pattern `http://127.0.0.1:*`.
- Why the pattern has no path: Tauri 2.13 compares the IPC origin from the HTTP `Origin` header, which never includes `/app/`. A pattern with a path caused `Command ... not allowed by ACL` (fixed in 0.6.3).
- Exactly four commands, each with an explicit permission: `get_update_status`, `check_for_updates`, `install_available_update`, `open_external_url`.
- Every command calls `verify_command_origin(&window, &app)?` first.
- `open_external_url` accepts only `http` and `https` (`validate_external_http_url()`).
- Rust tests: `cd src-tauri && cargo test` (6 tests when written).

## Local development

```bash
cd desktop
npm install
npm run dev
```

## Build locally

```bash
cd desktop
npm run build
```

On macOS this produces `desktop/src-tauri/target/release/bundle/macos/Hireframe.app` and a `.dmg`. Use it for manual testing. The DMG, installers and updater artifacts people download are built by GitHub Actions, not locally. See [docs/release-process.md](../docs/release-process.md).

## Signing

- Updater artifacts are signed in CI with `TAURI_SIGNING_PRIVATE_KEY` (`.github/workflows/desktop-release.yml`, `bundle.createUpdaterArtifacts: true`).
- Apple code signing and notarization are not configured (the variables are commented out in the workflow). Windows builds are not code-signed.

## Platform status

- macOS (Apple silicon): packaged app last tested by hand for 0.6.3. Not repeated for 0.20.0.
- Windows 10/11: builds are produced, but the runtime has not been tested by hand. Beta.
- Linux: `.AppImage`, `.deb` and `.rpm` are produced, but have not been tested by hand. Beta.
