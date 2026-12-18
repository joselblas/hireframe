#!/usr/bin/env python3
"""Fail a desktop release when required Tauri updater entries are missing."""

import argparse
import base64
import json
import sys
from pathlib import Path


REQUIRED_PLATFORMS = (
    "darwin-aarch64-app",
    "darwin-aarch64",
    "windows-x86_64",
    "linux-x86_64",
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--version", help="manifest and signatures must be for this version")
    ap.add_argument("--assets", help="file listing release asset names; every required URL must point to one")
    args = ap.parse_args()

    manifest_path = Path(args.manifest)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        platforms = manifest["platforms"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"Invalid updater manifest {manifest_path}: {exc}", file=sys.stderr)
        return 1

    if args.version and manifest.get("version") != args.version:
        print(f"Manifest version {manifest.get('version')!r} != expected {args.version!r}", file=sys.stderr)
        return 1

    missing = [key for key in REQUIRED_PLATFORMS if key not in platforms]
    if missing:
        print("Missing required updater platform entries: " + ", ".join(missing), file=sys.stderr)
        return 1

    invalid = []
    for key in REQUIRED_PLATFORMS:
        entry = platforms[key]
        if not isinstance(entry, dict) or not entry.get("url") or not entry.get("signature"):
            invalid.append(key)
    if invalid:
        print("Updater entries lack a URL or signature: " + ", ".join(invalid), file=sys.stderr)
        return 1

    mac_urls = {platforms[key]["url"] for key in REQUIRED_PLATFORMS[:2]}
    if len(mac_urls) != 1:
        print("The two macOS platform aliases must reference the same updater bundle", file=sys.stderr)
        return 1

    if args.assets:
        names = {l.strip() for l in Path(args.assets).read_text(encoding="utf-8").splitlines() if l.strip()}
        absent = [k for k in REQUIRED_PLATFORMS if platforms[k]["url"].rsplit("/", 1)[-1] not in names]
        if absent:
            print("Updater URLs reference assets not in the release: " + ", ".join(absent), file=sys.stderr)
            return 1

    bad_sig = []
    for key in REQUIRED_PLATFORMS:
        try:
            text = base64.b64decode(platforms[key]["signature"]).decode("utf-8")
        except Exception:
            bad_sig.append(key)
            continue
        if "trusted comment" not in text or (args.version and f"version:{args.version}" not in text):
            bad_sig.append(key)
    if bad_sig:
        print("Updater signatures are malformed or for another version: " + ", ".join(bad_sig), file=sys.stderr)
        return 1

    print("Updater manifest contains signed macOS Apple Silicon, Windows, and Linux entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
