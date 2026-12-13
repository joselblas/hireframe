# Hireframe Desktop (Phase 1)

Thin Tauri v2 wrapper around `app/` and `scripts/serve.py` for macOS and Windows.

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

On macOS this produces `desktop/src-tauri/target/release/bundle/macos/Hireframe.app` and a `.dmg` installer.

## Signed auto-updates

Signed auto-updates are enabled in `desktop/src-tauri/tauri.conf.json` (`plugins.updater.pubkey` and `bundle.createUpdaterArtifacts: true`) and built via `.github/workflows/desktop-release.yml` using `TAURI_SIGNING_PRIVATE_KEY`.
