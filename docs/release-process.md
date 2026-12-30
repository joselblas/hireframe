# Release process

How a hireframe version is built, checked and published. For developers. Updated for v0.20.0.

## Where the version lives

Change them together. A mismatch shows the wrong version in the footer, the About view or the updater, and the release workflow refuses a tag that does not match `tauri.conf.json`.

| File | Field |
|---|---|
| `desktop/package.json` | `version` |
| `desktop/src-tauri/Cargo.toml` | `version` (then `Cargo.lock` updates on build) |
| `desktop/src-tauri/tauri.conf.json` | `version` |
| `scripts/browser_mcp_server.py` | `serverInfo.version` |
| `app/app.js` | `APP_META.date` only. The app reads its version from `tauri.conf.json` through `scripts/serve.py` |
| `CHANGELOG.md` | New entry at the top |
| `design/index.html`, `design/es/index.html` | Version in the line above the title |
| `desktop/README.md`, `docs/architecture.md`, `docs/roadmap-and-limitations.md` | "Current version" and "Status at" lines |

## Checks before tagging

Run against a DEV data folder, never the LIVE one (`HIREFRAME_DATA=<dev folder>`).

```sh
python3 -m unittest discover -s tests -v          # Python tests (v0.20.0: 484, see the known failures in roadmap-and-limitations.md)
for t in tests/*.js; do node "$t"; done           # app tests
(cd desktop/src-tauri && cargo test)              # Rust tests
for f in app/*.js; do node --check "$f"; done
python3 scripts/privacy_check.py                  # no personal data in the repo
```

For changes people can see, also run `python3 scripts/a11y_audit.py` (needs Playwright and axe-core) and update `docs/screenshots/`.

### Manual test of the packaged app

Build locally (`cd desktop && npm run build`) and open `desktop/src-tauri/target/release/bundle/macos/Hireframe.app`. Check at least:

- Check for Updates (native menu) gives a dialog, and nothing installs without confirmation.
- External HTTPS links open in the default browser; non-HTTP(S) links are refused.
- The main views load inside the app, including About.
- The areas changed in this release.

Record what was tested and on which system in the CHANGELOG entry. Say plainly what was not tested.

## Tag and publish

1. Commit the release (`Release vX.Y.Z: ...`) and push a tag `vX.Y.Z`. This starts `.github/workflows/desktop-release.yml`.
2. When the release is published, push the same commit to `master`. GitHub Pages and `install.sh` are served from `master`, so in this order they never describe a version people cannot download.
3. The workflow builds on `macos-latest`, `windows-latest` and `ubuntu-22.04` with `tauri-apps/tauri-action` and creates the GitHub Release `Hireframe vX.Y.Z` with:
   - `Hireframe_X.Y.Z_aarch64.dmg` (macOS, Apple silicon)
   - `Hireframe_X.Y.Z_x64-setup.exe` and `Hireframe_X.Y.Z_x64_en-US.msi` (Windows), with `.sig` files
   - `Hireframe_X.Y.Z_amd64.AppImage`, `Hireframe_X.Y.Z_amd64.deb` and `Hireframe-X.Y.Z-1.x86_64.rpm` (Linux), with `.sig` files
   - `Hireframe_aarch64.app.tar.gz` and its `.sig` (macOS updater bundle)
   - `latest.json`, read by the in-app updater from `releases/latest/download/latest.json`
4. **Confirm the release exists** on the Releases page, with all assets, before saying a version is published or linking to it. A pushed tag alone is not a release: v0.19.0 stayed a draft because GitHub had no macOS machine free. In that case rerun the failed job.

The local build does not produce the published DMG or the updater artifacts. They come only from the workflow.

## Signing

- **Updater signatures:** updater artifacts are signed with the Tauri updater key (`TAURI_SIGNING_PRIVATE_KEY`, a GitHub secret). The public key is in `tauri.conf.json` (`plugins.updater.pubkey`). The app refuses updates whose signature does not match.
- **Apple code signing and notarization:** not configured. The Apple variables in the workflow are commented out, so macOS may warn the first time the app is opened. Windows builds are not code-signed either.
- Never commit the private key or its password.

## After publishing

- Check that an installed previous version offers the update and installs it only after confirmation.
- Update README links or download notes if the asset names changed.

## Updater manifest (since v0.11.1)

The matrix builds no longer write `latest.json` (`includeUpdaterJson: false`), because concurrent uploads dropped the Windows entry in v0.11.0. The flow is:

0. A `create-release` job makes the draft release once (or reuses the existing one for the tag) and passes its id to the builds. Before v0.15.0 each build created it and they raced into duplicate drafts.
1. Tag `vX.Y.Z`. The three platform builds attach installers and `.sig` files to that **draft** release by id.
2. The `updater-manifest` job lists the release assets, builds `latest.json` from the real `.sig` files (`scripts/build_updater_manifest.py`) and validates it (`scripts/validate_updater_manifest.py --version X.Y.Z --assets assets.txt`): macOS Apple Silicon (both aliases), Windows x64 and Linux x86_64 must be present, URLs must point at release assets, signatures must be for that version.
3. Only if validation passes does the job upload `latest.json` and publish the release as latest.

A platform without a signature is omitted, never faked.
