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

## Enabling signed auto-updates later

1. Generate a Tauri signing keypair:
   ```bash
   npx tauri signer generate -w ~/.tauri/hireframe.key
   ```
2. Put the generated public key in `desktop/src-tauri/tauri.conf.json` under `plugins.updater.pubkey`, and set `bundle.createUpdaterArtifacts` to `true`.
3. Add `TAURI_SIGNING_PRIVATE_KEY` (and optional `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`) to your GitHub repository secrets and uncomment them in `.github/workflows/desktop-release.yml`.
