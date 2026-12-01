#!/usr/bin/env bash
# hireframe one-step installer for macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/joselblas/hireframe/master/install.sh | bash
#
# or, from a downloaded copy of the repo:   ./install.sh
#
# Options go to `hireframe install`:
#   --yes            no questions, use the defaults
#   --data DIR       your private folder (default ~/hireframe-private)
#   --no-schedule    do not set up the daily run
#   --no-open        do not open the dashboard at the end
#   --reconfigure    choose the agent and model again
# With curl, pass options like this: curl -fsSL .../install.sh | bash -s -- --yes
#
# What it does: finds Python 3.8+, gets the hireframe files (git clone, or a zip
# from GitHub when git is missing) into ~/hireframe, then runs
# `python3 scripts/hireframe.py install`, which looks at your computer, makes your
# private folder, installs skills and agent instructions, sets up the daily run
# and opens the dashboard. The only download is hireframe itself. Your data is
# never sent anywhere by this script.

set -euo pipefail

REPO_URL="https://github.com/joselblas/hireframe"
ZIP_URL="https://codeload.github.com/joselblas/hireframe/zip/refs/heads/master"
DEST="${HIREFRAME_HOME:-$HOME/hireframe}"

say() { printf '%s\n' "$*"; }

# 1. Python
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  say "hireframe needs Python 3.8 or later, and it was not found."
  case "$(uname -s)" in
    Darwin) say "On a Mac, run:  xcode-select --install   (Apple's free tools, includes python3). Then run this again." ;;
    *) say "On Linux, install python3 with your package manager (for example: sudo apt install python3). Then run this again." ;;
  esac
  exit 1
fi

# 2. The hireframe files
SELF="${BASH_SOURCE[0]:-}"
REPO=""
if [ -n "$SELF" ] && [ -f "$SELF" ]; then
  HERE="$(cd "$(dirname "$SELF")" && pwd)"
  [ -f "$HERE/scripts/hireframe.py" ] && REPO="$HERE"
fi

if [ -z "$REPO" ]; then
  if [ -d "$DEST/.git" ] && command -v git >/dev/null 2>&1; then
    say "Updating hireframe in $DEST"
    git -C "$DEST" pull --ff-only --quiet || say "Could not update (local changes?). Using the copy you have."
  elif [ -f "$DEST/scripts/hireframe.py" ] && ! command -v git >/dev/null 2>&1; then
    say "Updating hireframe in $DEST from the zip"
    "$PY" - "$ZIP_URL" "$DEST" <<'PYEOF'
import io, shutil, sys, urllib.request, zipfile, pathlib
url, dest = sys.argv[1], pathlib.Path(sys.argv[2])
z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=60).read()))
root = z.namelist()[0].split("/")[0]
for n in z.namelist():
    rel = n[len(root) + 1:]
    if not rel or n.endswith("/"):
        continue
    t = dest / rel
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_bytes(z.read(n))
PYEOF
  elif [ -e "$DEST" ] && [ ! -f "$DEST/scripts/hireframe.py" ]; then
    say "$DEST exists and is not hireframe. Set HIREFRAME_HOME to another folder and run this again."
    exit 1
  elif command -v git >/dev/null 2>&1; then
    say "Downloading hireframe to $DEST"
    git clone --depth 1 --quiet "$REPO_URL" "$DEST"
  else
    say "Downloading hireframe to $DEST (zip, git not found)"
    mkdir -p "$DEST"
    "$PY" - "$ZIP_URL" "$DEST" <<'PYEOF'
import io, sys, urllib.request, zipfile, pathlib
url, dest = sys.argv[1], pathlib.Path(sys.argv[2])
z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=60).read()))
root = z.namelist()[0].split("/")[0]
for n in z.namelist():
    rel = n[len(root) + 1:]
    if not rel or n.endswith("/"):
        continue
    t = dest / rel
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_bytes(z.read(n))
PYEOF
  fi
  REPO="$DEST"
fi

chmod +x "$REPO/hireframe.command" "$REPO/scripts/"*.py 2>/dev/null || true

# 3. Everything else happens in Python, the same on every system
exec "$PY" "$REPO/scripts/hireframe.py" install "$@"
