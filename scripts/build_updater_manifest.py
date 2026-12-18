#!/usr/bin/env python3
"""Assemble the Tauri updater manifest (latest.json) from the release's real .sig files.

Replaces the per-platform download/merge/upload done by tauri-action, which raced when the
matrix jobs finished at the same moment and dropped the Windows entry. Only platforms whose
signature file AND asset both exist are emitted. Nothing is faked.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def mapping(version):
    v = version
    return [
        ("Hireframe_aarch64.app.tar.gz", ["darwin-aarch64", "darwin-aarch64-app"]),
        (f"Hireframe_{v}_x64-setup.exe", ["windows-x86_64", "windows-x86_64-nsis"]),
        (f"Hireframe_{v}_x64_en-US.msi", ["windows-x86_64-msi"]),
        (f"Hireframe_{v}_amd64.AppImage", ["linux-x86_64", "linux-x86_64-appimage"]),
        (f"Hireframe_{v}_amd64.deb", ["linux-x86_64-deb"]),
        (f"Hireframe-{v}-1.x86_64.rpm", ["linux-x86_64-rpm"]),
    ]


def build(sig_dir, assets, version, repo, tag, notes):
    platforms = {}
    for asset, keys in mapping(version):
        sig = Path(sig_dir) / (asset + ".sig")
        if asset not in assets or not sig.is_file():
            continue
        signature = sig.read_text(encoding="utf-8").strip()
        if not signature:
            continue
        entry = {
            "signature": signature,
            "url": f"https://github.com/{repo}/releases/download/{tag}/{asset}",
        }
        for k in keys:
            platforms[k] = dict(entry)
    return {
        "version": version,
        "notes": notes,
        "pub_date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": platforms,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--assets", required=True, help="file with one release asset name per line")
    ap.add_argument("--version", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--notes", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    assets = {l.strip() for l in Path(a.assets).read_text(encoding="utf-8").splitlines() if l.strip()}
    m = build(a.dir, assets, a.version, a.repo, a.tag, a.notes)
    Path(a.out).write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
    print("Platforms: " + ", ".join(sorted(m["platforms"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
