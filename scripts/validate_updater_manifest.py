#!/usr/bin/env python3
"""Fail a desktop release when required Tauri updater entries are missing."""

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
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} MANIFEST.json", file=sys.stderr)
        return 2

    manifest_path = Path(sys.argv[1])
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        platforms = manifest["platforms"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"Invalid updater manifest {manifest_path}: {exc}", file=sys.stderr)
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

    print("Updater manifest contains signed macOS Apple Silicon, Windows, and Linux entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
